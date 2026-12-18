"""
Flower Client Implementation for Federated Blood Demand Forecasting.

Represents an autonomous Blood Bank client in the federated network:
- Manages local model training on private local datasets.
- Serializes and exchanges only mathematical model parameters (weights & biases).
- Strictly prevents transmission of raw patient, donor, inventory, or demand records.
"""

import os
import copy
import json
import time
from typing import Dict, List, Tuple, Union, Optional
import numpy as np
import torch
import torch.nn as nn
from torch.optim import AdamW
import flwr as fl
from flwr.client import NumPyClient

from ml.models.lstm import DemandLSTM
from ml.models.gru import DemandGRU
from ml.evaluation.metrics import evaluate_forecast
from federated.clients.data_loader import IsolatedClientDataLoader


class BloodBankFlowerClient(NumPyClient):
    """
    Flower NumPyClient representing an individual blood bank node.
    """
    def __init__(
        self,
        client_id: str,
        bank_name: str,
        model_type: str = "lstm",
        input_dim: int = 62,
        output_dim: int = 7,
        data_base_dir: str = "ml/data/federated_clients",
        device: str = "cpu",
        batch_size: int = 128,
        local_epochs: int = 2,
        lr: float = 1e-3,
        weight_decay: float = 1e-4
    ):
        self.client_id = client_id
        self.bank_name = bank_name
        self.model_type = model_type.lower()
        self.device = device
        self.batch_size = batch_size
        self.local_epochs = local_epochs
        self.lr = lr
        self.weight_decay = weight_decay

        # Initialize local architecture
        if self.model_type == "lstm":
            self.model = DemandLSTM(
                input_dim=input_dim,
                hidden_dim=64,
                num_layers=2,
                output_dim=output_dim,
                dropout=0.2
            )
        elif self.model_type == "gru":
            self.model = DemandGRU(
                input_dim=input_dim,
                hidden_dim=48,
                num_layers=2,
                output_dim=output_dim,
                dropout=0.2
            )
        else:
            raise ValueError(f"Unsupported model type: {model_type}")

        self.model.to(self.device)

        # Isolated data loader
        self.data_loader = IsolatedClientDataLoader(
            client_id=client_id,
            base_dir=data_base_dir,
            batch_size=batch_size
        )
        self.target_mean = self.data_loader.target_mean
        self.target_std = self.data_loader.target_std

        # Lazy loaded datasets
        self._train_loader = None
        self._val_loader = None
        self._test_loader = None

        self.total_bytes_sent = 0
        self.total_bytes_received = 0

    @property
    def train_loader(self):
        if self._train_loader is None:
            self._train_loader = self.data_loader.get_train_loader(shuffle=True)
        return self._train_loader

    @property
    def val_loader(self):
        if self._val_loader is None:
            self._val_loader = self.data_loader.get_val_loader()
        return self._val_loader

    @property
    def test_loader(self):
        if self._test_loader is None:
            self._test_loader = self.data_loader.get_test_loader()
        return self._test_loader

    def get_parameters(self, config: Dict[str, Union[bool, bytes, float, int, str]] = None) -> List[np.ndarray]:
        """
        Extracts model weights as a list of detached NumPy ndarray copies.
        Contains purely numerical tensor weights; NO patient or clinical records.
        """
        return [val.detach().cpu().numpy().copy() for _, val in self.model.state_dict().items()]

    def set_parameters(self, parameters: List[np.ndarray]) -> None:
        """
        Updates model state dict with parameters received from the server.
        """
        params_dict = zip(self.model.state_dict().keys(), parameters)
        state_dict = {k: torch.tensor(v, dtype=torch.float32) for k, v in params_dict}
        self.model.load_state_dict(state_dict, strict=True)

    def calculate_parameter_bytes(self, parameters: List[np.ndarray]) -> int:
        """
        Calculates the exact network serialization byte size of the parameter arrays.
        """
        return sum(p.nbytes for p in parameters)

    def fit(
        self,
        parameters: List[np.ndarray],
        config: Dict[str, Union[bool, bytes, float, int, str]]
    ) -> Tuple[List[np.ndarray], int, Dict[str, Union[bool, bytes, float, int, str]]]:
        """
        Performs local training on the client's private partition.
        """
        # Track incoming download volume
        rx_bytes = self.calculate_parameter_bytes(parameters)
        self.total_bytes_received += rx_bytes

        # Update local model weights with the global model
        self.set_parameters(parameters)

        epochs = int(config.get("local_epochs", self.local_epochs))
        lr = float(config.get("lr", self.lr))

        optimizer = AdamW(self.model.parameters(), lr=lr, weight_decay=self.weight_decay)
        criterion = nn.SmoothL1Loss(beta=1.0)

        self.model.train()
        total_loss = 0.0
        num_examples = len(self.train_loader.dataset)
        fit_start = time.time()

        for epoch in range(epochs):
            epoch_loss = 0.0
            for X_batch, y_scaled_batch, _ in self.train_loader:
                X_batch = X_batch.to(self.device)
                y_scaled_batch = y_scaled_batch.to(self.device)

                optimizer.zero_grad()
                preds = self.model(X_batch)
                loss = criterion(preds, y_scaled_batch)
                loss.backward()
                nn.utils.clip_grad_norm_(self.model.parameters(), max_norm=1.0)
                optimizer.step()

                epoch_loss += loss.item() * len(X_batch)
            total_loss += epoch_loss

        avg_loss = total_loss / (epochs * num_examples)
        fit_duration = round(time.time() - fit_start, 2)

        # Extract trained local parameters
        updated_params = self.get_parameters(config)
        tx_bytes = self.calculate_parameter_bytes(updated_params)
        self.total_bytes_sent += tx_bytes

        metrics = {
            "client_id": self.client_id,
            "bank_name": self.bank_name,
            "train_loss": round(float(avg_loss), 5),
            "num_examples": num_examples,
            "local_epochs": epochs,
            "fit_duration_seconds": fit_duration,
            "bytes_sent": tx_bytes,
            "bytes_received": rx_bytes
        }

        return updated_params, num_examples, metrics

    def evaluate(
        self,
        parameters: List[np.ndarray],
        config: Dict[str, Union[bool, bytes, float, int, str]]
    ) -> Tuple[float, int, Dict[str, Union[bool, bytes, float, int, str]]]:
        """
        Evaluates the received global model on the client's local private validation set.
        """
        rx_bytes = self.calculate_parameter_bytes(parameters)
        self.total_bytes_received += rx_bytes

        self.set_parameters(parameters)
        self.model.eval()

        criterion = nn.SmoothL1Loss(beta=1.0)
        total_loss = 0.0
        num_examples = len(self.val_loader.dataset)

        all_preds = []
        all_targets = []

        with torch.no_grad():
            for X_batch, y_scaled_batch, y_raw_batch in self.val_loader:
                X_batch = X_batch.to(self.device)
                y_scaled_batch = y_scaled_batch.to(self.device)

                preds_scaled = self.model(X_batch)
                loss = criterion(preds_scaled, y_scaled_batch)
                total_loss += loss.item() * len(X_batch)

                preds_raw = (preds_scaled.cpu().numpy() * self.target_std) + self.target_mean
                all_preds.append(preds_raw)
                all_targets.append(y_raw_batch.numpy())

        avg_loss = total_loss / num_examples
        y_pred = np.clip(np.concatenate(all_preds, axis=0), 0.0, None)
        y_true = np.concatenate(all_targets, axis=0)

        # Compute clinical demand forecast metrics
        eval_metrics = evaluate_forecast(y_true, y_pred)

        wape_val = eval_metrics.get("wape_percent", eval_metrics.get("wape", 0.0))

        metrics = {
            "client_id": self.client_id,
            "bank_name": self.bank_name,
            "eval_loss": round(float(avg_loss), 5),
            "mae": round(eval_metrics["mae"], 3),
            "rmse": round(eval_metrics["rmse"], 3),
            "wape": round(wape_val, 4),
            "num_examples": num_examples
        }

        return float(avg_loss), num_examples, metrics


def create_client(
    client_id: str,
    model_type: str = "lstm",
    base_dir: str = "ml/data/federated_clients"
) -> BloodBankFlowerClient:
    """
    Factory helper to instantiate a client with default banking profile.
    """
    name_map = {
        "BB-METRO-01": "Metro Central Blood Bank",
        "BB-HERITAGE-02": "Heritage Regional Blood Bank",
        "BB-APEX-03": "Apex Regional Transfusion Center"
    }
    bank_name = name_map.get(client_id, f"Blood Bank {client_id}")
    return BloodBankFlowerClient(
        client_id=client_id,
        bank_name=bank_name,
        model_type=model_type,
        data_base_dir=base_dir
    )
