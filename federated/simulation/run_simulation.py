"""
Federated Learning Simulation Coordinator for Federated Smart Blood Bank.

Simulates multi-round federated training across 3 decentralized blood banks
using Flower's FedAvg strategy and NumPyClient architecture.

Guarantees:
- Client data isolation: strictly independent per-client datasets.
- Zero raw data transfer: only mathematical neural network weights and metrics are exchanged.
- Communication efficiency: tracking transmission bytes per round.
"""

import os
import sys
import json
import time
from typing import Dict, List, Any
import numpy as np
import torch

PROJECT_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "../.."))
if PROJECT_ROOT not in sys.path:
    sys.path.insert(0, PROJECT_ROOT)

from flwr.common import (
    FitRes,
    EvaluateRes,
    Status,
    Code,
    ndarrays_to_parameters,
    parameters_to_ndarrays
)
from federated.clients.blood_bank_client import create_client, set_reproducible_seed
from federated.clients.privacy_verifier import ParameterPrivacyAuditor
from federated.strategy.weighted_fedavg import WeightedFedAvg
from federated.server.server import FederatedServerCoordinator


CLIENT_SPECS = [
    {"client_id": "BB-METRO-01", "bank_name": "Metro Central Blood Bank"},
    {"client_id": "BB-HERITAGE-02", "bank_name": "Heritage Regional Blood Bank"},
    {"client_id": "BB-APEX-03", "bank_name": "Apex Regional Transfusion Center"},
]


