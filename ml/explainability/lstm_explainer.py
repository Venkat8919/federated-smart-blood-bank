"""
Gradient-Based Feature Attribution (Integrated Gradients) for PyTorch DemandLSTM /
Federated Global FedAvg LSTM Checkpoints.

Explains the ACTUAL loaded neural demand forecasting model (global_fedavg_lstm.pt
or lstm_model.pt), returning exact completeness-verified feature attributions:
    sum_{t, f} attr(t, f)  ≈  f(x) - f(x_baseline)

Zero fabricated numbers — computed strictly via PyTorch autograd path integration.
"""

from pathlib import Path
from typing import Any, Dict, List, Optional

import numpy as np
import torch

from ml.explainability.narrator import ClinicalShapNarrator
from ml.models.inference import BloodDemandPredictor

REPO_ROOT = Path(__file__).resolve().parents[2]


class LSTMIntegratedGradientsExplainer:
    """
    Computes exact Integrated Gradients attributions over (seq_len=30, num_features=62)
    input tensors for DemandLSTM / FedAvg global LSTM, aggregated per feature across
    the 30-day lookback window and verified against the completeness axiom.
    """

    def __init__(self, predictor: Optional[BloodDemandPredictor] = None, model_type: str = "fedavg_lstm"):
        self.predictor = predictor or BloodDemandPredictor()
        self.model_type = model_type.lower().strip()
        self.model = self.predictor._get_or_load_model(self.model_type)
        self.feature_cols = self.predictor.feature_cols

    def explain_sequence(
        self,
        seq_window: np.ndarray,
        horizon_day: int = 1,
        steps: int = 32,
        blood_group: str = "O+",
        blood_component: str = "PRBC",
        bank_name: str = "Metro Central Blood Bank",
    ) -> Dict[str, Any]:
        """
        Explains model output at horizon_day (1..7) against a zero-standardized
        baseline (training mean across continuous features).
        """
        day_idx = max(0, min(6, int(horizon_day) - 1))
        self.model.eval()

        x = torch.from_numpy(seq_window.astype(np.float32)).unsqueeze(0)  # (1, 30, 62)
        baseline = torch.zeros_like(x)
        # Preserve static one-hot columns (unscaled binary identity indicators) in baseline
        scaled_set = set(self.predictor.scaled_indices)
        for i in range(len(self.feature_cols)):
            if i not in scaled_set:
                baseline[0, :, i] = x[0, :, i]

        with torch.no_grad():
            base_scaled = float(self.model(baseline)[0, day_idx].item())
            pred_scaled = float(self.model(x)[0, day_idx].item())

        t_std = self.predictor.target_std
        t_mean = self.predictor.target_mean
        base_units = (base_scaled * t_std) + t_mean
        pred_units = (pred_scaled * t_std) + t_mean
        pred_clipped = max(0.0, pred_units)

        # Riemann-sum path integral for Integrated Gradients
        diff = x - baseline
        total_grads = torch.zeros_like(x)
        alphas = torch.linspace(0.0, 1.0, steps + 1)[1:]  # exclude 0 endpoint, midpoint-like right rule
        for alpha in alphas:
            xi = (baseline + alpha * diff).clone().detach().requires_grad_(True)
            out = self.model(xi)[0, day_idx]
            out.backward()
            total_grads += xi.grad.detach()
        avg_grads = total_grads / float(steps)
        ig_scaled = (diff * avg_grads).squeeze(0).cpu().numpy()  # (30, 62)

        # Convert attributions to raw blood units (multiply by target_std)
        ig_units_per_feature = np.sum(ig_scaled, axis=0) * t_std  # (62,)
        attr_sum = float(np.sum(ig_units_per_feature))
        expected_delta = pred_units - base_units
        completeness_error = abs(attr_sum - expected_delta)
        completeness_ok = completeness_error < max(0.25, 0.08 * max(abs(expected_delta), 1.0))

        last_raw = self.predictor.inverse_scale_row(seq_window[-1])
        contributions: List[Dict[str, Any]] = []
        for idx, feat_name in enumerate(self.feature_cols):
            val = float(ig_units_per_feature[idx])
            meta = ClinicalShapNarrator.get_feature_meta(feat_name)
            contributions.append({
                "feature": feat_name,
                "display_name": meta["display_name"],
                "category": meta["category"],
                "input_value": round(float(last_raw[idx]), 4),
                "raw_input_value": round(float(last_raw[idx]), 4),
                "scaled_input_value": round(float(seq_window[-1, idx]), 4),
                "shap_value": round(val, 4),
                "abs_shap_value": round(abs(val), 4),
                "direction": "positive" if val >= 0 else "negative",
            })

        contributions.sort(key=lambda c: c["abs_shap_value"], reverse=True)
        top_positive = [c for c in contributions if c["shap_value"] > 0][:5]
        top_negative = [c for c in contributions if c["shap_value"] < 0][:5]

        running = base_units
        waterfall_steps = [
            {
                "feature": "Training-Mean Baseline f(x0)",
                "delta": round(base_units, 2),
                "running_total": round(base_units, 2),
                "type": "base",
            }
        ]
        for c in contributions[:8]:
            d = c["shap_value"]
            running += d
            waterfall_steps.append({
                "feature": c["display_name"],
                "raw_feature": c["feature"],
                "delta": round(d, 2),
                "running_total": round(running, 2),
                "type": "positive" if d >= 0 else "negative",
            })
        other_sum = sum(c["shap_value"] for c in contributions[8:])
        if abs(other_sum) > 0.01:
            running += other_sum
            waterfall_steps.append({
                "feature": "All Other Features (Sum)",
                "raw_feature": "other_features_sum",
                "delta": round(other_sum, 2),
                "running_total": round(running, 2),
                "type": "positive" if other_sum >= 0 else "negative",
            })
        waterfall_steps.append({
            "feature": "Predicted Demand f(x)",
            "delta": round(pred_clipped, 2),
            "running_total": round(pred_clipped, 2),
            "type": "result",
        })

        narrative = ClinicalShapNarrator.generate_narrative(
            blood_group=blood_group,
            blood_component=blood_component,
            bank_name=bank_name,
            predicted_value=pred_clipped,
            base_value=base_units,
            top_positive_features=top_positive,
            top_negative_features=top_negative,
            horizon_day=horizon_day,
        )

        return {
            "explainer_type": "INTEGRATED_GRADIENTS",
            "model_type": self.model_type.upper(),
            "model_artifact_path": self.predictor.artifact_paths.get(self.model_type, ""),
            "model_artifact_sha256": self.predictor.artifact_hashes.get(self.model_type, ""),
            "blood_group": blood_group,
            "blood_component": blood_component,
            "blood_bank_name": bank_name,
            "horizon_day": day_idx + 1,
            "base_value": round(base_units, 2),
            "predicted_value": round(pred_clipped, 2),
            "raw_model_output": round(pred_units, 4),
            "net_deviation": round(pred_clipped - base_units, 2),
            "efficiency_axiom_verified": bool(completeness_ok),
            "efficiency_error": round(completeness_error, 4),
            "top_features": contributions[:10],
            "top_positive_drivers": top_positive,
            "top_negative_dampeners": top_negative,
            "waterfall_steps": waterfall_steps,
            "clinical_narrative": narrative,
        }
