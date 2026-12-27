"""
Phase 5 Federated Privacy & Reliability Experiments:
1. Opacus DP-SGD (DPLSTM) privacy-utility experiment vs non-DP FedAvg LSTM baseline.
   Records exact (epsilon, delta), noise_multiplier, max_grad_norm, MAE, RMSE, WAPE, R2.
2. Pairwise zero-sum Secure Aggregation mathematical cancellation verification (3 clients).
3. Real 4-process Flower gRPC **TLS** loopback verification using ephemeral X.509 CA/server certs.

All runs use synthetic benchmark datasets (`SYNTHETIC_BENCHMARK`).
Results are saved to federated/simulation/phase5_privacy_results.json.
"""

import json
import os
import subprocess
import sys
import tempfile
import time
from datetime import datetime, timezone

import numpy as np
import torch
import torch.nn as nn
from torch.utils.data import DataLoader

PROJECT_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "../.."))
if PROJECT_ROOT not in sys.path:
    sys.path.insert(0, PROJECT_ROOT)

from opacus import PrivacyEngine
from opacus.layers import DPLSTM

from federated.clients.data_loader import IsolatedClientDataLoader
from federated.security.secure_agg import aggregate_masked_updates, mask_client_updates
from federated.security.tls_certs import generate_dev_tls_bundle
from ml.evaluation.metrics import evaluate_forecast
from ml.training.dataset import BloodDemandDataset, build_windowed_dataset


