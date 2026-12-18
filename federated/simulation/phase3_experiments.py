"""
Phase 3 Reproducible Federated Learning Experiments (Flower + WeightedFedAvg).

Executes genuinely trained, seeded experiments on the 3 isolated synthetic client
partitions (BB-METRO-01, BB-HERITAGE-02, BB-APEX-03) and records:
1. Local-Only LSTM per bank (trained strictly on private data, evaluated on both
   local test split AND global pooled test split to expose non-IID generalization).
2. Flower FedAvg LSTM (3/3 full participation, 4 rounds, 1 local epoch/round) with:
   - exact per-client & global parameter-delta L2 norm proof (weights genuinely change!)
   - mathematical FedAvg weighted-average verification against manual weighted mean
   - ParameterPrivacyAuditor SHA-256 weight-only payload checks
3. Flower FedAvg LSTM with Client Dropout (drops BB-APEX-03 in Round 2 with explicit
   failure list, proving 2/3 quorum succeeds and tracks participation/recovery).
4. Saves artifacts strictly under federated/simulation/phase3_experiments.json and
   federated/checkpoints/phase3_*.pt (preserving the original 10-round global_fedavg_lstm.pt!).

Privacy honesty: Payload inspection verifies float32 tensors only (zero string/object
records). Formal DP-SGD, Secure Aggregation, and gRPC mTLS are NOT implemented.
"""

import json
import os
import random
import sys
import time
from datetime import datetime
from pathlib import Path
from typing import Dict, List, Tuple

import numpy as np
import torch
import torch.nn as nn
from torch.optim import AdamW

REPO_ROOT = Path(__file__).resolve().parents[2]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from flwr.common import (
    Code,
    EvaluateRes,
    FitRes,
    Status,
    ndarrays_to_parameters,
    parameters_to_ndarrays,
)

from federated.clients.blood_bank_client import BloodBankFlowerClient
from federated.clients.privacy_verifier import ParameterPrivacyAuditor
from federated.server.server import FederatedServerCoordinator
from federated.strategy.weighted_fedavg import WeightedFedAvg
from ml.evaluation.metrics import evaluate_forecast
from ml.models.inference import compute_file_sha256

CLIENT_SPECS = [
    {"client_id": "BB-METRO-01", "bank_name": "Metro Central Blood Bank"},
    {"client_id": "BB-HERITAGE-02", "bank_name": "Heritage Regional Blood Bank"},
    {"client_id": "BB-APEX-03", "bank_name": "Apex Regional Transfusion Center"},
]

PRIVACY_DISCLAIMER = (
    "Weight-only payload structure audited (float32 numpy tensors, zero raw clinical "
    "records, SHA-256 digest logged). Formal Differential Privacy (DP-SGD), Secure "
    "Aggregation (SecAgg), and gRPC mTLS are NOT implemented in this run."
)


def set_seed(seed: int = 42):
    random.seed(seed)
    np.random.seed(seed)
    torch.manual_seed(seed)


def _l2_param_delta(before: List[np.ndarray], after: List[np.ndarray]) -> float:
    sq = sum(float(np.sum((a.astype(np.float64) - b.astype(np.float64)) ** 2)) for b, a in zip(before, after))
    return float(np.sqrt(sq))


def _manual_weighted_fedavg(client_updates: List[Tuple[List[np.ndarray], int]]) -> List[np.ndarray]:
    total_n = sum(n for _, n in client_updates)
    agg = [np.zeros_like(p, dtype=np.float64) for p in client_updates[0][0]]
    for params, n in client_updates:
        w = n / float(total_n)
        for i, p in enumerate(params):
            agg[i] += w * p.astype(np.float64)
    return [a.astype(np.float32) for a in agg]


def _total_raw_client_csv_bytes() -> int:
    total = 0
    base = REPO_ROOT / "ml" / "data" / "federated_clients"
    for spec in CLIENT_SPECS:
        for split in ("train.csv", "val.csv", "test.csv"):
            p = base / spec["client_id"] / split
            if p.exists():
                total += p.stat().st_size
    return total


def _make_client(spec: Dict, model_type: str = "lstm", local_epochs: int = 1, lr: float = 1e-3, batch_size: int = 256):
    return BloodBankFlowerClient(
        client_id=spec["client_id"],
        bank_name=spec["bank_name"],
        model_type=model_type,
        input_dim=62,
        output_dim=7,
        data_base_dir=str(REPO_ROOT / "ml" / "data" / "federated_clients"),
        batch_size=batch_size,
        local_epochs=local_epochs,
        lr=lr,
    )


