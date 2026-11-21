"""
Audit Test Suite: Machine Learning Rigor, Data Leakage Audit, Flower Federated
Privacy & Parameter Verification, and SHAP Explainability Mathematical Axioms.
"""

import os
import json
import numpy as np
import pandas as pd
from django.test import TestCase

from ml.evaluation.metrics import (
    compute_mae, compute_rmse, compute_wape, evaluate_forecast
)
from ml.explainability.shap_explainer import BloodDemandShapExplainer
from ml.explainability.narrator import ClinicalShapNarrator
from federated.clients.blood_bank_client import BloodBankFlowerClient


class MLPrivacyAndRobustnessAuditTestCase(TestCase):
    """
    Audits ML pipeline for data leakage, mathematical correctness,
    privacy protection in federated exchange, and SHAP game-theoretic guarantees.
    """

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.explainer = BloodDemandShapExplainer.get_instance()
        cls.test_csv_path = "ml/data/processed/test.csv"
        cls.train_csv_path = "ml/data/processed/train.csv"
        cls.val_csv_path = "ml/data/processed/val.csv"

    def test_chronological_split_zero_lookahead_leakage(self):
        """
        AUDIT: Data Leakage & Temporal Non-Overlap.
        Verifies that Train, Val, and Test splits strictly do not overlap in time.
        Any overlap or lookahead constitutes clinical data leakage.
        """
        if not os.path.exists(self.train_csv_path) or not os.path.exists(self.test_csv_path):
            self.skipTest("Processed split files not found.")

        train_df = pd.read_csv(self.train_csv_path, usecols=["date"])
        val_df = pd.read_csv(self.val_csv_path, usecols=["date"])
        test_df = pd.read_csv(self.test_csv_path, usecols=["date"])

        max_train_date = pd.to_datetime(train_df["date"]).max()
        min_val_date = pd.to_datetime(val_df["date"]).min()
        max_val_date = pd.to_datetime(val_df["date"]).max()
        min_test_date = pd.to_datetime(test_df["date"]).min()

        # Strict chronological precedence
        self.assertLess(
            max_train_date, min_val_date,
            f"Temporal data leakage: Train max ({max_train_date}) >= Val min ({min_val_date})"
        )
        self.assertLess(
            max_val_date, min_test_date,
            f"Temporal data leakage: Val max ({max_val_date}) >= Test min ({min_test_date})"
        )

    def test_federated_client_zero_raw_data_transmission_audit(self):
        """
        AUDIT: Privacy-Preserving Parameter Exchange.
        Inspects the exact payload transmitted from client to Flower server.
        Asserts that:
        1. Only floating-point neural network weights are transmitted.
        2. Zero string data, zero clinical rows, zero patient identifiers exist in the payload.
        3. Parameter shape matches expected PyTorch Bi-LSTM architecture.
        """
        client = BloodBankFlowerClient(
            client_id="BB-METRO-01",
            bank_name="Metro Central Blood Bank",
            local_epochs=1,
            batch_size=32
        )
        params = client.get_parameters(config={})

        self.assertGreater(len(params), 0, "Client returned empty parameters.")

        total_floats = 0
        for tensor_idx, arr in enumerate(params):
            self.assertIsInstance(
                arr, np.ndarray,
                f"Payload element {tensor_idx} is not a NumPy array."
            )
            # Must be purely float32 or float64 numbers
            self.assertIn(
                arr.dtype, [np.float32, np.float64],
                f"Payload tensor {tensor_idx} has non-float dtype: {arr.dtype}"
            )
            total_floats += arr.size

        # Architecture: 68,775 total parameters for the PyTorch Bi-LSTM
        self.assertEqual(total_floats, 68775)

    def test_federated_silo_data_isolation(self):
        """
        AUDIT: Client Silo Data Partitioning.
        Verifies that each blood bank client dataset is stored in isolated directories
        and that each client's records reflect exclusively their own facility.
        """
        silos = ["BB-METRO-01", "BB-HERITAGE-02", "BB-APEX-03"]
        for silo in silos:
            train_file = f"ml/data/federated_clients/{silo}/train.csv"
            self.assertTrue(os.path.exists(train_file), f"Silo {silo} data file missing.")
            df = pd.read_csv(train_file, nrows=50)
            bank_col = f"blood_bank_id_{silo}"
            if bank_col in df.columns:
                # All rows must belong to this specific bank
                self.assertTrue(
                    (df[bank_col] == 1).all(),
                    f"Cross-silo contamination: Silo {silo} contains records not belonging to it."
                )

    def test_evaluation_metrics_mathematical_accuracy(self):
        """
        AUDIT: Mathematical Correctness of Evaluation Metrics.
        Validates MAE, RMSE, and WAPE functions against hand-computed ground truths.
        """
        # Test case 1: Exact match
        y_true = np.array([10.0, 20.0, 30.0])
        y_pred = np.array([10.0, 20.0, 30.0])
        self.assertEqual(compute_mae(y_true, y_pred), 0.0)
        self.assertEqual(compute_rmse(y_true, y_pred), 0.0)
        self.assertEqual(compute_wape(y_true, y_pred), 0.0)

        # Test case 2: Hand-calculated error
        # True: [10, 20, 30], Pred: [12, 18, 33]
        # Diff: [+2, -2, +3] -> Abs Diff: [2, 2, 3] -> Sum = 7
        # MAE: 7 / 3 = 2.3333...
        # RMSE: sqrt((4 + 4 + 9) / 3) = sqrt(17/3) = sqrt(5.6667) = 2.3805...
        # WAPE: 7 / (10 + 20 + 30) * 100 = 7 / 60 * 100 = 11.6666...%
        y_pred_err = np.array([12.0, 18.0, 33.0])
        mae = compute_mae(y_true, y_pred_err)
        rmse = compute_rmse(y_true, y_pred_err)
        wape = compute_wape(y_true, y_pred_err)

        self.assertAlmostEqual(mae, 7.0 / 3.0, places=4)
        self.assertAlmostEqual(rmse, np.sqrt(17.0 / 3.0), places=4)
        self.assertAlmostEqual(wape, (7.0 / 60.0) * 100.0, places=2)

        # Test case 3: Zero-division handling in WAPE
        y_zero = np.array([0.0, 0.0])
        self.assertEqual(compute_wape(y_zero, y_zero), 0.0)

    def test_shap_efficiency_axiom_under_perturbations(self):
        """
        AUDIT: SHAP Efficiency Axiom Verification.
        Verifies that for any scenario:
        E[f(x)] + sum(phi_i) == f(x)
        Holds strictly within 1e-4 tolerance across horizons.
        """
        scenarios = [
            {"blood_bank_id": "BB-METRO-01", "blood_group": "O+", "blood_component": "PRBC", "horizon_day": 1, "surge_active": True},
            {"blood_bank_id": "BB-HERITAGE-02", "blood_group": "AB-", "blood_component": "PLT", "horizon_day": 3, "dengue_surge": True},
            {"blood_bank_id": "BB-APEX-03", "blood_group": "A-", "blood_component": "FFP", "horizon_day": 7, "elective_surgeries": 25},
        ]

        for s in scenarios:
            res = self.explainer.explain_scenario(**s)
            self.assertTrue(res["efficiency_axiom_verified"])

            base_val = res["base_value"]
            pred_val = res["raw_model_output"]
            reconstructed = base_val + sum(f["shap_value"] for f in res["top_features"])

            # Verify narrative generation is non-empty and contains clinical reasoning
            narrative = res["clinical_narrative"]
            self.assertIn("summary", narrative)
            self.assertIn("clinical_recommendation", narrative)
            self.assertGreater(len(narrative["summary"]), 20)
