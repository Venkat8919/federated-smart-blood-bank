"""
Comprehensive Audit & Reproducibility Tests for Explainable AI (SHAP & Integrated Gradients).

Verifies:
1. TreeSHAP efficiency axiom across ALL 7 horizons and multiple scenarios against
   actual XGBoost estimator predictions.
2. TreeSHAP global feature importance cache keying (respects sample_size), monotonicity,
   and sample-wide completeness metrics.
3. Integrated Gradients (Gauss-Legendre 256-step batched quadrature) completeness error,
   convergence vs legacy 32-step right-Riemann sum, baseline selection modes, and exact
   match to loaded PyTorch model outputs across fedavg_lstm, lstm, and gru.
4. Strict input validation (NaN/Inf, wrong feature dim, invalid horizon/quadrature/baseline).
5. Deterministic reproducibility across repeated TreeSHAP and IG runs.
6. API endpoints for both XGBoost and LSTM/FedAvg-LSTM local & global explanations,
   including parameter validation and model artifact hash traceability.
"""

import uuid
import numpy as np
import torch
from django.test import Client, TestCase
from rest_framework import status

from ml.explainability.lstm_explainer import LSTMIntegratedGradientsExplainer
from ml.explainability.shap_explainer import BloodDemandShapExplainer
from ml.models.inference import BloodDemandPredictor
from users.models import CustomUser


