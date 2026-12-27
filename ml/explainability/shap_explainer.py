"""
Explainable AI (XAI) Engine using SHAP (TreeExplainer) for XGBoost
and Integrated Gradients delegation for DemandLSTM / FedAvg Global LSTM.

Fixes applied in Phase 3:
- Absolute repo-root-relative paths (works from backend/ or repo root).
- Proper feature scaling via feature_scaler.pkl for all scenario perturbations
  (previously raw values like elective_surgeries=10 were written into scaled columns!).
- Reports both raw_input_value (clinical units) and scaled_input_value.
- Honest bank mapping disclosure (matched_reference_bank + bank_mapping_note).
- Exact efficiency axiom error reported alongside boolean flag.
- Regenerable plots reflecting corrected net_gap_lag1 label.
"""

import json
import os
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional

import joblib
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import shap

PROJECT_ROOT = Path(__file__).resolve().parents[2]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from ml.explainability.narrator import ClinicalShapNarrator
from ml.models.inference import (
    BLOOD_GROUP_MAP,
    COMPONENT_MAP,
    compute_file_sha256,
)


class BloodDemandShapExplainer:
    """
    Production SHAP Explainer for multi-output XGBoost Demand Models.
    """
    _instance = None

    def __init__(
        self,
        model_path: Optional[str] = None,
        metadata_path: Optional[str] = None,
        test_data_path: Optional[str] = None,
        scaler_path: Optional[str] = None,
    ):
        if model_path is None:
            cfg_path = PROJECT_ROOT / "ml" / "models" / "checkpoints" / "model_config.json"
            resolved = PROJECT_ROOT / "ml" / "models" / "checkpoints" / "xgboost_model.pkl"
            if cfg_path.exists():
                try:
                    with open(cfg_path, "r", encoding="utf-8") as cf:
                        cfg = json.load(cf)
                    rel = cfg.get("models", {}).get("xgboost", {}).get("active_versioned_path")
                    if rel and (PROJECT_ROOT / rel).exists():
                        resolved = PROJECT_ROOT / rel
                except (OSError, json.JSONDecodeError):
                    pass
            self.model_path = str(resolved)
        else:
            self.model_path = model_path
        self.metadata_path = metadata_path or str(PROJECT_ROOT / "ml" / "data" / "processed" / "metadata.json")
        self.test_data_path = test_data_path or str(PROJECT_ROOT / "ml" / "data" / "processed" / "test.csv")
        self.scaler_path = scaler_path or str(PROJECT_ROOT / "ml" / "data" / "processed" / "feature_scaler.pkl")

        with open(self.metadata_path, "r") as f:
            self.metadata = json.load(f)
        self.feature_columns: List[str] = self.metadata["feature_columns"]
        self.scaled_cols: List[str] = self.metadata["scaled_continuous_features"]
        self.col_to_idx: Dict[str, int] = {c: i for i, c in enumerate(self.feature_columns)}
        self.scaled_indices: List[int] = [self.col_to_idx[c] for c in self.scaled_cols]
        self.scaled_pos: Dict[str, int] = {c: i for i, c in enumerate(self.scaled_cols)}
        self.target_mean = float(self.metadata["target_mean_train"])
        self.target_std = float(self.metadata["target_std_train"])

        if not os.path.exists(self.scaler_path):
            raise FileNotFoundError(f"Feature scaler not found at: {self.scaler_path}")
        self.feature_scaler = joblib.load(self.scaler_path)
        self._mean_vec = np.asarray(self.feature_scaler.mean_, dtype=np.float64)
        self._scale_vec = np.asarray(self.feature_scaler.scale_, dtype=np.float64)

        if not os.path.exists(self.model_path):
            raise FileNotFoundError(f"Trained model checkpoint not found at: {self.model_path}")
        self.multi_model = joblib.load(self.model_path)
        self.artifact_sha256 = compute_file_sha256(self.model_path)

        self.explainers: Dict[int, shap.TreeExplainer] = {}
        for day_idx, estimator in enumerate(self.multi_model.estimators_):
            self.explainers[day_idx] = shap.TreeExplainer(estimator)

        self._background_df: Optional[pd.DataFrame] = None
        self._global_importance_cache: Dict[tuple, Dict[str, Any]] = {}

    @classmethod
    def get_instance(cls):
        if cls._instance is None:
            cls._instance = cls()
        return cls._instance

    @property
    def background_df(self) -> pd.DataFrame:
        if self._background_df is None:
            if os.path.exists(self.test_data_path):
                self._background_df = pd.read_csv(self.test_data_path)
            else:
                raise FileNotFoundError(f"Test data not found at {self.test_data_path}")
        return self._background_df

    def _inverse_scale_vec(self, x_scaled: np.ndarray) -> np.ndarray:
        raw = x_scaled.astype(np.float64).copy()
        raw[self.scaled_indices] = (raw[self.scaled_indices] * self._scale_vec) + self._mean_vec
        return raw

    def _scale_raw_vec(self, x_raw: np.ndarray) -> np.ndarray:
        scaled = x_raw.astype(np.float64).copy()
        scaled[self.scaled_indices] = (scaled[self.scaled_indices] - self._mean_vec) / self._scale_vec
        return scaled.astype(np.float32)

    def get_global_feature_importance(self, horizon_day: int = 1, sample_size: int = 400) -> Dict[str, Any]:
        if int(horizon_day) < 1 or int(horizon_day) > 7:
            raise ValueError(f"horizon_day must be between 1 and 7 (got {horizon_day}).")
        day_idx = int(horizon_day) - 1
        effective_n = min(int(sample_size), len(self.background_df))
        cache_key = (day_idx, effective_n)
        if cache_key in self._global_importance_cache:
            return self._global_importance_cache[cache_key]

        explainer = self.explainers[day_idx]
        estimator = self.multi_model.estimators_[day_idx]
        sample_df = self.background_df.sample(effective_n, random_state=42)
        X_sample = sample_df[self.feature_columns].values.astype(np.float32)

        shap_matrix = explainer.shap_values(X_sample)
        base_expected = float(np.squeeze(explainer.expected_value))
        preds = estimator.predict(X_sample)
        sample_errors = np.abs(base_expected + np.sum(shap_matrix, axis=1, dtype=np.float64) - preds)
        mean_eff_err = float(np.mean(sample_errors))
        max_eff_err = float(np.max(sample_errors))

        mean_abs_shap = np.mean(np.abs(shap_matrix), axis=0)
        total_attribution = float(np.sum(mean_abs_shap)) or 1.0
        ranked_indices = np.argsort(mean_abs_shap)[::-1]

        ranked_features = []
        for rank, idx in enumerate(ranked_indices, start=1):
            feat_name = self.feature_columns[idx]
            meta = ClinicalShapNarrator.get_feature_meta(feat_name)
            mean_impact = float(mean_abs_shap[idx])
            mean_dir = float(np.mean(shap_matrix[:, idx]))
            ranked_features.append({
                "rank": rank,
                "feature": feat_name,
                "display_name": meta["display_name"],
                "category": meta["category"],
                "mean_abs_shap": round(mean_impact, 4),
                "relative_importance": round(mean_impact / total_attribution, 4),
                "dominant_direction": "positive" if mean_dir >= 0 else "negative",
                "description": meta["description"],
            })

        result = {
            "explainer_type": "TREE_EXPLAINER",
            "model_type": "XGBOOST",
            "model_artifact_sha256": self.artifact_sha256,
            "horizon_day": day_idx + 1,
            "horizon_label": f"Day {day_idx + 1} Forecast",
            "base_expected_demand": round(base_expected, 2),
            "base_expected_demand_raw": round(base_expected, 6),
            "total_features_evaluated": len(self.feature_columns),
            "sample_size_evaluated": len(sample_df),
            "mean_efficiency_error": round(mean_eff_err, 8),
            "max_efficiency_error": round(max_eff_err, 8),
            "efficiency_axiom_verified": bool(max_eff_err < 1e-3),
            "dataset_label": "SYNTHETIC_BENCHMARK",
            "top_features": ranked_features[:15],
            "all_features": ranked_features,
        }
        self._global_importance_cache[cache_key] = result
        return result

    def explain_instance(
        self,
        X_vector: np.ndarray,
        horizon_day: int = 1,
        blood_group: str = "O+",
        blood_component: str = "PRBC",
        bank_name: str = "Metro Central Blood Bank",
        matched_reference_bank: str = "BB-METRO-01",
        bank_mapping_note: str = "",
        scenario_params: Optional[Dict[str, Any]] = None,
    ) -> Dict[str, Any]:
        day_idx = max(0, min(6, int(horizon_day) - 1))
        explainer = self.explainers[day_idx]
        estimator = self.multi_model.estimators_[day_idx]

        X_vector = np.asarray(X_vector, dtype=np.float32)
        if X_vector.ndim == 1:
            X_vector = X_vector.reshape(1, -1)

        X_raw = self._inverse_scale_vec(X_vector[0])

        shap_values_raw = explainer.shap_values(X_vector)[0]
        base_val = float(np.squeeze(explainer.expected_value))
        predicted_val = float(estimator.predict(X_vector)[0])
        predicted_clipped = max(0.0, predicted_val)

        shap_sum = float(np.sum(shap_values_raw.astype(np.float64)))
        expected_delta = predicted_val - base_val
        reconstructed = base_val + shap_sum
        efficiency_err = abs(reconstructed - predicted_val)
        relative_err = efficiency_err / max(abs(expected_delta), 1e-6)

        contributions = []
        for idx, feat_name in enumerate(self.feature_columns):
            shap_val = float(shap_values_raw[idx])
            raw_val = float(X_raw[idx])
            scaled_val = float(X_vector[0, idx])
            meta = ClinicalShapNarrator.get_feature_meta(feat_name)
            contributions.append({
                "feature": feat_name,
                "display_name": meta["display_name"],
                "category": meta["category"],
                "input_value": round(raw_val, 4),
                "raw_input_value": round(raw_val, 4),
                "scaled_input_value": round(scaled_val, 4),
                "shap_value": round(shap_val, 4),
                "abs_shap_value": round(abs(shap_val), 4),
                "direction": "positive" if shap_val >= 0 else "negative",
            })

        contributions.sort(key=lambda x: x["abs_shap_value"], reverse=True)
        top_positive = [c for c in contributions if c["shap_value"] > 0][:5]
        top_negative = [c for c in contributions if c["shap_value"] < 0][:5]

        running_total = base_val
        waterfall_steps = [
            {
                "feature": "Baseline Mean E[f(x)]",
                "delta": round(base_val, 2),
                "running_total": round(base_val, 2),
                "type": "base",
            }
        ]
        for c in contributions[:8]:
            delta = c["shap_value"]
            running_total += delta
            waterfall_steps.append({
                "feature": c["display_name"],
                "raw_feature": c["feature"],
                "delta": round(delta, 2),
                "running_total": round(running_total, 2),
                "type": "positive" if delta >= 0 else "negative",
            })
        other_shap = sum(c["shap_value"] for c in contributions[8:])
        if abs(other_shap) > 0.01:
            running_total += other_shap
            waterfall_steps.append({
                "feature": "All Other Features (Sum)",
                "raw_feature": "other_features_sum",
                "delta": round(other_shap, 2),
                "running_total": round(running_total, 2),
                "type": "positive" if other_shap >= 0 else "negative",
            })
        waterfall_steps.append({
            "feature": "Predicted Demand f(x)",
            "delta": round(predicted_clipped, 2),
            "running_total": round(predicted_clipped, 2),
            "type": "result",
        })

        narrative = ClinicalShapNarrator.generate_narrative(
            blood_group=blood_group,
            blood_component=blood_component,
            bank_name=bank_name,
            predicted_value=predicted_clipped,
            base_value=base_val,
            top_positive_features=top_positive,
            top_negative_features=top_negative,
            horizon_day=day_idx + 1,
        )

        return {
            "explainer_type": "TREE_EXPLAINER",
            "model_type": "XGBOOST",
            "model_artifact_path": self.model_path,
            "model_artifact_sha256": self.artifact_sha256,
            "matched_reference_bank": matched_reference_bank,
            "bank_mapping_note": bank_mapping_note,
            "blood_group": blood_group,
            "blood_component": blood_component,
            "blood_bank_name": bank_name,
            "horizon_day": day_idx + 1,
            "base_value": round(base_val, 2),
            "base_value_raw": round(base_val, 6),
            "predicted_value": round(predicted_clipped, 2),
            "raw_model_output": round(predicted_val, 6),
            "expected_delta": round(expected_delta, 6),
            "attribution_sum": round(shap_sum, 6),
            "net_deviation": round(predicted_val - base_val, 2),
            "efficiency_axiom_verified": bool(efficiency_err <= 1e-4),
            "efficiency_error": round(efficiency_err, 8),
            "relative_efficiency_error": round(relative_err, 8),
            "completeness_tolerance": 1e-4,
            "baseline_description": "TreeSHAP tree_path_dependent expected model output E[f(x)].",
            "all_features_count": len(self.feature_columns),
            "scenario_params": scenario_params or {},
            "top_features": contributions[:10],
            "top_positive_drivers": top_positive,
            "top_negative_dampeners": top_negative,
            "waterfall_steps": waterfall_steps,
            "clinical_narrative": narrative,
        }

    def explain_scenario(
        self,
        blood_bank_id: str = "BB-METRO-01",
        blood_group: str = "O+",
        blood_component: str = "PRBC",
        horizon_day: int = 1,
        surge_active: bool = False,
        dengue_surge: bool = False,
        elective_surgeries: Optional[int] = None,
        model_type: str = "xgboost",
        ig_steps: int = 256,
        ig_quadrature: str = "gauss_legendre",
    ) -> Dict[str, Any]:
        """
        Applies perturbations strictly in RAW clinical units, recomputes derived
        interaction features, then transforms back via feature_scaler.pkl.
        Supports model_type='xgboost' (TreeExplainer) and 'fedavg_lstm'/'lstm'
        (Integrated Gradients on actual PyTorch checkpoint).
        """
        norm_group = BLOOD_GROUP_MAP.get(blood_group.replace(" ", "+"), blood_group.replace(" ", "+"))
        norm_comp = COMPONENT_MAP.get(blood_component.upper(), blood_component.upper())

        bank_names = {
            "BB-METRO-01": "Metro Central Blood Bank",
            "BB-HERITAGE-02": "Heritage Regional Blood Bank",
            "BB-APEX-03": "Apex Regional Transfusion Center",
        }

        df = self.background_df
        bank_col = f"blood_bank_id_{blood_bank_id}"
        matched_bank = blood_bank_id
        bank_note = "Exact benchmark series match."
        if bank_col not in df.columns:
            matched_bank = "BB-METRO-01"
            bank_col = "blood_bank_id_BB-METRO-01"
            bank_note = (
                f"Blood bank '{blood_bank_id}' has no direct synthetic client profile; "
                f"mapped to reference profile '{matched_bank}'."
            )
        bank_name = bank_names.get(matched_bank, f"Blood Bank {blood_bank_id}")

        group_col = f"blood_group_{norm_group}"
        if group_col not in df.columns:
            raise ValueError(f"Unknown blood group '{blood_group}'.")

        comp_col = f"blood_component_{norm_comp}"
        if comp_col not in df.columns:
            raise ValueError(f"Unknown blood component '{blood_component}'.")

        filtered = df[(df[bank_col] == 1) & (df[group_col] == 1) & (df[comp_col] == 1)].sort_values("date")
        if len(filtered) > 0:
            sample_row = filtered.iloc[-1].copy()
        else:
            sample_row = df.iloc[0].copy()
            for c in self.feature_columns:
                if c.startswith("blood_bank_id_"):
                    sample_row[c] = 1 if c == bank_col else 0
                elif c.startswith("blood_group_"):
                    sample_row[c] = 1 if c == group_col else 0
                elif c.startswith("blood_component_"):
                    sample_row[c] = 1 if c == comp_col else 0

        # Convert scaled row -> RAW clinical units BEFORE applying perturbations!
        raw_vec = self._inverse_scale_vec(sample_row[self.feature_columns].values.astype(np.float32))
        idx = self.col_to_idx

        if surge_active:
            raw_vec[idx["emergency_code_red_count"]] = max(raw_vec[idx["emergency_code_red_count"]], 5.0)
            raw_vec[idx["demand_lag_1"]] = max(raw_vec[idx["demand_lag_1"]], 8.0)
            raw_vec[idx["roll_mean_7d"]] = max(raw_vec[idx["roll_mean_7d"]], 7.0)
            raw_vec[idx["net_gap_lag1"]] = raw_vec[idx["supply_lag_1"]] - raw_vec[idx["demand_lag_1"]]

        if dengue_surge and norm_comp in ("PLATELETS", "WHOLE_BLOOD"):
            # Keep dengue_epidemic_index strictly within the [0.0, 1.0] training domain.
            raw_vec[idx["dengue_epidemic_index"]] = min(
                1.0, max(raw_vec[idx["dengue_epidemic_index"]], 0.90)
            )
            is_plt = 1.0 if norm_comp == "PLATELETS" else 0.0
            raw_vec[idx["platelet_dengue_surge"]] = raw_vec[idx["dengue_epidemic_index"]] * is_plt

        if elective_surgeries is not None:
            raw_vec[idx["scheduled_elective_surgeries"]] = max(0.0, float(elective_surgeries))

        # Re-scale strictly via fitted training feature_scaler.pkl
        X_scaled = self._scale_raw_vec(raw_vec)
        scenario_params = {
            "blood_bank_id": blood_bank_id,
            "blood_group": norm_group,
            "blood_component": norm_comp,
            "horizon_day": int(horizon_day),
            "surge_active": bool(surge_active),
            "dengue_surge": bool(dengue_surge),
            "elective_surgeries": elective_surgeries,
            "model_type": model_type.lower(),
            "scaling_applied": "feature_scaler.pkl (StandardScaler fitted on train split)",
        }

        mt = model_type.lower().strip()
        if mt in ("fedavg_lstm", "lstm", "gru"):
            from ml.explainability.lstm_explainer import LSTMIntegratedGradientsExplainer
            from ml.models.inference import get_default_predictor

            predictor = get_default_predictor()
            seq_w, _, _, _, _, _, _, _, _ = predictor._resolve_series(matched_bank, norm_group, norm_comp)
            seq_w = seq_w.copy()
            seq_w[-1] = X_scaled
            ig_expl = LSTMIntegratedGradientsExplainer(predictor=predictor, model_type=mt)
            res = ig_expl.explain_sequence(
                seq_window=seq_w,
                horizon_day=horizon_day,
                steps=ig_steps,
                quadrature=ig_quadrature,
                blood_group=norm_group,
                blood_component=norm_comp,
                bank_name=bank_name,
            )
            res["matched_reference_bank"] = matched_bank
            res["bank_mapping_note"] = bank_note
            res["scenario_params"] = scenario_params
            return res

        return self.explain_instance(
            X_vector=X_scaled,
            horizon_day=horizon_day,
            blood_group=norm_group,
            blood_component=norm_comp,
            bank_name=bank_name,
            matched_reference_bank=matched_bank,
            bank_mapping_note=bank_note,
            scenario_params=scenario_params,
        )

    def generate_all_plots(
        self,
        output_dir: Optional[str] = None,
        sample_size: int = 300,
        horizon_day: int = 1,
    ) -> Dict[str, str]:
        output_dir = output_dir or str(PROJECT_ROOT / "ml" / "explainability" / "plots")
        os.makedirs(output_dir, exist_ok=True)
        day_idx = max(0, min(6, int(horizon_day) - 1))
        explainer = self.explainers[day_idx]

        sample_df = self.background_df.sample(min(sample_size, len(self.background_df)), random_state=42)
        X_sample = sample_df[self.feature_columns].values.astype(np.float32)
        shap_values = explainer(X_sample)
        display_names = [ClinicalShapNarrator.get_feature_meta(f)["display_name"] for f in self.feature_columns]

        # 1. Beeswarm
        plt.figure(figsize=(10, 7))
        shap.summary_plot(shap_values.values, X_sample, feature_names=display_names, max_display=15, show=False)
        plt.title(f"SHAP Summary (Beeswarm) - Day {day_idx + 1} XGBoost Demand Forecast (Synthetic Test)", fontsize=11, fontweight="bold", pad=12)
        plt.tight_layout()
        beeswarm_path = os.path.join(output_dir, "shap_summary_beeswarm.png")
        plt.savefig(beeswarm_path, dpi=300)
        plt.close()

        # 2. Global bar
        mean_abs = np.mean(np.abs(shap_values.values), axis=0)
        top_k = 15
        top_indices = np.argsort(mean_abs)[-top_k:]
        plt.figure(figsize=(10, 6.5))
        y_pos = np.arange(top_k)
        plt.barh(y_pos, mean_abs[top_indices], color="#e11d48", align="center", height=0.7)
        plt.yticks(y_pos, [display_names[i] for i in top_indices], fontsize=9)
        plt.xlabel("Mean |SHAP Value| (Average Impact on Predicted Blood Units)", fontsize=10, fontweight="bold")
        plt.title(f"Global Feature Importance - Top {top_k} Drivers (Day {day_idx + 1}, XGBoost)", fontsize=11, fontweight="bold", pad=12)
        plt.grid(axis="x", linestyle="--", alpha=0.5)
        plt.tight_layout()
        bar_path = os.path.join(output_dir, "shap_global_bar.png")
        plt.savefig(bar_path, dpi=300)
        plt.close()

        # 3. Waterfall
        plt.figure(figsize=(9, 6))
        single_expl = shap.Explanation(
            values=shap_values.values[0],
            base_values=shap_values.base_values[0],
            data=X_sample[0],
            feature_names=display_names,
        )
        shap.plots.waterfall(single_expl, max_display=10, show=False)
        plt.title("SHAP Waterfall: Step-by-Step Attribution (Scaled Input Features)", fontsize=11, fontweight="bold", pad=12)
        plt.tight_layout()
        waterfall_path = os.path.join(output_dir, "shap_waterfall_example.png")
        plt.savefig(waterfall_path, dpi=300)
        plt.close()

        return {
            "beeswarm_plot": beeswarm_path,
            "bar_plot": bar_path,
            "waterfall_plot": waterfall_path,
        }
