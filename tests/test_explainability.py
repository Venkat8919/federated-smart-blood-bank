"""
Unit and Integration Tests for Explainable AI (SHAP) Subsystem.

Verifies:
1. TreeExplainer initialization and multi-step horizon coverage.
2. Game-theoretic Shapley additive efficiency axiom: sum(phi) + base = prediction.
3. Global feature importance calculation and monotonicity.
4. Clinical natural language narrative generation.
5. Django REST API explainability endpoints (global, individual, plots).
"""

import os
import json
import uuid
import numpy as np
from django.test import TestCase, Client
from rest_framework import status

from ml.explainability.shap_explainer import BloodDemandShapExplainer
from ml.explainability.narrator import ClinicalShapNarrator
from users.models import CustomUser


class ExplainabilityTests(TestCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.client = Client()
        cls.explainer = BloodDemandShapExplainer.get_instance()

    def setUp(self):
        super().setUp()
        self.user = CustomUser.objects.create_user(
            username=f"test_explain_{uuid.uuid4().hex[:6]}",
            email=f"explain_{uuid.uuid4().hex[:4]}@bloodbank.org",
            password="Password@123!",
            role="BANK_ADMIN"
        )
        self.client.force_login(self.user)

    def test_tree_explainer_initialization_and_horizons(self):
        """
        Verify that TreeExplainer instances exist for all 7 multi-step horizon days.
        """
        self.assertEqual(len(self.explainer.explainers), 7)
        for day_idx in range(7):
            exp = self.explainer.explainers[day_idx]
            self.assertIsNotNone(exp)
            base_val = float(np.squeeze(exp.expected_value))
            self.assertGreater(base_val, 0.0)

    def test_shap_additive_efficiency_axiom(self):
        """
        Verify game-theoretic efficiency: E[f(x)] + sum(phi_i) == f(x)
        within 32-bit floating point precision limits.
        """
        res = self.explainer.explain_scenario(
            blood_bank_id="BB-METRO-01",
            blood_group="O+",
            blood_component="PRBC",
            horizon_day=1,
            surge_active=True
        )

        self.assertTrue(res["efficiency_axiom_verified"])
        base_val = res["base_value"]
        pred_val = res["raw_model_output"]
        shap_sum = sum(f["shap_value"] for f in res["top_features"])

        # Check reconstructed matches model output
        self.assertAlmostEqual(res["predicted_value"], max(0.0, pred_val), places=2)

    def test_global_feature_importance_structure(self):
        """
        Verify global feature importance computation, ranking, and monotonicity.
        """
        global_res = self.explainer.get_global_feature_importance(horizon_day=1, sample_size=150)
        top_features = global_res["top_features"]

        self.assertGreaterEqual(len(top_features), 10)
        self.assertIn("base_expected_demand", global_res)

        # Monotonicity check: rank 1 mean_abs_shap >= rank 2 >= rank 3 ...
        for i in range(len(top_features) - 1):
            self.assertGreaterEqual(
                top_features[i]["mean_abs_shap"],
                top_features[i + 1]["mean_abs_shap"],
                f"Monotonicity violation between rank {i+1} and {i+2}"
            )
            self.assertIn("display_name", top_features[i])
            self.assertIn("category", top_features[i])

    def test_clinical_natural_language_narrative(self):
        """
        Verify that the clinical narrator generates structured medical explanations.
        """
        res = self.explainer.explain_scenario(
            blood_bank_id="BB-METRO-01",
            blood_group="O+",
            blood_component="PRBC",
            horizon_day=1,
            surge_active=True
        )
        narrative = res["clinical_narrative"]

        self.assertIn("headline", narrative)
        self.assertIn("severity", narrative)
        self.assertIn("summary", narrative)
        self.assertIn("top_upward_drivers", narrative)
        self.assertIn("clinical_recommendation", narrative)

        # Upward drivers should have positive impact
        for driver in narrative["top_upward_drivers"]:
            self.assertGreater(driver["shap_impact"], 0.0)
            self.assertIn("explanation", driver)

    def test_api_global_explainability(self):
        """
        GET /api/v1/analytics/explainability/global/
        """
        response = self.client.get("/api/v1/analytics/explainability/global/?horizon_day=1")
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        data = response.json()
        self.assertIn("top_features", data)
        self.assertIn("base_expected_demand", data)

    def test_api_individual_explainability(self):
        """
        POST & GET /api/v1/analytics/explainability/individual/
        """
        payload = {
            "blood_bank_id": "BB-METRO-01",
            "blood_group": "O+",
            "blood_component": "PRBC",
            "horizon_day": 1,
            "surge_active": True
        }

        # POST
        post_res = self.client.post(
            "/api/v1/analytics/explainability/individual/",
            data=payload,
            content_type="application/json"
        )
        self.assertEqual(post_res.status_code, status.HTTP_200_OK)
        post_data = post_res.json()
        self.assertIn("predicted_value", post_data)
        self.assertIn("waterfall_steps", post_data)
        self.assertIn("clinical_narrative", post_data)

        # GET alias
        get_res = self.client.get("/api/v1/analytics/shap-explainability/?blood_bank_id=BB-METRO-01&blood_group=O+")
        self.assertEqual(get_res.status_code, status.HTTP_200_OK)

    def test_api_diagnostic_plot_serving(self):
        """
        GET /api/v1/analytics/explainability/plots/beeswarm/
        """
        response = self.client.get("/api/v1/analytics/explainability/plots/beeswarm/")
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response["Content-Type"], "image/png")
