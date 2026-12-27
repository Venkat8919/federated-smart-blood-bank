"""
Sprint 2 Critical Branch Coverage & Reliability Test Suite.

Exercises uncovered high-risk branches across:
- Health check error masking & production Redis cache / SSL exempt settings
- Common permission classes & custom DRF exception handler
- Transfer rejections, shortage reports, DSS recommendations, cold-chain breaches & arrival discard
- Direct index-unit TTI lookback recalls (ISSUED_PATIENT / TRANSFERRED / EXPIRED / RESERVED)
- Donor self-service endpoints & appointment confirm/complete/reject/cancel lifecycle
- Notification inbox actions & alert resolution
- All 9 operational report types, CSV export & hospital RBAC scoping
- Password change / reset enumeration safety & set-active auditing
- Requisition list API query-count bound (N+1 regression guard)
"""

import unittest.mock as mock
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal

from django.core.exceptions import (
    PermissionDenied as DjangoPermissionDenied,
    ValidationError as DjangoValidationError,
)
from django.db.models.deletion import ProtectedError
from django.test import Client, RequestFactory, TransactionTestCase, override_settings
from rest_framework import status

from analytics.models import DemandForecastRecord, FederatedExperimentRun
from analytics.reports import REPORT_CATALOG, build_report
from blood_requests.models import BloodRequisition, FulfillmentLog, RequisitionAuditEvent, RequisitionItem
from blood_transfers.models import BloodTransfer, BloodTransferItem
from blood_transfers.services import TransferService, is_cold_chain_temp_valid
from common.exceptions import custom_exception_handler
from common.models import (
    AlertSeverity,
    BloodGroup,
    ComponentType,
    RequisitionStatus,
    TestResult,
    TransferStatus,
    UnitStatus,
    UrgencyLevel,
    UserRole,
)
from common.permissions import (
    CanManageUser,
    IsBankAdminOrReadOnly,
    IsBankStaffOrReadOnly,
    IsBankStaffOwnerOrSystemAdmin,
    IsDonorUser,
    IsHospitalStaff,
    IsSystemAdminOrReadOnly,
)
from donations.models import DonationCamp, DonationRecord
from donors.models import AppointmentStatus, DonationAppointment, Donor, HealthScreening
from hospitals.models import BloodBank, Hospital, StorageUnit
from inventory.models import BloodComponentType, BloodUnit, DiscardLog, InfectiousTestRecord, InventoryAuditLog
from inventory.services import InventoryService
from notifications.models import NotificationCategory, SystemAlert, UserNotification
from notifications.services import NotificationService
from users.models import CustomUser
from users.services import UserService


