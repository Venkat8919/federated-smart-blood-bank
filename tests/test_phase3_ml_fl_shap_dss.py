"""
Phase 3 Regression Suite: Real ML Inference, Multi-Horizon Rollout, Flower FL,
SHAP Scaling/Sign/LSTM Attribution, Database Persistence & Forecast-Aware DSS.
"""

import uuid
from datetime import datetime, timedelta, timezone

import numpy as np
import torch
from django.test import Client, TestCase
from rest_framework import status

from analytics.models import (
    DemandForecastRecord,
    DSSRecommendationRecord,
    FederatedExperimentRun,
    MLModelVersion,
    SHAPExplanationLog,
)
from analytics.services import DemandPredictionService, ExplainabilityService
from blood_transfers.models import BloodBankLocation, ShortageReport
from blood_transfers.services import TransferService
from common.models import BloodGroup, ComponentType, TestResult, UnitStatus, UrgencyLevel, UserRole
from donations.models import DonationRecord
from donors.models import Donor
from federated.clients.blood_bank_client import BloodBankFlowerClient
from federated.clients.privacy_verifier import ParameterPrivacyAuditor
from federated.strategy.weighted_fedavg import WeightedFedAvg
from flwr.common import Code, FitRes, Status, ndarrays_to_parameters, parameters_to_ndarrays
from hospitals.models import BloodBank, StorageUnit
from inventory.models import BloodComponentType, BloodUnit, InfectiousTestRecord
from inventory.monitoring import InventoryMonitoringService
from ml.evaluation.metrics import compute_mape, compute_r2, evaluate_forecast
from ml.explainability.lstm_explainer import LSTMIntegratedGradientsExplainer
from ml.explainability.narrator import FEATURE_METADATA, ClinicalShapNarrator
from ml.explainability.shap_explainer import BloodDemandShapExplainer
from ml.models.inference import BloodDemandPredictor
from users.models import CustomUser


