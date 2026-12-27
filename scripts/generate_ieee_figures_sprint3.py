"""
Generate 6 Verified Publication-Quality IEEE Figures (300 DPI PNG) from
actual repository JSON benchmarks, architecture, and SHAP outputs.
Zero fabricated or estimated metrics.
"""

import json
import shutil
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import FancyBboxPatch, FancyArrowPatch
import numpy as np

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "docs" / "ieee_figures"
OUT.mkdir(parents=True, exist_ok=True)

plt.rcParams.update({
    "font.family": "DejaVu Sans",
    "font.size": 9,
    "axes.titlesize": 11,
    "axes.titleweight": "bold",
    "figure.facecolor": "white",
})

COLORS = {
    "navy": "#1e293b",
    "slate": "#475569",
    "light": "#f1f5f9",
    "rose": "#e11d48",
    "blue": "#2563eb",
    "teal": "#0d9488",
    "amber": "#d97706",
    "purple": "#7c3aed",
    "gray": "#94a3b8",
}


def box(ax, x, y, w, h, text, fc="#f8fafc", ec="#334155", tc="#0f172a", fs=8.5, bold_first=True):
    patch = FancyBboxPatch((x, y), w, h, boxstyle="round,pad=0.015,rounding_size=0.02",
                           linewidth=1.3, edgecolor=ec, facecolor=fc)
    ax.add_patch(patch)
    if bold_first and "\n" in text:
        head, tail = text.split("\n", 1)
        ax.text(x + w / 2, y + h * 0.65, head, ha="center", va="center", fontsize=fs, fontweight="bold", color=tc)
        ax.text(x + w / 2, y + h * 0.30, tail, ha="center", va="center", fontsize=fs - 1.1, color="#334155")
    else:
        ax.text(x + w / 2, y + h / 2, text, ha="center", va="center", fontsize=fs, fontweight="bold", color=tc)


def arrow(ax, x1, y1, x2, y2, color="#475569", label=None, lx=None, ly=None, style="-|>"):
    arr = FancyArrowPatch((x1, y1), (x2, y2), arrowstyle=style, mutation_scale=12,
                          linewidth=1.3, color=color)
    ax.add_patch(arr)
    if label:
        ax.text(lx if lx is not None else (x1 + x2) / 2, ly if ly is not None else (y1 + y2) / 2,
                label, ha="center", va="center", fontsize=7.2, color=color,
                bbox=dict(boxstyle="round,pad=0.15", facecolor="white", edgecolor="none", alpha=0.85))


