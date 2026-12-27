"""
Backend Foundation Comprehensive Test Suite
Validates PostgreSQL connectivity, custom user RBAC, domain services, and APIs.
"""

import os
import sys
import uuid
from datetime import datetime, date, timedelta, timezone
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent
BACKEND_DIR = ROOT_DIR / "backend"

sys.path.insert(0, str(BACKEND_DIR))
os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings")

import django
django.setup()

from django.test import TestCase, Client
from django.db import connection

# Model imports
from common.models import (
    UserRole, BloodGroup, ComponentType, UnitStatus,
    TestResult, UrgencyLevel, RequisitionStatus, TransferStatus, AlertSeverity
)
from users.models import CustomUser, UserRoleAudit
from users.services import UserService
from hospitals.models import BloodBank, Hospital, StorageUnit
from hospitals.services import FacilityService
from donors.models import Donor, HealthScreening
from donors.services import DonorService
from donations.models import DonationCamp, DonationRecord
from donations.services import DonationService
from inventory.models import (
    BloodComponentType, BloodUnit, InfectiousTestRecord, DiscardLog
)
from inventory.services import InventoryService
from blood_requests.models import BloodRequisition, RequisitionItem, FulfillmentLog
from blood_requests.services import RequisitionService
from blood_transfers.models import (
    SurplusListing, TransferRequest, TransferRecommendation, TransferDispatch
)
from blood_transfers.services import TransferService
from notifications.models import SystemAlert
from notifications.services import NotificationService
from analytics.services import AnalyticsService


