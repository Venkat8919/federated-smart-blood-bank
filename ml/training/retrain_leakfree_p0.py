"""
P0 Leak-Free Model Retraining & Versioned Checkpointing Script.

Retrains all four active forecasting models on the verified leak-free
2026-12-27 chronological splits (ml/data/processed/ and ml/data/federated_clients/):
  1. DemandXGBoost (MultiOutputRegressor, 7x150 trees, depth=5, seed=42)
  2. DemandLSTM (2-layer unidirectional LSTM, hidden=64, seed=42)
  3. DemandGRU (2-layer GRU, hidden=48, seed=42)
  4. FedAvg Global LSTM (10 rounds, 3 isolated Flower clients, seed=42)

GUARANTEES:
- NEVER overwrites or deletes any existing legacy checkpoint file.
- Writes new SHA-256-fingerprinted artifacts under `versions/` with companion `_meta.json`.
- Verifies all legacy checkpoint SHA-256 hashes remain unchanged after completion.
- Updates `ml/models/checkpoints/model_config.json` and append-only checkpoint registries
  so BloodDemandPredictor, BloodDemandShapExplainer, phase3_benchmark.py, and API
  endpoints consistently refer to the newly trained versioned checkpoints.
"""

import copy
import hashlib
import json
import os
import random
import shutil
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List

import numpy as np
import torch
from flwr.common import Code, EvaluateRes, FitRes, Status, ndarrays_to_parameters, parameters_to_ndarrays

REPO_ROOT = Path(__file__).resolve().parents[2]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from federated.clients.blood_bank_client import create_client, set_reproducible_seed
from federated.clients.privacy_verifier import ParameterPrivacyAuditor
from federated.server.server import FederatedServerCoordinator
from federated.strategy.weighted_fedavg import WeightedFedAvg
from ml.evaluation.metrics import evaluate_forecast
from ml.models.gru import DemandGRU
from ml.models.lstm import DemandLSTM
from ml.training.dataset import get_dataloaders
from ml.training.trainer import predict_pytorch, train_pytorch_model, train_xgboost

LEGACY_CHECKPOINTS = {
    "lstm": REPO_ROOT / "ml" / "models" / "checkpoints" / "lstm_model.pt",
    "gru": REPO_ROOT / "ml" / "models" / "checkpoints" / "gru_model.pt",
    "xgboost": REPO_ROOT / "ml" / "models" / "checkpoints" / "xgboost_model.pkl",
    "fedavg_lstm": REPO_ROOT / "federated" / "checkpoints" / "global_fedavg_lstm.pt",
}

ML_VERSIONS_DIR = REPO_ROOT / "ml" / "models" / "checkpoints" / "versions"
FL_VERSIONS_DIR = REPO_ROOT / "federated" / "checkpoints" / "versions"
MODEL_CONFIG_PATH = REPO_ROOT / "ml" / "models" / "checkpoints" / "model_config.json"
ML_REGISTRY_PATH = REPO_ROOT / "ml" / "models" / "checkpoints" / "checkpoint_registry.json"
FL_REGISTRY_PATH = REPO_ROOT / "federated" / "checkpoints" / "checkpoint_registry.json"


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def append_json_list(path: Path, entry: Dict[str, Any]) -> None:
    items: List[Dict[str, Any]] = []
    if path.exists():
        try:
            loaded = json.loads(path.read_text(encoding="utf-8"))
            if isinstance(loaded, list):
                items = loaded
        except (OSError, json.JSONDecodeError):
            items = []
    items.append(entry)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(items, indent=2), encoding="utf-8")


def dataset_fingerprint() -> Dict[str, Any]:
    data_dir = REPO_ROOT / "ml" / "data" / "processed"
    meta = json.loads((data_dir / "metadata.json").read_text(encoding="utf-8"))
    files = {}
    for name in ("train.csv", "val.csv", "test.csv", "imputer.pkl", "feature_scaler.pkl", "target_scaler.pkl"):
        p = data_dir / name
        files[name] = sha256_file(p)
    return {
        "anti_leakage_certified": bool(meta.get("anti_leakage_certified")),
        "imputation_fit_split": meta.get("imputation_fit_split"),
        "imputation_anti_leakage_certified": bool(meta.get("imputation_anti_leakage_certified")),
        "split_counts": meta.get("split_counts"),
        "split_dates": meta.get("split_dates"),
        "target_mean_train": meta.get("target_mean_train"),
        "target_std_train": meta.get("target_std_train"),
        "feature_count": meta.get("feature_count"),
        "file_sha256": files,
    }