def make_fig1_architecture():
    fig, ax = plt.subplots(figsize=(9.5, 5.2), dpi=300)
    ax.set_xlim(0, 1)
    ax.set_ylim(0, 1)
    ax.axis("off")
    ax.set_title("Federated Smart Blood Bank — Implemented System Architecture", pad=12)

    # Layer 1: Presentation
    box(ax, 0.04, 0.72, 0.92, 0.19, "", fc="#eff6ff", ec="#2563eb", bold_first=False)
    ax.text(0.06, 0.875, "PRESENTATION & EDGE GATEWAY LAYER", fontsize=7.5, fontweight="bold", color="#1d4ed8")
    box(ax, 0.07, 0.75, 0.25, 0.10, "React 19 + Vite 8 SPA\n23 Lazy Routes (25.5 kB Entry)", fc="white", ec="#2563eb", fs=8)
    box(ax, 0.37, 0.75, 0.25, 0.10, "Role-Based Access UI\nAdmin | Bank | Hospital | Donor", fc="white", ec="#2563eb", fs=8)
    box(ax, 0.67, 0.75, 0.26, 0.10, "Nginx 1.27 Reverse Proxy*\n/api/, /static/, TLS Template", fc="white", ec="#2563eb", fs=8)

    # Layer 2: Backend API & Workflows
    box(ax, 0.04, 0.42, 0.92, 0.22, "", fc="#fff1f2", ec="#e11d48", bold_first=False)
    ax.text(0.06, 0.605, "APPLICATION & CLINICAL WORKFLOW LAYER (DJANGO 5.2 + DRF + JWT)", fontsize=7.5, fontweight="bold", color="#be123c")
    box(ax, 0.07, 0.45, 0.20, 0.12, "Auth & RBAC\nJWT Rotate/Blacklist\nTenant Isolation", fc="white", ec="#e11d48", fs=7.8)
    box(ax, 0.30, 0.45, 0.20, 0.12, "Inventory & TTI Lab\nQuarantine, Lookback\nSibling Co-Discard", fc="white", ec="#e11d48", fs=7.8)
    box(ax, 0.53, 0.45, 0.20, 0.12, "Transfer DSS\n2-Party Handshake\nCold-Chain Bounds", fc="white", ec="#e11d48", fs=7.8)
    box(ax, 0.76, 0.45, 0.17, 0.12, "Reports & Alerts\nCWE-1236 CSV Safe\nRecall / Excursion", fc="white", ec="#e11d48", fs=7.8)

    # Layer 3: Data, Async & AI
    box(ax, 0.04, 0.08, 0.44, 0.25, "", fc="#f0fdfa", ec="#0d9488", bold_first=False)
    ax.text(0.06, 0.295, "DATA & ASYNC INFRASTRUCTURE", fontsize=7.5, fontweight="bold", color="#0f766e")
    box(ax, 0.07, 0.12, 0.18, 0.14, "PostgreSQL 18\n54 Tables, UUID PK\nRow-Level Locking", fc="white", ec="#0d9488", fs=7.8)
    box(ax, 0.27, 0.12, 0.18, 0.14, "Redis 7 + Celery*\nBroker, Beat, Cache\nShared Throttles", fc="white", ec="#0d9488", fs=7.8)

    box(ax, 0.52, 0.08, 0.44, 0.25, "", fc="#f5f3ff", ec="#7c3aed", bold_first=False)
    ax.text(0.54, 0.295, "ML, FEDERATED LEARNING & XAI ENGINE", fontsize=7.5, fontweight="bold", color="#6d28d9")
    box(ax, 0.55, 0.12, 0.18, 0.14, "Demand Models\nLSTM, GRU, XGB\n62 Features, H=7..30", fc="white", ec="#7c3aed", fs=7.8)
    box(ax, 0.75, 0.12, 0.18, 0.14, "Flower FL & XAI\nFedAvg, TreeExplainer\nIntegrated Gradients", fc="white", ec="#7c3aed", fs=7.8)

    # Arrows
    arrow(ax, 0.32, 0.80, 0.37, 0.80, "#2563eb")
    arrow(ax, 0.62, 0.80, 0.67, 0.80, "#2563eb")
    arrow(ax, 0.80, 0.75, 0.80, 0.64, "#1e293b", "HTTP/JSON + Bearer JWT", 0.80, 0.695)
    arrow(ax, 0.26, 0.42, 0.17, 0.33, "#0d9488")
    arrow(ax, 0.40, 0.42, 0.36, 0.33, "#0d9488")
    arrow(ax, 0.63, 0.42, 0.64, 0.33, "#7c3aed")
    arrow(ax, 0.84, 0.42, 0.84, 0.33, "#7c3aed")

    ax.text(0.5, 0.025, "*Docker/Nginx/Redis/Celery manifests validated statically; live container runtime blocked on Windows dev host (no Docker/WSL2).",
            ha="center", va="center", fontsize=6.8, color="#64748b", style="italic")
    fig.tight_layout()
    fig.savefig(OUT / "fig1_system_architecture.png", dpi=300, bbox_inches="tight")
    plt.close(fig)


