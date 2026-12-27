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
import math
import hashlib
import shutil
import tempfile
from datetime import datetime, timezone
from typing import Dict, List, Optional, Tuple, Any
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
    FitIns,
    Parameters,
    ndarrays_to_parameters,
    parameters_to_ndarrays
)
from flwr.server import ServerConfig
from flwr.server.client_manager import SimpleClientManager
from flwr.server.server import Server as FlowerServer, fit_clients

from ml.models.lstm import DemandLSTM
from ml.models.gru import DemandGRU
from ml.training.dataset import build_windowed_dataset, BloodDemandDataset
from ml.evaluation.metrics import evaluate_forecast
from federated.security.secure_agg import PROTOCOL_NAME as SECAGG_PROTOCOL_NAME, SecAggServerRound
from federated.strategy.weighted_fedavg import WeightedFedAvg


def compute_file_sha256(path: str) -> str:
    """Computes SHA-256 hex digest of a file on disk."""
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def verify_state_dict_for_model(
    state_dict: Dict[str, torch.Tensor],
    reference_model: nn.Module,
) -> Dict[str, Any]:
    """
    Verifies a state dict strictly matches reference_model architecture
    (exact keys, exact shapes, finite non-NaN/Inf tensor values).
    Raises ValueError on any incompatibility or corrupted weight.
    """
    if not isinstance(state_dict, dict) or not state_dict:
        raise ValueError("Checkpoint state dict is empty or not a dictionary.")

    ref_sd = reference_model.state_dict()
    ref_keys = set(ref_sd.keys())
    got_keys = set(state_dict.keys())
    if ref_keys != got_keys:
        missing = sorted(ref_keys - got_keys)
        unexpected = sorted(got_keys - ref_keys)
        raise ValueError(
            f"Architecture key mismatch: missing={missing}, unexpected={unexpected}."
        )

    total_params = 0
    for key, ref_tensor in ref_sd.items():
        got_tensor = state_dict[key]
        if not isinstance(got_tensor, torch.Tensor):
            raise ValueError(f"State dict entry '{key}' is not a torch.Tensor.")
        if tuple(got_tensor.shape) != tuple(ref_tensor.shape):
            raise ValueError(
                f"Shape mismatch for '{key}': expected {tuple(ref_tensor.shape)}, "
                f"got {tuple(got_tensor.shape)}."
            )
        if not torch.isfinite(got_tensor).all():
            raise ValueError(f"Non-finite (NaN/Inf) weights detected in tensor '{key}'.")
        total_params += got_tensor.numel()

    return {"valid": True, "tensor_count": len(state_dict), "parameter_count": int(total_params)}


def _extract_quality_key(metrics: Dict[str, Any]) -> Optional[Tuple[float, float, float]]:
    """
    Returns (test_mae, test_wape, test_rmse) tuple (lower is better), or None
    if required metrics are missing or non-finite.
    """
    if not isinstance(metrics, dict):
        return None
    mae = metrics.get("test_mae", metrics.get("mae"))
    rmse = metrics.get("test_rmse", metrics.get("rmse"))
    wape = metrics.get("test_wape", metrics.get("wape_percent", metrics.get("wape")))
    vals = []
    for v in (mae, wape, rmse):
        if v is None or isinstance(v, bool):
            return None
        try:
            fv = float(v)
        except (TypeError, ValueError):
            return None
        if not math.isfinite(fv) or fv < 0:
            return None
        vals.append(fv)
    return (vals[0], vals[1], vals[2])


def _atomic_write_bytes(dest_path: str, payload_writer) -> None:
    """Writes atomically using a temporary file in the same directory + os.replace."""
    dest_dir = os.path.dirname(os.path.abspath(dest_path))
    os.makedirs(dest_dir, exist_ok=True)
    fd, tmp_path = tempfile.mkstemp(dir=dest_dir, prefix=".tmp_ckpt_")
    os.close(fd)
    try:
        payload_writer(tmp_path)
        os.replace(tmp_path, dest_path)
    except Exception:
        if os.path.exists(tmp_path):
            os.remove(tmp_path)
        raise


