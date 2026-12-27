"""
Comprehensive Audit & Integration Tests for Flower Federated Learning Pipeline.

Covers:
1. WeightedFedAvg update validation, poisoned-update rejection, exact FedAvg math,
   quorum enforcement, failure tracking, and best-round parameter tracking.
2. BloodBankFlowerClient parameter validation, deterministic reproducibility,
   local training parameter delta verification, and payload metadata.
3. Checkpoint persistence safety: incomplete-run protection, versioned snapshots,
   atomic restore with SHA-256 verification, and tamper rejection.
4. Real multi-process Flower gRPC server + 3 independent OS client subprocesses
   exchanging genuine LSTM weights across loopback TCP sockets.
5. Real multi-process Flower gRPC resilience when 1 of 3 clients fails mid-training
   (quorum=2 satisfied, failure recorded, remaining rounds complete cleanly).

All server/checkpoint tests write exclusively to temporary directories so the
verified active checkpoint `federated/checkpoints/global_fedavg_lstm.pt` is never modified.
"""

import json
import math
import os
import re
import shutil
import socket
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path

import numpy as np
import torch

from flwr.common import (
    Code,
    EvaluateRes,
    FitRes,
    Status,
    ndarrays_to_parameters,
    parameters_to_ndarrays,
)

from federated.clients.blood_bank_client import create_client
from federated.server.server import (
    FederatedServerCoordinator,
    compute_file_sha256,
    start_flower_grpc_server,
)
from federated.strategy.weighted_fedavg import WeightedFedAvg
from ml.models.lstm import DemandLSTM

REPO_ROOT = Path(__file__).resolve().parents[1]
SERVER_RUNNER = REPO_ROOT / "federated" / "server" / "server.py"
CLIENT_RUNNER = REPO_ROOT / "federated" / "clients" / "client_runner.py"
LIVE_CKPT = REPO_ROOT / "federated" / "checkpoints" / "global_fedavg_lstm.pt"
LIVE_CKPT_SHA256 = "92bd58d7e95dfd119a63c1a3ad0eda73543799c32541a8b4b06dcae630d18860"


def _find_free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(("127.0.0.1", 0))
        return int(s.getsockname()[1])


def _wait_for_port(port: int, timeout: float = 20.0) -> None:
    deadline = time.time() + timeout
    while time.time() < deadline:
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
            s.settimeout(0.5)
            if s.connect_ex(("127.0.0.1", port)) == 0:
                return
        time.sleep(0.15)
    raise TimeoutError(f"Flower gRPC server did not open port {port} within {timeout}s.")


def _make_fit_res(arrays, num_examples, client_id, train_loss=0.25):
    return (
        None,
        FitRes(
            status=Status(Code.OK, "Success"),
            parameters=ndarrays_to_parameters(arrays),
            num_examples=num_examples,
            metrics={
                "client_id": client_id,
                "train_loss": train_loss,
                "bytes_sent": sum(a.nbytes for a in arrays),
                "bytes_received": sum(a.nbytes for a in arrays),
            },
        ),
    )


def _make_eval_res(loss, num_examples, client_id, mae, rmse=2.0, wape=15.0):
    return (
        None,
        EvaluateRes(
            status=Status(Code.OK, "Success"),
            loss=loss,
            num_examples=num_examples,
            metrics={
                "client_id": client_id,
                "mae": mae,
                "rmse": rmse,
                "wape": wape,
            },
        ),
    )


