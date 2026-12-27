"""
Real Live-Browser Playwright E2E Runner (Isolated PostgreSQL Test Database!).

- NEVER touches live `smartbloodbank_db`! Sets up an isolated `test_fsbb_e2e_db`
  database via Django test utilities, spins up a threaded Django WSGI server +
  static SPA proxy for `frontend/dist/`, and drives cached Chromium through all
  12 Sprint 2 journeys across all 4 main roles (SYSTEM_ADMIN, BANK_STAFF,
  HOSPITAL_STAFF, DONOR):
  1. Invalid credentials handling on /login
  2. Login and logout flow
  3. Token expiration auto-logout redirect
  4. Role-based navigation & 403 route guard
  5. Donor portal registration, profile activation, appointment booking & cancel
  6. Blood inventory (BANK_STAFF catalog + discard reload, HOSPITAL_STAFF aggregate view)
  7. Blood requests lifecycle (create -> approve -> allocate -> dispatch -> complete) & no premature Allocate button
  8. Blood transfers full handshake & unchecked TTI crossmatch safety acknowledgement
  9. Storage temperature logging excursion & Notifications visibility
  10. Admin management directory, facility association contract & Role Audit Trail
  11. Operational reports preview & RFC-4180 CSV export download
  12. API failure handling (simulated 500 on DonorPortal eligibility & AdminManagement hospitals)
"""

import http.server
import json
import mimetypes
import os
import socketserver
import sys
import threading
import time
import urllib.error
import urllib.request
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
BACKEND_DIR = REPO_ROOT / "backend"
DIST_DIR = REPO_ROOT / "frontend" / "dist"
CHROME_PATH = Path(os.environ.get("LOCALAPPDATA", "")) / "ms-playwright" / "chromium-1234" / "chrome-win64" / "chrome.exe"

sys.path.insert(0, str(BACKEND_DIR))
sys.path.insert(0, str(REPO_ROOT))
os.environ["DJANGO_SETTINGS_MODULE"] = "config.settings"

import django
django.setup()

from django.core.wsgi import get_wsgi_application
from django.test.utils import setup_databases, teardown_databases
from wsgiref.simple_server import make_server, WSGIRequestHandler, WSGIServer
from socketserver import ThreadingMixIn

from playwright.sync_api import sync_playwright

from blood_requests.models import BloodRequisition, RequisitionItem
from blood_transfers.services import TransferService
from common.models import BloodGroup, ComponentType, RequisitionStatus, TestResult, UnitStatus, UrgencyLevel, UserRole
from donations.models import DonationCamp, DonationRecord
from donors.models import Donor
from hospitals.models import BloodBank, Hospital, StorageUnit
from inventory.models import BloodComponentType, BloodInventory, BloodUnit, InfectiousTestRecord
from inventory.services import InventoryService
from users.services import UserService


class QuietHandler(WSGIRequestHandler):
    def log_message(self, format, *args):
        pass


class ThreadedWSGIServer(ThreadingMixIn, WSGIServer):
    daemon_threads = True


def make_spa_proxy_handler(api_origin: str):
    class SPAProxyHandler(http.server.BaseHTTPRequestHandler):
        def log_message(self, format, *args):
            pass

        def _proxy(self):
            target_url = f"{api_origin}{self.path}"
            length = int(self.headers.get("Content-Length", "0") or "0")
            body = self.rfile.read(length) if length > 0 else None
            headers = {
                k: v for k, v in self.headers.items()
                if k.lower() not in ("host", "content-length", "connection")
            }
            headers["Connection"] = "close"
            req = urllib.request.Request(target_url, data=body, headers=headers, method=self.command)
            try:
                with urllib.request.urlopen(req, timeout=30) as resp:
                    resp_body = resp.read()
                    self.send_response(resp.status)
                    for hk, hv in resp.getheaders():
                        if hk.lower() not in ("transfer-encoding", "connection", "content-length"):
                            self.send_header(hk, hv)
                    self.send_header("Content-Length", str(len(resp_body)))
                    self.send_header("Connection", "close")
                    self.end_headers()
                    self.wfile.write(resp_body)
            except urllib.error.HTTPError as e:
                err_body = e.read()
                self.send_response(e.code)
                for hk, hv in e.headers.items():
                    if hk.lower() not in ("transfer-encoding", "connection", "content-length"):
                        self.send_header(hk, hv)
                self.send_header("Content-Length", str(len(err_body)))
                self.send_header("Connection", "close")
                self.end_headers()
                try:
                    self.wfile.write(err_body)
                except (ConnectionAbortedError, BrokenPipeError):
                    pass
            except (ConnectionAbortedError, BrokenPipeError):
                pass

        def do_GET(self):
            if self.path.startswith("/api/"):
                return self._proxy()
            rel = self.path.split("?", 1)[0].lstrip("/")
            candidate = (DIST_DIR / rel).resolve()
            if rel and candidate.is_file() and str(candidate).startswith(str(DIST_DIR.resolve())):
                ctype, _ = mimetypes.guess_type(str(candidate))
                data = candidate.read_bytes()
            else:
                ctype = "text/html; charset=utf-8"
                data = (DIST_DIR / "index.html").read_bytes()
            self.send_response(200)
            self.send_header("Content-Type", ctype or "application/octet-stream")
            self.send_header("Content-Length", str(len(data)))
            self.send_header("Connection", "close")
            self.end_headers()
            try:
                self.wfile.write(data)
            except (ConnectionAbortedError, BrokenPipeError):
                pass

        def do_POST(self): return self._proxy()
        def do_PUT(self): return self._proxy()
        def do_PATCH(self): return self._proxy()
        def do_DELETE(self): return self._proxy()
        def do_OPTIONS(self): return self._proxy()

    return SPAProxyHandler


