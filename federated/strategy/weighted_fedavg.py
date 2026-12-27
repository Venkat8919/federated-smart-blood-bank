"""
Sample-Weighted Federated Averaging (FedAvg) Strategy.

Subclasses Flower's FedAvg strategy to implement:
- Weighted parameter aggregation proportional to client data volume.
- Network communication volume tracking (bytes uploaded/downloaded).
- Multi-client metric aggregation (Huber Loss, MAE, RMSE, WAPE).
- Convergence history logging for federated diagnostic curves.
"""

import math
from typing import Any, Callable, Dict, List, Optional, Tuple, Union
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


def _compute_l2_delta(
    prev_params: Optional[List[np.ndarray]],
    new_params: List[np.ndarray],
) -> float:
    """Computes L2 norm of parameter change between two weight lists."""
    if prev_params is None or len(prev_params) != len(new_params):
        return 0.0
    sq_sum = 0.0
    for old_arr, new_arr in zip(prev_params, new_params):
        if old_arr.shape != new_arr.shape:
            return 0.0
        diff = new_arr.astype(np.float64) - old_arr.astype(np.float64)
        sq_sum += float(np.sum(diff * diff))
    return float(math.sqrt(sq_sum))


class WeightedFedAvg(FedAvg):
    """
    Enhanced FedAvg Strategy with:
    - Strict validation of client updates (shape match, finite weights, positive examples).
    - Minimum quorum enforcement and failed/rejected client tracking.
    - Parameter delta L2 verification proving genuine client updates.
    - Network communication volume tracking (bytes uploaded/downloaded).
    - Best-validation-round parameter snapshot tracking for safe checkpointing.
    """
    def __init__(
        self,
        fraction_fit: float = 1.0,
        fraction_evaluate: float = 1.0,
        min_fit_clients: int = 3,
        min_evaluate_clients: int = 3,
        min_available_clients: int = 3,
        accept_failures: bool = True,
        evaluate_fn: Optional[
            Callable[[int, List[np.ndarray], Dict[str, Scalar]], Optional[Tuple[float, Dict[str, Scalar]]]]
        ] = None,
        on_fit_config_fn: Optional[Callable[[int], Dict[str, Scalar]]] = None,
        on_evaluate_config_fn: Optional[Callable[[int], Dict[str, Scalar]]] = None,
        initial_parameters: Optional[Parameters] = None,
        local_epochs: int = 2,
        client_lr: float = 1e-3,
        seed: Optional[int] = None,
        secure_agg: bool = False,
        secagg_threshold: Optional[int] = None,
        proximal_mu: float = 0.0,
        rare_group_weight: float = 1.0,
    ):
        def _default_fit_config(server_round: int) -> Dict[str, Scalar]:
            cfg: Dict[str, Scalar] = {
                "server_round": int(server_round),
                "local_epochs": int(local_epochs),
                "lr": float(client_lr),
                "proximal_mu": float(proximal_mu),
                "rare_group_weight": float(rare_group_weight),
            }
            if seed is not None:
                cfg["seed"] = int(seed)
            return cfg

        def _default_eval_config(server_round: int) -> Dict[str, Scalar]:
            return {"server_round": int(server_round)}

        super().__init__(
            fraction_fit=fraction_fit,
            fraction_evaluate=fraction_evaluate,
            min_fit_clients=min_fit_clients,
            min_evaluate_clients=min_evaluate_clients,
            min_available_clients=min_available_clients,
            accept_failures=accept_failures,
            evaluate_fn=evaluate_fn,
            on_fit_config_fn=on_fit_config_fn or _default_fit_config,
            on_evaluate_config_fn=on_evaluate_config_fn or _default_eval_config,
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
            "global_delta_l2": [],
            "client_losses": {},
            "client_deltas_l2": {},
            "round_bytes": [],
            "cumulative_bytes": [],
            "round_durations_sec": [],
            "aggregation_statuses": [],
            "global_weights_sha256": [],
            "participating_clients": [],
            "dropped_clients": [],
            "client_round_records": [],
            "fit_failures": [],
            "eval_failures": [],
            "rejected_updates": [],
        }
        self.total_communication_bytes = 0
        self.total_fit_failures = 0
        self.total_eval_failures = 0
        self.total_rejected_updates = 0
        self.latest_parameters: Optional[List[np.ndarray]] = (
            parameters_to_ndarrays(initial_parameters) if initial_parameters is not None else None
        )
        self.best_parameters: Optional[List[np.ndarray]] = None
        self.best_round: Optional[int] = None
        self.best_val_mae: float = float("inf")
        self._reference_shapes: Optional[List[Tuple[int, ...]]] = (
            [arr.shape for arr in self.latest_parameters] if self.latest_parameters is not None else None
        )
        self._initial_quorum_seen = False
        self.secure_agg = bool(secure_agg)
        self.secagg_threshold = int(secagg_threshold) if secagg_threshold is not None else max(2, int(min_fit_clients))
        self.proximal_mu = max(0.0, float(proximal_mu))
        self.rare_group_weight = max(1.0, float(rare_group_weight))
        self.strategy_name = "FEDPROX" if self.proximal_mu > 0.0 else "WEIGHTED_FEDAVG"
        self.secagg_successful_rounds = 0
        self.secagg_failed_rounds = 0
        self.instability_warnings: List[str] = []
        self.history["secagg_rounds"] = []
        self.history["instability_warnings"] = self.instability_warnings

    def record_secagg_round(
        self,
        server_round: int,
        agg_float: Optional[List[np.ndarray]],
        secagg_summary: Dict[str, Any],
        round_bytes: int = 0,
        fit_failures: int = 0,
        round_duration_sec: float = 0.0,
        client_telemetry: Optional[Dict[str, Dict[str, Any]]] = None,
    ) -> Tuple[Optional[Parameters], Dict[str, Scalar]]:
        """
        Records a completed or failed Bonawitz Secure Aggregation round without
        ever storing raw client weights, private keys, or secret shares.
        """
        self.total_fit_failures += int(fit_failures)
        self.total_rejected_updates += int(secagg_summary.get("rejected_updates", 0))
        self.history["secagg_rounds"].append(secagg_summary)

        if agg_float is None or secagg_summary.get("status") != "AGGREGATED":
            self.secagg_failed_rounds += 1
            print(
                f"[Server Round {server_round:02d} | SecAgg] FAILED ({secagg_summary.get('status')}): "
                f"{secagg_summary.get('reason', 'quorum not met')}"
            )
            return None, {
                "status": str(secagg_summary.get("status", "FAILED")).lower(),
                "secagg_enabled": True,
                "secagg_threshold": self.secagg_threshold,
                "fit_failures": int(fit_failures),
                "rejected_updates": int(secagg_summary.get("rejected_updates", 0)),
            }

        import hashlib
        self.secagg_successful_rounds += 1
        prev_params = self.latest_parameters
        global_delta = _compute_l2_delta(prev_params, agg_float)
        self.latest_parameters = [arr.copy() for arr in agg_float]
        self.total_communication_bytes += int(round_bytes)

        h = hashlib.sha256()
        for arr in agg_float:
            h.update(np.ascontiguousarray(arr, dtype=np.float32).tobytes())
        weights_sha = h.hexdigest()

        round_loss = float(secagg_summary.get("weighted_train_loss", 0.0))
        participants = list(secagg_summary.get("participating_clients", []))
        dropped = list(secagg_summary.get("dropped_clients", []))
        self.history["rounds"].append(int(server_round))
        self.history["train_loss"].append(round_loss)
        self.history["global_delta_l2"].append(round(global_delta, 5))
        self.history["round_bytes"].append(int(round_bytes))
        self.history["cumulative_bytes"].append(int(self.total_communication_bytes))
        self.history["round_durations_sec"].append(round(float(round_duration_sec), 3))
        self.history["aggregation_statuses"].append("AGGREGATED")
        self.history["global_weights_sha256"].append(weights_sha)
        self.history["participating_clients"].append(participants)
        self.history["dropped_clients"].append(dropped)
        self.history["fit_failures"].append(int(fit_failures))
        self.history["rejected_updates"].append(int(secagg_summary.get("rejected_updates", 0)))

        round_recs: Dict[str, Dict[str, Any]] = {}
        telemetry_map = client_telemetry or {}
        for cid in participants:
            tm = telemetry_map.get(cid, {})
            round_recs[cid] = {
                "client_id": cid,
                "bank_name": str(tm.get("bank_name", "")),
                "participated": True,
                "failure_reason": "",
                "num_examples": int(tm.get("num_examples", 0)),
                "train_loss": float(tm["train_loss"]) if tm.get("train_loss") is not None else None,
                "bytes_sent": int(tm.get("bytes_sent", 0)),
                "bytes_received": int(tm.get("bytes_received", 0)),
                "fit_duration_seconds": float(tm.get("fit_duration_seconds", 0.0)),
                "parameter_delta_l2": 0.0,
                "payload_sha256": str(tm.get("secagg_payload_sha256", "")),
            }
        for cid in dropped:
            round_recs[cid] = {
                "client_id": cid,
                "bank_name": str(telemetry_map.get(cid, {}).get("bank_name", "")),
                "participated": False,
                "failure_reason": "dropped_during_secagg_round",
                "num_examples": 0,
                "train_loss": None,
                "bytes_sent": 0,
                "bytes_received": 0,
                "fit_duration_seconds": 0.0,
                "parameter_delta_l2": 0.0,
                "payload_sha256": "",
            }
        self.history["client_round_records"].append({"round": int(server_round), "clients": round_recs})

        print(
            f"[Server Round {server_round:02d} | SecAgg] "
            f"AGGREGATED | U1={secagg_summary.get('u1_advertised')} U2={secagg_summary.get('u2_shared')} "
            f"U3={secagg_summary.get('u3_masked')} U4={secagg_summary.get('u4_unmasked')} "
            f"(drop={len(secagg_summary.get('dropped_clients', []))}, fail={fit_failures}, "
            f"rej={secagg_summary.get('rejected_updates', 0)}) | "
            f"Loss={round_loss:.4f} | dW_L2={global_delta:.4f} | "
            f"Round Data: {round_bytes / 1024:.1f} KB"
        )
        return ndarrays_to_parameters(agg_float), {
            "train_loss": round(round_loss, 5),
            "total_round_bytes": int(round_bytes),
            "total_examples": int(secagg_summary.get("total_examples", 0)),
            "participating_clients": len(participants),
            "global_delta_l2": round(global_delta, 5),
            "fit_failures": int(fit_failures),
            "rejected_updates": int(secagg_summary.get("rejected_updates", 0)),
            "secagg_enabled": True,
            "secagg_status": "AGGREGATED",
        }

    def configure_fit(self, server_round: int, parameters: Parameters, client_manager):
        """
        Waits for min_available_clients on Round 1 (before reading num_available so all
        arriving clients are sampled reliably). On subsequent rounds, waits only for
        min_fit_clients so a disconnected client does not deadlock remaining quorum.
        """
        required_wait = self.min_available_clients if not self._initial_quorum_seen else self.min_fit_clients
        client_manager.wait_for(required_wait)
        self._initial_quorum_seen = True

        config = self.on_fit_config_fn(server_round) if self.on_fit_config_fn is not None else {}
        fit_ins = FitIns(parameters, config)

        num_available = client_manager.num_available()
        sample_size = max(int(num_available * self.fraction_fit), self.min_fit_clients)
        clients = client_manager.sample(num_clients=sample_size, min_num_clients=required_wait)
        return [(client, fit_ins) for client in clients]

    def configure_evaluate(self, server_round: int, parameters: Parameters, client_manager):
        """
        Uses min_evaluate_clients (not min_available_clients) once training has begun
        so evaluation proceeds smoothly when a client disconnects during fit().
        """
        if self.fraction_evaluate == 0.0:
            return []
        required_wait = self.min_evaluate_clients if self._initial_quorum_seen else self.min_available_clients
        client_manager.wait_for(required_wait)

        config = self.on_evaluate_config_fn(server_round) if self.on_evaluate_config_fn is not None else {}
        evaluate_ins = EvaluateIns(parameters, config)

        num_available = client_manager.num_available()
        sample_size = max(int(num_available * self.fraction_evaluate), self.min_evaluate_clients)
        clients = client_manager.sample(num_clients=sample_size, min_num_clients=required_wait)
        return [(client, evaluate_ins) for client in clients]

    def _validate_fit_result(self, fit_res: FitRes) -> Tuple[bool, str, Optional[List[np.ndarray]]]:
        """Rejects empty, wrong-shape, zero-sample, or non-finite client updates."""
        if fit_res is None:
            return False, "FitRes is None", None
        if fit_res.num_examples is None or fit_res.num_examples <= 0:
            return False, f"Invalid num_examples={fit_res.num_examples}", None
        try:
            ndarrays = parameters_to_ndarrays(fit_res.parameters)
        except Exception as exc:
            return False, f"Failed to deserialize parameters: {exc}", None
        if not ndarrays:
            return False, "Empty parameter list", None
        if self._reference_shapes is not None:
            if len(ndarrays) != len(self._reference_shapes):
                return (
                    False,
                    f"Tensor count mismatch: expected {len(self._reference_shapes)}, got {len(ndarrays)}",
                    None,
                )
            for idx, (arr, exp_shape) in enumerate(zip(ndarrays, self._reference_shapes)):
                if arr.shape != exp_shape:
                    return (
                        False,
                        f"Tensor {idx} shape mismatch: expected {exp_shape}, got {arr.shape}",
                        None,
                    )
        for idx, arr in enumerate(ndarrays):
            if not np.issubdtype(arr.dtype, np.floating):
                return False, f"Tensor {idx} has non-floating dtype {arr.dtype}", None
            if not np.all(np.isfinite(arr)):
                return False, f"Tensor {idx} contains NaN/Inf weights", None
        raw_loss = fit_res.metrics.get("train_loss", 0.0) if fit_res.metrics else 0.0
        try:
            loss_val = float(raw_loss)
            if not math.isfinite(loss_val) or loss_val < 0:
                return False, f"Invalid train_loss={raw_loss}", None
        except (TypeError, ValueError):
            return False, f"Non-numeric train_loss={raw_loss}", None
        return True, "", ndarrays

    def _aggregate_fit_metrics(self, metrics: List[Tuple[int, Dict[str, Scalar]]]) -> Dict[str, Scalar]:
        """
        Aggregates client training metrics weighted by local sample size.
        """
        total_examples = sum(num_examples for num_examples, _ in metrics)
        if total_examples == 0:
            return {}

        weighted_loss = sum(num_examples * float(m.get("train_loss", 0.0)) for num_examples, m in metrics) / total_examples
        total_round_bytes = sum(int(m.get("bytes_sent", 0)) + int(m.get("bytes_received", 0)) for _, m in metrics)

        return {
            "train_loss": round(float(weighted_loss), 5),
            "total_round_bytes": int(total_round_bytes),
            "total_examples": int(total_examples),
            "participating_clients": int(len(metrics)),
        }

    def _aggregate_evaluate_metrics(self, metrics: List[Tuple[int, Dict[str, Scalar]]]) -> Dict[str, Scalar]:
        """
        Aggregates federated validation metrics across participating blood banks.
        """
        total_examples = sum(num_examples for num_examples, _ in metrics)
        if total_examples == 0:
            return {}

        weighted_mae = sum(num_examples * float(m.get("mae", 0.0)) for num_examples, m in metrics) / total_examples
        weighted_wape = sum(num_examples * float(m.get("wape", 0.0)) for num_examples, m in metrics) / total_examples
        weighted_sq_rmse = sum(num_examples * (float(m.get("rmse", 0.0)) ** 2) for num_examples, m in metrics) / total_examples
        weighted_rmse = math.sqrt(max(0.0, weighted_sq_rmse))

        return {
            "mae": round(float(weighted_mae), 3),
            "rmse": round(float(weighted_rmse), 3),
            "wape": round(float(weighted_wape), 4),
            "total_examples": int(total_examples),
            "evaluating_clients": int(len(metrics)),
        }

    def aggregate_fit(
        self,
        server_round: int,
        results: List[Tuple[ClientProxy, FitRes]],
        failures: List[Union[Tuple[ClientProxy, FitRes], BaseException]]
    ) -> Tuple[Optional[Parameters], Dict[str, Scalar]]:
        """
        Validates client updates, enforces minimum quorum, computes FedAvg parameter
        update, verifies parameter delta norm, and logs round diagnostics.
        """
        num_failures = len(failures) if failures else 0
        self.total_fit_failures += num_failures
        if num_failures > 0:
            print(f"[Server Round {server_round:02d}] WARNING: {num_failures} client fit failure(s) recorded.")

        valid_results: List[Tuple[ClientProxy, FitRes]] = []
        rejected_reasons: List[str] = []
        client_arrays: List[Tuple[str, List[np.ndarray], FitRes]] = []

        for client_proxy, fit_res in results:
            cid = str((fit_res.metrics or {}).get("client_id", "unknown"))
            ok, reason, ndarrays = self._validate_fit_result(fit_res)
            if not ok:
                self.total_rejected_updates += 1
                msg = f"{cid}: {reason}"
                rejected_reasons.append(msg)
                print(f"[Server Round {server_round:02d}] REJECTED client update ({msg}).")
                continue
            if self._reference_shapes is None and ndarrays is not None:
                self._reference_shapes = [a.shape for a in ndarrays]
            valid_results.append((client_proxy, fit_res))
            client_arrays.append((cid, ndarrays, fit_res))

        if len(valid_results) < self.min_fit_clients:
            print(
                f"[Server Round {server_round:02d}] QUORUM NOT MET: "
                f"{len(valid_results)} valid update(s) < min_fit_clients={self.min_fit_clients}. Skipping aggregation."
            )
            return None, {
                "status": "quorum_not_met",
                "valid_clients": len(valid_results),
                "min_fit_clients": self.min_fit_clients,
                "fit_failures": num_failures,
                "rejected_updates": len(rejected_reasons),
            }

        prev_params = self.latest_parameters
        # Standard Flower FedAvg aggregation over validated updates only
        aggregated_parameters, metrics = super().aggregate_fit(server_round, valid_results, [])
        if aggregated_parameters is None:
            return None, {"status": "aggregation_failed"}

        agg_ndarrays = parameters_to_ndarrays(aggregated_parameters)
        if any(not np.all(np.isfinite(arr)) for arr in agg_ndarrays):
            print(f"[Server Round {server_round:02d}] REJECTED aggregated weights: non-finite values detected.")
            return None, {"status": "non_finite_aggregate"}

        global_delta = _compute_l2_delta(prev_params, agg_ndarrays)
        self.latest_parameters = [arr.copy() for arr in agg_ndarrays]

        import hashlib
        h = hashlib.sha256()
        for arr in agg_ndarrays:
            h.update(np.ascontiguousarray(arr, dtype=np.float32).tobytes())
        weights_sha = h.hexdigest()

        round_clients: List[str] = []
        round_recs: Dict[str, Dict[str, Any]] = {}
        max_client_dur = 0.0
        for cid, ndarrays, fit_res in client_arrays:
            m = fit_res.metrics or {}
            loss = float(m.get("train_loss", 0.0))
            c_delta = _compute_l2_delta(prev_params, ndarrays)
            c_dur = float(m.get("fit_duration_seconds", 0.0))
            max_client_dur = max(max_client_dur, c_dur)
            self.history["client_losses"].setdefault(cid, []).append(loss)
            self.history["client_deltas_l2"].setdefault(cid, []).append(round(c_delta, 5))
            round_clients.append(cid)
            round_recs[cid] = {
                "client_id": cid,
                "bank_name": str(m.get("bank_name", "")),
                "participated": True,
                "failure_reason": "",
                "num_examples": int(fit_res.num_examples or 0),
                "train_loss": round(loss, 5),
                "bytes_sent": int(m.get("bytes_sent", 0)),
                "bytes_received": int(m.get("bytes_received", 0)),
                "fit_duration_seconds": round(c_dur, 3),
                "parameter_delta_l2": round(c_delta, 5),
                "payload_sha256": str(m.get("payload_sha256", "")),
            }

        round_loss = float(metrics.get("train_loss", 0.0))
        round_bytes = int(metrics.get("total_round_bytes", 0))
        self.total_communication_bytes += round_bytes

        self.history["rounds"].append(int(server_round))
        self.history["train_loss"].append(round_loss)
        self.history["global_delta_l2"].append(round(global_delta, 5))
        self.history["round_bytes"].append(round_bytes)
        self.history["cumulative_bytes"].append(self.total_communication_bytes)
        self.history["round_durations_sec"].append(round(max_client_dur, 3))
        self.history["aggregation_statuses"].append("AGGREGATED")
        self.history["global_weights_sha256"].append(weights_sha)
        self.history["participating_clients"].append(round_clients)
        self.history["dropped_clients"].append([])
        self.history["client_round_records"].append({"round": int(server_round), "clients": round_recs})
        self.history["fit_failures"].append(num_failures)
        self.history["rejected_updates"].append(len(rejected_reasons))

        metrics["global_delta_l2"] = round(global_delta, 5)
        metrics["fit_failures"] = num_failures
        metrics["rejected_updates"] = len(rejected_reasons)

        print(
            f"[Server Round {server_round:02d}] "
            f"Clients: {len(valid_results)} (fail={num_failures}, rej={len(rejected_reasons)}) | "
            f"Aggregated Train Loss: {round_loss:.4f} | "
            f"dW_L2: {global_delta:.4f} | "
            f"Round Data: {round_bytes / 1024:.1f} KB | "
            f"Cumulative: {self.total_communication_bytes / (1024 * 1024):.2f} MB"
        )

        return aggregated_parameters, metrics

    def aggregate_evaluate(
        self,
        server_round: int,
        results: List[Tuple[ClientProxy, EvaluateRes]],
        failures: List[Union[Tuple[ClientProxy, EvaluateRes], BaseException]]
    ) -> Tuple[Optional[float], Dict[str, Scalar]]:
        """
        Aggregates local validation performance reported by blood bank clients,
        ignoring failed or non-finite responses, and tracks the best validation round.
        """
        num_failures = len(failures) if failures else 0
        self.total_eval_failures += num_failures
        if num_failures > 0:
            print(f"[Server Round {server_round:02d} Eval] WARNING: {num_failures} client eval failure(s).")

        valid_evals: List[Tuple[ClientProxy, EvaluateRes]] = []
        for client_proxy, eval_res in results:
            if eval_res is None or eval_res.num_examples <= 0:
                continue
            if eval_res.loss is None or not math.isfinite(float(eval_res.loss)):
                continue
            valid_evals.append((client_proxy, eval_res))

        if len(valid_evals) < self.min_evaluate_clients:
            print(
                f"[Server Round {server_round:02d} Eval] Insufficient valid evaluations "
                f"({len(valid_evals)} < {self.min_evaluate_clients})."
            )
            return None, {"eval_failures": num_failures}

        loss, metrics = super().aggregate_evaluate(server_round, valid_evals, [])

        if loss is not None:
            val_mae = float(metrics.get("mae", float("inf")))
            self.history["val_loss"].append(round(float(loss), 5))
            self.history["val_mae"].append(val_mae)
            self.history["val_rmse"].append(float(metrics.get("rmse", 0.0)))
            self.history["val_wape"].append(float(metrics.get("wape", 0.0)))
            self.history["eval_failures"].append(num_failures)

            if math.isfinite(val_mae) and val_mae < self.best_val_mae and self.latest_parameters is not None:
                self.best_val_mae = val_mae
                self.best_round = int(server_round)
                self.best_parameters = [arr.copy() for arr in self.latest_parameters]

            print(
                f"[Server Round {server_round:02d} Eval] "
                f"Clients: {len(valid_evals)} (fail={num_failures}) | "
                f"Weighted Val Loss: {loss:.4f} | "
                f"Weighted MAE: {val_mae:.3f} units | "
                f"Weighted WAPE: {metrics.get('wape', 0.0):.2f}%"
            )

        return loss, metrics