def _atomic_write_json(dest_path: str, payload: Any) -> None:
    """Writes JSON atomically with an explicitly closed UTF-8 file handle."""
    def _writer(tmp_path: str) -> None:
        with open(tmp_path, "w", encoding="utf-8") as f:
            json.dump(payload, f, indent=2)

    _atomic_write_bytes(dest_path, _writer)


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
        self.last_save_result: Optional[Dict[str, Any]] = None
        if self.model_type == "lstm":
            self.hidden_dim = 64
            self.num_layers = 2
            self.global_model = DemandLSTM(
                input_dim=input_dim,
                hidden_dim=self.hidden_dim,
                num_layers=self.num_layers,
                output_dim=output_dim,
                dropout=0.2
            )
        elif self.model_type == "gru":
            self.hidden_dim = 48
            self.num_layers = 2
            self.global_model = DemandGRU(
                input_dim=input_dim,
                hidden_dim=self.hidden_dim,
                num_layers=self.num_layers,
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
            "test_wape": round(float(wape_val), 4),
            "test_r2": round(float(metrics["r2_score"]), 4) if metrics.get("r2_score") is not None else None,
        }

    def _build_fresh_model(self) -> nn.Module:
        if self.model_type == "lstm":
            return DemandLSTM(
                input_dim=self.input_dim,
                hidden_dim=self.hidden_dim,
                num_layers=self.num_layers,
                output_dim=self.output_dim,
                dropout=0.2,
            ).to(self.device)
        return DemandGRU(
            input_dim=self.input_dim,
            hidden_dim=self.hidden_dim,
            num_layers=self.num_layers,
            output_dim=self.output_dim,
            dropout=0.2,
        ).to(self.device)

    def _append_registry(self, entry: Dict[str, Any]) -> None:
        registry_path = os.path.join(self.checkpoint_dir, "checkpoint_registry.json")
        registry = []
        if os.path.exists(registry_path):
            try:
                with open(registry_path, "r") as f:
                    loaded = json.load(f)
                    if isinstance(loaded, list):
                        registry = loaded
            except (json.JSONDecodeError, OSError):
                registry = []
        registry.append(entry)
        _atomic_write_json(registry_path, registry)

    def _archive_existing_active(self, active_path: str, meta_path: str) -> Optional[str]:
        """Archives existing active checkpoint + metadata without deleting history."""
        if not os.path.exists(active_path):
            return None
        archive_dir = os.path.join(self.checkpoint_dir, "archive")
        os.makedirs(archive_dir, exist_ok=True)
        existing_sha = compute_file_sha256(active_path)[:8]
        round_tag = "r00"
        ts_tag = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
        if os.path.exists(meta_path):
            try:
                with open(meta_path, "r") as f:
                    old_meta = json.load(f)
                if isinstance(old_meta.get("server_round"), int):
                    round_tag = f"r{old_meta['server_round']:02d}"
            except (json.JSONDecodeError, OSError):
                pass
        base = os.path.splitext(os.path.basename(active_path))[0]
        archived_weights = os.path.join(archive_dir, f"{base}_{round_tag}_{ts_tag}_{existing_sha}.pt")
        counter = 1
        while os.path.exists(archived_weights):
            archived_weights = os.path.join(
                archive_dir, f"{base}_{round_tag}_{ts_tag}_{existing_sha}_{counter}.pt"
            )
            counter += 1
        shutil.copy2(active_path, archived_weights)
        if os.path.exists(meta_path):
            archived_meta = archived_weights[:-3] + "_meta.json"
            shutil.copy2(meta_path, archived_meta)
        return archived_weights

    def _evaluate_existing_active(self, active_path: str, meta_path: str) -> Tuple[Optional[Tuple[float, float, float]], bool, str]:
        """
        Loads and evaluates an existing active checkpoint strictly on the holdout test set
        so promotion never trusts stale/forged metadata blindly.
        Returns (quality_key, is_valid, detail).
        """
        try:
            state_dict = torch.load(active_path, map_location=self.device, weights_only=True)
            probe = self._build_fresh_model()
            verify_state_dict_for_model(state_dict, probe)
            probe.load_state_dict(state_dict, strict=True)
            probe.eval()
        except Exception as exc:
            return None, False, f"Existing active checkpoint failed verification: {exc}"

        # Always compute real holdout metrics on the existing active weights
        orig_model = self.global_model
        try:
            self.global_model = probe
            active_metrics = self.evaluate_global_model()
        finally:
            self.global_model = orig_model

        qkey = _extract_quality_key(active_metrics)
        if qkey is None:
            return None, False, "Existing active checkpoint evaluation produced non-finite metrics."
        return qkey, True, f"Verified active metrics={active_metrics}"

    def save_global_checkpoint(
        self,
        server_round: int,
        metrics: Dict[str, float],
        filename: Optional[str] = None,
        total_rounds: Optional[int] = None,
        force: bool = False,
        provenance: Optional[Dict[str, Any]] = None,
        source_weights_path: Optional[str] = None,
    ) -> str:
        """
        Persists a versioned global model checkpoint and promotes it to the active
        filename ONLY when:
        1. Architecture and tensor values pass strict verification (no NaN/Inf).
        2. Evaluation metrics (test_mae, test_wape, test_rmse) are present and finite.
        3. Training run is complete (total_rounds is None or server_round >= total_rounds).
        4. Candidate strictly improves over the verified active checkpoint (unless force=True).

        Never deletes prior checkpoints; archives displaced active checkpoints first.
        """
        if filename is None:
            filename = f"global_fedavg_{self.model_type}.pt"

        state_dict = self.global_model.state_dict()
        arch_info = verify_state_dict_for_model(state_dict, self.global_model)

        candidate_qkey = _extract_quality_key(metrics)
        if candidate_qkey is None:
            raise ValueError(
                f"Cannot save checkpoint without finite evaluation metrics (got: {metrics})."
            )

        training_completed = total_rounds is None or int(server_round) >= int(total_rounds)
        now_utc = datetime.now(timezone.utc)
        ts_file = now_utc.strftime("%Y%m%dT%H%M%SZ")
        ts_iso = now_utc.isoformat()

        # 1. Always write versioned checkpoint first (atomic)
        versions_dir = os.path.join(self.checkpoint_dir, "versions")
        os.makedirs(versions_dir, exist_ok=True)
        base_name = os.path.splitext(filename)[0]
        tmp_version_path = os.path.join(versions_dir, f".tmp_{base_name}.pt")
        if source_weights_path is not None:
            shutil.copy2(source_weights_path, tmp_version_path)
        else:
            torch.save(state_dict, tmp_version_path)
        sha256 = compute_file_sha256(tmp_version_path)
        versioned_filename = f"{base_name}_r{int(server_round):02d}_{ts_file}_{sha256[:8]}.pt"
        versioned_path = os.path.join(versions_dir, versioned_filename)
        os.replace(tmp_version_path, versioned_path)
        versioned_meta_path = versioned_path[:-3] + "_meta.json"

        # 2. Evaluate promotion gate
        active_path = os.path.join(self.checkpoint_dir, filename)
        active_meta_path = os.path.join(self.checkpoint_dir, f"{base_name}_meta.json")

        promote = False
        reason = ""
        active_qkey = None
        if force:
            promote = True
            reason = "Explicitly forced promotion after verification."
        elif not training_completed:
            promote = False
            reason = (
                f"Incomplete training run (round {server_round}/{total_rounds}); "
                "saved versioned snapshot only without overwriting active model."
            )
        elif not os.path.exists(active_path):
            promote = True
            reason = "No existing active checkpoint; promoting verified candidate."
        else:
            active_qkey, active_valid, active_detail = self._evaluate_existing_active(
                active_path, active_meta_path
            )
            if not active_valid or active_qkey is None:
                promote = True
                reason = f"Replacing unverifiable active checkpoint ({active_detail})."
            elif candidate_qkey < active_qkey:
                promote = True
                reason = (
                    f"Candidate strictly improved holdout metrics "
                    f"(MAE {candidate_qkey[0]:.3f} < {active_qkey[0]:.3f}, "
                    f"WAPE {candidate_qkey[1]:.4f}% vs {active_qkey[1]:.4f}%, "
                    f"RMSE {candidate_qkey[2]:.3f} vs {active_qkey[2]:.3f})."
                )
            else:
                promote = False
                reason = (
                    f"Rejected promotion: candidate did not improve over active verified model "
                    f"(candidate MAE={candidate_qkey[0]:.3f}/WAPE={candidate_qkey[1]:.4f}%/RMSE={candidate_qkey[2]:.3f} "
                    f"vs active MAE={active_qkey[0]:.3f}/WAPE={active_qkey[1]:.4f}%/RMSE={active_qkey[2]:.3f})."
                )

        meta = {
            "model_type": self.model_type,
            "architecture": self.global_model.__class__.__name__,
            "input_dim": self.input_dim,
            "hidden_dim": self.hidden_dim,
            "num_layers": self.num_layers,
            "output_dim": self.output_dim,
            "parameter_count": arch_info["parameter_count"],
            "server_round": int(server_round),
            "total_rounds": int(total_rounds) if total_rounds is not None else None,
            "training_completed": training_completed,
            "metrics": metrics,
            "sha256": sha256,
            "saved_at": now_utc.strftime("%Y-%m-%d %H:%M:%S"),
            "saved_at_utc": ts_iso,
            "weights_file": filename,
            "versioned_file": versioned_filename,
            "provenance": provenance or {},
            "promoted_to_active": promote,
            "promotion_reason": reason,
        }

        _atomic_write_json(versioned_meta_path, meta)

        archived_path = None
        if promote:
            archived_path = self._archive_existing_active(active_path, active_meta_path)
            _atomic_write_bytes(active_path, lambda p: shutil.copy2(versioned_path, p))
            _atomic_write_json(active_meta_path, meta)
            print(f"\n[Checkpoint Promoted] Active model updated: {active_path}")
            print(f"[Version Archived]    Saved snapshot: {versioned_path}")
            if archived_path:
                print(f"[Previous Archived]   Preserved prior active at: {archived_path}")
        else:
            print(f"\n[Checkpoint Retained] Versioned snapshot saved: {versioned_path}")
            print(f"[Promotion Blocked]   {reason}")

        result = {
            "promoted": promote,
            "reason": reason,
            "active_path": active_path,
            "versioned_path": versioned_path,
            "archived_path": archived_path,
            "sha256": sha256,
            "metrics": metrics,
            "server_round": int(server_round),
            "saved_at_utc": ts_iso,
        }
        self.last_save_result = result
        self._append_registry(result)
        return active_path if promote else versioned_path

    def restore_verified_checkpoint(
        self,
        source_path: str,
        expected_sha256: str,
        server_round: int,
        filename: Optional[str] = None,
        provenance: Optional[Dict[str, Any]] = None,
    ) -> Dict[str, Any]:
        """
        Safely restores an existing checkpoint ONLY after verifying:
        1. File exists and SHA-256 matches expected_sha256 exactly.
        2. Architecture and weights pass strict verification (no NaN/Inf).
        3. Live holdout evaluation succeeds with finite metrics.
        Archives the displaced active checkpoint before promoting atomically.
        """
        if not os.path.exists(source_path):
            raise FileNotFoundError(f"Source checkpoint not found: {source_path}")
        actual_sha = compute_file_sha256(source_path)
        if actual_sha.lower() != expected_sha256.lower():
            raise ValueError(
                f"SHA-256 provenance mismatch for {source_path}: "
                f"expected {expected_sha256}, got {actual_sha}."
            )

        state_dict = torch.load(source_path, map_location=self.device, weights_only=True)
        verify_state_dict_for_model(state_dict, self.global_model)
        self.global_model.load_state_dict(state_dict, strict=True)
        self.global_model.eval()

        live_metrics = self.evaluate_global_model()
        prov = dict(provenance or {})
        prov["restored_from"] = os.path.abspath(source_path)
        prov["verified_sha256"] = actual_sha
        prov["verified_live_evaluation"] = True

        self.save_global_checkpoint(
            server_round=server_round,
            metrics=live_metrics,
            filename=filename,
            total_rounds=server_round,
            force=False,
            provenance=prov,
            source_weights_path=source_path,
        )
        return self.last_save_result