class FlowerStrategyAuditTests(unittest.TestCase):
    def test_rejects_poisoned_and_invalid_updates_preserves_exact_fedavg(self):
        init = [np.zeros((2, 2), dtype=np.float32)]
        strategy = WeightedFedAvg(
            min_fit_clients=2,
            min_evaluate_clients=2,
            min_available_clients=2,
            initial_parameters=ndarrays_to_parameters(init),
        )

        # Valid heterogeneous clients: (100 * 2.0 + 300 * 6.0) / 400 = 5.0
        good_1 = _make_fit_res([np.full((2, 2), 2.0, dtype=np.float32)], 100, "good-1", train_loss=0.4)
        good_2 = _make_fit_res([np.full((2, 2), 6.0, dtype=np.float32)], 300, "good-2", train_loss=0.2)

        # Invalid/poisoned updates that must ALL be rejected
        bad_nan = _make_fit_res([np.array([[1.0, np.nan], [0.0, 0.0]], dtype=np.float32)], 500, "bad-nan")
        bad_inf = _make_fit_res([np.array([[1.0, np.inf], [0.0, 0.0]], dtype=np.float32)], 500, "bad-inf")
        bad_shape = _make_fit_res([np.ones((3, 3), dtype=np.float32)], 500, "bad-shape")
        bad_dtype = _make_fit_res([np.ones((2, 2), dtype=np.int32)], 500, "bad-dtype")
        bad_zero_n = _make_fit_res([np.full((2, 2), 999.0, dtype=np.float32)], 0, "bad-zero-n")
        bad_neg_loss = _make_fit_res([np.full((2, 2), 999.0, dtype=np.float32)], 500, "bad-neg-loss", train_loss=-0.5)
        bad_nan_loss = _make_fit_res([np.full((2, 2), 999.0, dtype=np.float32)], 500, "bad-nan-loss", train_loss=float("nan"))

        agg_params, metrics = strategy.aggregate_fit(
            server_round=1,
            results=[good_1, good_2, bad_nan, bad_inf, bad_shape, bad_dtype, bad_zero_n, bad_neg_loss, bad_nan_loss],
            failures=[RuntimeError("Simulated dropped client")],
        )

        self.assertIsNotNone(agg_params)
        agg = parameters_to_ndarrays(agg_params)
        np.testing.assert_allclose(agg[0], np.full((2, 2), 5.0, dtype=np.float32), atol=1e-6)
        self.assertAlmostEqual(metrics["train_loss"], 0.25, places=5)
        self.assertEqual(metrics["participating_clients"], 2)
        self.assertEqual(metrics["rejected_updates"], 7)
        self.assertEqual(metrics["fit_failures"], 1)
        self.assertEqual(strategy.total_rejected_updates, 7)
        self.assertEqual(strategy.total_fit_failures, 1)
        # Delta from all-zeros (2x2) to all-5.0 (2x2) = sqrt(4 * 25) = 10.0
        self.assertAlmostEqual(metrics["global_delta_l2"], 10.0, places=4)
        self.assertIn("good-1", strategy.history["client_deltas_l2"])
        self.assertIn("good-2", strategy.history["client_deltas_l2"])
        self.assertNotIn("bad-nan", strategy.history["client_deltas_l2"])

    def test_quorum_not_met_skips_aggregation(self):
        init = [np.full((2,), 3.0, dtype=np.float32)]
        strategy = WeightedFedAvg(
            min_fit_clients=2,
            min_evaluate_clients=2,
            min_available_clients=2,
            initial_parameters=ndarrays_to_parameters(init),
        )
        good_1 = _make_fit_res([np.full((2,), 9.0, dtype=np.float32)], 100, "good-1")
        bad_nan = _make_fit_res([np.array([np.nan, 0.0], dtype=np.float32)], 100, "bad-nan")

        agg_params, metrics = strategy.aggregate_fit(server_round=1, results=[good_1, bad_nan], failures=[])
        self.assertIsNone(agg_params)
        self.assertEqual(metrics["status"], "quorum_not_met")
        self.assertEqual(metrics["valid_clients"], 1)
        # Latest parameters must remain unchanged at initial value 3.0
        np.testing.assert_allclose(strategy.latest_parameters[0], init[0], atol=1e-6)

    def test_tracks_best_round_parameters_and_ignores_invalid_evals(self):
        init = [np.zeros((2,), dtype=np.float32)]
        strategy = WeightedFedAvg(
            min_fit_clients=2,
            min_evaluate_clients=2,
            min_available_clients=2,
            initial_parameters=ndarrays_to_parameters(init),
        )

        # Round 1: weights -> 1.0, MAE = 2.5
        strategy.aggregate_fit(
            1,
            [_make_fit_res([np.full((2,), 1.0, np.float32)], 10, "c1"), _make_fit_res([np.full((2,), 1.0, np.float32)], 10, "c2")],
            [],
        )
        loss1, _ = strategy.aggregate_evaluate(
            1,
            [
                _make_eval_res(0.5, 10, "c1", mae=2.5),
                _make_eval_res(0.5, 10, "c2", mae=2.5),
                _make_eval_res(float("nan"), 10, "bad", mae=0.01),
            ],
            [RuntimeError("eval drop")],
        )
        self.assertIsNotNone(loss1)
        self.assertEqual(strategy.best_round, 1)
        self.assertEqual(strategy.total_eval_failures, 1)

        # Round 2: weights -> 2.0, MAE = 1.6 (BEST)
        strategy.aggregate_fit(
            2,
            [_make_fit_res([np.full((2,), 2.0, np.float32)], 10, "c1"), _make_fit_res([np.full((2,), 2.0, np.float32)], 10, "c2")],
            [],
        )
        strategy.aggregate_evaluate(
            2,
            [_make_eval_res(0.3, 10, "c1", mae=1.6), _make_eval_res(0.3, 10, "c2", mae=1.6)],
            [],
        )
        self.assertEqual(strategy.best_round, 2)

        # Round 3: weights -> 3.0, MAE = 2.2 (WORSE -> best remains round 2!)
        strategy.aggregate_fit(
            3,
            [_make_fit_res([np.full((2,), 3.0, np.float32)], 10, "c1"), _make_fit_res([np.full((2,), 3.0, np.float32)], 10, "c2")],
            [],
        )
        strategy.aggregate_evaluate(
            3,
            [_make_eval_res(0.45, 10, "c1", mae=2.2), _make_eval_res(0.45, 10, "c2", mae=2.2)],
            [],
        )
        self.assertEqual(strategy.best_round, 2)
        np.testing.assert_allclose(strategy.best_parameters[0], np.full((2,), 2.0, np.float32), atol=1e-6)


