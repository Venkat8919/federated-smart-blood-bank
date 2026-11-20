"""
Flower Server and Coordinator for Federated Smart Blood Bank.

Provides:
1. FederatedServerCoordinator: Orchestrates federated training rounds, global model evaluation,
   and model checkpoint persistence.
2. run_flower_server: CLI / network entrypoint for standard Flower gRPC server deployment.
"""

import os
import sys
import json
import time
from typing import Dict, List, Optional, Tuple
import numpy as np
import torch
import torch.nn as nn
from torch.utils.data import DataLoader

# Ensure project root is in sys.path
PROJECT_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "../.."))
if PROJECT_ROOT not in sys.path:
    sys.path.insert(0, PROJECT_ROOT)

import flwr as fl
from flwr.common import (
    Parameters,
    ndarrays_to_parameters,
    parameters_to_ndarrays
)
from flwr.server import ServerConfig

from ml.models.lstm import DemandLSTM
from ml.models.gru import DemandGRU
from ml.training.dataset import build_windowed_dataset, BloodDemandDataset
from ml.evaluation.metrics import evaluate_forecast
from federated.strategy.weighted_fedavg import WeightedFedAvg


class FederatedServerCoordinator:
    """
    Central Coordinator for the Federated Learning lifecycle.
    Evaluates global models against independent holdout test data and saves checkpoints.
    """
    def __init__(
        self,
        model_type: str = "lstm",
        input_dim: int = 62,
        output_dim: int = 7,
        num_rounds: int = 10,
        checkpoint_dir: str = "federated/checkpoints",
        test_data_path: str = "ml/data/processed/test.csv",
        metadata_path: str = "ml/data/processed/metadata.json",
        device: str = "cpu"
    ):
        self.model_type = model_type.lower()
        self.input_dim = input_dim
        self.output_dim = output_dim
        self.num_rounds = num_rounds
        self.checkpoint_dir = checkpoint_dir
        self.device = device
        os.makedirs(checkpoint_dir, exist_ok=True)

        # Initialize global model
        if self.model_type == "lstm":
            self.global_model = DemandLSTM(
                input_dim=input_dim,
                hidden_dim=64,
                num_layers=2,
                output_dim=output_dim,
                dropout=0.2
            )
        elif self.model_type == "gru":
            self.global_model = DemandGRU(
                input_dim=input_dim,
                hidden_dim=64,
                num_layers=2,
                output_dim=output_dim,
                dropout=0.2
            )
        else:
            raise ValueError(f"Unknown model type: {model_type}")

        self.global_model.to(self.device)

        # Holdout test set for unbiased global evaluation
        with open(metadata_path, "r") as f:
            meta = json.load(f)
        self.target_mean = meta["target_mean_train"]
        self.target_std = meta["target_std_train"]
        self.feature_columns = meta["feature_columns"]

        print(f"Loading held-out global test benchmark from {test_data_path}...")
        X_test, y_scaled, y_raw, _, _ = build_windowed_dataset(
            test_data_path, self.feature_columns, seq_len=30, horizon=output_dim
        )
        test_ds = BloodDemandDataset(X_test, y_scaled, y_raw)
        self.test_loader = DataLoader(test_ds, batch_size=128, shuffle=False)
        print(f"Global test dataset loaded: {len(test_ds):,} sliding windows.")

    def get_initial_parameters(self) -> Parameters:
        """
        Extracts initial random or pretrained model parameters as Flower Parameters.
        """
        weights = [val.cpu().numpy() for _, val in self.global_model.state_dict().items()]
        return ndarrays_to_parameters(weights)

    def set_global_weights_from_ndarrays(self, weights: List[np.ndarray]):
        """
        Updates global model state dict with numpy arrays.
        """
        params_dict = zip(self.global_model.state_dict().keys(), weights)
        state_dict = {k: torch.tensor(v, dtype=torch.float32) for k, v in params_dict}
        self.global_model.load_state_dict(state_dict, strict=True)

    def evaluate_global_model(self) -> Dict[str, float]:
        """
        Evaluates current global model on hold-out global test dataset.
        """
        self.global_model.eval()
        criterion = nn.SmoothL1Loss(beta=1.0)
        total_loss = 0.0
        num_samples = len(self.test_loader.dataset)

        all_preds = []
        all_targets = []

        with torch.no_grad():
            for X_batch, y_scaled_batch, y_raw_batch in self.test_loader:
                X_batch = X_batch.to(self.device)
                y_scaled_batch = y_scaled_batch.to(self.device)

                preds_scaled = self.global_model(X_batch)
                loss = criterion(preds_scaled, y_scaled_batch)
                total_loss += loss.item() * len(X_batch)

                preds_raw = (preds_scaled.cpu().numpy() * self.target_std) + self.target_mean
                all_preds.append(preds_raw)
                all_targets.append(y_raw_batch.numpy())

        avg_loss = total_loss / num_samples
        y_pred = np.clip(np.concatenate(all_preds, axis=0), 0.0, None)
        y_true = np.concatenate(all_targets, axis=0)

        metrics = evaluate_forecast(y_true, y_pred)
        wape_val = metrics.get("wape_percent", metrics.get("wape", 0.0))
        return {
            "test_loss": round(float(avg_loss), 5),
            "test_mae": round(float(metrics["mae"]), 3),
            "test_rmse": round(float(metrics["rmse"]), 3),
            "test_wape": round(float(wape_val), 4)
        }

    def save_global_checkpoint(
        self,
        server_round: int,
        metrics: Dict[str, float],
        filename: Optional[str] = None
    ) -> str:
        """
        Persists global model weights and metadata.
        """
        if filename is None:
            filename = f"global_fedavg_{self.model_type}.pt"

        save_path = os.path.join(self.checkpoint_dir, filename)
        torch.save(self.global_model.state_dict(), save_path)

        meta_path = os.path.join(self.checkpoint_dir, f"global_fedavg_{self.model_type}_meta.json")
        meta = {
            "model_type": self.model_type,
            "architecture": self.global_model.__class__.__name__,
            "input_dim": self.input_dim,
            "output_dim": self.output_dim,
            "server_round": server_round,
            "metrics": metrics,
            "saved_at": time.strftime("%Y-%m-%d %H:%M:%S"),
            "weights_file": filename
        }
        with open(meta_path, "w") as f:
            json.dump(meta, f, indent=2)

        print(f"\n[Checkpoint Saved] Global model saved to: {save_path}")
        print(f"[Metadata Saved]   Run manifest saved to: {meta_path}")
        return save_path


