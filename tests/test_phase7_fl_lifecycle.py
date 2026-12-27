"""
Phase 7 Regression Tests:
- Task 1: Atomic, idempotent PostgreSQL persistence of Flower FL experiments, rounds,
  client participation (including dropouts & sample counts), and ingest_fl_history CLI.
- Task 2: Bonawitz SecAgg ephemeral secret clearing on client & server teardown.
- Task 3: FederatedModelLifecycleService API, RBAC rollback guard, and resume-from validation.
- Task 4: FederatedEvaluationService real per-blood-group, local-vs-global, and baseline metrics.
"""

import json
import os
import tempfile
from pathlib import Path
from unittest.mock import patch

import numpy as np
import torch
from django.core.management import call_command
from django.test import TestCase
from rest_framework.test import APIClient

from analytics.fl_services import (
    FederatedEvaluationService,
    FederatedExperimentPersistenceService,
    FederatedModelLifecycleService,
)
from analytics.models import (
    FederatedClientParticipation,
    FederatedExperimentRun,
    FederatedRoundRecord,
    ForecastEvaluationMetric,
    MLModelVersion,
)
from common.models import UserRole
from federated.security.secure_agg import SecAggClientSession, SecAggServerRound
from federated.server.server import FederatedServerCoordinator, compute_file_sha256
from hospitals.models import BloodBank
from users.models import CustomUser


def _sample_summary(exp_name="phase7-secagg-exp"):
    return {
        "experiment_name": exp_name,
        "execution_mode": "FLOWER_GRPC_MULTI_PROCESS",
        "model_type": "lstm",
        "model_version_tag": "fl_lstm_r2_abc12345",
        "checkpoint_sha256": "a" * 64,
        "num_rounds_configured": 2,
        "completed_rounds": 2,
        "local_epochs": 1,
        "lr": 0.001,
        "seed": 42,
        "min_available_clients": 3,
        "duration_seconds": 16.28,
        "raw_dataset_bytes": 86691088,
        "total_communication_bytes": 4951800,
        "pre_agg_metrics": {"round": 0, "test_mae": 4.73, "test_rmse": 7.7, "test_wape": 130.0, "test_r2": -0.05},
        "final_metrics": {"test_loss": 0.27427, "test_mae": 4.653, "test_rmse": 7.597, "test_wape": 128.56, "test_r2": -0.0272, "sample_count": 5400},
        "global_test_history": [
            {"round": 0, "test_loss": 0.28, "test_mae": 4.73, "test_rmse": 7.7, "test_wape": 130.0},
            {"round": 1, "test_loss": 0.276, "test_mae": 4.69, "test_rmse": 7.64, "test_wape": 129.1},
            {"round": 2, "test_loss": 0.27427, "test_mae": 4.653, "test_rmse": 7.597, "test_wape": 128.56},
        ],
        "checkpoint_save_result": {"promoted": True, "version_sha256": "a" * 64, "version_path": "/tmp/fake.pt"},
        "secure_aggregation": {
            "enabled": True,
            "protocol": "BONAWITZ_2017_X25519_AES256GCM_SHAMIR_Z2P64",
            "status": "ACTIVE",
            "quorum_threshold": 2,
            "successful_rounds": 2,
            "failed_rounds": 0,
            "rounds": [
                {
                    "round_id": 1,
                    "status": "AGGREGATED",
                    "threshold": 2,
                    "u1_advertised": 3,
                    "u2_shared": 3,
                    "u3_masked": 3,
                    "u4_unmasked": 3,
                    "participating_clients": ["BB-APEX-03", "BB-HERITAGE-02", "BB-METRO-01"],
                    "dropped_clients": [],
                    "rejected_updates": 0,
                    "fit_failures": 0,
                    "pk_c": "MUST_BE_STRIPPED",
                    "s_shares": {"secret": "MUST_BE_STRIPPED"},
                },
                {
                    "round_id": 2,
                    "status": "AGGREGATED",
                    "threshold": 2,
                    "u1_advertised": 3,
                    "u2_shared": 3,
                    "u3_masked": 2,
                    "u4_unmasked": 2,
                    "participating_clients": ["BB-HERITAGE-02", "BB-METRO-01"],
                    "dropped_clients": ["BB-APEX-03"],
                    "rejected_updates": 0,
                    "fit_failures": 1,
                },
            ],
        },
        "strategy_history": {
            "rounds": [1, 2],
            "train_loss": [0.35, 0.29],
            "val_loss": [0.34, 0.28],
            "val_mae": [4.70, 4.66],
            "val_rmse": [7.65, 7.60],
            "val_wape": [129.0, 128.5],
            "global_delta_l2": [0.4038, 0.39686],
            "global_weights_sha256": ["b" * 64, "c" * 64],
            "round_bytes": [2475900, 2475900],
            "cumulative_bytes": [2475900, 4951800],
            "round_durations_sec": [5.2, 5.4],
            "participating_clients": [
                ["BB-APEX-03", "BB-HERITAGE-02", "BB-METRO-01"],
                ["BB-HERITAGE-02", "BB-METRO-01"],
            ],
            "dropped_clients": [[], ["BB-APEX-03"]],
            "client_round_records": [
                {
                    "round": 1,
                    "clients": {
                        "BB-METRO-01": {"bank_name": "Metro", "participated": True, "num_examples": 256, "train_loss": 0.36, "bytes_sent": 550200, "bytes_received": 275100, "fit_duration_seconds": 1.1},
                        "BB-HERITAGE-02": {"bank_name": "Heritage", "participated": True, "num_examples": 256, "train_loss": 0.34, "bytes_sent": 550200, "bytes_received": 275100, "fit_duration_seconds": 1.0},
                        "BB-APEX-03": {"bank_name": "Apex", "participated": True, "num_examples": 256, "train_loss": 0.35, "bytes_sent": 550200, "bytes_received": 275100, "fit_duration_seconds": 1.2},
                    },
                },
                {
                    "round": 2,
                    "clients": {
                        "BB-METRO-01": {"bank_name": "Metro", "participated": True, "num_examples": 256, "train_loss": 0.30, "bytes_sent": 550200, "bytes_received": 275100, "fit_duration_seconds": 1.0},
                        "BB-HERITAGE-02": {"bank_name": "Heritage", "participated": True, "num_examples": 256, "train_loss": 0.28, "bytes_sent": 550200, "bytes_received": 275100, "fit_duration_seconds": 0.9},
                        "BB-APEX-03": {"bank_name": "Apex", "participated": False, "failure_reason": "dropped_during_secagg_round", "num_examples": 0, "train_loss": None},
                    },
                },
            ],
        },
    }