def seed_e2e_data():
    bank_a = BloodBank.objects.create(
        name="E2E Apex Center", license_number="E2E-BA-001",
        contact_email="apex@e2e.test", contact_phone="1111111111",
        address_line="10 Main Rd", city="Bengaluru", state="KA", postal_code="560001",
        latitude=Decimal("12.971600"), longitude=Decimal("77.594600"),
    )
    bank_b = BloodBank.objects.create(
        name="E2E Horizon Center", license_number="E2E-BB-002",
        contact_email="horizon@e2e.test", contact_phone="2222222222",
        address_line="20 Cross Rd", city="Bengaluru", state="KA", postal_code="560002",
        latitude=Decimal("12.981600"), longitude=Decimal("77.604600"),
    )
    hosp = Hospital.objects.create(
        name="E2E General Hospital", license_number="E2E-H-001",
        trauma_level=1, latitude=Decimal("12.972000"), longitude=Decimal("77.595000"),
        contact_phone="3333333333",
    )
    storage_a = StorageUnit.objects.create(
        blood_bank=bank_a, unit_name="E2E Cooler A1",
        target_temp_min=Decimal("2.00"), target_temp_max=Decimal("6.00"),
        capacity_units=100, is_operational=True,
    )
    storage_b = StorageUnit.objects.create(
        blood_bank=bank_b, unit_name="E2E Cooler B1",
        target_temp_min=Decimal("2.00"), target_temp_max=Decimal("6.00"),
        capacity_units=100, is_operational=True,
    )
    comp_prbc, _ = BloodComponentType.objects.get_or_create(
        code=ComponentType.PACKED_RED_BLOOD_CELLS,
        defaults={
            "name": "Packed Red Blood Cells (PRBC)",
            "shelf_life_days": 42,
            "storage_temp_min": Decimal("2.00"),
            "storage_temp_max": Decimal("6.00"),
        },
    )
    DonationCamp.objects.create(
        blood_bank=bank_a, camp_name="E2E Community Drive",
        location_address="City Hall", start_date=date.today() + timedelta(days=3),
        end_date=date.today() + timedelta(days=3), target_units=50, organized_by="Red Cross Demo",
    )
    UserService.register_user(
        username="e2e_sysadmin", email="e2e_sys@test.local",
        password="E2EStrongPassword@1!", role=UserRole.SYSTEM_ADMIN,
    )
    staff_a = UserService.register_user(
        username="e2e_staff_a", email="e2e_stfa@test.local",
        password="E2EStrongPassword@1!", role=UserRole.BANK_STAFF, blood_bank=bank_a,
    )
    staff_b = UserService.register_user(
        username="e2e_staff_b", email="e2e_stfb@test.local",
        password="E2EStrongPassword@1!", role=UserRole.BANK_STAFF, blood_bank=bank_b,
    )
    hosp_user = UserService.register_user(
        username="e2e_hosp", email="e2e_hosp@test.local",
        password="E2EStrongPassword@1!", role=UserRole.HOSPITAL_STAFF, hospital=hosp,
    )
    donor_obj = Donor.objects.create(
        first_name="Maya", last_name="Rao", national_id="E2E-NID-001",
        date_of_birth=date(1994, 4, 15), gender="FEMALE",
        blood_group=BloodGroup.O_POSITIVE, registered_bank=bank_a,
    )
    donation = DonationRecord.objects.create(
        donor=donor_obj, blood_bank=bank_a, phlebotomist=staff_a,
        donation_number="E2E-DON-001", volume_ml=450, donation_type="VOLUNTARY",
    )
    donation_b = DonationRecord.objects.create(
        donor=Donor.objects.create(
            first_name="Rohan", last_name="Das", national_id="E2E-NID-002",
            date_of_birth=date(1993, 2, 10), gender="MALE",
            blood_group=BloodGroup.O_POSITIVE, registered_bank=bank_b,
        ),
        blood_bank=bank_b, phlebotomist=staff_b,
        donation_number="E2E-DON-B01", volume_ml=450, donation_type="VOLUNTARY",
    )
    now = datetime.now(timezone.utc)
    seeded_units = [
        BloodUnit.objects.create(
            unit_barcode="E2E-AVAIL-A1", donation_record=donation, blood_bank=bank_a,
            component_type=comp_prbc, blood_group=BloodGroup.O_POSITIVE, volume_ml=350,
            storage_unit=storage_a, status=UnitStatus.AVAILABLE,
            collection_date=now - timedelta(days=2), expiry_date=now + timedelta(days=25),
        ),
        BloodUnit.objects.create(
            unit_barcode="E2E-AVAIL-A2-XFER", donation_record=donation, blood_bank=bank_a,
            component_type=comp_prbc, blood_group=BloodGroup.O_POSITIVE, volume_ml=350,
            storage_unit=storage_a, status=UnitStatus.AVAILABLE,
            collection_date=now - timedelta(days=2), expiry_date=now + timedelta(days=25),
        ),
        BloodUnit.objects.create(
            unit_barcode="E2E-DISCARD-A3", donation_record=donation, blood_bank=bank_a,
            component_type=comp_prbc, blood_group=BloodGroup.O_POSITIVE, volume_ml=350,
            storage_unit=storage_a, status=UnitStatus.AVAILABLE,
            collection_date=now - timedelta(days=2), expiry_date=now + timedelta(days=25),
        ),
        BloodUnit.objects.create(
            unit_barcode="E2E-AVAIL-B1", donation_record=donation_b, blood_bank=bank_b,
            component_type=comp_prbc, blood_group=BloodGroup.O_POSITIVE, volume_ml=350,
            storage_unit=storage_b, status=UnitStatus.AVAILABLE,
            collection_date=now - timedelta(days=2), expiry_date=now + timedelta(days=25),
        ),
    ]
    for su in seeded_units:
        InfectiousTestRecord.objects.create(
            blood_unit=su,
            tested_by=staff_a if su.blood_bank_id == bank_a.id else staff_b,
            hiv_test=TestResult.NON_REACTIVE,
            hbsag_test=TestResult.NON_REACTIVE,
            hcv_test=TestResult.NON_REACTIVE,
            syphilis_test=TestResult.NON_REACTIVE,
            malaria_test=TestResult.NON_REACTIVE,
            overall_safe=True,
        )
    InventoryService.sync_inventory_aggregate(bank_a, BloodGroup.O_POSITIVE, comp_prbc)
    InventoryService.sync_inventory_aggregate(bank_b, BloodGroup.O_POSITIVE, comp_prbc)

    # Seed a REJECTED requisition to confirm no Allocate Unit button is rendered
    rej_req = BloodRequisition.objects.create(
        requisition_number="REQ-E2E-REJ",
        hospital=hosp,
        target_blood_bank=bank_a,
        requested_by=hosp_user,
        patient_token="PT-REJ-01",
        urgency=UrgencyLevel.ROUTINE,
        status=RequisitionStatus.REJECTED,
        required_by=now + timedelta(days=1),
        rejection_reason="Seeded rejected request check",
    )
    RequisitionItem.objects.create(
        requisition=rej_req, blood_group=BloodGroup.O_POSITIVE, component_type=comp_prbc, units_requested=1
    )

    # Seed a REQUESTED inter-bank transfer (bank_b requests from bank_a)
    transfer = TransferService.initiate_transfer(
        requesting_bank=bank_b,
        supplying_bank=bank_a,
        blood_group=BloodGroup.O_POSITIVE,
        component_type=comp_prbc,
        units_requested=1,
        priority=UrgencyLevel.ROUTINE,
        requester_officer=staff_b,
        clinical_justification="E2E Sprint 2 handshake test",
    )
    return {"bank_a": bank_a, "bank_b": bank_b, "hosp": hosp, "transfer_number": transfer.transfer_number}


