"""
Comprehensive End-to-End System Integration Test Suite.

Verifies the complete integration workflow of Federated Smart Blood Bank:
1. ML Inference and Flower Global Model Checkpoint integration.
2. SHAP Explainability Engine integration with clinical narratives.
3. Automated Inventory Monitoring Service:
   - Expired unit sweeping and status transition to EXPIRED.
   - Low-stock threshold detection (< 10 units) with WARNING/CRITICAL SystemAlerts.
   - Imminent expiry detection (<= 5 days) with SystemAlerts.
   - Proactive ML demand prediction and Predicted Shortage detection.
   - Active ShortageReport creation.
   - Surplus inventory identification and SurplusListing creation.
   - Inter-Bank Blood Sharing DSS: TFI ranking, compatibility, distance, travel time.
4. REST API Endpoints:
   - Demand forecasting endpoint (/api/v1/analytics/demand-prediction/).
   - Federated learning status endpoint (/api/v1/analytics/federated-learning/).
   - SHAP explainability global and individual endpoints.
   - Automated inventory monitor run and status endpoints.
"""

import uuid
from datetime import datetime, date, timezone, timedelta
from django.test import TestCase, Client
from rest_framework import status

from common.models import (
    UserRole, BloodGroup, ComponentType, UnitStatus,
    UrgencyLevel, AlertSeverity, TransferStatus, TestResult
)
from hospitals.models import BloodBank, StorageUnit
from donors.models import Donor
from donations.models import DonationRecord
from inventory.models import BloodComponentType, BloodUnit, BloodInventory, InfectiousTestRecord
from inventory.services import InventoryService
from inventory.monitoring import InventoryMonitoringService
from blood_transfers.models import BloodBankLocation, ShortageReport, SurplusListing, BloodTransfer
from blood_transfers.services import TransferService
from notifications.models import SystemAlert
from analytics.services import DemandPredictionService, FederatedLearningStatusService
from users.services import UserService