class Phase7FederatedLifecycleTests(TestCase):
    def setUp(self):
        self.bank = BloodBank.objects.create(
            name="Metro Central Blood Bank",
            license_number="LIC-P7-001",
            contact_email="metro-p7@example.com",
            contact_phone="9999900001",
            address_line="100 Main Rd",
            city="Bengaluru",
            state="Karnataka",
            postal_code="560001",
            latitude="12.971600",
            longitude="77.594600",
        )
        self.staff = CustomUser.objects.create_user(
            username="p7_staff",
            email="p7_staff@example.com",
            password="StrongPassword!123",
            role=UserRole.BANK_STAFF,
            blood_bank=self.bank,
        )
        self.admin = CustomUser.objects.create_user(
            username="p7_admin",
            email="p7_admin@example.com",
            password="StrongPassword!123",
            role=UserRole.SYSTEM_ADMIN,
        )
        self.client = APIClient()

    def test_secagg_clears_ephemeral_secrets_on_client_and_server(self):
        cids = ["BB-METRO-01", "BB-HERITAGE-02", "BB-APEX-03"]
        sessions = {cid: SecAggClientSession(cid, round_id=7, threshold=2) for cid in cids}
        srv = SecAggServerRound(round_id=7, threshold=2)
        directory = srv.record_advertisements({c: s.advertise() for c, s in sessions.items()})
        envelopes = {c: s.share(directory) for c, s in sessions.items()}
        u2 = srv.record_share_envelopes(envelopes)
        for cid in cids:
            masked, sha = sessions[cid].receive_and_mask([np.ones((2, 2), dtype=np.float32)], 10, u2, srv.inboxes[cid])
            ok, msg = srv.validate_and_record_masked(cid, masked, 10, 0.2, sha)
            self.assertTrue(ok, msg)
        u3, _ = srv.finalize_u3()
        unmask = {cid: sessions[cid].unmask(u3) for cid in u3}
        # Client secrets must be wiped automatically by unmask()
        for cid in u3:
            s = sessions[cid]
            self.assertIsNone(s._sk_c)
            self.assertIsNone(s._sk_s)
            self.assertEqual(s._b_u, b"")
            self.assertEqual(s._peer_shares, {})
            self.assertEqual(s._u1_pubs, {})

        agg, summary = srv.aggregate_with_unmask_shares(unmask)
        self.assertEqual(summary["status"], "AGGREGATED")
        srv.clear_ephemeral_state()
        self.assertEqual(srv.masked_submissions, {})
        self.assertEqual(srv.inboxes, {})
        self.assertEqual(srv.u1_directory, {})

    def test_persistence_service_and_ingest_command_are_idempotent_and_strip_secrets(self):
        summary = _sample_summary("phase7-persist-test")
        exp1 = FederatedExperimentPersistenceService.persist_run_summary(summary)
        exp2 = FederatedExperimentPersistenceService.persist_run_summary(summary)
        self.assertEqual(exp1.id, exp2.id)
        self.assertEqual(FederatedExperimentRun.objects.filter(experiment_name="phase7-persist-test").count(), 1)
        self.assertEqual(FederatedRoundRecord.objects.filter(experiment_run=exp1).count(), 2)
        self.assertEqual(FederatedClientParticipation.objects.filter(round_record__experiment_run=exp1).count(), 6)
        self.assertEqual(MLModelVersion.objects.filter(version_tag="fl_lstm_r2_abc12345").count(), 1)
        self.assertEqual(ForecastEvaluationMetric.objects.filter(experiment_run=exp1).count(), 1)

        r2 = FederatedRoundRecord.objects.get(experiment_run=exp1, round_number=2)
        self.assertEqual(r2.dropped_clients, ["BB-APEX-03"])
        self.assertEqual(r2.global_test_mae, 4.653)
        dropped_rec = FederatedClientParticipation.objects.get(round_record=r2, client_id="BB-APEX-03")
        self.assertFalse(dropped_rec.participated)

        # Ensure forbidden keys were stripped before saving to PostgreSQL
        blob = json.dumps(exp1.final_metrics)
        self.assertNotIn("MUST_BE_STRIPPED", blob)
        self.assertNotIn("pk_c", blob)
        self.assertNotIn("s_shares", blob)

        # Management command ingestion works cleanly
        with tempfile.TemporaryDirectory() as tmpdir:
            p = Path(tmpdir) / "hist.json"
            p.write_text(json.dumps(_sample_summary("phase7-cli-ingest")), encoding="utf-8")
            call_command("ingest_fl_history", str(p))
            self.assertTrue(FederatedExperimentRun.objects.filter(experiment_name="phase7-cli-ingest").exists())

    def test_lifecycle_and_evaluation_apis_and_rollback_rbac(self):
        FederatedExperimentPersistenceService.persist_run_summary(_sample_summary("phase7-api-exp"))

        # Staff can read lifecycle & evaluation, but CANNOT roll back active model
        self.client.force_authenticate(user=self.staff)
        lc = self.client.get("/api/v1/analytics/fl-models/lifecycle/")
        self.assertEqual(lc.status_code, 200)
        self.assertIn("active_checkpoint_sha256", lc.data)
        self.assertEqual(lc.data["experiments"][0]["experiment_name"], "phase7-api-exp")

        rb_forbidden = self.client.post("/api/v1/analytics/fl-models/rollback/", {"target": "missing.pt"}, format="json")
        self.assertEqual(rb_forbidden.status_code, 403)

        ev = self.client.get("/api/v1/analytics/fl-evaluation/")
        self.assertEqual(ev.status_code, 200)
        self.assertIn("metric_explanations", ev.data)
        self.assertTrue(len(ev.data["model_comparison_7d"]) >= 4)
        self.assertTrue(len(ev.data["local_vs_global"]) >= 4)
        pg = ev.data["per_blood_group_fedavg"]
        self.assertTrue(pg["available"])
        self.assertEqual(len(pg["groups"]), 8)

        # Admin rollback validates missing target cleanly with 404
        self.client.force_authenticate(user=self.admin)
        rb_404 = self.client.post("/api/v1/analytics/fl-models/rollback/", {"target": "does_not_exist.pt"}, format="json")
        self.assertEqual(rb_404.status_code, 404)
        rb_400 = self.client.post("/api/v1/analytics/fl-models/rollback/", {}, format="json")
        self.assertEqual(rb_400.status_code, 400)

    def test_checkpoint_resume_loads_exact_weights(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            ckpt = os.path.join(tmpdir, "resume_src.pt")
            coord1 = FederatedServerCoordinator(model_type="lstm", num_rounds=1, checkpoint_dir=tmpdir)
            for p in coord1.global_model.parameters():
                p.data.fill_(0.123)
            torch.save(coord1.global_model.state_dict(), ckpt)
            expected_sha = compute_file_sha256(ckpt)

            coord2 = FederatedServerCoordinator(model_type="lstm", num_rounds=1, checkpoint_dir=tmpdir)
            sd = torch.load(ckpt, map_location="cpu", weights_only=True)
            coord2.global_model.load_state_dict(sd, strict=True)
            self.assertEqual(compute_file_sha256(ckpt), expected_sha)
            first_param = next(coord2.global_model.parameters())
            self.assertAlmostEqual(float(first_param.mean().item()), 0.123, places=5)
