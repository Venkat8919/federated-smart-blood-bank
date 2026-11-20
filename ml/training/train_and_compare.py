"""
Master Training, Comparative Evaluation & Artifact Generation Script.

Executes:
1. Loads windowed datasets (Lookback L=30, Horizon H=7).
2. Trains DemandLSTM (PyTorch) with early stopping & Huber loss.
3. Trains DemandGRU (PyTorch) with early stopping & Huber loss.
4. Trains DemandXGBoost (Multi-Output Gradient Boosted Trees).
5. Evaluates all models on identical test data using MAE, RMSE, WAPE.
6. Generates loss curves, trajectory comparisons, and residual plots.
7. Saves trained checkpoints and runs clinical inference smoke tests.
"""

import os
import json
import torch
import numpy as np

from ml.training.dataset import get_dataloaders
from ml.training.trainer import train_pytorch_model, predict_pytorch, train_xgboost
from ml.models.lstm import DemandLSTM
from ml.models.gru import DemandGRU
from ml.evaluation.metrics import evaluate_forecast
from ml.evaluation.evaluator import (
    plot_training_loss_curves,
    plot_actual_vs_predicted,
    plot_error_distributions,
    generate_comparison_report
)
from ml.models.inference import predict_blood_demand

CHECKPOINTS_DIR = "ml/models/checkpoints"
PLOTS_DIR = "ml/evaluation/plots"