def login_ui(page, base_url, username, password):
    page.goto(f"{base_url}/login", wait_until="networkidle")
    page.evaluate("() => localStorage.clear()")
    page.goto(f"{base_url}/login", wait_until="networkidle")
    page.locator('input[autocomplete="username"]').fill(username)
    page.locator('input[autocomplete="current-password"]').fill(password)
    page.locator('button[type="submit"]').click()
    page.wait_for_url(f"{base_url}/", timeout=10000)


def main():
    assert DIST_DIR.exists(), "frontend/dist/ must be built first."
    assert CHROME_PATH.exists(), f"Cached Chromium not found at {CHROME_PATH}"

    from django.conf import settings
    settings.DATABASES["default"].setdefault("TEST", {})["NAME"] = f"test_fsbb_e2e_{int(time.time())}"
    print(f"Setting up isolated PostgreSQL test DB: {settings.DATABASES['default']['TEST']['NAME']}", flush=True)
    old_config = setup_databases(verbosity=0, interactive=False, keepdb=False)
    print("Test DB migrated & ready.", flush=True)
    results = []
    console_errors = []
    api_server = None
    spa_server = None
    api_started = False
    spa_started = False

    try:
        ctx = seed_e2e_data()
        print("E2E seed data created.", flush=True)
        wsgi_app = get_wsgi_application()
        api_server = make_server("127.0.0.1", 0, wsgi_app, server_class=ThreadedWSGIServer, handler_class=QuietHandler)
        api_port = api_server.server_port
        threading.Thread(target=api_server.serve_forever, daemon=True).start()
        api_started = True
        print(f"WSGI API server listening on :{api_port}", flush=True)

        handler_cls = make_spa_proxy_handler(f"http://127.0.0.1:{api_port}")
        spa_server = socketserver.ThreadingTCPServer(("127.0.0.1", 0), handler_cls)
        spa_server.daemon_threads = True
        spa_server.allow_reuse_address = True
        spa_port = spa_server.server_address[1]
        threading.Thread(target=spa_server.serve_forever, daemon=True).start()
        spa_started = True
        print(f"SPA proxy listening on :{spa_port}", flush=True)

        base_url = f"http://127.0.0.1:{spa_port}"

        with sync_playwright() as p:
            print("Launching headless Chromium...", flush=True)
            browser = p.chromium.launch(executable_path=str(CHROME_PATH), headless=True)
            print("Chromium launched.", flush=True)
            context = browser.new_context(accept_downloads=True)
            page = context.new_page()
            page.on("pageerror", lambda err: console_errors.append(str(err)))

            def run_journey(name, fn):
                t0 = time.time()
                try:
                    detail = fn()
                    results.append({"journey": name, "status": "PASS", "duration_sec": round(time.time() - t0, 2), "detail": detail})
                    print(f"  [PASS] {name} ({round(time.time()-t0, 2)}s): {detail}")
                except Exception as exc:
                    results.append({"journey": name, "status": "FAIL", "duration_sec": round(time.time() - t0, 2), "detail": str(exc)[:400]})
                    print(f"  [FAIL] {name}: {exc}")

            # Warm up WSGI/DB connection before journey timings start
            try:
                urllib.request.urlopen(f"{base_url}/api/v1/health/", timeout=15).read()
            except Exception:
                pass

            # 1. Invalid credentials handling
            def j1():
                page.goto(f"{base_url}/login", wait_until="networkidle")
                page.locator('input[autocomplete="username"]').fill("e2e_staff_a")
                page.locator('input[autocomplete="current-password"]').fill("WrongPassword!99")
                page.locator('button[type="submit"]').click()
                page.locator('[role="alert"]').first.wait_for(timeout=15000)
                assert "/login" in page.url, f"Expected to remain on /login, got {page.url}"
                return "Invalid credentials rejected loudly via role=alert banner; stayed on /login"

            # 2. Login and logout flow
            def j2():
                login_ui(page, base_url, "e2e_staff_a", "E2EStrongPassword@1!")
                page.locator('button[title="Sign out of session"]').click()
                page.wait_for_url(f"{base_url}/login", timeout=10000)
                tok = page.evaluate("() => localStorage.getItem('access_token')")
                assert tok is None, "access_token was not cleared on logout"
                return "Authenticated to / and signed out cleanly via Topbar clearing JWT tokens"

            # 3. Token expiration handling
            def j3():
                page.goto(f"{base_url}/login", wait_until="networkidle")
                page.evaluate("() => { localStorage.setItem('access_token', 'invalid.expired.token'); localStorage.removeItem('refresh_token'); }")
                page.goto(f"{base_url}/inventory", wait_until="networkidle")
                page.wait_for_url(f"{base_url}/login", timeout=10000)
                tok = page.evaluate("() => localStorage.getItem('access_token')")
                assert tok is None, "Expired token should be cleared"
                return "Expired access token without refresh token automatically redirected to /login and cleared storage"

            # 4. Donor registration, login, portal & appointment booking/cancel
            def j4():
                page.goto(f"{base_url}/register", wait_until="networkidle")
                page.locator('input[name="first_name"]').fill("Kiran")
                page.locator('input[name="last_name"]').fill("Patel")
                page.locator('input[name="username"]').fill("e2e_donor_1")
                page.locator('input[name="email"]').fill("kiran@e2e.test")
                page.locator('input[name="password"]').fill("DonorStrong@2026!")
                page.locator('input[name="password_confirm"]').fill("DonorStrong@2026!")
                page.locator('button[type="submit"]').click()
                page.wait_for_url(f"{base_url}/", timeout=10000)
                page.goto(f"{base_url}/donor-portal", wait_until="networkidle")
                page.get_by_placeholder("First Name").fill("Kiran")
                page.get_by_placeholder("Last Name").fill("Patel")
                page.get_by_placeholder("National ID").fill("E2E-SELF-901")
                page.get_by_role("button", name="Activate My Donor Profile").click()
                page.get_by_text("Donation Eligibility").wait_for(timeout=10000)
                page.get_by_role("button", name="Appointments & Camps").click()
                page.get_by_role("button", name="Submit Appointment Request").click()
                try:
                    page.get_by_text("REQUESTED").first.wait_for(timeout=15000)
                except Exception as exc:
                    alerts = page.locator('[role="alert"]').all_inner_texts()
                    raise AssertionError(f"Appointment REQUESTED not shown. Alerts: {alerts}. Orig: {exc}")
                page.get_by_role("button", name="Cancel").first.click()
                page.get_by_text("CANCELLED").first.wait_for(timeout=15000)
                return "Donor registered, activated profile, booked & cancelled appointment via /donor-portal"

            # 5. Role-based navigation & 403 guard across roles
            def j5():
                # Donor already logged in: must NOT see Admin Console / Blood Inventory, and /admin shows 403
                nav_text_donor = page.locator("aside nav").inner_text()
                assert "Donor Portal" in nav_text_donor
                assert "Admin Console" not in nav_text_donor
                assert "Blood Inventory" not in nav_text_donor
                page.goto(f"{base_url}/admin", wait_until="networkidle")
                page.get_by_text("403 Forbidden").wait_for(timeout=10000)

                # Hospital staff navigation
                login_ui(page, base_url, "e2e_hosp", "E2EStrongPassword@1!")
                nav_text_hosp = page.locator("aside nav").inner_text()
                assert "Blood Inventory" in nav_text_hosp and "Blood Requests" in nav_text_hosp
                assert "Inter-Bank Sharing" not in nav_text_hosp and "Admin Console" not in nav_text_hosp

                # Bank staff navigation
                login_ui(page, base_url, "e2e_staff_a", "E2EStrongPassword@1!")
                nav_text_staff = page.locator("aside nav").inner_text()
                assert "Inter-Bank Sharing" in nav_text_staff and "Transfer Tracking" in nav_text_staff
                assert "Admin Console" not in nav_text_staff
                return "Verified Sidebar RBAC links and /admin 403 guard across DONOR, HOSPITAL_STAFF, and BANK_STAFF"

            # 6. Blood inventory (BANK_STAFF catalog + discard reload, HOSPITAL_STAFF aggregate view)
            def j6():
                # Already logged in as e2e_staff_a
                page.goto(f"{base_url}/inventory", wait_until="networkidle")
                page.get_by_text("E2E-AVAIL-A1").wait_for(timeout=10000)
                page.get_by_role("button", name="Catalog New Unit").click()
                page.get_by_placeholder("ISBT-2026-0001").fill("E2E-QUAR-99")
                page.locator('form button[type="submit"]').click()
                page.get_by_text("E2E-QUAR-99").wait_for(timeout=10000)

                # Exercise discard action (regression check for Sprint 1 loadData -> loadInventory fix)
                page.once("dialog", lambda d: d.accept("E2E bag leak"))
                row = page.locator("tr", has_text="E2E-DISCARD-A3")
                row.get_by_role("button", name="Discard").click()
                page.get_by_text("Unit E2E-DISCARD-A3 discarded and logged.").wait_for(timeout=10000)

                # Hospital staff sees read-only aggregate view without 403
                login_ui(page, base_url, "e2e_hosp", "E2EStrongPassword@1!")
                page.goto(f"{base_url}/inventory", wait_until="networkidle")
                page.get_by_text("Read-only hospital stock view").wait_for(timeout=10000)
                page.get_by_text("E2E Apex Center").first.wait_for(timeout=10000)
                assert page.get_by_role("button", name="Catalog New Unit").count() == 0
                return "BANK_STAFF cataloged E2E-QUAR-99 & discarded E2E-DISCARD-A3 cleanly; HOSPITAL_STAFF rendered read-only aggregates without 403"

            # 7. Blood requests full lifecycle + no Allocate button on REJECTED/COMPLETED
            def j7():
                # Already logged in as e2e_hosp
                page.goto(f"{base_url}/requests", wait_until="networkidle")
                page.get_by_role("button", name="Create Blood Request").click()
                page.get_by_placeholder("Auto-generated if empty").fill("REQ-E2E-001")
                page.get_by_placeholder("PT-ER-901").fill("PT-E2E-77")
                page.locator("form select").nth(3).select_option("O_POSITIVE")
                page.get_by_role("button", name="Submit Requisition").click()
                page.get_by_text("REQ-E2E-001").wait_for(timeout=10000)

                login_ui(page, base_url, "e2e_staff_a", "E2EStrongPassword@1!")
                page.goto(f"{base_url}/requests", wait_until="networkidle")
                rej_card = page.locator("div.bg-white", has_text="REQ-E2E-REJ").first
                assert rej_card.get_by_role("button", name="Allocate Unit").count() == 0, "REJECTED request must not show Allocate Unit"

                req_card = page.locator("div.bg-white", has_text="REQ-E2E-001").first
                req_card.get_by_role("button", name="Approve").click()
                page.get_by_text("APPROVED").first.wait_for(timeout=10000)
                req_card.get_by_role("button", name="Allocate Unit").click()
                page.locator("form select").first.select_option(label="E2E-AVAIL-A1 — O+ Packed Red Blood Cells (PRBC)")
                page.locator('form button[type="submit"]').click()
                req_card.get_by_role("button", name="Dispatch").wait_for(timeout=10000)
                req_card.get_by_role("button", name="Dispatch").click()
                page.get_by_text("IN_TRANSIT").first.wait_for(timeout=10000)

                login_ui(page, base_url, "e2e_hosp", "E2EStrongPassword@1!")
                page.goto(f"{base_url}/requests", wait_until="networkidle")
                page.locator("div.bg-white", has_text="REQ-E2E-001").first.get_by_role("button", name="Confirm Delivery").click()
                page.get_by_text("COMPLETED").first.wait_for(timeout=10000)
                return "REQ-E2E-001 completed full lifecycle; REQ-E2E-REJ correctly hid Allocate Unit"

            # 8. Inter-bank blood transfers & unchecked TTI crossmatch safety acknowledgement
            def j8():
                tnum = ctx["transfer_number"]
                login_ui(page, base_url, "e2e_staff_a", "E2EStrongPassword@1!")
                page.goto(f"{base_url}/sharing", wait_until="networkidle")
                page.get_by_text("Inter-Bank Blood Sharing").first.wait_for(timeout=10000)
                page.goto(f"{base_url}/transfers", wait_until="networkidle")
                card = page.locator("div.bg-white", has_text=tnum).first
                card.wait_for(timeout=10000)
                card.get_by_role("button", name="Approve & Reserve").click()
                checkbox = page.locator('form input[type="checkbox"]')
                submit_btn = page.get_by_role("button", name="Authorize & Reserve")
                assert not checkbox.is_checked(), "Crossmatch safety checkbox MUST start unchecked"
                assert submit_btn.is_disabled(), "Authorize & Reserve MUST be disabled until checkbox is checked"
                checkbox.check()
                assert submit_btn.is_enabled()
                submit_btn.click()
                card.get_by_text("Supplier Approved & Reserved").first.wait_for(timeout=10000)
                # Confirm Package Units is NOT shown before REQUESTER_CONFIRMED
                assert card.get_by_role("button", name="Package Units").count() == 0, "Package Units must be hidden before REQUESTER_CONFIRMED"

                # Requester confirms
                login_ui(page, base_url, "e2e_staff_b", "E2EStrongPassword@1!")
                page.goto(f"{base_url}/transfers", wait_until="networkidle")
                card_b = page.locator("div.bg-white", has_text=tnum).first
                card_b.get_by_role("button", name="Confirm Terms").click()
                page.get_by_role("button", name="Confirm Transfer Terms").click()
                card_b.get_by_text("Requester Confirmed").first.wait_for(timeout=10000)

                # Supplier packages (Dispatch must be hidden before PACKAGED!)
                login_ui(page, base_url, "e2e_staff_a", "E2EStrongPassword@1!")
                page.goto(f"{base_url}/transfers", wait_until="networkidle")
                card_a2 = page.locator("div.bg-white", has_text=tnum).first
                assert card_a2.get_by_role("button", name="Dispatch Shipment").count() == 0, "Dispatch Shipment must be hidden before PACKAGED"
                card_a2.get_by_role("button", name="Package Units").click()
                card_a2.get_by_text("Packaged in Cold-Chain Container").first.wait_for(timeout=10000)
                card_a2.get_by_role("button", name="Dispatch Shipment").click()
                page.get_by_placeholder("COOLBOX-01").fill("COOLBOX-E2E-1")
                page.get_by_placeholder("MedEx Rapid").fill("E2E MedCourier")
                page.get_by_placeholder("Enter measured °C").fill("4.2")
                page.locator('form button[type="submit"]').click()
                card_a2.get_by_text("In Transit").first.wait_for(timeout=10000)

                # Log cold-chain telemetry while IN_TRANSIT
                card_a2.get_by_role("button", name="Log Telemetry").click()
                page.get_by_placeholder("Enter measured °C").fill("4.4")
                page.get_by_role("button", name="Record Reading").click()
                page.get_by_text("Telemetry reading").first.wait_for(timeout=10000)

                # Requester verifies arrival
                login_ui(page, base_url, "e2e_staff_b", "E2EStrongPassword@1!")
                page.goto(f"{base_url}/transfers", wait_until="networkidle")
                card_b2 = page.locator("div.bg-white", has_text=tnum).first
                card_b2.get_by_role("button", name="Verify Arrival").click()
                page.get_by_placeholder("Enter measured °C").fill("4.5")
                page.get_by_placeholder("Seal integrity, visual hemolysis check, logger verification...").fill("Seal intact, temp 4.5C")
                page.get_by_role("button", name="Verify Arrival & Complete").click()
                card_b2.get_by_text("Delivered & Verified").first.wait_for(timeout=10000)
                return f"Full transfer handshake completed for {tnum}; unchecked crossmatch guard and strict Package/Dispatch sequencing verified"

            # 9. Storage temperature excursion & alert visibility
            def j9():
                login_ui(page, base_url, "e2e_staff_a", "E2EStrongPassword@1!")
                page.goto(f"{base_url}/storage", wait_until="networkidle")
                page.get_by_text("E2E Cooler A1", exact=True).first.wait_for(timeout=10000)
                page.get_by_placeholder("Temperature °C").fill("12.5")
                page.get_by_placeholder("Notes").fill("E2E Door sensor test")
                page.get_by_role("button", name="Log Temperature").click()
                page.get_by_text("EXCURSION recorded").wait_for(timeout=10000)
                page.goto(f"{base_url}/notifications", wait_until="networkidle")
                page.get_by_text("Cold-Chain Excursion: E2E Cooler A1").first.wait_for(timeout=10000)
                return "Logged 12.5°C excursion on /storage and confirmed alert appeared on /notifications"

            # 10. Admin user management console & facility payload contract
            def j10():
                login_ui(page, base_url, "e2e_sysadmin", "E2EStrongPassword@1!")
                page.goto(f"{base_url}/admin", wait_until="networkidle")
                page.get_by_text("e2e_staff_a").wait_for(timeout=10000)
                staff_row = page.locator("tr", has_text="e2e_staff_a").first
                staff_row.get_by_role("button", name="Update Facility").click()
                page.get_by_text("Facility updated for e2e_staff_a.").wait_for(timeout=10000)
                page.get_by_role("button", name="Role Audit Trail").click()
                page.get_by_text("Previous").wait_for(timeout=10000)
                return "System admin loaded /admin, saved facility association (blood_bank_id/hospital_id), and opened Role Audit Trail"

            # 11. Operational reports & CSV export download
            def j11():
                page.goto(f"{base_url}/reports", wait_until="networkidle")
                page.get_by_text("Blood Inventory Report").wait_for(timeout=10000)
                with page.expect_download(timeout=10000) as dl_info:
                    page.get_by_role("button", name="Export CSV").click()
                dl = dl_info.value
                assert dl.suggested_filename.endswith(".csv"), f"Unexpected filename: {dl.suggested_filename}"
                return f"Previewed Blood Inventory Report and downloaded CSV ({dl.suggested_filename})"

            # 12. API failure handling (simulated 500 on DonorPortal eligibility & AdminManagement hospitals)
            def j12():
                page.route(
                    "**/api/v1/hospitals/**",
                    lambda route: route.fulfill(
                        status=500,
                        content_type="application/json",
                        body=json.dumps({"detail": "Simulated hospitals outage"}),
                    ),
                )
                page.goto(f"{base_url}/admin", wait_until="networkidle")
                page.get_by_text("Some admin data failed to load").wait_for(timeout=10000)
                page.unroute("**/api/v1/hospitals/**")

                login_ui(page, base_url, "e2e_donor_1", "DonorStrong@2026!")
                page.route(
                    "**/api/v1/donors/my-eligibility/**",
                    lambda route: route.fulfill(
                        status=500,
                        content_type="application/json",
                        body=json.dumps({"detail": "Simulated eligibility outage"}),
                    ),
                )
                page.goto(f"{base_url}/donor-portal", wait_until="networkidle")
                page.get_by_text("Some donor portal sections failed to load").wait_for(timeout=10000)
                page.get_by_text("Unavailable").first.wait_for(timeout=10000)
                page.unroute("**/api/v1/donors/my-eligibility/**")
                return "Simulated 500 API outages surfaced error banners on /admin and /donor-portal (rendered Unavailable instead of Deferred)"

            for name, fn in [
                ("1. Invalid Credentials Handling", j1),
                ("2. Login & Logout Flow", j2),
                ("3. Token Expiration Auto-Logout", j3),
                ("4. Donor Portal Registration & Appointments", j4),
                ("5. Role-Based Navigation & 403 Guard", j5),
                ("6. Blood Inventory (Staff Discard + Hospital Aggregate)", j6),
                ("7. Blood Requests Lifecycle & Status Allowlist", j7),
                ("8. Blood Transfers Handshake & TTI Safety Ack", j8),
                ("9. Storage Temperature Excursion & Alert", j9),
                ("10. Admin Management & Facility Contract", j10),
                ("11. Operational Reports & CSV Export", j11),
                ("12. API Failure Handling (Simulated 500)", j12),
            ]:
                run_journey(name, fn)

            browser.close()
    finally:
        if spa_server:
            if spa_started:
                spa_server.shutdown()
            spa_server.server_close()
        if api_server:
            if api_started:
                api_server.shutdown()
            api_server.server_close()
        teardown_databases(old_config, verbosity=0)

    passed = sum(1 for r in results if r["status"] == "PASS")
    summary = {
        "executed_at": datetime.now(timezone.utc).isoformat(),
        "browser": str(CHROME_PATH),
        "database_mode": "ISOLATED_TEST_POSTGRESQL_DB",
        "passed": passed,
        "total": len(results),
        "console_page_errors": console_errors,
        "journeys": results,
    }
    out_file = REPO_ROOT / "docs" / "e2e_playwright_results.json"
    out_file.write_text(json.dumps(summary, indent=2), encoding="utf-8")
    print(f"\nPLAYWRIGHT E2E SUMMARY: {passed}/{len(results)} PASS | PageErrors: {len(console_errors)}")
    print(f"Saved: {out_file}")
    sys.exit(0 if passed == len(results) else 1)


if __name__ == "__main__":
    main()