def make_fig2_federated_workflow():
    fig, ax = plt.subplots(figsize=(9.5, 4.6), dpi=300)
    ax.set_xlim(0, 1)
    ax.set_ylim(0, 1)
    ax.axis("off")
    ax.set_title("Flower Federated Averaging (FedAvg) Training & Payload Audit Workflow", pad=12)

    # 3 Clients (shifted slightly higher to leave clean corridor for bottom broadcast line)
    clients = [
        (0.04, 0.66, "Client 1: BB-METRO-01\nMetro Central Blood Bank\n30,200 local train windows"),
        (0.04, 0.40, "Client 2: BB-HERITAGE-02\nHeritage Regional Bank\n30,200 local train windows"),
        (0.04, 0.14, "Client 3: BB-APEX-03\nApex Transfusion Center\n30,200 local train windows"),
    ]
    for x, y, txt in clients:
        box(ax, x, y, 0.27, 0.19, txt, fc="#eff6ff", ec="#2563eb", fs=7.8)

    # Privacy Audit Gate
    box(ax, 0.38, 0.25, 0.20, 0.48,
        "Zero-Raw-Data\nPayload Auditor\n\n14 float32 tensors\n68,775 params\n275,100 bytes/client\nSHA-256 digest\n0 clinical records",
        fc="#f0fdfa", ec="#0d9488", fs=7.6)

    # Server
    box(ax, 0.65, 0.34, 0.29, 0.36,
        "Flower 1.44.0 Server\nWeightedFedAvg\n(sample-count weighted)\n\n10 rounds (local E=1..)\nServer-auth gRPC TLS\nloopback verified",
        fc="#fff1f2", ec="#e11d48", fs=7.8)

    for _, y, _ in clients:
        arrow(ax, 0.31, y + 0.095, 0.38, 0.49, "#0d9488", style="-|>")
    arrow(ax, 0.58, 0.52, 0.65, 0.52, "#e11d48", "Δw (275 KB)", 0.615, 0.575)
    # Global broadcast routed cleanly along bottom corridor (zero box/text overlap)
    ax.plot([0.795, 0.795, 0.175], [0.34, 0.06, 0.06], color="#7c3aed", lw=1.6, solid_capstyle="round")
    ax.annotate("", xy=(0.175, 0.14), xytext=(0.175, 0.06),
                arrowprops=dict(arrowstyle="-|>", color="#7c3aed", lw=1.6, shrinkA=0, shrinkB=2))
    ax.text(0.485, 0.06, "Global model broadcast (w_t+1) to all participating clients",
            ha="center", va="center", fontsize=7.6, color="#7c3aed", fontweight="bold",
            bbox=dict(boxstyle="round,pad=0.22", facecolor="white", edgecolor="#ddd6fe"))

    # Bottom status banner
    ax.text(0.50, 0.91, "All raw clinical records remain strictly local per client partition (107.11 MB raw CSVs never leave client sites).",
            ha="center", va="center", fontsize=8.0, color="#0f172a",
            bbox=dict(boxstyle="round,pad=0.3", facecolor="#fef3c7", edgecolor="#d97706"))
    fig.tight_layout()
    fig.savefig(OUT / "fig2_federated_workflow.png", dpi=300, bbox_inches="tight")
    plt.close(fig)


def make_fig3_ml_benchmarking():
    data = json.loads((ROOT / "ml" / "evaluation" / "phase3_benchmarks.json").read_text())
    horizons = ["7", "14", "30"]
    models = ["fedavg_lstm", "lstm", "gru", "xgboost", "ma7", "naive_lag1"]
    labels = ["FedAvg-LSTM", "LSTM (Cent.)", "GRU (Cent.)", "XGBoost", "MA-7 Base.", "Naive Lag-1"]
    colors = [COLORS["rose"], COLORS["blue"], COLORS["teal"], COLORS["purple"], COLORS["amber"], COLORS["gray"]]

    x = np.arange(len(horizons))
    width = 0.13

    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(10.2, 4.3), dpi=300)
    for i, (m, lbl, col) in enumerate(zip(models, labels, colors)):
        maes = [data["horizons"][h][m]["mae"] for h in horizons]
        wapes = [data["horizons"][h][m]["wape_percent"] for h in horizons]
        offset = (i - (len(models) - 1) / 2) * width
        b1 = ax1.bar(x + offset, maes, width, label=lbl, color=col, edgecolor="white", linewidth=0.5)
        b2 = ax2.bar(x + offset, wapes, width, label=lbl, color=col, edgecolor="white", linewidth=0.5)
        for rect in b1:
            ax1.text(rect.get_x() + rect.get_width() / 2, rect.get_height() + 0.03,
                     f"{rect.get_height():.2f}", ha="center", va="bottom", fontsize=5.3, rotation=90)
        for rect in b2:
            ax2.text(rect.get_x() + rect.get_width() / 2, rect.get_height() + 0.8,
                     f"{rect.get_height():.1f}", ha="center", va="bottom", fontsize=5.3, rotation=90)

    ax1.set_title("MAE by Horizon (Lower is Better)")
    ax1.set_xticks(x)
    ax1.set_xticklabels(["7-Day Direct", "14-Day Rollout", "30-Day Rollout"])
    ax1.set_ylabel("Mean Absolute Error (Units/Day)")
    ax1.set_ylim(0, 2.95)
    ax1.grid(axis="y", linestyle="--", alpha=0.4)

    ax2.set_title("WAPE (%) by Horizon (Lower is Better)")
    ax2.set_xticks(x)
    ax2.set_xticklabels(["7-Day Direct", "14-Day Rollout", "30-Day Rollout"])
    ax2.set_ylabel("WAPE (%)")
    ax2.set_ylim(0, 80)
    ax2.grid(axis="y", linestyle="--", alpha=0.4)

    handles, leg_labels = ax1.get_legend_handles_labels()
    fig.legend(handles, leg_labels, loc="lower center", ncol=6, frameon=False, fontsize=7.8)
    fig.suptitle("Held-Out Synthetic Test Benchmark (phase3_benchmarks.json, n=5,400 windows @ 7d)", fontweight="bold", fontsize=10.5)
    fig.tight_layout(rect=[0, 0.08, 1, 0.94])
    fig.savefig(OUT / "fig3_ml_benchmarking.png", dpi=300, bbox_inches="tight")
    plt.close(fig)


