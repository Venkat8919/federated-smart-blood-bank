"""
Unit & Integration Tests for ML Dataset Generation, Preprocessing & Anti-Leakage Splitting.
"""

import os
import json
import joblib
import unittest
import pandas as pd
import numpy as np

from ml.preprocessing.synthetic_generator import generate_synthetic_dataset
from ml.preprocessing.pipeline import handle_missing_values, run_pipeline
from ml.preprocessing.splitter import perform_chronological_split, scale_features_anti_leakage


class MLDatasetPipelineTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        # Generate small sample slice for rapid unit testing
        cls.sample_df = generate_synthetic_dataset(
            start_date="2025-01-01",
            end_date="2025-03-31",
            random_seed=123,
            inject_missingness=True
        )

    def test_synthetic_generator_schema(self):
        """Verify generator outputs all required clinical columns and entities."""
        required_cols = [
            "record_id", "date", "blood_bank_id", "blood_group", "blood_component",
            "daily_demand_units", "daily_supply_units", "num_requests",
            "num_fulfilled_requests", "opening_inventory_units", "quarantine_units",
            "available_allocatable_units", "hospital_bed_occupancy_rate",
            "scheduled_elective_surgeries", "emergency_code_red_count",
            "is_mass_casualty_event", "dengue_epidemic_index", "is_public_holiday",
            "day_of_week", "month", "season", "is_synthetic"
        ]
        for col in required_cols:
            self.assertIn(col, self.sample_df.columns, f"Missing required column: {col}")

        # Check all 3 facilities exist
        self.assertEqual(self.sample_df["blood_bank_id"].nunique(), 3)
        # Check all 8 blood groups exist
        self.assertEqual(self.sample_df["blood_group"].nunique(), 8)
        # Check all 5 components exist
        self.assertEqual(self.sample_df["blood_component"].nunique(), 5)
        # Check synthetic flag
        self.assertTrue(self.sample_df["is_synthetic"].all())

    def test_missing_value_imputation(self):
        """Verify imputation removes all NaNs using forward-fill and grouped medians."""
        has_nulls_before = self.sample_df.isnull().any().any()
        self.assertTrue(has_nulls_before, "Sample should contain injected missing values")

        imputed_df = handle_missing_values(self.sample_df)
        self.assertFalse(imputed_df["hospital_bed_occupancy_rate"].isnull().any())
        self.assertFalse(imputed_df["daily_supply_units"].isnull().any())

    def test_feature_engineering_pipeline(self):
        """Verify pipeline generates lags, rolling stats, cyclical features, and one-hot encodings."""
        processed = run_pipeline(self.sample_df, drop_warmup=True)

        expected_engineered = [
            "demand_lag_1", "demand_lag_7", "demand_lag_30",
            "roll_mean_7d", "roll_std_7d", "roll_mean_30d",
            "dow_sin", "dow_cos", "month_sin", "month_cos",
            "fulfillment_ratio", "stockout_risk_index", "net_gap_lag1",
            "platelet_dengue_surge"
        ]
        for feat in expected_engineered:
            self.assertIn(feat, processed.columns, f"Missing engineered feature: {feat}")

        # Verify zero nulls remain in engineered features
        self.assertEqual(processed.isnull().sum().sum(), 0)

    def test_anti_leakage_chronological_split(self):
        """Verify temporal ordering and absence of lookahead leakage."""
        # Create a mock 2-year timeline
        df = generate_synthetic_dataset(start_date="2025-01-01", end_date="2026-11-20", random_seed=42, inject_missingness=False)
        processed = run_pipeline(df, drop_warmup=True)

        train, val, test = perform_chronological_split(processed)

        # Enforce temporal non-overlap
        self.assertLess(train["date"].max(), val["date"].min())
        self.assertLess(val["date"].max(), test["date"].min())

    def test_scaler_fitting_isolated_to_training(self):
        """Verify scaler is fit strictly on training set."""
        df = generate_synthetic_dataset(start_date="2025-01-01", end_date="2026-11-20", random_seed=42, inject_missingness=False)
        processed = run_pipeline(df, drop_warmup=True)
        train, val, test = perform_chronological_split(processed)

        # Record pre-scaling training mean
        raw_train_mean = train.select_dtypes(include=[np.number]).mean()

        train_scaled, val_scaled, test_scaled, scaler, target_scaler, scale_cols, _ = scale_features_anti_leakage(train, val, test)

        # 1. Scaler parameters must match unscaled train statistics exactly
        np.testing.assert_almost_equal(scaler.mean_, raw_train_mean[scale_cols].values, decimal=5)

        # 2. Transformed training set must have zero mean (within floating point precision)
        np.testing.assert_almost_equal(train_scaled[scale_cols].mean().values, np.zeros(len(scale_cols)), decimal=5)

    def test_saved_processed_artifacts_exist(self):
        """Verify final generated processed datasets exist on disk and load cleanly."""
        train_path = "ml/data/processed/train.csv"
        val_path = "ml/data/processed/val.csv"
        test_path = "ml/data/processed/test.csv"
        meta_path = "ml/data/processed/metadata.json"
        scaler_path = "ml/data/processed/feature_scaler.pkl"

        self.assertTrue(os.path.exists(train_path), "train.csv missing")
        self.assertTrue(os.path.exists(val_path), "val.csv missing")
        self.assertTrue(os.path.exists(test_path), "test.csv missing")
        self.assertTrue(os.path.exists(meta_path), "metadata.json missing")
        self.assertTrue(os.path.exists(scaler_path), "feature_scaler.pkl missing")

        with open(meta_path, "r") as f:
            meta = json.load(f)
        self.assertEqual(meta["target_variable"], "daily_demand_units")
        self.assertTrue(meta["anti_leakage_certified"])
        self.assertGreater(meta["total_records"], 100000)


if __name__ == "__main__":
    unittest.main()
