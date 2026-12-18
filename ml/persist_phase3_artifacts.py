"""
Persists verified Phase 3 ML benchmark metrics and Flower federated experiment runs
into the additive PostgreSQL analytics tables (MLModelVersion, ForecastEvaluationMetric,
FederatedExperimentRun, FederatedRoundRecord, FederatedClientParticipation).

Never modifies any existing operational table (CustomUser, BloodBank, BloodUnit, etc.).
"""

import json
import os
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))
if str(REPO_ROOT / "backend") not in sys.path:
    sys.path.insert(0, str(REPO_ROOT / "backend"))

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings")
import django
django.setup()

from analytics.models import (
    FederatedClientParticipation,
    FederatedExperimentRun,
    FederatedRoundRecord,
    ForecastEvaluationMetric,
    MLModelVersion,
)
from analytics.services import MODEL_TYPE_DB_MAP, get_or_register_model_version


def persist_benchmarks():
    p = REPO_ROOT / "ml" / "evaluation" / "phase3_benchmarks.json"
    if not p.exists():
        print(f"Missing {p}")
        return
    with open(p, "r") as f:
        data = json.load(f)

    count = 0
    for horizon_str, models_map in data.get("horizons", {}).items():
        h_days = int(horizon_str)
        for model_key, metrics in models_map.items():
            if model_key not in MODEL_TYPE_DB_MAP:
                continue
            mv = get_or_register_model_version(
                model_key=model_key,
                artifact_path=metrics.get("artifact_path", ""),
                artifact_sha256=metrics.get("artifact_sha256", ""),
                metrics=metrics if h_days == 7 else None,
            )
            if not mv:
                continue
            if h_days == 7:
                mv.metrics = metrics
                mv.save(update_fields=["metrics", "updated_at"])
            ForecastEvaluationMetric.objects.update_or_create(
                model_version=mv,
                horizon_days=h_days,
                eval_split="TEST_HOLDOUT_SYNTHETIC",
                defaults={
                    "mae": float(metrics["mae"]),
                    "rmse": float(metrics["rmse"]),
                    "mape_percent": metrics.get("mape_percent"),
                    "mape_valid_count": int(metrics.get("mape_valid_count", 0)),
                    "wape_percent": float(metrics["wape_percent"]),
                    "r2_score": metrics.get("r2_score"),
                    "sample_count": int(metrics.get("sample_count", 0)),
                    "per_step_metrics": metrics.get("per_step_metrics", {}),
                    "notes": metrics.get("eval_note", metrics.get("forecast_mode", "")),
                },
            )
            count += 1
    print(f"Persisted {count} ForecastEvaluationMetric records.")


def persist_fl_experiments():
    p = REPO_ROOT / "federated" / "simulation" / "phase3_experiments.json"
    if not p.exists():
        print(f"Missing {p}")
        return
    with open(p, "r") as f:
        data = json.load(f)

    for key in ("federated_full_3of3", "federated_dropout_round2"):
        exp_data = data.get(key)
        if not exp_data:
            continue
        mv = None
        if exp_data.get("checkpoint_path"):
            tag = f"{exp_data['experiment_name']}_v1"
            mv, _ = MLModelVersion.objects.update_or_create(
                version_tag=tag,
                defaults={
                    "name": f"Flower FL Run: {exp_data['experiment_name']}",
                    "model_type": "FEDAVG_LSTM",
                    "architecture": "DemandLSTM",
                    "artifact_path": exp_data["checkpoint_path"],
                    "artifact_sha256": exp_data.get("checkpoint_sha256", ""),
                    "input_dim": 62,
                    "output_dim": 7,
                    "random_seed": exp_data.get("random_seed", 42),
                    "dataset_label": "SYNTHETIC_BENCHMARK",
                    "metrics": exp_data.get("final_global_test_metrics", {}),
                    "is_active": False,  # Keep 10-round global_fedavg_lstm_v1 as active primary
                },
            )
        exp, _ = FederatedExperimentRun.objects.update_or_create(
            experiment_name=exp_data["experiment_name"],
            defaults={
                "model_type": exp_data.get("model_type", "lstm"),
                "global_model_version": mv,
                "num_rounds": int(exp_data["num_rounds"]),
                "local_epochs": int(exp_data["local_epochs"]),
                "learning_rate": float(exp_data["learning_rate"]),
                "random_seed": int(exp_data["random_seed"]),
                "dropout_enabled": bool(exp_data.get("dropout_enabled", False)),
                "total_clients_configured": int(exp_data["total_clients_configured"]),
                "total_communication_bytes": int(exp_data["total_communication_bytes"]),
                "raw_dataset_bytes": int(exp_data.get("raw_dataset_bytes", 0)),
                "total_duration_seconds": float(exp_data.get("total_duration_seconds", 0.0)),
                "final_metrics": exp_data.get("final_global_test_metrics", {}),
                "privacy_note": exp_data.get("privacy_note", ""),
                "execution_mode": exp_data.get("execution_mode", "FLOWER_IN_PROCESS_ORCHESTRATION"),
                "status": "COMPLETED",
            },
        )
        for rd in exp_data.get("history", []):
            r_obj, _ = FederatedRoundRecord.objects.update_or_create(
                experiment_run=exp,
                round_number=int(rd["round"]),
                defaults={
                    "participating_clients": rd.get("participating_clients", []),
                    "dropped_clients": rd.get("dropped_clients", []),
                    "aggregated_train_loss": rd.get("train_loss"),
                    "fed_val_loss": rd.get("fed_val_loss"),
                    "fed_val_mae": rd.get("fed_val_mae"),
                    "fed_val_rmse": rd.get("fed_val_rmse"),
                    "fed_val_wape": rd.get("fed_val_wape"),
                    "global_test_loss": rd.get("global_test_loss"),
                    "global_test_mae": rd.get("global_test_mae"),
                    "global_test_rmse": rd.get("global_test_rmse"),
                    "global_test_wape": rd.get("global_test_wape"),
                    "parameter_delta_l2_norm": float(rd.get("parameter_delta_l2_norm", 0.0)),
                    "global_weights_sha256": rd.get("global_weights_sha256", ""),
                    "round_bytes": int(rd.get("round_bytes", 0)),
                    "cumulative_bytes": int(rd.get("cumulative_bytes", 0)),
                    "duration_seconds": float(rd.get("duration_seconds", 0.0)),
                },
            )
            for cr in rd.get("client_records", []):
                FederatedClientParticipation.objects.update_or_create(
                    round_record=r_obj,
                    client_id=cr["client_id"],
                    defaults={
                        "bank_name": cr.get("bank_name", ""),
                        "participated": bool(cr.get("participated", True)),
                        "failure_reason": cr.get("failure_reason", ""),
                        "num_examples": int(cr.get("num_examples", 0)),
                        "train_loss": cr.get("train_loss"),
                        "eval_loss": cr.get("eval_loss"),
                        "val_mae": cr.get("val_mae"),
                        "bytes_sent": int(cr.get("bytes_sent", 0)),
                        "bytes_received": int(cr.get("bytes_received", 0)),
                        "parameter_delta_l2_norm": float(cr.get("parameter_delta_l2_norm", 0.0)),
                        "payload_sha256": cr.get("payload_sha256", ""),
                    },
                )
        print(f"Persisted FL experiment '{exp.experiment_name}' ({len(exp_data.get('history', []))} rounds).")


if __name__ == "__main__":
    persist_benchmarks()
    persist_fl_experiments()
