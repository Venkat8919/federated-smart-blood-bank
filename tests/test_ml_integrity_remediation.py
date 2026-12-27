"""
ML Integrity Remediation Regression Suite.

Tests:
1. Checkpoint integrity, versioning, archiving (never deletes), architecture & NaN/Inf checks,
   incomplete-run blocking, degraded-run blocking, SHA-256 restore verification, and active
   global_fedavg_lstm.pt provenance verification.
2. Preprocessing anti-leakage: TrainingImputer fit-on-train-only, zero .bfill() leakage,
   zero cross-series occupancy leakage, adversarial future-perturbation invariance,
   no target fallback in stockout_risk_index, and consistent one-hot schemas across splits.
3. Live forecast verification: finite, non-flat, non-hardcoded 7-day forecasts across
   fedavg_lstm, lstm, gru, and xgboost, plus NaN checkpoint rejection at inference time.
"""

import json
import os
import shutil
import tempfile
import unittest
from pathlib import Path

import numpy as np
import pandas as pd
import torch

from federated.server.server import (
    FederatedServerCoordinator,
    compute_file_sha256,
    verify_state_dict_for_model,
)
from ml.models.inference import BloodDemandPredictor
from ml.models.lstm import DemandLSTM
from ml.preprocessing.pipeline import (
    TrainingImputer,
    engineer_autoregressive_features,
    engineer_temporal_and_clinical_features,
    run_leak_free_preprocessing,
)
from ml.preprocessing.synthetic_generator import generate_synthetic_dataset


REPO_ROOT = Path(__file__).resolve().parents[1]


