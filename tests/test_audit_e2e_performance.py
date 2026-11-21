"""
Audit Test Suite: End-to-End Clinical Workflows, Latency Profiling,
Performance SLA Verification, and Frontend API Contract Traceability.
"""

import time
import uuid
from datetime import datetime, date, timezone, timedelta
from django.test import TestCase, Client
from rest_framework import status

from common.models import (
    UserRole, BloodGroup, ComponentType, UnitStatus,
    UrgencyLevel, AlertSeverity, TransferStatus, TestResult
)
from hospitals.models import BloodBank, Hospital, StorageUnit
from donors.models import Donor
from donations.models import DonationRecord
from inventory.models import BloodComponentType, BloodUnit, BloodInventory, InfectiousTestRecord
from inventory.services import InventoryService
from inventory.monitoring import InventoryMonitoringService
from blood_transfers.models import BloodBankLocation, ShortageReport, BloodTransfer, SurplusListing
from blood_transfers.services import TransferService
from users.services import UserService
from analytics.services import DemandPredictionService, FederatedLearningStatusService
from ml.explainability.shap_explainer import BloodDemandShapExplainer


class E2EAndPerformanceAuditTestCase(TestCase):
    """
    Measures latency SLAs and verifies end-to-end multi-party operations.
    """

    def setUp(self):
        self.client = Client()
        self.now = datetime.now(timezone.utc)

        # 1. Setup Blood Component Types
        self.comp_prbc, _ = BloodComponentType.objects.get_or_create(
            code=ComponentType.PACKED_RED_BLOOD_CELLS,
            defaults={
                "name": "Packed Red Blood Cells (PRBC)",
                "shelf_life_days": 42,
                "storage_temp_min": 2.0,
                "storage_temp_max": 6.0,
                "requires_agitation": False
            }
        )

        # 2. Setup Blood Banks
        self.bank_metro = BloodBank.objects.create(
            name="Metro Central Blood Bank",
            license_number=f"LIC-M-{uuid.uuid4().hex[:6].upper()}",
            contact_email="metro@bloodbank.org",
            contact_phone="+91-11-20000201",
            address_line="100 Metro Ave",
            city="New Delhi",
            state="Delhi",
            postal_code="110001",
            latitude=28.6139,
            longitude=77.2090
        )
        self.bank_heritage = BloodBank.objects.create(
            name="Heritage Regional Blood Center",
            license_number=f"LIC-H-{uuid.uuid4().hex[:6].upper()}",
            contact_email="heritage@bloodbank.org",
            contact_phone="+91-11-20000202",
            address_line="200 Heritage Blvd",
            city="Rohini",
            state="Delhi",
            postal_code="110085",
            latitude=28.7041,
            longitude=77.1025
        )

        # 3. Setup Hospital
        self.hospital = Hospital.objects.create(
            name="Apex Trauma Center",
            license_number=f"LIC-APEX-{uuid.uuid4().hex[:6].upper()}",
            trauma_level=1,
            contact_phone="+91-11-20000203",
            address_line="300 Ring Road",
            latitude=28.6250,
            longitude=77.2150
        )

        # 4. Storage Units
        self.storage_metro = StorageUnit.objects.create(
            blood_bank=self.bank_metro,
            unit_name="Metro Cooler 01",
            target_temp_min=2.0,
            target_temp_max=6.0,
            capacity_units=200,
            is_operational=True
        )
        self.storage_heritage = StorageUnit.objects.create(
            blood_bank=self.bank_heritage,
            unit_name="Heritage Cooler 01",
            target_temp_min=2.0,
            target_temp_max=6.0,
            capacity_units=200,
            is_operational=True
        )

        # 5. Staff and Donors
        self.officer_metro = UserService.register_user(
            username=f"dr_metro_{uuid.uuid4().hex[:6]}",
            email="drmetro@bloodbank.org",
            password="Password123!",
            role=UserRole.BANK_ADMIN,
            blood_bank=self.bank_metro
        )
        self.token_metro = UserService.get_tokens_for_user(self.officer_metro)["access"]

    def _auth(self):
        return {"HTTP_AUTHORIZATION": f"Bearer {self.token_metro}"}

    def test_latency_sla_demand_prediction_api(self):
        """
        PERFORMANCE AUDIT: Demand Prediction Latency SLA.
        Must respond in under 500ms for 7-day multi-model forecasting.
        """
        start = time.perf_counter()
        res = self.client.get(
            f"/api/v1/analytics/demand-prediction/?blood_bank={self.bank_metro.id}&horizon_days=7",
            **self._auth()
        )
        elapsed_ms = (time.perf_counter() - start) * 1000.0

        self.assertEqual(res.status_code, status.HTTP_200_OK)
        data = res.json()
        self.assertIn("summary", data)
        self.assertIn("trend_data", data)
        self.assertIn("group_breakdown", data)

        # SLA threshold: 500ms
        self.assertLess(elapsed_ms, 500.0, f"Demand prediction exceeded 500ms SLA: {elapsed_ms:.2f}ms")

    def test_latency_sla_shap_explainability_api(self):
        """
        PERFORMANCE AUDIT: TreeSHAP Clinical Explanation Latency SLA.
        Must compute exact Shapley feature attributions and narrative in under 250ms.
        """
        start = time.perf_counter()
        res = self.client.get(
            "/api/v1/analytics/explainability/individual/?blood_group=O%2B&blood_component=PRBC&horizon_day=1",
            **self._auth()
        )
        elapsed_ms = (time.perf_counter() - start) * 1000.0

        self.assertEqual(res.status_code, status.HTTP_200_OK)
        data = res.json()
        self.assertIn("top_features", data)
        self.assertIn("clinical_narrative", data)

        # SLA threshold: 250ms
        self.assertLess(elapsed_ms, 250.0, f"SHAP explanation exceeded 250ms SLA: {elapsed_ms:.2f}ms")

    def test_latency_sla_dss_transfer_recommendations(self):
        """
        PERFORMANCE AUDIT: DSS Inter-Bank Transfer Recommendation Latency SLA.
        Must evaluate candidate supplying facilities, haversine routes, and TFI in under 100ms.
        """
        start = time.perf_counter()
        recs = TransferService.generate_transfer_recommendations(
            requesting_bank=self.bank_metro,
            blood_group=BloodGroup.O_NEGATIVE,
            component_type=self.comp_prbc,
            units_requested=5,
            urgency=UrgencyLevel.EMERGENCY_CODE_RED
        )
        elapsed_ms = (time.perf_counter() - start) * 1000.0

        # SLA threshold: 100ms
        self.assertLess(elapsed_ms, 100.0, f"DSS transfer recommendation exceeded 100ms SLA: {elapsed_ms:.2f}ms")

    def test_latency_sla_inventory_monitoring_cycle(self):
        """
        PERFORMANCE AUDIT: Full Inventory Monitoring Cycle Latency SLA.
        Must execute complete sweep (expiry quarantine, low stock checks,
        7-day ML forecast comparison, surplus cataloging) across facility in under 1.5s.
        """
        start = time.perf_counter()
        res = InventoryMonitoringService.run_full_monitoring_cycle(blood_bank=self.bank_metro)
        elapsed_ms = (time.perf_counter() - start) * 1000.0

        self.assertIn("timestamp", res)
        self.assertIn("expired_units_swept", res)

        # SLA threshold: 1500ms
        self.assertLess(elapsed_ms, 1500.0, f"Full monitoring cycle exceeded 1500ms SLA: {elapsed_ms:.2f}ms")

    def test_frontend_api_contract_traceability(self):
        """
        AUDIT: Frontend-to-Backend API Contract Verification.
        Verifies that JSON responses match the exact schema expected by the React frontend components:
        1. /analytics/demand-prediction/ matches DemandPredictionPage.jsx keys.
        2. /analytics/federated-learning/ matches FederatedLearningPage.jsx keys.
        3. /analytics/explainability/individual/ matches ShapExplainabilityPage.jsx keys.
        4. /analytics/inventory-monitor/status/ matches DashboardPage.jsx keys.
        """
        # 1. Demand Prediction
        res_pred = self.client.get("/api/v1/analytics/demand-prediction/", **self._auth())
        self.assertEqual(res_pred.status_code, status.HTTP_200_OK)
        pred_json = res_pred.json()
        for key in ["summary", "trend_data", "group_breakdown"]:
            self.assertIn(key, pred_json, f"Missing key '{key}' expected by DemandPredictionPage.jsx")

        # 2. Federated Learning
        res_fl = self.client.get("/api/v1/analytics/federated-learning/", **self._auth())
        self.assertEqual(res_fl.status_code, status.HTTP_200_OK)
        fl_json = res_fl.json()
        for key in ["current_round", "max_rounds", "aggregation_strategy", "server_status", "clients", "round_history"]:
            self.assertIn(key, fl_json, f"Missing key '{key}' expected by FederatedLearningPage.jsx")

        # 3. SHAP Explainability
        res_shap = self.client.get("/api/v1/analytics/explainability/individual/?blood_group=O%2B&blood_component=PRBC", **self._auth())
        self.assertEqual(res_shap.status_code, status.HTTP_200_OK)
        shap_json = res_shap.json()
        for key in ["base_value", "predicted_value", "top_features", "waterfall_steps", "clinical_narrative"]:
            self.assertIn(key, shap_json, f"Missing key '{key}' expected by ShapExplainabilityPage.jsx")

        # 4. Inventory Monitor Status
        res_stat = self.client.get("/api/v1/analytics/inventory-monitor/status/", **self._auth())
        self.assertEqual(res_stat.status_code, status.HTTP_200_OK)
        stat_json = res_stat.json()
        for key in ["total_available_units", "active_unresolved_alerts", "critical_alerts_count", "warning_alerts_count"]:
            self.assertIn(key, stat_json, f"Missing key '{key}' expected by DashboardPage.jsx")