class SecureAggFlowerServer(FlowerServer):
    """
    Flower Server subclass executing Bonawitz et al. (2017) 4-phase Secure Aggregation
    inside each logical federated training round over real Flower gRPC fit() RPCs.

    The server routes AES-256-GCM ciphertexts and receives ONLY Z_{2^64}-masked uint64
    arrays during Phase 3 (`mask`), then cancels surviving self-masks and dropped-client
    pairwise masks during Phase 4 (`unmask`) without ever seeing an individual client's
    raw model weights.
    """

    def __init__(
        self,
        *,
        client_manager,
        strategy: WeightedFedAvg,
        secagg_threshold: int,
        identity_pubkeys: Optional[Dict[str, str]] = None,
    ):
        super().__init__(client_manager=client_manager, strategy=strategy)
        self.secagg_threshold = int(secagg_threshold)
        self.identity_pubkeys = identity_pubkeys
        self.empty_params = ndarrays_to_parameters([])

    def _base_config(self, server_round: int, phase: str) -> Dict[str, Any]:
        cfg = (
            dict(self.strategy.on_fit_config_fn(server_round))
            if self.strategy.on_fit_config_fn is not None
            else {"server_round": int(server_round)}
        )
        cfg["server_round"] = int(server_round)
        cfg["secagg_round_id"] = int(server_round)
        cfg["secagg_threshold"] = int(self.secagg_threshold)
        cfg["secagg_phase"] = phase
        return cfg

    def fit_round(self, server_round: int, timeout: Optional[float]):
        strategy: WeightedFedAvg = self.strategy
        base_instructions = strategy.configure_fit(
            server_round=server_round,
            parameters=self.parameters,
            client_manager=self._client_manager,
        )
        if not base_instructions:
            return None

        proxies = [cp for cp, _ in base_instructions]
        total_failures = 0
        secagg_round = SecAggServerRound(
            round_id=server_round,
            threshold=self.secagg_threshold,
            reference_shapes=strategy._reference_shapes,
            identity_pubkeys=self.identity_pubkeys,
        )

        # Keep track of active Flower proxy per logical client_id
        proxy_by_cid: Dict[str, Any] = {}
        client_telemetry: Dict[str, Dict[str, Any]] = {}
        round_started = time.time()
        try:
            # --- Phase 1: advertise (ephemeral X25519 public keys) ---
            adv_cfg = self._base_config(server_round, "advertise")
            adv_ins = [(cp, FitIns(self.empty_params, adv_cfg)) for cp in proxies]
            adv_res, adv_fail = fit_clients(adv_ins, max_workers=self.max_workers, timeout=timeout, group_id=server_round)
            total_failures += len(adv_fail)
            ads: Dict[str, Dict[str, str]] = {}
            for cp, fit_res in adv_res:
                m = fit_res.metrics or {}
                cid = str(m.get("client_id", ""))
                raw_payload = m.get("secagg_payload")
                if cid and raw_payload:
                    try:
                        ads[cid] = json.loads(str(raw_payload))
                        proxy_by_cid[cid] = cp
                    except Exception:
                        secagg_round.rejected_updates.append(f"{cid}: malformed advertise payload")
            directory = secagg_round.record_advertisements(ads)

            # --- Phase 2: share (AES-256-GCM encrypted Shamir share envelopes) ---
            share_cfg = self._base_config(server_round, "share")
            share_cfg["secagg_directory"] = json.dumps(directory)
            share_ins = [(proxy_by_cid[cid], FitIns(self.empty_params, share_cfg)) for cid in sorted(directory.keys())]
            share_res, share_fail = fit_clients(share_ins, max_workers=self.max_workers, timeout=timeout, group_id=server_round)
            total_failures += len(share_fail)
            envelopes_by_sender: Dict[str, Dict[str, Dict[str, str]]] = {}
            for _cp, fit_res in share_res:
                m = fit_res.metrics or {}
                cid = str(m.get("client_id", ""))
                raw_payload = m.get("secagg_payload")
                if cid in directory and raw_payload:
                    try:
                        envelopes_by_sender[cid] = json.loads(str(raw_payload))
                    except Exception:
                        secagg_round.rejected_updates.append(f"{cid}: malformed share envelope payload")
            u2_ids = secagg_round.record_share_envelopes(envelopes_by_sender)

            # --- Phase 3: mask (local training + uint64 Z_{2^64}-masked updates) ---
            mask_ins = []
            for cid in u2_ids:
                m_cfg = self._base_config(server_round, "mask")
                m_cfg["secagg_u2"] = json.dumps(u2_ids)
                m_cfg["secagg_inbox"] = json.dumps(secagg_round.inboxes.get(cid, {}))
                mask_ins.append((proxy_by_cid[cid], FitIns(self.parameters, m_cfg)))
            mask_res, mask_fail = fit_clients(mask_ins, max_workers=self.max_workers, timeout=timeout, group_id=server_round)
            total_failures += len(mask_fail)

            round_bytes = 0
            for _cp, fit_res in mask_res:
                m = fit_res.metrics or {}
                cid = str(m.get("client_id", ""))
                try:
                    tensors = parameters_to_ndarrays(fit_res.parameters)
                except Exception as exc:
                    secagg_round.rejected_updates.append(f"{cid}: failed deserializing masked payload ({exc})")
                    continue
                ok, _reason = secagg_round.validate_and_record_masked(
                    client_id=cid,
                    masked_tensors=tensors,
                    num_examples=fit_res.num_examples,
                    train_loss=m.get("train_loss", -1.0),
                    declared_sha256=m.get("secagg_payload_sha256"),
                )
                if ok:
                    round_bytes += int(m.get("bytes_sent", 0)) + int(m.get("bytes_received", 0))
                    client_telemetry[cid] = {
                        "bank_name": str(m.get("bank_name", "")),
                        "num_examples": int(fit_res.num_examples or 0),
                        "train_loss": float(m["train_loss"]) if m.get("train_loss") is not None else None,
                        "fit_duration_seconds": float(m.get("fit_duration_seconds", 0.0)),
                        "bytes_sent": int(m.get("bytes_sent", 0)),
                        "bytes_received": int(m.get("bytes_received", 0)),
                        "secagg_payload_sha256": str(m.get("secagg_payload_sha256", "")),
                    }
            u3_ids, dropped_ids = secagg_round.finalize_u3()

            # --- Phase 4: unmask (selective Shamir share disclosure) ---
            unmask_cfg = self._base_config(server_round, "unmask")
            unmask_cfg["secagg_u3"] = json.dumps(u3_ids)
            unmask_ins = [(proxy_by_cid[cid], FitIns(self.empty_params, unmask_cfg)) for cid in u3_ids]
            unmask_res, unmask_fail = fit_clients(unmask_ins, max_workers=self.max_workers, timeout=timeout, group_id=server_round)
            total_failures += len(unmask_fail)
            unmask_by_client: Dict[str, Dict[str, Any]] = {}
            for _cp, fit_res in unmask_res:
                m = fit_res.metrics or {}
                cid = str(m.get("client_id", ""))
                raw_payload = m.get("secagg_payload")
                if cid in u3_ids and raw_payload:
                    try:
                        unmask_by_client[cid] = json.loads(str(raw_payload))
                    except Exception:
                        secagg_round.rejected_updates.append(f"{cid}: malformed unmask shares")

            agg_float, secagg_summary = secagg_round.aggregate_with_unmask_shares(unmask_by_client)
            secagg_summary["fit_failures"] = int(total_failures)
            round_duration = round(time.time() - round_started, 3)
            agg_params, metrics = strategy.record_secagg_round(
                server_round=server_round,
                agg_float=agg_float,
                secagg_summary=secagg_summary,
                round_bytes=round_bytes,
                fit_failures=total_failures,
                round_duration_sec=round_duration,
                client_telemetry=client_telemetry,
            )
            return agg_params, metrics, (mask_res, mask_fail)

        except Exception as exc:
            err_text = str(exc)
            fail_status = "QUORUM_NOT_MET" if "QUORUM_NOT_MET" in err_text else "FAILED"
            fail_summary = {
                "protocol": SECAGG_PROTOCOL_NAME,
                "round_id": int(server_round),
                "threshold": self.secagg_threshold,
                "u1_advertised": len(secagg_round.u1_directory),
                "u2_shared": len(secagg_round.u2_ids),
                "u3_masked": len(secagg_round.masked_submissions),
                "u4_unmasked": 0,
                "participating_clients": sorted(secagg_round.masked_submissions.keys()),
                "dropped_clients": secagg_round.dropped_clients,
                "rejected_updates": len(secagg_round.rejected_updates),
                "fit_failures": int(total_failures),
                "status": fail_status,
                "reason": err_text,
            }
            agg_params, metrics = strategy.record_secagg_round(
                server_round=server_round,
                agg_float=None,
                secagg_summary=fail_summary,
                round_bytes=0,
                fit_failures=total_failures,
                round_duration_sec=round(time.time() - round_started, 3),
                client_telemetry=client_telemetry,
            )
            return agg_params, metrics, ([], [])
        finally:
            secagg_round.clear_ephemeral_state()