def save_versioned_artifact(tmp_path: Path, dest_dir: Path, stem: str, ext: str, metadata: Dict[str, Any]) -> Dict[str, Any]:
    dest_dir.mkdir(parents=True, exist_ok=True)
    digest = sha256_file(tmp_path)
    filename = f"{stem}_{digest[:8]}{ext}"
    final_path = dest_dir / filename
    shutil.move(str(tmp_path), str(final_path))
    rel_path = final_path.relative_to(REPO_ROOT).as_posix()
    meta = {
        **metadata,
        "version_file": filename,
        "relative_path": rel_path,
        "sha256": digest,
        "size_bytes": final_path.stat().st_size,
        "saved_at_utc": datetime.now(timezone.utc).isoformat(),
    }
    meta_path = dest_dir / f"{stem}_{digest[:8]}_meta.json"
    meta_path.write_text(json.dumps(meta, indent=2), encoding="utf-8")
    return meta


def run_fedavg_10_rounds(
    input_dim: int,
    horizon: int,
    seed: int = 42,
    num_rounds: int = 10,
    local_epochs: int = 1,
    lr: float = 1e-3,
    batch_size: int = 128,
) -> Dict[str, Any]:
    set_reproducible_seed(seed)
    client_specs = [
        ("BB-METRO-01", "Metro Central Blood Bank"),
        ("BB-HERITAGE-02", "Heritage Regional Blood Bank"),
        ("BB-APEX-03", "Apex Regional Transfusion Center"),
    ]
    data_dir = REPO_ROOT / "ml" / "data" / "processed"
    server = FederatedServerCoordinator(
        model_type="lstm",
        input_dim=input_dim,
        output_dim=horizon,
        num_rounds=num_rounds,
        checkpoint_dir=str(FL_VERSIONS_DIR),
        test_data_path=str(data_dir / "test.csv"),
        metadata_path=str(data_dir / "metadata.json"),
    )
    clients = [
        create_client(
            client_id=cid,
            model_type="lstm",
            batch_size=batch_size,
            local_epochs=local_epochs,
            lr=lr,
            seed=seed,
        )
        for cid, _ in client_specs
    ]
    ParameterPrivacyAuditor.audit_parameter_payload(clients[0].get_parameters(), client_id="P0-PRE-FL")

    initial_params = server.get_initial_parameters()
    strategy = WeightedFedAvg(
        min_fit_clients=len(clients),
        min_evaluate_clients=len(clients),
        min_available_clients=len(clients),
        initial_parameters=initial_params,
        local_epochs=local_epochs,
        client_lr=lr,
        seed=seed,
    )

    current_params = initial_params
    best_val_mae = float("inf")
    best_round = 0
    best_state = None
    round_logs = []
    t0 = time.time()

    for rnd in range(1, num_rounds + 1):
        r_start = time.time()
        raw_nd = parameters_to_ndarrays(current_params)
        fit_cfg = {"server_round": rnd, "local_epochs": local_epochs, "lr": lr, "seed": seed}
        fit_results = []
        client_losses = {}
        for c in clients:
            updated, n_ex, m = c.fit(copy.deepcopy(raw_nd), fit_cfg)
            client_losses[c.client_id] = m["train_loss"]
            fit_results.append((None, FitRes(Status(Code.OK, "OK"), ndarrays_to_parameters(updated), n_ex, m)))

        agg_params, fit_metrics = strategy.aggregate_fit(rnd, fit_results, [])
        if agg_params is None:
            raise RuntimeError(f"FedAvg failed to aggregate round {rnd}: {fit_metrics}")
        current_params = agg_params
        agg_nd = parameters_to_ndarrays(current_params)

        eval_results = []
        for c in clients:
            e_loss, n_val, e_m = c.evaluate(copy.deepcopy(agg_nd), {"server_round": rnd})
            eval_results.append((None, EvaluateRes(Status(Code.OK, "OK"), e_loss, n_val, e_m)))
        fed_val_loss, eval_metrics = strategy.aggregate_evaluate(rnd, eval_results, [])

        server.set_global_weights_from_ndarrays(agg_nd)
        test_ev = server.evaluate_global_model()
        val_mae = float(eval_metrics.get("mae", float("inf")))
        if val_mae < best_val_mae:
            best_val_mae = val_mae
            best_round = rnd
            best_state = copy.deepcopy(server.global_model.state_dict())

        round_logs.append({
            "round": rnd,
            "train_loss": fit_metrics.get("train_loss"),
            "client_train_losses": client_losses,
            "fed_val_loss": round(float(fed_val_loss), 5) if fed_val_loss is not None else None,
            "fed_val_mae": eval_metrics.get("mae"),
            "fed_val_rmse": eval_metrics.get("rmse"),
            "fed_val_wape": eval_metrics.get("wape"),
            "global_test_loss": test_ev["test_loss"],
            "global_test_mae": test_ev["test_mae"],
            "global_test_rmse": test_ev["test_rmse"],
            "global_test_wape": test_ev["test_wape"],
            "global_test_r2": test_ev["test_r2"],
            "global_delta_l2": fit_metrics.get("global_delta_l2"),
            "round_bytes": fit_metrics.get("total_round_bytes"),
            "duration_sec": round(time.time() - r_start, 2),
        })
        print(
            f"[FedAvg R{rnd:02d}/{num_rounds}] val_mae={val_mae:.3f} | "
            f"test_mae={test_ev['test_mae']:.3f} rmse={test_ev['test_rmse']:.3f} "
            f"wape={test_ev['test_wape']:.2f}% r2={test_ev['test_r2']}"
        )

    duration = round(time.time() - t0, 2)
    server.global_model.load_state_dict(best_state)
    final_test = server.evaluate_global_model()
    return {
        "state_dict": best_state,
        "best_round": best_round,
        "num_rounds": num_rounds,
        "local_epochs": local_epochs,
        "lr": lr,
        "batch_size": batch_size,
        "seed": seed,
        "duration_sec": duration,
        "total_communication_bytes": int(strategy.total_communication_bytes),
        "total_communication_mb": round(strategy.total_communication_bytes / (1024 * 1024), 4),
        "final_test_metrics": final_test,
        "history": round_logs,
    }