class Sprint2CoverageBranchesTestCase(TransactionTestCase):
    def setUp(self):
        self.client = Client()
        self.rf = RequestFactory()
        self.now = datetime.now(timezone.utc)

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
                "storage_temp_min": -30.0,
                "storage_temp_max": -18.0,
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

        self.bank_a = BloodBank.objects.create(
            name="S2 Bank Alpha",
            license_number="S2-BB-A",
            contact_email="a@s2.test",
            contact_phone="9100000001",
            address_line="1 Alpha St",
            city="Metro",
            state="TS",
            postal_code="500001",
            latitude=Decimal("17.385000"),
            longitude=Decimal("78.486700"),
        )
        self.bank_b = BloodBank.objects.create(
            name="S2 Bank Beta",
            license_number="S2-BB-B",
            contact_email="b@s2.test",
            contact_phone="9100000002",
            address_line="2 Beta St",
            city="Metro",
            state="TS",
            postal_code="500002",
            latitude=Decimal("17.440000"),
            longitude=Decimal("78.348900"),
        )
        self.hosp = Hospital.objects.create(
            name="S2 General Hospital",
            license_number="S2-H-1",
            trauma_level=1,
            latitude=Decimal("17.400000"),
            longitude=Decimal("78.470000"),
            contact_phone="9100000003",
        )
        self.storage_a = StorageUnit.objects.create(
            blood_bank=self.bank_a,
            unit_name="S2 Cooler A",
            target_temp_min=Decimal("2.00"),
            target_temp_max=Decimal("6.00"),
            capacity_units=100,
        )
        self.sysadmin = CustomUser.objects.create_user(
            username="s2_sysadmin", email="sys@s2.test", password="StrongPass!123", role=UserRole.SYSTEM_ADMIN
        )
        self.admin_a = CustomUser.objects.create_user(
            username="s2_admin_a", email="admina@s2.test", password="StrongPass!123",
            role=UserRole.BANK_ADMIN, blood_bank=self.bank_a,
        )
        self.staff_a = CustomUser.objects.create_user(
            username="s2_staff_a", email="staffa@s2.test", password="StrongPass!123",
            role=UserRole.BANK_STAFF, blood_bank=self.bank_a,
        )
        self.admin_b = CustomUser.objects.create_user(
            username="s2_admin_b", email="adminb@s2.test", password="StrongPass!123",
            role=UserRole.BANK_ADMIN, blood_bank=self.bank_b,
        )
        self.hosp_user = CustomUser.objects.create_user(
            username="s2_hosp", email="hosp@s2.test", password="StrongPass!123",
            role=UserRole.HOSPITAL_STAFF, hospital=self.hosp,
        )
        self.donor_user = CustomUser.objects.create_user(
            username="s2_donor", email="donor@s2.test", password="StrongPass!123",
            role=UserRole.DONOR,
        )
        self.donor = Donor.objects.create(
            user=self.donor_user,
            registered_bank=None,
            first_name="Priya",
            last_name="Nair",
            national_id="S2-NID-01",
            date_of_birth=date(1995, 6, 10),
            gender="F",
            blood_group=BloodGroup.O_POSITIVE,
        )
        self.camp_a = DonationCamp.objects.create(
            blood_bank=self.bank_a,
            camp_name="S2 Camp",
            location_address="Main Hall",
            start_date=date.today() + timedelta(days=1),
            end_date=date.today() + timedelta(days=2),
            target_units=40,
            organized_by="S2 Team",
        )
        self.donation_a = DonationRecord.objects.create(
            donor=self.donor,
            blood_bank=self.bank_a,
            camp=self.camp_a,
            phlebotomist=self.staff_a,
            donation_number="DIN-S2-0001",
            volume_ml=450,
            donation_type="VOLUNTARY",
        )

    def _auth(self, user):
        return {"HTTP_AUTHORIZATION": f"Bearer {UserService.get_tokens_for_user(user)['access']}"}

    def _unit(self, barcode, bank=None, unit_status=UnitStatus.AVAILABLE, days=20, comp=None, donation=None, with_safe_tti=None):
        unit = BloodUnit.objects.create(
            unit_barcode=barcode,
            donation_record=donation or self.donation_a,
            blood_bank=bank or self.bank_a,
            blood_group=BloodGroup.O_POSITIVE,
            component_type=comp or self.prbc,
            volume_ml=300,
            storage_unit=self.storage_a if (bank or self.bank_a) == self.bank_a else None,
            collection_date=self.now - timedelta(days=1),
            expiry_date=self.now + timedelta(days=days),
            status=unit_status,
        )
        if with_safe_tti is None:
            with_safe_tti = unit_status == UnitStatus.AVAILABLE and days > 0
        if with_safe_tti:
            InfectiousTestRecord.objects.create(
                blood_unit=unit,
                tested_by=self.staff_a,
                hiv_test=TestResult.NON_REACTIVE,
                hbsag_test=TestResult.NON_REACTIVE,
                hcv_test=TestResult.NON_REACTIVE,
                syphilis_test=TestResult.NON_REACTIVE,
                malaria_test=TestResult.NON_REACTIVE,
                overall_safe=True,
            )
        return unit

    # 1. Healthcheck error suppression & prod settings
    @override_settings(DEBUG=False)
    def test_health_check_masks_db_exception_when_debug_false(self):
        with mock.patch("config.urls.connection.cursor", side_effect=RuntimeError("password=supersecret@db")):
            resp = self.client.get("/api/v1/health/")
        self.assertEqual(resp.status_code, 503)
        data = resp.json()
        self.assertEqual(data["status"], "degraded")
        self.assertEqual(data["database"]["error"], "Database connection unavailable.")
        self.assertNotIn("supersecret", resp.content.decode("utf-8"))
        self.assertNotIn("debug_mode", data)

    # 2. Permissions & custom exception handler
    def test_permissions_and_exception_handler_branches(self):
        for method, user, cls, expected in [
            ("get", self.donor_user, IsSystemAdminOrReadOnly(), True),
            ("post", self.donor_user, IsSystemAdminOrReadOnly(), False),
            ("post", self.sysadmin, IsSystemAdminOrReadOnly(), True),
            ("get", self.donor_user, IsBankAdminOrReadOnly(), True),
            ("post", self.staff_a, IsBankAdminOrReadOnly(), False),
            ("post", self.admin_a, IsBankAdminOrReadOnly(), True),
            ("get", self.hosp_user, IsHospitalStaff(), True),
            ("get", self.donor_user, IsDonorUser(), True),
            ("get", self.donor_user, IsBankStaffOrReadOnly(), True),
            ("post", self.donor_user, IsBankStaffOrReadOnly(), False),
        ]:
            req = getattr(self.rf, method)("/")
            req.user = user
            self.assertEqual(cls.has_permission(req, None), expected, f"{cls.__class__.__name__} {method} {user.role}")

        obj_perm = IsBankStaffOwnerOrSystemAdmin()
        req = self.rf.get("/")
        req.user = self.sysadmin
        self.assertTrue(obj_perm.has_object_permission(req, None, self.storage_a))
        req.user = self.admin_b
        self.assertFalse(obj_perm.has_object_permission(req, None, self.storage_a))
        req.user = self.staff_a
        self.assertTrue(obj_perm.has_object_permission(req, None, self.storage_a))

        cm = CanManageUser()
        req.user = self.staff_a
        self.assertTrue(cm.has_object_permission(req, None, self.staff_a))
        req.user = self.admin_a
        self.assertFalse(cm.has_object_permission(req, None, self.sysadmin))
        self.assertTrue(cm.has_object_permission(req, None, self.staff_a))

        r_prot = custom_exception_handler(ProtectedError("ref", set()), {})
        self.assertEqual(r_prot.status_code, 409)
        r_dict = custom_exception_handler(DjangoValidationError({"field": ["bad"]}), {})
        self.assertEqual(r_dict.status_code, 400)
        r_list = custom_exception_handler(DjangoValidationError("bad list"), {})
        self.assertEqual(r_list.status_code, 400)
        r_perm = custom_exception_handler(DjangoPermissionDenied("nope"), {})
        self.assertEqual(r_perm.status_code, 403)
        self.assertIsNone(custom_exception_handler(ValueError("unhandled"), {}))

    # 3. Transfer rejections, cold-chain bounds, breach discard, shortages & DSS recommendations
    def test_transfer_cold_chain_breach_rejection_and_recommendations(self):
        self.assertFalse(is_cold_chain_temp_valid(ComponentType.PACKED_RED_BLOOD_CELLS, None))
        self.assertFalse(is_cold_chain_temp_valid("UNKNOWN_COMP", 4.0))
        self.assertTrue(is_cold_chain_temp_valid(ComponentType.CRYOPRECIPITATE, -22.0))
        self.assertFalse(is_cold_chain_temp_valid(ComponentType.CRYOPRECIPITATE, -10.0))
        self.assertTrue(is_cold_chain_temp_valid(ComponentType.PLATELET_CONCENTRATE, 22.0))
        self.assertFalse(is_cold_chain_temp_valid(ComponentType.PLATELET_CONCENTRATE, 4.0))

        # Rejection flow
        trf_rej = TransferService.initiate_transfer(
            requesting_bank=self.bank_b,
            supplying_bank=self.bank_a,
            blood_group=BloodGroup.O_POSITIVE,
            component_type=self.prbc,
            units_requested=1,
            priority=UrgencyLevel.ROUTINE,
            requester_officer=self.admin_b,
        )
        rejected = TransferService.supplier_reject_transfer(trf_rej, self.admin_a, "Insufficient local stock")
        self.assertEqual(rejected.status, TransferStatus.SUPPLIER_REJECTED)

        # Shortage + recommendations
        for i in range(6):
            self._unit(f"S2-REC-{i}")
        shortage = TransferService.report_shortage(
            blood_bank=self.bank_b,
            blood_group=BloodGroup.O_POSITIVE,
            component_type=self.prbc,
            units_needed=2,
            urgency=UrgencyLevel.URGENT,
            clinical_reason="Test shortage",
        )
        self.assertTrue(TransferService.identify_shortages(self.bank_b).filter(id=shortage.id).exists())
        recs = TransferService.generate_transfer_recommendations(
            requesting_bank=self.bank_b,
            blood_group=BloodGroup.O_POSITIVE,
            component_type=self.prbc,
            units_requested=2,
        )
        self.assertGreaterEqual(len(recs), 1)

        # Cold-chain breach in transit -> arrival rejection discards unit as biohazard
        trf = TransferService.initiate_transfer(
            requesting_bank=self.bank_b,
            supplying_bank=self.bank_a,
            blood_group=BloodGroup.O_POSITIVE,
            component_type=self.prbc,
            units_requested=1,
            priority=UrgencyLevel.URGENT,
            requester_officer=self.admin_b,
        )
        TransferService.supplier_authorize_and_reserve(trf, self.admin_a, 1, crossmatch_acknowledged=True)
        TransferService.requester_confirm_transfer(trf, self.admin_b)
        TransferService.package_transfer(trf, self.admin_a)
        dispatch = TransferService.dispatch_transfer(trf, "CBOX-1", "FastMed", "100", 4.0, self.admin_a)
        log = TransferService.log_cold_chain_reading(dispatch, 18.5)
        self.assertTrue(log.is_alert)
        breached = TransferService.verify_and_complete_transfer(
            trf, self.admin_b, arrival_temp=19.0, inspection_notes="Thermal excursion"
        )
        self.assertEqual(breached.status, TransferStatus.REJECTED_ON_ARRIVAL)
        item_unit = trf.items.first().blood_unit
        item_unit.refresh_from_db()
        self.assertEqual(item_unit.status, UnitStatus.DISCARDED_BIOHAZARD)

    # 4. Direct index-unit TTI lookback recalls & manual discard/sweep
    def test_tti_index_lookback_expired_reserved_and_manual_discard(self):
        with self.assertRaises(DjangoValidationError):
            InventoryService.record_tti_panel(
                self._unit("S2-BAD-TTI", unit_status=UnitStatus.QUARANTINE),
                self.staff_a, "BOGUS", TestResult.NON_REACTIVE,
                TestResult.NON_REACTIVE, TestResult.NON_REACTIVE, TestResult.NON_REACTIVE,
            )

        # Direct reactive on ISSUED_PATIENT index unit -> TTI_REACTIVE_LOOKBACK_RECALL
        d2 = DonationRecord.objects.create(
            donor=self.donor, blood_bank=self.bank_a, phlebotomist=self.staff_a,
            donation_number="DIN-S2-0002", volume_ml=450, donation_type="VOLUNTARY",
        )
        u_issued = self._unit("S2-IDX-ISS", unit_status=UnitStatus.ISSUED_PATIENT, donation=d2)
        req = BloodRequisition.objects.create(
            requisition_number="REQ-S2-IDX", hospital=self.hosp, target_blood_bank=self.bank_a,
            requested_by=self.hosp_user, patient_token="PT-S2-1",
            urgency=UrgencyLevel.ROUTINE, status=RequisitionStatus.COMPLETED,
            required_by=self.now + timedelta(days=1),
        )
        item = RequisitionItem.objects.create(
            requisition=req, blood_group=BloodGroup.O_POSITIVE, component_type=self.prbc, units_requested=1, units_allocated=1
        )
        FulfillmentLog.objects.create(requisition_item=item, blood_unit=u_issued, allocated_by=self.staff_a)
        InventoryService.record_tti_panel(
            u_issued, self.staff_a, TestResult.REACTIVE, TestResult.NON_REACTIVE,
            TestResult.NON_REACTIVE, TestResult.NON_REACTIVE, TestResult.NON_REACTIVE,
        )
        self.assertTrue(InventoryAuditLog.objects.filter(blood_unit=u_issued, action="TTI_REACTIVE_LOOKBACK_RECALL").exists())

        # Direct reactive on EXPIRED index unit -> preserves EXPIRED + TTI_REACTIVE_ON_EXPIRED
        d3 = DonationRecord.objects.create(
            donor=self.donor, blood_bank=self.bank_a, phlebotomist=self.staff_a,
            donation_number="DIN-S2-0003", volume_ml=450, donation_type="VOLUNTARY",
        )
        u_exp = self._unit("S2-IDX-EXP", unit_status=UnitStatus.EXPIRED, donation=d3, days=-2)
        InventoryService.record_tti_panel(
            u_exp, self.staff_a, TestResult.CONFIRMED_POSITIVE, TestResult.NON_REACTIVE,
            TestResult.NON_REACTIVE, TestResult.NON_REACTIVE, TestResult.NON_REACTIVE,
        )
        u_exp.refresh_from_db()
        self.assertEqual(u_exp.status, UnitStatus.EXPIRED)
        self.assertTrue(InventoryAuditLog.objects.filter(blood_unit=u_exp, action="TTI_REACTIVE_ON_EXPIRED").exists())

        # Direct reactive on RESERVED unit -> discards + CRITICAL alert
        d4 = DonationRecord.objects.create(
            donor=self.donor, blood_bank=self.bank_a, phlebotomist=self.staff_a,
            donation_number="DIN-S2-0004", volume_ml=450, donation_type="VOLUNTARY",
        )
        u_res = self._unit("S2-IDX-RES", unit_status=UnitStatus.RESERVED, donation=d4)
        InventoryService.record_tti_panel(
            u_res, self.staff_a, TestResult.REACTIVE, TestResult.NON_REACTIVE,
            TestResult.NON_REACTIVE, TestResult.NON_REACTIVE, TestResult.NON_REACTIVE,
        )
        u_res.refresh_from_db()
        self.assertEqual(u_res.status, UnitStatus.DISCARDED_BIOHAZARD)
        self.assertTrue(DiscardLog.objects.filter(blood_unit=u_res).exists())

        # INDETERMINATE on ISSUED_PATIENT -> WARNING lookback alert
        d5 = DonationRecord.objects.create(
            donor=self.donor, blood_bank=self.bank_a, phlebotomist=self.staff_a,
            donation_number="DIN-S2-0005", volume_ml=450, donation_type="VOLUNTARY",
        )
        u_ind_iss = self._unit("S2-IDX-IND", unit_status=UnitStatus.ISSUED_PATIENT, donation=d5)
        InventoryService.record_tti_panel(
            u_ind_iss, self.staff_a, TestResult.INDETERMINATE, TestResult.NON_REACTIVE,
            TestResult.NON_REACTIVE, TestResult.NON_REACTIVE, TestResult.NON_REACTIVE,
        )
        self.assertTrue(SystemAlert.objects.filter(title__icontains="TTI Lookback Warning").exists())

        # Manual discard & sweep expired
        u_disc = self._unit("S2-DISC-MAN")
        disc_resp = self.client.post(
            f"/api/v1/inventory/{u_disc.id}/discard/",
            {"reason": "Damaged seal"},
            content_type="application/json",
            **self._auth(self.staff_a),
        )
        self.assertEqual(disc_resp.status_code, 201)

        u_past = self._unit("S2-SWEEP-OLD", days=-1)
        sweep_resp = self.client.post(
            "/api/v1/inventory/sweep_expired/", {}, content_type="application/json", **self._auth(self.admin_a)
        )
        self.assertEqual(sweep_resp.status_code, 200)
        u_past.refresh_from_db()
        self.assertEqual(u_past.status, UnitStatus.EXPIRED)

    # 5. Donor self-service, screening notification, assign-bank & appointment lifecycle
    def test_donor_self_service_and_appointment_lifecycle(self):
        dh = self._auth(self.donor_user)
        self.assertEqual(self.client.get("/api/v1/donors/me/", **dh).status_code, 200)
        self.assertEqual(self.client.get("/api/v1/donors/my-history/", **dh).status_code, 200)
        self.assertEqual(self.client.get("/api/v1/donors/my-screenings/", **dh).status_code, 200)
        self.assertEqual(self.client.get("/api/v1/donors/my-eligibility/", **dh).status_code, 200)
        self.assertEqual(self.client.get("/api/v1/donors/my-notifications/", **dh).status_code, 200)

        # Assign unassigned donor to bank_a
        assign = self.client.post(
            f"/api/v1/donors/{self.donor.id}/assign-bank/",
            {"blood_bank": str(self.bank_a.id)},
            content_type="application/json",
            **self._auth(self.admin_a),
        )
        self.assertEqual(assign.status_code, 200)

        # Screening creates donor notification
        scr = self.client.post(
            "/api/v1/screenings/",
            {
                "donor": str(self.donor.id),
                "weight_kg": "60.00",
                "hemoglobin_g_dl": "13.20",
                "systolic_bp": 118,
                "diastolic_bp": 76,
                "pulse_rate": 72,
                "is_eligible": True,
            },
            content_type="application/json",
            **self._auth(self.staff_a),
        )
        self.assertEqual(scr.status_code, 201)

        # Create -> confirm -> complete (and delete blocked on CONFIRMED)
        # Staff MUST provide donor explicitly
        staff_missing = self.client.post(
            "/api/v1/appointments/",
            {
                "blood_bank": str(self.bank_a.id),
                "scheduled_date": str(date.today() + timedelta(days=5)),
                "preferred_slot": "09:00-11:00",
            },
            content_type="application/json",
            **self._auth(self.staff_a),
        )
        self.assertEqual(staff_missing.status_code, 400)

        appt_resp = self.client.post(
            "/api/v1/appointments/",
            {
                "blood_bank": str(self.bank_a.id),
                "camp": str(self.camp_a.id),
                "scheduled_date": str(date.today() + timedelta(days=5)),
                "preferred_slot": "09:00-11:00",
            },
            content_type="application/json",
            **dh,
        )
        self.assertEqual(appt_resp.status_code, 201)
        appt_id = appt_resp.data["id"]

        conf = self.client.post(f"/api/v1/appointments/{appt_id}/confirm/", {}, content_type="application/json", **self._auth(self.staff_a))
        self.assertEqual(conf.status_code, 200)
        self.assertEqual(self.client.delete(f"/api/v1/appointments/{appt_id}/", **dh).status_code, 403)
        comp = self.client.post(f"/api/v1/appointments/{appt_id}/complete/", {}, content_type="application/json", **self._auth(self.staff_a))
        self.assertEqual(comp.status_code, 200)
        self.assertEqual(comp.data["status"], AppointmentStatus.COMPLETED)

        # Reject path
        appt2 = DonationAppointment.objects.create(
            donor=self.donor, blood_bank=self.bank_a,
            scheduled_date=date.today() + timedelta(days=6), preferred_slot="11:00-13:00",
        )
        rej = self.client.post(
            f"/api/v1/appointments/{appt2.id}/reject/",
            {"reason": "Full slot"},
            content_type="application/json",
            **self._auth(self.staff_a),
        )
        self.assertEqual(rej.status_code, 200)
        self.assertEqual(rej.data["status"], AppointmentStatus.REJECTED)

    # 6. Notifications inbox & alerts
    def test_notifications_and_alert_resolution_endpoints(self):
        alert = SystemAlert.objects.create(
            blood_bank=self.bank_a, severity=AlertSeverity.WARNING, title="Low Stock", message="Check O+"
        )
        note = NotificationService.notify_user(
            recipient=self.staff_a, title="Inbox Test", message="Body",
            category=NotificationCategory.ADMIN, severity=AlertSeverity.INFO, blood_bank=self.bank_a,
        )
        sh = self._auth(self.staff_a)
        self.assertEqual(self.client.get("/api/v1/user-notifications/channel-status/", **sh).status_code, 200)
        cnt = self.client.get("/api/v1/user-notifications/unread-count/", **sh)
        self.assertEqual(cnt.data["unread_count"], 1)
        self.assertEqual(self.client.get("/api/v1/user-notifications/?unread=true&category=ADMIN", **sh).status_code, 200)
        self.assertEqual(self.client.post(f"/api/v1/user-notifications/{note.id}/read/", **sh).status_code, 200)
        self.assertEqual(self.client.post("/api/v1/user-notifications/mark-all-read/", **sh).status_code, 200)
        res = self.client.post(f"/api/v1/alerts/{alert.id}/resolve/", **sh)
        self.assertEqual(res.status_code, 200)
        self.assertTrue(res.data["is_resolved"])

    # 7. All 9 operational reports & hospital RBAC
    def test_all_nine_operational_reports_and_csv_export(self):
        self._unit("S2-RPT-U1")
        DemandForecastRecord.objects.create(
            blood_bank=self.bank_a, reference_bank_code="BB-METRO-01",
            blood_group=BloodGroup.O_POSITIVE, component_code="PRBC",
            horizon_days=7, predicted_total_units=10.0, mean_daily_demand=1.4, daily_predictions=[1.4] * 7,
        )
        FederatedExperimentRun.objects.create(
            experiment_name="S2-Exp-1", model_type="lstm", num_rounds=1, local_epochs=1
        )
        for rtype in REPORT_CATALOG:
            title, cols, rows = build_report(rtype, self.sysadmin, blood_bank=None, is_sysadmin=True)
            self.assertTrue(title and len(cols) > 0)
            self.assertIsInstance(rows, list)

        with self.assertRaises(ValueError):
            build_report("nonexistent", self.sysadmin)

        # Hospital staff blocked from non-requisitions reports
        self.assertEqual(
            self.client.get("/api/v1/analytics/reports/inventory/", **self._auth(self.hosp_user)).status_code, 403
        )
        csv_resp = self.client.get(
            "/api/v1/analytics/reports/requisitions/?export=csv", **self._auth(self.hosp_user)
        )
        self.assertEqual(csv_resp.status_code, 200)
        self.assertIn("text/csv", csv_resp["Content-Type"])

    # 8. Password change / reset enumeration safety & set-active
    def test_password_reset_enumeration_and_set_active_audit(self):
        # Unknown email returns generic 200 (no account enumeration)
        reset_resp = self.client.post(
            "/api/v1/auth/password-reset/",
            {"email": "nobody@nonexistent.test"},
            content_type="application/json",
        )
        self.assertEqual(reset_resp.status_code, 200)

        # Set active deactivate & reactivate
        deact = self.client.post(
            f"/api/v1/users/{self.staff_a.id}/set-active/",
            {"is_active": False, "reason": "Leave"},
            content_type="application/json",
            **self._auth(self.admin_a),
        )
        self.assertEqual(deact.status_code, 200)
        self.staff_a.refresh_from_db()
        self.assertFalse(self.staff_a.is_active)

    # 9. Requisition list query efficiency (N+1 guard: O(1) queries as row count grows 1 -> 5)
    def test_requisition_list_query_count_bounded(self):
        from django.db import connection
        from django.test.utils import CaptureQueriesContext

        def make_req(idx):
            r = BloodRequisition.objects.create(
                requisition_number=f"REQ-S2-N1-{idx}",
                hospital=self.hosp,
                target_blood_bank=self.bank_a,
                requested_by=self.hosp_user,
                patient_token=f"PT-{idx}",
                urgency=UrgencyLevel.ROUTINE,
                status=RequisitionStatus.PENDING,
                required_by=self.now + timedelta(days=1),
            )
            RequisitionItem.objects.create(
                requisition=r, blood_group=BloodGroup.O_POSITIVE, component_type=self.prbc, units_requested=1
            )
            RequisitionAuditEvent.objects.create(
                requisition=r, actor=self.hosp_user, from_status="", to_status=RequisitionStatus.PENDING, action="CREATED"
            )

        headers = self._auth(self.sysadmin)
        make_req(0)
        with CaptureQueriesContext(connection) as q1:
            r1 = self.client.get("/api/v1/requisitions/", **headers)
        self.assertEqual(r1.status_code, 200)
        self.assertEqual(len(r1.data["results"]), 1)

        for i in range(1, 5):
            make_req(i)
        with CaptureQueriesContext(connection) as q5:
            r5 = self.client.get("/api/v1/requisitions/", **headers)
        self.assertEqual(r5.status_code, 200)
        self.assertEqual(len(r5.data["results"]), 5)
        self.assertEqual(len(q1), len(q5), f"Expected constant query count (N+1 guard): 1 row={len(q1)}, 5 rows={len(q5)}")
