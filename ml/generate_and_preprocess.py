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
from preprocessing.pipeline import run_pipeline
from preprocessing.splitter import run_split_and_save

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

    # Step 2: Preprocessing and Feature Engineering
    print("\n" + "=" * 75)
    print("STEP 2: RUNNING PREPROCESSING & FEATURE ENGINEERING PIPELINE")
    print("=" * 75)
    processed_df = run_pipeline(raw_df, drop_warmup=True)

    # Sanity null check
    null_counts = processed_df.isnull().sum()
    cols_with_nulls = null_counts[null_counts > 0]
    if len(cols_with_nulls) > 0:
        print(f"WARNING: Nulls detected in {len(cols_with_nulls)} columns:\n{cols_with_nulls}")
        sys.exit(1)
    else:
        print("Cleanliness check passed: ZERO null values detected in processed features.")

    # Step 3: Chronological Splitting, Scaling, and Serialization
    print("\n" + "=" * 75)
    print("STEP 3: CHRONOLOGICAL PARTITIONING & ANTI-LEAKAGE SCALING")
    print("=" * 75)
    train_df, val_df, test_df = run_split_and_save(processed_df, output_dir=PROCESSED_DIR)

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