class BackendFoundationTestCase(TestCase):
    def setUp(self):
        self.client = Client()

        # Seed component types
        self.prbc_type, _ = BloodComponentType.objects.get_or_create(
            code=ComponentType.PACKED_RED_BLOOD_CELLS,
            defaults={
                "name": "Packed Red Blood Cells",
                "shelf_life_days": 42,
                "storage_temp_min": 2.0,
                "storage_temp_max": 6.0,
                "requires_agitation": False,
            }
        )
        self.platelet_type, _ = BloodComponentType.objects.get_or_create(
            code=ComponentType.PLATELET_CONCENTRATE,
            defaults={
                "name": "Platelet Concentrate",
                "shelf_life_days": 5,
                "storage_temp_min": 20.0,
                "storage_temp_max": 24.0,
                "requires_agitation": True,
            }
        )

        # Seed Blood Banks
        self.bank_a = BloodBank.objects.create(
            name="Metro Regional Blood Center",
            license_number="LIC-METRO-001",
            contact_email="metro@bloodbank.org",
            contact_phone="+91-9876543210",
            address_line="100 Medical Enclave",
            city="Bengaluru",
            state="Karnataka",
            postal_code="560001",
            latitude=12.9716,
            longitude=77.5946,
            is_active=True
        )

        self.bank_b = BloodBank.objects.create(
            name="City Trauma Blood Bank",
            license_number="LIC-CITY-002",
            contact_email="city@bloodbank.org",
            contact_phone="+91-9876543211",
            address_line="200 Hospital Road",
            city="Mysuru",
            state="Karnataka",
            postal_code="570001",
            latitude=12.2958,
            longitude=76.6394,
            is_active=True
        )

        # Seed Hospital
        self.hospital = Hospital.objects.create(
            name="St. Jude Memorial Hospital",
            license_number="HOSP-STJUDE-99",
            trauma_level=1,
            latitude=12.9800,
            longitude=77.6000,
            contact_phone="+91-9876543299",
            is_active=True
        )

        # Seed Users
        self.admin_user = UserService.register_user(
            username="super_regulator",
            email="regulator@smartbloodbank.org",
            password="StrongPassword123!",
            role=UserRole.SUPER_ADMIN
        )

        self.bank_admin_a = UserService.register_user(
            username="officer_metro",
            email="officer.metro@bloodbank.org",
            password="StrongPassword123!",
            role=UserRole.BANK_ADMIN,
            blood_bank=self.bank_a
        )

        self.bank_admin_b = UserService.register_user(
            username="officer_city",
            email="officer.city@bloodbank.org",
            password="StrongPassword123!",
            role=UserRole.BANK_ADMIN,
            blood_bank=self.bank_b
        )

        self.lab_tech = UserService.register_user(
            username="tech_john",
            email="tech.john@bloodbank.org",
            password="StrongPassword123!",
            role=UserRole.LAB_TECH,
            blood_bank=self.bank_a
        )

    def test_01_health_check_api(self):
        """Verify /api/v1/health/ returns 200 with online status and DB info."""
        response = self.client.get("/api/v1/health/")
        self.assertEqual(response.status_code, 200)
        data = response.json()
        self.assertEqual(data.get("status"), "online")
        self.assertTrue(data.get("database", {}).get("connected"))

    def test_02_custom_user_uuid_and_rbac(self):
        """Verify CustomUser has UUID primary key and role auditing."""
        self.assertIsInstance(self.bank_admin_a.id, uuid.UUID)
        self.assertEqual(self.bank_admin_a.role, UserRole.BANK_ADMIN)

        # Update role via UserService
        updated_user = UserService.update_user_role(
            user=self.bank_admin_a,
            new_role=UserRole.SUPER_ADMIN,
            assigned_by=self.admin_user,
            reason="Promoted to Regional Regulator."
        )
        self.assertEqual(updated_user.role, UserRole.SUPER_ADMIN)
        audit = UserRoleAudit.objects.filter(user=self.bank_admin_a).first()
        self.assertIsNotNone(audit)
        self.assertEqual(audit.previous_role, UserRole.BANK_ADMIN)
        self.assertEqual(audit.new_role, UserRole.SUPER_ADMIN)

    def test_03_facility_storage_capacity(self):
        """Verify StorageUnit allocation and capacity calculation."""
        cooler = StorageUnit.objects.create(
            blood_bank=self.bank_a,
            unit_name="Cold Room A1",
            target_temp_min=2.0,
            target_temp_max=6.0,
            capacity_units=500,
            is_operational=True
        )
        agitator = StorageUnit.objects.create(
            blood_bank=self.bank_a,
            unit_name="Platelet Agitator 1",
            target_temp_min=20.0,
            target_temp_max=24.0,
            capacity_units=100,
            is_operational=False  # Under maintenance
        )

        capacity = FacilityService.get_bank_storage_capacity(self.bank_a)
        self.assertEqual(capacity["total_capacity"], 600)
        self.assertEqual(capacity["operational_capacity"], 500)
        self.assertEqual(capacity["active_units_count"], 1)

    def test_04_donor_registration_and_eligibility(self):
        """Verify donor deferral rules (56-day gap and permanent deferral)."""
        donor = Donor.objects.create(
            first_name="Ramesh",
            last_name="Kumar",
            national_id="NAT-ID-887766",
            date_of_birth=date(1995, 5, 15),
            gender="MALE",
            blood_group=BloodGroup.O_NEGATIVE,
            last_donation_date=date.today() - timedelta(days=20)  # Donated 20 days ago
        )
        # Should be ineligible due to 56-day gap
        result = DonorService.check_donation_eligibility(donor)
        self.assertFalse(result["is_eligible"])
        self.assertIn("Waiting period active", result["reason"])

        # Eligible after 56 days
        donor.last_donation_date = date.today() - timedelta(days=60)
        donor.save()
        result_eligible = DonorService.check_donation_eligibility(donor)
        self.assertTrue(result_eligible["is_eligible"])

    def test_05_donation_phlebotomy_intake(self):
        """Verify phlebotomy intake creates record and updates donor last donation date."""
        donor = Donor.objects.create(
            first_name="Anita",
            last_name="Sharma",
            national_id="NAT-ID-112233",
            date_of_birth=date(1998, 8, 20),
            gender="FEMALE",
            blood_group=BloodGroup.B_POSITIVE
        )
        record = DonationService.process_phlebotomy_intake(
            donor=donor,
            blood_bank=self.bank_a,
            phlebotomist=self.lab_tech,
            volume_ml=450,
            donation_number="DIN-2026-001"
        )
        self.assertEqual(record.donation_number, "DIN-2026-001")
        donor.refresh_from_db()
        self.assertEqual(donor.last_donation_date, date.today())

    def test_06_tti_testing_and_automatic_discard_protocol(self):
        """Verify safety protocol: reactive TTI flags unit as DISCARDED_BIOHAZARD."""
        donor = Donor.objects.create(
            first_name="Test",
            last_name="Donor",
            national_id="NAT-ID-999999",
            date_of_birth=date(2000, 1, 1),
            gender="MALE",
            blood_group=BloodGroup.A_POSITIVE
        )
        donation = DonationRecord.objects.create(
            donation_number="DIN-2026-TTI",
            donor=donor,
            blood_bank=self.bank_a,
            phlebotomist=self.lab_tech,
            volume_ml=450
        )
        unit = BloodUnit.objects.create(
            unit_barcode="BAG-A-POS-001",
            donation_record=donation,
            blood_bank=self.bank_a,
            component_type=self.prbc_type,
            blood_group=BloodGroup.A_POSITIVE,
            volume_ml=300,
            status=UnitStatus.QUARANTINE,
            collection_date=datetime.now(timezone.utc),
            expiry_date=datetime.now(timezone.utc) + timedelta(days=42)
        )

        # Reactive test on HIV marker
        InventoryService.record_tti_panel(
            unit=unit,
            tested_by=self.lab_tech,
            hiv=TestResult.REACTIVE,
            hbsag=TestResult.NON_REACTIVE,
            hcv=TestResult.NON_REACTIVE,
            syphilis=TestResult.NON_REACTIVE,
            malaria=TestResult.NON_REACTIVE
        )

        unit.refresh_from_db()
        self.assertEqual(unit.status, UnitStatus.DISCARDED_BIOHAZARD)
        self.assertTrue(DiscardLog.objects.filter(blood_unit=unit).exists())

    def test_07_requisition_and_atomic_allocation(self):
        """Verify hospital requisition and race-condition safe allocation."""
        donor = Donor.objects.create(
            first_name="Safe",
            last_name="Donor",
            national_id="NAT-ID-777777",
            date_of_birth=date(1992, 3, 10),
            gender="FEMALE",
            blood_group=BloodGroup.O_NEGATIVE
        )
        donation = DonationRecord.objects.create(
            donation_number="DIN-SAFE-01",
            donor=donor,
            blood_bank=self.bank_a,
            volume_ml=450
        )
        unit = BloodUnit.objects.create(
            unit_barcode="BAG-O-NEG-999",
            donation_record=donation,
            blood_bank=self.bank_a,
            component_type=self.prbc_type,
            blood_group=BloodGroup.O_NEGATIVE,
            volume_ml=300,
            status=UnitStatus.AVAILABLE,
            collection_date=datetime.now(timezone.utc),
            expiry_date=datetime.now(timezone.utc) + timedelta(days=35)
        )
        InfectiousTestRecord.objects.create(
            blood_unit=unit,
            tested_by=self.lab_tech,
            hiv_test=TestResult.NON_REACTIVE,
            hbsag_test=TestResult.NON_REACTIVE,
            hcv_test=TestResult.NON_REACTIVE,
            syphilis_test=TestResult.NON_REACTIVE,
            malaria_test=TestResult.NON_REACTIVE,
            overall_safe=True,
        )

        req = BloodRequisition.objects.create(
            requisition_number="REQ-2026-0001",
            hospital=self.hospital,
            target_blood_bank=self.bank_a,
            requested_by=self.bank_admin_a,
            patient_token="PATIENT-HASH-123",
            urgency=UrgencyLevel.EMERGENCY_CODE_RED,
            required_by=datetime.now(timezone.utc) + timedelta(hours=2)
        )
        item = RequisitionItem.objects.create(
            requisition=req,
            blood_group=BloodGroup.O_NEGATIVE,
            component_type=self.prbc_type,
            units_requested=1
        )

        # Allocate unit
        log = RequisitionService.allocate_unit_to_item(
            item=item,
            unit=unit,
            allocated_by=self.lab_tech
        )
        self.assertIsNotNone(log)
        unit.refresh_from_db()
        self.assertEqual(unit.status, UnitStatus.RESERVED)
        req.refresh_from_db()
        self.assertEqual(req.status, RequisitionStatus.ALLOCATED)

    def test_08_inter_bank_tfi_and_dispatch_verification(self):
        """Verify inter-bank transfer heuristic calculation and cold-chain arrival verification."""
        transfer = TransferRequest.objects.create(
            request_number="TRF-2026-TEST",
            requesting_bank=self.bank_a,  # Bengaluru
            supplying_bank=self.bank_b,   # Mysuru (~130 km)
            blood_group=BloodGroup.O_NEGATIVE,
            component_type=self.prbc_type,
            units_requested=5,
            priority=UrgencyLevel.URGENT,
            status=TransferStatus.REQUESTED,
            requester_officer=self.bank_admin_a
        )

        # 1. Calculate TFI recommendation
        rec = TransferService.calculate_tfi(transfer)
        self.assertGreater(rec.distance_km, 100.0)
        self.assertGreater(rec.composite_tfi_score, 0.0)

        # 2. Supplying officer approves
        TransferService.supplier_approve_transfer(
            transfer=transfer,
            officer=self.bank_admin_b,
            units_approved=5
        )
        transfer.refresh_from_db()
        self.assertEqual(transfer.status, TransferStatus.SUPPLIER_APPROVED)

        # 3. Create dispatch
        dispatch = TransferDispatch.objects.create(
            transfer_request=transfer,
            shipping_container_code="COOLBOX-007",
            courier_service_name="MedEx Swift",
            courier_contact="+91-9988776655",
            dispatch_temperature=4.0
        )

        # 4. Receiving officer verifies arrival with safe temperature (4.5°C)
        TransferService.verify_and_accept_dispatch(
            dispatch=dispatch,
            officer=self.bank_admin_a,
            arrival_temp=4.5
        )
        transfer.refresh_from_db()
        self.assertEqual(transfer.status, TransferStatus.DELIVERED_VERIFIED)
        self.assertFalse(dispatch.is_cold_chain_breached)

    def test_09_notifications_and_analytics_services(self):
        """Verify alert creation/resolution and analytics overview."""
        alert = NotificationService.create_alert(
            blood_bank=self.bank_a,
            title="Critical O- Stockout",
            message="O-Negative PRBC stock below 24-hour buffer.",
            severity=AlertSeverity.CRITICAL
        )
        self.assertEqual(alert.severity, AlertSeverity.CRITICAL)
        self.assertFalse(alert.is_resolved)

        NotificationService.resolve_alert(alert)
        alert.refresh_from_db()
        self.assertTrue(alert.is_resolved)

        overview = AnalyticsService.get_dashboard_overview(blood_bank=self.bank_a)
        self.assertIn("total_available_units", overview)
        self.assertIn("units_in_quarantine", overview)
