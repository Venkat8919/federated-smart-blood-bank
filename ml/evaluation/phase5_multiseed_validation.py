"""
Phase 5 Real-World ML Validation & Multi-Seed Stability Check:
1. Evaluates DemandLSTM across 3 random seeds [42, 123, 2026] on the chronological
   synthetic split (train -> val -> test) to quantify variance (mean +/- std).
2. Analyzes 30-day recursive error accumulation per week (Days 1-7, 8-14, 15-21, 22-30)
   directly from ml/evaluation/phase3_benchmarks.json.
3. Explicitly labels dataset provenance as SYNTHETIC_BENCHMARK (no real EHR clinical claim).
"""

import json
import os
import sys
import time
from datetime import datetime, timezone

import numpy as np
import torch
import torch.nn as nn
from torch.utils.data import DataLoader

PROJECT_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "../.."))
if PROJECT_ROOT not in sys.path:
    sys.path.insert(0, PROJECT_ROOT)

from ml.evaluation.metrics import evaluate_forecast
from ml.models.lstm import DemandLSTM
from ml.training.dataset import BloodDemandDataset, build_windowed_dataset


def analyze_30d_drift():
    bm = json.load(open(os.path.join(PROJECT_ROOT, "ml/evaluation/phase3_benchmarks.json")))
    h30 = bm["horizons"]["30"]
    summary = {}
    for model_name in ["fedavg_lstm", "lstm", "gru", "xgboost", "ma7", "naive_lag1"]:
        ps = h30[model_name].get("per_step_metrics", {})
        buckets = {}
        for label, start, end in [("days_1_7", 1, 7), ("days_8_14", 8, 14), ("days_15_21", 15, 21), ("days_22_30", 22, 30)]:
            maes = [ps[f"day_{d}"]["mae"] for d in range(start, end + 1) if f"day_{d}" in ps]
            wapes = [ps[f"day_{d}"]["wape"] for d in range(start, end + 1) if f"day_{d}" in ps]
            if maes:
                buckets[label] = {
                    "mean_mae": round(float(np.mean(maes)), 3),
                    "mean_wape_percent": round(float(np.mean(wapes)), 2),
                }
        summary[model_name] = {
            "overall_mae": h30[model_name]["mae"],
            "overall_rmse": h30[model_name]["rmse"],
            "overall_wape_percent": h30[model_name]["wape_percent"],
            "overall_r2": h30[model_name]["r2_score"],
            "weekly_degradation": buckets,
        }
    return summary


def run_multiseed_lstm(seeds=(42, 123, 2026), max_batches=150):
    meta = json.load(open(os.path.join(PROJECT_ROOT, "ml/data/processed/metadata.json")))
    fcols = meta["feature_columns"]
    t_mean, t_std = meta["target_mean_train"], meta["target_std_train"]

    X_tr, y_tr_sc, y_tr_raw, _, _ = build_windowed_dataset(
        os.path.join(PROJECT_ROOT, "ml/data/processed/train.csv"), fcols, seq_len=30, horizon=7
    )
    X_te, y_te_sc, y_te_raw, _, _ = build_windowed_dataset(
        os.path.join(PROJECT_ROOT, "ml/data/processed/test.csv"), fcols, seq_len=30, horizon=7
    )
    train_ds = BloodDemandDataset(X_tr, y_tr_sc, y_tr_raw)
    test_loader = DataLoader(BloodDemandDataset(X_te, y_te_sc, y_te_raw), batch_size=128, shuffle=False)

    results = []
    for seed in seeds:
        t0 = time.time()
        torch.manual_seed(seed)
        np.random.seed(seed)
        loader = DataLoader(train_ds, batch_size=128, shuffle=True)
        model = DemandLSTM(input_dim=len(fcols), hidden_dim=64, num_layers=2, output_dim=7, dropout=0.2)
        opt = torch.optim.Adam(model.parameters(), lr=1e-3)
        crit = nn.SmoothL1Loss(beta=1.0)
        model.train()
        steps = 0
        for xb, yb, _ in loader:
            opt.zero_grad()
            loss = crit(model(xb), yb)
            loss.backward()
            opt.step()
            steps += 1
            if steps >= max_batches:
                break

        model.eval()
        preds, trues = [], []
        with torch.no_grad():
            for xb, _, yr in test_loader:
                preds.append(model(xb).numpy() * t_std + t_mean)
                trues.append(yr.numpy())
        m = evaluate_forecast(np.concatenate(trues, axis=0), np.clip(np.concatenate(preds, axis=0), 0.0, None))
        results.append({
            "seed": seed,
            "steps": steps,
            "mae": round(float(m["mae"]), 3),
            "rmse": round(float(m["rmse"]), 3),
            "wape_percent": round(float(m["wape_percent"]), 2),
            "r2_score": round(float(m["r2_score"]), 4),
            "duration_sec": round(time.time() - t0, 2),
        })

    maes = [r["mae"] for r in results]
    rmses = [r["rmse"] for r in results]
    wapes = [r["wape_percent"] for r in results]
    r2s = [r["r2_score"] for r in results]
    return {
        "seeds": list(seeds),
        "steps_per_seed": max_batches,
        "batch_size": 128,
        "runs": results,
        "summary": {
            "mae_mean": round(float(np.mean(maes)), 3),
            "mae_std": round(float(np.std(maes)), 3),
            "rmse_mean": round(float(np.mean(rmses)), 3),
            "rmse_std": round(float(np.std(rmses)), 3),
            "wape_mean": round(float(np.mean(wapes)), 2),
            "wape_std": round(float(np.std(wapes)), 2),
            "r2_mean": round(float(np.mean(r2s)), 4),
            "r2_std": round(float(np.std(r2s)), 4),
        },
        "note": "Short 150-step controlled budget across 3 seeds on SYNTHETIC_BENCHMARK chronological split to verify training stability (not full-convergence clinical benchmark).",
    }


def main():
    out = {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "dataset_label": "SYNTHETIC_BENCHMARK",
        "clinical_data_availability": "No de-identified real hospital/EHR blood demand dataset exists in the repository; live PostgreSQL holds 5 donors / 8 units / 1 requisition (insufficient for longitudinal ML validation).",
        "horizon_30d_recursive_analysis": analyze_30d_drift(),
        "multiseed_lstm_stability": run_multiseed_lstm(),
    }
    out_path = os.path.join(PROJECT_ROOT, "ml/evaluation/phase5_multiseed_validation.json")
    with open(out_path, "w") as f:
        json.dump(out, f, indent=2)
    print("Multi-seed LSTM summary:", out["multiseed_lstm_stability"]["summary"])
    print("Saved:", out_path)


if __name__ == "__main__":
    main()