def _eval_client_on_loader(model: torch.nn.Module, loader, target_mean: float, target_std: float) -> Dict:
    model.eval()
    preds, trues = [], []
    with torch.no_grad():
        for xb, _, y_raw in loader:
            out = model(xb).cpu().numpy()
            preds.append((out * target_std) + target_mean)
            trues.append(y_raw.numpy())
    y_pred = np.clip(np.concatenate(preds, axis=0), 0.0, None)
    y_true = np.concatenate(trues, axis=0)
    return evaluate_forecast(y_true, y_pred)


def run_local_only_baselines(seed: int = 42, epochs: int = 3, lr: float = 1e-3) -> Dict:
    print("\n" + "=" * 80)
    print(f"EXPERIMENT 1: LOCAL-ONLY LSTM BASELINES (3 Independent Banks, {epochs} epochs, seed={seed})")
    print("=" * 80)
    server = FederatedServerCoordinator(
        model_type="lstm",
        num_rounds=1,
        checkpoint_dir=str(REPO_ROOT / "federated" / "checkpoints"),
        test_data_path=str(REPO_ROOT / "ml" / "data" / "processed" / "test.csv"),
        metadata_path=str(REPO_ROOT / "ml" / "data" / "processed" / "metadata.json"),
    )
    results = {}
    for spec in CLIENT_SPECS:
        set_seed(seed)
        c = _make_client(spec, local_epochs=epochs, lr=lr)
        init_params = c.get_parameters()
        updated_params, num_examples, fit_metrics = c.fit(init_params, {"local_epochs": epochs, "lr": lr})
        delta = _l2_param_delta(init_params, updated_params)
        local_test = _eval_client_on_loader(c.model, c.test_loader, c.target_mean, c.target_std)
        global_test = _eval_client_on_loader(c.model, server.test_loader, server.target_mean, server.target_std)
        results[spec["client_id"]] = {
            "bank_name": spec["bank_name"],
            "train_examples": num_examples,
            "train_loss": fit_metrics["train_loss"],
            "parameter_delta_l2_norm": round(delta, 4),
            "local_test_metrics": local_test,
            "global_test_metrics": global_test,
            "train_duration_sec": fit_metrics["fit_duration_seconds"],
        }
        print(
            f"  [Local] {spec['client_id']} | dW_L2={delta:.3f} | "
            f"Local MAE={local_test['mae']:.3f} | Global MAE={global_test['mae']:.3f} | "
            f"Global WAPE={global_test['wape_percent']:.2f}% | R2={global_test['r2_score']}"
        )
    return results


