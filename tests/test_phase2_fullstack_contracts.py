"""
Phase 2 Full-Stack Frontend-Backend Integration Contract & Workflow Tests.

Verifies all API contracts repaired in Phase 2 against the isolated PostgreSQL test DB:
- /api/v1/notifications/ removed (404) and /api/v1/alerts/ + resolve workflow (RBAC enforced)
- JWT refresh rotation (new access + rotated refresh; old refresh rejected)
- Password change contract (confirm_password required, rejects legacy new_password_confirm)
- Additive serializer fields on Donor, DonationRecord, BloodBank, and Hospital
- Analytics overview real PostgreSQL KPIs (empty DB zeros, populated counts, bank isolation, RBAC)
- CWD-independent SHAP plot & Federated Learning JSON resolution
- Protected SHAP diagnostic plots (401 unauth, 403 DONOR, 200 PNG for BANK_STAFF)
- Exact UI creation payloads & 2-step RequisitionItem allocation via item.id
- inventory sweep_expired returning expired_units_swept count
- Complete dual-party Inter-Bank Sharing handshake (normal delivery, Cryo breach rejection,
  supplier rejection, and pre-dispatch cancellation releasing reserved units)
"""

import os
import uuid
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

from django.conf import settings
from django.test import Client, TransactionTestCase
from rest_framework import status

from analytics.services import ExplainabilityService, FederatedLearningStatusService
from blood_requests.models import BloodRequisition, RequisitionItem
from blood_transfers.models import BloodTransfer, ShortageReport
from common.models import (
    AlertSeverity,
    BloodGroup,
    ComponentType,
    TestResult,
    TransferStatus,
    UnitStatus,
    UrgencyLevel,
    UserRole,
)
from donations.models import DonationRecord
from donors.models import Donor
from hospitals.models import BloodBank, Hospital, StorageUnit
from inventory.models import BloodComponentType, BloodUnit, InfectiousTestRecord
from notifications.models import SystemAlert
from users.models import CustomUser


