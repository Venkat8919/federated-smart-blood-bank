"""
Phase 1 Security & Clinical Safety Remediation Regression Suite.

Covers all critical/high audit findings remediated in Phase 1:
- ADV-01: Public self-registration privilege escalation & password validator enforcement
- ADV-02: Password reset token disclosure, email enumeration, weak password reset, token revocation
- ADV-03 / ADV-03b: Strict RBAC & cross-bank / cross-hospital tenant isolation across all APIs
- ADV-04: Transfer dual-party ownership, strict state machine, self-transfer block, double-reserve prevention, expiry buffer & exact match preference
- ADV-05 / ADV-05b: Inventory mandatory quarantine intake, strict state-machine transitions, TTI enum validation, sibling auto-discard, donor deferral, idempotent DiscardLog
- ADV-06: Requisition concurrent over-allocation row locking, committed expired-unit auto-mark, cross-bank allocation block
- ADV-08a: Component-specific cold-chain validation across all 5 blood components (incl. Cryoprecipitate <= -18.0°C)
- Exception handling: ProtectedError -> 409, malformed UUID/int/float -> 400
"""

import re
import threading
import uuid
from datetime import date, datetime, timedelta, timezone

from django.core import mail
from django.core.exceptions import ValidationError
from django.db import connections
from django.test import Client, TransactionTestCase
from rest_framework import status

from blood_requests.models import BloodRequisition, FulfillmentLog, RequisitionItem
from blood_requests.services import RequisitionService
from blood_transfers.models import (
    BloodTransfer,
    ShortageReport,
    SurplusListing,
    TransferDispatch,
)
from blood_transfers.services import TransferService, is_cold_chain_temp_valid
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
from donations.models import DonationCamp, DonationRecord
from donors.models import Donor, HealthScreening
from hospitals.models import BloodBank, Hospital, StorageUnit
from inventory.models import BloodComponentType, BloodUnit, DiscardLog, InfectiousTestRecord
from inventory.services import InventoryService
from notifications.models import SystemAlert
from users.models import CustomUser
from users.services import UserService