def start_flower_grpc_server(
    server_address: str = "0.0.0.0:8080",
    num_rounds: int = 10,
    model_type: str = "lstm",
    min_clients: int = 3,
    min_available_clients: Optional[int] = None,
    local_epochs: int = 1,
    lr: float = 1e-3,
    seed: Optional[int] = 42,
    round_timeout: Optional[float] = 120.0,
    checkpoint_dir: Optional[str] = None,
    output_dir: Optional[str] = None,
    checkpoint_filename: Optional[str] = None,
    test_data_path: Optional[str] = None,
    metadata_path: Optional[str] = None,
    save_checkpoint: bool = True,
    secure_agg: bool = False,
    secagg_threshold: Optional[int] = None,
    tls_ca_cert: Optional[str] = None,
    tls_server_cert: Optional[str] = None,
    tls_server_key: Optional[str] = None,
    experiment_name: Optional[str] = None,
    resume_from: Optional[str] = None,
    persist_db: bool = False,
    proximal_mu: float = 0.0,
    rare_group_weight: float = 1.0,
    identity_registry_path: Optional[str] = None,
) -> Dict[str, Any]:
    """
    Starts standard Flower gRPC server for multi-process / multi-machine deployment.
    - Evaluates the global model centrally at round 0 and after every round via evaluate_fn.
    - Validates updates, handles failed/dropped clients down to min_clients quorum,
      and applies round_timeout so hung clients cannot stall indefinitely.
    - Persists a versioned checkpoint and run history JSON safely through the promotion gate
      (incomplete runs NEVER overwrite verified active checkpoints).
    """
    if seed is not None:
        import random
        random.seed(seed)
        np.random.seed(seed)
        torch.manual_seed(seed)
        if torch.cuda.is_available():
            torch.cuda.manual_seed_all(seed)

    resolved_ckpt_dir = checkpoint_dir or os.path.join(PROJECT_ROOT, "federated", "checkpoints")
    resolved_output_dir = output_dir or os.path.join(PROJECT_ROOT, "federated", "simulation")
    resolved_test_path = test_data_path or os.path.join(PROJECT_ROOT, "ml", "data", "processed", "test.csv")
    resolved_meta_path = metadata_path or os.path.join(PROJECT_ROOT, "ml", "data", "processed", "metadata.json")
    os.makedirs(resolved_output_dir, exist_ok=True)

    avail_clients = int(min_available_clients) if min_available_clients is not None else int(min_clients)
    coordinator = FederatedServerCoordinator(
        model_type=model_type,
        num_rounds=num_rounds,
        checkpoint_dir=resolved_ckpt_dir,
        test_data_path=resolved_test_path,
        metadata_path=resolved_meta_path,
    )
    resumed_from_sha256 = None
    if resume_from:
        if not os.path.exists(resume_from):
            raise FileNotFoundError(f"Resume checkpoint not found: {resume_from}")
        state_dict = torch.load(resume_from, map_location="cpu", weights_only=True)
        verify_state_dict_for_model(state_dict, coordinator.global_model)
        coordinator.global_model.load_state_dict(state_dict, strict=True)
        resumed_from_sha256 = compute_file_sha256(resume_from)
        print(f"[Resume] Loaded verified checkpoint {resume_from} (sha256={resumed_from_sha256[:12]}...)")

    initial_parameters = coordinator.get_initial_parameters()
    exp_name = experiment_name or (
        f"fl-grpc-{model_type}-{'secagg' if secure_agg else 'fedavg'}-"
        f"{datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ')}"
    )
    global_test_history: List[Dict[str, Any]] = []

    def _server_evaluate_fn(server_round: int, parameters: List[np.ndarray], _config: Dict[str, Any]):
        coordinator.set_global_weights_from_ndarrays(parameters)
        ev = coordinator.evaluate_global_model()
        global_test_history.append({"round": int(server_round), **ev})
        print(
            f"[Server Eval | Round {server_round:02d}] "
            f"Test Loss={ev['test_loss']:.5f} | MAE={ev['test_mae']:.3f} | "
            f"RMSE={ev['test_rmse']:.3f} | WAPE={ev['test_wape']:.2f}% | R2={ev['test_r2']}"
        )
        return float(ev["test_loss"]), ev

    effective_threshold = int(secagg_threshold) if secagg_threshold is not None else max(2, int(min_clients))
    if secure_agg and effective_threshold < 2:
        raise ValueError(f"secagg_threshold must be >= 2 (got {effective_threshold}).")

    strategy = WeightedFedAvg(
        fraction_fit=1.0,
        fraction_evaluate=1.0,
        min_fit_clients=min_clients,
        min_evaluate_clients=min_clients,
        min_available_clients=avail_clients,
        accept_failures=True,
        evaluate_fn=_server_evaluate_fn,
        initial_parameters=initial_parameters,
        local_epochs=local_epochs,
        client_lr=lr,
        seed=seed,
        secure_agg=secure_agg,
        secagg_threshold=effective_threshold,
        proximal_mu=proximal_mu,
        rare_group_weight=rare_group_weight,
    )

    certificates = None
    if tls_ca_cert and tls_server_cert and tls_server_key:
        with open(tls_ca_cert, "rb") as f:
            ca_bytes = f.read()
        with open(tls_server_cert, "rb") as f:
            cert_bytes = f.read()
        with open(tls_server_key, "rb") as f:
            key_bytes = f.read()
        certificates = (ca_bytes, cert_bytes, key_bytes)
        print(
            f"Starting Flower gRPC Server with TLS on {server_address} "
            f"({num_rounds} rounds, min_fit={min_clients}, min_avail={avail_clients}, seed={seed})..."
        )
    else:
        print(
            f"Starting Flower gRPC Server (INSECURE/LOCAL DEV) on {server_address} "
            f"({num_rounds} rounds, min_fit={min_clients}, min_avail={avail_clients}, seed={seed})..."
        )

    started_at = time.time()
    identity_pubkeys = None
    if identity_registry_path:
        from federated.security.identity import load_authorized_identity_pubkeys
        identity_pubkeys = load_authorized_identity_pubkeys(
            identity_registry_path, experiment_name=exp_name
        )
        print(
            f"  [Identity Auth ENABLED] Authorized active banks: {sorted(identity_pubkeys.keys())}"
        )

    fl_server = None
    if secure_agg:
        print(
            f"  [SecAgg ENABLED] Protocol={SECAGG_PROTOCOL_NAME}, "
            f"quorum_threshold={effective_threshold}, min_available={avail_clients}"
        )
        fl_server = SecureAggFlowerServer(
            client_manager=SimpleClientManager(),
            strategy=strategy,
            secagg_threshold=effective_threshold,
            identity_pubkeys=identity_pubkeys,
        )
    fl.server.start_server(
        server_address=server_address,
        server=fl_server,
        config=ServerConfig(num_rounds=num_rounds, round_timeout=round_timeout),
        strategy=strategy if fl_server is None else None,
        certificates=certificates,
    )
    duration_sec = round(time.time() - started_at, 2)

    completed_rounds = len(strategy.history["rounds"])
    selected_round = 0
    selected_params = None
    if strategy.best_parameters is not None and strategy.best_round is not None:
        selected_round = strategy.best_round
        selected_params = strategy.best_parameters
    elif strategy.latest_parameters is not None and completed_rounds > 0:
        selected_round = strategy.history["rounds"][-1]
        selected_params = strategy.latest_parameters

    final_metrics = None
    save_result = None
    if completed_rounds > 0 and selected_params is not None:
        coordinator.set_global_weights_from_ndarrays(selected_params)
        final_metrics = coordinator.evaluate_global_model()
        if save_checkpoint:
            # For incomplete runs pass completed_rounds so promotion gate strictly blocks overwriting active model!
            effective_round = selected_round if completed_rounds >= num_rounds else completed_rounds
            coordinator.save_global_checkpoint(
                server_round=effective_round,
                metrics=final_metrics,
                filename=checkpoint_filename,
                total_rounds=num_rounds,
                provenance={
                    "execution_mode": "FLOWER_GRPC_MULTI_PROCESS",
                    "server_address": server_address,
                    "num_rounds_configured": int(num_rounds),
                    "completed_rounds": int(completed_rounds),
                    "selected_round": int(selected_round),
                    "selected_criterion": "lowest_fed_val_mae" if strategy.best_parameters is not None else "latest_round",
                    "min_fit_clients": int(min_clients),
                    "min_available_clients": int(avail_clients),
                    "local_epochs": int(local_epochs),
                    "lr": float(lr),
                    "seed": seed,
                    "tls_enabled": certificates is not None,
                    "secure_aggregation_enabled": bool(secure_agg),
                    "secagg_protocol": SECAGG_PROTOCOL_NAME if secure_agg else None,
                    "secagg_threshold": effective_threshold if secure_agg else None,
                    "total_fit_failures": int(strategy.total_fit_failures),
                    "total_eval_failures": int(strategy.total_eval_failures),
                    "total_rejected_updates": int(strategy.total_rejected_updates),
                },
            )
            save_result = coordinator.last_save_result
    else:
        print("[Server] No training rounds completed; no checkpoint saved.")

    secagg_meta = {
        "enabled": bool(secure_agg),
        "protocol": SECAGG_PROTOCOL_NAME if secure_agg else None,
        "status": (
            "ACTIVE"
            if (secure_agg and strategy.secagg_successful_rounds > 0 and strategy.secagg_failed_rounds == 0)
            else ("DEGRADED" if (secure_agg and strategy.secagg_successful_rounds > 0)
                  else ("FAILED" if secure_agg else "DISABLED"))
        ),
        "quorum_threshold": effective_threshold if secure_agg else None,
        "successful_rounds": int(strategy.secagg_successful_rounds),
        "failed_rounds": int(strategy.secagg_failed_rounds),
        "rounds": strategy.history.get("secagg_rounds", []),
    }

    raw_dataset_bytes = 0
    part_meta_path = os.path.join(PROJECT_ROOT, "ml", "data", "federated_clients", "partition_metadata.json")
    if os.path.exists(part_meta_path):
        try:
            with open(part_meta_path, "r", encoding="utf-8") as f:
                pm = json.load(f)
            for info in pm.values():
                tr = info.get("splits", {}).get("train", {}) if isinstance(info, dict) else {}
                raw_dataset_bytes += int(tr.get("file_size_bytes", 0) or 0)
        except Exception:
            raw_dataset_bytes = 0

    ckpt_sha = (save_result or {}).get("version_sha256") or (save_result or {}).get("sha256") or ""
    model_version_tag = (
        f"fl_{model_type}_r{completed_rounds}_{ckpt_sha[:8]}"
        if ckpt_sha
        else f"fl_{model_type}_r{completed_rounds}"
    )
    pre_agg_metrics = global_test_history[0] if global_test_history and int(global_test_history[0].get("round", -1)) == 0 else None

    summary = {
        "experiment_name": exp_name,
        "execution_mode": "FLOWER_GRPC_MULTI_PROCESS",
        "server_address": server_address,
        "model_type": model_type,
        "model_version_tag": model_version_tag,
        "checkpoint_sha256": ckpt_sha,
        "resumed_from": resume_from,
        "resumed_from_sha256": resumed_from_sha256,
        "num_rounds_configured": int(num_rounds),
        "completed_rounds": int(completed_rounds),
        "selected_round": int(selected_round),
        "min_fit_clients": int(min_clients),
        "min_available_clients": int(avail_clients),
        "local_epochs": int(local_epochs),
        "lr": float(lr),
        "seed": seed,
        "tls_enabled": certificates is not None,
        "secure_aggregation": secagg_meta,
        "duration_seconds": duration_sec,
        "raw_dataset_bytes": int(raw_dataset_bytes),
        "total_communication_bytes": int(strategy.total_communication_bytes),
        "total_communication_mb": round(strategy.total_communication_bytes / (1024 * 1024), 4),
        "total_fit_failures": int(strategy.total_fit_failures),
        "total_eval_failures": int(strategy.total_eval_failures),
        "total_rejected_updates": int(strategy.total_rejected_updates),
        "pre_agg_metrics": pre_agg_metrics,
        "final_metrics": final_metrics,
        "global_test_history": global_test_history,
        "strategy_history": strategy.history,
        "checkpoint_save_result": save_result,
    }

    history_path = os.path.join(resolved_output_dir, f"grpc_{model_type}_history.json")
    _atomic_write_json(history_path, summary)
    print(f"[History Saved] gRPC FL run log saved to: {history_path}")

    if persist_db:
        try:
            backend_dir = os.path.join(PROJECT_ROOT, "backend")
            if backend_dir not in sys.path:
                sys.path.insert(0, backend_dir)
            os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings")
            import django
            if not django.conf.settings.configured or not django.apps.apps.ready:
                django.setup()
            from analytics.fl_services import FederatedExperimentPersistenceService
            persisted = FederatedExperimentPersistenceService.persist_run_summary(summary)
            summary["persisted_experiment_id"] = str(persisted.id)
            print(f"[PostgreSQL Saved] Persisted FederatedExperimentRun '{persisted.experiment_name}' (id={persisted.id})")
        except Exception as exc:
            print(f"[PostgreSQL WARNING] Failed to persist FL run summary: {exc}")
    return summary


