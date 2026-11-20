"""
PyTorch Dataset and Sliding Window Generator for Blood Demand Forecasting.

Converts multi-series tabular processed datasets into:
- 3D sequential tensors (Batch, Seq_Len=30, Num_Features) for LSTM and GRU.
- 2D tabular feature matrices (Batch, Num_Features) for XGBoost.
- Multi-step horizon target vectors (Batch, Horizon=H).
"""

import os
import json
import numpy as np
import pandas as pd
import torch
from torch.utils.data import Dataset, DataLoader

EXCLUDE_COLS = {
    "record_id",
    "date",
    "blood_bank_name",
    "is_synthetic",
    "daily_demand_units",
    "daily_demand_units_scaled"
}


def extract_sliding_windows_for_series(
    series_df: pd.DataFrame,
    feature_cols: list,
    seq_len: int = 30,
    horizon: int = 7
):
    """
    Extracts sliding windows from a single series of observations sorted chronologically.
    Returns:
        X_seq: (N_windows, seq_len, num_features)
        y_scaled: (N_windows, horizon)
        y_raw: (N_windows, horizon)
        X_tabular: (N_windows, num_features) - feature state at terminal time step
    """
    T = len(series_df)
    if T < seq_len + horizon:
        return None, None, None, None

    features = series_df[feature_cols].values.astype(np.float32)
    targets_scaled = series_df["daily_demand_units_scaled"].values.astype(np.float32)
    targets_raw = series_df["daily_demand_units"].values.astype(np.float32)

    X_seq_list = []
    y_scaled_list = []
    y_raw_list = []
    X_tab_list = []

    for i in range(T - seq_len - horizon + 1):
        # Input sequence: [i : i + seq_len]
        X_seq_list.append(features[i : i + seq_len])
        # Tabular terminal step: [i + seq_len - 1]
        X_tab_list.append(features[i + seq_len - 1])
        # Future targets: [i + seq_len : i + seq_len + horizon]
        y_scaled_list.append(targets_scaled[i + seq_len : i + seq_len + horizon])
        y_raw_list.append(targets_raw[i + seq_len : i + seq_len + horizon])

    return (
        np.array(X_seq_list, dtype=np.float32),
        np.array(y_scaled_list, dtype=np.float32),
        np.array(y_raw_list, dtype=np.float32),
        np.array(X_tab_list, dtype=np.float32)
    )


def build_windowed_dataset(
    csv_path: str,
    feature_cols: list = None,
    seq_len: int = 30,
    horizon: int = 7
):
    """
    Groups CSV by individual series and extracts non-overlapping sliding windows across all 120 series.
    """
    df = pd.read_csv(csv_path)
    df["date"] = pd.to_datetime(df["date"])

    if feature_cols is None:
        feature_cols = [c for c in df.columns if c not in EXCLUDE_COLS]

    # Series group keys
    bank_cols = [c for c in df.columns if c.startswith("blood_bank_id_")]
    group_cols = [c for c in df.columns if c.startswith("blood_group_")]
    comp_cols = [c for c in df.columns if c.startswith("blood_component_")]
    series_keys = bank_cols + group_cols + comp_cols

    all_X_seq = []
    all_y_scaled = []
    all_y_raw = []
    all_X_tab = []

    for _, series_df in df.groupby(series_keys, sort=False):
        series_sorted = series_df.sort_values(by="date").reset_index(drop=True)
        X_seq, y_scaled, y_raw, X_tab = extract_sliding_windows_for_series(
            series_sorted, feature_cols, seq_len=seq_len, horizon=horizon
        )
        if X_seq is not None and len(X_seq) > 0:
            all_X_seq.append(X_seq)
            all_y_scaled.append(y_scaled)
            all_y_raw.append(y_raw)
            all_X_tab.append(X_tab)

    return (
        np.concatenate(all_X_seq, axis=0),
        np.concatenate(all_y_scaled, axis=0),
        np.concatenate(all_y_raw, axis=0),
        np.concatenate(all_X_tab, axis=0),
        feature_cols
    )


class BloodDemandDataset(Dataset):
    """
    PyTorch Dataset wrapper for sequence forecasting.
    """
    def __init__(self, X_seq: np.ndarray, y_scaled: np.ndarray, y_raw: np.ndarray):
        self.X_seq = torch.from_numpy(X_seq)
        self.y_scaled = torch.from_numpy(y_scaled)
        self.y_raw = torch.from_numpy(y_raw)

    def __len__(self):
        return len(self.X_seq)

    def __getitem__(self, idx):
        return self.X_seq[idx], self.y_scaled[idx], self.y_raw[idx]


def get_dataloaders(
    data_dir: str = "ml/data/processed",
    seq_len: int = 30,
    horizon: int = 7,
    batch_size: int = 128
):
    """
    Constructs PyTorch DataLoaders for train, val, test, as well as tabular arrays for XGBoost.
    """
    metadata_path = os.path.join(data_dir, "metadata.json")
    with open(metadata_path, "r") as f:
        meta = json.load(f)
    feature_cols = meta["feature_columns"]

    train_csv = os.path.join(data_dir, "train.csv")
    val_csv = os.path.join(data_dir, "val.csv")
    test_csv = os.path.join(data_dir, "test.csv")

    print(f"Building sliding windows (Lookback={seq_len} days, Horizon={horizon} days)...")
    X_train_seq, y_train_scaled, y_train_raw, X_train_tab, _ = build_windowed_dataset(train_csv, feature_cols, seq_len, horizon)
    X_val_seq, y_val_scaled, y_val_raw, X_val_tab, _ = build_windowed_dataset(val_csv, feature_cols, seq_len, horizon)
    X_test_seq, y_test_scaled, y_test_raw, X_test_tab, _ = build_windowed_dataset(test_csv, feature_cols, seq_len, horizon)

    print(f"Generated windows -> Train: {len(X_train_seq):,}, Val: {len(X_val_seq):,}, Test: {len(X_test_seq):,}")

    train_ds = BloodDemandDataset(X_train_seq, y_train_scaled, y_train_raw)
    val_ds = BloodDemandDataset(X_val_seq, y_val_scaled, y_val_raw)
    test_ds = BloodDemandDataset(X_test_seq, y_test_scaled, y_test_raw)

    train_loader = DataLoader(train_ds, batch_size=batch_size, shuffle=True)
    val_loader = DataLoader(val_ds, batch_size=batch_size, shuffle=False)
    test_loader = DataLoader(test_ds, batch_size=batch_size, shuffle=False)

    tabular_data = {
        "X_train": X_train_tab,
        "y_train": y_train_raw,
        "X_val": X_val_tab,
        "y_val": y_val_raw,
        "X_test": X_test_tab,
        "y_test": y_test_raw,
    }

    return train_loader, val_loader, test_loader, tabular_data, meta
