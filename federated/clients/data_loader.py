"""
Federated Client Data Loader.

Provides isolated dataset access for individual Federated Blood Bank clients.
Strictly encapsulates local data access: each client instance can only read
its own partitioned directory.
"""

import os
import json
from pathlib import Path
import numpy as np
import pandas as pd
import torch
from torch.utils.data import Dataset, DataLoader

from ml.training.dataset import (
    EXCLUDE_COLS,
    extract_sliding_windows_for_series,
    BloodDemandDataset
)

REPO_ROOT = Path(__file__).resolve().parents[2]


class IsolatedClientDataLoader:
    """
    Manages local dataset loading and sliding-window extraction for a single blood bank.
    Enforces strict data isolation.
    """
    def __init__(
        self,
        client_id: str,
        base_dir: str = None,
        metadata_path: str = None,
        seq_len: int = 30,
        horizon: int = 7,
        batch_size: int = 128
    ):
        base_dir = base_dir or str(REPO_ROOT / "ml" / "data" / "federated_clients")
        metadata_path = metadata_path or str(REPO_ROOT / "ml" / "data" / "processed" / "metadata.json")
        self.client_id = client_id
        self.client_dir = os.path.join(base_dir, client_id)
        self.seq_len = seq_len
        self.horizon = horizon
        self.batch_size = batch_size

        if not os.path.exists(self.client_dir):
            raise FileNotFoundError(
                f"Isolated dataset directory for client '{client_id}' not found at '{self.client_dir}'."
            )

        # Load global feature configuration and target normalization stats
        with open(metadata_path, "r") as f:
            self.metadata = json.load(f)

        self.feature_columns = self.metadata["feature_columns"]
        self.target_mean = self.metadata["target_mean_train"]
        self.target_std = self.metadata["target_std_train"]

    def _build_windows_for_file(self, filename: str):
        filepath = os.path.join(self.client_dir, filename)
        if not os.path.exists(filepath):
            raise FileNotFoundError(f"Partition file not found: {filepath}")

        df = pd.read_csv(filepath)
        df["date"] = pd.to_datetime(df["date"])

        # Group by blood group and blood component (40 distinct series per bank)
        group_cols = [c for c in df.columns if c.startswith("blood_group_")]
        comp_cols = [c for c in df.columns if c.startswith("blood_component_")]
        series_keys = group_cols + comp_cols

        all_X_seq = []
        all_y_scaled = []
        all_y_raw = []

        for _, series_df in df.groupby(series_keys, sort=False):
            series_sorted = series_df.sort_values(by="date").reset_index(drop=True)
            X_seq, y_scaled, y_raw, _ = extract_sliding_windows_for_series(
                series_sorted, self.feature_columns, seq_len=self.seq_len, horizon=self.horizon
            )
            if X_seq is not None and len(X_seq) > 0:
                all_X_seq.append(X_seq)
                all_y_scaled.append(y_scaled)
                all_y_raw.append(y_raw)

        if not all_X_seq:
            raise ValueError(f"No valid sequences extracted from {filepath}")

        X_seq_arr = np.concatenate(all_X_seq, axis=0)
        y_scaled_arr = np.concatenate(all_y_scaled, axis=0)
        y_raw_arr = np.concatenate(all_y_raw, axis=0)
        return X_seq_arr, y_scaled_arr, y_raw_arr

    def get_train_loader(self, shuffle: bool = True) -> DataLoader:
        X_seq, y_scaled, y_raw = self._build_windows_for_file("train.csv")
        dataset = BloodDemandDataset(X_seq, y_scaled, y_raw)
        return DataLoader(dataset, batch_size=self.batch_size, shuffle=shuffle)

    def get_train_weights(self, rare_group_weight: float = 1.0) -> np.ndarray:
        """
        Returns per-window sample weights boosting rare Rh-negative blood groups
        (A-, B-, AB-, O-) aligned with `_build_windows_for_file('train.csv')`.
        """
        filepath = os.path.join(self.client_dir, "train.csv")
        df = pd.read_csv(filepath)
        df["date"] = pd.to_datetime(df["date"])
        rare_cols = {f"blood_group_{g}" for g in ("A-", "B-", "AB-", "O-")}
        group_cols = [c for c in df.columns if c.startswith("blood_group_")]
        comp_cols = [c for c in df.columns if c.startswith("blood_component_")]
        series_keys = group_cols + comp_cols

        all_weights = []
        boost = max(1.0, float(rare_group_weight))
        for key, series_df in df.groupby(series_keys, sort=False):
            key_tuple = key if isinstance(key, tuple) else (key,)
            is_rare = any(
                (col in rare_cols and val == 1)
                for col, val in zip(series_keys, key_tuple)
            )
            T = len(series_df)
            n_win = max(0, T - self.seq_len - self.horizon + 1)
            if n_win > 0:
                all_weights.append(np.full(n_win, boost if is_rare else 1.0, dtype=np.float32))
        if not all_weights:
            return np.array([], dtype=np.float32)
        return np.concatenate(all_weights, axis=0)

    def get_val_loader(self) -> DataLoader:
        X_seq, y_scaled, y_raw = self._build_windows_for_file("val.csv")
        dataset = BloodDemandDataset(X_seq, y_scaled, y_raw)
        return DataLoader(dataset, batch_size=self.batch_size, shuffle=False)

    def get_test_loader(self) -> DataLoader:
        X_seq, y_scaled, y_raw = self._build_windows_for_file("test.csv")
        dataset = BloodDemandDataset(X_seq, y_scaled, y_raw)
        return DataLoader(dataset, batch_size=self.batch_size, shuffle=False)