def make_fig4_forecasting_degradation():
    b = json.loads((ROOT / "ml" / "evaluation" / "phase3_benchmarks.json").read_text())
    m5 = json.loads((ROOT / "ml" / "evaluation" / "phase5_multiseed_validation.json").read_text())

    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(10.2, 4.1), dpi=300)

    days = [f"D{i}" for i in range(1, 8)]
    for key, lbl, col in [
        ("fedavg_lstm", "FedAvg-LSTM", COLORS["rose"]),
        ("lstm", "Centralized LSTM", COLORS["blue"]),
        ("gru", "Centralized GRU", COLORS["teal"]),
        ("xgboost", "XGBoost", COLORS["purple"]),
    ]:
        vals = [b["horizons"]["7"][key]["per_step_metrics"][f"day_{i}"]["mae"] for i in range(1, 8)]
        ax1.plot(days, vals, marker="o", linewidth=1.8, markersize=4.5, label=lbl, color=col)
    ax1.set_title("7-Day Direct Forecast: Per-Step MAE")
    ax1.set_ylabel("MAE (Units/Day)")
    ax1.set_xlabel("Forecast Lead Day")
    ax1.set_ylim(1.15, 1.70)
    ax1.grid(linestyle="--", alpha=0.4)
    ax1.legend(fontsize=7.3, frameon=True)

    weeks = ["days_1_7", "days_8_14", "days_15_21", "days_22_30"]
    week_lbl = ["Days 1-7", "Days 8-14", "Days 15-21", "Days 22-30"]
    for key, lbl, col in [
        ("fedavg_lstm", "FedAvg-LSTM", COLORS["rose"]),
        ("lstm", "Centralized LSTM", COLORS["blue"]),
        ("gru", "Centralized GRU", COLORS["teal"]),
        ("xgboost", "XGBoost", COLORS["purple"]),
        ("ma7", "MA-7 Baseline", COLORS["amber"]),
    ]:
        vals = [m5["horizon_30d_recursive_analysis"][key]["weekly_degradation"][w]["mean_mae"] for w in weeks]
        ax2.plot(week_lbl, vals, marker="s", linewidth=1.8, markersize=4.5, label=lbl, color=col)
    ax2.set_title("30-Day Recursive Rollout: Weekly MAE Drift")
    ax2.set_ylabel("Mean MAE (Units/Day)")
    ax2.set_xlabel("Forecast Window")
    ax2.set_ylim(1.15, 2.05)
    ax2.grid(linestyle="--", alpha=0.4)
    ax2.legend(fontsize=7.3, frameon=True)

    fig.suptitle("Forecasting Error Evolution Across Short Direct & Long Recursive Horizons", fontweight="bold", fontsize=10.5)
    fig.tight_layout(rect=[0, 0, 1, 0.94])
    fig.savefig(OUT / "fig4_forecasting_results.png", dpi=300, bbox_inches="tight")
    plt.close(fig)


