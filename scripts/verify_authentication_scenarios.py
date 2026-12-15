"""
Authentication & RBAC 9-Scenario Verification Script
Runs end-to-end against Django ORM and test client to reproduce and verify
all 9 scenarios demanded by the senior QA auditor.
"""

import os
import sys
import django

# Setup Django environment
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '..', 'backend')))
os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'config.settings')
django.setup()

from django.test import Client
from rest_framework import status
from users.models import CustomUser
from users.services import UserService
from hospitals.models import BloodBank
from common.models import UserRole

def run_all_scenarios():
    client = Client()
    results = {}

    print("======================================================================")
    print("FEDERATED SMART BLOOD BANK - AUTHENTICATION & RBAC VERIFICATION")
    print("======================================================================\n")

    # Ensure test users exist with known passwords
    admin_user = CustomUser.objects.filter(username="admin_apex").first()
    if not admin_user:
        metro_bank = BloodBank.objects.first()
        admin_user = CustomUser.objects.create_user(
            username="admin_apex",
            email="admin.apex@metrobank.org",
            password="Password@123!",
            role=UserRole.BANK_ADMIN,
            blood_bank=metro_bank
        )
    else:
        admin_user.set_password("Password@123!")
        admin_user.save()

    donor_user = CustomUser.objects.filter(username="donor_audit").first()
    if not donor_user:
        donor_user = CustomUser.objects.create_user(
            username="donor_audit",
            email="donor.audit@example.com",
            password="Password@123!",
            role=UserRole.DONOR
        )
    else:
        donor_user.set_password("Password@123!")
        donor_user.save()

    # -------------------------------------------------------------------------
    # SCENARIO 1: Unauthenticated profile access returns 401 (No auto-login)
    # -------------------------------------------------------------------------
    res1 = client.get("/api/v1/auth/profile/")
    s1_pass = (res1.status_code == status.HTTP_401_UNAUTHORIZED)
    results["Scenario 1: Open without login -> 401 Unauthorized"] = (
        s1_pass,
        f"Status: {res1.status_code} (Expected 401). Detail: {res1.json().get('detail', '')}"
    )

    # -------------------------------------------------------------------------
    # SCENARIO 2: Login with invalid credentials returns 400 Bad Request
    # -------------------------------------------------------------------------
    res2 = client.post(
        "/api/v1/auth/login/",
        data={"username": "admin_apex", "password": "WrongPassword@999"},
        content_type="application/json"
    )
    s2_pass = (res2.status_code == status.HTTP_400_BAD_REQUEST)
    results["Scenario 2: Invalid credentials -> 400 Bad Request"] = (
        s2_pass,
        f"Status: {res2.status_code} (Expected 400). Response: {res2.json()}"
    )

    # -------------------------------------------------------------------------
    # SCENARIO 3: Login with valid credentials returns 200 OK + JWT tokens
    # -------------------------------------------------------------------------
    res3 = client.post(
        "/api/v1/auth/login/",
        data={"username": "admin_apex", "password": "Password@123!"},
        content_type="application/json"
    )
    s3_data = res3.json()
    tokens = s3_data.get("tokens", {})
    access_token = tokens.get("access")
    refresh_token = tokens.get("refresh")
    user_data = s3_data.get("user", {})

    s3_pass = (
        res3.status_code == status.HTTP_200_OK and
        bool(access_token) and
        bool(refresh_token) and
        user_data.get("username") == "admin_apex"
    )
    results["Scenario 3: Valid credentials -> 200 OK + JWT tokens"] = (
        s3_pass,
        f"Status: {res3.status_code}. User: {user_data.get('username')}, Role: {user_data.get('role')}, JWT access present: {bool(access_token)}"
    )

    # -------------------------------------------------------------------------
    # SCENARIO 4: Refresh/session persistence using valid JWT
    # -------------------------------------------------------------------------
    res4 = client.get(
        "/api/v1/auth/profile/",
        HTTP_AUTHORIZATION=f"Bearer {access_token}"
    )
    s4_pass = (res4.status_code == status.HTTP_200_OK and res4.json().get("username") == "admin_apex")
    results["Scenario 4: Session persistence using Bearer JWT -> 200 OK"] = (
        s4_pass,
        f"Status: {res4.status_code}. Loaded profile for: {res4.json().get('username')}"
    )

    # -------------------------------------------------------------------------
    # SCENARIO 5: Logout & token blacklisting
    # -------------------------------------------------------------------------
    res5_logout = client.post(
        "/api/v1/auth/logout/",
        data={"refresh": refresh_token},
        content_type="application/json",
        HTTP_AUTHORIZATION=f"Bearer {access_token}"
    )
    # Now attempt to refresh using the blacklisted refresh token
    res5_reuse = client.post(
        "/api/v1/auth/token/refresh/",
        data={"refresh": refresh_token},
        content_type="application/json"
    )
    s5_pass = (
        res5_logout.status_code == status.HTTP_200_OK and
        res5_reuse.status_code == status.HTTP_401_UNAUTHORIZED
    )
    results["Scenario 5: Logout blacklists refresh token -> 401 on reuse"] = (
        s5_pass,
        f"Logout status: {res5_logout.status_code}, Blacklisted refresh reuse: {res5_reuse.status_code} (Expected 401)"
    )

    # -------------------------------------------------------------------------
    # SCENARIO 6: Access protected dashboard endpoints without login -> 401
    # -------------------------------------------------------------------------
    protected_urls = [
        "/api/v1/users/me/",
        "/api/v1/inventory/",
        "/api/v1/requisitions/",
        "/api/v1/transfers/",
    ]
    s6_all_401 = True
    for url in protected_urls:
        r = client.get(url)
        if r.status_code != status.HTTP_401_UNAUTHORIZED:
            s6_all_401 = False
            break
    results["Scenario 6: Access protected clinical APIs without login -> 401"] = (
        s6_all_401,
        f"Protected endpoints ({', '.join(protected_urls)}) all returned 401"
    )

    # -------------------------------------------------------------------------
    # SCENARIO 7: Expired or malformed JWT rejected -> 401
    # -------------------------------------------------------------------------
    res7 = client.get(
        "/api/v1/auth/profile/",
        HTTP_AUTHORIZATION="Bearer eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9.invalid.signature"
    )
    s7_pass = (res7.status_code == status.HTTP_401_UNAUTHORIZED)
    results["Scenario 7: Malformed/expired JWT rejected -> 401 Unauthorized"] = (
        s7_pass,
        f"Status: {res7.status_code}. Detail: {res7.json().get('detail', '')}"
    )

    # -------------------------------------------------------------------------
    # SCENARIO 8: Role-based permissions & privilege escalation prevention
    # -------------------------------------------------------------------------
    donor_tokens = UserService.get_tokens_for_user(donor_user)
    donor_access = donor_tokens["access"]

    # Donor attempting to trigger inventory monitoring sweep
    res8_donor_sweep = client.post(
        "/api/v1/analytics/inventory-monitor/run/",
        data={},
        content_type="application/json",
        HTTP_AUTHORIZATION=f"Bearer {donor_access}"
    )
    # Donor attempting to access user role audit logs
    res8_donor_audit = client.get(
        "/api/v1/user-role-audits/",
        HTTP_AUTHORIZATION=f"Bearer {donor_access}"
    )
    s8_pass = (
        res8_donor_sweep.status_code == status.HTTP_403_FORBIDDEN and
        res8_donor_audit.status_code == status.HTTP_403_FORBIDDEN
    )
    results["Scenario 8: Role enforcement prevents unauthorized operations -> 403"] = (
        s8_pass,
        f"Donor sweep status: {res8_donor_sweep.status_code} (403), Donor audit log access: {res8_donor_audit.status_code} (403)"
    )

    # -------------------------------------------------------------------------
    # SCENARIO 9: Direct access to Analytics & ML endpoints without token -> 401
    # -------------------------------------------------------------------------
    analytics_urls = [
        "/api/v1/analytics/demand-prediction/",
        "/api/v1/analytics/federated-learning/",
        "/api/v1/analytics/explainability/global/",
        "/api/v1/analytics/inventory-monitor/status/",
    ]
    s9_all_401 = True
    for url in analytics_urls:
        r = client.get(url)
        if r.status_code != status.HTTP_401_UNAUTHORIZED:
            s9_all_401 = False
            break
    results["Scenario 9: Unauthenticated analytics/ML queries strictly rejected -> 401"] = (
        s9_all_401,
        f"Analytics endpoints ({', '.join(analytics_urls)}) all returned 401"
    )

    # Summary table output
    all_passed = True
    for name, (passed, details) in results.items():
        status_str = "[PASS]" if passed else "[FAIL]"
        if not passed:
            all_passed = False
        print(f"{status_str} {name}")
        print(f"       Details: {details}\n")

    print("======================================================================")
    if all_passed:
        print("ALL 9 AUTHENTICATION SCENARIOS VERIFIED AND PASSED!")
    else:
        print("SOME SCENARIOS FAILED!")
    print("======================================================================")
    return all_passed

if __name__ == "__main__":
    success = run_all_scenarios()
    sys.exit(0 if success else 1)
