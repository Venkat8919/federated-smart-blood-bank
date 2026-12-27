"""
Focused Tests for Bonawitz et al. (2017) Secure Aggregation integrated with Flower.

Covers:
1. Shamir (t, n) split/reconstruct over F_{2^127 - 1}.
2. Full 3-client X25519 + AES-256-GCM + Z_{2^64} ChaCha20 masking & exact FedAvg recovery.
3. Mid-round 1-of-3 client dropout recovery via selective s_share/b_share disclosure.
4. Tampered AES-256-GCM share envelope rejection & malicious/corrupt masked payload rejection.
5. Quorum enforcement (QUORUM_NOT_MET when |U3| < t or |U4| < t).
6. Real 4-process Flower gRPC `--secure-agg` run (server + 3 independent client processes),
   verifying genuine weight aggregation and zero secret leakage in history JSON.
7. Real 4-process Flower gRPC `--secure-agg` 1-of-3 dropout recovery during `mask` phase.
8. Backend API status mapping (no secrets exposed).
"""

import json
import math
import os
import re
import socket
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch

import numpy as np

from federated.security.secure_agg import (
    PROTOCOL_NAME,
    SecAggClientSession,
    SecAggServerRound,
    shamir_reconstruct,
    shamir_split,
)

REPO_ROOT = Path(__file__).resolve().parents[1]
SERVER_RUNNER = REPO_ROOT / "federated" / "server" / "server.py"
CLIENT_RUNNER = REPO_ROOT / "federated" / "clients" / "client_runner.py"


def _find_free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(("127.0.0.1", 0))
        return int(s.getsockname()[1])


def _wait_for_port(port: int, timeout: float = 25.0) -> None:
    deadline = time.time() + timeout
    while time.time() < deadline:
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
            s.settimeout(0.5)
            if s.connect_ex(("127.0.0.1", port)) == 0:
                return
        time.sleep(0.15)
    raise TimeoutError(f"Server did not open port {port} within {timeout}s.")