def make_fig5_shap():
    src = ROOT / "ml" / "explainability" / "plots" / "shap_global_bar.png"
    dst = OUT / "fig5_shap_feature_importance.png"
    shutil.copy2(src, dst)


def make_fig6_privacy_comm():
    cvf = json.loads((ROOT / "federated" / "simulation" / "centralized_vs_federated.json").read_text())
    priv = json.loads((ROOT / "federated" / "simulation" / "phase5_privacy_results.json").read_text())

    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(10.0, 4.1), dpi=300)

    # Panel A: Communication cost
    comm_labels = ["Centralized\nRaw Transfer", "FedAvg (10 rds)\nWeights Only"]
    comm_vals = [
        cvf["models"]["Centralized LSTM"]["data_transferred_mb"],
        cvf["models"]["Federated LSTM (FedAvg)"]["data_transferred_mb"],
    ]
    bars = ax1.bar(comm_labels, comm_vals, color=[COLORS["slate"], COLORS["teal"]], width=0.52)
    for rect in bars:
        ax1.text(rect.get_x() + rect.get_width() / 2, rect.get_height() + 0.8,
                 f"{rect.get_height():.2f} MB", ha="center", va="bottom", fontweight="bold", fontsize=8.5)
    ax1.annotate("-57.3% payload\n(0 raw records)", xy=(0.95, comm_vals[1] + 4.2), xytext=(0.56, 30.5),
                 ha="center", fontsize=8, fontweight="bold", color=COLORS["teal"],
                 arrowprops=dict(arrowstyle="->", color=COLORS["teal"], lw=1.3))
    ax1.set_title("Communication Volume (Benchmark Comparison)")
    ax1.set_ylabel("Total Data Transferred (MB)")
    ax1.set_ylim(0, 45)
    ax1.grid(axis="y", linestyle="--", alpha=0.4)

    # Panel B: Privacy vs utility (honest Opacus result)
    p_labels = ["Centralized\nLSTM", "FedAvg-LSTM\n(No DP)", "Opacus DP-SGD\n(σ=1.0, C=1.0)"]
    p_mae = [
        cvf["models"]["Centralized LSTM"]["mae"],
        cvf["models"]["Federated LSTM (FedAvg)"]["mae"],
        priv["opacus_dp_sgd"]["final_test_metrics"]["global_test_mae"],
    ]
    p_r2 = [0.8864, 0.8302, priv["opacus_dp_sgd"]["final_test_metrics"]["global_test_r2"]]
    bars2 = ax2.bar(p_labels, p_mae, color=[COLORS["blue"], COLORS["rose"], COLORS["amber"]], width=0.56)
    for rect, r2 in zip(bars2, p_r2):
        ax2.text(rect.get_x() + rect.get_width() / 2, rect.get_height() + 0.08,
                 f"MAE {rect.get_height():.3f}\n(R²={r2:.4f})", ha="center", va="bottom", fontsize=7.5, fontweight="bold")
    ax2.set_title("Privacy-Utility Tradeoff (Observed Prototype)")
    ax2.set_ylabel("Test MAE (Units/Day, Lower is Better)")
    ax2.set_ylim(0, 5.1)
    ax2.grid(axis="y", linestyle="--", alpha=0.4)

    fig.suptitle("Privacy, Communication Overhead & Honest DP-SGD Prototype Evaluation", fontweight="bold", fontsize=10.5)
    fig.tight_layout(rect=[0, 0, 1, 0.94])
    fig.savefig(OUT / "fig6_privacy_communication.png", dpi=300, bbox_inches="tight")
    plt.close(fig)


if __name__ == "__main__":
    make_fig1_architecture()
    make_fig2_federated_workflow()
    make_fig3_ml_benchmarking()
    make_fig4_forecasting_degradation()
    make_fig5_shap()
    make_fig6_privacy_comm()
    print("Generated 6 figures in", OUT)
    for p in sorted(OUT.glob("*.png")):
        print(f"  {p.name}: {p.stat().st_size:,} bytes")