class CheckpointIntegrityTests(unittest.TestCase):
    def setUp(self):
        self.tmp_dir = tempfile.mkdtemp(prefix="ckpt_integrity_")
        self.server = FederatedServerCoordinator(
            model_type="lstm",
            input_dim=62,
            output_dim=7,
            num_rounds=4,
            checkpoint_dir=self.tmp_dir,
            test_data_path=str(REPO_ROOT / "ml" / "data" / "processed" / "test.csv"),
            metadata_path=str(REPO_ROOT / "ml" / "data" / "processed" / "metadata.json"),
        )
        self.good_ckpt = str(REPO_ROOT / "federated" / "checkpoints" / "phase3_fedavg_lstm_full.pt")
        self.p3_exp = json.loads(
            (REPO_ROOT / "federated" / "simulation" / "phase3_experiments.json").read_text()
        )["federated_full_3of3"]

    def tearDown(self):
        shutil.rmtree(self.tmp_dir, ignore_errors=True)

    def test_incomplete_and_degraded_runs_cannot_overwrite_active_checkpoint(self):
        # 1. Promote verified checkpoint as initial active model
        good_sd = torch.load(self.good_ckpt, map_location="cpu", weights_only=True)
        self.server.global_model.load_state_dict(good_sd, strict=True)
        good_metrics = self.server.evaluate_global_model()
        self.server.save_global_checkpoint(
            server_round=4,
            metrics=good_metrics,
            total_rounds=4,
            provenance={"run": "verified_baseline"},
        )
        active_path = os.path.join(self.tmp_dir, "global_fedavg_lstm.pt")
        baseline_sha = compute_file_sha256(active_path)
        self.assertTrue(self.server.last_save_result["promoted"])

        # 2. Incomplete training run (round 1 of 10) must NOT overwrite active model
        # even if spoofed metrics claim lower MAE
        self.server.global_model.load_state_dict(
            DemandLSTM(input_dim=62, hidden_dim=64, num_layers=2, output_dim=7).state_dict()
        )
        self.server.save_global_checkpoint(
            server_round=1,
            metrics={"test_loss": 0.01, "test_mae": 0.1, "test_rmse": 0.2, "test_wape": 2.0},
            total_rounds=10,
            provenance={"run": "incomplete_r1"},
        )
        self.assertFalse(self.server.last_save_result["promoted"])
        self.assertEqual(compute_file_sha256(active_path), baseline_sha)
        self.assertTrue(os.path.exists(self.server.last_save_result["versioned_path"]))

        # 3. Complete but degraded run (higher MAE/WAPE) must NOT overwrite active model
        degraded_metrics = self.server.evaluate_global_model()
        self.assertGreater(degraded_metrics["test_mae"], good_metrics["test_mae"])
        self.server.save_global_checkpoint(
            server_round=10,
            metrics=degraded_metrics,
            total_rounds=10,
            provenance={"run": "degraded_complete"},
        )
        self.assertFalse(self.server.last_save_result["promoted"])
        self.assertEqual(compute_file_sha256(active_path), baseline_sha)

        # 4. Registry records all 3 attempts without deleting any versioned snapshots
        registry = json.loads((Path(self.tmp_dir) / "checkpoint_registry.json").read_text())
        self.assertEqual(len(registry), 3)
        for entry in registry:
            self.assertTrue(os.path.exists(entry["versioned_path"]))

    def test_better_checkpoint_promotes_and_archives_previous_active(self):
        # First install a degraded checkpoint as active (no existing active)
        degraded_model = DemandLSTM(input_dim=62, hidden_dim=64, num_layers=2, output_dim=7)
        self.server.global_model.load_state_dict(degraded_model.state_dict())
        bad_metrics = self.server.evaluate_global_model()
        self.server.save_global_checkpoint(server_round=1, metrics=bad_metrics, total_rounds=1)
        active_path = os.path.join(self.tmp_dir, "global_fedavg_lstm.pt")
        bad_sha = compute_file_sha256(active_path)

        # Restore verified Phase 3 checkpoint -> must promote & archive prior active
        restore_res = self.server.restore_verified_checkpoint(
            source_path=self.good_ckpt,
            expected_sha256=self.p3_exp["checkpoint_sha256"],
            server_round=4,
            provenance={"source": "phase3_fedavg_lstm_full"},
        )
        self.assertTrue(restore_res["promoted"])
        self.assertEqual(compute_file_sha256(active_path), self.p3_exp["checkpoint_sha256"])
        self.assertIsNotNone(restore_res["archived_path"])
        self.assertTrue(os.path.exists(restore_res["archived_path"]))
        self.assertEqual(compute_file_sha256(restore_res["archived_path"]), bad_sha)

        # Wrong expected SHA-256 must fail closed
        with self.assertRaises(ValueError):
            self.server.restore_verified_checkpoint(
                source_path=self.good_ckpt,
                expected_sha256="0" * 64,
                server_round=4,
            )

    def test_architecture_mismatch_nan_weights_and_missing_metrics_rejected(self):
        ref = DemandLSTM(input_dim=62, hidden_dim=64, num_layers=2, output_dim=7)
        wrong_shape = DemandLSTM(input_dim=62, hidden_dim=32, num_layers=2, output_dim=7).state_dict()
        with self.assertRaises(ValueError):
            verify_state_dict_for_model(wrong_shape, ref)

        missing_key = ref.state_dict()
        missing_key.pop(next(iter(missing_key)))
        with self.assertRaises(ValueError):
            verify_state_dict_for_model(missing_key, ref)

        nan_sd = ref.state_dict()
        first_key = next(iter(nan_sd))
        nan_sd[first_key] = nan_sd[first_key].clone()
        nan_sd[first_key].view(-1)[0] = float("nan")
        with self.assertRaises(ValueError):
            verify_state_dict_for_model(nan_sd, ref)

        # Missing / non-finite metrics rejected
        with self.assertRaises(ValueError):
            self.server.save_global_checkpoint(
                server_round=1,
                metrics={"test_mae": float("nan"), "test_rmse": 1.0, "test_wape": 10.0},
                total_rounds=1,
            )
        with self.assertRaises(ValueError):
            self.server.save_global_checkpoint(server_round=1, metrics={}, total_rounds=1)

    def test_active_global_checkpoint_has_verified_provenance_and_archive_preserved(self):
        ckpt_dir = REPO_ROOT / "federated" / "checkpoints"
        active_pt = ckpt_dir / "global_fedavg_lstm.pt"
        active_meta = ckpt_dir / "global_fedavg_lstm_meta.json"
        self.assertTrue(active_pt.exists())
        self.assertTrue(active_meta.exists())

        meta = json.loads(active_meta.read_text())
        self.assertEqual(meta["sha256"], compute_file_sha256(str(active_pt)))
        self.assertTrue(meta["training_completed"])
        self.assertGreater(meta["server_round"], 1)
        self.assertLess(meta["metrics"]["test_mae"], 1.8)
        self.assertLess(meta["metrics"]["test_wape"], 50.0)

        # Verify previous degraded Round 1 checkpoint was archived, never deleted
        archive_dir = ckpt_dir / "archive"
        self.assertTrue(archive_dir.exists())
        archived_pts = list(archive_dir.glob("*.pt"))
        self.assertGreaterEqual(len(archived_pts), 1)
        archived_shas = {compute_file_sha256(str(p)) for p in archived_pts}
        self.assertIn("996db8fc7abe3c5c1086204298b2b8fe481736dd6c80f84b8c80e7f2fa8404ab", archived_shas)

        # Verify Phase 3 originals remain untouched
        self.assertTrue((ckpt_dir / "phase3_fedavg_lstm_full.pt").exists())
        self.assertTrue((ckpt_dir / "phase3_fedavg_lstm_dropout.pt").exists())


