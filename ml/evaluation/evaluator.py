"""
Evaluation, Visualization & Error Analysis Engine.

Generates:
1. Training and validation loss curves (LSTM vs GRU).
2. Actual vs predicted trajectory comparisons.
3. Residual and error distribution plots.
4. Blood group-wise and component-wise MAE breakdown.
5. Markdown and JSON model comparison summaries.
"""

import os
import json
import numpy as np
import matplotlib.pyplot as plt


def plot_training_loss_curves(
    lstm_history: dict,
    gru_history: dict,
    output_path: str = "ml/evaluation/plots/training_loss_curves.png"
):
    """Generates epoch loss curves for PyTorch models."""
    os.makedirs(os.path.dirname(output_path), exist_ok=True)
    fig, axes = plt.subplots(1, 2, figsize=(14, 5))

    # Loss subplot
    axes[0].plot(lstm_history["train_loss"], label="LSTM Train Loss", color="#e11d48", lw=2)
    axes[0].plot(lstm_history["val_loss"], label="LSTM Val Loss", color="#e11d48", linestyle="--", lw=2)
    axes[0].plot(gru_history["train_loss"], label="GRU Train Loss", color="#3b82f6", lw=2)
    axes[0].plot(gru_history["val_loss"], label="GRU Val Loss", color="#3b82f6", linestyle="--", lw=2)
    axes[0].set_title("Huber (Smooth L1) Loss Convergence", fontsize=12, fontweight="bold")
    axes[0].set_xlabel("Epoch", fontsize=10)
    axes[0].set_ylabel("Loss", fontsize=10)
    axes[0].grid(True, linestyle=":", alpha=0.6)
    axes[0].legend(fontsize=9)

    # MAE subplot
    axes[1].plot(lstm_history["val_mae"], label="LSTM Val MAE", color="#e11d48", lw=2)
    axes[1].plot(gru_history["val_mae"], label="GRU Val MAE", color="#3b82f6", lw=2)
    axes[1].set_title("Validation MAE (Blood Units)", fontsize=12, fontweight="bold")
    axes[1].set_xlabel("Epoch", fontsize=10)
    axes[1].set_ylabel("Mean Absolute Error (Units)", fontsize=10)
    axes[1].grid(True, linestyle=":", alpha=0.6)
    axes[1].legend(fontsize=9)

    plt.tight_layout()
    plt.savefig(output_path, dpi=300)
    plt.close()
    print(f"Saved training loss curves: {output_path}")


def plot_actual_vs_predicted(
    y_true: np.ndarray,
    preds_dict: dict,
    sample_slice_len: int = 50,
    output_path: str = "ml/evaluation/plots/actual_vs_predicted.png"
):
    """
    Plots test sequence actual vs predicted trajectories for day 1 forecast step.
    preds_dict: {"LSTM": y_pred_lstm, "GRU": y_pred_gru, "XGBoost": y_pred_xgb}
    """
    os.makedirs(os.path.dirname(output_path), exist_ok=True)
    plt.figure(figsize=(15, 6))

    # Take day 1 multi-step forecast across the first N test windows
    steps = min(sample_slice_len, len(y_true))
    actual_1d = y_true[:steps, 0]

    plt.plot(actual_1d, label="Actual Clinical Demand", color="#0f172a", lw=2.5, marker="o", markersize=4)

    colors = {"LSTM (PyTorch)": "#e11d48", "GRU (PyTorch)": "#3b82f6", "XGBoost Baseline": "#10b981"}
    styles = {"LSTM (PyTorch)": "-", "GRU (PyTorch)": "--", "XGBoost Baseline": ":"}

    for name, pred in preds_dict.items():
        pred_1d = pred[:steps, 0]
        plt.plot(
            pred_1d,
            label=f"{name}",
            color=colors.get(name, "#8b5cf6"),
            linestyle=styles.get(name, "-"),
            lw=2
        )

    plt.title("Out-of-Sample Test Evaluation: Actual Demand vs Multi-Model Predictions (Day 1 Ahead)", fontsize=13, fontweight="bold")
    plt.xlabel("Test Observation Index (Sorted Chronological Sequence)", fontsize=11)
    plt.ylabel("Blood Demand Units", fontsize=11)
    plt.grid(True, linestyle=":", alpha=0.6)
    plt.legend(fontsize=10, loc="upper right")

    plt.tight_layout()
    plt.savefig(output_path, dpi=300)
    plt.close()
    print(f"Saved actual vs predicted graph: {output_path}")


def plot_error_distributions(
    y_true: np.ndarray,
    preds_dict: dict,
    output_path: str = "ml/evaluation/plots/residual_distributions.png"
):
    """Generates residual error distributions for each model."""
    os.makedirs(os.path.dirname(output_path), exist_ok=True)
    fig, axes = plt.subplots(1, len(preds_dict), figsize=(5 * len(preds_dict), 4.5), sharey=True)

    colors = ["#e11d48", "#3b82f6", "#10b981"]

    for idx, (name, pred) in enumerate(preds_dict.items()):
        residuals = (y_true - pred).flatten()
        ax = axes[idx] if len(preds_dict) > 1 else axes
        ax.hist(residuals, bins=40, color=colors[idx % len(colors)], alpha=0.75, edgecolor="black")
        ax.axvline(0, color="#0f172a", linestyle="--", lw=1.5)
        ax.set_title(f"{name} Residuals\nMean: {np.mean(residuals):.2f}, Std: {np.std(residuals):.2f}", fontsize=11, fontweight="bold")
        ax.set_xlabel("Error (Actual - Predicted Units)", fontsize=10)
        if idx == 0:
            ax.set_ylabel("Frequency", fontsize=10)
        ax.grid(True, linestyle=":", alpha=0.5)

    plt.tight_layout()
    plt.savefig(output_path, dpi=300)
    plt.close()
    print(f"Saved residual distributions: {output_path}")


def generate_comparison_report(
    eval_results: dict,
    output_json: str = "ml/evaluation/model_comparison.json"
):
    """Serializes comparative metrics and prints clean summary table."""
    os.makedirs(os.path.dirname(output_json), exist_ok=True)
    with open(output_json, "w") as f:
        json.dump(eval_results, f, indent=2)

    print("\n" + "=" * 80)
    print("MODEL COMPARISON SUMMARY (OUT-OF-SAMPLE TEST SET)")
    print("=" * 80)
    header = f"{'Model':<22} | {'MAE (Units)':<12} | {'RMSE':<10} | {'WAPE (%)':<10} | {'Train Time':<12}"
    print(header)
    print("-" * 80)
    for model_name, res in eval_results.items():
        row = (
            f"{model_name:<22} | "
            f"{res['mae']:<12.3f} | "
            f"{res['rmse']:<10.3f} | "
            f"{res['wape_percent']:<10.2f}% | "
            f"{res.get('train_time_sec', 0):<10.1f}s"
        )
        print(row)
    print("=" * 80)
