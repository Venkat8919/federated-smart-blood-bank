"""
Comparative Evaluation: Centralized vs. Federated Learning.

Benchmarks:
1. Centralized LSTM vs Federated FedAvg LSTM
2. Centralized GRU vs Federated FedAvg LSTM
3. Centralized XGBoost vs Federated FedAvg LSTM

Generates high-resolution diagnostic plots:
- fl_round_convergence.png: Global Loss and Test MAE across communication rounds.
- client_loss_trajectories.png: Individual blood bank loss curves.
- centralized_vs_federated_comparison.png: Grouped bar chart of MAE, RMSE, WAPE.
- communication_vs_centralized.png: Bandwidth & Privacy comparison.
"""

import os
import sys
import json
from typing import Dict, Any
import numpy as np
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

PROJECT_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "../.."))
if PROJECT_ROOT not in sys.path:
    sys.path.insert(0, PROJECT_ROOT)

from federated.server.server import FederatedServerCoordinator


def run_comparative_evaluation(
    centralized_json_path: str = "ml/evaluation/model_comparison.json",
    federated_history_path: str = "federated/simulation/federated_lstm_history.json",
    plots_dir: str = "federated/plots",
    output_json_path: str = "federated/simulation/centralized_vs_federated.json"
) -> Dict[str, Any]:
    print("=" * 80)
    print("RUNNING CENTRALIZED VS FEDERATED LEARNING COMPARATIVE BENCHMARK")
    print("=" * 80)

    os.makedirs(plots_dir, exist_ok=True)

    # 1. Load Centralized Results
    with open(centralized_json_path, "r") as f:
        centralized_metrics = json.load(f)

    # 2. Load Federated History
    with open(federated_history_path, "r") as f:
        fed_data = json.load(f)

    history = fed_data["history"]
    final_test_metrics = fed_data["final_global_test_metrics"]

    # 3. Construct Comparison Dictionary
    comparison = {
        "models": {
            "Centralized LSTM": {
                "paradigm": "Centralized",
                "mae": centralized_metrics["LSTM (PyTorch)"]["mae"],
                "rmse": centralized_metrics["LSTM (PyTorch)"]["rmse"],
                "wape_percent": centralized_metrics["LSTM (PyTorch)"]["wape_percent"],
                "privacy_guarantee": "None (Raw data pooled centrally)",
                "data_transferred_mb": 36.9  # Raw data pool upload
            },
            "Centralized GRU": {
                "paradigm": "Centralized",
                "mae": centralized_metrics["GRU (PyTorch)"]["mae"],
                "rmse": centralized_metrics["GRU (PyTorch)"]["rmse"],
                "wape_percent": centralized_metrics["GRU (PyTorch)"]["wape_percent"],
                "privacy_guarantee": "None (Raw data pooled centrally)",
                "data_transferred_mb": 36.9
            },
            "Centralized XGBoost": {
                "paradigm": "Centralized",
                "mae": centralized_metrics["XGBoost Baseline"]["mae"],
                "rmse": centralized_metrics["XGBoost Baseline"]["rmse"],
                "wape_percent": centralized_metrics["XGBoost Baseline"]["wape_percent"],
                "privacy_guarantee": "None (Raw data pooled centrally)",
                "data_transferred_mb": 36.9
            },
            "Federated LSTM (FedAvg)": {
                "paradigm": "Federated (Distributed)",
                "mae": final_test_metrics["test_mae"],
                "rmse": final_test_metrics["test_rmse"],
                "wape_percent": final_test_metrics["test_wape"],
                "privacy_guarantee": "Strict (Local training, zero raw record transmission)",
                "data_transferred_mb": fed_data["total_communication_mb"]
            }
        },
        "federated_parameters": {
            "num_rounds": fed_data["num_rounds"],
            "participating_clients": fed_data["clients"],
            "total_communication_mb": fed_data["total_communication_mb"],
            "final_mae": final_test_metrics["test_mae"],
            "final_rmse": final_test_metrics["test_rmse"],
            "final_wape_percent": final_test_metrics["test_wape"]
        }
    }

    # 4. Generate Diagnostic Plots
    print("\nGenerating Federated Diagnostic Plots in", plots_dir, "...")

    rounds = [entry["round"] for entry in history]
    train_losses = [entry["train_loss"] for entry in history]
    fed_val_maes = [entry["fed_val_mae"] for entry in history]
    test_maes = [entry["global_test_mae"] for entry in history]

    # --- Plot 1: Round Convergence ---
    fig, ax1 = plt.subplots(figsize=(9, 5))
    color = "tab:blue"
    ax1.set_xlabel("Federated Communication Round", fontsize=12, fontweight="bold")
    ax1.set_ylabel("Aggregated Huber Train Loss", color=color, fontsize=12, fontweight="bold")
    line1 = ax1.plot(rounds, train_losses, color=color, marker="o", linewidth=2.2, label="Train Loss (FedAvg)")
    ax1.tick_params(axis="y", labelcolor=color)
    ax1.grid(True, linestyle="--", alpha=0.5)

    ax2 = ax1.twinx()
    color = "tab:red"
    ax2.set_ylabel("Out-of-Sample Test MAE (Units)", color=color, fontsize=12, fontweight="bold")
    line2 = ax2.plot(rounds, test_maes, color=color, marker="s", linestyle="--", linewidth=2.2, label="Global Test MAE")
    line3 = ax2.plot(rounds, fed_val_maes, color="tab:orange", marker="^", linestyle=":", linewidth=1.8, label="Fed Val MAE")
    ax2.tick_params(axis="y", labelcolor=color)

    lines = line1 + line2 + line3
    labels = [l.get_label() for l in lines]
    ax1.legend(lines, labels, loc="upper right", frameon=True)

    plt.title("Federated Learning Convergence Across Communication Rounds (Flower FedAvg)", fontsize=13, fontweight="bold", pad=12)
    plt.tight_layout()
    convergence_plot_path = os.path.join(plots_dir, "fl_round_convergence.png")
    plt.savefig(convergence_plot_path, dpi=300)
    plt.close()
    print("Saved:", convergence_plot_path)

    # --- Plot 2: Per-Client Loss Trajectories ---
    plt.figure(figsize=(9, 5))
    client_ids = list(history[0]["client_train_losses"].keys())
    bank_labels = {
        "BB-METRO-01": "BB-METRO-01 (Metro Central)",
        "BB-HERITAGE-02": "BB-HERITAGE-02 (Heritage Regional)",
        "BB-APEX-03": "BB-APEX-03 (Apex Transfusion)"
    }
    colors = ["#2b5c8f", "#d95f02", "#7570b3"]

    for cid, col in zip(client_ids, colors):
        c_losses = [entry["client_train_losses"][cid] for entry in history]
        plt.plot(rounds, c_losses, marker="o", linewidth=2.0, color=col, label=bank_labels.get(cid, cid))

    plt.xlabel("Federated Communication Round", fontsize=12, fontweight="bold")
    plt.ylabel("Local Huber Training Loss", fontsize=12, fontweight="bold")
    plt.title("Local Training Loss Trajectories by Participating Blood Bank", fontsize=13, fontweight="bold", pad=12)
    plt.legend(frameon=True, fontsize=10)
    plt.grid(True, linestyle="--", alpha=0.5)
    plt.tight_layout()
    client_plot_path = os.path.join(plots_dir, "client_loss_trajectories.png")
    plt.savefig(client_plot_path, dpi=300)
    plt.close()
    print("Saved:", client_plot_path)

    # --- Plot 3: Centralized vs Federated Bar Comparison ---
    models = ["Centralized\nLSTM", "Centralized\nGRU", "Centralized\nXGBoost", "Federated\nLSTM (FedAvg)"]
    mae_vals = [
        centralized_metrics["LSTM (PyTorch)"]["mae"],
        centralized_metrics["GRU (PyTorch)"]["mae"],
        centralized_metrics["XGBoost Baseline"]["mae"],
        final_test_metrics["test_mae"]
    ]
    rmse_vals = [
        centralized_metrics["LSTM (PyTorch)"]["rmse"],
        centralized_metrics["GRU (PyTorch)"]["rmse"],
        centralized_metrics["XGBoost Baseline"]["rmse"],
        final_test_metrics["test_rmse"]
    ]
    wape_vals = [
        centralized_metrics["LSTM (PyTorch)"]["wape_percent"] / 20.0,  # Scaled for visual comparison
        centralized_metrics["GRU (PyTorch)"]["wape_percent"] / 20.0,
        centralized_metrics["XGBoost Baseline"]["wape_percent"] / 20.0,
        final_test_metrics["test_wape"] / 20.0
    ]

    x = np.arange(len(models))
    width = 0.26

    fig, ax = plt.subplots(figsize=(10, 5.5))
    rects1 = ax.bar(x - width, mae_vals, width, label="MAE (Units)", color="#1f77b4")
    rects2 = ax.bar(x, rmse_vals, width, label="RMSE (Units)", color="#ff7f0e")
    rects3 = ax.bar(x + width, wape_vals, width, label="WAPE (% / 20)", color="#2ca02c")

    ax.set_ylabel("Error Metric Magnitude", fontsize=12, fontweight="bold")
    ax.set_title("Benchmarking Centralized Training vs. Federated Learning (Holdout Test Set)", fontsize=13, fontweight="bold", pad=12)
    ax.set_xticks(x)
    ax.set_xticklabels(models, fontsize=11, fontweight="medium")
    ax.legend(frameon=True, fontsize=11)
    ax.grid(axis="y", linestyle="--", alpha=0.5)

    # Add value annotations
    for rect in rects1:
        height = rect.get_height()
        ax.annotate(f"{height:.2f}", xy=(rect.get_x() + rect.get_width() / 2, height),
                    xytext=(0, 3), textcoords="offset points", ha="center", va="bottom", fontsize=9, fontweight="bold")
    for rect in rects2:
        height = rect.get_height()
        ax.annotate(f"{height:.2f}", xy=(rect.get_x() + rect.get_width() / 2, height),
                    xytext=(0, 3), textcoords="offset points", ha="center", va="bottom", fontsize=9, fontweight="bold")

    plt.tight_layout()
    comparison_bar_path = os.path.join(plots_dir, "centralized_vs_federated_comparison.png")
    plt.savefig(comparison_bar_path, dpi=300)
    plt.close()
    print("Saved:", comparison_bar_path)

    # --- Plot 4: Communication & Privacy Profile ---
    plt.figure(figsize=(8, 4.5))
    categories = ["Centralized Cloud Data Pool\n(Transmitting All Raw Patient Records)", "Federated Learning (FedAvg)\n(Model Weights Only, 10 Rounds)"]
    bandwidth_mb = [36.9, fed_data["total_communication_mb"]]
    bar_colors = ["#d9534f", "#5cb85c"]

    bars = plt.bar(categories, bandwidth_mb, color=bar_colors, width=0.45)
    plt.ylabel("Data Transferred over Network (MB)", fontsize=11, fontweight="bold")
    plt.title("Network Communication Volume: Centralized vs. Federated Learning", fontsize=12, fontweight="bold", pad=12)
    plt.grid(axis="y", linestyle="--", alpha=0.5)

    for b in bars:
        h = b.get_height()
        plt.annotate(f"{h:.1f} MB", xy=(b.get_x() + b.get_width() / 2, h),
                     xytext=(0, 4), textcoords="offset points", ha="center", va="bottom", fontsize=10, fontweight="bold")

    plt.tight_layout()
    comm_plot_path = os.path.join(plots_dir, "communication_vs_centralized.png")
    plt.savefig(comm_plot_path, dpi=300)
    plt.close()
    print("Saved:", comm_plot_path)

    # 5. Save Comparison JSON
    with open(output_json_path, "w") as f:
        json.dump(comparison, f, indent=2)
    print("Comparison manifest saved to:", output_json_path)

    return comparison


if __name__ == "__main__":
    run_comparative_evaluation()