class FlowerClientAuditTests(unittest.TestCase):
    def test_set_parameters_rejects_corrupt_payloads(self):
        client = create_client("BB-METRO-01", model_type="lstm", seed=42)
        valid = client.get_parameters()

        # Wrong tensor count
        with self.assertRaises(ValueError):
            client.set_parameters(valid[:-1])

        # Wrong shape
        bad_shape = [p.copy() for p in valid]
        bad_shape[0] = np.zeros((1, 1), dtype=np.float32)
        with self.assertRaises(ValueError):
            client.set_parameters(bad_shape)

        # Non-finite NaN
        bad_nan = [p.copy() for p in valid]
        bad_nan[0][0, 0] = np.nan
        with self.assertRaises(ValueError):
            client.set_parameters(bad_nan)

    def test_local_fit_updates_weights_and_is_reproducible_with_seed(self):
        c1 = create_client("BB-METRO-01", model_type="lstm", local_epochs=1, seed=123, max_batches=2)
        c2 = create_client("BB-METRO-01", model_type="lstm", local_epochs=1, seed=123, max_batches=2)

        init_1 = c1.get_parameters()
        init_2 = c2.get_parameters()
        for a, b in zip(init_1, init_2):
            np.testing.assert_allclose(a, b, atol=0.0)

        cfg = {"server_round": 1, "local_epochs": 1, "lr": 1e-3, "seed": 123, "max_batches": 2}
        out_1, n1, m1 = c1.fit(init_1, cfg)
        out_2, n2, m2 = c2.fit(init_2, cfg)

        self.assertEqual(n1, n2)
        self.assertGreater(n1, 0)
        self.assertGreater(m1["param_delta_l2"], 0.0)
        self.assertEqual(m1["payload_sha256"], m2["payload_sha256"])
        self.assertEqual(m1["pid"], os.getpid())
        self.assertEqual(m1["server_round"], 1)
        self.assertGreater(m1["bytes_sent"], 0)
        self.assertGreater(m1["bytes_received"], 0)
        for a, b in zip(out_1, out_2):
            np.testing.assert_allclose(a, b, atol=1e-6)


