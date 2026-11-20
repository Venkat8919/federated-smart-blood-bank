"""
Explainable AI (XAI) Engine using SHAP for Blood Demand Forecasting.

Integrates TreeExplainer with trained multi-output XGBoost demand models
to compute mathematically exact Shapley values.

Provides:
1. Global feature importance and ranking.
2. Local (individual prediction) feature attributions.
3. SHAP summary beeswarm and bar visualizations.
4. Step-by-step waterfall attributions.
5. Clinical natural language explanations.
"""

import os
import sys
import json
import joblib
from typing import Dict, List, Tuple, Any, Optional
import numpy as np
import pandas as pd
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import shap

PROJECT_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "../.."))
if PROJECT_ROOT not in sys.path:
    sys.path.insert(0, PROJECT_ROOT)

from ml.explainability.narrator import ClinicalShapNarrator, FEATURE_METADATA


class BloodDemandShapExplainer:
    """
    Production SHAP Explainer for Blood Demand Prediction.
    """
    _instance = None

    def __init__(
        self,
        model_path: str = "ml/models/checkpoints/xgboost_model.pkl",
        metadata_path: str = "ml/data/processed/metadata.json",
        test_data_path: str = "ml/data/processed/test.csv"
    ):
        self.model_path = model_path
        self.metadata_path = metadata_path
        self.test_data_path = test_data_path

        # Load metadata
        with open(metadata_path, "r") as f:
            self.metadata = json.load(f)
        self.feature_columns = self.metadata["feature_columns"]
        self.target_mean = self.metadata["target_mean_train"]
        self.target_std = self.metadata["target_std_train"]

        # Load trained multi-output XGBoost model
        if not os.path.exists(model_path):
            raise FileNotFoundError(f"Trained model checkpoint not found at: {model_path}")
        self.multi_model = joblib.load(model_path)

        # Cache TreeExplainer instances for each horizon day (0 to 6 -> Day 1 to Day 7)
        self.explainers: Dict[int, shap.TreeExplainer] = {}
        for day_idx, estimator in enumerate(self.multi_model.estimators_):
            self.explainers[day_idx] = shap.TreeExplainer(estimator)

        # Lazy cache for background sample
        self._background_df = None
        self._global_importance_cache: Dict[int, Dict[str, Any]] = {}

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

    def get_global_feature_importance(
        self,
        horizon_day: int = 1,
        sample_size: int = 400
    ) -> Dict[str, Any]:
        """
        Calculates global feature importance as mean absolute SHAP values:
        I_j = (1/N) * sum(|phi_{i,j}|)
        """
        day_idx = max(0, min(6, horizon_day - 1))

        if day_idx in self._global_importance_cache:
            return self._global_importance_cache[day_idx]

        explainer = self.explainers[day_idx]
        sample_df = self.background_df.sample(min(sample_size, len(self.background_df)), random_state=42)
        X_sample = sample_df[self.feature_columns].values

        shap_matrix = explainer.shap_values(X_sample)  # Shape: (N, num_features)
        mean_abs_shap = np.mean(np.abs(shap_matrix), axis=0)

        total_attribution = np.sum(mean_abs_shap)
        if total_attribution == 0:
            total_attribution = 1.0

        ranked_indices = np.argsort(mean_abs_shap)[::-1]

        ranked_features = []
        for rank, idx in enumerate(ranked_indices, start=1):
            feat_name = self.feature_columns[idx]
            meta = ClinicalShapNarrator.get_feature_meta(feat_name)
            mean_impact = float(mean_abs_shap[idx])
            rel_importance = float(mean_impact / total_attribution)

            # Determine dominant direction across the sample
            mean_directional_shap = float(np.mean(shap_matrix[:, idx]))
            dominant_direction = "positive" if mean_directional_shap >= 0 else "negative"

            ranked_features.append({
                "rank": rank,
                "feature": feat_name,
                "display_name": meta["display_name"],
                "category": meta["category"],
                "mean_abs_shap": round(mean_impact, 4),
                "relative_importance": round(rel_importance, 4),
                "dominant_direction": dominant_direction,
                "description": meta["description"]
            })

        base_expected_value = float(np.squeeze(explainer.expected_value))

        result = {
            "horizon_day": horizon_day,
            "horizon_label": f"Day {horizon_day} Forecast",
            "base_expected_demand": round(base_expected_value, 2),
            "total_features_evaluated": len(self.feature_columns),
            "sample_size_evaluated": len(sample_df),
            "top_features": ranked_features[:15],
            "all_features": ranked_features
        }

        self._global_importance_cache[day_idx] = result
        return result

    def explain_instance(
        self,
        X_vector: np.ndarray,
        horizon_day: int = 1,
        blood_group: str = "O+",
        blood_component: str = "PRBC",
        bank_name: str = "Metro Central Blood Bank"
    ) -> Dict[str, Any]:
        """
        Explains an individual prediction with exact additive Shapley values.
        """
        day_idx = max(0, min(6, horizon_day - 1))
        explainer = self.explainers[day_idx]
        estimator = self.multi_model.estimators_[day_idx]

        if X_vector.ndim == 1:
            X_vector = X_vector.reshape(1, -1)

        # 1. Compute exact SHAP values
        shap_values_raw = explainer.shap_values(X_vector)[0]  # Shape: (62,)
        base_val = float(np.squeeze(explainer.expected_value))

        # 2. Compute exact model prediction
        predicted_val = float(estimator.predict(X_vector)[0])
        predicted_clipped = max(0.0, predicted_val)

        # Verify efficiency axiom: sum(shap) + base ~= predicted
        shap_sum = float(np.sum(shap_values_raw))
        reconstructed = base_val + shap_sum

        # 3. Rank features by magnitude of attribution
        contributions = []
        for idx, feat_name in enumerate(self.feature_columns):
            shap_val = float(shap_values_raw[idx])
            feat_val = float(X_vector[0, idx])
            meta = ClinicalShapNarrator.get_feature_meta(feat_name)

            contributions.append({
                "feature": feat_name,
                "display_name": meta["display_name"],
                "category": meta["category"],
                "input_value": round(feat_val, 4),
                "shap_value": round(shap_val, 4),
                "abs_shap_value": round(abs(shap_val), 4),
                "direction": "positive" if shap_val >= 0 else "negative"
            })

        # Sort by absolute SHAP attribution
        contributions.sort(key=lambda x: x["abs_shap_value"], reverse=True)

        top_positive = [c for c in contributions if c["shap_value"] > 0][:5]
        top_negative = [c for c in contributions if c["shap_value"] < 0][:5]

        # 4. Construct Waterfall steps for visualization
        running_total = base_val
        waterfall_steps = [
            {
                "feature": "Baseline Mean E[f(x)]",
                "delta": round(base_val, 2),
                "running_total": round(base_val, 2),
                "type": "base"
            }
        ]

        # Take top 8 most influential features for waterfall
        top_waterfall = contributions[:8]
        other_shap = sum(c["shap_value"] for c in contributions[8:])

        for c in top_waterfall:
            delta = c["shap_value"]
            running_total += delta
            waterfall_steps.append({
                "feature": c["display_name"],
                "raw_feature": c["feature"],
                "delta": round(delta, 2),
                "running_total": round(running_total, 2),
                "type": "positive" if delta >= 0 else "negative"
            })

        if abs(other_shap) > 0.01:
            running_total += other_shap
            waterfall_steps.append({
                "feature": "All Other Features (Sum)",
                "raw_feature": "other_features_sum",
                "delta": round(other_shap, 2),
                "running_total": round(running_total, 2),
                "type": "positive" if other_shap >= 0 else "negative"
            })

        waterfall_steps.append({
            "feature": "Predicted Demand f(x)",
            "delta": round(predicted_clipped, 2),
            "running_total": round(predicted_clipped, 2),
            "type": "result"
        })

        # 5. Generate Natural Language Clinical Explanation
        narrative = ClinicalShapNarrator.generate_narrative(
            blood_group=blood_group,
            blood_component=blood_component,
            bank_name=bank_name,
            predicted_value=predicted_clipped,
            base_value=base_val,
            top_positive_features=top_positive,
            top_negative_features=top_negative,
            horizon_day=horizon_day
        )

        return {
            "blood_group": blood_group,
            "blood_component": blood_component,
            "blood_bank_name": bank_name,
            "horizon_day": horizon_day,
            "base_value": round(base_val, 2),
            "predicted_value": round(predicted_clipped, 2),
            "raw_model_output": round(predicted_val, 4),
            "net_deviation": round(predicted_clipped - base_val, 2),
            "efficiency_axiom_verified": bool(abs(reconstructed - predicted_val) < 1e-4),
            "top_features": contributions[:10],
            "top_positive_drivers": top_positive,
            "top_negative_dampeners": top_negative,
            "waterfall_steps": waterfall_steps,
            "clinical_narrative": narrative
        }

    def explain_scenario(
        self,
        blood_bank_id: str = "BB-METRO-01",
        blood_group: str = "O+",
        blood_component: str = "PRBC",
        horizon_day: int = 1,
        surge_active: bool = False,
        dengue_surge: bool = False,
        elective_surgeries: Optional[int] = None
    ) -> Dict[str, Any]:
        """
        Retrieves or constructs a realistic feature vector matching the query scenario,
        modifies scenario parameters, and returns the SHAP explanation.
        """
        group_map = {
            "O_POSITIVE": "O+", "O_NEGATIVE": "O-",
            "A_POSITIVE": "A+", "A_NEGATIVE": "A-",
            "B_POSITIVE": "B+", "B_NEGATIVE": "B-",
            "AB_POSITIVE": "AB+", "AB_NEGATIVE": "AB-",
            "O+": "O+", "O-": "O-",
            "A+": "A+", "A-": "A-",
            "B+": "B+", "B-": "B-",
            "AB+": "AB+", "AB-": "AB-",
        }
        blood_group = group_map.get(blood_group, blood_group).replace(" ", "+")

        comp_map = {
            "PACKED_RED_BLOOD_CELLS": "PRBC",
            "PRBC": "PRBC",
            "PLATELET_CONCENTRATE": "PLATELETS",
            "PLATELETS": "PLATELETS",
            "PLT": "PLATELETS",
            "FRESH_FROZEN_PLASMA": "FFP",
            "FFP": "FFP",
            "WHOLE_BLOOD": "WHOLE_BLOOD",
            "WB": "WHOLE_BLOOD",
            "CRYOPRECIPITATE": "CRYO",
            "CRYO": "CRYO"
        }
        blood_component = comp_map.get(blood_component, blood_component)

        bank_names = {
            "BB-METRO-01": "Metro Central Blood Bank",
            "BB-HERITAGE-02": "Heritage Regional Blood Bank",
            "BB-APEX-03": "Apex Regional Transfusion Center"
        }
        bank_name = bank_names.get(blood_bank_id, f"Blood Bank {blood_bank_id}")

        # Find matching row in background test set
        df = self.background_df
        bank_col = f"blood_bank_id_{blood_bank_id}"
        if bank_col not in df.columns:
            bank_col = "blood_bank_id_BB-METRO-01"

        group_col = f"blood_group_{blood_group}"
        if group_col not in df.columns:
            group_col = "blood_group_O+"

        comp_col = f"blood_component_{blood_component}"
        if comp_col not in df.columns:
            comp_col = "blood_component_PRBC"

        filtered = df[
            (df[bank_col] == 1) &
            (df[group_col] == 1) &
            (df[comp_col] == 1)
        ]

        if len(filtered) > 0:
            sample_row = filtered.iloc[-1].copy()
        else:
            sample_row = df.iloc[0].copy()
            # Set one-hots
            for c in self.feature_columns:
                if c.startswith("blood_bank_id_"):
                    sample_row[c] = 1 if c == bank_col else 0
                elif c.startswith("blood_group_"):
                    sample_row[c] = 1 if c == group_col else 0
                elif c.startswith("blood_component_"):
                    sample_row[c] = 1 if c == comp_col else 0

        # Apply scenario perturbations if requested
        if surge_active:
            sample_row["emergency_code_red_count"] = 5.0
            sample_row["demand_lag_1"] = max(sample_row["demand_lag_1"], 8.0)
            sample_row["roll_mean_7d"] = max(sample_row["roll_mean_7d"], 7.0)

        if dengue_surge and blood_component in ["PLATELETS", "WHOLE_BLOOD"]:
            sample_row["dengue_epidemic_index"] = 4.5
            sample_row["platelet_dengue_surge"] = 12.0

        if elective_surgeries is not None:
            sample_row["scheduled_elective_surgeries"] = float(elective_surgeries)

        X_vector = sample_row[self.feature_columns].values.astype(np.float32)

        return self.explain_instance(
            X_vector=X_vector,
            horizon_day=horizon_day,
            blood_group=blood_group,
            blood_component=blood_component,
            bank_name=bank_name
        )

    def generate_all_plots(
        self,
        output_dir: str = "ml/explainability/plots",
        sample_size: int = 300,
        horizon_day: int = 1
    ) -> Dict[str, str]:
        """
        Renders and saves standard publication-grade SHAP summary plots:
        1. beeswarm plot
        2. feature importance bar plot
        3. waterfall example plot
        """
        os.makedirs(output_dir, exist_ok=True)
        day_idx = max(0, min(6, horizon_day - 1))
        explainer = self.explainers[day_idx]

        sample_df = self.background_df.sample(min(sample_size, len(self.background_df)), random_state=42)
        X_sample = sample_df[self.feature_columns].values

        shap_values = explainer(X_sample)

        # Replace feature names with clean display names
        display_names = [ClinicalShapNarrator.get_feature_meta(f)["display_name"] for f in self.feature_columns]

        # 1. SHAP Beeswarm Summary Plot
        plt.figure(figsize=(10, 7))
        shap.summary_plot(
            shap_values.values,
            X_sample,
            feature_names=display_names,
            max_display=15,
            show=False
        )
        plt.title(f"SHAP Summary (Beeswarm) Plot - Day {horizon_day} Blood Demand Forecast", fontsize=12, fontweight="bold", pad=12)
        plt.tight_layout()
        beeswarm_path = os.path.join(output_dir, "shap_summary_beeswarm.png")
        plt.savefig(beeswarm_path, dpi=300)
        plt.close()

        # 2. Feature Importance Horizontal Bar Plot
        mean_abs = np.mean(np.abs(shap_values.values), axis=0)
        top_k = 15
        top_indices = np.argsort(mean_abs)[-top_k:]

        plt.figure(figsize=(10, 6.5))
        y_pos = np.arange(top_k)
        plt.barh(y_pos, mean_abs[top_indices], color="#e11d48", align="center", height=0.7)
        plt.yticks(y_pos, [display_names[i] for i in top_indices], fontsize=10)
        plt.xlabel("Mean |SHAP Value| (Average Impact on Predicted Blood Units)", fontsize=11, fontweight="bold")
        plt.title(f"Global Feature Importance - Top {top_k} Demand Drivers (Day {horizon_day})", fontsize=12, fontweight="bold", pad=12)
        plt.grid(axis="x", linestyle="--", alpha=0.5)
        plt.tight_layout()
        bar_path = os.path.join(output_dir, "shap_global_bar.png")
        plt.savefig(bar_path, dpi=300)
        plt.close()

        # 3. Waterfall Plot Example
        plt.figure(figsize=(9, 6))
        # Create single Explanation object for first sample
        single_expl = shap.Explanation(
            values=shap_values.values[0],
            base_values=shap_values.base_values[0],
            data=X_sample[0],
            feature_names=display_names
        )
        shap.plots.waterfall(single_expl, max_display=10, show=False)
        plt.title("SHAP Waterfall: Step-by-Step Demand Attribution Example", fontsize=12, fontweight="bold", pad=12)
        plt.tight_layout()
        waterfall_path = os.path.join(output_dir, "shap_waterfall_example.png")
        plt.savefig(waterfall_path, dpi=300)
        plt.close()

        print(f"Generated SHAP plots in {output_dir}")
        return {
            "beeswarm_plot": beeswarm_path,
            "bar_plot": bar_path,
            "waterfall_plot": waterfall_path
        }


if __name__ == "__main__":
    explainer = BloodDemandShapExplainer()
    print("Testing Global Feature Importance...")
    global_res = explainer.get_global_feature_importance(horizon_day=1)
    print("Top 5 Drivers:")
    for f in global_res["top_features"][:5]:
        print(f"  {f['rank']}. {f['display_name']} ({f['mean_abs_shap']:.3f} units)")

    print("\nTesting Local Prediction Explanation (O+ PRBC at Metro Central)...")
    local_res = explainer.explain_scenario(
        blood_bank_id="BB-METRO-01",
        blood_group="O+",
        blood_component="PRBC",
        horizon_day=1,
        surge_active=True
    )
    print("Predicted:", local_res["predicted_value"], "Units | Base:", local_res["base_value"], "Units")
    print("Headline:", local_res["clinical_narrative"]["headline"])
    print("Top Upward Drivers:")
    for d in local_res["clinical_narrative"]["top_upward_drivers"]:
        print(f"  - {d['factor']}: {d['shap_impact']} units ({d['explanation']})")

    print("\nGenerating SHAP Summary Plots...")
    plots = explainer.generate_all_plots()
    for name, path in plots.items():
        print(f"  {name}: {path}")