class SystemIntegrationTestCase(TestCase):
    """
    End-to-end integration tests connecting Django, PostgreSQL, ML,
    Federated Learning, SHAP Explainability, Inventory, and Inter-Bank Sharing.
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
        self.comp_plt, _ = BloodComponentType.objects.get_or_create(
            code=ComponentType.PLATELET_CONCENTRATE,
            defaults={
                "name": "Platelet Concentrate",
                "shelf_life_days": 5,
                "storage_temp_min": 20.0,
                "storage_temp_max": 24.0,
                "requires_agitation": True
            }
        )

        # 2. Setup Blood Banks
        self.bank_metro = BloodBank.objects.create(
            name="Metro Central Blood Bank",
            license_number=f"LIC-METRO-{uuid.uuid4().hex[:6].upper()}",
            contact_email="metro@bloodbank.org",
            contact_phone="+91-11-23456701",
            address_line="100 Metro Ave, Central District",
            city="New Delhi",
            state="Delhi",
            postal_code="110001",
            latitude=28.6139,
            longitude=77.2090,
            is_active=True
        )
        self.bank_heritage = BloodBank.objects.create(
            name="Heritage Regional Blood Center",
            license_number=f"LIC-HERITAGE-{uuid.uuid4().hex[:6].upper()}",
            contact_email="heritage@bloodbank.org",
            contact_phone="+91-11-23456702",
            address_line="200 Heritage Blvd, North District",
            city="Rohini",
            state="Delhi",
            postal_code="110085",
            latitude=28.7041,
            longitude=77.1025,
            is_active=True
        )

        # 3. Setup Geographic Locations
        self.loc_metro = BloodBankLocation.objects.create(
            blood_bank=self.bank_metro,
            address_line="100 Metro Ave, Central District",
            city="New Delhi",
            state="Delhi",
            postal_code="110001",
            latitude=28.6139,
            longitude=77.2090,
            service_radius_km=100
        )
        self.loc_heritage = BloodBankLocation.objects.create(
            blood_bank=self.bank_heritage,
            address_line="200 Heritage Blvd, North District",
            city="Rohini",
            state="Delhi",
            postal_code="110085",
            latitude=28.7041,
            longitude=77.1025,
            service_radius_km=100
        )

        # 4. Setup Storage Units
        self.storage_metro = StorageUnit.objects.create(
            blood_bank=self.bank_metro,
            unit_name="Metro PRBC Refrigerator A",
            target_temp_min=2.0,
            target_temp_max=6.0,
            capacity_units=150,
            is_operational=True
        )
        self.storage_heritage = StorageUnit.objects.create(
            blood_bank=self.bank_heritage,
            unit_name="Heritage PRBC Refrigerator B",
            target_temp_min=2.0,
            target_temp_max=6.0,
            capacity_units=200,
            is_operational=True
        )

        # 5. Staff and Donors
        self.officer_metro = UserService.register_user(
            username=f"staff_metro_{uuid.uuid4().hex[:6]}",
            email="staff.metro@bloodbank.org",
            password="Password123!",
            role=UserRole.BANK_STAFF,
            blood_bank=self.bank_metro
        )
        self.client.force_login(self.officer_metro)
        self.officer_heritage = UserService.register_user(
            username=f"staff_heritage_{uuid.uuid4().hex[:6]}",
            email="staff.heritage@bloodbank.org",
            password="Password123!",
            role=UserRole.BANK_STAFF,
            blood_bank=self.bank_heritage
        )

        self.donor_metro = Donor.objects.create(
            first_name="Jane",
            last_name="Doe",
            national_id=f"NID-M-{uuid.uuid4().hex[:6].upper()}",
            date_of_birth=date(1995, 3, 15),
            gender="FEMALE",
            blood_group=BloodGroup.O_NEGATIVE
        )
        self.donor_heritage = Donor.objects.create(
            first_name="John",
            last_name="Smith",
            national_id=f"NID-H-{uuid.uuid4().hex[:6].upper()}",
            date_of_birth=date(1990, 8, 20),
            gender="MALE",
            blood_group=BloodGroup.O_NEGATIVE
        )

        self.donation_metro = DonationRecord.objects.create(
            donation_number=f"DN-M-{uuid.uuid4().hex[:8].upper()}",
            donor=self.donor_metro,
            blood_bank=self.bank_metro,
            phlebotomist=self.officer_metro,
            volume_ml=450,
            donation_type="VOLUNTARY"
        )
        self.donation_heritage = DonationRecord.objects.create(
            donation_number=f"DN-H-{uuid.uuid4().hex[:8].upper()}",
            donor=self.donor_heritage,
            blood_bank=self.bank_heritage,
            phlebotomist=self.officer_heritage,
            volume_ml=450,
            donation_type="VOLUNTARY"
        )

    def _create_unit(self, bank, group, comp, status_val, days_to_expiry=30, tti_safe=True):
        """Helper to create unit with TTI panel and sync aggregate."""
        now = datetime.now(timezone.utc)
        unit = BloodUnit.objects.create(
            donation_record=self.donation_heritage if bank == self.bank_heritage else self.donation_metro,
            blood_bank=bank,
            storage_unit=self.storage_heritage if bank == self.bank_heritage else self.storage_metro,
            unit_barcode=f"UNIT-{uuid.uuid4().hex[:8].upper()}",
            blood_group=group,
            component_type=comp,
            collection_date=now - timedelta(days=2),
            expiry_date=now + timedelta(days=days_to_expiry),
            volume_ml=300,
            status=status_val
        )
        if tti_safe:
            InfectiousTestRecord.objects.create(
                blood_unit=unit,
                tested_by=self.officer_metro,
                hiv_test=TestResult.NON_REACTIVE,
                hbsag_test=TestResult.NON_REACTIVE,
                hcv_test=TestResult.NON_REACTIVE,
                syphilis_test=TestResult.NON_REACTIVE,
                malaria_test=TestResult.NON_REACTIVE,
                overall_safe=True
            )
        InventoryService.sync_inventory_aggregate(bank, group, comp)
        return unit

    def test_complete_integration_workflow(self):
        """
        Tests the end-to-end clinical workflow:
        1. Low stock & expired units seeded.
        2. Automated inventory monitor sweep executed.
        3. Expired units quarantined.
        4. Low-stock and predicted shortage alerts raised.
        5. ShortageReport registered.
        6. Supplying bank surplus evaluated.
        7. Inter-bank DSS produces ranked recommendations with TFI score.
        """
        # Bank Metro has 2 available units of O- PRBC (critical shortage, threshold is 10)
        for _ in range(2):
            self._create_unit(
                bank=self.bank_metro,
                group=BloodGroup.O_NEGATIVE,
                comp=self.comp_prbc,
                status_val=UnitStatus.AVAILABLE,
                days_to_expiry=35
            )

        # 1 expired unit at Bank Metro that must be swept
        self._create_unit(
            bank=self.bank_metro,
            group=BloodGroup.O_NEGATIVE,
            comp=self.comp_prbc,
            status_val=UnitStatus.AVAILABLE,
            days_to_expiry=-5  # expired 5 days ago
        )

        # Bank Heritage has 40 available units of O- PRBC (ample surplus > 7-day demand 25 + buffer 5 = 30)
        for _ in range(40):
            self._create_unit(
                bank=self.bank_heritage,
                group=BloodGroup.O_NEGATIVE,
                comp=self.comp_prbc,
                status_val=UnitStatus.AVAILABLE,
                days_to_expiry=30
            )

        # Step 1: Run Full Monitoring Cycle
        sweep_results = InventoryMonitoringService.run_full_monitoring_cycle()

        # Verify expired unit was quarantined
        self.assertGreaterEqual(sweep_results["expired_units_swept"], 1)

        # Verify low-stock alert generated for Metro
        self.assertGreaterEqual(sweep_results["low_stock_alerts_generated"], 1)
        metro_alerts = SystemAlert.objects.filter(blood_bank=self.bank_metro, is_resolved=False)
        self.assertTrue(metro_alerts.filter(title__contains="Low Stock").exists())

        # Verify predicted shortage alert generated for Metro
        self.assertGreaterEqual(sweep_results["predicted_shortage_alerts_generated"], 1)
        self.assertTrue(metro_alerts.filter(title__contains="Predicted Shortage").exists())

        # Verify active ShortageReport created for Metro
        shortage = ShortageReport.objects.filter(
            blood_bank=self.bank_metro,
            blood_group=BloodGroup.O_NEGATIVE,
            is_active=True
        ).first()
        self.assertIsNotNone(shortage)
        self.assertGreater(shortage.units_needed, 0)

        # Verify Heritage was recognized as having surplus and listed
        self.assertGreaterEqual(sweep_results["surplus_listings_updated"], 1)
        surplus = SurplusListing.objects.filter(
            blood_bank=self.bank_heritage,
            blood_group=BloodGroup.O_NEGATIVE,
            is_active=True
        ).first()
        self.assertIsNotNone(surplus)
        self.assertGreater(surplus.quantity_available, 0)

        # Step 2: Test Inter-Bank DSS Recommendation Generation
        recs = TransferService.generate_transfer_recommendations(
            requesting_bank=self.bank_metro,
            blood_group=BloodGroup.O_NEGATIVE,
            component_type=self.comp_prbc,
            units_requested=shortage.units_needed,
            urgency=UrgencyLevel.URGENT
        )
        self.assertGreater(len(recs), 0)
        top_rec = recs[0]
        self.assertEqual(top_rec["supplying_bank_id"], str(self.bank_heritage.id))
        self.assertEqual(top_rec["compatibility_type"], "EXACT")
        self.assertGreater(top_rec["scores"]["composite_tfi"], 0.5)
        self.assertGreater(top_rec["eligible_units_available"], 0)
        self.assertGreater(top_rec["distance_km"], 0.0)
        self.assertGreater(top_rec["estimated_transit_hours"], 0.0)

    def test_demand_prediction_service_and_api(self):
        """
        Verifies DemandPredictionService returns multi-model forecasts,
        group breakdown, and net balances, and the API endpoint responds with 200 OK.
        """
        # Test Service
        data = DemandPredictionService.get_predictions(
            blood_bank_id=str(self.bank_metro.id),
            horizon_days=7
        )
        self.assertIn("summary", data)
        self.assertIn("trend_data", data)
        self.assertIn("group_breakdown", data)
        self.assertIn("blood_bank_name", data)

        self.assertGreater(data["summary"]["predicted_7day_demand"], 0)
        self.assertEqual(len(data["group_breakdown"]), 8)  # 8 blood groups
        self.assertEqual(len(data["trend_data"]), 7)  # 7-day forecast

        # Verify multi-model comparative predictions present in trends
        first_day_trend = data["trend_data"][0]
        self.assertIn("lstm", first_day_trend)
        self.assertIn("gru", first_day_trend)
        self.assertIn("xgboost", first_day_trend)

        # Test API Endpoint
        res = self.client.get(f"/api/v1/analytics/demand-prediction/?blood_bank={self.bank_metro.id}&horizon_days=7")
        self.assertEqual(res.status_code, status.HTTP_200_OK)
        api_data = res.json()
        self.assertEqual(api_data["blood_bank_name"], self.bank_metro.name)
        self.assertEqual(len(api_data["trend_data"]), 7)

    def test_federated_learning_service_and_api(self):
        """
        Verifies FederatedLearningStatusService returns real training round
        metrics and the REST API returns 200 OK.
        """
        # Test Service
        data = FederatedLearningStatusService.get_federated_status()
        self.assertIn("server_status", data)
        self.assertIn("rounds_summary", data)
        self.assertIn("client_nodes", data)
        self.assertIn("convergence_curve", data)

        self.assertEqual(data["rounds_summary"]["total_rounds_completed"], 10)
        self.assertEqual(len(data["client_nodes"]), 3)
        self.assertEqual(len(data["convergence_curve"]), 10)

        # Test API Endpoint
        res = self.client.get("/api/v1/analytics/federated-learning/")
        self.assertEqual(res.status_code, status.HTTP_200_OK)
        api_data = res.json()
        self.assertIn(api_data["server_status"], ("OFFLINE_ARTIFACT_LOADED", "EXPERIMENT_COMPLETED"))
        self.assertEqual(api_data["aggregation_strategy"], "Weighted FedAvg (Flower Framework)")
        self.assertTrue(api_data["privacy_guarantees"]["raw_records_shared_zero"])

    def test_explainability_apis(self):
        """
        Verifies SHAP explainability global and individual scenario endpoints.
        """
        # 1. Global importance endpoint
        res_global = self.client.get("/api/v1/analytics/explainability/global/?horizon_day=1")
        self.assertEqual(res_global.status_code, status.HTTP_200_OK)
        data_global = res_global.json()
        self.assertIn("top_features", data_global)
        self.assertGreater(len(data_global["top_features"]), 0)

        # 2. Individual scenario explanation endpoint (GET with query params)
        res_ind = self.client.get("/api/v1/analytics/explainability/individual/?blood_group=O%2B&blood_component=PRBC&horizon_day=1")
        self.assertEqual(res_ind.status_code, status.HTTP_200_OK)
        data_ind = res_ind.json()
        self.assertEqual(data_ind["blood_group"], "O+")
        self.assertIn("clinical_narrative", data_ind)
        self.assertTrue(data_ind["efficiency_axiom_verified"])

    def test_inventory_monitor_run_and_status_apis(self):
        """
        Verifies the POST /api/v1/analytics/inventory-monitor/run/ and
        GET /api/v1/analytics/inventory-monitor/status/ endpoints.
        """
        # 1. Trigger monitor sweep via API with staff JWT authentication
        token = UserService.get_tokens_for_user(self.officer_metro)["access"]
        res_run = self.client.post(
            "/api/v1/analytics/inventory-monitor/run/",
            data={"blood_bank": str(self.bank_metro.id)},
            content_type="application/json",
            HTTP_AUTHORIZATION=f"Bearer {token}"
        )
        self.assertEqual(res_run.status_code, status.HTTP_200_OK)
        data_run = res_run.json()
        self.assertIn("timestamp", data_run)
        self.assertIn("low_stock_alerts_generated", data_run)
        self.assertIn("predicted_shortage_alerts_generated", data_run)

        # 2. Query status summary via API
        res_status = self.client.get(f"/api/v1/analytics/inventory-monitor/status/?blood_bank={self.bank_metro.id}")
        self.assertEqual(res_status.status_code, status.HTTP_200_OK)
        data_status = res_status.json()
        self.assertIn("total_available_units", data_status)
        self.assertIn("active_unresolved_alerts", data_status)
        self.assertIn("recent_alerts", data_status)