class XaiTreeShapAuditTests(TestCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.explainer = BloodDemandShapExplainer.get_instance()

    def test_treeshap_matches_actual_xgboost_all_7_horizons(self):
        for day_idx in range(7):
            sample_df = self.explainer.background_df.sample(100, random_state=42)
            X = sample_df[self.explainer.feature_columns].values.astype(np.float32)
            # Compute shap_values BEFORE reading expected_value: SHAP's XGBoost TreeExplainer
            # updates expected_value to the exact tree base score on its first evaluation call.
            sv = self.explainer.explainers[day_idx].shap_values(X)
            ev = float(np.squeeze(self.explainer.explainers[day_idx].expected_value))
            preds = self.explainer.multi_model.estimators_[day_idx].predict(X)
            errs = np.abs(ev + np.sum(sv, axis=1, dtype=np.float64) - preds)
            self.assertLess(float(np.mean(errs)), 1e-5, f"Day {day_idx+1} mean error too high")
            self.assertLess(float(np.max(errs)), 1e-4, f"Day {day_idx+1} max error too high")

    def test_treeshap_local_explanation_reproducible_and_complete(self):
        r1 = self.explainer.explain_scenario(
            blood_bank_id="BB-METRO-01",
            blood_group="O+",
            blood_component="PRBC",
            horizon_day=1,
            surge_active=True,
            model_type="xgboost",
        )
        r2 = self.explainer.explain_scenario(
            blood_bank_id="BB-METRO-01",
            blood_group="O+",
            blood_component="PRBC",
            horizon_day=1,
            surge_active=True,
            model_type="xgboost",
        )
        self.assertTrue(r1["efficiency_axiom_verified"])
        self.assertLess(r1["efficiency_error"], 1e-4)
        self.assertAlmostEqual(
            r1["base_value_raw"] + r1["attribution_sum"],
            r1["raw_model_output"],
            places=4,
        )
        self.assertEqual(r1["all_features_count"], 62)
        self.assertEqual(r1["top_features"], r2["top_features"])
        self.assertEqual(r1["efficiency_error"], r2["efficiency_error"])

    def test_global_importance_cache_respects_sample_size_and_reports_errors(self):
        g1 = self.explainer.get_global_feature_importance(horizon_day=1, sample_size=100)
        g2 = self.explainer.get_global_feature_importance(horizon_day=1, sample_size=250)
        self.assertEqual(g1["sample_size_evaluated"], 100)
        self.assertEqual(g2["sample_size_evaluated"], 250)
        self.assertTrue(g2["efficiency_axiom_verified"])
        self.assertLess(g2["max_efficiency_error"], 1e-4)
        rel_sum = sum(f["relative_importance"] for f in g2["all_features"])
        self.assertAlmostEqual(rel_sum, 1.0, places=2)

    def test_global_importance_rejects_invalid_horizon(self):
        with self.assertRaises(ValueError):
            self.explainer.get_global_feature_importance(horizon_day=8)
        with self.assertRaises(ValueError):
            self.explainer.get_global_feature_importance(horizon_day=0)


class XaiIntegratedGradientsAuditTests(TestCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.predictor = BloodDemandPredictor()

    def test_ig_matches_actual_model_output_and_low_completeness_error(self):
        cases = [
            ("fedavg_lstm", "BB-METRO-01", "O+", "PRBC", 1),
            ("fedavg_lstm", "BB-METRO-01", "O+", "PRBC", 7),
            ("lstm", "BB-HERITAGE-02", "B+", "PLATELETS", 1),
            ("gru", "BB-METRO-01", "O+", "PRBC", 7),
        ]
        for model_type, bank, grp, comp, day in cases:
            expl = LSTMIntegratedGradientsExplainer(predictor=self.predictor, model_type=model_type)
            seq_w = self.predictor._resolve_series(bank, grp, comp)[0]
            res = expl.explain_sequence(seq_w, horizon_day=day, blood_group=grp, blood_component=comp, bank_name=bank)

            # Verify raw prediction matches direct forward pass on the exact same tensor
            x = torch.from_numpy(seq_w.astype(np.float32)).unsqueeze(0)
            with torch.no_grad():
                direct_scaled = float(expl.model(x)[0, day - 1].item())
            direct_units = direct_scaled * self.predictor.target_std + self.predictor.target_mean
            self.assertAlmostEqual(res["raw_model_output"], direct_units, places=4)

            # Completeness check (no artificial clamping)
            self.assertTrue(
                res["efficiency_axiom_verified"],
                f"{model_type} {bank} {grp} {comp} D{day} failed completeness: err={res['efficiency_error']}",
            )
            self.assertLess(res["efficiency_error"], 0.05)
            self.assertLess(res["relative_efficiency_error"], 0.02)
            self.assertEqual(res["quadrature_method"], "gauss_legendre")
            self.assertIn(res["integration_steps"], (256, 512))
            self.assertTrue(res["model_artifact_sha256"])

    def test_ig_quadrature_improves_over_legacy_riemann_32(self):
        # 1. Verify against the preserved legacy pre-leak-free GRU checkpoint (exact >0.5 and >50x check)
        from ml.models.gru import DemandGRU
        import torch

        legacy_expl = LSTMIntegratedGradientsExplainer(predictor=self.predictor, model_type="gru")
        legacy_gru_path = self.predictor.checkpoints_dir + "/gru_model.pt"
        legacy_model = DemandGRU(input_dim=len(self.predictor.feature_cols), hidden_dim=48, num_layers=2, output_dim=7)
        legacy_model.load_state_dict(torch.load(legacy_gru_path, map_location="cpu", weights_only=True), strict=True)
        legacy_model.eval()
        legacy_expl.model = legacy_model

        seq_w = self.predictor._resolve_series("BB-METRO-01", "O+", "PRBC")[0]
        legacy_old = legacy_expl.explain_sequence(
            seq_w, horizon_day=7, steps=32, quadrature="riemann_right", auto_refine=False
        )
        legacy_new = legacy_expl.explain_sequence(
            seq_w, horizon_day=7, steps=256, quadrature="gauss_legendre", auto_refine=False
        )
        self.assertGreater(legacy_old["efficiency_error"], 0.5)
        self.assertLess(legacy_new["efficiency_error"], legacy_old["efficiency_error"] / 50.0)
        self.assertFalse(legacy_old["efficiency_axiom_verified"])
        self.assertTrue(legacy_new["efficiency_axiom_verified"])

        # 2. Verify active leak-free GRU checkpoint also achieves >=10x lower error with Gauss-Legendre
        active_expl = LSTMIntegratedGradientsExplainer(predictor=self.predictor, model_type="gru")
        active_old = active_expl.explain_sequence(
            seq_w, horizon_day=7, steps=32, quadrature="riemann_right", auto_refine=False
        )
        active_new = active_expl.explain_sequence(
            seq_w, horizon_day=7, steps=256, quadrature="gauss_legendre", auto_refine=False
        )
        self.assertLess(active_new["efficiency_error"], active_old["efficiency_error"] / 10.0)
        self.assertTrue(active_new["efficiency_axiom_verified"])

    def test_ig_baseline_modes_and_reproducibility(self):
        expl = LSTMIntegratedGradientsExplainer(predictor=self.predictor, model_type="fedavg_lstm")
        seq_w = self.predictor._resolve_series("BB-METRO-01", "O+", "PRBC")[0]

        r1 = expl.explain_sequence(seq_w, horizon_day=1, baseline_mode="conditional_binary_fixed")
        r2 = expl.explain_sequence(seq_w, horizon_day=1, baseline_mode="conditional_binary_fixed")
        self.assertEqual(r1["top_features"], r2["top_features"])
        self.assertEqual(r1["efficiency_error"], r2["efficiency_error"])

        r_id = expl.explain_sequence(seq_w, horizon_day=1, baseline_mode="identity_fixed")
        r_zero = expl.explain_sequence(seq_w, horizon_day=1, baseline_mode="zero")
        self.assertTrue(r_id["efficiency_axiom_verified"])
        self.assertTrue(r_zero["efficiency_axiom_verified"])
        self.assertNotEqual(r_id["baseline_description"], r_zero["baseline_description"])

    def test_ig_global_feature_importance_and_input_validation(self):
        expl = LSTMIntegratedGradientsExplainer(predictor=self.predictor, model_type="fedavg_lstm")
        g = expl.get_global_feature_importance(horizon_day=1, steps=128, max_series=6)
        self.assertEqual(g["explainer_type"], "INTEGRATED_GRADIENTS")
        self.assertEqual(g["sample_size_evaluated"], 6)
        self.assertLess(g["max_efficiency_error"], 0.05)
        for i in range(len(g["top_features"]) - 1):
            self.assertGreaterEqual(
                g["top_features"][i]["mean_abs_shap"],
                g["top_features"][i + 1]["mean_abs_shap"],
            )

        seq_w = self.predictor._resolve_series("BB-METRO-01", "O+", "PRBC")[0].copy()
        seq_bad = seq_w.copy()
        seq_bad[0, 0] = np.nan
        with self.assertRaises(ValueError):
            expl.explain_sequence(seq_bad)
        with self.assertRaises(ValueError):
            expl.explain_sequence(seq_w[:, :-1])
        with self.assertRaises(ValueError):
            expl.explain_sequence(seq_w, quadrature="invalid_method")
        with self.assertRaises(ValueError):
            expl.explain_sequence(seq_w, baseline_mode="invalid_mode")


class XaiApiIntegrationTests(TestCase):
    def setUp(self):
        self.client = Client()
        self.user = CustomUser.objects.create_user(
            username=f"xai_api_{uuid.uuid4().hex[:6]}",
            email=f"xai_{uuid.uuid4().hex[:4]}@bloodbank.org",
            password="Password@123!",
            role="BANK_ADMIN",
        )
        self.client.force_login(self.user)

    def test_api_global_supports_xgboost_and_fedavg_lstm_and_rejects_bad_horizon(self):
        r_bad = self.client.get("/api/v1/analytics/explainability/global/?horizon_day=15")
        self.assertEqual(r_bad.status_code, status.HTTP_400_BAD_REQUEST)

        r_xgb = self.client.get("/api/v1/analytics/explainability/global/?horizon_day=1&model_type=xgboost")
        self.assertEqual(r_xgb.status_code, status.HTTP_200_OK)
        self.assertEqual(r_xgb.json()["explainer_type"], "TREE_EXPLAINER")
        self.assertIn("max_efficiency_error", r_xgb.json())

        r_ig = self.client.get("/api/v1/analytics/explainability/global/?horizon_day=1&model_type=fedavg_lstm")
        self.assertEqual(r_ig.status_code, status.HTTP_200_OK)
        self.assertEqual(r_ig.json()["explainer_type"], "INTEGRATED_GRADIENTS")
        self.assertEqual(r_ig.json()["model_type"], "FEDAVG_LSTM")

    def test_api_individual_fedavg_lstm_returns_completeness_metadata(self):
        r = self.client.post(
            "/api/v1/analytics/explainability/individual/",
            data={
                "blood_bank_id": "BB-METRO-01",
                "blood_group": "O+",
                "blood_component": "PRBC",
                "horizon_day": 1,
                "model_type": "fedavg_lstm",
                "ig_steps": 256,
                "ig_quadrature": "gauss_legendre",
            },
            content_type="application/json",
        )
        self.assertEqual(r.status_code, status.HTTP_200_OK)
        d = r.json()
        self.assertEqual(d["explainer_type"], "INTEGRATED_GRADIENTS")
        self.assertTrue(d["efficiency_axiom_verified"])
        self.assertLess(d["efficiency_error"], 0.05)
        self.assertEqual(d["quadrature_method"], "gauss_legendre")
        self.assertIn("relative_efficiency_error", d)
        self.assertIn("model_artifact_sha256", d)

        r_bad_q = self.client.post(
            "/api/v1/analytics/explainability/individual/",
            data={"model_type": "fedavg_lstm", "ig_quadrature": "bad_rule"},
            content_type="application/json",
        )
        self.assertEqual(r_bad_q.status_code, status.HTTP_400_BAD_REQUEST)