class FlowerCheckpointSafetyTests(unittest.TestCase):
    def test_incomplete_run_does_not_overwrite_and_restore_verifies_sha256(self):
        self.assertTrue(LIVE_CKPT.exists(), f"Missing baseline checkpoint {LIVE_CKPT}")
        with tempfile.TemporaryDirectory() as tmpdir:
            coord = FederatedServerCoordinator(
                model_type="lstm",
                num_rounds=3,
                checkpoint_dir=tmpdir,
                test_data_path=str(REPO_ROOT / "ml" / "data" / "processed" / "test.csv"),
                metadata_path=str(REPO_ROOT / "ml" / "data" / "processed" / "metadata.json"),
            )

            # Seed temp active checkpoint with verified baseline weights
            active_name = "global_fedavg_lstm.pt"
            restore_res = coord.restore_verified_checkpoint(
                source_path=str(LIVE_CKPT),
                expected_sha256=LIVE_CKPT_SHA256,
                server_round=4,
                filename=active_name,
                provenance={"test_seed": True},
            )
            self.assertTrue(restore_res["promoted"])
            active_path = Path(tmpdir) / active_name
            self.assertEqual(compute_file_sha256(str(active_path)), LIVE_CKPT_SHA256)

            # Incomplete run (round 1 of 3) must NOT overwrite active checkpoint
            coord.global_model = DemandLSTM(input_dim=62, hidden_dim=64, num_layers=2, output_dim=7)
            fake_better = {"test_mae": 0.001, "test_rmse": 0.001, "test_wape": 0.01, "test_loss": 0.001}
            saved_path = coord.save_global_checkpoint(
                server_round=1,
                metrics=fake_better,
                filename=active_name,
                total_rounds=3,
            )
            self.assertFalse(coord.last_save_result["promoted"])
            self.assertIn("versions", saved_path)
            self.assertTrue(os.path.exists(saved_path))
            self.assertEqual(compute_file_sha256(str(active_path)), LIVE_CKPT_SHA256)

            # Mismatched SHA-256 restore must raise ValueError
            with self.assertRaises(ValueError):
                coord.restore_verified_checkpoint(
                    source_path=str(LIVE_CKPT),
                    expected_sha256="0" * 64,
                    server_round=4,
                    filename=active_name,
                )

            # Simulate corrupted active file and verify recovery
            active_path.write_bytes(b"corrupted-checkpoint-bytes")
            recovery = coord.restore_verified_checkpoint(
                source_path=str(LIVE_CKPT),
                expected_sha256=LIVE_CKPT_SHA256,
                server_round=4,
                filename=active_name,
                provenance={"recovery_test": True},
            )
            self.assertTrue(recovery["promoted"])
            self.assertEqual(compute_file_sha256(str(active_path)), LIVE_CKPT_SHA256)


