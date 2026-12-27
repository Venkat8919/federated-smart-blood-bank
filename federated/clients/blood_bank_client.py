"""
Flower Client Implementation for Federated Blood Demand Forecasting.

Represents an autonomous Blood Bank client in the federated network:
- Manages local model training on private local datasets.
- Serializes and exchanges only mathematical model parameters (weights & biases).
- Strictly prevents transmission of raw patient, donor, inventory, or demand records.
"""

import os
import copy
import hashlib
import json
import math
import random
import time
from pathlib import Path
from typing import Dict, List, Tuple, Union, Optional
import numpy as np
import torch
import torch.nn as nn
from torch.optim import AdamW
from torch.utils.data import DataLoader
import flwr as fl
from flwr.client import NumPyClient

from ml.models.lstm import DemandLSTM
from ml.models.gru import DemandGRU
from ml.evaluation.metrics import evaluate_forecast
from federated.clients.data_loader import IsolatedClientDataLoader
from federated.security.secure_agg import SecAggClientSession

REPO_ROOT = Path(__file__).resolve().parents[2]


def set_reproducible_seed(seed: int) -> None:
    """Seeds Python, NumPy, and PyTorch RNGs for reproducible local training."""
    random.seed(seed)
    np.random.seed(seed)
    torch.manual_seed(seed)
    if torch.cuda.is_available():
        torch.cuda.manual_seed_all(seed)