def run_flower_experiment(
    experiment_name: str,
    num_rounds: int = 4,
    local_epochs: int = 1,
    lr: float = 1e-3,
    seed: int = 42,
    dropout_schedule: Dict[int, List[str]] = None,
    min_fit_clients: int = 2,
    save_checkpoint_name: str = None,
) -> Dict:
    dropout_schedule = dropout_schedule or {}
    print("\n" + "=" * 80)
    print(f"FLOWER EXPERIMENT: {experiment_name} (rounds={num_rounds}, epochs={local_epochs}, seed={seed}, dropout={dropout_schedule})")
    print("=" * 80)
    set_seed(seed)

    server = FederatedServerCoordinator(
        model_type="lstm",
        num_rounds=num_rounds,
        checkpoint_dir=str(REPO_ROOT / "federated" / "checkpoints"),
        test_data_path=str(REPO_ROOT / "ml" / "data" / "processed" / "test.csv"),
        metadata_path=str(REPO_ROOT / "ml" / "data" / "processed" / "metadata.json"),
    )
    clients = [_make_client(spec, local_epochs=local_epochs, lr=lr) for spec in CLIENT_SPECS]

    initial_parameters = server.get_initial_parameters()
    initial_ndarrays = parameters_to_ndarrays(initial_parameters)
    init_audit = ParameterPrivacyAuditor.audit_parameter_payload(initial_ndarrays, client_id=f"{experiment_name}-INIT")

    strategy = WeightedFedAvg(
        min_fit_clients=min_fit_clients,
        min_evaluate_clients=min_fit_clients,
        min_available_clients=min_fit_clients,
        initial_parameters=initial_parameters,
        local_epochs=local_epochs,
        client_lr=lr,
    )

    current_parameters = initial_parameters
    rounds_out = []
    t_start = time.time()

    for r in range(1, num_rounds + 1):
        r_start = time.time()
        dropped_ids = set(dropout_schedule.get(r, []))
        prev_ndarrays = parameters_to_ndarrays(current_parameters)

        fit_results = []
        failures = []
        manual_updates = []
        client_records = []

        for c in clients:
            if c.client_id in dropped_ids:
                reason = f"Simulated network dropout in round {r}"
                failures.append(ConnectionError(f"{c.client_id}: {reason}"))
                client_records.append({
                    "client_id": c.client_id,
                    "bank_name": c.bank_name,
                    "participated": False,
                    "failure_reason": reason,
                    "num_examples": 0,
                    "train_loss": None,
                    "eval_loss": None,
                    "val_mae": None,
                    "bytes_sent": 0,
                    "bytes_received": 0,
                    "parameter_delta_l2_norm": 0.0,
                    "payload_sha256": "",
                })
                print(f"  [Round {r:02d}] DROPPED {c.client_id}: {reason}")
                continue

            updated_w, n_ex, fm = c.fit(prev_ndarrays, {"local_epochs": local_epochs, "lr": lr, "server_round": r})
            audit = ParameterPrivacyAuditor.audit_parameter_payload(updated_w, client_id=f"{c.client_id}-R{r}")
            c_delta = _l2_param_delta(prev_ndarrays, updated_w)
            fit_res = FitRes(
                status=Status(Code.OK, "Success"),
                parameters=ndarrays_to_parameters(updated_w),
                num_examples=n_ex,
                metrics=fm,
            )
            fit_results.append((None, fit_res))
            manual_updates.append((updated_w, n_ex))
            client_records.append({
                "client_id": c.client_id,
                "bank_name": c.bank_name,
                "participated": True,
                "failure_reason": "",
                "num_examples": n_ex,
                "train_loss": fm["train_loss"],
                "eval_loss": None,
                "val_mae": None,
                "bytes_sent": fm["bytes_sent"],
                "bytes_received": fm["bytes_received"],
                "parameter_delta_l2_norm": round(c_delta, 4),
                "payload_sha256": audit["payload_sha256"],
            })

        # Quorum check before aggregation
        if len(fit_results) < min_fit_clients:
            raise RuntimeError(f"Round {r} failed quorum: {len(fit_results)} < {min_fit_clients}")

        aggregated_params, fit_metrics = strategy.aggregate_fit(
            server_round=r,
            results=fit_results,
            failures=failures,
        )
        if aggregated_params is None:
            raise RuntimeError(f"WeightedFedAvg returned None in round {r}")

        agg_ndarrays = parameters_to_ndarrays(aggregated_params)
        # Mathematically verify Flower FedAvg matches exact weighted average!
        expected_agg = _manual_weighted_fedavg(manual_updates)
        max_fedavg_diff = max(float(np.max(np.abs(a - b))) for a, b in zip(agg_ndarrays, expected_agg))
        if max_fedavg_diff > 1e-4:
            raise AssertionError(f"FedAvg verification failed: max_diff={max_fedavg_diff}")

        global_delta = _l2_param_delta(prev_ndarrays, agg_ndarrays)
        global_audit = ParameterPrivacyAuditor.audit_parameter_payload(agg_ndarrays, client_id=f"GLOBAL-R{r}")

        current_parameters = aggregated_params
        server.set_global_weights_from_ndarrays(agg_ndarrays)

        # Federated validation on participating clients
        eval_results = []
        eval_by_id = {}
        for c in clients:
            if c.client_id in dropped_ids:
                continue
            v_loss, n_val, em = c.evaluate(agg_ndarrays, {"server_round": r})
            eval_by_id[c.client_id] = (v_loss, em["mae"])
            eval_results.append((
                None,
                EvaluateRes(
                    status=Status(Code.OK, "Success"),
                    loss=v_loss,
                    num_examples=n_val,
                    metrics=em,
                ),
            ))
        for cr in client_records:
            if cr["client_id"] in eval_by_id:
                cr["eval_loss"], cr["val_mae"] = eval_by_id[cr["client_id"]]

        fed_val_loss, fed_eval_metrics = strategy.aggregate_evaluate(
            server_round=r, results=eval_results, failures=failures
        )
        global_full_eval = _eval_client_on_loader(
            server.global_model, server.test_loader, server.target_mean, server.target_std
        )
        criterion_eval = server.evaluate_global_model()
        round_duration = round(time.time() - r_start, 2)

        participating_ids = [cr["client_id"] for cr in client_records if cr["participated"]]
        dropped_list = [cr["client_id"] for cr in client_records if not cr["participated"]]

        round_entry = {
            "round": r,
            "participating_clients": participating_ids,
            "dropped_clients": dropped_list,
            "train_loss": fit_metrics.get("train_loss", 0.0),
            "client_train_losses": {
                cr["client_id"]: cr["train_loss"] for cr in client_records if cr["participated"]
            },
            "fed_val_loss": round(float(fed_val_loss), 5) if fed_val_loss is not None else None,
            "fed_val_mae": fed_eval_metrics.get("mae", 0.0),
            "fed_val_rmse": fed_eval_metrics.get("rmse", 0.0),
            "fed_val_wape": fed_eval_metrics.get("wape", 0.0),
            "global_test_loss": criterion_eval["test_loss"],
            "global_test_mae": global_full_eval["mae"],
            "global_test_rmse": global_full_eval["rmse"],
            "global_test_wape": global_full_eval["wape_percent"],
            "global_test_mape": global_full_eval["mape_percent"],
            "global_test_r2": global_full_eval["r2_score"],
            "parameter_delta_l2_norm": round(global_delta, 4),
            "fedavg_max_abs_diff": round(max_fedavg_diff, 8),
            "global_weights_sha256": global_audit["payload_sha256"],
            "round_bytes": fit_metrics.get("total_round_bytes", 0),
            "cumulative_bytes": strategy.total_communication_bytes,
            "duration_seconds": round_duration,
            "client_records": client_records,
        }
        rounds_out.append(round_entry)
        print(
            f"  [Round {r:02d}] active={participating_ids} dropped={dropped_list} | "
            f"dW_L2={global_delta:.4f} | fedavg_err={max_fedavg_diff:.2e} | "
            f"Test MAE={global_full_eval['mae']:.3f} | WAPE={global_full_eval['wape_percent']:.2f}% | R2={global_full_eval['r2_score']}"
        )

    total_sec = round(time.time() - t_start, 2)
    final_eval = _eval_client_on_loader(
        server.global_model, server.test_loader, server.target_mean, server.target_std
    )
    ckpt_path = ""
    ckpt_sha = ""
    if save_checkpoint_name:
        ckpt_path = str(REPO_ROOT / "federated" / "checkpoints" / save_checkpoint_name)
        torch.save(server.global_model.state_dict(), ckpt_path)
        ckpt_sha = compute_file_sha256(ckpt_path)

    return {
        "experiment_name": experiment_name,
        "model_type": "lstm",
        "num_rounds": num_rounds,
        "local_epochs": local_epochs,
        "learning_rate": lr,
        "random_seed": seed,
        "dropout_enabled": bool(dropout_schedule),
        "dropout_schedule": {str(k): v for k, v in dropout_schedule.items()},
        "total_clients_configured": len(clients),
        "initial_weights_sha256": init_audit["payload_sha256"],
        "final_weights_sha256": rounds_out[-1]["global_weights_sha256"],
        "weights_changed_from_init": rounds_out[-1]["global_weights_sha256"] != init_audit["payload_sha256"],
        "total_communication_bytes": strategy.total_communication_bytes,
        "total_communication_mb": round(strategy.total_communication_bytes / (1024 * 1024), 2),
        "raw_dataset_bytes": _total_raw_client_csv_bytes(),
        "raw_dataset_mb": round(_total_raw_client_csv_bytes() / (1024 * 1024), 2),
        "total_duration_seconds": total_sec,
        "final_global_test_metrics": final_eval,
        "checkpoint_path": ckpt_path,
        "checkpoint_sha256": ckpt_sha,
        "privacy_note": PRIVACY_DISCLAIMER,
        "execution_mode": "FLOWER_IN_PROCESS_ORCHESTRATION",
        "history": rounds_out,
    }