def start_flower_grpc_server(
    server_address: str = "0.0.0.0:8080",
    num_rounds: int = 10,
    model_type: str = "lstm",
    min_clients: int = 3
):
    """
    Starts standard Flower gRPC server for multi-machine networked deployment.
    """
    coordinator = FederatedServerCoordinator(model_type=model_type, num_rounds=num_rounds)
    initial_parameters = coordinator.get_initial_parameters()

    strategy = WeightedFedAvg(
        fraction_fit=1.0,
        fraction_evaluate=1.0,
        min_fit_clients=min_clients,
        min_evaluate_clients=min_clients,
        min_available_clients=min_clients,
        initial_parameters=initial_parameters
    )

    print(f"Starting Flower gRPC Server on {server_address} ({num_rounds} rounds, {min_clients} clients)...")
    fl.server.start_server(
        server_address=server_address,
        config=ServerConfig(num_rounds=num_rounds),
        strategy=strategy
    )


if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser(description="Flower Server for Federated Smart Blood Bank")
    parser.add_argument("--address", type=str, default="0.0.0.0:8080", help="Server listen address")
    parser.add_argument("--rounds", type=int, default=10, help="Number of federated training rounds")
    parser.add_argument("--model", type=str, default="lstm", choices=["lstm", "gru"], help="Model architecture")
    parser.add_argument("--clients", type=int, default=3, help="Minimum clients required")
    args = parser.parse_args()

    start_flower_grpc_server(
        server_address=args.address,
        num_rounds=args.rounds,
        model_type=args.model,
        min_clients=args.clients
    )