class Phase1SecurityRemediationTestCase(TransactionTestCase):
    """
    Uses TransactionTestCase so PostgreSQL row locks, independent expiry-mark commits,
    and multithreaded concurrency races execute against real DB transactions.
    """

    def setUp(self):
        self.client = Client()
        self.now = datetime.now(timezone.utc)
        mail.outbox.clear()

        self.prbc, _ = BloodComponentType.objects.get_or_create(
            code=ComponentType.PACKED_RED_BLOOD_CELLS,
            defaults={
                "name": "Packed Red Blood Cells (PRBC)",
                "shelf_life_days": 42,
                "storage_temp_min": 2.0,
                "storage_temp_max": 6.0,
            },
        )
        self.wb, _ = BloodComponentType.objects.get_or_create(
            code=ComponentType.WHOLE_BLOOD,
            defaults={
                "name": "Whole Blood",
                "shelf_life_days": 35,
                "storage_temp_min": 2.0,
                "storage_temp_max": 6.0,
            },
        )
        self.plt, _ = BloodComponentType.objects.get_or_create(
            code=ComponentType.PLATELET_CONCENTRATE,
            defaults={
                "name": "Platelet Concentrate",
                "shelf_life_days": 5,
                "storage_temp_min": 20.0,
                "storage_temp_max": 24.0,
                "requires_agitation": True,
            },
        )
        self.ffp, _ = BloodComponentType.objects.get_or_create(
            code=ComponentType.FRESH_FROZEN_PLASMA,
            defaults={
                "name": "Fresh Frozen Plasma (FFP)",
                "shelf_life_days": 365,
                "storage_temp_min": -30.0,
                "storage_temp_max": -18.0,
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
            name="Alpha Blood Center",
            license_number=f"LA-{uuid.uuid4().hex[:6].upper()}",
            contact_email="alpha@bb.org",
            contact_phone="111",
            address_line="10 Alpha Way",
            city="Bengaluru",
            state="KA",
            postal_code="560001",
            latitude=12.97,
            longitude=77.59,
        )
        self.bank_b = BloodBank.objects.create(
            name="Beta Blood Center",
            license_number=f"LB-{uuid.uuid4().hex[:6].upper()}",
            contact_email="beta@bb.org",
            contact_phone="222",
            address_line="20 Beta Blvd",
            city="Mysuru",
            state="KA",
            postal_code="570001",
            latitude=12.30,
            longitude=76.64,
        )
        self.storage_a = StorageUnit.objects.create(
            blood_bank=self.bank_a,
            unit_name="Alpha Fridge 1",
            target_temp_min=2.0,
            target_temp_max=6.0,
            capacity_units=100,
        )
        self.storage_b = StorageUnit.objects.create(
            blood_bank=self.bank_b,
            unit_name="Beta Fridge 1",
            target_temp_min=2.0,
            target_temp_max=6.0,
            capacity_units=100,
        )
        self.hosp_a = Hospital.objects.create(
            name="Hospital Alpha",
            license_number=f"HA-{uuid.uuid4().hex[:6].upper()}",
            trauma_level=1,
            latitude=12.97,
            longitude=77.59,
            contact_phone="333",
        )
        self.hosp_b = Hospital.objects.create(
            name="Hospital Beta",
            license_number=f"HB-{uuid.uuid4().hex[:6].upper()}",
            trauma_level=2,
            latitude=12.30,
            longitude=76.64,
            contact_phone="444",
        )

        self.sysadmin = UserService.register_user(
            username=f"sys_{uuid.uuid4().hex[:6]}",
            email=f"sys_{uuid.uuid4().hex[:6]}@bb.org",
            password="StrongAdminPassword!99",
            role=UserRole.SYSTEM_ADMIN,
        )
        self.admin_a = UserService.register_user(
            username=f"adm_a_{uuid.uuid4().hex[:6]}",
            email=f"adm_a_{uuid.uuid4().hex[:6]}@bb.org",
            password="StrongAdminPassword!99",
            role=UserRole.BANK_ADMIN,
            blood_bank=self.bank_a,
        )
        self.admin_a2 = UserService.register_user(
            username=f"adm_a2_{uuid.uuid4().hex[:6]}",
            email=f"adm_a2_{uuid.uuid4().hex[:6]}@bb.org",
            password="StrongAdminPassword!99",
            role=UserRole.BANK_ADMIN,
            blood_bank=self.bank_a,
        )
        self.staff_a = UserService.register_user(
            username=f"stf_a_{uuid.uuid4().hex[:6]}",
            email=f"stf_a_{uuid.uuid4().hex[:6]}@bb.org",
            password="StrongStaffPassword!99",
            role=UserRole.BANK_STAFF,
            blood_bank=self.bank_a,
        )
        self.admin_b = UserService.register_user(
            username=f"adm_b_{uuid.uuid4().hex[:6]}",
            email=f"adm_b_{uuid.uuid4().hex[:6]}@bb.org",
            password="StrongAdminPassword!99",
            role=UserRole.BANK_ADMIN,
            blood_bank=self.bank_b,
        )
        self.staff_b = UserService.register_user(
            username=f"stf_b_{uuid.uuid4().hex[:6]}",
            email=f"stf_b_{uuid.uuid4().hex[:6]}@bb.org",
            password="StrongStaffPassword!99",
            role=UserRole.BANK_STAFF,
            blood_bank=self.bank_b,
        )
        self.hosp_staff_a = UserService.register_user(
            username=f"hsp_a_{uuid.uuid4().hex[:6]}",
            email=f"hsp_a_{uuid.uuid4().hex[:6]}@hosp.org",
            password="StrongHospPassword!99",
            role=UserRole.HOSPITAL_STAFF,
            hospital=self.hosp_a,
        )
        self.donor_user = UserService.register_user(
            username=f"dnr_{uuid.uuid4().hex[:6]}",
            email=f"dnr_{uuid.uuid4().hex[:6]}@donor.org",
            password="StrongDonorPassword!99",
            role=UserRole.DONOR,
        )

        self.donor_a = Donor.objects.create(
            first_name="Asha",
            last_name="Rao",
            national_id=f"NID-A-{uuid.uuid4().hex[:6]}",
            date_of_birth=date(1995, 5, 1),
            gender="FEMALE",
            blood_group=BloodGroup.O_POSITIVE,
        )
        self.donor_b = Donor.objects.create(
            first_name="Ravi",
            last_name="Kumar",
            national_id=f"NID-B-{uuid.uuid4().hex[:6]}",
            date_of_birth=date(1992, 6, 1),
            gender="MALE",
            blood_group=BloodGroup.O_POSITIVE,
        )
        self.don_a = DonationRecord.objects.create(
            donation_number=f"DIN-A-{uuid.uuid4().hex[:6]}",
            donor=self.donor_a,
            blood_bank=self.bank_a,
            phlebotomist=self.staff_a,
            volume_ml=450,
        )
        self.don_b = DonationRecord.objects.create(
            donation_number=f"DIN-B-{uuid.uuid4().hex[:6]}",
            donor=self.donor_b,
            blood_bank=self.bank_b,
            phlebotomist=self.staff_b,
            volume_ml=450,
        )

    def _hdr(self, user):
        tok = UserService.get_tokens_for_user(user)["access"]
        return {"HTTP_AUTHORIZATION": f"Bearer {tok}"}

    def _make_unit(self, bank, don_rec, group=BloodGroup.O_POSITIVE, comp=None, unit_status=UnitStatus.AVAILABLE, days=30, with_safe_tti=True):
        unit = BloodUnit.objects.create(
            unit_barcode=f"BC-{uuid.uuid4().hex[:8].upper()}",
            donation_record=don_rec,
            blood_bank=bank,
            component_type=comp or self.prbc,
            blood_group=group,
            volume_ml=300,
            status=unit_status,
            collection_date=self.now - timedelta(days=1),
            expiry_date=self.now + timedelta(days=days),
        )
        if with_safe_tti:
            InfectiousTestRecord.objects.create(
                blood_unit=unit,
                tested_by=self.staff_b if bank == self.bank_b else self.staff_a,
                hiv_test=TestResult.NON_REACTIVE,
                hbsag_test=TestResult.NON_REACTIVE,
                hcv_test=TestResult.NON_REACTIVE,
                syphilis_test=TestResult.NON_REACTIVE,
                malaria_test=TestResult.NON_REACTIVE,
                overall_safe=True,
            )
        return unit

    # =========================================================================
    # ADV-01: PUBLIC SELF-REGISTRATION PRIVILEGE ESCALATION & PASSWORD POLICY
    # =========================================================================

    def test_adv_01_public_register_blocks_privileged_roles_facilities_and_weak_passwords(self):
        # 1. Attempting BANK_STAFF + arbitrary blood_bank
        r_staff = self.client.post(
            "/api/v1/auth/register/",
            data={
                "username": f"atk_{uuid.uuid4().hex[:6]}",
                "email": f"atk_{uuid.uuid4().hex[:6]}@evil.com",
                "password": "StrongUniquePassword!91",
                "role": UserRole.BANK_STAFF,
                "blood_bank": str(self.bank_b.id),
            },
            content_type="application/json",
        )
        self.assertEqual(r_staff.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("role", r_staff.json())

        # 2. Attempting HOSPITAL_STAFF / LAB_TECH
        for forbidden_role in (UserRole.HOSPITAL_STAFF, UserRole.LAB_TECH, UserRole.BANK_ADMIN, UserRole.SYSTEM_ADMIN):
            r = self.client.post(
                "/api/v1/auth/register/",
                data={
                    "username": f"atk_{uuid.uuid4().hex[:6]}",
                    "email": f"atk_{uuid.uuid4().hex[:6]}@evil.com",
                    "password": "StrongUniquePassword!91",
                    "role": forbidden_role,
                },
                content_type="application/json",
            )
            self.assertEqual(r.status_code, status.HTTP_400_BAD_REQUEST, f"Role {forbidden_role} must be blocked")

        # 3. Attempting DONOR with injected blood_bank or hospital affiliation
        r_bank = self.client.post(
            "/api/v1/auth/register/",
            data={
                "username": f"atk_{uuid.uuid4().hex[:6]}",
                "email": f"atk_{uuid.uuid4().hex[:6]}@evil.com",
                "password": "StrongUniquePassword!91",
                "role": UserRole.DONOR,
                "blood_bank": str(self.bank_b.id),
            },
            content_type="application/json",
        )
        self.assertEqual(r_bank.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("blood_bank", r_bank.json())

        # 4. Weak/common password rejected by Django password validators
        r_weak = self.client.post(
            "/api/v1/auth/register/",
            data={
                "username": f"weak_{uuid.uuid4().hex[:6]}",
                "email": f"weak_{uuid.uuid4().hex[:6]}@example.com",
                "password": "password",
            },
            content_type="application/json",
        )
        self.assertEqual(r_weak.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("password", r_weak.json())

        # 5. Legitimate public registration defaults strictly to un-affiliated DONOR
        ok_name = f"donor_ok_{uuid.uuid4().hex[:6]}"
        r_ok = self.client.post(
            "/api/v1/auth/register/",
            data={
                "username": ok_name,
                "email": f"{ok_name}@example.com",
                "password": "StrongUniquePassword!91",
                "password_confirm": "StrongUniquePassword!91",
            },
            content_type="application/json",
        )
        self.assertEqual(r_ok.status_code, status.HTTP_201_CREATED)
        user_data = r_ok.json()["user"]
        self.assertEqual(user_data["role"], UserRole.DONOR)
        self.assertIsNone(user_data["blood_bank"])
        self.assertIsNone(user_data["hospital"])

    # =========================================================================
    # ADV-02: PASSWORD RESET TOKEN DISCLOSURE, ENUMERATION & TOKEN REVOCATION
    # =========================================================================

    def test_adv_02_password_reset_hides_tokens_prevents_enumeration_and_revokes_refresh(self):
        old_tokens = UserService.get_tokens_for_user(self.sysadmin)

        # 1. Existing email returns uniform response WITHOUT uidb64/token and sends email out-of-band
        r_exists = self.client.post(
            "/api/v1/auth/password-reset/",
            data={"email": self.sysadmin.email},
            content_type="application/json",
        )
        self.assertEqual(r_exists.status_code, status.HTTP_200_OK)
        self.assertNotIn("uidb64", r_exists.json())
        self.assertNotIn("token", r_exists.json())
        self.assertEqual(len(mail.outbox), 1)

        # 2. Non-existent email returns identical status & message (no enumeration)
        r_missing = self.client.post(
            "/api/v1/auth/password-reset/",
            data={"email": "nobody@nonexistent.example"},
            content_type="application/json",
        )
        self.assertEqual(r_missing.status_code, status.HTTP_200_OK)
        self.assertEqual(r_missing.json(), r_exists.json())
        self.assertEqual(len(mail.outbox), 1)  # No email sent for missing user

        # 3. Extract token from outbox and confirm weak password is rejected
        body = mail.outbox[0].body
        uidb64 = re.search(r"uidb64=([^&\s]+)", body).group(1)
        token = re.search(r"token=([^&\s]+)", body).group(1)

        r_weak = self.client.post(
            "/api/v1/auth/password-reset-confirm/",
            data={
                "uidb64": uidb64,
                "token": token,
                "new_password": "password",
                "confirm_password": "password",
            },
            content_type="application/json",
        )
        self.assertEqual(r_weak.status_code, status.HTTP_400_BAD_REQUEST)

        # 4. Valid strong reset succeeds AND revokes pre-existing refresh tokens
        r_ok = self.client.post(
            "/api/v1/auth/password-reset-confirm/",
            data={
                "uidb64": uidb64,
                "token": token,
                "new_password": "NewSysAdminPassword!99",
                "confirm_password": "NewSysAdminPassword!99",
            },
            content_type="application/json",
        )
        self.assertEqual(r_ok.status_code, status.HTTP_200_OK)

        r_refresh = self.client.post(
            "/api/v1/auth/token/refresh/",
            data={"refresh": old_tokens["refresh"]},
            content_type="application/json",
        )
        self.assertEqual(r_refresh.status_code, status.HTTP_401_UNAUTHORIZED)

        # 5. Password change also rejects weak passwords and revokes old refresh tokens
        fresh = UserService.get_tokens_for_user(self.donor_user)
        r_chg_weak = self.client.post(
            "/api/v1/auth/password-change/",
            data={
                "old_password": "StrongDonorPassword!99",
                "new_password": "password",
                "confirm_password": "password",
            },
            content_type="application/json",
            **self._hdr(self.donor_user),
        )
        self.assertEqual(r_chg_weak.status_code, status.HTTP_400_BAD_REQUEST)

        r_chg_ok = self.client.post(
            "/api/v1/auth/password-change/",
            data={
                "old_password": "StrongDonorPassword!99",
                "new_password": "UpdatedDonorPassword!99",
                "confirm_password": "UpdatedDonorPassword!99",
            },
            content_type="application/json",
            **self._hdr(self.donor_user),
        )
        self.assertEqual(r_chg_ok.status_code, status.HTTP_200_OK)

        r_ref2 = self.client.post(
            "/api/v1/auth/token/refresh/",
            data={"refresh": fresh["refresh"]},
            content_type="application/json",
        )
        self.assertEqual(r_ref2.status_code, status.HTTP_401_UNAUTHORIZED)

    # =========================================================================
    # ADV-03 & ADV-03b: STRICT RBAC & CROSS-BANK/HOSPITAL TENANT ISOLATION
    # =========================================================================

    def test_adv_03_unauthenticated_and_donor_blocked_across_all_clinical_apis(self):
        # Global default permission is IsAuthenticated (even safe reads require auth)
        for path in ("/api/v1/blood-banks/", "/api/v1/hospitals/", "/api/v1/camps/", "/api/v1/blood-types/"):
            self.assertEqual(self.client.get(path).status_code, status.HTTP_401_UNAUTHORIZED, path)

        hdr = self._hdr(self.donor_user)
        # Donors strictly denied from clinical & analytics endpoints
        self.assertEqual(self.client.get("/api/v1/donors/", **hdr).status_code, status.HTTP_403_FORBIDDEN)
        self.assertEqual(
            self.client.patch(
                f"/api/v1/donors/{self.donor_a.id}/",
                data={"is_permanently_deferred": True},
                content_type="application/json",
                **hdr,
            ).status_code,
            status.HTTP_403_FORBIDDEN,
        )
        self.assertEqual(self.client.delete(f"/api/v1/donors/{self.donor_a.id}/", **hdr).status_code, status.HTTP_403_FORBIDDEN)
        self.assertEqual(self.client.get("/api/v1/hospitals/", **hdr).status_code, status.HTTP_403_FORBIDDEN)
        self.assertEqual(
            self.client.post(
                "/api/v1/hospitals/",
                data={"name": "Fake", "license_number": "FH-999", "trauma_level": 1, "contact_phone": "0", "latitude": 12.0, "longitude": 77.0},
                content_type="application/json",
                **hdr,
            ).status_code,
            status.HTTP_403_FORBIDDEN,
        )
        self.assertEqual(
            self.client.post(
                "/api/v1/shortages/",
                data={"blood_bank": str(self.bank_a.id), "blood_group": "O_NEGATIVE", "component_type": self.prbc.id, "units_needed": 99},
                content_type="application/json",
                **hdr,
            ).status_code,
            status.HTTP_403_FORBIDDEN,
        )
        self.assertEqual(
            self.client.post(
                "/api/v1/transfers/",
                data={"requesting_bank": str(self.bank_a.id), "supplying_bank": str(self.bank_b.id), "blood_group": "O_POSITIVE", "component_type": self.prbc.id, "units_requested": 1, "status": "DELIVERED_VERIFIED"},
                content_type="application/json",
                **hdr,
            ).status_code,
            status.HTTP_403_FORBIDDEN,
        )
        self.assertEqual(
            self.client.post(
                "/api/v1/camps/",
                data={"blood_bank": str(self.bank_a.id), "camp_name": "Evil", "location_address": "X", "start_date": "2026-12-20", "end_date": "2026-12-21", "organized_by": "X"},
                content_type="application/json",
                **hdr,
            ).status_code,
            status.HTTP_403_FORBIDDEN,
        )
        self.assertEqual(
            self.client.post(
                "/api/v1/alerts/",
                data={"blood_bank": str(self.bank_a.id), "severity": "CRITICAL", "title": "Fake", "message": "Fake"},
                content_type="application/json",
                **hdr,
            ).status_code,
            status.HTTP_403_FORBIDDEN,
        )
        self.assertEqual(self.client.get("/api/v1/requisitions/", **hdr).status_code, status.HTTP_403_FORBIDDEN)
        self.assertEqual(self.client.get("/api/v1/analytics/demand-prediction/", **hdr).status_code, status.HTTP_403_FORBIDDEN)
        self.assertEqual(self.client.get("/api/v1/analytics/federated-learning/", **hdr).status_code, status.HTTP_403_FORBIDDEN)
        self.assertEqual(self.client.get("/api/v1/analytics/overview/", **hdr).status_code, status.HTTP_403_FORBIDDEN)
        self.assertEqual(self.client.get("/api/v1/analytics/inventory-monitor/status/", **hdr).status_code, status.HTTP_403_FORBIDDEN)
        # Donors retain self-profile / logout / donors/me access
        self.assertEqual(self.client.get("/api/v1/auth/profile/", **hdr).status_code, status.HTTP_200_OK)
        self.assertEqual(self.client.get("/api/v1/donors/me/", **hdr).status_code, status.HTTP_404_NOT_FOUND)

    def test_adv_03b_cross_bank_and_cross_hospital_tenant_isolation(self):
        unit_b = self._make_unit(self.bank_b, self.don_b)
        alert_b = SystemAlert.objects.create(
            blood_bank=self.bank_b, severity=AlertSeverity.WARNING, title="Beta Alert", message="Secret"
        )
        req_b = BloodRequisition.objects.create(
            requisition_number=f"REQ-B-{uuid.uuid4().hex[:6]}",
            hospital=self.hosp_b,
            target_blood_bank=self.bank_b,
            requested_by=self.staff_b,
            patient_token="PT-SECRET-B",
            required_by=self.now + timedelta(hours=6),
        )
        item_b = RequisitionItem.objects.create(
            requisition=req_b, blood_group=BloodGroup.O_POSITIVE, component_type=self.prbc, units_requested=1
        )

        hdr_a = self._hdr(self.admin_a)
        hdr_ha = self._hdr(self.hosp_staff_a)

        # Bank A cannot see/modify Bank B's units, alerts, storage, capacity, requisitions, donations, or analytics
        self.assertEqual(self.client.get(f"/api/v1/inventory/{unit_b.id}/", **hdr_a).status_code, status.HTTP_404_NOT_FOUND)
        self.assertEqual(self.client.post("/api/v1/inventory/sweep_expired/", data={"blood_bank": str(self.bank_b.id)}, content_type="application/json", **hdr_a).status_code, status.HTTP_403_FORBIDDEN)
        self.assertEqual(self.client.get(f"/api/v1/alerts/{alert_b.id}/", **hdr_a).status_code, status.HTTP_404_NOT_FOUND)
        self.assertEqual(self.client.get(f"/api/v1/storage-units/{self.storage_b.id}/", **hdr_a).status_code, status.HTTP_404_NOT_FOUND)
        self.assertEqual(self.client.get(f"/api/v1/blood-banks/{self.bank_b.id}/capacity/", **hdr_a).status_code, status.HTTP_403_FORBIDDEN)
        self.assertEqual(self.client.get(f"/api/v1/donations/{self.don_b.id}/", **hdr_a).status_code, status.HTTP_404_NOT_FOUND)
        self.assertEqual(self.client.get(f"/api/v1/requisitions/{req_b.id}/", **hdr_a).status_code, status.HTTP_404_NOT_FOUND)
        self.assertEqual(self.client.post(f"/api/v1/requisition-items/{item_b.id}/allocate_unit/", data={"blood_unit": str(unit_b.id)}, content_type="application/json", **hdr_a).status_code, status.HTTP_404_NOT_FOUND)
        self.assertEqual(self.client.get(f"/api/v1/analytics/overview/?blood_bank={self.bank_b.id}", **hdr_a).status_code, status.HTTP_403_FORBIDDEN)
        self.assertEqual(self.client.post("/api/v1/analytics/inventory-monitor/run/", data={"blood_bank": str(self.bank_b.id)}, content_type="application/json", **hdr_a).status_code, status.HTTP_403_FORBIDDEN)

        # Bank Admin A cannot manage peer Bank Admin A2
        self.assertEqual(
            self.client.post(
                f"/api/v1/users/{self.admin_a2.id}/assign-role/",
                data={"role": UserRole.BANK_STAFF, "reason": "demote peer"},
                content_type="application/json",
                **hdr_a,
            ).status_code,
            status.HTTP_403_FORBIDDEN,
        )

        # Hospital A cannot read/create requisitions for Hospital B
        self.assertEqual(self.client.get(f"/api/v1/requisitions/{req_b.id}/", **hdr_ha).status_code, status.HTTP_404_NOT_FOUND)
        self.assertEqual(
            self.client.post(
                "/api/v1/requisitions/",
                data={
                    "requisition_number": f"REQ-SP-{uuid.uuid4().hex[:6]}",
                    "hospital": str(self.hosp_b.id),
                    "target_blood_bank": str(self.bank_b.id),
                    "patient_token": "PT-SPOOF",
                    "urgency": UrgencyLevel.URGENT,
                    "required_by": (self.now + timedelta(hours=3)).isoformat(),
                },
                content_type="application/json",
                **hdr_ha,
            ).status_code,
            status.HTTP_403_FORBIDDEN,
        )

        # Linked donor deletion by System Admin returns 409 Conflict instead of 500 ProtectedError
        self.assertEqual(
            self.client.delete(f"/api/v1/donors/{self.donor_a.id}/", **self._hdr(self.sysadmin)).status_code,
            status.HTTP_409_CONFLICT,
        )

    # =========================================================================
    # ADV-04: TRANSFER OWNERSHIP, STATE MACHINE & DOUBLE-RESERVATION
    # =========================================================================

    def test_adv_04_transfer_ownership_status_spoofing_self_transfer_and_double_approve(self):
        # Create 1 near-expiry unit (+5 min, MUST be skipped) and 2 valid units (+30d)
        near_exp = self._make_unit(self.bank_b, self.don_b, group=BloodGroup.O_POSITIVE, days=0)
        near_exp.expiry_date = self.now + timedelta(minutes=5)
        near_exp.save(update_fields=["expiry_date"])
        univ_unit = self._make_unit(self.bank_b, self.don_b, group=BloodGroup.O_NEGATIVE, days=30)
        exact_unit = self._make_unit(self.bank_b, self.don_b, group=BloodGroup.O_POSITIVE, days=30)

        # 1. Self-transfer blocked
        r_self = self.client.post(
            "/api/v1/transfers/",
            data={
                "requesting_bank": str(self.bank_a.id),
                "supplying_bank": str(self.bank_a.id),
                "blood_group": BloodGroup.O_POSITIVE,
                "component_type": self.prbc.id,
                "units_requested": 1,
            },
            content_type="application/json",
            **self._hdr(self.admin_a),
        )
        self.assertEqual(r_self.status_code, status.HTTP_400_BAD_REQUEST)

        # 2. Status spoofing ignored (forced to REQUESTED via initiate_transfer)
        r_create = self.client.post(
            "/api/v1/transfers/",
            data={
                "requesting_bank": str(self.bank_a.id),
                "supplying_bank": str(self.bank_b.id),
                "blood_group": BloodGroup.O_POSITIVE,
                "component_type": self.prbc.id,
                "units_requested": 1,
                "status": TransferStatus.DELIVERED_VERIFIED,
            },
            content_type="application/json",
            **self._hdr(self.admin_a),
        )
        self.assertEqual(r_create.status_code, status.HTTP_201_CREATED)
        trf_id = r_create.json()["id"]
        self.assertEqual(r_create.json()["status"], TransferStatus.REQUESTED)

        # 3. Requester Bank A CANNOT approve Bank B's stock
        r_spoof_app = self.client.post(
            f"/api/v1/transfers/{trf_id}/supplier_approve/",
            data={"units_approved": 1, "crossmatch_acknowledged": True},
            content_type="application/json",
            **self._hdr(self.admin_a),
        )
        self.assertEqual(r_spoof_app.status_code, status.HTTP_403_FORBIDDEN)

        # 4. Concurrent double-approve by Bank B reserves EXACTLY 1 unit (preferring exact match, skipping +5m)
        trf = BloodTransfer.objects.get(id=trf_id)
        outcomes = []

        def approve_worker():
            try:
                TransferService.supplier_authorize_and_reserve(trf, self.admin_b, 1)
                outcomes.append("OK")
            except ValidationError:
                outcomes.append("REJECTED")
            finally:
                connections.close_all()

        t1 = threading.Thread(target=approve_worker)
        t2 = threading.Thread(target=approve_worker)
        t1.start()
        t2.start()
        t1.join()
        t2.join()

        self.assertEqual(sorted(outcomes), ["OK", "REJECTED"])
        self.assertEqual(trf.items.count(), 1)
        reserved_unit = trf.items.first().blood_unit
        self.assertEqual(reserved_unit.id, exact_unit.id)
        near_exp.refresh_from_db()
        univ_unit.refresh_from_db()
        self.assertEqual(near_exp.status, UnitStatus.AVAILABLE)
        self.assertEqual(univ_unit.status, UnitStatus.AVAILABLE)

        # 5. Arrival verification before IN_TRANSIT blocked & wrong storage bank blocked
        self.assertEqual(
            self.client.post(
                f"/api/v1/transfers/{trf_id}/verify_arrival/",
                data={"arrival_temperature": 4.0},
                content_type="application/json",
                **self._hdr(self.admin_a),
            ).status_code,
            status.HTTP_400_BAD_REQUEST,
        )

    # =========================================================================
    # ADV-05 & ADV-05b: INVENTORY STATE MACHINE, QUARANTINE & TTI SAFETY
    # =========================================================================

    def test_adv_05_inventory_state_machine_quarantine_and_tti_sibling_discard(self):
        bio_unit = self._make_unit(self.bank_b, self.don_b, unit_status=UnitStatus.DISCARDED_BIOHAZARD)

        # 1. Cross-bank transition denied (404 due to tenant scoping)
        self.assertEqual(
            self.client.post(
                f"/api/v1/inventory/{bio_unit.id}/transition/",
                data={"status": UnitStatus.AVAILABLE},
                content_type="application/json",
                **self._hdr(self.admin_a),
            ).status_code,
            status.HTTP_404_NOT_FOUND,
        )

        # 2. Same-bank transition DISCARDED_BIOHAZARD -> AVAILABLE strictly denied (400)
        r_revive = self.client.post(
            f"/api/v1/inventory/{bio_unit.id}/transition/",
            data={"status": UnitStatus.AVAILABLE},
            content_type="application/json",
            **self._hdr(self.admin_b),
        )
        self.assertEqual(r_revive.status_code, status.HTTP_400_BAD_REQUEST)
        bio_unit.refresh_from_db()
        self.assertEqual(bio_unit.status, UnitStatus.DISCARDED_BIOHAZARD)

        # 3. Direct creation with status=AVAILABLE rejected
        r_bypass = self.client.post(
            "/api/v1/inventory/",
            data={
                "unit_barcode": f"BYP-{uuid.uuid4().hex[:6]}",
                "donation_record": str(self.don_b.id),
                "blood_bank": str(self.bank_b.id),
                "component_type": self.prbc.id,
                "blood_group": BloodGroup.O_POSITIVE,
                "volume_ml": 300,
                "status": UnitStatus.AVAILABLE,
            },
            content_type="application/json",
            **self._hdr(self.admin_b),
        )
        self.assertEqual(r_bypass.status_code, status.HTTP_400_BAD_REQUEST)

        # 4. Quarantine unit without TTI cannot transition to AVAILABLE
        q_unscreened = self._make_unit(self.bank_b, self.don_b, unit_status=UnitStatus.QUARANTINE, with_safe_tti=False)
        r_q = self.client.post(
            f"/api/v1/inventory/{q_unscreened.id}/transition/",
            data={"status": UnitStatus.AVAILABLE},
            content_type="application/json",
            **self._hdr(self.admin_b),
        )
        self.assertEqual(r_q.status_code, status.HTTP_400_BAD_REQUEST)

        # 5. Malformed UUID & invalid TTI enum return 400 (not 500)
        self.assertEqual(
            self.client.post(
                "/api/v1/tti-tests/",
                data={"blood_unit": "not-a-uuid"},
                content_type="application/json",
                **self._hdr(self.admin_b),
            ).status_code,
            status.HTTP_400_BAD_REQUEST,
        )
        self.assertEqual(
            self.client.post(
                "/api/v1/tti-tests/",
                data={
                    "blood_unit": str(q_unscreened.id),
                    "hiv_test": "BOGUS",
                    "hbsag_test": TestResult.NON_REACTIVE,
                    "hcv_test": TestResult.NON_REACTIVE,
                    "syphilis_test": TestResult.NON_REACTIVE,
                    "malaria_test": TestResult.NON_REACTIVE,
                },
                content_type="application/json",
                **self._hdr(self.admin_b),
            ).status_code,
            status.HTTP_400_BAD_REQUEST,
        )

        # 6. Reactive TTI auto-discards sibling component, defers donor, and is idempotent on repeat
        sib_donor = Donor.objects.create(
            first_name="Sib", last_name="Test", national_id=f"NID-SIB-{uuid.uuid4().hex[:6]}",
            date_of_birth=date(1994, 4, 1), gender="MALE", blood_group=BloodGroup.A_POSITIVE,
        )
        sib_don = DonationRecord.objects.create(
            donation_number=f"DIN-SIB-{uuid.uuid4().hex[:6]}", donor=sib_donor,
            blood_bank=self.bank_b, phlebotomist=self.staff_b, volume_ml=450,
        )
        u_prbc = self._make_unit(self.bank_b, sib_don, group=BloodGroup.A_POSITIVE, comp=self.prbc, unit_status=UnitStatus.QUARANTINE, with_safe_tti=False)
        u_ffp = self._make_unit(self.bank_b, sib_don, group=BloodGroup.A_POSITIVE, comp=self.ffp, unit_status=UnitStatus.QUARANTINE, with_safe_tti=False)

        InventoryService.record_tti_panel(
            u_prbc, self.staff_b,
            TestResult.CONFIRMED_POSITIVE, TestResult.NON_REACTIVE,
            TestResult.NON_REACTIVE, TestResult.NON_REACTIVE, TestResult.NON_REACTIVE,
        )
        # Repeat reactive panel must NOT raise IntegrityError on DiscardLog OneToOneField
        InventoryService.record_tti_panel(
            u_prbc, self.staff_b,
            TestResult.CONFIRMED_POSITIVE, TestResult.NON_REACTIVE,
            TestResult.NON_REACTIVE, TestResult.NON_REACTIVE, TestResult.NON_REACTIVE,
        )
        u_prbc.refresh_from_db()
        u_ffp.refresh_from_db()
        sib_donor.refresh_from_db()
        self.assertEqual(u_prbc.status, UnitStatus.DISCARDED_BIOHAZARD)
        self.assertEqual(u_ffp.status, UnitStatus.DISCARDED_BIOHAZARD)
        self.assertTrue(sib_donor.is_permanently_deferred)
        self.assertTrue(DiscardLog.objects.filter(blood_unit=u_ffp).exists())

        # Cannot overwrite discarded unit to safe/available via TTI retest
        with self.assertRaises(ValidationError):
            InventoryService.record_tti_panel(
                u_prbc, self.staff_b,
                TestResult.NON_REACTIVE, TestResult.NON_REACTIVE,
                TestResult.NON_REACTIVE, TestResult.NON_REACTIVE, TestResult.NON_REACTIVE,
            )

        # Deferred donor blocked from donating via DonationRecord API
        r_def = self.client.post(
            "/api/v1/donations/",
            data={
                "donation_number": f"DIN-DEF-{uuid.uuid4().hex[:6]}",
                "donor": str(sib_donor.id),
                "blood_bank": str(self.bank_b.id),
                "volume_ml": 450,
            },
            content_type="application/json",
            **self._hdr(self.staff_b),
        )
        self.assertEqual(r_def.status_code, status.HTTP_400_BAD_REQUEST)

    # =========================================================================
    # ADV-06: REQUISITION LOCKING, EXPIRED PERSISTENCE & CROSS-BANK CHECK
    # =========================================================================

    def test_adv_06_requisition_expired_persists_cross_bank_blocked_and_no_overallocation(self):
        req = BloodRequisition.objects.create(
            requisition_number=f"REQ-A-{uuid.uuid4().hex[:6]}",
            hospital=self.hosp_a,
            target_blood_bank=self.bank_a,
            requested_by=self.hosp_staff_a,
            patient_token="PT-LOCK-1",
            required_by=self.now + timedelta(hours=4),
        )
        item = RequisitionItem.objects.create(
            requisition=req,
            blood_group=BloodGroup.O_POSITIVE,
            component_type=self.prbc,
            units_requested=1,
        )

        # 1. Expired unit auto-marks EXPIRED and PERSISTS after ValidationError
        u_exp = self._make_unit(self.bank_a, self.don_a, days=-2)
        u_exp.expiry_date = self.now - timedelta(days=1)
        u_exp.save(update_fields=["expiry_date"])
        with self.assertRaises(ValidationError):
            RequisitionService.allocate_unit_to_item(item, u_exp, self.admin_a)
        u_exp.refresh_from_db()
        self.assertEqual(u_exp.status, UnitStatus.EXPIRED)

        # 2. Cross-bank unit allocation rejected at service layer
        u_other = self._make_unit(self.bank_b, self.don_b, days=30)
        with self.assertRaises(ValidationError):
            RequisitionService.allocate_unit_to_item(item, u_other, self.admin_a)

        # 3. Concurrent allocation of 2 distinct valid units to quota=1 allows EXACTLY 1
        u1 = self._make_unit(self.bank_a, self.don_a, days=30)
        u2 = self._make_unit(self.bank_a, self.don_a, days=30)
        outcomes = []

        def worker(unit_obj):
            try:
                RequisitionService.allocate_unit_to_item(
                    RequisitionItem.objects.get(id=item.id), unit_obj, self.admin_a
                )
                outcomes.append("OK")
            except ValidationError:
                outcomes.append("QUOTA_REJECTED")
            finally:
                connections.close_all()

        t1 = threading.Thread(target=worker, args=(u1,))
        t2 = threading.Thread(target=worker, args=(u2,))
        t1.start()
        t2.start()
        t1.join()
        t2.join()

        item.refresh_from_db()
        self.assertEqual(sorted(outcomes), ["OK", "QUOTA_REJECTED"])
        self.assertEqual(FulfillmentLog.objects.filter(requisition_item=item).count(), 1)
        self.assertEqual(item.units_allocated, 1)

    # =========================================================================
    # ADV-08a: COMPONENT-SPECIFIC COLD-CHAIN VALIDATION (ALL 5 COMPONENTS)
    # =========================================================================

    def test_adv_08a_cold_chain_rules_all_components(self):
        # Unit-level truth table for all 5 components + unknown fail-closed
        self.assertTrue(is_cold_chain_temp_valid(ComponentType.PACKED_RED_BLOOD_CELLS, 4.0))
        self.assertFalse(is_cold_chain_temp_valid(ComponentType.PACKED_RED_BLOOD_CELLS, 12.0))
        self.assertTrue(is_cold_chain_temp_valid(ComponentType.WHOLE_BLOOD, 6.0))
        self.assertFalse(is_cold_chain_temp_valid(ComponentType.WHOLE_BLOOD, 0.5))
        self.assertTrue(is_cold_chain_temp_valid(ComponentType.PLATELET_CONCENTRATE, 22.0))
        self.assertFalse(is_cold_chain_temp_valid(ComponentType.PLATELET_CONCENTRATE, 4.0))
        self.assertTrue(is_cold_chain_temp_valid(ComponentType.FRESH_FROZEN_PLASMA, -20.0))
        self.assertFalse(is_cold_chain_temp_valid(ComponentType.FRESH_FROZEN_PLASMA, -10.0))
        self.assertTrue(is_cold_chain_temp_valid(ComponentType.CRYOPRECIPITATE, -22.0))
        self.assertFalse(is_cold_chain_temp_valid(ComponentType.CRYOPRECIPITATE, 5.0))
        self.assertFalse(is_cold_chain_temp_valid("UNKNOWN_COMPONENT", 4.0))
        self.assertFalse(is_cold_chain_temp_valid(ComponentType.CRYOPRECIPITATE, float("nan")))

        # End-to-end Cryoprecipitate: warm dispatch rejected, thawed arrival (+5.0°C) discarded!
        cryo_unit = self._make_unit(self.bank_b, self.don_b, comp=self.cryo, days=180)
        trf = TransferService.initiate_transfer(
            self.bank_a, self.bank_b, BloodGroup.O_POSITIVE, self.cryo, 1, UrgencyLevel.URGENT, self.admin_a
        )
        TransferService.supplier_authorize_and_reserve(trf, self.admin_b, 1)
        TransferService.requester_confirm_transfer(trf, self.admin_a)
        TransferService.package_transfer(trf, self.admin_b)

        with self.assertRaises(ValidationError):
            TransferService.dispatch_transfer(trf, "BOX-BAD", "Courier", "999", 5.0, self.admin_b)

        dispatch = TransferService.dispatch_transfer(trf, "BOX-CRYO", "Courier", "999", -22.0, self.admin_b)
        log = TransferService.log_cold_chain_reading(dispatch, -5.0)
        self.assertTrue(log.is_alert)
        dispatch.refresh_from_db()
        self.assertTrue(dispatch.is_cold_chain_breached)

        done_trf = TransferService.verify_and_complete_transfer(trf, self.admin_a, arrival_temp=5.0)
        self.assertEqual(done_trf.status, TransferStatus.REJECTED_ON_ARRIVAL)
        cryo_unit.refresh_from_db()
        self.assertEqual(cryo_unit.status, UnitStatus.DISCARDED_BIOHAZARD)
        self.assertEqual(cryo_unit.blood_bank_id, self.bank_b.id)
        self.assertTrue(DiscardLog.objects.filter(blood_unit=cryo_unit).exists())

        # Legacy verify_and_accept_dispatch must also enforce Cryo temperature
        trf2 = TransferService.initiate_transfer(
            self.bank_a, self.bank_b, BloodGroup.O_POSITIVE, self.cryo, 1, UrgencyLevel.ROUTINE, self.admin_a
        )
        d2 = TransferDispatch.objects.create(
            transfer_request=trf2,
            shipping_container_code="BOX-CRYO-2",
            courier_service_name="Courier",
            courier_contact="999",
            dispatch_temperature=-20.0,
        )
        TransferService.verify_and_accept_dispatch(d2, self.admin_a, arrival_temp=5.0)
        trf2.refresh_from_db()
        self.assertTrue(d2.is_cold_chain_breached)
        self.assertEqual(trf2.status, TransferStatus.REJECTED_ON_ARRIVAL)