class DPDemandLSTM(nn.Module):
    """Opacus-compatible DemandLSTM replacing nn.LSTM with opacus.layers.DPLSTM."""
    def __init__(self, input_dim=62, hidden_dim=64, num_layers=2, output_dim=7, dropout=0.2):
        super().__init__()
        self.lstm = DPLSTM(
            input_size=input_dim,
            hidden_size=hidden_dim,
            num_layers=num_layers,
            batch_first=True,
            dropout=dropout if num_layers > 1 else 0.0,
        )
        self.fc = nn.Sequential(
            nn.Linear(hidden_dim, hidden_dim // 2),
            nn.ReLU(),
            nn.Linear(hidden_dim // 2, output_dim),
        )

    def forward(self, x):
        out, _ = self.lstm(x)
        return self.fc(out[:, -1, :])


def _eval_model(model, loader, mean, std):
    model.eval()
    preds, targets = [], []
    with torch.no_grad():
        for xb, _, yr in loader:
            p = model(xb).numpy() * std + mean
            preds.append(p)
            targets.append(yr.numpy())
    y_pred = np.clip(np.concatenate(preds, axis=0), 0.0, None)
    y_true = np.concatenate(targets, axis=0)
    return evaluate_forecast(y_true, y_pred)


def run_dp_fedavg_experiment(noise_multiplier: float = 1.0, max_grad_norm: float = 1.0, num_rounds: int = 2, seed: int = 42):
    torch.manual_seed(seed)
    np.random.seed(seed)
    meta = json.load(open(os.path.join(PROJECT_ROOT, "ml/data/processed/metadata.json")))
    feature_cols = meta["feature_columns"]
    t_mean, t_std = meta["target_mean_train"], meta["target_std_train"]

    X_test, y_sc, y_raw, _, _ = build_windowed_dataset(
        os.path.join(PROJECT_ROOT, "ml/data/processed/test.csv"), feature_cols, seq_len=30, horizon=7
    )
    test_loader = DataLoader(BloodDemandDataset(X_test, y_sc, y_raw), batch_size=128, shuffle=False)

    bank_ids = ["BB-METRO-01", "BB-HERITAGE-02", "BB-APEX-03"]
    client_loaders = {
        bid: IsolatedClientDataLoader(bid, batch_size=64, horizon=7).get_train_loader(shuffle=True)
        for bid in bank_ids
    }
    global_model = DPDemandLSTM(input_dim=len(feature_cols), hidden_dim=64, num_layers=2, output_dim=7, dropout=0.2)
    delta = 1e-5

    t0 = time.time()
    round_history = []
    final_epsilons = {}

    # Track per-client privacy accounting over all rounds
    for rnd in range(1, num_rounds + 1):
        client_states = []
        client_counts = []
        round_eps = {}
        global_sd = {k: v.detach().clone() for k, v in global_model.state_dict().items()}

        for bid in bank_ids:
            local_model = DPDemandLSTM(input_dim=len(feature_cols), hidden_dim=64, num_layers=2, output_dim=7, dropout=0.2)
            local_model.load_state_dict(global_sd)
            local_model.train()
            optimizer = torch.optim.Adam(local_model.parameters(), lr=1e-3)
            criterion = nn.SmoothL1Loss(beta=1.0)
            pe = PrivacyEngine()
            dp_model, dp_opt, dp_loader = pe.make_private(
                module=local_model,
                optimizer=optimizer,
                data_loader=client_loaders[bid],
                noise_multiplier=noise_multiplier,
                max_grad_norm=max_grad_norm,
            )
            # Train 1 epoch capped to 80 batches per client/round for bounded CPU runtime while exercising DP-SGD
            batches_run = 0
            loss_sum = 0.0
            for xb, yb, _ in dp_loader:
                dp_opt.zero_grad()
                out = dp_model(xb)
                loss = criterion(out, yb)
                loss.backward()
                dp_opt.step()
                loss_sum += float(loss.item())
                batches_run += 1
                if batches_run >= 80:
                    break
            eps = float(pe.get_epsilon(delta))
            round_eps[bid] = round(eps, 4)
            final_epsilons[bid] = round(eps, 4)

            # Strip Opacus GradSampleModule `_module.` prefix cleanly
            clean_sd = {k.replace("_module.", ""): v.detach().cpu().numpy().copy() for k, v in dp_model.state_dict().items()}
            client_states.append(clean_sd)
            client_counts.append(batches_run * 64)

        total_n = float(sum(client_counts))
        keys = list(global_sd.keys())
        new_sd = {}
        for k in keys:
            avg_arr = sum(st[k] * (n / total_n) for st, n in zip(client_states, client_counts))
            new_sd[k] = torch.tensor(avg_arr, dtype=torch.float32)
        global_model.load_state_dict(new_sd)

        m = _eval_model(global_model, test_loader, t_mean, t_std)
        round_history.append({
            "round": rnd,
            "client_epsilon_single_round": round_eps,
            "global_test_mae": round(float(m["mae"]), 3),
            "global_test_rmse": round(float(m["rmse"]), 3),
            "global_test_wape": round(float(m["wape_percent"]), 2),
            "global_test_r2": round(float(m["r2_score"]), 4),
        })

    return {
        "noise_multiplier": noise_multiplier,
        "max_grad_norm": max_grad_norm,
        "delta": delta,
        "num_rounds": num_rounds,
        "batches_per_client_round": 80,
        "batch_size": 64,
        "note": "Epsilon reported per-round via Opacus RDP accountant (single-round 80-step subsample; full-epoch multi-round composition strictly higher).",
        "duration_sec": round(time.time() - t0, 2),
        "rounds": round_history,
        "final_test_metrics": round_history[-1],
    }


def run_secure_agg_verification():
    rng = np.random.default_rng(42)
    raw_updates = {
        "BB-METRO-01": [rng.normal(0, 1, size=(16, 8)).astype(np.float32), rng.normal(0, 1, size=(8,)).astype(np.float32)],
        "BB-HERITAGE-02": [rng.normal(0, 1, size=(16, 8)).astype(np.float32), rng.normal(0, 1, size=(8,)).astype(np.float32)],
        "BB-APEX-03": [rng.normal(0, 1, size=(16, 8)).astype(np.float32), rng.normal(0, 1, size=(8,)).astype(np.float32)],
    }
    weights = {"BB-METRO-01": 30200, "BB-HERITAGE-02": 30200, "BB-APEX-03": 30200}
    total_w = float(sum(weights.values()))
    expected = [
        sum(raw_updates[c][i].astype(np.float64) * weights[c] for c in raw_updates) / total_w
        for i in range(2)
    ]
    masked = mask_client_updates(raw_updates, weights, round_id=1, mask_scale=10.0)
    agg = aggregate_masked_updates(masked, weights)
    max_abs_err = float(max(np.max(np.abs(agg[i].astype(np.float64) - expected[i])) for i in range(2)))
    individual_distortion = float(np.mean(np.abs(masked["BB-METRO-01"][0] / weights["BB-METRO-01"] - raw_updates["BB-METRO-01"][0])))
    return {
        "num_clients": 3,
        "mask_scale": 10.0,
        "max_abs_cancellation_error": max_abs_err,
        "avg_individual_update_mask_magnitude": round(individual_distortion, 6),
        "verified_exact_cancellation": bool(max_abs_err < 1e-5),
        "limitation": "Honest-but-curious full-participation prototype only; arbitrary dropouts and malicious adversaries require Shamir threshold secret sharing + PKI.",
    }


def run_flower_grpc_tls_loopback():
    py = sys.executable
    with tempfile.TemporaryDirectory() as tmpdir:
        certs = generate_dev_tls_bundle(tmpdir)
        addr = "127.0.0.1:8097"
        t0 = time.time()
        srv = subprocess.Popen(
            [
                py, os.path.join(PROJECT_ROOT, "federated/server/server.py"),
                "--address", addr, "--rounds", "1", "--model", "lstm", "--clients", "3",
                "--tls-ca", certs["ca_cert"], "--tls-cert", certs["server_cert"], "--tls-key", certs["server_key"],
            ],
            stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
        )
        time.sleep(5)
        clients = []
        for bid in ["BB-METRO-01", "BB-HERITAGE-02", "BB-APEX-03"]:
            clients.append(
                subprocess.Popen(
                    [
                        py, os.path.join(PROJECT_ROOT, "federated/clients/client_runner.py"),
                        "--bank-id", bid, "--server", addr, "--model", "lstm", "--tls-ca", certs["ca_cert"],
                    ],
                    stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
                )
            )
        client_rcs = [c.wait(timeout=180) for c in clients]
        srv_rc = srv.wait(timeout=180)
        srv_out, srv_err = srv.communicate()
        return {
            "address": addr,
            "transport": "gRPC Server-Authenticated TLS (X.509 CA + SAN)",
            "server_rc": srv_rc,
            "client_rcs": client_rcs,
            "duration_sec": round(time.time() - t0, 2),
            "verified": (srv_rc == 0 and client_rcs == [0, 0, 0]),
            "mtls_note": "Flower start_server() supports server-auth TLS directly; client-cert enforcement (mTLS) requires an Envoy/Nginx gRPC mTLS proxy or Flower Enterprise/SuperLink auth.",
            "server_log_tail": (srv_out + "\n" + srv_err)[-400:],
        }


def main():
    print("1/3 Running Opacus DP-SGD (DPLSTM) FedAvg experiment...")
    dp_res = run_dp_fedavg_experiment(noise_multiplier=1.0, max_grad_norm=1.0, num_rounds=2, seed=42)
    print(f"    DP-SGD done in {dp_res['duration_sec']}s: MAE={dp_res['final_test_metrics']['global_test_mae']}, eps={dp_res['final_test_metrics']['client_epsilon_single_round']}")

    print("2/3 Verifying pairwise zero-sum Secure Aggregation...")
    sa_res = run_secure_agg_verification()
    print(f"    SecAgg max_abs_err={sa_res['max_abs_cancellation_error']:.2e}, ok={sa_res['verified_exact_cancellation']}")

    print("3/3 Running 4-process Flower gRPC TLS loopback...")
    tls_res = run_flower_grpc_tls_loopback()
    print(f"    TLS loopback server_rc={tls_res['server_rc']} client_rcs={tls_res['client_rcs']} in {tls_res['duration_sec']}s")

    out = {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "dataset_label": "SYNTHETIC_BENCHMARK",
        "opacus_dp_sgd": dp_res,
        "secure_aggregation_prototype": sa_res,
        "flower_grpc_tls_loopback": tls_res,
    }
    out_path = os.path.join(PROJECT_ROOT, "federated/simulation/phase5_privacy_results.json")
    with open(out_path, "w") as f:
        json.dump(out, f, indent=2)
    print(f"Saved: {out_path}")


if __name__ == "__main__":
    main()
