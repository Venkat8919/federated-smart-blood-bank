"""
Authentication & Role-Based Access Control (RBAC) API Test Suite
Validates registration, login, JWT token blacklisting, profile, password change/reset,
and backend RBAC permission enforcement.
"""

import os
import re
import sys
import uuid
from pathlib import Path
from django.core import mail

ROOT_DIR = Path(__file__).resolve().parent.parent
BACKEND_DIR = ROOT_DIR / "backend"

sys.path.insert(0, str(BACKEND_DIR))
os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings")

import django
django.setup()

from django.test import TestCase, Client
from rest_framework import status
from users.models import CustomUser, UserRoleAudit
from users.services import UserService
from hospitals.models import BloodBank, Hospital
from common.models import UserRole


class AuthenticationRBACTestCase(TestCase):
    def setUp(self):
        self.client = Client()

        # Seed Facilities
        self.bank_1 = BloodBank.objects.create(
            name="Apex Regional Blood Center",
            license_number="LIC-APEX-001",
            contact_email="apex@bloodbank.org",
            contact_phone="+91-9123456780",
            address_line="10 Blood Center Way",
            city="Bengaluru",
            state="Karnataka",
            postal_code="560001",
            latitude=12.9716,
            longitude=77.5946
        )

        self.bank_2 = BloodBank.objects.create(
            name="Horizon Blood Services",
            license_number="LIC-HORIZON-002",
            contact_email="horizon@bloodbank.org",
            contact_phone="+91-9123456781",
            address_line="20 Red Cross Blvd",
            city="Mysuru",
            state="Karnataka",
            postal_code="570001",
            latitude=12.2958,
            longitude=76.6394
        )

        self.hospital_1 = Hospital.objects.create(
            name="City General Hospital",
            license_number="HOSP-GEN-001",
            trauma_level=1,
            latitude=12.9800,
            longitude=77.6000,
            contact_phone="+91-9123456799"
        )

        # Seed Users with the 4 distinct core roles
        self.sys_admin = UserService.register_user(
            username="admin_sarah",
            email="sarah@systemadmin.org",
            password="StrongPassword123!",
            role=UserRole.SYSTEM_ADMIN
        )

        self.bank_admin_1 = UserService.register_user(
            username="dr_rajesh",
            email="rajesh@apexbank.org",
            password="StrongPassword123!",
            role=UserRole.BANK_ADMIN,
            blood_bank=self.bank_1
        )

        self.bank_staff_1 = UserService.register_user(
            username="tech_vikram",
            email="vikram@apexbank.org",
            password="StrongPassword123!",
            role=UserRole.BANK_STAFF,
            blood_bank=self.bank_1
        )

        self.hospital_staff_1 = UserService.register_user(
            username="nurse_priya",
            email="priya@cityhospital.org",
            password="StrongPassword123!",
            role=UserRole.HOSPITAL_STAFF,
            hospital=self.hospital_1
        )

        # Helper to get auth header
        self.sys_tokens = UserService.get_tokens_for_user(self.sys_admin)
        self.bank_admin_tokens = UserService.get_tokens_for_user(self.bank_admin_1)
        self.bank_staff_tokens = UserService.get_tokens_for_user(self.bank_staff_1)
        self.hospital_staff_tokens = UserService.get_tokens_for_user(self.hospital_staff_1)

    def test_01_registration_success(self):
        """Verify successful user registration via API returns user profile and JWT tokens."""
        payload = {
            "username": "new_donor_ravi",
            "email": "ravi@example.com",
            "password": "ValidPassword999!",
            "password_confirm": "ValidPassword999!",
            "first_name": "Ravi",
            "last_name": "Verma",
            "phone_number": "+91-9876543210"
        }
        response = self.client.post(
            "/api/v1/auth/register/",
            data=payload,
            content_type="application/json"
        )
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        data = response.json()
        self.assertIn("tokens", data)
        self.assertIn("access", data["tokens"])
        self.assertIn("refresh", data["tokens"])
        self.assertEqual(data["user"]["username"], "new_donor_ravi")
        self.assertEqual(data["user"]["role"], UserRole.DONOR)

    def test_02_registration_privilege_escalation_prevented(self):
        """Verify public registration cannot self-assign System Admin or Bank Admin roles."""
        payload = {
            "username": "attacker_admin",
            "email": "attacker@evil.com",
            "password": "ValidPassword999!",
            "role": UserRole.SYSTEM_ADMIN
        }
        response = self.client.post(
            "/api/v1/auth/register/",
            data=payload,
            content_type="application/json"
        )
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("role", response.json())

    def test_03_login_success_and_invalid_credentials(self):
        """Verify login succeeds with username or email, and fails with bad password."""
        # 1. Login with username
        resp_username = self.client.post(
            "/api/v1/auth/login/",
            data={"username": "dr_rajesh", "password": "StrongPassword123!"},
            content_type="application/json"
        )
        self.assertEqual(resp_username.status_code, status.HTTP_200_OK)
        self.assertIn("access", resp_username.json()["tokens"])

        # 2. Login with email
        resp_email = self.client.post(
            "/api/v1/auth/login/",
            data={"username": "rajesh@apexbank.org", "password": "StrongPassword123!"},
            content_type="application/json"
        )
        self.assertEqual(resp_email.status_code, status.HTTP_200_OK)

        # 3. Login with wrong password
        resp_fail = self.client.post(
            "/api/v1/auth/login/",
            data={"username": "dr_rajesh", "password": "WrongPassword!"},
            content_type="application/json"
        )
        self.assertEqual(resp_fail.status_code, status.HTTP_400_BAD_REQUEST)

    def test_04_logout_and_token_blacklisting(self):
        """Verify logout blacklists refresh token so it cannot be used to refresh."""
        login_resp = self.client.post(
            "/api/v1/auth/login/",
            data={"username": "tech_vikram", "password": "StrongPassword123!"},
            content_type="application/json"
        )
        tokens = login_resp.json()["tokens"]
        refresh_token = tokens["refresh"]
        access_token = tokens["access"]

        # Logout with refresh token
        logout_resp = self.client.post(
            "/api/v1/auth/logout/",
            data={"refresh": refresh_token},
            content_type="application/json",
            HTTP_AUTHORIZATION=f"Bearer {access_token}"
        )
        self.assertEqual(logout_resp.status_code, status.HTTP_200_OK)

        # Attempt to refresh with the blacklisted token should now fail
        refresh_resp = self.client.post(
            "/api/v1/auth/token/refresh/",
            data={"refresh": refresh_token},
            content_type="application/json"
        )
        self.assertEqual(refresh_resp.status_code, status.HTTP_401_UNAUTHORIZED)

    def test_05_profile_retrieval_and_update(self):
        """Verify user can view and edit their own profile details."""
        auth_header = f"Bearer {self.bank_staff_tokens['access']}"

        # GET Profile
        get_resp = self.client.get(
            "/api/v1/auth/profile/",
            HTTP_AUTHORIZATION=auth_header
        )
        self.assertEqual(get_resp.status_code, status.HTTP_200_OK)
        self.assertEqual(get_resp.json()["username"], "tech_vikram")

        # PATCH Profile
        patch_resp = self.client.patch(
            "/api/v1/auth/profile/",
            data={"first_name": "Vikramaditya", "phone_number": "+91-9900112233"},
            content_type="application/json",
            HTTP_AUTHORIZATION=auth_header
        )
        self.assertEqual(patch_resp.status_code, status.HTTP_200_OK)
        self.assertEqual(patch_resp.json()["user"]["first_name"], "Vikramaditya")
        self.assertEqual(patch_resp.json()["user"]["phone_number"], "+91-9900112233")

    def test_06_password_change_flow(self):
        """Verify authenticated user can change password with correct old password."""
        auth_header = f"Bearer {self.hospital_staff_tokens['access']}"

        # 1. Fail with incorrect old password
        fail_resp = self.client.post(
            "/api/v1/auth/password-change/",
            data={
                "old_password": "IncorrectPassword!",
                "new_password": "BrandNewPassword123!",
                "confirm_password": "BrandNewPassword123!"
            },
            content_type="application/json",
            HTTP_AUTHORIZATION=auth_header
        )
        self.assertEqual(fail_resp.status_code, status.HTTP_400_BAD_REQUEST)

        # 2. Succeed with correct old password
        success_resp = self.client.post(
            "/api/v1/auth/password-change/",
            data={
                "old_password": "StrongPassword123!",
                "new_password": "BrandNewPassword123!",
                "confirm_password": "BrandNewPassword123!"
            },
            content_type="application/json",
            HTTP_AUTHORIZATION=auth_header
        )
        self.assertEqual(success_resp.status_code, status.HTTP_200_OK)

        # 3. Verify login works with new password
        new_login = self.client.post(
            "/api/v1/auth/login/",
            data={"username": "nurse_priya", "password": "BrandNewPassword123!"},
            content_type="application/json"
        )
        self.assertEqual(new_login.status_code, status.HTTP_200_OK)

    def test_07_password_reset_workflow(self):
        """Verify password reset sends token out-of-band via email and never exposes tokens in HTTP JSON."""
        mail.outbox.clear()
        # 1. Request reset token
        req_resp = self.client.post(
            "/api/v1/auth/password-reset/",
            data={"email": "sarah@systemadmin.org"},
            content_type="application/json"
        )
        self.assertEqual(req_resp.status_code, status.HTTP_200_OK)
        self.assertNotIn("uidb64", req_resp.json())
        self.assertNotIn("token", req_resp.json())
        self.assertEqual(len(mail.outbox), 1)
        body = mail.outbox[0].body
        uidb64 = re.search(r"uidb64=([^&\s]+)", body).group(1)
        token = re.search(r"token=([^&\s]+)", body).group(1)

        # 2. Confirm reset with token
        confirm_resp = self.client.post(
            "/api/v1/auth/password-reset-confirm/",
            data={
                "uidb64": uidb64,
                "token": token,
                "new_password": "ResetMasterPassword123!",
                "confirm_password": "ResetMasterPassword123!"
            },
            content_type="application/json"
        )
        self.assertEqual(confirm_resp.status_code, status.HTTP_200_OK)

        # 3. Confirm login works with reset password
        login_resp = self.client.post(
            "/api/v1/auth/login/",
            data={"username": "admin_sarah", "password": "ResetMasterPassword123!"},
            content_type="application/json"
        )
        self.assertEqual(login_resp.status_code, status.HTTP_200_OK)

    def test_08_rbac_system_admin_role_management(self):
        """Verify System Administrator can assign roles and view audit logs."""
        sys_auth = f"Bearer {self.sys_tokens['access']}"

        # System Admin promotes bank staff to bank admin
        assign_resp = self.client.post(
            f"/api/v1/users/{self.bank_staff_1.id}/assign-role/",
            data={"role": UserRole.BANK_ADMIN, "reason": "Promoted to co-director."},
            content_type="application/json",
            HTTP_AUTHORIZATION=sys_auth
        )
        self.assertEqual(assign_resp.status_code, status.HTTP_200_OK)
        self.bank_staff_1.refresh_from_db()
        self.assertEqual(self.bank_staff_1.role, UserRole.BANK_ADMIN)

        # Verify audit log exists
        audit = UserRoleAudit.objects.filter(user=self.bank_staff_1).first()
        self.assertIsNotNone(audit)
        self.assertEqual(audit.previous_role, UserRole.BANK_STAFF)
        self.assertEqual(audit.new_role, UserRole.BANK_ADMIN)
        self.assertEqual(audit.assigned_by, self.sys_admin)

    def test_09_rbac_bank_admin_restrictions(self):
        """Verify Blood Bank Admin can manage own staff, but cannot assign System Admin or touch other banks."""
        bank_admin_auth = f"Bearer {self.bank_admin_tokens['access']}"

        # Create another bank staff in Bank 2 (different blood bank)
        staff_bank_2 = UserService.register_user(
            username="other_staff",
            email="other@horizonbank.org",
            password="StrongPassword123!",
            role=UserRole.BANK_STAFF,
            blood_bank=self.bank_2
        )

        # 1. Bank Admin 1 attempts to promote staff in their OWN bank to System Admin (FORBIDDEN)
        resp_escalate = self.client.post(
            f"/api/v1/users/{self.bank_staff_1.id}/assign-role/",
            data={"role": UserRole.SYSTEM_ADMIN},
            content_type="application/json",
            HTTP_AUTHORIZATION=bank_admin_auth
        )
        self.assertEqual(resp_escalate.status_code, status.HTTP_400_BAD_REQUEST)

        # 2. Bank Admin 1 attempts to modify user in Bank 2 (FORBIDDEN / 404 due to queryset isolation)
        resp_other_bank = self.client.post(
            f"/api/v1/users/{staff_bank_2.id}/assign-role/",
            data={"role": UserRole.BANK_STAFF},
            content_type="application/json",
            HTTP_AUTHORIZATION=bank_admin_auth
        )
        self.assertIn(resp_other_bank.status_code, [status.HTTP_403_FORBIDDEN, status.HTTP_404_NOT_FOUND])

    def test_10_unauthorized_access_enforcement(self):
        """Verify unauthenticated calls receive 401 and regular users receive 403 on admin routes."""
        # 1. Unauthenticated request to protected profile endpoint
        unauth_resp = self.client.get("/api/v1/auth/profile/")
        self.assertEqual(unauth_resp.status_code, status.HTTP_401_UNAUTHORIZED)

        # 2. Hospital staff attempts to view administrative users list (FORBIDDEN)
        hosp_auth = f"Bearer {self.hospital_staff_tokens['access']}"
        hosp_resp = self.client.get(
            f"/api/v1/users/{self.sys_admin.id}/",
            HTTP_AUTHORIZATION=hosp_auth
        )
        self.assertEqual(hosp_resp.status_code, status.HTTP_403_FORBIDDEN)

        # 3. Blood bank staff attempts to access role-audits list (FORBIDDEN)
        staff_auth = f"Bearer {self.bank_staff_tokens['access']}"
        audit_resp = self.client.get(
            "/api/v1/user-role-audits/",
            HTTP_AUTHORIZATION=staff_auth
        )
        self.assertEqual(audit_resp.status_code, status.HTTP_403_FORBIDDEN)