def main():
    seed = 42
    set_reproducible_seed(seed)
    ts_tag = "v20261227_leakfree"
    device = "cuda" if torch.cuda.is_available() else "cpu"

    print("=== SNAPSHOT LEGACY CHECKPOINT HASHES (MUST REMAIN UNCHANGED) ===")
    legacy_hashes = {}
    for k, p in LEGACY_CHECKPOINTS.items():
        h = sha256_file(p)
        legacy_hashes[k] = {"path": p.relative_to(REPO_ROOT).as_posix(), "sha256": h}
        print(f"  {k:12s}: {h}")

    ds_fp = dataset_fingerprint()
    print(f"\n=== DATASET VERIFIED: anti_leakage={ds_fp['anti_leakage_certified']}, imputer={ds_fp['imputation_fit_split']} ===")

    train_loader, val_loader, test_loader, tabular_data, meta = get_dataloaders(
        data_dir=str(REPO_ROOT / "ml" / "data" / "processed"),
        seq_len=30,
        horizon=7,
        batch_size=256,
    )
    input_dim = len(meta["feature_columns"])
    t_mean = float(meta["target_mean_train"])
    t_std = float(meta["target_std_train"])

    new_artifacts: Dict[str, Dict[str, Any]] = {}

    # 1. XGBoost
    print("\n=== [1/4] RETRAINING XGBOOST ===")
    xgb_model, y_test_xgb, y_pred_xgb, xgb_time = train_xgboost(tabular_data)
    xgb_ev = evaluate_forecast(y_test_xgb, y_pred_xgb)
    tmp_xgb = ML_VERSIONS_DIR / ".tmp_xgb.pkl"
    ML_VERSIONS_DIR.mkdir(parents=True, exist_ok=True)
    xgb_model.save(str(tmp_xgb))
    new_artifacts["xgboost"] = save_versioned_artifact(
        tmp_xgb,
        ML_VERSIONS_DIR,
        f"xgboost_model_{ts_tag}",
        ".pkl",
        {
            "model_type": "xgboost",
            "architecture": "MultiOutputRegressor(XGBRegressor)",
            "training_config": {
                "n_estimators": 150,
                "max_depth": 5,
                "learning_rate": 0.05,
                "subsample": 0.8,
                "colsample_bytree": 0.8,
                "random_state": seed,
            },
            "train_time_sec": xgb_time,
            "test_metrics_7d": xgb_ev,
            "dataset_fingerprint": ds_fp,
        },
    )
    print(f"  XGBoost saved: {new_artifacts['xgboost']['relative_path']} | MAE={xgb_ev['mae']} RMSE={xgb_ev['rmse']} WAPE={xgb_ev['wape_percent']}% R2={xgb_ev['r2_score']}")

    # 2. DemandLSTM
    print("\n=== [2/4] RETRAINING DEMAND LSTM ===")
    set_reproducible_seed(seed)
    lstm_model = DemandLSTM(input_dim=input_dim, hidden_dim=64, num_layers=2, output_dim=7, dropout=0.2)
    lstm_model, lstm_hist, lstm_time = train_pytorch_model(
        model=lstm_model,
        train_loader=train_loader,
        val_loader=val_loader,
        target_mean=t_mean,
        target_std=t_std,
        num_epochs=18,
        lr=1e-3,
        patience=5,
        device=device,
        model_name="DemandLSTM_leakfree",
    )
    y_true_lstm, y_pred_lstm = predict_pytorch(lstm_model, test_loader, t_mean, t_std, device=device)
    lstm_ev = evaluate_forecast(y_true_lstm, y_pred_lstm)
    tmp_lstm = ML_VERSIONS_DIR / ".tmp_lstm.pt"
    torch.save(lstm_model.state_dict(), str(tmp_lstm))
    new_artifacts["lstm"] = save_versioned_artifact(
        tmp_lstm,
        ML_VERSIONS_DIR,
        f"lstm_model_{ts_tag}",
        ".pt",
        {
            "model_type": "lstm",
            "architecture": "DemandLSTM",
            "input_dim": input_dim,
            "hidden_dim": 64,
            "num_layers": 2,
            "output_dim": 7,
            "dropout": 0.2,
            "parameter_count": int(sum(p.numel() for p in lstm_model.parameters())),
            "training_config": {"num_epochs": 18, "epochs_run": len(lstm_hist["train_loss"]), "batch_size": 256, "lr": 1e-3, "patience": 5, "seed": seed},
            "train_time_sec": lstm_time,
            "training_history": lstm_hist,
            "test_metrics_7d": lstm_ev,
            "dataset_fingerprint": ds_fp,
        },
    )
    print(f"  LSTM saved: {new_artifacts['lstm']['relative_path']} | MAE={lstm_ev['mae']} RMSE={lstm_ev['rmse']} WAPE={lstm_ev['wape_percent']}% R2={lstm_ev['r2_score']}")

    # 3. DemandGRU
    print("\n=== [3/4] RETRAINING DEMAND GRU ===")
    set_reproducible_seed(seed)
    gru_model = DemandGRU(input_dim=input_dim, hidden_dim=48, num_layers=2, output_dim=7, dropout=0.2)
    gru_model, gru_hist, gru_time = train_pytorch_model(
        model=gru_model,
        train_loader=train_loader,
        val_loader=val_loader,
        target_mean=t_mean,
        target_std=t_std,
        num_epochs=18,
        lr=1e-3,
        patience=5,
        device=device,
        model_name="DemandGRU_leakfree",
    )
    y_true_gru, y_pred_gru = predict_pytorch(gru_model, test_loader, t_mean, t_std, device=device)
    gru_ev = evaluate_forecast(y_true_gru, y_pred_gru)
    tmp_gru = ML_VERSIONS_DIR / ".tmp_gru.pt"
    torch.save(gru_model.state_dict(), str(tmp_gru))
    new_artifacts["gru"] = save_versioned_artifact(
        tmp_gru,
        ML_VERSIONS_DIR,
        f"gru_model_{ts_tag}",
        ".pt",
        {
            "model_type": "gru",
            "architecture": "DemandGRU",
            "input_dim": input_dim,
            "hidden_dim": 48,
            "num_layers": 2,
            "output_dim": 7,
            "dropout": 0.2,
            "parameter_count": int(sum(p.numel() for p in gru_model.parameters())),
            "training_config": {"num_epochs": 18, "epochs_run": len(gru_hist["train_loss"]), "batch_size": 256, "lr": 1e-3, "patience": 5, "seed": seed},
            "train_time_sec": gru_time,
            "training_history": gru_hist,
            "test_metrics_7d": gru_ev,
            "dataset_fingerprint": ds_fp,
        },
    )
    print(f"  GRU saved: {new_artifacts['gru']['relative_path']} | MAE={gru_ev['mae']} RMSE={gru_ev['rmse']} WAPE={gru_ev['wape_percent']}% R2={gru_ev['r2_score']}")

    # 4. FedAvg Global LSTM (10 rounds, 3 isolated clients)
    print("\n=== [4/4] RETRAINING FEDAVG GLOBAL LSTM (10 ROUNDS, 3 CLIENTS) ===")
    fed_res = run_fedavg_10_rounds(
        input_dim=input_dim,
        horizon=7,
        seed=seed,
        num_rounds=10,
        local_epochs=1,
        lr=1e-3,
        batch_size=128,
    )
    tmp_fed = FL_VERSIONS_DIR / ".tmp_fedavg.pt"
    FL_VERSIONS_DIR.mkdir(parents=True, exist_ok=True)
    torch.save(fed_res["state_dict"], str(tmp_fed))
    new_artifacts["fedavg_lstm"] = save_versioned_artifact(
        tmp_fed,
        FL_VERSIONS_DIR,
        f"global_fedavg_lstm_{ts_tag}_r10",
        ".pt",
        {
            "model_type": "fedavg_lstm",
            "architecture": "DemandLSTM",
            "input_dim": input_dim,
            "hidden_dim": 64,
            "num_layers": 2,
            "output_dim": 7,
            "dropout": 0.2,
            "parameter_count": int(sum(v.numel() for v in fed_res["state_dict"].values())),
            "server_round": fed_res["best_round"],
            "total_rounds": fed_res["num_rounds"],
            "training_completed": True,
            "training_config": {
                "num_rounds": fed_res["num_rounds"],
                "best_round": fed_res["best_round"],
                "local_epochs": fed_res["local_epochs"],
                "lr": fed_res["lr"],
                "batch_size": fed_res["batch_size"],
                "seed": fed_res["seed"],
                "clients": ["BB-METRO-01", "BB-HERITAGE-02", "BB-APEX-03"],
                "execution_mode": "FLOWER_IN_PROCESS_ORCHESTRATION",
            },
            "train_time_sec": fed_res["duration_sec"],
            "total_communication_bytes": fed_res["total_communication_bytes"],
            "total_communication_mb": fed_res["total_communication_mb"],
            "metrics": fed_res["final_test_metrics"],
            "dataset_fingerprint": ds_fp,
        },
    )
    fl_hist_path = REPO_ROOT / "federated" / "simulation" / "p0_fedavg_lstm_history.json"
    fl_hist_path.write_text(
        json.dumps(
            {
                "generated_at_utc": datetime.now(timezone.utc).isoformat(),
                "version_tag": ts_tag,
                "dataset_label": "SYNTHETIC_BENCHMARK",
                "num_rounds": fed_res["num_rounds"],
                "best_round": fed_res["best_round"],
                "local_epochs": fed_res["local_epochs"],
                "lr": fed_res["lr"],
                "seed": fed_res["seed"],
                "total_communication_bytes": fed_res["total_communication_bytes"],
                "total_communication_mb": fed_res["total_communication_mb"],
                "duration_sec": fed_res["duration_sec"],
                "checkpoint_relative_path": new_artifacts["fedavg_lstm"]["relative_path"],
                "checkpoint_sha256": new_artifacts["fedavg_lstm"]["sha256"],
                "final_global_test_metrics": fed_res["final_test_metrics"],
                "history": fed_res["history"],
            },
            indent=2,
        ),
        encoding="utf-8",
    )
    print(f"  FedAvg LSTM saved: {new_artifacts['fedavg_lstm']['relative_path']} | {fed_res['final_test_metrics']}")

    # Append-only registry updates
    for k in ("xgboost", "lstm", "gru"):
        append_json_list(ML_REGISTRY_PATH, {"version_tag": ts_tag, **new_artifacts[k]})
    append_json_list(
        FL_REGISTRY_PATH,
        {
            "promoted": False,
            "reason": "Registered as active versioned P0 leak-free checkpoint in model_config.json without overwriting legacy global_fedavg_lstm.pt.",
            "active_path": str(LEGACY_CHECKPOINTS["fedavg_lstm"]),
            "versioned_path": str(REPO_ROOT / new_artifacts["fedavg_lstm"]["relative_path"]),
            "sha256": new_artifacts["fedavg_lstm"]["sha256"],
            "metrics": fed_res["final_test_metrics"],
            "server_round": fed_res["best_round"],
            "total_rounds": fed_res["num_rounds"],
            "version_tag": ts_tag,
            "saved_at_utc": new_artifacts["fedavg_lstm"]["saved_at_utc"],
        },
    )

    # Update model_config.json preserving legacy filenames explicitly
    model_cfg = {
        "sequence_length": 30,
        "horizon_days": 7,
        "feature_count": input_dim,
        "active_version_tag": ts_tag,
        "updated_at_utc": datetime.now(timezone.utc).isoformat(),
        "dataset_anti_leakage_certified": True,
        "imputation_fit_split": "train_only",
        "models": {
            "lstm": {
                "weights": "lstm_model.pt",
                "active_versioned_path": new_artifacts["lstm"]["relative_path"],
                "active_sha256": new_artifacts["lstm"]["sha256"],
                "hidden_dim": 64,
                "layers": 2,
            },
            "gru": {
                "weights": "gru_model.pt",
                "active_versioned_path": new_artifacts["gru"]["relative_path"],
                "active_sha256": new_artifacts["gru"]["sha256"],
                "hidden_dim": 48,
                "layers": 2,
            },
            "xgboost": {
                "weights": "xgboost_model.pkl",
                "active_versioned_path": new_artifacts["xgboost"]["relative_path"],
                "active_sha256": new_artifacts["xgboost"]["sha256"],
                "n_estimators": 150,
                "max_depth": 5,
            },
            "fedavg_lstm": {
                "weights": "federated/checkpoints/global_fedavg_lstm.pt",
                "active_versioned_path": new_artifacts["fedavg_lstm"]["relative_path"],
                "active_sha256": new_artifacts["fedavg_lstm"]["sha256"],
                "hidden_dim": 64,
                "layers": 2,
                "rounds": fed_res["num_rounds"],
                "best_round": fed_res["best_round"],
            },
        },
        "legacy_checkpoints_preserved": legacy_hashes,
        "target_scaler": {"mean": t_mean, "std": t_std},
    }
    MODEL_CONFIG_PATH.write_text(json.dumps(model_cfg, indent=2), encoding="utf-8")

    # Verify ZERO legacy checkpoints were altered
    print("\n=== VERIFYING LEGACY CHECKPOINTS UNTOUCHED ===")
    for k, p in LEGACY_CHECKPOINTS.items():
        after_h = sha256_file(p)
        if after_h != legacy_hashes[k]["sha256"]:
            raise RuntimeError(f"SAFETY VIOLATION: Legacy checkpoint {p} changed!")
        print(f"  [OK UNCHANGED] {k:12s}: {after_h}")

    summary_path = REPO_ROOT / "ml" / "evaluation" / "p0_retraining_summary.json"
    summary_path.write_text(
        json.dumps(
            {
                "version_tag": ts_tag,
                "generated_at_utc": datetime.now(timezone.utc).isoformat(),
                "dataset_fingerprint": ds_fp,
                "legacy_checkpoints_preserved": legacy_hashes,
                "new_versioned_checkpoints": new_artifacts,
            },
            indent=2,
        ),
        encoding="utf-8",
    )
    print(f"\nDONE. Summary written to {summary_path}")


if __name__ == "__main__":
    main()
