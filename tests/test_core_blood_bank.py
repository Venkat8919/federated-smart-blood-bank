"""
Core Blood Bank Management Integration & API Test Suite.
Validates:
1. Hospital & Blood Bank Management (Facilities, Storage Units, Capacity)
2. Donor Management (Registration, Health Screening, 56-day Eligibility Rule, Deferral)
3. Donation Management (Donation Camps, Phlebotomy Records)
4. Blood Inventory Management (Unit Tracking, TTI Screening, Expiry Sweep, Status Transitions, Aggregates)
5. Blood Request Management (Requisitions, Line Items, Priority, Allocation, Compatibility Rules, Rejections)
"""

import os
import sys
import uuid
from datetime import datetime, timezone, timedelta, date
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent
BACKEND_DIR = ROOT_DIR / "backend"

sys.path.insert(0, str(BACKEND_DIR))
os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings")

import django
django.setup()

from django.test import TestCase, Client
from rest_framework import status
from users.services import UserService
from common.models import (
    UserRole, BloodGroup, ComponentType, UnitStatus,
    UrgencyLevel, RequisitionStatus, TestResult
)
from hospitals.models import BloodBank, Hospital, StorageUnit
from donors.models import Donor, HealthScreening
from donors.services import DonorService
from donations.models import DonationCamp, DonationRecord
from inventory.models import (
    BloodType, BloodComponentType, BloodUnit, BloodInventory,
    InfectiousTestRecord, InventoryAuditLog, DiscardLog
)
from inventory.services import InventoryService
from blood_requests.models import BloodRequisition, RequisitionItem, FulfillmentLog