class PreprocessingAntiLeakageTests(unittest.TestCase):
    def test_unfitted_imputer_raises_runtime_error(self):
        imp = TrainingImputer()
        df = generate_synthetic_dataset(
            start_date="2025-01-01", end_date="2025-02-15", random_seed=7, inject_missingness=True
        )
        with self.assertRaises(RuntimeError):
            imp.transform(df)

    def test_no_future_leakage_under_adversarial_val_test_perturbation(self):
        base = generate_synthetic_dataset(
            start_date="2025-01-01",
            end_date="2026-10-31",
            random_seed=99,
            inject_missingness=True,
        )
        train_a, val_a, test_a, imp_a = run_leak_free_preprocessing(
            base, train_cutoff="2026-04-01", val_cutoff="2026-08-01", drop_warmup=True
        )

        # Dramatically corrupt future val/test observations
        perturbed = base.copy()
        perturbed["date"] = pd.to_datetime(perturbed["date"])
        future_mask = perturbed["date"] >= "2026-04-01"
        perturbed.loc[future_mask & perturbed["daily_supply_units"].notna(), "daily_supply_units"] = 1_000_000.0
        perturbed.loc[
            future_mask & perturbed["hospital_bed_occupancy_rate"].notna(), "hospital_bed_occupancy_rate"
        ] = 999.0

        train_b, val_b, test_b, imp_b = run_leak_free_preprocessing(
            perturbed, train_cutoff="2026-04-01", val_cutoff="2026-08-01", drop_warmup=True
        )

        # Imputer statistics MUST be bit-for-bit identical
        self.assertEqual(imp_a.supply_global_median, imp_b.supply_global_median)
        self.assertEqual(imp_a.occupancy_global_median, imp_b.occupancy_global_median)
        pd.testing.assert_series_equal(imp_a.supply_group_medians, imp_b.supply_group_medians)

        # Entire training split MUST be bit-for-bit identical
        pd.testing.assert_frame_equal(train_a, train_b)

        # Missing supply rows in val/test MUST still be imputed with identical train-only medians
        raw_te = base[pd.to_datetime(base["date"]) >= "2026-08-01"].copy()
        raw_te_miss_ids = set(raw_te.loc[raw_te["daily_supply_units"].isna(), "record_id"])
        te_a_miss = test_a[test_a["record_id"].isin(raw_te_miss_ids)].sort_values("record_id")
        te_b_miss = test_b[test_b["record_id"].isin(raw_te_miss_ids)].sort_values("record_id")
        np.testing.assert_array_equal(
            te_a_miss["daily_supply_units"].values, te_b_miss["daily_supply_units"].values
        )

        # Zero NaNs and identical column schemas across all 3 splits
        self.assertEqual(list(train_a.columns), list(val_a.columns))
        self.assertEqual(list(train_a.columns), list(test_a.columns))
        self.assertEqual(train_a.isna().sum().sum(), 0)
        self.assertEqual(val_a.isna().sum().sum(), 0)
        self.assertEqual(test_a.isna().sum().sum(), 0)

    def test_no_bfill_and_no_cross_series_occupancy_leakage(self):
        # Day 0 has NaN occupancy; Day 1 has 0.99. Train median across observed rows is (0.50+0.99)/2=0.745.
        # Under buggy .bfill(), Day 0 would become 0.99 (future leakage!).
        df = pd.DataFrame({
            "date": ["2025-01-01", "2025-01-02", "2025-01-03", "2025-01-01", "2025-01-02", "2025-01-03"],
            "blood_bank_id": ["BB-1"] * 6,
            "blood_group": ["O+", "O+", "O+", "A+", "A+", "A+"],
            "blood_component": ["PRBC"] * 6,
            "day_of_week": [2, 3, 4, 2, 3, 4],
            "daily_supply_units": [10.0, np.nan, 10.0, 20.0, 20.0, 20.0],
            "hospital_bed_occupancy_rate": [np.nan, 0.99, 0.50, np.nan, 0.99, 0.50],
        })
        imp = TrainingImputer().fit(df)
        out = imp.transform(df)
        day0_occ = out.loc[out["date"] == "2025-01-01", "hospital_bed_occupancy_rate"].unique()
        self.assertEqual(len(day0_occ), 1)
        self.assertNotAlmostEqual(float(day0_occ[0]), 0.99, places=4)
        self.assertAlmostEqual(float(day0_occ[0]), 0.745, places=4)

    def test_stockout_risk_index_does_not_use_current_target_during_warmup(self):
        df = generate_synthetic_dataset(
            start_date="2025-01-01", end_date="2025-01-10", random_seed=5, inject_missingness=False
        )
        df = engineer_autoregressive_features(df)
        df_a = engineer_temporal_and_clinical_features(df)

        df_mod = df.copy()
        df_mod["daily_demand_units"] = df_mod["daily_demand_units"] + 9999.0
        df_b = engineer_temporal_and_clinical_features(df_mod)

        # Compare rows where roll_mean_7d is NaN (warmup) and demand_lag_1 is present
        mask = df_a["roll_mean_7d"].isna() & df_a["demand_lag_1"].notna()
        self.assertGreater(mask.sum(), 0)
        np.testing.assert_allclose(
            df_a.loc[mask, "stockout_risk_index"].values,
            df_b.loc[mask, "stockout_risk_index"].values,
            rtol=0,
            atol=1e-12,
        )


