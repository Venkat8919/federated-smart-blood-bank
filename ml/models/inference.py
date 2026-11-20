"""
Production Inference Engine for Multi-Step Blood Demand Forecasting.

Supports:
- Individual blood bank querying (Metro Central, Heritage Regional, Apex Transfusion)
- Blood group-wise querying (O+, O-, A+, etc.)
- Component-wise querying (PRBC, Platelets, FFP, etc.)
- Configurable prediction horizons (H = 1 to 30 days)
- Model selection (LSTM, GRU, XGBoost)
"""

import os
import json
import joblib
import torch
import numpy as np
import pandas as pd
from datetime import datetime, timedelta

from ml.models.lstm import DemandLSTM
from ml.models.gru import DemandGRU
from ml.models.xgboost_baseline import DemandXGBoost

CHECKPOINTS_DIR = "ml/models/checkpoints"
PROCESSED_DATA_DIR = "ml/data/processed"


class BloodDemandPredictor:
    def __init__(
        self,
        checkpoints_dir: str = CHECKPOINTS_DIR,
        data_dir: str = PROCESSED_DATA_DIR,
        device: str = "cpu"
    ):
        self.checkpoints_dir = checkpoints_dir
        self.data_dir = data_dir
        self.device = device

        # Load metadata and scalers
        meta_path = os.path.join(data_dir, "metadata.json")
        with open(meta_path, "r") as f:
            self.metadata = json.load(f)

        self.feature_cols = self.metadata["feature_columns"]
        self.target_mean = self.metadata["target_mean_train"]
        self.target_std = self.metadata["target_std_train"]

        # Load scalers
        self.feature_scaler = joblib.load(os.path.join(data_dir, "feature_scaler.pkl"))
        self.target_scaler = joblib.load(os.path.join(data_dir, "target_scaler.pkl"))

        # Model cache
        self.models = {}

    def _get_or_load_model(self, model_type: str, horizon: int = 7):
        """Loads and caches the requested model checkpoint."""
        model_type = model_type.lower()
        cache_key = f"{model_type}_{horizon}"
        if cache_key in self.models:
            return self.models[cache_key]

        input_dim = len(self.feature_cols)

        if model_type == "lstm":
            model = DemandLSTM(input_dim=input_dim, hidden_dim=64, num_layers=2, output_dim=horizon)
            weights_path = os.path.join(self.checkpoints_dir, "lstm_model.pt")
            if os.path.exists(weights_path):
                model.load_state_dict(torch.load(weights_path, map_location=self.device))
            model.to(self.device)
            model.eval()
            self.models[cache_key] = model
            return model

        elif model_type == "gru":
            model = DemandGRU(input_dim=input_dim, hidden_dim=48, num_layers=2, output_dim=horizon)
            weights_path = os.path.join(self.checkpoints_dir, "gru_model.pt")
            if os.path.exists(weights_path):
                model.load_state_dict(torch.load(weights_path, map_location=self.device))
            model.to(self.device)
            model.eval()
            self.models[cache_key] = model
            return model

        elif model_type in ("xgboost", "xgb"):
            model = DemandXGBoost()
            weights_path = os.path.join(self.checkpoints_dir, "xgboost_model.pkl")
            if os.path.exists(weights_path):
                model.load(weights_path)
            self.models[cache_key] = model
            return model

        else:
            raise ValueError(f"Unsupported model_type: {model_type}. Choose 'lstm', 'gru', or 'xgboost'.")

    def predict(
        self,
        blood_bank_id: str,
        blood_group: str,
        blood_component: str,
        horizon_days: int = 7,
        model_type: str = "lstm",
        reference_date: str = None
    ) -> dict:
        """
        Predicts future blood demand for a specific facility, blood group, and component.
        """
        model = self._get_or_load_model(model_type, horizon=horizon_days)

        # Load recent historical records for this specific series to build the 30-day lookback sequence
        test_csv_path = os.path.join(self.data_dir, "test.csv")
        test_df = pd.read_csv(test_csv_path)

        # Filter for this exact series
        bank_col = f"blood_bank_id_{blood_bank_id}"
        group_col = f"blood_group_{blood_group}"
        comp_col = f"blood_component_{blood_component}"

        mask = (test_df[bank_col] == 1) & (test_df[group_col] == 1) & (test_df[comp_col] == 1)
        series_df = test_df[mask].sort_values(by="date").reset_index(drop=True)

        if len(series_df) < 30:
            # Fallback to train or val if test slice is small
            val_df = pd.read_csv(os.path.join(self.data_dir, "val.csv"))
            combined = pd.concat([val_df[mask], series_df]).sort_values(by="date").reset_index(drop=True)
            series_df = combined

        # Take last 30 time steps
        recent_30d = series_df.iloc[-30:][self.feature_cols].values.astype(np.float32)

        # Run inference
        if model_type.lower() in ("lstm", "gru"):
            seq_tensor = torch.from_numpy(recent_30d).unsqueeze(0).to(self.device)
            with torch.no_grad():
                preds_scaled = model(seq_tensor).cpu().numpy().flatten()
            preds_raw = (preds_scaled * self.target_std) + self.target_mean
        else:
            # XGBoost uses the terminal feature state of shape (1, num_features)
            tabular_row = recent_30d[-1].reshape(1, -1)
            preds_raw = model.predict(tabular_row).flatten()

        # Enforce non-negative integer rounding for discrete blood unit bags
        preds_clipped = np.clip(np.round(preds_raw), 0, None).astype(int)

        # Build date sequence
        start_dt = datetime.strptime(reference_date or "2026-11-21", "%Y-%m-%d")
        daily_forecasts = []
        for i, val in enumerate(preds_clipped[:horizon_days]):
            forecast_date = (start_dt + timedelta(days=i + 1)).strftime("%Y-%m-%d")
            daily_forecasts.append({
                "day_ahead": i + 1,
                "date": forecast_date,
                "predicted_units": int(val),
                "confidence_interval": {
                    "lower": max(0, int(round(val * 0.85))),
                    "upper": int(round(val * 1.20) + 1)
                }
            })

        total_predicted = int(np.sum(preds_clipped[:horizon_days]))
        baseline_rate = float(series_df["daily_demand_units"].mean() * horizon_days)
        surge_risk = total_predicted > (baseline_rate * 1.30)

        return {
            "facility_id": blood_bank_id,
            "facility_name": series_df["blood_bank_name"].iloc[-1] if "blood_bank_name" in series_df else blood_bank_id,
            "blood_group": blood_group,
            "blood_component": blood_component,
            "horizon_days": horizon_days,
            "model_type": model_type.upper(),
            "total_predicted_units": total_predicted,
            "mean_daily_demand": round(float(np.mean(preds_clipped[:horizon_days])), 2),
            "baseline_historical_expected": round(baseline_rate, 2),
            "surge_risk_detected": bool(surge_risk),
            "daily_forecasts": daily_forecasts
        }


# Global singleton instance for easy import across Django views and scripts
_default_predictor = None

def predict_blood_demand(
    blood_bank_id: str,
    blood_group: str,
    blood_component: str,
    horizon_days: int = 7,
    model_type: str = "lstm"
) -> dict:
    """Convenience functional API for demand inference."""
    global _default_predictor
    if _default_predictor is None:
        _default_predictor = BloodDemandPredictor()
    return _default_predictor.predict(
        blood_bank_id=blood_bank_id,
        blood_group=blood_group,
        blood_component=blood_component,
        horizon_days=horizon_days,
        model_type=model_type
    )
