"""
Master Orchestrator: Synthetic Data Generation, Preprocessing & Chronological Splitting.

Executes:
1. Raw synthetic data generation across 3 blood banks, 8 blood groups, 5 components (1,055 days).
2. Missing value imputation with forward-fill and grouped medians.
3. Feature engineering: autoregressive lags (1 to 30d), rolling statistics (7d, 14d, 30d),
   cyclical trigonometric temporal features, and clinical interaction ratios.
4. Categorical one-hot encoding.
5. Strict chronological train / validation / test partitioning without data leakage.
6. Training-set-only StandardScaler fitting.
7. Serializing train.csv, val.csv, test.csv, scaler.pkl, and metadata.json.
"""

import os
import sys
import pandas as pd
from preprocessing.synthetic_generator import generate_synthetic_dataset
from preprocessing.pipeline import run_leak_free_preprocessing
from preprocessing.splitter import (
    TRAIN_CUTOFF,
    VAL_CUTOFF,
    save_processed_datasets,
    scale_features_anti_leakage,
)

RAW_DATA_PATH = "ml/data/raw/blood_demand_raw_synthetic.csv"
PROCESSED_DIR = "ml/data/processed"


def main():
    print("=" * 75)
    print("FEDERATED SMART BLOOD BANK: ML DATASET GENERATION & PREPROCESSING")
    print("=" * 75)

    # Step 1: Raw Data Generation or Loading
    if os.path.exists(RAW_DATA_PATH):
        print(f"Loading existing raw dataset from: {RAW_DATA_PATH}")
        raw_df = pd.read_csv(RAW_DATA_PATH)
        print(f"Loaded {len(raw_df):,} raw records.")
    else:
        print("Raw dataset not found. Generating fresh synthetic dataset...")
        raw_df = generate_synthetic_dataset(
            start_date="2024-01-01",
            end_date="2026-11-20",
            random_seed=42,
            inject_missingness=True
        )
        os.makedirs(os.path.dirname(RAW_DATA_PATH), exist_ok=True)
        raw_df.to_csv(RAW_DATA_PATH, index=False)
        print(f"Saved raw dataset to: {RAW_DATA_PATH}")

    # Step 2: Split-First Anti-Leakage Preprocessing and Feature Engineering
    print("\n" + "=" * 75)
    print("STEP 2: RUNNING LEAK-FREE PREPROCESSING & FEATURE ENGINEERING PIPELINE")
    print("=" * 75)
    train_df, val_df, test_df, imputer = run_leak_free_preprocessing(
        raw_df,
        train_cutoff=TRAIN_CUTOFF,
        val_cutoff=VAL_CUTOFF,
        drop_warmup=True,
    )

    # Sanity null check across all splits
    for split_name, split_df in (("train", train_df), ("val", val_df), ("test", test_df)):
        null_counts = split_df.isnull().sum()
        cols_with_nulls = null_counts[null_counts > 0]
        if len(cols_with_nulls) > 0:
            print(f"WARNING: Nulls detected in {split_name} split ({len(cols_with_nulls)} columns):\n{cols_with_nulls}")
            sys.exit(1)
    print("Cleanliness check passed: ZERO null values detected across train/val/test features.")

    # Step 3: Training-Only Scaling and Serialization (including fitted imputer artifact)
    print("\n" + "=" * 75)
    print("STEP 3: ANTI-LEAKAGE SCALING & ARTIFACT SERIALIZATION")
    print("=" * 75)
    train_df, val_df, test_df, scaler, target_scaler, scale_cols, binary_cols = scale_features_anti_leakage(
        train_df, val_df, test_df
    )
    save_processed_datasets(
        train_df,
        val_df,
        test_df,
        scaler,
        target_scaler,
        scale_cols,
        binary_cols,
        output_dir=PROCESSED_DIR,
        imputer=imputer,
    )

    print("\n" + "=" * 75)
    print("SUCCESS: ML DATASET DESIGN & PREPROCESSING COMPLETE!")
    print(f"Train samples: {len(train_df):,} ({train_df['date'].min().strftime('%Y-%m-%d')} to {train_df['date'].max().strftime('%Y-%m-%d')})")
    print(f"Val samples:   {len(val_df):,} ({val_df['date'].min().strftime('%Y-%m-%d')} to {val_df['date'].max().strftime('%Y-%m-%d')})")
    print(f"Test samples:  {len(test_df):,} ({test_df['date'].min().strftime('%Y-%m-%d')} to {test_df['date'].max().strftime('%Y-%m-%d')})")
    print(f"Total features: {train_df.shape[1]}")
    print(f"Artifacts saved in: {PROCESSED_DIR}/")
    print("=" * 75)


if __name__ == "__main__":
    main()
