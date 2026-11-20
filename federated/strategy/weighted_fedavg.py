"""
Sample-Weighted Federated Averaging (FedAvg) Strategy.

Subclasses Flower's FedAvg strategy to implement:
- Weighted parameter aggregation proportional to client data volume.
- Network communication volume tracking (bytes uploaded/downloaded).
- Multi-client metric aggregation (Huber Loss, MAE, RMSE, WAPE).
- Convergence history logging for federated diagnostic curves.
"""

import math
from typing import Callable, Dict, List, Optional, Tuple, Union
import numpy as np
import flwr as fl
from flwr.common import (
    EvaluateIns,
    EvaluateRes,
    FitIns,
    FitRes,
    Parameters,
    Scalar,
    ndarrays_to_parameters,
    parameters_to_ndarrays,
)
from flwr.server.client_proxy import ClientProxy
from flwr.server.strategy import FedAvg


class WeightedFedAvg(FedAvg):
    """
    Enhanced FedAvg Strategy with detailed logging, communication accounting,
    and clinical metric aggregation.
    """
    def __init__(
        self,
        fraction_fit: float = 1.0,
        fraction_evaluate: float = 1.0,
        min_fit_clients: int = 3,
        min_evaluate_clients: int = 3,
        min_available_clients: int = 3,
        evaluate_fn: Optional[
            Callable[[int, Parameters, Dict[str, Scalar]], Optional[Tuple[float, Dict[str, Scalar]]]]
        ] = None,
        on_fit_config_fn: Optional[Callable[[int], Dict[str, Scalar]]] = None,
        on_evaluate_config_fn: Optional[Callable[[int], Dict[str, Scalar]]] = None,
        initial_parameters: Optional[Parameters] = None,
        local_epochs: int = 2,
        client_lr: float = 1e-3
    ):
        super().__init__(
            fraction_fit=fraction_fit,
            fraction_evaluate=fraction_evaluate,
            min_fit_clients=min_fit_clients,
            min_evaluate_clients=min_evaluate_clients,
            min_available_clients=min_available_clients,
            evaluate_fn=evaluate_fn,
            on_fit_config_fn=on_fit_config_fn or (lambda server_round: {"local_epochs": local_epochs, "lr": client_lr}),
            on_evaluate_config_fn=on_evaluate_config_fn,
            initial_parameters=initial_parameters,
            fit_metrics_aggregation_fn=self._aggregate_fit_metrics,
            evaluate_metrics_aggregation_fn=self._aggregate_evaluate_metrics
        )
        self.history: Dict[str, List] = {
            "rounds": [],
            "train_loss": [],
            "val_loss": [],
            "val_mae": [],
            "val_rmse": [],
            "val_wape": [],
            "client_losses": {},
            "round_bytes": [],
            "cumulative_bytes": []
        }
        self.total_communication_bytes = 0

    def _aggregate_fit_metrics(self, metrics: List[Tuple[int, Dict[str, Scalar]]]) -> Dict[str, Scalar]:
        """
        Aggregates client training metrics weighted by local sample size.
        """
        total_examples = sum(num_examples for num_examples, _ in metrics)
        if total_examples == 0:
            return {}

        weighted_loss = sum(num_examples * m.get("train_loss", 0.0) for num_examples, m in metrics) / total_examples
        total_round_bytes = sum(m.get("bytes_sent", 0) + m.get("bytes_received", 0) for _, m in metrics)

        return {
            "train_loss": round(float(weighted_loss), 5),
            "total_round_bytes": int(total_round_bytes),
            "total_examples": int(total_examples)
        }

    def _aggregate_evaluate_metrics(self, metrics: List[Tuple[int, Dict[str, Scalar]]]) -> Dict[str, Scalar]:
        """
        Aggregates federated validation metrics across participating blood banks.
        """
        total_examples = sum(num_examples for num_examples, _ in metrics)
        if total_examples == 0:
            return {}

        weighted_mae = sum(num_examples * m.get("mae", 0.0) for num_examples, m in metrics) / total_examples
        weighted_wape = sum(num_examples * m.get("wape", 0.0) for num_examples, m in metrics) / total_examples
        weighted_sq_rmse = sum(num_examples * (m.get("rmse", 0.0) ** 2) for num_examples, m in metrics) / total_examples
        weighted_rmse = math.sqrt(weighted_sq_rmse)

        return {
            "mae": round(float(weighted_mae), 3),
            "rmse": round(float(weighted_rmse), 3),
            "wape": round(float(weighted_wape), 4)
        }

    def aggregate_fit(
        self,
        server_round: int,
        results: List[Tuple[ClientProxy, FitRes]],
        failures: List[Union[Tuple[ClientProxy, FitRes], BaseException]]
    ) -> Tuple[Optional[Parameters], Dict[str, Scalar]]:
        """
        Computes FedAvg parameter update and logs round metrics.
        """
        if not results:
            return None, {}

        # Standard Flower FedAvg aggregation
        aggregated_parameters, metrics = super().aggregate_fit(server_round, results, failures)

        if aggregated_parameters is not None:
            # Per-client loss tracking
            for _, fit_res in results:
                client_id = str(fit_res.metrics.get("client_id", "unknown"))
                loss = float(fit_res.metrics.get("train_loss", 0.0))
                if client_id not in self.history["client_losses"]:
                    self.history["client_losses"][client_id] = []
                self.history["client_losses"][client_id].append(loss)

            round_loss = metrics.get("train_loss", 0.0)
            round_bytes = metrics.get("total_round_bytes", 0)
            self.total_communication_bytes += round_bytes

            self.history["rounds"].append(server_round)
            self.history["train_loss"].append(round_loss)
            self.history["round_bytes"].append(round_bytes)
            self.history["cumulative_bytes"].append(self.total_communication_bytes)

            print(
                f"[Server Round {server_round:02d}] "
                f"Aggregated Train Loss: {round_loss:.4f} | "
                f"Round Data Transferred: {round_bytes / 1024:.1f} KB | "
                f"Total Cumulative: {self.total_communication_bytes / (1024 * 1024):.2f} MB"
            )

        return aggregated_parameters, metrics

    def aggregate_evaluate(
        self,
        server_round: int,
        results: List[Tuple[ClientProxy, EvaluateRes]],
        failures: List[Union[Tuple[ClientProxy, EvaluateRes], BaseException]]
    ) -> Tuple[Optional[float], Dict[str, Scalar]]:
        """
        Aggregates local validation performance reported by blood bank clients.
        """
        loss, metrics = super().aggregate_evaluate(server_round, results, failures)

        if loss is not None:
            self.history["val_loss"].append(round(float(loss), 5))
            self.history["val_mae"].append(metrics.get("mae", 0.0))
            self.history["val_rmse"].append(metrics.get("rmse", 0.0))
            self.history["val_wape"].append(metrics.get("wape", 0.0))

            print(
                f"[Server Round {server_round:02d} Eval] "
                f"Weighted Val Loss: {loss:.4f} | "
                f"Weighted MAE: {metrics.get('mae', 0.0):.2f} units | "
                f"Weighted WAPE: {metrics.get('wape', 0.0):.2f}%"
            )

        return loss, metrics