class ForecastIntegrityTests(unittest.TestCase):
    def test_7day_forecasts_are_finite_non_flat_and_not_hardcoded(self):
        pred = BloodDemandPredictor()
        totals = {}
        for mt in ("fedavg_lstm", "lstm", "gru", "xgboost"):
            out_opos = pred.predict("BB-METRO-01", "O+", "PRBC", horizon_days=7, model_type=mt, reference_date="2026-11-20")
            out_abneg = pred.predict("BB-METRO-01", "AB-", "PRBC", horizon_days=7, model_type=mt, reference_date="2026-11-20")
            vals_opos = np.array([d["predicted_float"] for d in out_opos["daily_forecasts"]], dtype=float)
            self.assertEqual(len(vals_opos), 7)
            self.assertTrue(np.all(np.isfinite(vals_opos)))
            self.assertTrue(np.all(vals_opos >= 0.0))
            # Must not be flat / constant across the 7-day weekday-weekend cycle
            self.assertGreater(float(np.std(vals_opos)), 3.0, msg=f"{mt} forecast appears flat: {vals_opos}")
            self.assertGreater(float(np.max(vals_opos) - np.min(vals_opos)), 10.0, msg=f"{mt} low spread: {vals_opos}")
            # Must respond to blood group prevalence (O+ demand > AB- demand)
            self.assertGreater(out_opos["total_predicted_float"], out_abneg["total_predicted_float"])
            totals[mt] = out_opos["total_predicted_float"]

        # Distinct trained architectures must not return identical hardcoded numbers
        self.assertEqual(len(set(round(v, 3) for v in totals.values())), 4)

    def test_inference_rejects_nan_checkpoint(self):
        tmp_dir = tempfile.mkdtemp(prefix="nan_ckpt_")
        try:
            src = REPO_ROOT / "federated" / "checkpoints" / "global_fedavg_lstm.pt"
            sd = torch.load(str(src), map_location="cpu", weights_only=True)
            k = next(iter(sd))
            sd[k] = sd[k].clone()
            sd[k].view(-1)[0] = float("nan")
            torch.save(sd, os.path.join(tmp_dir, "global_fedavg_lstm.pt"))

            pred = BloodDemandPredictor(federated_checkpoints_dir=tmp_dir)
            with self.assertRaises(ValueError):
                pred._get_or_load_model("fedavg_lstm")
        finally:
            shutil.rmtree(tmp_dir, ignore_errors=True)


if __name__ == "__main__":
    unittest.main()