def main():
    raw_bytes = _total_raw_client_csv_bytes()
    print(f"Total isolated client CSV bytes on disk: {raw_bytes:,} ({raw_bytes / (1024*1024):.2f} MB)")

    local_only = run_local_only_baselines(seed=42, epochs=2, lr=1e-3)
    fed_full = run_flower_experiment(
        experiment_name="phase3_fedavg_lstm_full_3of3",
        num_rounds=4,
        local_epochs=1,
        lr=1e-3,
        seed=42,
        dropout_schedule={},
        min_fit_clients=3,
        save_checkpoint_name="phase3_fedavg_lstm_full.pt",
    )
    fed_dropout = run_flower_experiment(
        experiment_name="phase3_fedavg_lstm_dropout_r2",
        num_rounds=4,
        local_epochs=1,
        lr=1e-3,
        seed=42,
        dropout_schedule={2: ["BB-APEX-03"]},
        min_fit_clients=2,
        save_checkpoint_name="phase3_fedavg_lstm_dropout.pt",
    )

    out = {
        "generated_at": datetime.utcnow().isoformat() + "Z",
        "dataset_label": "SYNTHETIC_BENCHMARK",
        "random_seed": 42,
        "raw_dataset_bytes": raw_bytes,
        "raw_dataset_mb": round(raw_bytes / (1024 * 1024), 2),
        "privacy_note": PRIVACY_DISCLAIMER,
        "local_only_baselines": local_only,
        "federated_full_3of3": fed_full,
        "federated_dropout_round2": fed_dropout,
    }

    out_path = REPO_ROOT / "federated" / "simulation" / "phase3_experiments.json"
    with open(out_path, "w") as f:
        json.dump(out, f, indent=2)
    print(f"\nSaved Phase 3 experiment results to: {out_path}")


if __name__ == "__main__":
    main()
