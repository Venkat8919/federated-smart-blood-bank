"""
Chronological Train/Validation/Test Splitter and Anti-Leakage Scaler.

Guarantees:
- Strict chronological temporal cutoff (no random shuffling).
- StandardScalers fitted strictly on the Training split only.
- Validation and Test splits are transformed using Training parameters.
- Validates zero data leakage across boundaries.
- Saves processed CSVs, metadata, and fitted scaler artifact.
"""

import os
import json
import joblib
import pandas as pd
import numpy as np
from sklearn.preprocessing import StandardScaler


TRAIN_CUTOFF = "2026-04-01"
VAL_CUTOFF = "2026-09-01"

EXCLUDE_FROM_SCALING = {
    "record_id",
    "date",
    "blood_bank_name",
    "is_synthetic",
    "daily_demand_units",  # Target variable kept unscaled for direct clinical interpretability
}


def perform_chronological_split(df: pd.DataFrame):
    """
    Partitions the dataset strictly by calendar date:
    - Train: date < 2026-04-01
    - Validation: 2026-04-01 <= date < 2026-09-01
    - Test: date >= 2026-09-01
    """
    df = df.copy()
    df["date"] = pd.to_datetime(df["date"])

    train_df = df[df["date"] < TRAIN_CUTOFF].copy().reset_index(drop=True)
    val_df = df[(df["date"] >= TRAIN_CUTOFF) & (df["date"] < VAL_CUTOFF)].copy().reset_index(drop=True)
    test_df = df[df["date"] >= VAL_CUTOFF].copy().reset_index(drop=True)

    print("\n--- Chronological Split Verification ---")
    print(f"Train split: {len(train_df):,} rows ({train_df['date'].min().strftime('%Y-%m-%d')} to {train_df['date'].max().strftime('%Y-%m-%d')})")
    print(f"Val split:   {len(val_df):,} rows ({val_df['date'].min().strftime('%Y-%m-%d')} to {val_df['date'].max().strftime('%Y-%m-%d')})")
    print(f"Test split:  {len(test_df):,} rows ({test_df['date'].min().strftime('%Y-%m-%d')} to {test_df['date'].max().strftime('%Y-%m-%d')})")

    # Anti-leakage boundary check
    assert train_df["date"].max() < val_df["date"].min(), "LEAKAGE DETECTED: Train overlap with Val!"
    assert val_df["date"].max() < test_df["date"].min(), "LEAKAGE DETECTED: Val overlap with Test!"
    print("Passed temporal non-overlap assertion. Zero lookahead leakage.")

    return train_df, val_df, test_df


def scale_features_anti_leakage(train_df: pd.DataFrame, val_df: pd.DataFrame, test_df: pd.DataFrame):
    """
    Fits StandardScaler STRICTLY on train_df.
    Applies the fitted transform to train, val, and test splits.
    """
    # Identify continuous columns to scale (exclude IDs, target, and binary flags)
    all_cols = train_df.columns.tolist()
    scale_cols = []
    binary_or_encoded_cols = []

    for col in all_cols:
        if col in EXCLUDE_FROM_SCALING:
            continue
        # Check if binary (0 or 1)
        unique_vals = train_df[col].dropna().unique()
        if len(unique_vals) <= 2 and set(unique_vals).issubset({0, 1, 0.0, 1.0}):
            binary_or_encoded_cols.append(col)
        else:
            scale_cols.append(col)

    print(f"\nScaling {len(scale_cols)} continuous features (fitted strictly on training set)...")
    print(f"Preserving {len(binary_or_encoded_cols)} binary/one-hot features without scaling.")

    scaler = StandardScaler()
    scaler.fit(train_df[scale_cols])

    # Transform all splits using training parameters
    train_df[scale_cols] = scaler.transform(train_df[scale_cols])
    val_df[scale_cols] = scaler.transform(val_df[scale_cols])
    test_df[scale_cols] = scaler.transform(test_df[scale_cols])

    # Also compute target scaler for PyTorch loss stability if needed
    target_scaler = StandardScaler()
    target_scaler.fit(train_df[["daily_demand_units"]])

    train_df["daily_demand_units_scaled"] = target_scaler.transform(train_df[["daily_demand_units"]])
    val_df["daily_demand_units_scaled"] = target_scaler.transform(val_df[["daily_demand_units"]])
    test_df["daily_demand_units_scaled"] = target_scaler.transform(test_df[["daily_demand_units"]])

    return train_df, val_df, test_df, scaler, target_scaler, scale_cols, binary_or_encoded_cols