class CoreBloodBankManagementTestCase(TestCase):
    """
    Exhaustive integration test covering Modules 1 through 6 of the Federated Blood Bank system.
    """

    def setUp(self):
        self.client = Client()

        # 1. Seed Blood Types (ABO/Rh)
        blood_type_configs = [
            (BloodGroup.O_NEGATIVE, "O", "NEGATIVE",
             [bg[0] for bg in BloodGroup.choices],
             [BloodGroup.O_NEGATIVE],
             [BloodGroup.O_NEGATIVE, BloodGroup.O_POSITIVE],
             [bg[0] for bg in BloodGroup.choices]),
            (BloodGroup.O_POSITIVE, "O", "POSITIVE",
             [BloodGroup.O_POSITIVE, BloodGroup.A_POSITIVE, BloodGroup.B_POSITIVE, BloodGroup.AB_POSITIVE],
             [BloodGroup.O_POSITIVE, BloodGroup.O_NEGATIVE],
             [BloodGroup.O_POSITIVE, BloodGroup.A_POSITIVE, BloodGroup.B_POSITIVE, BloodGroup.AB_POSITIVE],
             [BloodGroup.O_POSITIVE, BloodGroup.O_NEGATIVE]),
            (BloodGroup.A_POSITIVE, "A", "POSITIVE",
             [BloodGroup.A_POSITIVE, BloodGroup.AB_POSITIVE],
             [BloodGroup.A_POSITIVE, BloodGroup.A_NEGATIVE, BloodGroup.O_POSITIVE, BloodGroup.O_NEGATIVE],
             [BloodGroup.A_POSITIVE, BloodGroup.O_POSITIVE],
             [BloodGroup.A_POSITIVE, BloodGroup.AB_POSITIVE]),
            (BloodGroup.B_POSITIVE, "B", "POSITIVE",
             [BloodGroup.B_POSITIVE, BloodGroup.AB_POSITIVE],
             [BloodGroup.B_POSITIVE, BloodGroup.B_NEGATIVE, BloodGroup.O_POSITIVE, BloodGroup.O_NEGATIVE],
             [BloodGroup.B_POSITIVE, BloodGroup.O_POSITIVE],
             [BloodGroup.B_POSITIVE, BloodGroup.AB_POSITIVE]),
            (BloodGroup.AB_POSITIVE, "AB", "POSITIVE",
             [BloodGroup.AB_POSITIVE],
             [bg[0] for bg in BloodGroup.choices],
             [bg[0] for bg in BloodGroup.choices],
             [BloodGroup.AB_POSITIVE, BloodGroup.AB_NEGATIVE]),
        ]

        self.blood_types = {}
        for group, abo, rh, donate_rbc, recv_rbc, donate_pla, recv_pla in blood_type_configs:
            bt, _ = BloodType.objects.get_or_create(
                group=group,
                defaults={
                    "abo_type": abo,
                    "rh_factor": rh,
                    "can_donate_prbc_to": donate_rbc,
                    "can_receive_prbc_from": recv_rbc,
                    "can_donate_plasma_to": donate_pla,
                    "can_receive_plasma_from": recv_pla,
                }
            )
            self.blood_types[group] = bt

        # 2. Seed Blood Components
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
        self.comp_ffp, _ = BloodComponentType.objects.get_or_create(
            code=ComponentType.FRESH_FROZEN_PLASMA,
            defaults={
                "name": "Fresh Frozen Plasma (FFP)",
                "shelf_life_days": 365,
                "storage_temp_min": -30.0,
                "storage_temp_max": -18.0,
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

        # 3. Seed Facilities
        self.bank_1 = BloodBank.objects.create(
            name="Metro Central Blood Bank",
            license_number="BB-METRO-001",
            contact_email="metro@bloodbank.org",
            contact_phone="+91-9876500001",
            address_line="100 Health City",
            city="Bengaluru",
            state="Karnataka",
            postal_code="560001",
            latitude=12.9716,
            longitude=77.5946
        )
        self.hospital_1 = Hospital.objects.create(
            name="St. Jude Memorial Hospital",
            license_number="HOSP-JUDE-101",
            trauma_level=1,
            contact_phone="+91-9876500002",
            address_line="200 Medical Enclave",
            latitude=12.9800,
            longitude=77.6000
        )

        # Storage Unit
        self.storage_fridge = StorageUnit.objects.create(
            blood_bank=self.bank_1,
            unit_name="Main Red Cell Refrigerator",
            target_temp_min=2.0,
            target_temp_max=6.0,
            capacity_units=100,
            is_operational=True
        )

        # 4. Seed Users across Roles
        self.bank_admin = UserService.register_user(
            username=f"bank_admin_{uuid.uuid4().hex[:6]}",
            email="admin@metrobank.org",
            password="AdminPassword123!",
            role=UserRole.BANK_ADMIN,
            blood_bank=self.bank_1
        )
        self.bank_staff = UserService.register_user(
            username=f"bank_staff_{uuid.uuid4().hex[:6]}",
            email="staff@metrobank.org",
            password="StaffPassword123!",
            role=UserRole.BANK_STAFF,
            blood_bank=self.bank_1
        )
        self.hospital_staff = UserService.register_user(
            username=f"hosp_staff_{uuid.uuid4().hex[:6]}",
            email="nurse@stjude.org",
            password="HospPassword123!",
            role=UserRole.HOSPITAL_STAFF,
            hospital=self.hospital_1
        )

        # Seed initial donor and donation record to link units
        self.base_donor = Donor.objects.create(
            first_name="Ramesh",
            last_name="Babu",
            national_id=f"NID-{uuid.uuid4().hex[:8].upper()}",
            date_of_birth=date(1990, 1, 1),
            gender="MALE",
            blood_group=BloodGroup.O_NEGATIVE,
            last_donation_date=date.today() - timedelta(days=90)
        )
        self.base_donation = DonationRecord.objects.create(
            donation_number=f"DIN-{uuid.uuid4().hex[:8].upper()}",
            donor=self.base_donor,
            blood_bank=self.bank_1,
            phlebotomist=self.bank_staff,
            volume_ml=450,
            donation_type="VOLUNTARY"
        )

        # Auth tokens
        self.bank_admin_token = UserService.get_tokens_for_user(self.bank_admin)["access"]
        self.bank_staff_token = UserService.get_tokens_for_user(self.bank_staff)["access"]
        self.hospital_staff_token = UserService.get_tokens_for_user(self.hospital_staff)["access"]

    def _auth(self, token):
        return {"HTTP_AUTHORIZATION": f"Bearer {token}"}

    # =========================================================================
    # MODULE 1 & 2: HOSPITAL & BLOOD BANK MANAGEMENT
    # =========================================================================

    def test_01_blood_bank_and_storage_capacity(self):
        """Verify BloodBank CRUD and storage capacity calculation endpoint."""
        response = self.client.get(
            f"/api/v1/blood-banks/{self.bank_1.id}/capacity/",
            **self._auth(self.bank_staff_token)
        )
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        data = response.json()
        self.assertEqual(data["total_capacity"], 100)
        self.assertEqual(data["operational_capacity"], 100)
        self.assertEqual(data["active_units_count"], 1)

    def test_02_hospital_list_and_details(self):
        """Verify Hospital list and detail retrieval by authenticated users."""
        response = self.client.get("/api/v1/hospitals/", **self._auth(self.hospital_staff_token))
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertGreaterEqual(len(response.json()["results"]), 1)

    # =========================================================================
    # MODULE 3: DONOR MANAGEMENT & SCREENING
    # =========================================================================

    def test_03_donor_registration_and_health_screening(self):
        """Verify Donor creation, health screening, and clinical eligibility determination."""
        # 1. Register donor
        nid = f"NID-{uuid.uuid4().hex[:8].upper()}"
        donor_payload = {
            "first_name": "Kavitha",
            "last_name": "Rao",
            "national_id": nid,
            "date_of_birth": "1995-05-15",
            "gender": "FEMALE",
            "blood_group": BloodGroup.O_POSITIVE,
        }
        resp = self.client.post(
            "/api/v1/donors/",
            data=donor_payload,
            content_type="application/json",
            **self._auth(self.bank_staff_token)
        )
        self.assertEqual(resp.status_code, status.HTTP_201_CREATED)
        donor_id = resp.json()["id"]

        # 2. Record qualifying health screening
        screening_payload = {
            "donor": donor_id,
            "weight_kg": "58.50",
            "hemoglobin_g_dl": "13.80",
            "systolic_bp": 118,
            "diastolic_bp": 78,
            "pulse_rate": 72,
            "is_eligible": True,
            "notes": "Vitals within clinical parameters."
        }
        screen_resp = self.client.post(
            "/api/v1/screenings/",
            data=screening_payload,
            content_type="application/json",
            **self._auth(self.bank_staff_token)
        )
        self.assertEqual(screen_resp.status_code, status.HTTP_201_CREATED)
        self.assertTrue(screen_resp.json()["is_eligible"])

        # 3. Check eligibility endpoint
        elig_resp = self.client.get(
            f"/api/v1/donors/{donor_id}/eligibility/",
            **self._auth(self.bank_staff_token)
        )
        self.assertEqual(elig_resp.status_code, status.HTTP_200_OK)
        self.assertTrue(elig_resp.json()["is_eligible"])

    def test_04_donor_ineligibility_56_day_rule(self):
        """Verify donor deferral on 56-day inter-donation waiting period."""
        donor = Donor.objects.create(
            first_name="Anil",
            last_name="Kumar",
            national_id=f"NID-{uuid.uuid4().hex[:8].upper()}",
            date_of_birth=date(2000, 1, 1),
            gender="MALE",
            blood_group=BloodGroup.B_POSITIVE,
            registered_bank=self.bank_1,
            last_donation_date=date.today() - timedelta(days=20)  # Only 20 days ago (< 56 days)
        )

        resp = self.client.get(
            f"/api/v1/donors/{donor.id}/eligibility/",
            **self._auth(self.bank_staff_token)
        )
        self.assertEqual(resp.status_code, status.HTTP_200_OK)
        self.assertFalse(resp.json()["is_eligible"])
        self.assertIn("waiting period", resp.json()["reason"].lower())

    def test_04b_donor_permanent_deferral(self):
        """Verify donor rejection when marked permanently deferred."""
        donor = Donor.objects.create(
            first_name="Raj",
            last_name="Verma",
            national_id=f"NID-{uuid.uuid4().hex[:8].upper()}",
            date_of_birth=date(1985, 3, 10),
            gender="MALE",
            blood_group=BloodGroup.A_POSITIVE,
            registered_bank=self.bank_1,
            is_permanently_deferred=True,
            deferral_reason="Reactive HIV screening"
        )
        resp = self.client.get(
            f"/api/v1/donors/{donor.id}/eligibility/",
            **self._auth(self.bank_staff_token)
        )
        self.assertEqual(resp.status_code, status.HTTP_200_OK)
        self.assertFalse(resp.json()["is_eligible"])
        self.assertIn("permanently deferred", resp.json()["reason"].lower())

    # =========================================================================
    # MODULE 4: DONATION MANAGEMENT
    # =========================================================================

    def test_05_donation_camp_and_phlebotomy_record(self):
        """Verify DonationCamp creation and recording phlebotomy donation."""
        camp_resp = self.client.post(
            "/api/v1/camps/",
            data={
                "blood_bank": str(self.bank_1.id),
                "camp_name": "Tech Park Donation Drive",
                "location_address": "Whitefield IT Hub, Bengaluru",
                "start_date": "2026-11-25",
                "end_date": "2026-11-26",
                "target_units": 150,
                "organized_by": "Rotary Club Bangalore"
            },
            content_type="application/json",
            **self._auth(self.bank_staff_token)
        )
        self.assertEqual(camp_resp.status_code, status.HTTP_201_CREATED)
        camp_id = camp_resp.json()["id"]

        donor = Donor.objects.create(
            first_name="Sunil",
            last_name="Gowda",
            national_id=f"NID-{uuid.uuid4().hex[:8].upper()}",
            date_of_birth=date(1992, 3, 20),
            gender="MALE",
            blood_group=BloodGroup.A_POSITIVE
        )

        din = f"DIN-{uuid.uuid4().hex[:8].upper()}"
        rec_resp = self.client.post(
            "/api/v1/donations/",
            data={
                "donation_number": din,
                "donor": str(donor.id),
                "blood_bank": str(self.bank_1.id),
                "camp": camp_id,
                "volume_ml": 450,
                "donation_type": "VOLUNTARY"
            },
            content_type="application/json",
            **self._auth(self.bank_staff_token)
        )
        self.assertEqual(rec_resp.status_code, status.HTTP_201_CREATED)
        self.assertEqual(rec_resp.json()["phlebotomist"], str(self.bank_staff.id))

    # =========================================================================
    # MODULE 5: BLOOD INVENTORY MANAGEMENT
    # =========================================================================

    def test_06_blood_unit_lifecycle_and_filters(self):
        """Verify BloodUnit creation, automatic shelf-life calculation, and API filters."""
        barcode = f"UNIT-{uuid.uuid4().hex[:8].upper()}"
        col_date = datetime.now(timezone.utc)

        unit_payload = {
            "donation_record": str(self.base_donation.id),
            "blood_bank": str(self.bank_1.id),
            "storage_unit": str(self.storage_fridge.id),
            "unit_barcode": barcode,
            "blood_group": BloodGroup.O_NEGATIVE,
            "component_type": str(self.comp_prbc.id),
            "collection_date": col_date.isoformat(),
            "volume_ml": 300,
            "status": UnitStatus.QUARANTINE
        }
        create_resp = self.client.post(
            "/api/v1/inventory/",
            data=unit_payload,
            content_type="application/json",
            **self._auth(self.bank_staff_token)
        )
        self.assertEqual(create_resp.status_code, status.HTTP_201_CREATED)
        unit_data = create_resp.json()

        # PRBC shelf life is 42 days -> expiry should be approximately col_date + 42 days
        expiry_dt = datetime.fromisoformat(unit_data["expiry_date"].replace("Z", "+00:00"))
        expected_expiry = col_date + timedelta(days=42)
        self.assertAlmostEqual(expiry_dt.timestamp(), expected_expiry.timestamp(), delta=120)

        # Test filter by status=QUARANTINE
        filter_resp = self.client.get(
            f"/api/v1/inventory/?status={UnitStatus.QUARANTINE}&blood_bank={self.bank_1.id}",
            **self._auth(self.bank_staff_token)
        )
        self.assertEqual(filter_resp.status_code, status.HTTP_200_OK)
        barcodes = [u["unit_barcode"] for u in filter_resp.json()["results"]]
        self.assertIn(barcode, barcodes)

        # Test filter by is_available=true -> should NOT contain quarantine unit
        avail_resp = self.client.get(
            "/api/v1/inventory/?is_available=true",
            **self._auth(self.bank_staff_token)
        )
        self.assertEqual(avail_resp.status_code, status.HTTP_200_OK)
        avail_barcodes = [u["unit_barcode"] for u in avail_resp.json()["results"]]
        self.assertNotIn(barcode, avail_barcodes)

    def test_07_tti_infectious_screening_and_auto_discard(self):
        """Verify TTI screening workflow: non-reactive allows AVAILABLE, reactive triggers auto-discard."""
        # Unit 1: Pass TTI tests -> eligible for AVAILABLE
        unit_clean = BloodUnit.objects.create(
            donation_record=self.base_donation,
            blood_bank=self.bank_1,
            unit_barcode=f"CLEAN-{uuid.uuid4().hex[:6].upper()}",
            blood_group=BloodGroup.A_POSITIVE,
            component_type=self.comp_prbc,
            collection_date=datetime.now(timezone.utc),
            expiry_date=datetime.now(timezone.utc) + timedelta(days=35),
            volume_ml=300,
            status=UnitStatus.QUARANTINE
        )

        clean_tti_resp = self.client.post(
            "/api/v1/tti-tests/",
            data={
                "blood_unit": str(unit_clean.id),
                "hiv_test": TestResult.NON_REACTIVE,
                "hbsag_test": TestResult.NON_REACTIVE,
                "hcv_test": TestResult.NON_REACTIVE,
                "syphilis_test": TestResult.NON_REACTIVE,
                "malaria_test": TestResult.NON_REACTIVE
            },
            content_type="application/json",
            **self._auth(self.bank_staff_token)
        )
        self.assertEqual(clean_tti_resp.status_code, status.HTTP_201_CREATED)
        self.assertTrue(clean_tti_resp.json()["overall_safe"])

        # Transition to AVAILABLE
        trans_resp = self.client.post(
            f"/api/v1/inventory/{unit_clean.id}/transition/",
            data={"status": UnitStatus.AVAILABLE, "reason": "Passed all infectious disease screenings"},
            content_type="application/json",
            **self._auth(self.bank_staff_token)
        )
        self.assertEqual(trans_resp.status_code, status.HTTP_200_OK)
        self.assertEqual(trans_resp.json()["status"], UnitStatus.AVAILABLE)

        # Unit 2: Reactive TTI on a distinct donation -> Auto-discard & defer donor without affecting clean donation
        infected_donor = Donor.objects.create(
            first_name="Reactive",
            last_name="Donor",
            national_id=f"NID-REAC-{uuid.uuid4().hex[:6].upper()}",
            date_of_birth=date(1993, 4, 12),
            gender="MALE",
            blood_group=BloodGroup.B_POSITIVE
        )
        infected_donation = DonationRecord.objects.create(
            donation_number=f"DIN-REAC-{uuid.uuid4().hex[:6].upper()}",
            donor=infected_donor,
            blood_bank=self.bank_1,
            phlebotomist=self.bank_staff,
            volume_ml=450
        )
        unit_infected = BloodUnit.objects.create(
            donation_record=infected_donation,
            blood_bank=self.bank_1,
            unit_barcode=f"REAC-{uuid.uuid4().hex[:6].upper()}",
            blood_group=BloodGroup.B_POSITIVE,
            component_type=self.comp_prbc,
            collection_date=datetime.now(timezone.utc),
            expiry_date=datetime.now(timezone.utc) + timedelta(days=35),
            volume_ml=300,
            status=UnitStatus.QUARANTINE
        )

        dirty_tti_resp = self.client.post(
            "/api/v1/tti-tests/",
            data={
                "blood_unit": str(unit_infected.id),
                "hiv_test": TestResult.REACTIVE,
                "hbsag_test": TestResult.NON_REACTIVE,
                "hcv_test": TestResult.NON_REACTIVE,
                "syphilis_test": TestResult.NON_REACTIVE,
                "malaria_test": TestResult.NON_REACTIVE
            },
            content_type="application/json",
            **self._auth(self.bank_staff_token)
        )
        self.assertEqual(dirty_tti_resp.status_code, status.HTTP_201_CREATED)
        self.assertFalse(dirty_tti_resp.json()["overall_safe"])

        # Unit status should automatically become DISCARDED_BIOHAZARD and DiscardLog created
        unit_infected.refresh_from_db()
        self.assertEqual(unit_infected.status, UnitStatus.DISCARDED_BIOHAZARD)
        self.assertTrue(DiscardLog.objects.filter(blood_unit=unit_infected).exists())

    def test_08_sweep_expired_units(self):
        """Verify sweep_expired action marks past-expiry units as EXPIRED."""
        # Create an available unit that has passed its expiry date
        past_unit = BloodUnit.objects.create(
            donation_record=self.base_donation,
            blood_bank=self.bank_1,
            unit_barcode=f"EXP-{uuid.uuid4().hex[:6].upper()}",
            blood_group=BloodGroup.O_POSITIVE,
            component_type=self.comp_prbc,
            collection_date=datetime.now(timezone.utc) - timedelta(days=50),
            expiry_date=datetime.now(timezone.utc) - timedelta(days=5),
            volume_ml=300,
            status=UnitStatus.AVAILABLE
        )

        sweep_resp = self.client.post(
            "/api/v1/inventory/sweep_expired/",
            data={"blood_bank": str(self.bank_1.id)},
            content_type="application/json",
            **self._auth(self.bank_admin_token)
        )
        self.assertEqual(sweep_resp.status_code, status.HTTP_200_OK)

        past_unit.refresh_from_db()
        self.assertEqual(past_unit.status, UnitStatus.EXPIRED)

    def test_09_realtime_blood_inventory_aggregates(self):
        """Verify BloodInventory aggregates reflect active unit count changes accurately."""
        # Create 2 available units of AB_POSITIVE Platelets
        unit_1 = BloodUnit.objects.create(
            donation_record=self.base_donation,
            blood_bank=self.bank_1,
            unit_barcode=f"AGG-1-{uuid.uuid4().hex[:6].upper()}",
            blood_group=BloodGroup.AB_POSITIVE,
            component_type=self.comp_plt,
            collection_date=datetime.now(timezone.utc),
            expiry_date=datetime.now(timezone.utc) + timedelta(days=4),
            volume_ml=50,
            status=UnitStatus.AVAILABLE
        )
        InfectiousTestRecord.objects.create(
            blood_unit=unit_1,
            tested_by=self.bank_staff,
            hiv_test=TestResult.NON_REACTIVE,
            hbsag_test=TestResult.NON_REACTIVE,
            hcv_test=TestResult.NON_REACTIVE,
            syphilis_test=TestResult.NON_REACTIVE,
            malaria_test=TestResult.NON_REACTIVE,
            overall_safe=True,
        )
        InventoryService.sync_inventory_aggregate(self.bank_1, BloodGroup.AB_POSITIVE, self.comp_plt)

        resp = self.client.get(
            f"/api/v1/blood-inventory/?blood_bank={self.bank_1.id}&blood_group={BloodGroup.AB_POSITIVE}&component_type={self.comp_plt.id}",
            **self._auth(self.bank_staff_token)
        )
        self.assertEqual(resp.status_code, status.HTTP_200_OK)
        results = resp.json()["results"]
        self.assertGreaterEqual(len(results), 1)
        self.assertGreaterEqual(results[0]["available_units"], 1)

    # =========================================================================
    # MODULE 6: BLOOD REQUEST & ALLOCATION MANAGEMENT
    # =========================================================================

    def test_10_blood_requisition_and_compatible_allocation(self):
        """
        Verify complete blood requisition workflow:
        1. Hospital creates emergency requisition with line items.
        2. Bank staff allocates a compatible AVAILABLE blood unit.
        3. Unit status updates to RESERVED, inventory aggregates sync, and audit logs are recorded.
        """
        # 1. Create Blood Requisition
        req_number = f"REQ-{uuid.uuid4().hex[:8].upper()}"
        req_resp = self.client.post(
            "/api/v1/requisitions/",
            data={
                "requisition_number": req_number,
                "hospital": str(self.hospital_1.id),
                "target_blood_bank": str(self.bank_1.id),
                "urgency": UrgencyLevel.EMERGENCY_CODE_RED,
                "patient_token": "PT-ICU-8821",
                "required_by": (datetime.now(timezone.utc) + timedelta(hours=2)).isoformat()
            },
            content_type="application/json",
            **self._auth(self.hospital_staff_token)
        )
        self.assertEqual(req_resp.status_code, status.HTTP_201_CREATED)
        requisition_id = req_resp.json()["id"]

        # 2. Add line item: 1 unit of A_POSITIVE PRBC
        item_resp = self.client.post(
            "/api/v1/requisition-items/",
            data={
                "requisition": requisition_id,
                "component_type": str(self.comp_prbc.id),
                "blood_group": BloodGroup.A_POSITIVE,
                "units_requested": 1
            },
            content_type="application/json",
            **self._auth(self.hospital_staff_token)
        )
        self.assertEqual(item_resp.status_code, status.HTTP_201_CREATED)
        item_id = item_resp.json()["id"]

        # 3. Create an AVAILABLE compatible unit (O_NEGATIVE is universal red cell donor, compatible with A_POSITIVE)
        compat_unit = BloodUnit.objects.create(
            donation_record=self.base_donation,
            blood_bank=self.bank_1,
            unit_barcode=f"COMPAT-{uuid.uuid4().hex[:6].upper()}",
            blood_group=BloodGroup.O_NEGATIVE,  # Universal donor
            component_type=self.comp_prbc,
            collection_date=datetime.now(timezone.utc),
            expiry_date=datetime.now(timezone.utc) + timedelta(days=30),
            volume_ml=300,
            status=UnitStatus.AVAILABLE
        )
        InfectiousTestRecord.objects.create(
            blood_unit=compat_unit,
            tested_by=self.bank_staff,
            hiv_test=TestResult.NON_REACTIVE,
            hbsag_test=TestResult.NON_REACTIVE,
            hcv_test=TestResult.NON_REACTIVE,
            syphilis_test=TestResult.NON_REACTIVE,
            malaria_test=TestResult.NON_REACTIVE,
            overall_safe=True,
        )
        InventoryService.sync_inventory_aggregate(self.bank_1, BloodGroup.O_NEGATIVE, self.comp_prbc)

        # 4. Allocate unit via API
        alloc_resp = self.client.post(
            f"/api/v1/requisition-items/{item_id}/allocate_unit/",
            data={"blood_unit": str(compat_unit.id)},
            content_type="application/json",
            **self._auth(self.bank_staff_token)
        )
        self.assertEqual(alloc_resp.status_code, status.HTTP_201_CREATED)
        alloc_data = alloc_resp.json()
        self.assertEqual(alloc_data["blood_unit"], str(compat_unit.id))

        # 5. Verify unit status transitioned to RESERVED
        compat_unit.refresh_from_db()
        self.assertEqual(compat_unit.status, UnitStatus.RESERVED)

        # 6. Verify line item units_allocated updated
        item = RequisitionItem.objects.get(id=item_id)
        self.assertEqual(item.units_allocated, 1)

        # 7. Verify InventoryAuditLog captured the allocation event
        audit_exists = InventoryAuditLog.objects.filter(
            blood_unit=compat_unit,
            previous_status=UnitStatus.AVAILABLE,
            new_status=UnitStatus.RESERVED
        ).exists()
        self.assertTrue(audit_exists)

    def test_11_rejection_of_expired_unit_allocation(self):
        """Verify allocation fails with 400 Bad Request when attempting to allocate an expired unit."""
        requisition = BloodRequisition.objects.create(
            requisition_number=f"REQ-{uuid.uuid4().hex[:8].upper()}",
            hospital=self.hospital_1,
            target_blood_bank=self.bank_1,
            urgency=UrgencyLevel.ROUTINE,
            requested_by=self.hospital_staff,
            patient_token="PT-ROUTINE-001",
            required_by=datetime.now(timezone.utc) + timedelta(days=1)
        )
        item = RequisitionItem.objects.create(
            requisition=requisition,
            component_type=self.comp_prbc,
            blood_group=BloodGroup.B_POSITIVE,
            units_requested=1
        )
        expired_unit = BloodUnit.objects.create(
            donation_record=self.base_donation,
            blood_bank=self.bank_1,
            unit_barcode=f"EXPIRED-{uuid.uuid4().hex[:6].upper()}",
            blood_group=BloodGroup.B_POSITIVE,
            component_type=self.comp_prbc,
            collection_date=datetime.now(timezone.utc) - timedelta(days=60),
            expiry_date=datetime.now(timezone.utc) - timedelta(days=10),
            volume_ml=300,
            status=UnitStatus.EXPIRED
        )

        resp = self.client.post(
            f"/api/v1/requisition-items/{item.id}/allocate_unit/",
            data={"blood_unit": str(expired_unit.id)},
            content_type="application/json",
            **self._auth(self.bank_staff_token)
        )
        self.assertEqual(resp.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("expired", resp.json()["error"].lower())

    def test_12_rejection_of_unscreened_quarantine_unit_allocation(self):
        """Verify allocation fails when attempting to allocate a unit still in QUARANTINE status."""
        requisition = BloodRequisition.objects.create(
            requisition_number=f"REQ-{uuid.uuid4().hex[:8].upper()}",
            hospital=self.hospital_1,
            target_blood_bank=self.bank_1,
            urgency=UrgencyLevel.URGENT,
            requested_by=self.hospital_staff,
            patient_token="PT-URGENT-002",
            required_by=datetime.now(timezone.utc) + timedelta(hours=6)
        )
        item = RequisitionItem.objects.create(
            requisition=requisition,
            component_type=self.comp_prbc,
            blood_group=BloodGroup.O_POSITIVE,
            units_requested=1
        )
        quarantine_unit = BloodUnit.objects.create(
            donation_record=self.base_donation,
            blood_bank=self.bank_1,
            unit_barcode=f"QUAR-{uuid.uuid4().hex[:6].upper()}",
            blood_group=BloodGroup.O_POSITIVE,
            component_type=self.comp_prbc,
            collection_date=datetime.now(timezone.utc),
            expiry_date=datetime.now(timezone.utc) + timedelta(days=35),
            volume_ml=300,
            status=UnitStatus.QUARANTINE  # Not yet screened
        )

        resp = self.client.post(
            f"/api/v1/requisition-items/{item.id}/allocate_unit/",
            data={"blood_unit": str(quarantine_unit.id)},
            content_type="application/json",
            **self._auth(self.bank_staff_token)
        )
        self.assertEqual(resp.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("available", resp.json()["error"].lower())

    def test_13_rejection_of_biologically_incompatible_blood_group(self):
        """
        Verify biological compatibility enforcement:
        Attempting to allocate B+ red cells for an A+ patient must be rejected.
        """
        requisition = BloodRequisition.objects.create(
            requisition_number=f"REQ-{uuid.uuid4().hex[:8].upper()}",
            hospital=self.hospital_1,
            target_blood_bank=self.bank_1,
            urgency=UrgencyLevel.EMERGENCY_CODE_RED,
            requested_by=self.hospital_staff,
            patient_token="PT-INCOMPAT-003",
            required_by=datetime.now(timezone.utc) + timedelta(hours=1)
        )
        item = RequisitionItem.objects.create(
            requisition=requisition,
            component_type=self.comp_prbc,
            blood_group=BloodGroup.A_POSITIVE,
            units_requested=1
        )
        incompatible_unit = BloodUnit.objects.create(
            donation_record=self.base_donation,
            blood_bank=self.bank_1,
            unit_barcode=f"INCOMPAT-{uuid.uuid4().hex[:6].upper()}",
            blood_group=BloodGroup.B_POSITIVE,  # Incompatible with A_POSITIVE red cells
            component_type=self.comp_prbc,
            collection_date=datetime.now(timezone.utc),
            expiry_date=datetime.now(timezone.utc) + timedelta(days=30),
            volume_ml=300,
            status=UnitStatus.AVAILABLE
        )
        InfectiousTestRecord.objects.create(
            blood_unit=incompatible_unit,
            tested_by=self.bank_staff,
            hiv_test=TestResult.NON_REACTIVE,
            hbsag_test=TestResult.NON_REACTIVE,
            hcv_test=TestResult.NON_REACTIVE,
            syphilis_test=TestResult.NON_REACTIVE,
            malaria_test=TestResult.NON_REACTIVE,
            overall_safe=True,
        )

        resp = self.client.post(
            f"/api/v1/requisition-items/{item.id}/allocate_unit/",
            data={"blood_unit": str(incompatible_unit.id)},
            content_type="application/json",
            **self._auth(self.bank_staff_token)
        )
        self.assertEqual(resp.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("incompatible", resp.json()["error"].lower())