class Phase3MLFLSHAPDSSTestCase(TestCase):
    def setUp(self):
        self.client = Client()
        self.now = datetime.now(timezone.utc)
        self.password = "StrongP3Pass!2026"

        self.prbc, _ = BloodComponentType.objects.get_or_create(
            code=ComponentType.PACKED_RED_BLOOD_CELLS,
            defaults={
                "name": "Packed Red Blood Cells (PRBC)",
                "shelf_life_days": 42,
                "storage_temp_min": 2.0,
                "storage_temp_max": 6.0,
            },
        )
        self.bank_a = BloodBank.objects.create(
            name="Metro Central Test Bank",
            license_number="BB-METRO-01",
            contact_email="metro@p3.org",
            contact_phone="1112223333",
            address_line="1 Metro",
            city="Bengaluru",
            state="KA",
            postal_code="560001",
            latitude=12.9716,
            longitude=77.5946,
        )
        self.bank_b = BloodBank.objects.create(
            name="Heritage Regional Test Bank",
            license_number="BB-HERITAGE-02",
            contact_email="heritage@p3.org",
            contact_phone="4445556666",
            address_line="2 Heritage",
            city="Mysuru",
            state="KA",
            postal_code="570001",
            latitude=12.2958,
            longitude=76.6394,
        )
        self.storage_b = StorageUnit.objects.create(
            blood_bank=self.bank_b,
            unit_name="Heritage Cooler",
            target_temp_min=2.0,
            target_temp_max=6.0,
            capacity_units=100,
        )
        self.donor = Donor.objects.create(
            first_name="Test",
            last_name="Donor",
            national_id=f"P3D-{uuid.uuid4().hex[:6]}",
            date_of_birth="1990-01-01",
            gender="MALE",
            blood_group=BloodGroup.O_POSITIVE,
        )
        self.staff_a = CustomUser.objects.create_user(
            username="p3_staff",
            email="p3_staff@test.org",
            password=self.password,
            role=UserRole.BANK_STAFF,
            blood_bank=self.bank_a,
        )
        self.donor_user = CustomUser.objects.create_user(
            username="p3_donor",
            email="p3_donor@test.org",
            password=self.password,
            role=UserRole.DONOR,
        )

    def _auth_header(self, username):
        r = self.client.post(
            "/api/v1/auth/login/",
            data={"username": username, "password": self.password},
            content_type="application/json",
        )
        self.assertEqual(r.status_code, status.HTTP_200_OK)
        return {"HTTP_AUTHORIZATION": f"Bearer {r.json()['tokens']['access']}"}

    def _make_unit(self, bank, storage, group=BloodGroup.O_POSITIVE, days=25):
        don = DonationRecord.objects.create(
            donation_number=f"P3DN-{uuid.uuid4().hex[:8]}",
            donor=self.donor,
            blood_bank=bank,
            donation_type="VOLUNTARY",
            volume_ml=450,
        )
        unit = BloodUnit.objects.create(
            unit_barcode=f"P3U-{uuid.uuid4().hex[:8]}",
            donation_record=don,
            blood_bank=bank,
            storage_unit=storage,
            component_type=self.prbc,
            blood_group=group,
            status=UnitStatus.AVAILABLE,
            volume_ml=300,
            collection_date=self.now - timedelta(days=1),
            expiry_date=self.now + timedelta(days=days),
        )
        InfectiousTestRecord.objects.create(
            blood_unit=unit,
            hiv_test=TestResult.NON_REACTIVE,
            hbsag_test=TestResult.NON_REACTIVE,
            hcv_test=TestResult.NON_REACTIVE,
            syphilis_test=TestResult.NON_REACTIVE,
            malaria_test=TestResult.NON_REACTIVE,
            overall_safe=True,
        )
        return unit

    def test_all_checkpoints_load_with_sha256_and_gru_alignment(self):
        predictor = BloodDemandPredictor()
        for mt in ("fedavg_lstm", "lstm", "gru", "xgboost"):
            model = predictor._get_or_load_model(mt)
            self.assertIsNotNone(model)
            self.assertEqual(len(predictor.artifact_hashes[mt]), 64)

        # Ensure Flower client GRU hidden_dim matches centralized checkpoint (48)
        fl_gru_client = BloodBankFlowerClient(
            client_id="BB-METRO-01",
            bank_name="Metro",
            model_type="gru",
        )
        self.assertEqual(fl_gru_client.model.hidden_dim, 48)
        self.assertEqual(fl_gru_client.model.gru.hidden_size, 48)

    def test_horizons_7_14_30_produce_real_distinct_trajectories(self):
        predictor = BloodDemandPredictor()
        for h in (7, 14, 30):
            multi = predictor.predict_multi_model(
                blood_bank_id="BB-METRO-01",
                blood_group="O+",
                blood_component="PRBC",
                horizon_days=h,
                reference_date="2026-11-21",
            )
            for mt, res in multi.items():
                self.assertEqual(len(res["daily_forecasts"]), h)
                self.assertTrue(all(d["predicted_float"] >= 0.0 for d in res["daily_forecasts"]))
                if h > 7:
                    self.assertEqual(res["forecast_mode"], "ITERATIVE_AUTOREGRESSIVE_ROLLOUT")
                    self.assertEqual(res["daily_forecasts"][0]["rollout_step"], "DIRECT")
                    self.assertEqual(res["daily_forecasts"][7]["rollout_step"], "ITERATIVE_AUTOREGRESSIVE")
                else:
                    self.assertEqual(res["forecast_mode"], "DIRECT_7D")

            # Verify independent model outputs (not constant multiplier clones!)
            fed_vals = np.array([d["predicted_float"] for d in multi["fedavg_lstm"]["daily_forecasts"]])
            gru_vals = np.array([d["predicted_float"] for d in multi["gru"]["daily_forecasts"]])
            xgb_vals = np.array([d["predicted_float"] for d in multi["xgboost"]["daily_forecasts"]])
            self.assertFalse(np.allclose(fed_vals, gru_vals))
            self.assertFalse(np.allclose(fed_vals, xgb_vals))

    def test_invalid_inputs_rejected_by_predictor_and_api(self):
        predictor = BloodDemandPredictor()
        for bad_h in (0, -5, 31, 100):
            with self.assertRaises(ValueError):
                predictor.predict("BB-METRO-01", "O+", "PRBC", horizon_days=bad_h)
        with self.assertRaises(ValueError):
            predictor.predict("BB-METRO-01", "O+", "PRBC", model_type="bad_model")
        with self.assertRaises(ValueError):
            predictor.predict("BB-METRO-01", "Z+", "PRBC")
        with self.assertRaises(ValueError):
            predictor.predict("BB-METRO-01", "O+", "PLASMA_UNKNOWN")
        with self.assertRaises(ValueError):
            predictor.predict("BB-METRO-01", "O+", "PRBC", reference_date="not-a-date")

        hdr = self._auth_header("p3_staff")
        self.assertEqual(
            self.client.get("/api/v1/analytics/demand-prediction/?horizon_days=31", **hdr).status_code,
            status.HTTP_400_BAD_REQUEST,
        )
        self.assertEqual(
            self.client.get("/api/v1/analytics/demand-prediction/?model_type=fake", **hdr).status_code,
            status.HTTP_400_BAD_REQUEST,
        )
        self.assertEqual(
            self.client.post(
                "/api/v1/analytics/explainability/individual/",
                data={"model_type": "invalid_model"},
                content_type="application/json",
                **hdr,
            ).status_code,
            status.HTTP_400_BAD_REQUEST,
        )

    def test_metrics_mape_zero_safe_and_r2(self):
        y_true = np.array([0.0, 2.0, 4.0, 0.0])
        y_pred = np.array([1.0, 3.0, 2.0, 0.0])
        mape, valid_cnt = compute_mape(y_true, y_pred)
        self.assertEqual(valid_cnt, 2)
        self.assertAlmostEqual(mape, 50.0, places=3)

        none_mape, zero_cnt = compute_mape(np.zeros(3), np.ones(3))
        self.assertIsNone(none_mape)
        self.assertEqual(zero_cnt, 0)

        self.assertAlmostEqual(compute_r2(np.array([1, 2, 3]), np.array([1, 2, 3])), 1.0, places=4)
        ev = evaluate_forecast(y_true.reshape(2, 2), y_pred.reshape(2, 2))
        for k in ("mae", "rmse", "mape_percent", "mape_valid_count", "wape_percent", "r2_score"):
            self.assertIn(k, ev)

    def test_shap_scaling_raw_units_and_net_gap_lag1_sign(self):
        # Verify metadata sign matches pipeline definition: supply_lag_1 - demand_lag_1
        ng = FEATURE_METADATA["net_gap_lag1"]
        self.assertIn("surplus", ng["pos_text"].lower())
        self.assertIn("deficit", ng["neg_text"].lower())

        # Verify narrator prose reports surplus when raw net_gap_lag1 > 0
        nar = ClinicalShapNarrator.generate_narrative(
            blood_group="O+",
            blood_component="PRBC",
            bank_name="Metro",
            predicted_value=6.0,
            base_value=3.6,
            top_positive_features=[{"feature": "net_gap_lag1", "shap_value": 1.2, "raw_input_value": 3.0}],
            top_negative_features=[],
        )
        self.assertIn("surplus", nar["top_upward_drivers"][0]["explanation"].lower())
        self.assertNotIn("deficit", nar["top_upward_drivers"][0]["explanation"].lower())

        # Verify scenario perturbations are scaled via feature_scaler.pkl (NOT raw 10.0 SDs!)
        expl = BloodDemandShapExplainer.get_instance()
        res = expl.explain_scenario(
            blood_bank_id="BB-METRO-01",
            blood_group="O+",
            blood_component="PRBC",
            horizon_day=1,
            elective_surgeries=10,
            surge_active=True,
        )
        self.assertTrue(res["efficiency_axiom_verified"])
        self.assertLess(res["efficiency_error"], 1e-4)
        self.assertEqual(res["explainer_type"], "TREE_EXPLAINER")

        # Directly inspect scaled input value for scheduled_elective_surgeries=10
        s_pos = expl.scaled_pos["scheduled_elective_surgeries"]
        expected_scaled = (10.0 - expl._mean_vec[s_pos]) / expl._scale_vec[s_pos]
        self.assertNotAlmostEqual(expected_scaled, 10.0, places=1)
        # Verify scaled_input_value returned matches StandardScaler transform if feature in top 10
        elective_entries = [f for f in res["top_features"] if f["feature"] == "scheduled_elective_surgeries"]
        if elective_entries:
            self.assertAlmostEqual(elective_entries[0]["raw_input_value"], 10.0, places=2)
            self.assertAlmostEqual(elective_entries[0]["scaled_input_value"], expected_scaled, places=3)

    def test_lstm_integrated_gradients_matches_fedavg_lstm_output(self):
        predictor = BloodDemandPredictor()
        ig = LSTMIntegratedGradientsExplainer(predictor=predictor, model_type="fedavg_lstm")
        seq_w, _, _, _, _, _, _, _, _ = predictor._resolve_series("BB-METRO-01", "O+", "PRBC")
        fc = predictor.predict("BB-METRO-01", "O+", "PRBC", horizon_days=7, model_type="fedavg_lstm")
        expl = ig.explain_sequence(seq_w, horizon_day=1, steps=24)

        self.assertEqual(expl["explainer_type"], "INTEGRATED_GRADIENTS")
        self.assertEqual(expl["model_type"], "FEDAVG_LSTM")
        self.assertAlmostEqual(
            expl["predicted_value"],
            fc["daily_forecasts"][0]["predicted_float"],
            delta=0.05,
        )
        self.assertTrue(len(expl["top_features"]) == 10)

    def test_fedavg_aggregation_weight_change_privacy_and_dropout_quorum(self):
        # Fast synthetic micro-batches inside real WeightedFedAvg + ParameterPrivacyAuditor
        c1 = BloodBankFlowerClient("BB-METRO-01", "Metro", model_type="lstm")
        c2 = BloodBankFlowerClient("BB-HERITAGE-02", "Heritage", model_type="lstm")
        init_w = c1.get_parameters()
        audit = ParameterPrivacyAuditor.audit_parameter_payload(init_w, client_id="TEST-P3")
        self.assertEqual(audit["raw_clinical_records_count"], 0)
        self.assertEqual(len(audit["payload_sha256"]), 64)

        # Simulate real distinct client parameter updates & drop 3rd client (2/3 quorum)
        rng = np.random.default_rng(42)
        w1 = [p + (rng.normal(0, 0.01, size=p.shape).astype(np.float32)) for p in init_w]
        w2 = [p + (rng.normal(0, 0.02, size=p.shape).astype(np.float32)) for p in init_w]
        strategy = WeightedFedAvg(
            min_fit_clients=2,
            min_evaluate_clients=2,
            min_available_clients=2,
            initial_parameters=ndarrays_to_parameters(init_w),
        )
        results = [
            (None, FitRes(status=Status(Code.OK, "OK"), parameters=ndarrays_to_parameters(w1), num_examples=100, metrics={"client_id": "BB-METRO-01", "train_loss": 0.25, "bytes_sent": 1000, "bytes_received": 1000})),
            (None, FitRes(status=Status(Code.OK, "OK"), parameters=ndarrays_to_parameters(w2), num_examples=300, metrics={"client_id": "BB-HERITAGE-02", "train_loss": 0.15, "bytes_sent": 1000, "bytes_received": 1000})),
        ]
        agg_params, agg_metrics = strategy.aggregate_fit(
            server_round=1,
            results=results,
            failures=[ConnectionError("BB-APEX-03 dropped")],
        )
        self.assertIsNotNone(agg_params)
        agg_w = parameters_to_ndarrays(agg_params)

        # Verify exact weighted average: (100*w1 + 300*w2) / 400
        for aw, p1, p2, p0 in zip(agg_w, w1, w2, init_w):
            expected = (0.25 * p1 + 0.75 * p2).astype(np.float32)
            self.assertLess(float(np.max(np.abs(aw - expected))), 1e-5)
        delta_norm = sum(float(np.sum((a - b) ** 2)) for a, b in zip(agg_w, init_w)) ** 0.5
        self.assertGreater(delta_norm, 0.0)
        self.assertAlmostEqual(agg_metrics["train_loss"], 0.175, places=4)

    def test_api_persistence_and_traceability_rbac(self):
        hdr_staff = self._auth_header("p3_staff")
        hdr_donor = self._auth_header("p3_donor")

        # Forecast persists MLModelVersion + DemandForecastRecord
        r = self.client.get("/api/v1/analytics/demand-prediction/?horizon_days=14&model_type=fedavg_lstm", **hdr_staff)
        self.assertEqual(r.status_code, status.HTTP_200_OK, r.content)
        data = r.json()
        self.assertEqual(data["horizon_days"], 14)
        self.assertEqual(data["data_source"], "SYNTHETIC_BENCHMARK_SERIES")
        self.assertEqual(len(data["trend_data"]), 14)
        self.assertIsNone(data["trend_data"][0]["actual"])
        self.assertGreaterEqual(DemandForecastRecord.objects.count(), 8)
        self.assertGreaterEqual(MLModelVersion.objects.filter(model_type="FEDAVG_LSTM").count(), 1)

        # Explainability persists SHAPExplanationLog for both xgboost & fedavg_lstm
        rx = self.client.post(
            "/api/v1/analytics/explainability/individual/",
            data={"blood_bank_id": "BB-METRO-01", "blood_group": "O+", "blood_component": "PRBC", "model_type": "xgboost"},
            content_type="application/json",
            **hdr_staff,
        )
        self.assertEqual(rx.status_code, status.HTTP_200_OK, rx.content)
        rl = self.client.post(
            "/api/v1/analytics/explainability/individual/",
            data={"blood_bank_id": "BB-METRO-01", "blood_group": "O+", "blood_component": "PRBC", "model_type": "fedavg_lstm"},
            content_type="application/json",
            **hdr_staff,
        )
        self.assertEqual(rl.status_code, status.HTTP_200_OK, rl.content)
        self.assertEqual(rl.json()["explainer_type"], "INTEGRATED_GRADIENTS")
        self.assertEqual(SHAPExplanationLog.objects.count(), 2)

        # Traceability APIs allow BANK_STAFF and deny DONOR
        for ep in (
            "/api/v1/analytics/model-versions/",
            "/api/v1/analytics/evaluations/",
            "/api/v1/analytics/forecasts/",
            "/api/v1/analytics/fl-experiments/",
            "/api/v1/analytics/shap-logs/",
            "/api/v1/analytics/dss-recommendations/",
        ):
            self.assertEqual(self.client.get(ep, **hdr_staff).status_code, status.HTTP_200_OK, ep)
            self.assertEqual(self.client.get(ep, **hdr_donor).status_code, status.HTTP_403_FORBIDDEN, ep)

    def test_dss_location_policy_supplier_forecast_and_recovery(self):
        self._make_unit(self.bank_b, self.storage_b, BloodGroup.O_POSITIVE, days=25)
        self._make_unit(self.bank_b, self.storage_b, BloodGroup.O_POSITIVE, days=25)

        # 1. Disable sharing on BloodBankLocation -> excluded
        loc = BloodBankLocation.objects.create(
            blood_bank=self.bank_b,
            address_line="2 Heritage",
            city="Mysuru",
            state="KA",
            postal_code="570001",
            latitude=12.2958,
            longitude=76.6394,
            service_radius_km=200,
            max_transit_time_hours=5.0,
            is_interbank_sharing_enabled=False,
        )
        self.assertEqual(
            len(TransferService.generate_transfer_recommendations(self.bank_a, BloodGroup.O_POSITIVE, self.prbc, 1)),
            0,
        )

        # 2. Enable sharing & attach high forecasted demand at supplier -> flagged unsafe, logged to DSSRecommendationRecord
        loc.is_interbank_sharing_enabled = True
        loc.save()
        mv = MLModelVersion.objects.create(name="FL", model_type="FEDAVG_LSTM", version_tag="p3_test_fl")
        DemandForecastRecord.objects.create(
            blood_bank=self.bank_b,
            model_version=mv,
            reference_bank_code="BB-HERITAGE-02",
            blood_group=BloodGroup.O_POSITIVE,
            component_code=self.prbc.code,
            horizon_days=7,
            predicted_total_units=20.0,
        )
        recs = TransferService.generate_transfer_recommendations(
            self.bank_a, BloodGroup.O_POSITIVE, self.prbc, 1, urgency=UrgencyLevel.URGENT
        )
        self.assertEqual(len(recs), 1)
        self.assertFalse(recs[0]["is_safe_recommended"])
        self.assertLess(recs[0]["supplying_shareable_surplus"], 0)
        self.assertIn("Caution", recs[0]["explanation_text"])
        self.assertEqual(DSSRecommendationRecord.objects.count(), 1)

        # 3. Distance cap via service_radius_km excludes distant bank
        loc.service_radius_km = 50
        loc.save()
        self.assertEqual(
            len(TransferService.generate_transfer_recommendations(self.bank_a, BloodGroup.O_POSITIVE, self.prbc, 1)),
            0,
        )

        # 4. Monitoring cycle deactivates resolved shortage when stock recovers
        ShortageReport.objects.create(
            blood_bank=self.bank_a,
            blood_group=BloodGroup.O_POSITIVE,
            component_type=self.prbc,
            units_needed=5,
            is_active=True,
        )
        storage_a = StorageUnit.objects.create(
            blood_bank=self.bank_a,
            unit_name="Metro Cooler",
            target_temp_min=2.0,
            target_temp_max=6.0,
            capacity_units=200,
        )
        # 4. Monitoring cycle deactivates resolved shortage when stock exceeds real fedavg_lstm 7-day forecast
        fc_needed = int(
            BloodDemandPredictor().predict("BB-METRO-01", "O+", "PRBC", 7, "fedavg_lstm")["total_predicted_units"]
        ) + 15
        bulk_don = DonationRecord.objects.create(
            donation_number=f"P3BLK-{uuid.uuid4().hex[:8]}",
            donor=self.donor,
            blood_bank=self.bank_a,
            donation_type="VOLUNTARY",
            volume_ml=450,
        )
        created_units = BloodUnit.objects.bulk_create([
            BloodUnit(
                unit_barcode=f"P3B-{i}-{uuid.uuid4().hex[:6]}",
                donation_record=bulk_don,
                blood_bank=self.bank_a,
                storage_unit=storage_a,
                component_type=self.prbc,
                blood_group=BloodGroup.O_POSITIVE,
                status=UnitStatus.AVAILABLE,
                volume_ml=300,
                collection_date=self.now - timedelta(days=1),
                expiry_date=self.now + timedelta(days=30),
            )
            for i in range(fc_needed)
        ])
        InfectiousTestRecord.objects.bulk_create([
            InfectiousTestRecord(
                blood_unit=u,
                hiv_test=TestResult.NON_REACTIVE,
                hbsag_test=TestResult.NON_REACTIVE,
                hcv_test=TestResult.NON_REACTIVE,
                syphilis_test=TestResult.NON_REACTIVE,
                malaria_test=TestResult.NON_REACTIVE,
                overall_safe=True,
            )
            for u in created_units
        ])
        InventoryMonitoringService.run_full_monitoring_cycle(blood_bank=self.bank_a)
        self.assertFalse(
            ShortageReport.objects.filter(
                blood_bank=self.bank_a, blood_group=BloodGroup.O_POSITIVE, component_type=self.prbc, is_active=True
            ).exists()
        )