class BonawitzProtocolUnitTests(unittest.TestCase):
    def test_shamir_split_and_reconstruct_any_threshold_subset(self):
        secret = os.urandom(32)
        shares = shamir_split(secret, threshold=2, num_shares=3)
        self.assertEqual(shamir_reconstruct([shares[0], shares[1]], 2), secret)
        self.assertEqual(shamir_reconstruct([shares[0], shares[2]], 2), secret)
        self.assertEqual(shamir_reconstruct([shares[1], shares[2]], 2), secret)
        with self.assertRaises(ValueError):
            shamir_reconstruct([shares[0]], 2)

    def test_full_three_client_secagg_exact_and_masks_raw_values(self):
        rng = np.random.default_rng(101)
        cids = ["BB-METRO-01", "BB-HERITAGE-02", "BB-APEX-03"]
        updates = {
            cid: [rng.normal(0, 1.5, size=(12, 6)).astype(np.float32), rng.normal(0, 0.5, size=(6,)).astype(np.float32)]
            for cid in cids
        }
        weights = {"BB-METRO-01": 100, "BB-HERITAGE-02": 200, "BB-APEX-03": 300}
        expected = [
            sum(updates[c][i].astype(np.float64) * weights[c] for c in cids) / 600.0
            for i in range(2)
        ]

        sessions = {cid: SecAggClientSession(cid, round_id=1, threshold=2) for cid in cids}
        srv = SecAggServerRound(round_id=1, threshold=2)
        directory = srv.record_advertisements({c: s.advertise() for c, s in sessions.items()})
        envelopes = {c: s.share(directory) for c, s in sessions.items()}
        u2 = srv.record_share_envelopes(envelopes)

        for cid in cids:
            masked, sha = sessions[cid].receive_and_mask(updates[cid], weights[cid], u2, srv.inboxes[cid])
            # Masked payload must be uint64 and not expose plaintext update
            self.assertEqual(masked[0].dtype, np.uint64)
            ok, msg = srv.validate_and_record_masked(cid, masked, weights[cid], 0.25, sha)
            self.assertTrue(ok, msg)

        u3, dropped = srv.finalize_u3()
        self.assertEqual(dropped, [])
        unmask = {cid: sessions[cid].unmask(u3) for cid in u3}
        # Surviving clients must NEVER release s_shares for any surviving client
        for reporter, payload in unmask.items():
            self.assertEqual(payload["s_shares"], {})
            self.assertEqual(sorted(payload["b_shares"].keys()), sorted(u3))

        agg, summary = srv.aggregate_with_unmask_shares(unmask)
        self.assertEqual(summary["status"], "AGGREGATED")
        self.assertEqual(summary["protocol"], PROTOCOL_NAME)
        for i in range(2):
            np.testing.assert_allclose(agg[i].astype(np.float64), expected[i], atol=1e-5)

    def test_one_of_three_dropout_in_mask_phase_recovers_exact_survivor_fedavg(self):
        rng = np.random.default_rng(202)
        cids = ["BB-METRO-01", "BB-HERITAGE-02", "BB-APEX-03"]
        updates = {cid: [rng.normal(0, 1.0, size=(8, 4)).astype(np.float32)] for cid in cids}
        weights = {"BB-METRO-01": 120, "BB-HERITAGE-02": 180, "BB-APEX-03": 250}
        survivors = ["BB-METRO-01", "BB-HERITAGE-02"]
        expected = sum(updates[c][0].astype(np.float64) * weights[c] for c in survivors) / 300.0

        sessions = {cid: SecAggClientSession(cid, round_id=2, threshold=2) for cid in cids}
        srv = SecAggServerRound(round_id=2, threshold=2)
        directory = srv.record_advertisements({c: s.advertise() for c, s in sessions.items()})
        envelopes = {c: s.share(directory) for c, s in sessions.items()}
        u2 = srv.record_share_envelopes(envelopes)

        # Only survivors submit masked updates; BB-APEX-03 drops out!
        for cid in survivors:
            masked, sha = sessions[cid].receive_and_mask(updates[cid], weights[cid], u2, srv.inboxes[cid])
            ok, msg = srv.validate_and_record_masked(cid, masked, weights[cid], 0.3, sha)
            self.assertTrue(ok, msg)

        u3, dropped = srv.finalize_u3()
        self.assertEqual(u3, sorted(survivors))
        self.assertEqual(dropped, ["BB-APEX-03"])

        unmask = {cid: sessions[cid].unmask(u3) for cid in u3}
        # Disjointness check: survivors release b_shares for U3 ONLY and s_shares for dropout ONLY
        for reporter, payload in unmask.items():
            self.assertEqual(sorted(payload["b_shares"].keys()), sorted(u3))
            self.assertEqual(list(payload["s_shares"].keys()), ["BB-APEX-03"])
            self.assertNotIn("BB-APEX-03", payload["b_shares"])

        agg, summary = srv.aggregate_with_unmask_shares(unmask)
        self.assertEqual(summary["status"], "AGGREGATED")
        self.assertEqual(summary["dropped_clients"], ["BB-APEX-03"])
        self.assertEqual(summary["u3_masked"], 2)
        np.testing.assert_allclose(agg[0].astype(np.float64), expected, atol=1e-5)

    def test_tampered_envelope_and_corrupt_masked_updates_rejected_and_quorum_enforced(self):
        cids = ["BB-METRO-01", "BB-HERITAGE-02", "BB-APEX-03"]
        sessions = {cid: SecAggClientSession(cid, round_id=3, threshold=2) for cid in cids}
        srv = SecAggServerRound(round_id=3, threshold=2)
        directory = srv.record_advertisements({c: s.advertise() for c, s in sessions.items()})
        envelopes = {c: s.share(directory) for c, s in sessions.items()}
        u2 = srv.record_share_envelopes(envelopes)

        # Tamper ciphertext sent from BB-METRO-01 -> BB-HERITAGE-02
        bad_inbox = {k: dict(v) for k, v in srv.inboxes["BB-HERITAGE-02"].items()}
        raw_ct = bytearray(bad_inbox["BB-METRO-01"]["c"].encode("ascii"))
        # Flip a char safely in base64 payload
        raw_ct[2] = ord("A") if raw_ct[2] != ord("A") else ord("B")
        bad_inbox["BB-METRO-01"]["c"] = raw_ct.decode("ascii")
        with self.assertRaises(ValueError):
            sessions["BB-HERITAGE-02"].receive_and_mask([np.ones((2, 2), dtype=np.float32)], 10, u2, bad_inbox)

        # Reject bad masked submissions (wrong dtype, tampered SHA, zero examples, negative loss)
        masked_ok, sha_ok = sessions["BB-METRO-01"].receive_and_mask(
            [np.ones((2, 2), dtype=np.float32)], 10, u2, srv.inboxes["BB-METRO-01"]
        )
        ok, _ = srv.validate_and_record_masked("BB-HERITAGE-02", [np.ones((2, 2), dtype=np.float32)], 10, 0.1)
        self.assertFalse(ok)
        ok, _ = srv.validate_and_record_masked("BB-HERITAGE-02", masked_ok, 10, 0.1, declared_sha256="0" * 64)
        self.assertFalse(ok)
        ok, _ = srv.validate_and_record_masked("BB-HERITAGE-02", masked_ok, 0, 0.1, declared_sha256=sha_ok)
        self.assertFalse(ok)
        ok, _ = srv.validate_and_record_masked("BB-HERITAGE-02", masked_ok, 10, -1.0, declared_sha256=sha_ok)
        self.assertFalse(ok)

        # Only 1 valid update -> quorum not met!
        ok, msg = srv.validate_and_record_masked("BB-METRO-01", masked_ok, 10, 0.2, declared_sha256=sha_ok)
        self.assertTrue(ok, msg)
        with self.assertRaisesRegex(ValueError, "QUORUM_NOT_MET"):
            srv.finalize_u3()

    def test_a2_rejects_stale_future_missing_and_preserves_valid_ads_without_state_mutation(self):
        cids = ["BB-METRO-01", "BB-HERITAGE-02", "BB-APEX-03"]
        round_11_sessions = {cid: SecAggClientSession(cid, round_id=11, threshold=2) for cid in cids}
        stale_ad = SecAggClientSession("BB-APEX-03", round_id=10, threshold=2).advertise()
        future_ad = SecAggClientSession("BB-APEX-03", round_id=12, threshold=2).advertise()
        missing_ad = round_11_sessions["BB-APEX-03"].advertise()
        missing_ad.pop("secagg_round_id")
        bool_ad = dict(missing_ad, secagg_round_id=True)
        bad_str_ad = dict(missing_ad, secagg_round_id="round-11")

        # Failed quorum when ads are stale/future must NOT mutate u1_directory
        srv_empty = SecAggServerRound(round_id=11, threshold=2)
        with self.assertRaisesRegex(ValueError, "QUORUM_NOT_MET"):
            srv_empty.record_advertisements({
                "BB-METRO-01": round_11_sessions["BB-METRO-01"].advertise(),
                "BB-APEX-03": stale_ad,
            })
        self.assertEqual(srv_empty.u1_directory, {})
        with self.assertRaisesRegex(ValueError, "QUORUM_NOT_MET"):
            srv_empty.record_advertisements({
                "BB-METRO-01": round_11_sessions["BB-METRO-01"].advertise(),
                "BB-APEX-03": future_ad,
            })
        self.assertEqual(srv_empty.u1_directory, {})

        # Valid ads accepted while stale/future/missing/bool/non-int are rejected
        srv = SecAggServerRound(round_id=11, threshold=2)
        valid_dir = srv.record_advertisements({
            "BB-METRO-01": round_11_sessions["BB-METRO-01"].advertise(),
            "BB-HERITAGE-02": round_11_sessions["BB-HERITAGE-02"].advertise(),
            "BB-APEX-03": stale_ad,
        })
        self.assertEqual(sorted(valid_dir.keys()), ["BB-HERITAGE-02", "BB-METRO-01"])
        self.assertEqual(len(srv.rejected_updates), 1)
        self.assertIn("secagg_round_id mismatch", srv.rejected_updates[0])

        # Subsequent call with invalid/duplicate ads preserves original valid entries untouched
        orig_metro_pk_c = valid_dir["BB-METRO-01"]["pk_c"]
        for bad_ad in (future_ad, missing_ad, bool_ad, bad_str_ad):
            after = srv.record_advertisements({
                "BB-METRO-01": SecAggClientSession("BB-METRO-01", round_id=11, threshold=2).advertise(),
                "BB-APEX-03": bad_ad,
            })
            self.assertEqual(sorted(after.keys()), ["BB-HERITAGE-02", "BB-METRO-01"])
            self.assertEqual(after["BB-METRO-01"]["pk_c"], orig_metro_pk_c)

    def test_a4_rejects_duplicate_masked_submission_without_overwriting_original(self):
        cids = ["BB-METRO-01", "BB-HERITAGE-02", "BB-APEX-03"]
        sessions = {cid: SecAggClientSession(cid, round_id=5, threshold=2) for cid in cids}
        srv = SecAggServerRound(round_id=5, threshold=2)
        directory = srv.record_advertisements({c: s.advertise() for c, s in sessions.items()})
        envelopes = {c: s.share(directory) for c, s in sessions.items()}
        u2 = srv.record_share_envelopes(envelopes)

        orig_updates = {
            cid: [np.full((4, 3), float(idx + 1), dtype=np.float32)]
            for idx, cid in enumerate(cids)
        }
        orig_weights = {"BB-METRO-01": 10, "BB-HERITAGE-02": 20, "BB-APEX-03": 30}
        expected = sum(orig_updates[c][0].astype(np.float64) * orig_weights[c] for c in cids) / 60.0

        masked_orig = {}
        for cid in cids:
            m, sha = sessions[cid].receive_and_mask(orig_updates[cid], orig_weights[cid], u2, srv.inboxes[cid])
            masked_orig[cid] = [a.copy() for a in m]
            ok, msg = srv.validate_and_record_masked(cid, m, orig_weights[cid], 0.25, sha)
            self.assertTrue(ok, msg)

        # Duplicate submission with inflated num_examples and forged tensors MUST be rejected
        forged_tensors = [masked_orig["BB-METRO-01"][0] + np.uint64(12345)]
        ok, msg = srv.validate_and_record_masked("BB-METRO-01", forged_tensors, 999, 0.01)
        self.assertFalse(ok)
        self.assertIn("duplicate", msg.lower())
        self.assertEqual(srv.client_weights["BB-METRO-01"], 10)
        self.assertAlmostEqual(srv.client_losses["BB-METRO-01"], 0.25)
        np.testing.assert_array_equal(srv.masked_submissions["BB-METRO-01"][0], masked_orig["BB-METRO-01"][0])

        # Session remains completely valid and recovers exact original FedAvg aggregate
        u3, dropped = srv.finalize_u3()
        self.assertEqual(dropped, [])
        unmask = {cid: sessions[cid].unmask(u3) for cid in u3}
        agg, summary = srv.aggregate_with_unmask_shares(unmask)
        self.assertEqual(summary["status"], "AGGREGATED")
        self.assertEqual(summary["total_examples"], 60)
        self.assertEqual(summary["rejected_updates"], 1)
        np.testing.assert_allclose(agg[0].astype(np.float64), expected, atol=1e-5)

    def test_zero_round_plaintext_grpc_history_and_dynamic_fallback_samples(self):
        try:
            from analytics.services import FederatedLearningStatusService
            from analytics.models import FederatedExperimentRun
        except Exception:
            self.skipTest("Django environment not initialized for standalone unittest runner")

        with tempfile.TemporaryDirectory() as tmpdir:
            repo = Path(tmpdir)
            sim_dir = repo / "federated" / "simulation"
            sim_dir.mkdir(parents=True)
            (sim_dir / "grpc_lstm_history.json").write_text(
                json.dumps({
                    "execution_mode": "FLOWER_GRPC_MULTI_PROCESS",
                    "num_rounds_configured": 2,
                    "completed_rounds": 0,
                    "strategy_history": {"rounds": [], "train_loss": [], "participating_clients": []},
                    "secure_aggregation": {
                        "enabled": False,
                        "protocol": None,
                        "status": "DISABLED",
                        "quorum_threshold": None,
                        "successful_rounds": 0,
                        "failed_rounds": 0,
                        "rounds": [],
                    },
                }),
                encoding="utf-8",
            )
            with patch("analytics.services.REPO_ROOT", repo), patch.object(
                FederatedExperimentRun.objects, "prefetch_related"
            ) as mock_qs:
                mock_qs.return_value.order_by.return_value.first.return_value = None
                res = FederatedLearningStatusService.get_federated_status()
            self.assertEqual(res["source"], "FLOWER_GRPC_HISTORY_JSON")
            self.assertEqual(res["server_status"], "PARTIAL_OR_DEGRADED")
            self.assertEqual(res["current_round"], 0)
            self.assertEqual(res["max_rounds"], 2)
            self.assertEqual(res["clients"], [])
            self.assertEqual(res["secure_aggregation"]["status"], "DISABLED")
            self.assertFalse(res["privacy_guarantees"]["secure_aggregation"])
            self.assertIn("disabled for this recorded run", res["privacy_guarantees"]["note"])
            self.assertNotIn("NOT implemented yet", res["privacy_guarantees"]["note"])

            # Fallback #3 with missing partition_metadata.json must return None samples (no hardcoded 31640)
            (sim_dir / "grpc_lstm_history.json").unlink()
            (sim_dir / "federated_lstm_history.json").write_text(
                json.dumps({
                    "num_rounds": 1,
                    "history": [{"round": 1, "train_loss": 0.2, "client_train_losses": {"BB-METRO-01": 0.2}}],
                }),
                encoding="utf-8",
            )
            with patch("analytics.services.REPO_ROOT", repo), patch.object(
                FederatedExperimentRun.objects, "prefetch_related"
            ) as mock_qs:
                mock_qs.return_value.order_by.return_value.first.return_value = None
                fb = FederatedLearningStatusService.get_federated_status()
            self.assertEqual(fb["source"], "SIMULATION_ARTIFACT_JSON")
            self.assertTrue(all(c["samples"] is None and c["weight"] is None for c in fb["clients"]))