class Phase2FullStackContractsTestCase(TransactionTestCase):
    def setUp(self):
        self.client = Client()
        self.now = datetime.now(timezone.utc)
        self.password = "StrongTestPass!2026"

        self.prbc, _ = BloodComponentType.objects.get_or_create(
            code=ComponentType.PACKED_RED_BLOOD_CELLS,
            defaults={
                "name": "Packed Red Blood Cells (PRBC)",
                "shelf_life_days": 42,
                "storage_temp_min": 2.0,
                "storage_temp_max": 6.0,
            },
        )
        self.cryo, _ = BloodComponentType.objects.get_or_create(
            code=ComponentType.CRYOPRECIPITATE,
            defaults={
                "name": "Cryoprecipitate",
                "shelf_life_days": 365,
                "storage_temp_min": -40.0,
                "storage_temp_max": -18.0,
            },
        )

        self.bank_a = BloodBank.objects.create(
            name="Metro Test Bank",
            license_number=f"MT-{uuid.uuid4().hex[:6].upper()}",
            contact_email="metro@test.org",
            contact_phone="9990001111",
            address_line="1 Metro Plaza",
            city="Bengaluru",
            state="KA",
            postal_code="560001",
            latitude=12.9716,
            longitude=77.5946,
        )
        self.bank_b = BloodBank.objects.create(
            name="Apex Test Bank",
            license_number=f"AT-{uuid.uuid4().hex[:6].upper()}",
            contact_email="apex@test.org",
            contact_phone="9990002222",
            address_line="2 Apex Ave",
            city="Mysuru",
            state="KA",
            postal_code="570001",
            latitude=12.2958,
            longitude=76.6394,
        )
        self.storage_a = StorageUnit.objects.create(
            blood_bank=self.bank_a,
            unit_name="Metro Fridge 1",
            target_temp_min=2.0,
            target_temp_max=6.0,
            capacity_units=120,
        )
        self.storage_b = StorageUnit.objects.create(
            blood_bank=self.bank_b,
            unit_name="Apex Fridge 1",
            target_temp_min=2.0,
            target_temp_max=6.0,
            capacity_units=80,
        )
        self.hospital_a = Hospital.objects.create(
            name="City Trauma Hospital",
            license_number=f"CTH-{uuid.uuid4().hex[:6].upper()}",
            trauma_level=1,
            contact_phone="8880001111",
            address_line="10 Trauma Rd",
            latitude=12.96,
            longitude=77.60,
        )

        self.sysadmin = CustomUser.objects.create_user(
            username="p2_sysadmin",
            email="p2_sysadmin@test.org",
            password=self.password,
            role=UserRole.SYSTEM_ADMIN,
        )
        self.staff_a = CustomUser.objects.create_user(
            username="p2_staff_a",
            email="p2_staff_a@test.org",
            password=self.password,
            role=UserRole.BANK_STAFF,
            blood_bank=self.bank_a,
        )
        self.staff_b = CustomUser.objects.create_user(
            username="p2_staff_b",
            email="p2_staff_b@test.org",
            password=self.password,
            role=UserRole.BANK_STAFF,
            blood_bank=self.bank_b,
        )
        self.hosp_user = CustomUser.objects.create_user(
            username="p2_hosp",
            email="p2_hosp@test.org",
            password=self.password,
            role=UserRole.HOSPITAL_STAFF,
            hospital=self.hospital_a,
        )
        self.donor_user = CustomUser.objects.create_user(
            username="p2_donor",
            email="p2_donor@test.org",
            password=self.password,
            role=UserRole.DONOR,
        )

        self.seed_donor = Donor.objects.create(
            first_name="Seed",
            last_name="Donor",
            national_id=f"SD-{uuid.uuid4().hex[:6].upper()}",
            date_of_birth=date(1990, 1, 1),
            gender="MALE",
            blood_group=BloodGroup.O_POSITIVE,
        )

    def _auth_header(self, username, password=None):
        resp = self.client.post(
            "/api/v1/auth/login/",
            data={"username": username, "password": password or self.password},
            content_type="application/json",
        )
        self.assertEqual(resp.status_code, status.HTTP_200_OK, resp.content)
        tokens = resp.json()["tokens"]
        return {"HTTP_AUTHORIZATION": f"Bearer {tokens['access']}"}, tokens

    def _make_unit(self, bank, storage, comp, group=BloodGroup.O_POSITIVE, unit_status=UnitStatus.AVAILABLE, days=20):
        donation = DonationRecord.objects.create(
            donation_number=f"DN-{uuid.uuid4().hex[:8].upper()}",
            donor=self.seed_donor,
            blood_bank=bank,
            donation_type="VOLUNTARY",
            volume_ml=450,
        )
        unit = BloodUnit.objects.create(
            unit_barcode=f"P2-{uuid.uuid4().hex[:8].upper()}",
            donation_record=donation,
            blood_bank=bank,
            storage_unit=storage,
            component_type=comp,
            blood_group=group,
            status=unit_status,
            volume_ml=300,
            collection_date=self.now - timedelta(days=2),
            expiry_date=self.now + timedelta(days=days),
        )
        if unit_status == UnitStatus.AVAILABLE and days > 0:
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

    def test_notifications_route_removed_and_alerts_workflow(self):
        hdr_a, _ = self._auth_header("p2_staff_a")
        hdr_donor, _ = self._auth_header("p2_donor")

        # Legacy wrong path is not mounted
        self.assertEqual(
            self.client.get("/api/v1/notifications/", **hdr_a).status_code,
            status.HTTP_404_NOT_FOUND,
        )

        alert = SystemAlert.objects.create(
            blood_bank=self.bank_a,
            severity=AlertSeverity.WARNING,
            title="Low O+ Stock",
            message="Threshold alert",
        )

        # Donor forbidden
        self.assertEqual(
            self.client.get("/api/v1/alerts/", **hdr_donor).status_code,
            status.HTTP_403_FORBIDDEN,
        )

        # Bank staff sees own alert and can resolve it
        list_resp = self.client.get("/api/v1/alerts/", **hdr_a)
        self.assertEqual(list_resp.status_code, status.HTTP_200_OK)
        rows = list_resp.json().get("results", list_resp.json())
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["id"], str(alert.id))
        self.assertEqual(rows[0]["blood_bank_name"], self.bank_a.name)

        res_resp = self.client.post(f"/api/v1/alerts/{alert.id}/resolve/", **hdr_a)
        self.assertEqual(res_resp.status_code, status.HTTP_200_OK)
        alert.refresh_from_db()
        self.assertTrue(alert.is_resolved)

    def test_jwt_refresh_rotation_and_password_change_contract(self):
        _, tokens = self._auth_header("p2_donor")
        old_refresh = tokens["refresh"]

        # Refresh returns rotated refresh + new access
        ref1 = self.client.post(
            "/api/v1/auth/token/refresh/",
            data={"refresh": old_refresh},
            content_type="application/json",
        )
        self.assertEqual(ref1.status_code, status.HTTP_200_OK, ref1.content)
        ref1_data = ref1.json()
        self.assertIn("access", ref1_data)
        self.assertIn("refresh", ref1_data)
        new_refresh = ref1_data["refresh"]
        self.assertNotEqual(new_refresh, old_refresh)

        # Old refresh token is blacklisted/rejected
        ref_old = self.client.post(
            "/api/v1/auth/token/refresh/",
            data={"refresh": old_refresh},
            content_type="application/json",
        )
        self.assertEqual(ref_old.status_code, status.HTTP_401_UNAUTHORIZED)

        # New rotated refresh token works
        ref2 = self.client.post(
            "/api/v1/auth/token/refresh/",
            data={"refresh": new_refresh},
            content_type="application/json",
        )
        self.assertEqual(ref2.status_code, status.HTTP_200_OK)

        # Password change rejects legacy key name and accepts confirm_password
        auth_hdr = {"HTTP_AUTHORIZATION": f"Bearer {ref2.json()['access']}"}
        bad = self.client.post(
            "/api/v1/auth/password-change/",
            data={
                "old_password": self.password,
                "new_password": "NewStrongPass!2027",
                "new_password_confirm": "NewStrongPass!2027",
            },
            content_type="application/json",
            **auth_hdr,
        )
        self.assertEqual(bad.status_code, status.HTTP_400_BAD_REQUEST)

        good = self.client.post(
            "/api/v1/auth/password-change/",
            data={
                "old_password": self.password,
                "new_password": "NewStrongPass!2027",
                "confirm_password": "NewStrongPass!2027",
            },
            content_type="application/json",
            **auth_hdr,
        )
        self.assertEqual(good.status_code, status.HTTP_200_OK, good.content)

        # Previous refresh token is revoked after password change
        ref_after_pw = self.client.post(
            "/api/v1/auth/token/refresh/",
            data={"refresh": ref2.json()["refresh"]},
            content_type="application/json",
        )
        self.assertEqual(ref_after_pw.status_code, status.HTTP_401_UNAUTHORIZED)

    def test_serializer_computed_fields_and_tti_status_states(self):
        hdr_sys, _ = self._auth_header("p2_sysadmin")

        # BloodBank computed fields
        bb_resp = self.client.get(f"/api/v1/blood-banks/{self.bank_a.id}/", **hdr_sys)
        self.assertEqual(bb_resp.status_code, status.HTTP_200_OK)
        self.assertEqual(bb_resp.json()["storage_units_count"], 1)
        self.assertEqual(bb_resp.json()["total_capacity_units"], 120)

        # Hospital computed field
        hosp_resp = self.client.get(f"/api/v1/hospitals/{self.hospital_a.id}/", **hdr_sys)
        self.assertEqual(hosp_resp.status_code, status.HTTP_200_OK)
        self.assertIn("trauma_level_display", hosp_resp.json())

        # Donor computed fields
        donor = Donor.objects.create(
            first_name="Asha",
            last_name="Rao",
            national_id=f"NID-{uuid.uuid4().hex[:6].upper()}",
            date_of_birth=date(1995, 5, 10),
            gender="FEMALE",
            blood_group=BloodGroup.O_NEGATIVE,
        )
        d_resp = self.client.get(f"/api/v1/donors/{donor.id}/", **hdr_sys)
        self.assertEqual(d_resp.status_code, status.HTTP_200_OK)
        self.assertTrue(d_resp.json()["is_eligible"])
        self.assertIn("eligibility_reason", d_resp.json())
        self.assertEqual(d_resp.json()["total_donations"], 0)

        # DonationRecord tti_status: PENDING_COMPONENT
        don1 = DonationRecord.objects.create(
            donation_number=f"DON-{uuid.uuid4().hex[:6].upper()}",
            donor=donor,
            blood_bank=self.bank_a,
            donation_type="VOLUNTARY",
            volume_ml=450,
        )
        r1 = self.client.get(f"/api/v1/donations/{don1.id}/", **hdr_sys).json()
        self.assertEqual(r1["blood_group"], BloodGroup.O_NEGATIVE)
        self.assertEqual(r1["derived_units_count"], 0)
        self.assertEqual(r1["tti_status"], "PENDING_COMPONENT")

        # QUARANTINE_PENDING
        u1 = BloodUnit.objects.create(
            unit_barcode=f"Q-{uuid.uuid4().hex[:6].upper()}",
            blood_bank=self.bank_a,
            storage_unit=self.storage_a,
            donation_record=don1,
            component_type=self.prbc,
            blood_group=BloodGroup.O_NEGATIVE,
            status=UnitStatus.QUARANTINE,
            volume_ml=300,
            collection_date=self.now - timedelta(days=1),
            expiry_date=self.now + timedelta(days=30),
        )
        r2 = self.client.get(f"/api/v1/donations/{don1.id}/", **hdr_sys).json()
        self.assertEqual(r2["derived_units_count"], 1)
        self.assertEqual(r2["tti_status"], "QUARANTINE_PENDING")

        # CLEARED_SAFE
        tti = InfectiousTestRecord.objects.create(
            blood_unit=u1,
            hiv_test=TestResult.NON_REACTIVE,
            hbsag_test=TestResult.NON_REACTIVE,
            hcv_test=TestResult.NON_REACTIVE,
            syphilis_test=TestResult.NON_REACTIVE,
            malaria_test=TestResult.NON_REACTIVE,
            overall_safe=True,
        )
        r3 = self.client.get(f"/api/v1/donations/{don1.id}/", **hdr_sys).json()
        self.assertEqual(r3["tti_status"], "CLEARED_SAFE")

        # REACTIVE_DISCARDED
        tti.hiv_test = TestResult.REACTIVE
        tti.overall_safe = False
        tti.save()
        u1.status = UnitStatus.DISCARDED_BIOHAZARD
        u1.save()
        r4 = self.client.get(f"/api/v1/donations/{don1.id}/", **hdr_sys).json()
        self.assertEqual(r4["tti_status"], "REACTIVE_DISCARDED")

    def test_analytics_overview_empty_populated_and_rbac(self):
        hdr_a, _ = self._auth_header("p2_staff_a")
        hdr_sys, _ = self._auth_header("p2_sysadmin")
        hdr_hosp, _ = self._auth_header("p2_hosp")
        hdr_donor, _ = self._auth_header("p2_donor")

        # Forbidden for non-bank-staff roles
        self.assertEqual(
            self.client.get("/api/v1/analytics/overview/", **hdr_hosp).status_code,
            status.HTTP_403_FORBIDDEN,
        )
        self.assertEqual(
            self.client.get("/api/v1/analytics/overview/", **hdr_donor).status_code,
            status.HTTP_403_FORBIDDEN,
        )

        # Empty state returns clean zeros & 8 blood groups
        empty = self.client.get("/api/v1/analytics/overview/", **hdr_a)
        self.assertEqual(empty.status_code, status.HTTP_200_OK)
        ed = empty.json()
        self.assertEqual(ed["total_units"], 0)
        self.assertEqual(ed["total_available_units"], 0)
        self.assertEqual(ed["pending_requisitions"], 0)
        self.assertEqual(ed["unresolved_alerts"], 0)
        self.assertEqual(len(ed["inventory_by_group"]), 8)

        # Populate bank A and bank B separately to verify isolation
        self._make_unit(self.bank_a, self.storage_a, self.prbc, BloodGroup.O_POSITIVE, UnitStatus.AVAILABLE, days=1)
        self._make_unit(self.bank_a, self.storage_a, self.prbc, BloodGroup.A_NEGATIVE, UnitStatus.QUARANTINE, days=20)
        self._make_unit(self.bank_b, self.storage_b, self.prbc, BloodGroup.O_POSITIVE, UnitStatus.AVAILABLE, days=20)
        SystemAlert.objects.create(
            blood_bank=self.bank_a, severity=AlertSeverity.CRITICAL, title="Crit", message="msg"
        )

        pop_a = self.client.get("/api/v1/analytics/overview/", **hdr_a).json()
        self.assertEqual(pop_a["total_available_units"], 1)
        self.assertEqual(pop_a["units_in_quarantine"], 1)
        self.assertEqual(pop_a["units_expiring_48h"], 1)
        self.assertEqual(pop_a["total_units"], 2)
        self.assertEqual(pop_a["critical_alerts"], 1)

        # Cross-bank overview query denied for bank A staff
        self.assertEqual(
            self.client.get(f"/api/v1/analytics/overview/?blood_bank={self.bank_b.id}", **hdr_a).status_code,
            status.HTTP_403_FORBIDDEN,
        )

        # System admin sees combined total across both banks
        pop_sys = self.client.get("/api/v1/analytics/overview/", **hdr_sys).json()
        self.assertEqual(pop_sys["total_available_units"], 2)
        self.assertEqual(pop_sys["total_units"], 3)

    def test_cwd_independent_shap_plots_and_fl_status_and_plot_auth(self):
        hdr_a, _ = self._auth_header("p2_staff_a")
        hdr_donor, _ = self._auth_header("p2_donor")

        orig_cwd = os.getcwd()
        backend_dir = Path(settings.BASE_DIR).resolve()
        try:
            os.chdir(backend_dir)
            for plot_name in ("beeswarm", "bar", "waterfall"):
                p = ExplainabilityService.get_plot_path(plot_name)
                self.assertIsNotNone(p, f"Missing plot for {plot_name} from CWD={backend_dir}")
                self.assertTrue(os.path.exists(p))

            fl = FederatedLearningStatusService.get_federated_status()
            self.assertEqual(fl["current_round"], 10)
            self.assertEqual(len(fl["round_history"]), 10)
            self.assertEqual(len(fl["clients"]), 3)
            self.assertIn("local_loss_hub", fl["round_history"][0])
        finally:
            os.chdir(orig_cwd)

        # Protected plot endpoint enforces JWT & RBAC
        self.assertEqual(
            self.client.get("/api/v1/analytics/explainability/plots/beeswarm/").status_code,
            status.HTTP_401_UNAUTHORIZED,
        )
        self.assertEqual(
            self.client.get("/api/v1/analytics/explainability/plots/beeswarm/", **hdr_donor).status_code,
            status.HTTP_403_FORBIDDEN,
        )
        ok = self.client.get("/api/v1/analytics/explainability/plots/beeswarm/", **hdr_a)
        self.assertEqual(ok.status_code, status.HTTP_200_OK)
        self.assertEqual(ok["Content-Type"], "image/png")

        # Demand prediction & FL status endpoints work cleanly
        pred = self.client.get("/api/v1/analytics/demand-prediction/?horizon_days=30", **hdr_a)
        self.assertEqual(pred.status_code, status.HTTP_200_OK)
        self.assertEqual(pred.json()["horizon_days"], 30)
        self.assertEqual(len(pred.json()["trend_data"]), 30)

        fl_api = self.client.get("/api/v1/analytics/federated-learning/", **hdr_a)
        self.assertEqual(fl_api.status_code, status.HTTP_200_OK)
        self.assertEqual(len(fl_api.json()["clients"]), 3)

    def test_exact_ui_payloads_sweep_expired_and_requisition_item_allocation(self):
        hdr_sys, _ = self._auth_header("p2_sysadmin")
        hdr_a, _ = self._auth_header("p2_staff_a")

        # SysAdmin creates BloodBank & Hospital using exact UI fields
        bb_res = self.client.post(
            "/api/v1/blood-banks/",
            data={
                "name": "UI Created Bank",
                "license_number": f"UIB-{uuid.uuid4().hex[:6].upper()}",
                "contact_email": "uib@test.org",
                "contact_phone": "7770001111",
                "address_line": "100 UI Road",
                "city": "Hubballi",
                "state": "KA",
                "postal_code": "580001",
                "latitude": 15.3647,
                "longitude": 75.1240,
            },
            content_type="application/json",
            **hdr_sys,
        )
        self.assertEqual(bb_res.status_code, status.HTTP_201_CREATED, bb_res.content)

        hosp_res = self.client.post(
            "/api/v1/hospitals/",
            data={
                "name": "UI Created Hospital",
                "license_number": f"UIH-{uuid.uuid4().hex[:6].upper()}",
                "trauma_level": 2,
                "contact_phone": "7770002222",
                "address_line": "200 UI Blvd",
                "latitude": 15.37,
                "longitude": 75.13,
            },
            content_type="application/json",
            **hdr_sys,
        )
        self.assertEqual(hosp_res.status_code, status.HTTP_201_CREATED, hosp_res.content)

        # Staff A creates Donor & DonationRecord
        donor_res = self.client.post(
            "/api/v1/donors/",
            data={
                "first_name": "Kiran",
                "last_name": "Patel",
                "national_id": f"UI-NID-{uuid.uuid4().hex[:6].upper()}",
                "date_of_birth": "1992-08-14",
                "gender": "MALE",
                "blood_group": "O_POSITIVE",
            },
            content_type="application/json",
            **hdr_a,
        )
        self.assertEqual(donor_res.status_code, status.HTTP_201_CREATED, donor_res.content)
        donor_id = donor_res.json()["id"]

        don_res = self.client.post(
            "/api/v1/donations/",
            data={
                "donation_number": f"UI-DON-{uuid.uuid4().hex[:6].upper()}",
                "donor": donor_id,
                "blood_bank": str(self.bank_a.id),
                "donation_type": "VOLUNTARY",
                "volume_ml": 450,
            },
            content_type="application/json",
            **hdr_a,
        )
        self.assertEqual(don_res.status_code, status.HTTP_201_CREATED, don_res.content)
        donation_id = don_res.json()["id"]

        # Staff A creates BloodUnit in QUARANTINE (exact BloodInventoryPage.jsx payload)
        unit_res = self.client.post(
            "/api/v1/inventory/",
            data={
                "unit_barcode": f"UI-U-{uuid.uuid4().hex[:6].upper()}",
                "donation_record": donation_id,
                "blood_bank": str(self.bank_a.id),
                "storage_unit": str(self.storage_a.id),
                "component_type": self.prbc.id,
                "blood_group": "O_POSITIVE",
                "status": "QUARANTINE",
                "volume_ml": 300,
                "collection_date": self.now.isoformat(),
            },
            content_type="application/json",
            **hdr_a,
        )
        self.assertEqual(unit_res.status_code, status.HTTP_201_CREATED, unit_res.content)

        # sweep_expired enforces Bank Admin / System Admin RBAC and returns expired_units_swept count
        self._make_unit(self.bank_a, self.storage_a, self.prbc, BloodGroup.O_POSITIVE, UnitStatus.AVAILABLE, days=-2)
        sweep_denied = self.client.post("/api/v1/inventory/sweep_expired/", **hdr_a)
        self.assertEqual(sweep_denied.status_code, status.HTTP_403_FORBIDDEN)
        sweep_res = self.client.post("/api/v1/inventory/sweep_expired/", **hdr_sys)
        self.assertEqual(sweep_res.status_code, status.HTTP_200_OK, sweep_res.content)
        self.assertEqual(sweep_res.json().get("expired_units_swept"), 1)

        # 2-step requisition creation + allocate_unit via item.id
        alloc_unit = self._make_unit(self.bank_a, self.storage_a, self.prbc, BloodGroup.O_POSITIVE, UnitStatus.AVAILABLE, days=25)
        req_res = self.client.post(
            "/api/v1/requisitions/",
            data={
                "requisition_number": f"UI-REQ-{uuid.uuid4().hex[:6].upper()}",
                "hospital": str(self.hospital_a.id),
                "target_blood_bank": str(self.bank_a.id),
                "patient_token": "ANON-PT-1001",
                "urgency": UrgencyLevel.URGENT,
                "required_by": (self.now + timedelta(hours=6)).isoformat(),
            },
            content_type="application/json",
            **hdr_a,
        )
        self.assertEqual(req_res.status_code, status.HTTP_201_CREATED, req_res.content)
        req_id = req_res.json()["id"]

        item_res = self.client.post(
            "/api/v1/requisition-items/",
            data={
                "requisition": req_id,
                "component_type": str(self.prbc.id),
                "blood_group": BloodGroup.O_POSITIVE,
                "units_requested": 1,
            },
            content_type="application/json",
            **hdr_a,
        )
        self.assertEqual(item_res.status_code, status.HTTP_201_CREATED, item_res.content)
        item_id = item_res.json()["id"]

        alloc_res = self.client.post(
            f"/api/v1/requisition-items/{item_id}/allocate_unit/",
            data={"blood_unit": str(alloc_unit.id)},
            content_type="application/json",
            **hdr_a,
        )
        self.assertEqual(alloc_res.status_code, status.HTTP_201_CREATED, alloc_res.content)
        alloc_unit.refresh_from_db()
        self.assertEqual(alloc_unit.status, UnitStatus.RESERVED)

        # Shortage -> recommendations + surplus endpoints unwrap correctly
        self._make_unit(self.bank_b, self.storage_b, self.prbc, BloodGroup.O_POSITIVE, UnitStatus.AVAILABLE, days=25)
        shortage_res = self.client.post(
            "/api/v1/shortages/",
            data={
                "blood_bank": str(self.bank_a.id),
                "component_type": str(self.prbc.id),
                "blood_group": BloodGroup.O_POSITIVE,
                "units_needed": 1,
                "urgency": UrgencyLevel.URGENT,
                "clinical_reason": "Low regional stock",
            },
            content_type="application/json",
            **hdr_a,
        )
        self.assertEqual(shortage_res.status_code, status.HTTP_201_CREATED, shortage_res.content)
        shortage_id = shortage_res.json()["id"]

        rec_res = self.client.get(f"/api/v1/transfers/recommendations/?shortage_id={shortage_id}", **hdr_a)
        self.assertEqual(rec_res.status_code, status.HTTP_200_OK, rec_res.content)
        self.assertIsInstance(rec_res.json()["recommendations"], list)

        surplus_res = self.client.get("/api/v1/transfers/surplus/", **hdr_a)
        self.assertEqual(surplus_res.status_code, status.HTTP_200_OK, surplus_res.content)
        self.assertIsInstance(surplus_res.json()["surplus_inventory"], list)

    def test_complete_interbank_transfer_lifecycle_and_breach_and_reject_and_cancel(self):
        hdr_a, _ = self._auth_header("p2_staff_a")
        hdr_b, _ = self._auth_header("p2_staff_b")

        # === 1. Full successful PRBC handshake ===
        unit_ok = self._make_unit(self.bank_b, self.storage_b, self.prbc, BloodGroup.O_POSITIVE, UnitStatus.AVAILABLE, days=20)
        init = self.client.post(
            "/api/v1/transfers/",
            data={
                "requesting_bank": str(self.bank_a.id),
                "supplying_bank": str(self.bank_b.id),
                "component_type": str(self.prbc.id),
                "blood_group": BloodGroup.O_POSITIVE,
                "units_requested": 1,
                "priority": UrgencyLevel.URGENT,
                "clinical_justification": "Trauma replenishment",
            },
            content_type="application/json",
            **hdr_a,
        )
        self.assertEqual(init.status_code, status.HTTP_201_CREATED, init.content)
        trf_id = init.json()["id"]

        appr = self.client.post(
            f"/api/v1/transfers/{trf_id}/supplier_approve/",
            data={"units_approved": 1, "clinical_verification_notes": "Checked", "crossmatch_acknowledged": True},
            content_type="application/json",
            **hdr_b,
        )
        self.assertEqual(appr.status_code, status.HTTP_200_OK, appr.content)
        self.assertEqual(appr.json()["status"], TransferStatus.SUPPLIER_APPROVED)

        conf = self.client.post(
            f"/api/v1/transfers/{trf_id}/requester_confirm/",
            data={"comments": "Confirmed"},
            content_type="application/json",
            **hdr_a,
        )
        self.assertEqual(conf.status_code, status.HTTP_200_OK, conf.content)
        self.assertEqual(conf.json()["status"], TransferStatus.REQUESTER_CONFIRMED)

        pkg = self.client.post(
            f"/api/v1/transfers/{trf_id}/package/",
            data={"notes": "Packed"},
            content_type="application/json",
            **hdr_b,
        )
        self.assertEqual(pkg.status_code, status.HTTP_200_OK, pkg.content)
        self.assertEqual(pkg.json()["status"], TransferStatus.PACKAGED)

        disp = self.client.post(
            f"/api/v1/transfers/{trf_id}/dispatch/",
            data={
                "shipping_container_code": "BOX-P2-01",
                "courier_service_name": "MedExpress",
                "courier_contact": "555-0101",
                "dispatch_temperature": 4.2,
            },
            content_type="application/json",
            **hdr_b,
        )
        self.assertEqual(disp.status_code, status.HTTP_201_CREATED, disp.content)
        dispatch_id = disp.json()["id"]

        tel = self.client.post(
            f"/api/v1/dispatches/{dispatch_id}/add_telemetry/",
            data={"temperature": 4.8},
            content_type="application/json",
            **hdr_b,
        )
        self.assertEqual(tel.status_code, status.HTTP_201_CREATED, tel.content)

        ver = self.client.post(
            f"/api/v1/transfers/{trf_id}/verify_arrival/",
            data={
                "arrival_temperature": 4.5,
                "target_storage_unit": str(self.storage_a.id),
                "inspection_notes": "Seal intact",
            },
            content_type="application/json",
            **hdr_a,
        )
        self.assertEqual(ver.status_code, status.HTTP_200_OK, ver.content)
        ver_data = ver.json()
        self.assertEqual(ver_data["status"], TransferStatus.DELIVERED_VERIFIED)
        self.assertGreaterEqual(len(ver_data["approvals"]), 2)
        unit_ok.refresh_from_db()
        self.assertEqual(unit_ok.blood_bank_id, self.bank_a.id)
        self.assertEqual(unit_ok.status, UnitStatus.AVAILABLE)

        # === 2. Cryoprecipitate cold-chain breach -> REJECTED_ON_ARRIVAL ===
        unit_cryo = self._make_unit(self.bank_b, self.storage_b, self.cryo, BloodGroup.A_POSITIVE, UnitStatus.AVAILABLE, days=120)
        init_c = self.client.post(
            "/api/v1/transfers/",
            data={
                "requesting_bank": str(self.bank_a.id),
                "supplying_bank": str(self.bank_b.id),
                "component_type": str(self.cryo.id),
                "blood_group": BloodGroup.A_POSITIVE,
                "units_requested": 1,
                "priority": UrgencyLevel.URGENT,
            },
            content_type="application/json",
            **hdr_a,
        ).json()
        cid = init_c["id"]
        self.client.post(f"/api/v1/transfers/{cid}/supplier_approve/", data={"units_approved": 1, "crossmatch_acknowledged": True}, content_type="application/json", **hdr_b)
        self.client.post(f"/api/v1/transfers/{cid}/requester_confirm/", data={"comments": "ok"}, content_type="application/json", **hdr_a)
        self.client.post(f"/api/v1/transfers/{cid}/package/", data={"notes": "ok"}, content_type="application/json", **hdr_b)
        self.client.post(
            f"/api/v1/transfers/{cid}/dispatch/",
            data={"shipping_container_code": "CRYO-1", "courier_service_name": "CryoRun", "dispatch_temperature": -22.0},
            content_type="application/json",
            **hdr_b,
        )
        ver_cryo = self.client.post(
            f"/api/v1/transfers/{cid}/verify_arrival/",
            data={"arrival_temperature": -10.0, "inspection_notes": "Thawed"},
            content_type="application/json",
            **hdr_a,
        )
        self.assertEqual(ver_cryo.status_code, status.HTTP_200_OK, ver_cryo.content)
        self.assertEqual(ver_cryo.json()["status"], TransferStatus.REJECTED_ON_ARRIVAL)
        unit_cryo.refresh_from_db()
        self.assertEqual(unit_cryo.status, UnitStatus.DISCARDED_BIOHAZARD)

        # === 3. Supplier reject ===
        init_r = self.client.post(
            "/api/v1/transfers/",
            data={
                "requesting_bank": str(self.bank_a.id),
                "supplying_bank": str(self.bank_b.id),
                "component_type": str(self.prbc.id),
                "blood_group": BloodGroup.B_POSITIVE,
                "units_requested": 1,
            },
            content_type="application/json",
            **hdr_a,
        ).json()
        rej = self.client.post(
            f"/api/v1/transfers/{init_r['id']}/supplier_reject/",
            data={"rejection_reason": "Reserved for internal trauma"},
            content_type="application/json",
            **hdr_b,
        )
        self.assertEqual(rej.status_code, status.HTTP_200_OK, rej.content)
        self.assertEqual(rej.json()["status"], TransferStatus.SUPPLIER_REJECTED)

        # === 4. Cancel after reserve releases reserved unit back to AVAILABLE ===
        unit_rel = self._make_unit(self.bank_b, self.storage_b, self.prbc, BloodGroup.AB_POSITIVE, UnitStatus.AVAILABLE, days=20)
        init_x = self.client.post(
            "/api/v1/transfers/",
            data={
                "requesting_bank": str(self.bank_a.id),
                "supplying_bank": str(self.bank_b.id),
                "component_type": str(self.prbc.id),
                "blood_group": BloodGroup.AB_POSITIVE,
                "units_requested": 1,
            },
            content_type="application/json",
            **hdr_a,
        ).json()
        xid = init_x["id"]
        self.client.post(
            f"/api/v1/transfers/{xid}/supplier_approve/",
            data={"units_approved": 1, "crossmatch_acknowledged": True},
            content_type="application/json",
            **hdr_b,
        )
        unit_rel.refresh_from_db()
        self.assertEqual(unit_rel.status, UnitStatus.RESERVED)

        can = self.client.post(
            f"/api/v1/transfers/{xid}/cancel/",
            data={"cancellation_reason": "No longer needed"},
            content_type="application/json",
            **hdr_a,
        )
        self.assertEqual(can.status_code, status.HTTP_200_OK, can.content)
        self.assertEqual(can.json()["status"], TransferStatus.CANCELLED)
        unit_rel.refresh_from_db()
        self.assertEqual(unit_rel.status, UnitStatus.AVAILABLE)