class FlowerMultiProcessGrpcIntegrationTests(unittest.TestCase):
    def _spawn_server(
        self,
        address: str,
        num_rounds: int,
        min_clients: int,
        min_available_clients: int,
        ckpt_dir: str,
        out_dir: str,
        ckpt_filename: str,
        round_timeout: float = 60.0,
    ) -> subprocess.Popen:
        return subprocess.Popen(
            [
                sys.executable,
                "-u",
                str(SERVER_RUNNER),
                "--address",
                address,
                "--rounds",
                str(num_rounds),
                "--model",
                "lstm",
                "--clients",
                str(min_clients),
                "--min-available-clients",
                str(min_available_clients),
                "--local-epochs",
                "1",
                "--lr",
                "0.001",
                "--seed",
                "42",
                "--round-timeout",
                str(round_timeout),
                "--checkpoint-dir",
                ckpt_dir,
                "--output-dir",
                out_dir,
                "--checkpoint-file",
                ckpt_filename,
            ],
            cwd=str(REPO_ROOT),
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
        )

    def _spawn_client(self, bank_id: str, address: str) -> subprocess.Popen:
        return subprocess.Popen(
            [
                sys.executable,
                "-u",
                str(CLIENT_RUNNER),
                "--bank-id",
                bank_id,
                "--server",
                address,
                "--model",
                "lstm",
                "--local-epochs",
                "1",
                "--seed",
                "42",
                "--max-batches",
                "2",
            ],
            cwd=str(REPO_ROOT),
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
        )

    def test_three_independent_client_processes_full_grpc_rounds(self):
        port = _find_free_port()
        address = f"127.0.0.1:{port}"

        with tempfile.TemporaryDirectory() as tmpdir:
            ckpt_dir = os.path.join(tmpdir, "checkpoints")
            out_dir = os.path.join(tmpdir, "simulation")

            srv_proc = self._spawn_server(
                address=address,
                num_rounds=2,
                min_clients=3,
                min_available_clients=3,
                ckpt_dir=ckpt_dir,
                out_dir=out_dir,
                ckpt_filename="test_grpc_lstm.pt",
                round_timeout=90.0,
            )
            client_procs = []
            try:
                _wait_for_port(port, timeout=25.0)
                bank_ids = ["BB-METRO-01", "BB-HERITAGE-02", "BB-APEX-03"]
                client_procs = [(bid, self._spawn_client(bid, address)) for bid in bank_ids]

                client_pids = set()
                for bid, proc in client_procs:
                    stdout, stderr = proc.communicate(timeout=120)
                    self.assertEqual(
                        proc.returncode,
                        0,
                        f"Client {bid} exited with {proc.returncode}.\nSTDOUT:\n{stdout}\nSTDERR:\n{stderr}",
                    )
                    m = re.search(r"pid=(\d+)", stdout)
                    self.assertIsNotNone(m, f"Missing PID log for client {bid}:\n{stdout}")
                    client_pids.add(int(m.group(1)))
                    self.assertIn("Round 01] fit done:", stdout, f"Round 1 fit missing for {bid}:\n{stdout}")
                    self.assertIn("Round 02] fit done:", stdout, f"Round 2 fit missing for {bid}:\n{stdout}")
                    self.assertIn("eval done:", stdout, f"Eval missing for {bid}:\n{stdout}")

                srv_out, srv_err = srv_proc.communicate(timeout=60)
                self.assertEqual(
                    srv_proc.returncode,
                    0,
                    f"Server exited with {srv_proc.returncode}.\nSTDOUT:\n{srv_out}\nSTDERR:\n{srv_err}",
                )
            finally:
                for _, proc in client_procs:
                    if proc.poll() is None:
                        proc.kill()
                        proc.communicate()
                if srv_proc.poll() is None:
                    srv_proc.kill()
                    srv_proc.communicate()

            self.assertEqual(len(client_pids), 3, f"Expected 3 distinct client PIDs, got {client_pids}")
            self.assertNotIn(srv_proc.pid, client_pids)

            history_path = os.path.join(out_dir, "grpc_lstm_history.json")
            self.assertTrue(os.path.exists(history_path), f"Missing {history_path}\nSERVER OUT:\n{srv_out}")
            with open(history_path, "r", encoding="utf-8") as f:
                summary = json.load(f)

            self.assertEqual(summary["completed_rounds"], 2)
            self.assertEqual(summary["total_fit_failures"], 0)
            self.assertEqual(summary["total_rejected_updates"], 0)
            self.assertGreater(summary["total_communication_bytes"], 0)
            self.assertEqual([r["round"] for r in summary["global_test_history"]], [0, 1, 2])
            for delta in summary["strategy_history"]["global_delta_l2"]:
                self.assertGreater(delta, 0.0, f"Expected non-zero weight update, got {delta}")
            for key in ("test_loss", "test_mae", "test_rmse", "test_wape"):
                self.assertTrue(math.isfinite(summary["final_metrics"][key]))

            save_res = summary["checkpoint_save_result"]
            self.assertIsNotNone(save_res)
            self.assertTrue(os.path.exists(save_res["versioned_path"]))
            sd = torch.load(save_res["versioned_path"], map_location="cpu", weights_only=True)
            model = DemandLSTM(input_dim=62, hidden_dim=64, num_layers=2, output_dim=7)
            model.load_state_dict(sd, strict=True)

            # Verify live active checkpoint was NOT touched
            self.assertEqual(compute_file_sha256(str(LIVE_CKPT)), LIVE_CKPT_SHA256)

            print(
                f"\n[LIVE 4-PROCESS gRPC PROOF] server_pid={srv_proc.pid} client_pids={sorted(client_pids)} "
                f"bytes={summary['total_communication_bytes']} "
                f"global_delta_l2={summary['strategy_history']['global_delta_l2']} "
                f"final_metrics={summary['final_metrics']} "
                f"r0_mae={summary['global_test_history'][0]['test_mae']} "
                f"r2_mae={summary['global_test_history'][2]['test_mae']}"
            )

    def test_grpc_server_tolerates_failed_client_when_quorum_met(self):
        port = _find_free_port()
        address = f"127.0.0.1:{port}"

        with tempfile.TemporaryDirectory() as tmpdir:
            ckpt_dir = os.path.join(tmpdir, "checkpoints")
            out_dir = os.path.join(tmpdir, "simulation")

            srv_proc = self._spawn_server(
                address=address,
                num_rounds=1,
                min_clients=2,
                min_available_clients=3,
                ckpt_dir=ckpt_dir,
                out_dir=out_dir,
                ckpt_filename="test_grpc_resilience.pt",
            )
            healthy_procs = []
            fail_proc = None
            try:
                _wait_for_port(port, timeout=25.0)
                healthy_procs = [(bid, self._spawn_client(bid, address)) for bid in ["BB-METRO-01", "BB-HERITAGE-02"]]

                failing_code = "\n".join([
                    "import sys, flwr as fl",
                    f"sys.path.insert(0, r'{REPO_ROOT}')",
                    "from federated.clients.blood_bank_client import create_client",
                    "c = create_client('BB-APEX-03', model_type='lstm', local_epochs=1, seed=42, max_batches=2)",
                    "def fail_fit(params, cfg):",
                    "    raise RuntimeError('Simulated hospital disconnect during fit')",
                    "c.fit = fail_fit",
                    f"fl.client.start_client(server_address='{address}', client=c.to_client(), insecure=True)",
                ])
                fail_proc = subprocess.Popen(
                    [sys.executable, "-u", "-c", failing_code],
                    cwd=str(REPO_ROOT),
                    stdout=subprocess.PIPE,
                    stderr=subprocess.PIPE,
                    text=True,
                )

                for bid, proc in healthy_procs:
                    stdout, stderr = proc.communicate(timeout=90)
                    self.assertEqual(
                        proc.returncode,
                        0,
                        f"Healthy client {bid} failed ({proc.returncode}).\nSTDOUT:\n{stdout}\nSTDERR:\n{stderr}",
                    )
                try:
                    fail_proc.communicate(timeout=30)
                except subprocess.TimeoutExpired:
                    fail_proc.kill()
                    fail_proc.communicate()

                srv_out, srv_err = srv_proc.communicate(timeout=60)
                self.assertEqual(
                    srv_proc.returncode,
                    0,
                    f"Server exited with {srv_proc.returncode}.\nSTDOUT:\n{srv_out}\nSTDERR:\n{srv_err}",
                )
            finally:
                for _, proc in healthy_procs:
                    if proc.poll() is None:
                        proc.kill()
                        proc.communicate()
                if fail_proc is not None and fail_proc.poll() is None:
                    fail_proc.kill()
                    fail_proc.communicate()
                if srv_proc.poll() is None:
                    srv_proc.kill()
                    srv_proc.communicate()

            history_path = os.path.join(out_dir, "grpc_lstm_history.json")
            with open(history_path, "r", encoding="utf-8") as f:
                summary = json.load(f)
            self.assertEqual(summary["completed_rounds"], 1)
            self.assertGreaterEqual(summary["total_fit_failures"], 1)
            for clients_in_round in summary["strategy_history"]["participating_clients"]:
                self.assertEqual(len(clients_in_round), 2)
            self.assertTrue(math.isfinite(summary["final_metrics"]["test_mae"]))

    def test_grpc_server_rejects_nan_client_update_over_wire(self):
        port = _find_free_port()
        address = f"127.0.0.1:{port}"

        with tempfile.TemporaryDirectory() as tmpdir:
            ckpt_dir = os.path.join(tmpdir, "checkpoints")
            out_dir = os.path.join(tmpdir, "simulation")

            srv_proc = self._spawn_server(
                address=address,
                num_rounds=2,
                min_clients=2,
                min_available_clients=3,
                ckpt_dir=ckpt_dir,
                out_dir=out_dir,
                ckpt_filename="test_grpc_poison.pt",
            )
            healthy_procs = []
            poison_proc = None
            try:
                _wait_for_port(port, timeout=25.0)
                healthy_procs = [(bid, self._spawn_client(bid, address)) for bid in ["BB-METRO-01", "BB-HERITAGE-02"]]

                poison_code = "\n".join([
                    "import sys, numpy as np, flwr as fl",
                    f"sys.path.insert(0, r'{REPO_ROOT}')",
                    "from federated.clients.blood_bank_client import create_client",
                    "c = create_client('BB-APEX-03', model_type='lstm', local_epochs=1, seed=42, max_batches=2)",
                    "def poison_fit(params, cfg):",
                    "    bad = [p.copy() for p in params]",
                    "    bad[0][0, 0] = np.nan",
                    "    return bad, 256, {'client_id': 'BB-APEX-03', 'train_loss': 0.1, 'bytes_sent': 0, 'bytes_received': 0}",
                    "c.fit = poison_fit",
                    f"fl.client.start_client(server_address='{address}', client=c.to_client(), insecure=True)",
                ])
                poison_proc = subprocess.Popen(
                    [sys.executable, "-u", "-c", poison_code],
                    cwd=str(REPO_ROOT),
                    stdout=subprocess.PIPE,
                    stderr=subprocess.PIPE,
                    text=True,
                )

                for bid, proc in healthy_procs:
                    stdout, stderr = proc.communicate(timeout=90)
                    self.assertEqual(
                        proc.returncode,
                        0,
                        f"Healthy client {bid} failed ({proc.returncode}).\nSTDOUT:\n{stdout}\nSTDERR:\n{stderr}",
                    )
                p_out, p_err = poison_proc.communicate(timeout=60)
                self.assertEqual(poison_proc.returncode, 0, f"Poison client failed:\n{p_out}\n{p_err}")

                srv_out, srv_err = srv_proc.communicate(timeout=60)
                self.assertEqual(
                    srv_proc.returncode,
                    0,
                    f"Server exited with {srv_proc.returncode}.\nSTDOUT:\n{srv_out}\nSTDERR:\n{srv_err}",
                )
            finally:
                for _, proc in healthy_procs:
                    if proc.poll() is None:
                        proc.kill()
                        proc.communicate()
                if poison_proc is not None and poison_proc.poll() is None:
                    poison_proc.kill()
                    poison_proc.communicate()
                if srv_proc.poll() is None:
                    srv_proc.kill()
                    srv_proc.communicate()

            history_path = os.path.join(out_dir, "grpc_lstm_history.json")
            with open(history_path, "r", encoding="utf-8") as f:
                summary = json.load(f)
            self.assertEqual(summary["completed_rounds"], 2)
            self.assertEqual(summary["total_rejected_updates"], 2)
            for clients_in_round in summary["strategy_history"]["participating_clients"]:
                self.assertEqual(sorted(clients_in_round), ["BB-HERITAGE-02", "BB-METRO-01"])
            self.assertTrue(math.isfinite(summary["final_metrics"]["test_mae"]))


if __name__ == "__main__":
    unittest.main()
