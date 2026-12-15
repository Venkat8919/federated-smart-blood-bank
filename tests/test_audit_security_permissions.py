"""
Audit Test Suite: Security, Authentication, RBAC, and Permissions Enforcement.

Verifies:
1. Strict 401 Unauthorized for unauthenticated requests on protected endpoints.
2. Strict 403 Forbidden for non-privileged roles (e.g. Registered Donors attempting clinical operations).
3. Role boundaries: Hospital Staff vs Bank Staff vs Bank Admin vs System Admin.
4. Object-level permissions: Bank Admin managing only their own facility's staff.
5. Invalidation and blacklisting of JWT refresh tokens.
6. Protection of inventory monitoring execution endpoint against anonymous triggers.
"""

import uuid
from datetime import datetime, timezone, timedelta
from django.test import TestCase, Client
from rest_framework import status

from common.models import UserRole, BloodGroup, ComponentType, UnitStatus
from hospitals.models import BloodBank, Hospital, StorageUnit
from inventory.models import BloodComponentType, BloodUnit
from users.services import UserService
from users.models import CustomUser


class SecurityAndPermissionsAuditTestCase(TestCase):
    """
    Exhaustive penetration and permission auditing across all domain APIs.
    """

    def setUp(self):
        self.client = Client()
        self.now = datetime.now(timezone.utc)

        # 1. Setup Facilities
        self.bank_a = BloodBank.objects.create(
            name="Alpha Blood Center",
            license_number=f"LIC-ALPHA-{uuid.uuid4().hex[:6].upper()}",
            contact_email="alpha@bloodbank.org",
            contact_phone="+91-11-20000001",
            address_line="10 Alpha Way",
            city="New Delhi",
            state="Delhi",
            postal_code="110001",
            latitude=28.6139,
            longitude=77.2090
        )
        self.bank_b = BloodBank.objects.create(
            name="Beta Blood Center",
            license_number=f"LIC-BETA-{uuid.uuid4().hex[:6].upper()}",
            contact_email="beta@bloodbank.org",
            contact_phone="+91-11-20000002",
            address_line="20 Beta Blvd",
            city="New Delhi",
            state="Delhi",
            postal_code="110002",
            latitude=28.6300,
            longitude=77.2200
        )
        self.hospital = Hospital.objects.create(
            name="General Hospital",
            license_number=f"LIC-HOSP-{uuid.uuid4().hex[:6].upper()}",
            trauma_level=1,
            contact_phone="+91-11-20000003",
            address_line="30 Hospital Rd",
            latitude=28.6200,
            longitude=77.2100
        )
        self.comp_prbc, _ = BloodComponentType.objects.get_or_create(
            code=ComponentType.PACKED_RED_BLOOD_CELLS,
            defaults={
                "name": "Packed Red Blood Cells",
                "shelf_life_days": 42,
                "storage_temp_min": 2.0,
                "storage_temp_max": 6.0,
                "requires_agitation": False
            }
        )

        # 2. Setup Role Users
        self.sys_admin = UserService.register_user(
            username=f"sysadmin_{uuid.uuid4().hex[:6]}",
            email="sysadmin@smartbloodbank.org",
            password="AdminPassword123!",
            role=UserRole.SYSTEM_ADMIN
        )
        self.bank_admin_a = UserService.register_user(
            username=f"bankadmin_a_{uuid.uuid4().hex[:6]}",
            email="admin.a@bloodbank.org",
            password="AdminPassword123!",
            role=UserRole.BANK_ADMIN,
            blood_bank=self.bank_a
        )
        self.bank_staff_a = UserService.register_user(
            username=f"bankstaff_a_{uuid.uuid4().hex[:6]}",
            email="staff.a@bloodbank.org",
            password="StaffPassword123!",
            role=UserRole.BANK_STAFF,
            blood_bank=self.bank_a
        )
        self.bank_staff_b = UserService.register_user(
            username=f"bankstaff_b_{uuid.uuid4().hex[:6]}",
            email="staff.b@bloodbank.org",
            password="StaffPassword123!",
            role=UserRole.BANK_STAFF,
            blood_bank=self.bank_b
        )
        self.hospital_staff = UserService.register_user(
            username=f"hospstaff_{uuid.uuid4().hex[:6]}",
            email="hospstaff@hospital.org",
            password="HospPassword123!",
            role=UserRole.HOSPITAL_STAFF,
            hospital=self.hospital
        )
        self.donor_user = UserService.register_user(
            username=f"donor_{uuid.uuid4().hex[:6]}",
            email="donor@citizen.org",
            password="DonorPassword123!",
            role=UserRole.DONOR
        )

        # Tokens
        self.token_donor = UserService.get_tokens_for_user(self.donor_user)["access"]
        self.token_hosp = UserService.get_tokens_for_user(self.hospital_staff)["access"]
        self.token_staff_a = UserService.get_tokens_for_user(self.bank_staff_a)["access"]
        self.token_admin_a = UserService.get_tokens_for_user(self.bank_admin_a)["access"]
        self.token_sysadmin = UserService.get_tokens_for_user(self.sys_admin)["access"]

    def _auth(self, token):
        return {"HTTP_AUTHORIZATION": f"Bearer {token}"}

    def test_unauthenticated_access_rejected(self):
        """
        Verify that protected clinical endpoints strictly reject unauthenticated requests with 401.
        """
        endpoints = [
            ("GET", "/api/v1/auth/profile/"),
            ("GET", "/api/v1/inventory/"),
            ("POST", "/api/v1/inventory/"),
            ("GET", "/api/v1/requisitions/"),
            ("POST", "/api/v1/requisitions/"),
            ("GET", "/api/v1/transfers/"),
            ("POST", "/api/v1/transfers/"),
            ("POST", "/api/v1/analytics/inventory-monitor/run/"),
            ("GET", "/api/v1/analytics/demand-prediction/"),
            ("GET", "/api/v1/analytics/federated-learning/"),
            ("GET", "/api/v1/analytics/explainability/global/"),
            ("GET", "/api/v1/analytics/inventory-monitor/status/"),
        ]
        for method, endpoint in endpoints:
            if method == "GET":
                res = self.client.get(endpoint)
            else:
                res = self.client.post(endpoint, data={}, content_type="application/json")
            self.assertEqual(
                res.status_code, status.HTTP_401_UNAUTHORIZED,
                f"Endpoint {method} {endpoint} failed to reject unauthenticated request with 401. Got {res.status_code}."
            )

    def test_donor_cannot_perform_clinical_mutations(self):
        """
        Audits that a Donor role user is strictly forbidden (403) from creating requisitions,
        modifying inventory, sweeping stock, or triggering monitoring.
        """
        # 1. Donor cannot create hospital requisition
        res_req = self.client.post(
            "/api/v1/requisitions/",
            data={
                "hospital": str(self.hospital.id),
                "target_blood_bank": str(self.bank_a.id),
                "patient_name": "Unauthorized Attempt",
                "patient_id": "P-999",
                "patient_blood_group": BloodGroup.O_POSITIVE,
                "urgency": "URGENT",
                "clinical_indication": "None"
            },
            content_type="application/json",
            **self._auth(self.token_donor)
        )
        self.assertEqual(res_req.status_code, status.HTTP_403_FORBIDDEN)

        # 2. Donor cannot create blood unit
        res_unit = self.client.post(
            "/api/v1/inventory/",
            data={
                "unit_barcode": "MALICIOUS-UNIT-01",
                "blood_bank": str(self.bank_a.id),
                "blood_group": BloodGroup.O_POSITIVE,
                "component_type": str(self.comp_prbc.id),
                "volume_ml": 350
            },
            content_type="application/json",
            **self._auth(self.token_donor)
        )
        self.assertEqual(res_unit.status_code, status.HTTP_403_FORBIDDEN)

        # 3. Donor cannot trigger expired unit sweep
        res_sweep = self.client.post(
            "/api/v1/inventory/sweep_expired/",
            data={"blood_bank": str(self.bank_a.id)},
            content_type="application/json",
            **self._auth(self.token_donor)
        )
        self.assertEqual(res_sweep.status_code, status.HTTP_403_FORBIDDEN)

        # 4. Donor cannot run inventory monitor sweep
        res_mon = self.client.post(
            "/api/v1/analytics/inventory-monitor/run/",
            data={"blood_bank": str(self.bank_a.id)},
            content_type="application/json",
            **self._auth(self.token_donor)
        )
        self.assertEqual(res_mon.status_code, status.HTTP_403_FORBIDDEN)

    def test_bank_admin_cannot_manage_staff_of_other_bank(self):
        """
        Audits object-level permission: Bank Admin of Bank A cannot assign roles
        or alter accounts of staff belonging to Bank B (multi-tenant boundary).
        """
        # Bank Admin A attempts to change role of Bank Staff B
        res = self.client.post(
            f"/api/v1/users/{self.bank_staff_b.id}/assign-role/",
            data={"role": UserRole.BANK_ADMIN, "reason": "Privilege escalation attempt"},
            content_type="application/json",
            **self._auth(self.token_admin_a)
        )
        # Must be rejected (403 Forbidden or 404 Not Found due to tenant queryset isolation)
        self.assertIn(
            res.status_code,
            [status.HTTP_403_FORBIDDEN, status.HTTP_404_NOT_FOUND],
            "Cross-facility staff modification was not blocked."
        )

    def test_system_admin_can_manage_any_user(self):
        """
        Verifies System Administrator has full multi-facility administrative rights.
        """
        res = self.client.post(
            f"/api/v1/users/{self.bank_staff_b.id}/assign-role/",
            data={"role": UserRole.LAB_TECH, "reason": "Promoted to Lab Technician by System Admin"},
            content_type="application/json",
            **self._auth(self.token_sysadmin)
        )
        self.assertEqual(res.status_code, status.HTTP_200_OK)
        self.bank_staff_b.refresh_from_db()
        self.assertEqual(self.bank_staff_b.role, UserRole.LAB_TECH)

    def test_invalid_and_blacklisted_tokens_rejected(self):
        """
        Verifies that forged tokens and blacklisted refresh tokens cannot be used.
        """
        # 1. Forged token
        forged_token = "eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9.e30.fake_signature"
        res_forged = self.client.get("/api/v1/auth/profile/", **self._auth(forged_token))
        self.assertEqual(res_forged.status_code, status.HTTP_401_UNAUTHORIZED)

        # 2. Blacklist token upon logout
        tokens = UserService.get_tokens_for_user(self.donor_user)
        refresh_token = tokens["refresh"]

        # Logout with refresh token
        res_logout = self.client.post(
            "/api/v1/auth/logout/",
            data={"refresh": refresh_token},
            content_type="application/json",
            **self._auth(tokens["access"])
        )
        self.assertEqual(res_logout.status_code, status.HTTP_200_OK)

        # Attempt to use blacklisted refresh token on refresh endpoint
        res_refresh = self.client.post(
            "/api/v1/auth/token/refresh/",
            data={"refresh": refresh_token},
            content_type="application/json"
        )
        self.assertEqual(res_refresh.status_code, status.HTTP_401_UNAUTHORIZED)
