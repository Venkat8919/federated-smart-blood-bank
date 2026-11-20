"""
Detailed Error Analysis by Facility, Blood Group, and Component.

Computes MAE, RMSE, and WAPE slices across:
- Blood Banks (Metro Central, Heritage Regional, Apex Transfusion)
- Blood Groups (O+, O-, A+, A-, B+, B-, AB+, AB-)
- Components (PRBC, Platelets, FFP, Whole Blood, Cryo)

Saves:
- ml/evaluation/plots/error_analysis_breakdown.png
- ml/evaluation/error_analysis.json
"""

import os
import json
import torch
import numpy as np
import pandas as pd
import matplotlib.pyplot as plt

from ml.training.dataset import build_windowed_dataset, extract_sliding_windows_for_series
from ml.models.lstm import DemandLSTM
from ml.models.gru import DemandGRU
from ml.models.xgboost_baseline import DemandXGBoost
from ml.evaluation.metrics import compute_mae, compute_rmse, compute_wape


def run_error_breakdown():
    data_dir = "ml/data/processed"
    checkpoints_dir = "ml/models/checkpoints"
    plots_dir = "ml/evaluation/plots"

    with open(os.path.join(data_dir, "metadata.json"), "r") as f:
        meta = json.load(f)
    feature_cols = meta["feature_columns"]
    target_mean = meta["target_mean_train"]
    target_std = meta["target_std_train"]

    # Load GRU model (top performer) and XGBoost
    gru_model = DemandGRU(input_dim=len(feature_cols), hidden_dim=48, num_layers=2, output_dim=7)
    gru_model.load_state_dict(torch.load(os.path.join(checkpoints_dir, "gru_model.pt"), map_location="cpu"))
    gru_model.eval()

    lstm_model = DemandLSTM(input_dim=len(feature_cols), hidden_dim=64, num_layers=2, output_dim=7)
    lstm_model.load_state_dict(torch.load(os.path.join(checkpoints_dir, "lstm_model.pt"), map_location="cpu"))
    lstm_model.eval()

    xgb_model = DemandXGBoost()
    xgb_model.load(os.path.join(checkpoints_dir, "xgboost_model.pkl"))

    test_df = pd.read_csv(os.path.join(data_dir, "test.csv"))
    test_df["date"] = pd.to_datetime(test_df["date"])

    # Facility map
    facilities = ["BB-METRO-01", "BB-HERITAGE-02", "BB-APEX-03"]
    blood_groups = ["O+", "O-", "A+", "A-", "B+", "B-", "AB+", "AB-"]
    components = ["PRBC", "PLATELETS", "FFP", "WHOLE_BLOOD", "CRYO"]

    facility_results = {f: {"y_true": [], "y_gru": [], "y_lstm": [], "y_xgb": []} for f in facilities}
    group_results = {g: {"y_true": [], "y_gru": [], "y_lstm": [], "y_xgb": []} for g in blood_groups}
    comp_results = {c: {"y_true": [], "y_gru": [], "y_lstm": [], "y_xgb": []} for c in components}

    # Iterate over all 120 series
    bank_cols = [c for c in test_df.columns if c.startswith("blood_bank_id_")]
    grp_cols = [c for c in test_df.columns if c.startswith("blood_group_")]
    cmp_cols = [c for c in test_df.columns if c.startswith("blood_component_")]

    for _, s_df in test_df.groupby(bank_cols + grp_cols + cmp_cols, sort=False):
        s_sorted = s_df.sort_values(by="date").reset_index(drop=True)
        X_seq, y_scaled, y_raw, X_tab = extract_sliding_windows_for_series(s_sorted, feature_cols, seq_len=30, horizon=7)
        if X_seq is None or len(X_seq) == 0:
            continue

        # Predict with GRU
        with torch.no_grad():
            p_gru = (gru_model(torch.from_numpy(X_seq)).numpy() * target_std) + target_mean
            p_lstm = (lstm_model(torch.from_numpy(X_seq)).numpy() * target_std) + target_mean
        p_xgb = xgb_model.predict(X_tab)

        # Identify facility, group, and component
        row0 = s_sorted.iloc[0]
        curr_facility = next(f for f in facilities if row0[f"blood_bank_id_{f}"] == 1)
        curr_group = next(g for g in blood_groups if row0[f"blood_group_{g}"] == 1)
        curr_comp = next(c for c in components if row0[f"blood_component_{c}"] == 1)

        facility_results[curr_facility]["y_true"].append(y_raw)
        facility_results[curr_facility]["y_gru"].append(p_gru)
        facility_results[curr_facility]["y_lstm"].append(p_lstm)
        facility_results[curr_facility]["y_xgb"].append(p_xgb)

        group_results[curr_group]["y_true"].append(y_raw)
        group_results[curr_group]["y_gru"].append(p_gru)
        group_results[curr_group]["y_lstm"].append(p_lstm)
        group_results[curr_group]["y_xgb"].append(p_xgb)

        comp_results[curr_comp]["y_true"].append(y_raw)
        comp_results[curr_comp]["y_gru"].append(p_gru)
        comp_results[curr_comp]["y_lstm"].append(p_lstm)
        comp_results[curr_comp]["y_xgb"].append(p_xgb)

    # Compute metrics per category
    def compute_slice_metrics(results_dict):
        metrics = {}
        for k, v in results_dict.items():
            yt = np.concatenate(v["y_true"], axis=0)
            yg = np.clip(np.concatenate(v["y_gru"], axis=0), 0, None)
            yl = np.clip(np.concatenate(v["y_lstm"], axis=0), 0, None)
            yx = np.clip(np.concatenate(v["y_xgb"], axis=0), 0, None)
            metrics[k] = {
                "mean_actual_demand": round(float(np.mean(yt)), 2),
                "GRU": {"mae": round(compute_mae(yt, yg), 3), "wape": round(compute_wape(yt, yg), 2)},
                "LSTM": {"mae": round(compute_mae(yt, yl), 3), "wape": round(compute_wape(yt, yl), 2)},
                "XGBoost": {"mae": round(compute_mae(yt, yx), 3), "wape": round(compute_wape(yt, yx), 2)},
            }
        return metrics

    fac_metrics = compute_slice_metrics(facility_results)
    grp_metrics = compute_slice_metrics(group_results)
    cmp_metrics = compute_slice_metrics(comp_results)

    error_analysis = {
        "by_facility": fac_metrics,
        "by_blood_group": grp_metrics,
        "by_blood_component": cmp_metrics,
    }

    with open("ml/evaluation/error_analysis.json", "w") as f:
        json.dump(error_analysis, f, indent=2)
    print("Saved error analysis JSON: ml/evaluation/error_analysis.json")

    # Generate 3-Panel Breakdown Bar Chart
    fig, axes = plt.subplots(1, 3, figsize=(18, 5))

    # Panel 1: By Facility
    fac_names = list(fac_metrics.keys())
    x = np.arange(len(fac_names))
    width = 0.25
    axes[0].bar(x - width, [fac_metrics[f]["GRU"]["mae"] for f in fac_names], width, label="GRU", color="#3b82f6")
    axes[0].bar(x, [fac_metrics[f]["LSTM"]["mae"] for f in fac_names], width, label="LSTM", color="#e11d48")
    axes[0].bar(x + width, [fac_metrics[f]["XGBoost"]["mae"] for f in fac_names], width, label="XGBoost", color="#10b981")
    axes[0].set_xticks(x)
    axes[0].set_xticklabels(["Metro Central\n(Tier-1 Urban)", "Heritage\n(Tier-2 District)", "Apex\n(Coastal)"], fontsize=9)
    axes[0].set_title("MAE by Facility", fontsize=11, fontweight="bold")
    axes[0].set_ylabel("MAE (Blood Units)", fontsize=10)
    axes[0].legend(fontsize=9)
    axes[0].grid(True, linestyle=":", alpha=0.5)

    # Panel 2: By Blood Group
    grp_names = list(grp_metrics.keys())
    x_g = np.arange(len(grp_names))
    axes[1].bar(x_g - width, [grp_metrics[g]["GRU"]["mae"] for g in grp_names], width, label="GRU", color="#3b82f6")
    axes[1].bar(x_g, [grp_metrics[g]["LSTM"]["mae"] for g in grp_names], width, label="LSTM", color="#e11d48")
    axes[1].bar(x_g + width, [grp_metrics[g]["XGBoost"]["mae"] for g in grp_names], width, label="XGBoost", color="#10b981")
    axes[1].set_xticks(x_g)
    axes[1].set_xticklabels(grp_names, fontsize=9)
    axes[1].set_title("MAE by Blood Group (ABO/Rh)", fontsize=11, fontweight="bold")
    axes[1].set_ylabel("MAE (Blood Units)", fontsize=10)
    axes[1].legend(fontsize=9)
    axes[1].grid(True, linestyle=":", alpha=0.5)

    # Panel 3: By Component
    cmp_names = list(cmp_metrics.keys())
    x_c = np.arange(len(cmp_names))
    axes[2].bar(x_c - width, [cmp_metrics[c]["GRU"]["mae"] for c in cmp_names], width, label="GRU", color="#3b82f6")
    axes[2].bar(x_c, [cmp_metrics[c]["LSTM"]["mae"] for c in cmp_names], width, label="LSTM", color="#e11d48")
    axes[2].bar(x_c + width, [cmp_metrics[c]["XGBoost"]["mae"] for c in cmp_names], width, label="XGBoost", color="#10b981")
    axes[2].set_xticks(x_c)
    axes[2].set_xticklabels(cmp_names, fontsize=8, rotation=15)
    axes[2].set_title("MAE by Fractionated Component", fontsize=11, fontweight="bold")
    axes[2].set_ylabel("MAE (Blood Units)", fontsize=10)
    axes[2].legend(fontsize=9)
    axes[2].grid(True, linestyle=":", alpha=0.5)

    plt.tight_layout()
    chart_path = os.path.join(plots_dir, "error_analysis_breakdown.png")
    plt.savefig(chart_path, dpi=300)
    plt.close()
    print(f"Saved error analysis breakdown chart: {chart_path}")


if __name__ == "__main__":
    run_error_breakdown()