def run_federated_simulation(
    model_type: str = "lstm",
    num_rounds: int = 10,
    local_epochs: int = 2,
    lr: float = 1e-3,
    seed: int = 42,
    output_dir: str = "federated/simulation",
    checkpoint_dir: str = "federated/checkpoints"
) -> Dict[str, Any]:
    set_reproducible_seed(seed)
    print("=" * 80)
    print(f"STARTING FEDERATED LEARNING SIMULATION (Flower FedAvg, {model_type.upper()})")
    print(f"Rounds: {num_rounds} | Local Epochs/Round: {local_epochs} | Participating Blood Banks: {len(CLIENT_SPECS)}")
    print("=" * 80)

    os.makedirs(output_dir, exist_ok=True)
    os.makedirs(checkpoint_dir, exist_ok=True)

    # 1. Initialize Server Coordinator & Global Benchmark
    server = FederatedServerCoordinator(
        model_type=model_type,
        num_rounds=num_rounds,
        checkpoint_dir=checkpoint_dir
    )

    # 2. Initialize Clients (each strictly bound to its own isolated dataset)
    clients = []
    for spec in CLIENT_SPECS:
        c = create_client(client_id=spec["client_id"], model_type=model_type)
        c.local_epochs = local_epochs
        c.lr = lr
        clients.append(c)
        print(f"Initialized Flower client for: {spec['bank_name']} ({spec['client_id']})")

    # 3. Audit Initial Payload to Certify Zero Data Leakage
    initial_params_list = clients[0].get_parameters()
    ParameterPrivacyAuditor.audit_parameter_payload(initial_params_list, client_id="PRE-FL-INSPECTION")

    # 4. Initialize Flower FedAvg Strategy
    initial_parameters = server.get_initial_parameters()
    strategy = WeightedFedAvg(
        min_fit_clients=len(clients),
        min_evaluate_clients=len(clients),
        min_available_clients=len(clients),
        initial_parameters=initial_parameters,
        local_epochs=local_epochs,
        client_lr=lr,
        seed=seed,
    )

    current_parameters = initial_parameters
    sim_start_time = time.time()

    round_logs = []
    best_val_mae = float("inf")
    best_round = 0
    best_ndarrays = None

    # 5. Multi-Round Federated Orchestration
    for server_round in range(1, num_rounds + 1):
        round_start = time.time()
        print(f"\n>>> --------------------- FEDERATED ROUND {server_round:02d} / {num_rounds:02d} --------------------- <<<")

        # Step A: Parameter Distribution & Client Local Training (Fit Phase)
        fit_results = []
        raw_ndarrays = parameters_to_ndarrays(current_parameters)

        fit_config = {
            "local_epochs": local_epochs,
            "lr": lr,
            "server_round": server_round,
            "seed": seed,
        }

        for client in clients:
            updated_ndarrays, num_samples, fit_metrics = client.fit(raw_ndarrays, fit_config)

            # Convert to Flower FitRes
            res = FitRes(
                status=Status(Code.OK, "Success"),
                parameters=ndarrays_to_parameters(updated_ndarrays),
                num_examples=num_samples,
                metrics=fit_metrics
            )
            # Pass (client_proxy_placeholder, FitRes)
            fit_results.append((None, res))

        # Step B: Server FedAvg Parameter Aggregation
        aggregated_parameters, fit_metrics = strategy.aggregate_fit(
            server_round=server_round,
            results=fit_results,
            failures=[]
        )
        if aggregated_parameters is None:
            raise RuntimeError(f"FedAvg aggregation failed at round {server_round}")

        current_parameters = aggregated_parameters
        updated_global_ndarrays = parameters_to_ndarrays(current_parameters)

        # Update server coordinator's model weights
        server.set_global_weights_from_ndarrays(updated_global_ndarrays)

        # Step C: Client Federated Validation (Evaluate Phase)
        eval_results = []
        eval_config = {"server_round": server_round}

        for client in clients:
            val_loss, num_val_samples, eval_metrics = client.evaluate(updated_global_ndarrays, eval_config)
            res = EvaluateRes(
                status=Status(Code.OK, "Success"),
                loss=val_loss,
                num_examples=num_val_samples,
                metrics=eval_metrics
            )
            eval_results.append((None, res))

        # Strategy federated evaluation aggregation
        fed_val_loss, fed_eval_metrics = strategy.aggregate_evaluate(
            server_round=server_round,
            results=eval_results,
            failures=[]
        )

        # Step D: Server-Side Holdout Test Evaluation
        global_test_metrics = server.evaluate_global_model()
        round_duration = round(time.time() - round_start, 2)

        round_entry = {
            "round": server_round,
            "train_loss": fit_metrics.get("train_loss", 0.0),
            "client_train_losses": {
                c.client_id: fit_res[1].metrics.get("train_loss") for c, fit_res in zip(clients, fit_results)
            },
            "fed_val_loss": fed_val_loss,
            "fed_val_mae": fed_eval_metrics.get("mae", 0.0),
            "fed_val_rmse": fed_eval_metrics.get("rmse", 0.0),
            "fed_val_wape": fed_eval_metrics.get("wape", 0.0),
            "global_test_loss": global_test_metrics["test_loss"],
            "global_test_mae": global_test_metrics["test_mae"],
            "global_test_rmse": global_test_metrics["test_rmse"],
            "global_test_wape": global_test_metrics["test_wape"],
            "round_bytes": fit_metrics.get("total_round_bytes", 0),
            "cumulative_bytes": strategy.total_communication_bytes,
            "duration_seconds": round_duration
        }
        round_logs.append(round_entry)

        if round_entry["fed_val_mae"] < best_val_mae:
            best_val_mae = round_entry["fed_val_mae"]
            best_round = server_round
            best_ndarrays = [arr.copy() for arr in updated_global_ndarrays]

        print(
            f"--> Round {server_round:02d} Summary: "
            f"Train Loss: {round_entry['train_loss']:.4f} | "
            f"Fed Val MAE: {round_entry['fed_val_mae']:.2f} | "
            f"Global Test MAE: {round_entry['global_test_mae']:.2f} | "
            f"Test WAPE: {round_entry['global_test_wape']:.2f}% | "
            f"Time: {round_duration}s"
        )

    total_sim_time = round(time.time() - sim_start_time, 2)
    print("\n" + "=" * 80)
    print(f"FEDERATED TRAINING COMPLETED ({num_rounds} rounds in {total_sim_time}s)")
    print(f"Total Cumulative Network Bandwidth: {strategy.total_communication_bytes / (1024 * 1024):.2f} MB")
    print("=" * 80)

    # 6. Restore best validation round, evaluate on holdout test set, and save through promotion gate
    if best_ndarrays is not None:
        server.set_global_weights_from_ndarrays(best_ndarrays)
        selected_round = best_round
    else:
        selected_round = num_rounds

    final_test_metrics = server.evaluate_global_model()
    checkpoint_file = f"global_fedavg_{model_type}.pt"
    server.save_global_checkpoint(
        server_round=selected_round,
        metrics=final_test_metrics,
        filename=checkpoint_file,
        total_rounds=num_rounds,
        provenance={
            "source": "run_federated_simulation",
            "num_rounds_configured": num_rounds,
            "selected_round_criterion": "lowest_fed_val_mae",
            "selected_round": selected_round,
            "selected_fed_val_mae": round(best_val_mae, 4) if best_ndarrays is not None else None,
            "local_epochs": local_epochs,
            "lr": lr,
            "seed": seed,
            "clients": [c.client_id for c in clients],
        },
    )
    save_result = server.last_save_result or {}

    simulation_results = {
        "model_type": model_type,
        "num_rounds": num_rounds,
        "local_epochs": local_epochs,
        "clients": [c.client_id for c in clients],
        "selected_round": selected_round,
        "total_duration_seconds": total_sim_time,
        "total_communication_bytes": strategy.total_communication_bytes,
        "total_communication_mb": round(strategy.total_communication_bytes / (1024 * 1024), 2),
        "final_global_test_metrics": final_test_metrics,
        "checkpoint_save_result": save_result,
        "history": round_logs
    }

    history_path = os.path.join(output_dir, f"federated_{model_type}_history.json")
    with open(history_path, "w") as f:
        json.dump(simulation_results, f, indent=2)
    print(f"Federated training history saved to: {history_path}")

    return simulation_results


if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser(description="Run Flower Federated Learning Simulation")
    parser.add_argument("--model", type=str, default="lstm", choices=["lstm", "gru"], help="Model architecture")
    parser.add_argument("--rounds", type=int, default=10, help="Number of federated communication rounds")
    parser.add_argument("--local-epochs", type=int, default=2, help="Number of local epochs per round")
    parser.add_argument("--lr", type=float, default=1e-3, help="Client learning rate")
    parser.add_argument("--seed", type=int, default=42, help="Reproducibility seed")
    args = parser.parse_args()

    run_federated_simulation(
        model_type=args.model,
        num_rounds=args.rounds,
        local_epochs=args.local_epochs,
        lr=args.lr,
        seed=args.seed,
    )
