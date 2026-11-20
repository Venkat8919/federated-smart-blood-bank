"""
Unit & Integration Tests for ML Demand Forecasting Models, Metrics & Inference.
"""

import unittest
import numpy as np
import torch

from ml.models.lstm import DemandLSTM
from ml.models.gru import DemandGRU
from ml.models.xgboost_baseline import DemandXGBoost
from ml.evaluation.metrics import compute_mae, compute_rmse, compute_wape, evaluate_forecast
from ml.models.inference import predict_blood_demand, BloodDemandPredictor


class MLModelAndInferenceTests(unittest.TestCase):
    def test_lstm_forward_pass_shape(self):
        """Verify DemandLSTM tensor transformation and projection."""
        batch_size = 8
        seq_len = 30
        input_dim = 62
        horizon = 7

        model = DemandLSTM(input_dim=input_dim, hidden_dim=64, num_layers=2, output_dim=horizon)
        dummy_input = torch.randn(batch_size, seq_len, input_dim)
        output = model(dummy_input)

        self.assertEqual(output.shape, (batch_size, horizon))
        self.assertFalse(torch.isnan(output).any())

    def test_gru_forward_pass_shape(self):
        """Verify DemandGRU tensor transformation and projection."""
        batch_size = 4
        seq_len = 30
        input_dim = 62
        horizon = 14

        model = DemandGRU(input_dim=input_dim, hidden_dim=48, num_layers=2, output_dim=horizon)
        dummy_input = torch.randn(batch_size, seq_len, input_dim)
        output = model(dummy_input)

        self.assertEqual(output.shape, (batch_size, horizon))
        self.assertFalse(torch.isnan(output).any())

    def test_xgboost_fit_and_predict(self):
        """Verify DemandXGBoost multi-output tabular regressor."""
        N = 50
        num_features = 62
        horizon = 7

        X = np.random.randn(N, num_features).astype(np.float32)
        y = np.random.poisson(lam=5.0, size=(N, horizon)).astype(np.float32)

        xgb = DemandXGBoost(n_estimators=10, max_depth=3)
        xgb.fit(X, y)
        preds = xgb.predict(X[:5])

        self.assertEqual(preds.shape, (5, horizon))
        self.assertTrue(xgb.is_fitted)

    def test_evaluation_metrics_correctness(self):
        """Verify MAE, RMSE, and WAPE mathematical formulations."""
        y_true = np.array([[10.0, 20.0], [30.0, 40.0]])
        y_pred = np.array([[12.0, 18.0], [33.0, 36.0]])

        # Abs errors: [2, 2], [3, 4] -> sum = 11, mean = 2.75
        expected_mae = 2.75
        self.assertAlmostEqual(compute_mae(y_true, y_pred), expected_mae, places=4)

        # Sum actual = 100 -> WAPE = 11 / 100 * 100% = 11.0%
        expected_wape = 11.0
        self.assertAlmostEqual(compute_wape(y_true, y_pred), expected_wape, places=3)

        results = evaluate_forecast(y_true, y_pred)
        self.assertEqual(results["mae"], 2.75)
        self.assertEqual(results["wape_percent"], 11.0)
        self.assertIn("day_1", results["per_step_metrics"])
        self.assertIn("day_2", results["per_step_metrics"])

    def test_production_inference_engine(self):
        """Verify production inference function across models."""
        res_lstm = predict_blood_demand("BB-METRO-01", "O-", "PRBC", horizon_days=7, model_type="lstm")
        self.assertEqual(res_lstm["facility_id"], "BB-METRO-01")
        self.assertEqual(res_lstm["blood_group"], "O-")
        self.assertEqual(res_lstm["blood_component"], "PRBC")
        self.assertEqual(res_lstm["horizon_days"], 7)
        self.assertEqual(len(res_lstm["daily_forecasts"]), 7)
        self.assertIn("total_predicted_units", res_lstm)
        self.assertGreaterEqual(res_lstm["total_predicted_units"], 0)

        res_gru = predict_blood_demand("BB-APEX-03", "B+", "PLATELETS", horizon_days=7, model_type="gru")
        self.assertEqual(res_gru["model_type"], "GRU")
        self.assertEqual(len(res_gru["daily_forecasts"]), 7)

        res_xgb = predict_blood_demand("BB-HERITAGE-02", "A+", "PRBC", horizon_days=7, model_type="XGBOOST")
        self.assertEqual(res_xgb["model_type"], "XGBOOST")
        self.assertEqual(len(res_xgb["daily_forecasts"]), 7)


if __name__ == "__main__":
    unittest.main()