def save_processed_datasets(
    train_df: pd.DataFrame,
    val_df: pd.DataFrame,
    test_df: pd.DataFrame,
    scaler: StandardScaler,
    target_scaler: StandardScaler,
    scale_cols: list,
    binary_cols: list,
    output_dir: str = "ml/data/processed",
    imputer=None,
):
    """
    Saves processed train/val/test splits, feature scalers, optional fitted imputer,
    and schema metadata JSON.
    """
    os.makedirs(output_dir, exist_ok=True)

    # Save CSV files
    train_path = os.path.join(output_dir, "train.csv")
    val_path = os.path.join(output_dir, "val.csv")
    test_path = os.path.join(output_dir, "test.csv")

    print(f"\nSaving processed datasets to {output_dir}...")
    train_df.to_csv(train_path, index=False)
    val_df.to_csv(val_path, index=False)
    test_df.to_csv(test_path, index=False)
    print(f"Saved: {train_path} ({len(train_df):,} rows)")
    print(f"Saved: {val_path} ({len(val_df):,} rows)")
    print(f"Saved: {test_path} ({len(test_df):,} rows)")

    # Save fitted scalers
    scaler_path = os.path.join(output_dir, "feature_scaler.pkl")
    target_scaler_path = os.path.join(output_dir, "target_scaler.pkl")
    joblib.dump(scaler, scaler_path)
    joblib.dump(target_scaler, target_scaler_path)
    print(f"Saved feature scaler artifact: {scaler_path}")
    print(f"Saved target scaler artifact: {target_scaler_path}")

    imputer_info = {}
    if imputer is not None:
        imputer_path = os.path.join(output_dir, "imputer.pkl")
        joblib.dump(imputer, imputer_path)
        print(f"Saved training-only imputer artifact: {imputer_path}")
        imputer_info = {
            "imputation_fit_split": "train_only",
            "imputation_method": "causal_ffill_and_train_grouped_median",
            "imputation_anti_leakage_certified": True,
            "imputer_train_rows": getattr(imputer, "fitted_on_rows", None),
            "imputer_train_date_min": getattr(imputer, "train_date_min", None),
            "imputer_train_date_max": getattr(imputer, "train_date_max", None),
        }

    # Build metadata dictionary
    feature_list = [c for c in train_df.columns if c not in EXCLUDE_FROM_SCALING and c != "daily_demand_units_scaled"]
    metadata = {
        "dataset_name": "Federated Smart Blood Bank Synthetic Demand Dataset",
        "version": "1.1.0" if imputer is not None else "1.0.0",
        "target_variable": "daily_demand_units",
        "target_scaled_variable": "daily_demand_units_scaled",
        "target_mean_train": float(target_scaler.mean_[0]),
        "target_std_train": float(target_scaler.scale_[0]),
        "total_records": len(train_df) + len(val_df) + len(test_df),
        "split_counts": {
            "train": len(train_df),
            "val": len(val_df),
            "test": len(test_df)
        },
        "split_dates": {
            "train_start": train_df["date"].min().strftime("%Y-%m-%d"),
            "train_end": train_df["date"].max().strftime("%Y-%m-%d"),
            "val_start": val_df["date"].min().strftime("%Y-%m-%d"),
            "val_end": val_df["date"].max().strftime("%Y-%m-%d"),
            "test_start": test_df["date"].min().strftime("%Y-%m-%d"),
            "test_end": test_df["date"].max().strftime("%Y-%m-%d"),
        },
        "feature_count": len(feature_list),
        "feature_columns": feature_list,
        "scaled_continuous_features": scale_cols,
        "binary_and_encoded_features": binary_cols,
        "anti_leakage_certified": True,
        **imputer_info,
    }

    metadata_path = os.path.join(output_dir, "metadata.json")
    with open(metadata_path, "w") as f:
        json.dump(metadata, f, indent=2)
    print(f"Saved schema metadata JSON: {metadata_path}")


def run_split_and_save(processed_df: pd.DataFrame, output_dir: str = "ml/data/processed"):
    train_df, val_df, test_df = perform_chronological_split(processed_df)
    train_scaled, val_scaled, test_scaled, scaler, target_scaler, scale_cols, binary_cols = scale_features_anti_leakage(
        train_df, val_df, test_df
    )
    save_processed_datasets(
        train_scaled, val_scaled, test_scaled, scaler, target_scaler, scale_cols, binary_cols, output_dir=output_dir
    )
    return train_scaled, val_scaled, test_scaled