if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser(description="Flower Server for Federated Smart Blood Bank")
    parser.add_argument("--address", type=str, default="0.0.0.0:8080", help="Server listen address")
    parser.add_argument("--rounds", type=int, default=10, help="Number of federated training rounds")
    parser.add_argument("--model", type=str, default="lstm", choices=["lstm", "gru"], help="Model architecture")
    parser.add_argument("--clients", type=int, default=3, help="Minimum fit/eval clients quorum")
    parser.add_argument("--min-available-clients", type=int, default=None, help="Minimum connected clients before round starts")
    parser.add_argument("--local-epochs", type=int, default=1, help="Local training epochs per round")
    parser.add_argument("--lr", type=float, default=1e-3, help="Client learning rate")
    parser.add_argument("--seed", type=int, default=42, help="Reproducibility seed")
    parser.add_argument("--round-timeout", type=float, default=120.0, help="Seconds before stalling client times out")
    parser.add_argument("--checkpoint-dir", type=str, default=None, help="Override checkpoint directory")
    parser.add_argument("--output-dir", type=str, default=None, help="Override history JSON directory")
    parser.add_argument("--checkpoint-file", type=str, default=None, help="Override active checkpoint filename")
    parser.add_argument("--secure-agg", action="store_true", help="Enable Bonawitz (2017) Secure Aggregation")
    parser.add_argument("--secagg-threshold", type=int, default=None, help="Shamir quorum threshold t (defaults to min clients)")
    parser.add_argument("--tls-ca", type=str, default=os.getenv("FL_TLS_CA_CERT"), help="Path to CA cert PEM")
    parser.add_argument("--tls-cert", type=str, default=os.getenv("FL_TLS_SERVER_CERT"), help="Path to server cert PEM")
    parser.add_argument("--tls-key", type=str, default=os.getenv("FL_TLS_SERVER_KEY"), help="Path to server private key PEM")
    parser.add_argument("--experiment-name", type=str, default=None, help="Explicit experiment identifier")
    parser.add_argument("--resume-from", type=str, default=None, help="Resume global model from a verified .pt checkpoint")
    parser.add_argument("--persist-db", action="store_true", help="Persist experiment, round, and client history into PostgreSQL")
    parser.add_argument("--proximal-mu", type=float, default=0.0, help="FedProx proximal coefficient (0 = standard WeightedFedAvg)")
    parser.add_argument("--rare-group-weight", type=float, default=1.0, help="Rare Rh-negative blood-group loss boost (A-, B-, AB-, O-)")
    parser.add_argument("--identity-registry", type=str, default=os.getenv("FL_IDENTITY_REGISTRY"), help="Path to public Ed25519 authorized identity registry JSON")
    args = parser.parse_args()

    start_flower_grpc_server(
        server_address=args.address,
        num_rounds=args.rounds,
        model_type=args.model,
        min_clients=args.clients,
        min_available_clients=args.min_available_clients,
        local_epochs=args.local_epochs,
        lr=args.lr,
        seed=args.seed,
        round_timeout=args.round_timeout,
        checkpoint_dir=args.checkpoint_dir,
        output_dir=args.output_dir,
        checkpoint_filename=args.checkpoint_file,
        secure_agg=args.secure_agg,
        secagg_threshold=args.secagg_threshold,
        tls_ca_cert=args.tls_ca,
        tls_server_cert=args.tls_cert,
        tls_server_key=args.tls_key,
        experiment_name=args.experiment_name,
        resume_from=args.resume_from,
        persist_db=args.persist_db,
        proximal_mu=args.proximal_mu,
        rare_group_weight=args.rare_group_weight,
        identity_registry_path=args.identity_registry,
    )