class SecAggFlowerGrpcIntegrationTests(unittest.TestCase):
    def _spawn_server(self, address, rounds, min_clients, min_avail, ckpt_dir, out_dir, threshold=2):
        return subprocess.Popen(
            [
                sys.executable, "-u", str(SERVER_RUNNER),
                "--address", address,
                "--rounds", str(rounds),
                "--model", "lstm",
                "--clients", str(min_clients),
                "--min-available-clients", str(min_avail),
                "--local-epochs", "1",
                "--seed", "42",
                "--round-timeout", "90",
                "--secure-agg",
                "--secagg-threshold", str(threshold),
                "--checkpoint-dir", ckpt_dir,
                "--output-dir", out_dir,
                "--checkpoint-file", "test_secagg.pt",
            ],
            cwd=str(REPO_ROOT),
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
        )

    def _spawn_client(self, bank_id, address):
        return subprocess.Popen(
            [
                sys.executable, "-u", str(CLIENT_RUNNER),
                "--bank-id", bank_id,
                "--server", address,
                "--model", "lstm",
                "--local-epochs", "1",
                "--seed", "42",
                "--max-batches", "2",
                "--secure-agg",
            ],
            cwd=str(REPO_ROOT),
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
        )

    def test_four_process_flower_grpc_secagg_full_and_no_secret_leak(self):
        port = _find_free_port()
        addr = f"127.0.0.1:{port}"
        with tempfile.TemporaryDirectory() as tmpdir:
            ckpt_dir = os.path.join(tmpdir, "c")
            out_dir = os.path.join(tmpdir, "o")
            srv = self._spawn_server(addr, rounds=2, min_clients=2, min_avail=3, ckpt_dir=ckpt_dir, out_dir=out_dir, threshold=2)
            clients = []
            try:
                _wait_for_port(port, timeout=25.0)
                clients = [(b, self._spawn_client(b, addr)) for b in ("BB-METRO-01", "BB-HERITAGE-02", "BB-APEX-03")]
                pids = set()
                for b, p in clients:
                    out, err = p.communicate(timeout=120)
                    self.assertEqual(p.returncode, 0, f"{b} failed:\n{out}\n{err}")
                    m = re.search(r"pid=(\d+)", out)
                    self.assertIsNotNone(m)
                    pids.add(int(m.group(1)))
                    self.assertIn("SecAgg] mask done:", out)
                    self.assertIn("SecAgg] unmask:", out)
                srv_out, srv_err = srv.communicate(timeout=60)
                self.assertEqual(srv.returncode, 0, f"Server failed:\n{srv_out}\n{srv_err}")
            finally:
                for _, p in clients:
                    if p.poll() is None:
                        p.kill(); p.communicate()
                if srv.poll() is None:
                    srv.kill(); srv.communicate()

            self.assertEqual(len(pids), 3)
            hist_text = Path(out_dir, "grpc_lstm_history.json").read_text(encoding="utf-8")
            # Zero cryptographic secrets or private shares in persisted history!
            for forbidden in ("pk_c", "pk_s", "sk_s", "sk_c", "b_shares", "s_shares", "secagg_payload", "private_key"):
                self.assertNotIn(forbidden, hist_text)

            hist = json.loads(hist_text)
            self.assertEqual(hist["completed_rounds"], 2)
            sa = hist["secure_aggregation"]
            self.assertTrue(sa["enabled"])
            self.assertEqual(sa["status"], "ACTIVE")
            self.assertEqual(sa["successful_rounds"], 2)
            self.assertEqual(sa["failed_rounds"], 0)
            self.assertEqual(sa["rounds"][0]["u3_masked"], 3)
            for delta in hist["strategy_history"]["global_delta_l2"]:
                self.assertGreater(delta, 0.0)
            self.assertTrue(math.isfinite(hist["final_metrics"]["test_mae"]))
            print(
                f"\n[LIVE 4-PROCESS SECAGG PROOF] server_pid={srv.pid} client_pids={sorted(pids)} "
                f"dW_L2={hist['strategy_history']['global_delta_l2']} bytes={hist['total_communication_bytes']} "
                f"final_mae={hist['final_metrics']['test_mae']}"
            )

    def test_four_process_flower_grpc_secagg_recovers_mid_round_dropout(self):
        port = _find_free_port()
        addr = f"127.0.0.1:{port}"
        with tempfile.TemporaryDirectory() as tmpdir:
            ckpt_dir = os.path.join(tmpdir, "c")
            out_dir = os.path.join(tmpdir, "o")
            srv = self._spawn_server(addr, rounds=1, min_clients=2, min_avail=3, ckpt_dir=ckpt_dir, out_dir=out_dir, threshold=2)
            healthy = []
            dropper = None
            try:
                _wait_for_port(port, timeout=25.0)
                healthy = [(b, self._spawn_client(b, addr)) for b in ("BB-METRO-01", "BB-HERITAGE-02")]

                drop_code = "\n".join([
                    "import sys, flwr as fl",
                    f"sys.path.insert(0, r'{REPO_ROOT}')",
                    "from federated.clients.blood_bank_client import create_client",
                    "c = create_client('BB-APEX-03', model_type='lstm', local_epochs=1, seed=42, max_batches=2, secure_agg=True)",
                    "orig_fit = c.fit",
                    "def drop_on_mask(params, cfg):",
                    "    if cfg.get('secagg_phase') == 'mask':",
                    "        raise RuntimeError('Simulated hospital disconnect during SecAgg mask phase')",
                    "    return orig_fit(params, cfg)",
                    "c.fit = drop_on_mask",
                    f"fl.client.start_client(server_address='{addr}', client=c.to_client(), insecure=True)",
                ])
                dropper = subprocess.Popen(
                    [sys.executable, "-u", "-c", drop_code],
                    cwd=str(REPO_ROOT),
                    stdout=subprocess.PIPE,
                    stderr=subprocess.PIPE,
                    text=True,
                )

                for b, p in healthy:
                    out, err = p.communicate(timeout=120)
                    self.assertEqual(p.returncode, 0, f"{b} failed:\n{out}\n{err}")
                try:
                    dropper.communicate(timeout=20)
                except subprocess.TimeoutExpired:
                    dropper.kill(); dropper.communicate()
                srv_out, srv_err = srv.communicate(timeout=60)
                self.assertEqual(srv.returncode, 0, f"Server failed:\n{srv_out}\n{srv_err}")
            finally:
                for _, p in healthy:
                    if p.poll() is None:
                        p.kill(); p.communicate()
                if dropper is not None and dropper.poll() is None:
                    dropper.kill(); dropper.communicate()
                if srv.poll() is None:
                    srv.kill(); srv.communicate()

            hist = json.loads(Path(out_dir, "grpc_lstm_history.json").read_text(encoding="utf-8"))
            self.assertEqual(hist["completed_rounds"], 1)
            sa = hist["secure_aggregation"]
            self.assertEqual(sa["status"], "ACTIVE")
            self.assertEqual(sa["successful_rounds"], 1)
            r1 = sa["rounds"][0]
            self.assertEqual(r1["u1_advertised"], 3)
            self.assertEqual(r1["u2_shared"], 3)
            self.assertEqual(r1["u3_masked"], 2)
            self.assertEqual(r1["u4_unmasked"], 2)
            self.assertEqual(r1["dropped_clients"], ["BB-APEX-03"])
            self.assertEqual(sorted(r1["participating_clients"]), ["BB-HERITAGE-02", "BB-METRO-01"])
            print(
                f"\n[LIVE SECAGG DROPOUT RECOVERY PROOF] U1={r1['u1_advertised']} U2={r1['u2_shared']} "
                f"U3={r1['u3_masked']} U4={r1['u4_unmasked']} dropped={r1['dropped_clients']} status={r1['status']}"
            )


if __name__ == "__main__":
    unittest.main()