def main():
    print("=" * 80)
    print("FEDERATED SMART BLOOD BANK: MULTI-MODEL DEMAND TRAINING & BENCHMARKING")
    print("=" * 80)

    device = "cuda" if torch.cuda.is_available() else "cpu"
    print(f"Active Compute Device: {device.upper()}")

    # 1. Load Data
    seq_len = 30
    horizon = 7
    batch_size = 256

    train_loader, val_loader, test_loader, tabular_data, meta = get_dataloaders(
        data_dir="ml/data/processed",
        seq_len=seq_len,
        horizon=horizon,
        batch_size=batch_size
    )

    input_dim = len(meta["feature_columns"])
    target_mean = meta["target_mean_train"]
    target_std = meta["target_std_train"]

    eval_results = {}
    preds_dict = {}

    # 2. Train Primary Model: DemandLSTM (PyTorch)
    print("\n" + "=" * 80)
    print("PHASE 1: TRAINING PRIMARY MODEL (DemandLSTM)")
    print("=" * 80)
    lstm_model = DemandLSTM(input_dim=input_dim, hidden_dim=64, num_layers=2, output_dim=horizon, dropout=0.2)
    lstm_model, lstm_history, lstm_time = train_pytorch_model(
        model=lstm_model,
        train_loader=train_loader,
        val_loader=val_loader,
        target_mean=target_mean,
        target_std=target_std,
        num_epochs=18,
        lr=1e-3,
        patience=5,
        device=device,
        model_name="DemandLSTM"
    )

    # Save LSTM weights
    lstm_ckpt_path = os.path.join(CHECKPOINTS_DIR, "lstm_model.pt")
    torch.save(lstm_model.state_dict(), lstm_ckpt_path)
    print(f"Saved DemandLSTM weights: {lstm_ckpt_path}")

    # Evaluate LSTM on Test Set
    y_test_raw, y_pred_lstm = predict_pytorch(lstm_model, test_loader, target_mean, target_std, device=device)
    eval_results["LSTM (PyTorch)"] = evaluate_forecast(y_test_raw, y_pred_lstm)
    eval_results["LSTM (PyTorch)"]["train_time_sec"] = lstm_time
    eval_results["LSTM (PyTorch)"]["parameters"] = sum(p.numel() for p in lstm_model.parameters())
    preds_dict["LSTM (PyTorch)"] = y_pred_lstm

    # 3. Train Comparison Model 1: DemandGRU (PyTorch)
    print("\n" + "=" * 80)
    print("PHASE 2: TRAINING COMPARISON MODEL 1 (DemandGRU)")
    print("=" * 80)
    gru_model = DemandGRU(input_dim=input_dim, hidden_dim=48, num_layers=2, output_dim=horizon, dropout=0.2)
    gru_model, gru_history, gru_time = train_pytorch_model(
        model=gru_model,
        train_loader=train_loader,
        val_loader=val_loader,
        target_mean=target_mean,
        target_std=target_std,
        num_epochs=18,
        lr=1e-3,
        patience=5,
        device=device,
        model_name="DemandGRU"
    )

    # Save GRU weights
    gru_ckpt_path = os.path.join(CHECKPOINTS_DIR, "gru_model.pt")
    torch.save(gru_model.state_dict(), gru_ckpt_path)
    print(f"Saved DemandGRU weights: {gru_ckpt_path}")

    # Evaluate GRU on Test Set
    _, y_pred_gru = predict_pytorch(gru_model, test_loader, target_mean, target_std, device=device)
    eval_results["GRU (PyTorch)"] = evaluate_forecast(y_test_raw, y_pred_gru)
    eval_results["GRU (PyTorch)"]["train_time_sec"] = gru_time
    eval_results["GRU (PyTorch)"]["parameters"] = sum(p.numel() for p in gru_model.parameters())
    preds_dict["GRU (PyTorch)"] = y_pred_gru

    # 4. Train Comparison Model 2: XGBoost Baseline
    print("\n" + "=" * 80)
    print("PHASE 3: TRAINING COMPARISON MODEL 2 (DemandXGBoost Tabular Baseline)")
    print("=" * 80)
    xgb_model, _, y_pred_xgb, xgb_time = train_xgboost(tabular_data)

    # Save XGBoost weights
    xgb_ckpt_path = os.path.join(CHECKPOINTS_DIR, "xgboost_model.pkl")
    xgb_model.save(xgb_ckpt_path)
    print(f"Saved DemandXGBoost weights: {xgb_ckpt_path}")

    # Evaluate XGBoost on Test Set
    eval_results["XGBoost Baseline"] = evaluate_forecast(y_test_raw, y_pred_xgb)
    eval_results["XGBoost Baseline"]["train_time_sec"] = xgb_time
    eval_results["XGBoost Baseline"]["parameters"] = "Tree-Ensemble (150 estimators)"
    preds_dict["XGBoost Baseline"] = y_pred_xgb

    # 5. Save Model Configuration JSON
    config = {
        "sequence_length": seq_len,
        "horizon_days": horizon,
        "feature_count": input_dim,
        "models": {
            "lstm": {"weights": "lstm_model.pt", "hidden_dim": 64, "layers": 2},
            "gru": {"weights": "gru_model.pt", "hidden_dim": 48, "layers": 2},
            "xgboost": {"weights": "xgboost_model.pkl", "n_estimators": 150, "max_depth": 5}
        },
        "target_scaler": {
            "mean": target_mean,
            "std": target_std
        }
    }
    with open(os.path.join(CHECKPOINTS_DIR, "model_config.json"), "w") as f:
        json.dump(config, f, indent=2)

    # 6. Generate Comparative Visualizations
    print("\n" + "=" * 80)
    print("PHASE 4: GENERATING EVALUATION PLOTS & COMPARATIVE ANALYSIS")
    print("=" * 80)
    plot_training_loss_curves(lstm_history, gru_history)
    plot_actual_vs_predicted(y_test_raw, preds_dict, sample_slice_len=60)
    plot_error_distributions(y_test_raw, preds_dict)
    generate_comparison_report(eval_results)

    # 7. Clinical Inference Verification
    print("\n" + "=" * 80)
    print("PHASE 5: TESTING INFERENCE ENGINE ON CLINICAL QUERIES")
    print("=" * 80)

    # Query 1: Metro Central O- PRBC (Critical Trauma Reserve)
    q1 = predict_blood_demand("BB-METRO-01", "O-", "PRBC", horizon_days=7, model_type="lstm")
    print(f"\n[Query 1] {q1['facility_name']} | {q1['blood_group']} {q1['blood_component']} (7-Day LSTM)")
    print(f"Total Predicted: {q1['total_predicted_units']} Units | Daily Mean: {q1['mean_daily_demand']} Units | Surge Alert: {q1['surge_risk_detected']}")
    print(f"Day-by-Day Forecast: {[d['predicted_units'] for d in q1['daily_forecasts']]}")

    # Query 2: Apex Transfusion Coastal Platelets (Monsoon Dengue Risk)
    q2 = predict_blood_demand("BB-APEX-03", "B+", "PLATELETS", horizon_days=7, model_type="gru")
    print(f"\n[Query 2] {q2['facility_name']} | {q2['blood_group']} {q2['blood_component']} (7-Day GRU)")
    print(f"Total Predicted: {q2['total_predicted_units']} Units | Daily Mean: {q2['mean_daily_demand']} Units | Surge Alert: {q2['surge_risk_detected']}")
    print(f"Day-by-Day Forecast: {[d['predicted_units'] for d in q2['daily_forecasts']]}")

    # Query 3: Heritage Regional A+ PRBC (XGBoost Baseline)
    q3 = predict_blood_demand("BB-HERITAGE-02", "A+", "PRBC", horizon_days=7, model_type="xgboost")
    print(f"\n[Query 3] {q3['facility_name']} | {q3['blood_group']} {q3['blood_component']} (7-Day XGBoost)")
    print(f"Total Predicted: {q3['total_predicted_units']} Units | Daily Mean: {q3['mean_daily_demand']} Units | Surge Alert: {q3['surge_risk_detected']}")
    print(f"Day-by-Day Forecast: {[d['predicted_units'] for d in q3['daily_forecasts']]}")

    print("\n" + "=" * 80)
    print("ALL TRAINING, COMPARATIVE EVALUATIONS, AND INFERENCE TESTS COMPLETED SUCCESSFULLY!")
    print("=" * 80)


if __name__ == "__main__":
    main()