def _compute_update_l2_and_hash(
    before: List[np.ndarray],
    after: List[np.ndarray],
) -> Tuple[float, str]:
    sq_sum = 0.0
    hasher = hashlib.sha256()
    for b_arr, a_arr in zip(before, after):
        diff = a_arr.astype(np.float64) - b_arr.astype(np.float64)
        sq_sum += float(np.sum(diff * diff))
        hasher.update(a_arr.tobytes())
    return float(math.sqrt(sq_sum)), hasher.hexdigest()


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
        data_base_dir: Optional[str] = None,
        device: str = "cpu",
        batch_size: int = 128,
        local_epochs: int = 2,
        lr: float = 1e-3,
        weight_decay: float = 1e-4,
        seed: Optional[int] = None,
        max_batches: Optional[int] = None,
        secure_agg: bool = False,
        proximal_mu: float = 0.0,
        rare_group_weight: float = 1.0,
        identity_key_path: Optional[str] = None,
    ):
        self.client_id = client_id
        self.bank_name = bank_name
        self.model_type = model_type.lower()
        self.device = device
        self.batch_size = batch_size
        self.local_epochs = local_epochs
        self.lr = lr
        self.weight_decay = weight_decay
        self.seed = seed
        self.max_batches = max_batches
        self.secure_agg = bool(secure_agg)
        self.proximal_mu = max(0.0, float(proximal_mu))
        self.rare_group_weight = max(1.0, float(rare_group_weight))
        self._identity_private_key = None
        if identity_key_path:
            from federated.security.identity import load_private_key
            self._identity_private_key = load_private_key(identity_key_path)
        self._secagg_session: Optional[SecAggClientSession] = None

        if seed is not None:
            set_reproducible_seed(seed)

        resolved_data_dir = data_base_dir or str(REPO_ROOT / "ml" / "data" / "federated_clients")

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
            base_dir=resolved_data_dir,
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
        Validates tensor count, shapes, and finiteness before updating local model state dict.
        """
        ref_sd = self.model.state_dict()
        keys = list(ref_sd.keys())
        if len(parameters) != len(keys):
            raise ValueError(
                f"Client '{self.client_id}' parameter count mismatch: "
                f"expected {len(keys)}, got {len(parameters)}."
            )
        state_dict = {}
        for k, v in zip(keys, parameters):
            arr = np.asarray(v, dtype=np.float32)
            if tuple(arr.shape) != tuple(ref_sd[k].shape):
                raise ValueError(
                    f"Client '{self.client_id}' shape mismatch for '{k}': "
                    f"expected {tuple(ref_sd[k].shape)}, got {tuple(arr.shape)}."
                )
            if not np.all(np.isfinite(arr)):
                raise ValueError(
                    f"Client '{self.client_id}' received non-finite weights for '{k}'."
                )
            state_dict[k] = torch.from_numpy(arr.copy())
        self.model.load_state_dict(state_dict, strict=True)

    def calculate_parameter_bytes(self, parameters: List[np.ndarray]) -> int:
        """
        Calculates the exact network serialization byte size of the parameter arrays.
        """
        return sum(p.nbytes for p in parameters)

    def _train_local_model(
        self,
        parameters: List[np.ndarray],
        config: Dict[str, Union[bool, bytes, float, int, str]],
    ) -> Tuple[List[np.ndarray], List[np.ndarray], int, float, int, float, int, int]:
        """Runs local PyTorch training on the client's private dataset."""
        server_round = int(config.get("server_round", 0))
        base_seed = config.get("seed", self.seed)
        if base_seed is not None:
            client_offset = int(hashlib.sha256(self.client_id.encode()).hexdigest()[:4], 16)
            set_reproducible_seed(int(base_seed) + (server_round * 100) + (client_offset % 97))

        rx_bytes = self.calculate_parameter_bytes(parameters)
        self.total_bytes_received += rx_bytes

        self.set_parameters(parameters)
        received_snapshot = self.get_parameters(config)

        epochs = int(config.get("local_epochs", self.local_epochs))
        lr = float(config.get("lr", self.lr))
        proximal_mu = max(0.0, float(config.get("proximal_mu", self.proximal_mu)))
        rare_weight = max(1.0, float(config.get("rare_group_weight", self.rare_group_weight)))
        max_batches = config.get("max_batches", self.max_batches)
        max_batches = int(max_batches) if max_batches is not None else None

        if len(self.train_loader.dataset) == 0:
            raise ValueError(f"Client '{self.client_id}' has an empty training dataset.")

        global_ref_params = [p.detach().clone() for p in self.model.parameters()] if proximal_mu > 0.0 else None
        optimizer = AdamW(self.model.parameters(), lr=lr, weight_decay=self.weight_decay)
        criterion_elem = nn.SmoothL1Loss(beta=1.0, reduction="none")

        if rare_weight > 1.0:
            from torch.utils.data import TensorDataset
            X_tr, y_sc, _y_r = self.data_loader._build_windows_for_file("train.csv")
            w_arr = self.data_loader.get_train_weights(rare_group_weight=rare_weight)
            ds = TensorDataset(
                torch.from_numpy(X_tr.astype(np.float32)),
                torch.from_numpy(y_sc.astype(np.float32)),
                torch.from_numpy(w_arr.astype(np.float32)),
            )
            gen = torch.Generator()
            if base_seed is not None:
                gen.manual_seed(int(base_seed) + server_round + len(self.client_id))
            loader = DataLoader(ds, batch_size=self.batch_size, shuffle=True, generator=gen if base_seed is not None else None)
            use_weights = True
        else:
            use_weights = False
            loader = self.train_loader
            if base_seed is not None:
                gen = torch.Generator()
                gen.manual_seed(int(base_seed) + server_round + len(self.client_id))
                loader = DataLoader(
                    self.train_loader.dataset,
                    batch_size=self.batch_size,
                    shuffle=True,
                    generator=gen,
                )

        self.model.train()
        total_loss = 0.0
        total_samples_seen = 0
        fit_start = time.time()

        for _epoch in range(epochs):
            epoch_loss = 0.0
            for batch_idx, batch in enumerate(loader):
                if max_batches is not None and batch_idx >= max_batches:
                    break
                if use_weights:
                    X_batch, y_scaled_batch, w_batch = batch
                    w_batch = w_batch.to(self.device)
                else:
                    X_batch, y_scaled_batch, _ = batch
                    w_batch = None
                X_batch = X_batch.to(self.device)
                y_scaled_batch = y_scaled_batch.to(self.device)

                optimizer.zero_grad()
                preds = self.model(X_batch)
                per_sample = criterion_elem(preds, y_scaled_batch).mean(dim=1)
                loss = (per_sample * w_batch).mean() if w_batch is not None else per_sample.mean()
                if global_ref_params is not None and proximal_mu > 0.0:
                    prox_term = sum(
                        ((p - gp) ** 2).sum()
                        for p, gp in zip(self.model.parameters(), global_ref_params)
                    )
                    loss = loss + 0.5 * proximal_mu * prox_term
                loss.backward()
                nn.utils.clip_grad_norm_(self.model.parameters(), max_norm=1.0)
                optimizer.step()

                epoch_loss += loss.item() * len(X_batch)
                total_samples_seen += len(X_batch)
            total_loss += epoch_loss

        if total_samples_seen == 0:
            raise ValueError(f"Client '{self.client_id}' processed 0 training samples.")

        avg_loss = total_loss / total_samples_seen
        fit_duration = round(time.time() - fit_start, 2)
        num_examples = int(total_samples_seen // max(epochs, 1))
        updated_params = self.get_parameters(config)
        return received_snapshot, updated_params, num_examples, avg_loss, epochs, fit_duration, rx_bytes, server_round

    def _handle_secagg_phase(
        self,
        phase: str,
        parameters: List[np.ndarray],
        config: Dict[str, Union[bool, bytes, float, int, str]],
    ) -> Tuple[List[np.ndarray], int, Dict[str, Union[bool, bytes, float, int, str]]]:
        """Executes one Bonawitz (2017) Secure Aggregation phase inside Flower fit()."""
        round_id = int(config.get("secagg_round_id", config.get("server_round", 1)))
        threshold = int(config.get("secagg_threshold", 2))

        if phase == "advertise":
            self._secagg_session = SecAggClientSession(
                client_id=self.client_id,
                round_id=round_id,
                threshold=threshold,
                identity_private_key=self._identity_private_key,
            )
            ad = self._secagg_session.advertise()
            print(f"[Client {self.client_id} | Round {round_id:02d} | SecAgg] advertise: ephemeral X25519 pubkeys sent")
            return [], 0, {
                "client_id": self.client_id,
                "bank_name": self.bank_name,
                "secagg_phase": "advertise",
                "secagg_payload": json.dumps(ad),
                "pid": os.getpid(),
            }

        if phase == "share":
            if self._secagg_session is None or self._secagg_session.round_id != round_id:
                raise RuntimeError(f"Client '{self.client_id}' missing SecAgg session for round {round_id}.")
            directory = json.loads(str(config.get("secagg_directory", "{}")))
            envelopes = self._secagg_session.share(directory)
            print(f"[Client {self.client_id} | Round {round_id:02d} | SecAgg] share: AES-256-GCM envelopes created for {len(envelopes)} peer(s)")
            return [], 0, {
                "client_id": self.client_id,
                "bank_name": self.bank_name,
                "secagg_phase": "share",
                "secagg_payload": json.dumps(envelopes),
                "pid": os.getpid(),
            }

        if phase == "mask":
            if self._secagg_session is None or self._secagg_session.round_id != round_id:
                raise RuntimeError(f"Client '{self.client_id}' missing SecAgg session for round {round_id}.")
            u2_ids = json.loads(str(config.get("secagg_u2", "[]")))
            inbox = json.loads(str(config.get("secagg_inbox", "{}")))
            _, updated_params, num_examples, avg_loss, epochs, fit_duration, rx_bytes, server_round = (
                self._train_local_model(parameters, config)
            )
            masked_layers, masked_sha = self._secagg_session.receive_and_mask(
                local_weights=updated_params,
                num_examples=num_examples,
                u2_ids=u2_ids,
                inbox=inbox,
            )
            tx_bytes = self.calculate_parameter_bytes(masked_layers)
            self.total_bytes_sent += tx_bytes
            print(
                f"[Client {self.client_id} | Round {server_round:02d} | SecAgg] "
                f"mask done: samples={num_examples}, loss={avg_loss:.5f}, "
                f"masked_bytes={tx_bytes}, time={fit_duration}s (raw weights hidden)"
            )
            # Never transmit unmasked weights or raw param_delta_l2 in SecAgg mode!
            return masked_layers, num_examples, {
                "client_id": self.client_id,
                "bank_name": self.bank_name,
                "server_round": server_round,
                "secagg_phase": "mask",
                "secagg_payload_sha256": masked_sha,
                "train_loss": round(float(avg_loss), 5),
                "num_examples": num_examples,
                "local_epochs": epochs,
                "fit_duration_seconds": fit_duration,
                "bytes_sent": tx_bytes,
                "bytes_received": rx_bytes,
                "pid": os.getpid(),
            }

        if phase == "unmask":
            if self._secagg_session is None or self._secagg_session.round_id != round_id:
                raise RuntimeError(f"Client '{self.client_id}' missing SecAgg session for round {round_id}.")
            u3_ids = json.loads(str(config.get("secagg_u3", "[]")))
            session = self._secagg_session
            self._secagg_session = None
            try:
                shares_out = session.unmask(u3_ids)
            finally:
                session.clear_secrets()
            print(
                f"[Client {self.client_id} | Round {round_id:02d} | SecAgg] "
                f"unmask: released b_shares={len(shares_out['b_shares'])}, s_shares={len(shares_out['s_shares'])}"
            )
            return [], 0, {
                "client_id": self.client_id,
                "bank_name": self.bank_name,
                "secagg_phase": "unmask",
                "secagg_payload": json.dumps(shares_out),
                "pid": os.getpid(),
            }

        raise ValueError(f"Unknown SecAgg phase '{phase}'.")

    def fit(
        self,
        parameters: List[np.ndarray],
        config: Dict[str, Union[bool, bytes, float, int, str]]
    ) -> Tuple[List[np.ndarray], int, Dict[str, Union[bool, bytes, float, int, str]]]:
        """
        Performs local training on the client's private partition (or executes the
        requested Bonawitz Secure Aggregation phase when `secagg_phase` is set).
        """
        config = config or {}
        secagg_phase = config.get("secagg_phase")
        if secagg_phase:
            if not self.secure_agg:
                raise RuntimeError(
                    f"Server requested Secure Aggregation phase '{secagg_phase}', "
                    f"but client '{self.client_id}' was started without --secure-agg."
                )
            return self._handle_secagg_phase(str(secagg_phase), parameters, config)

        received_snapshot, updated_params, num_examples, avg_loss, epochs, fit_duration, rx_bytes, server_round = (
            self._train_local_model(parameters, config)
        )

        # Extract trained local parameters
        param_delta_l2, payload_sha256 = _compute_update_l2_and_hash(received_snapshot, updated_params)
        tx_bytes = self.calculate_parameter_bytes(updated_params)
        self.total_bytes_sent += tx_bytes

        print(
            f"[Client {self.client_id} | Round {server_round:02d}] "
            f"fit done: samples={num_examples}, loss={avg_loss:.5f}, "
            f"dW_L2={param_delta_l2:.4f}, time={fit_duration}s"
        )

        metrics = {
            "client_id": self.client_id,
            "bank_name": self.bank_name,
            "server_round": server_round,
            "train_loss": round(float(avg_loss), 5),
            "param_delta_l2": round(float(param_delta_l2), 5),
            "payload_sha256": payload_sha256,
            "num_examples": num_examples,
            "local_epochs": epochs,
            "fit_duration_seconds": fit_duration,
            "bytes_sent": tx_bytes,
            "bytes_received": rx_bytes,
            "pid": os.getpid(),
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
        config = config or {}
        server_round = int(config.get("server_round", 0))
        max_batches = config.get("max_batches", self.max_batches)
        max_batches = int(max_batches) if max_batches is not None else None

        rx_bytes = self.calculate_parameter_bytes(parameters)
        self.total_bytes_received += rx_bytes

        self.set_parameters(parameters)
        self.model.eval()

        criterion = nn.SmoothL1Loss(beta=1.0)
        total_loss = 0.0
        num_examples = 0

        all_preds = []
        all_targets = []

        with torch.no_grad():
            for batch_idx, (X_batch, y_scaled_batch, y_raw_batch) in enumerate(self.val_loader):
                if max_batches is not None and batch_idx >= max_batches:
                    break
                X_batch = X_batch.to(self.device)
                y_scaled_batch = y_scaled_batch.to(self.device)

                preds_scaled = self.model(X_batch)
                loss = criterion(preds_scaled, y_scaled_batch)
                total_loss += loss.item() * len(X_batch)
                num_examples += len(X_batch)

                preds_raw = (preds_scaled.cpu().numpy() * self.target_std) + self.target_mean
                all_preds.append(preds_raw)
                all_targets.append(y_raw_batch.numpy())

        if num_examples == 0:
            raise ValueError(f"Client '{self.client_id}' has an empty validation dataset.")

        avg_loss = total_loss / num_examples
        y_pred = np.clip(np.concatenate(all_preds, axis=0), 0.0, None)
        y_true = np.concatenate(all_targets, axis=0)

        # Compute clinical demand forecast metrics
        eval_metrics = evaluate_forecast(y_true, y_pred)
        wape_val = eval_metrics.get("wape_percent", eval_metrics.get("wape", 0.0))

        print(
            f"[Client {self.client_id} | Round {server_round:02d}] "
            f"eval done: samples={num_examples}, loss={avg_loss:.5f}, "
            f"MAE={eval_metrics['mae']:.3f}, WAPE={wape_val:.2f}%"
        )

        metrics = {
            "client_id": self.client_id,
            "bank_name": self.bank_name,
            "server_round": server_round,
            "eval_loss": round(float(avg_loss), 5),
            "mae": round(eval_metrics["mae"], 3),
            "rmse": round(eval_metrics["rmse"], 3),
            "wape": round(wape_val, 4),
            "num_examples": int(num_examples),
            "pid": os.getpid(),
        }

        return float(avg_loss), int(num_examples), metrics


def create_client(
    client_id: str,
    model_type: str = "lstm",
    base_dir: Optional[str] = None,
    batch_size: int = 128,
    local_epochs: int = 2,
    lr: float = 1e-3,
    seed: Optional[int] = None,
    max_batches: Optional[int] = None,
    secure_agg: bool = False,
    proximal_mu: float = 0.0,
    rare_group_weight: float = 1.0,
    identity_key_path: Optional[str] = None,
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
        data_base_dir=base_dir,
        batch_size=batch_size,
        local_epochs=local_epochs,
        lr=lr,
        seed=seed,
        max_batches=max_batches,
        secure_agg=secure_agg,
        proximal_mu=proximal_mu,
        rare_group_weight=rare_group_weight,
        identity_key_path=identity_key_path,
    )
