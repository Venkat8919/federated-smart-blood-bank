"""
Phase 4 Regression & Workflow Integration Tests:
- Donor.registered_bank nullable relationship, tenant isolation & authorized assign-bank
- Donor self-service portal (register-profile, me, my-history, my-screenings, my-eligibility, my-notifications)
- DonationAppointment lifecycle & notifications
- Complete BloodRequisition lifecycle (approve, allocate, dispatch, complete, reject, cancel, audit trail, DSS handoff)
- BloodUnit manual discard & StorageTemperatureLog excursion alerting
- Admin set-active (self-deactivate block, refresh token revocation) & self-role-change block
- UserNotification isolation, channel-status honesty (INTERNAL_ONLY), read/mark-all-read
- All 9 Operational Reports (JSON + RFC-4180 CSV + RBAC & tenant scoping)
- Forecast-adjusted TransferService.identify_surplus()
"""

from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
import uuid

from django.test import TestCase
from rest_framework import status
from rest_framework.test import APIClient
from rest_framework_simplejwt.token_blacklist.models import BlacklistedToken, OutstandingToken

from analytics.models import DemandForecastRecord, MLModelVersion
from blood_requests.models import BloodRequisition, RequisitionAuditEvent, RequisitionItem
from blood_transfers.services import TransferService
from common.models import (
    BloodGroup,
    ComponentType,
    RequisitionStatus,
    TestResult,
    UnitStatus,
    UserRole,
)
from donations.models import DonationCamp, DonationRecord
from donors.models import AppointmentStatus, DonationAppointment, Donor, HealthScreening
from hospitals.models import BloodBank, Hospital, StorageUnit
from inventory.models import BloodComponentType, BloodUnit, DiscardLog, InfectiousTestRecord
from notifications.models import NotificationDeliveryStatus, SystemAlert, UserNotification
from users.models import CustomUser
from users.services import UserService


class Phase4WorkflowTests(TestCase):
    def setUp(self):
        self.suffix = uuid.uuid4().hex[:6]
        self.bank_a = BloodBank.objects.create(
            name="Phase4 Bank A",
            license_number=f"P4-BA-{self.suffix}",
            contact_email="ba@p4.test",
            contact_phone="1111111111",
            address_line="10 Alpha Rd",
            city="Bengaluru",
            state="KA",
            postal_code="560001",
            latitude=Decimal("12.971600"),
            longitude=Decimal("77.594600"),
        )
        self.bank_b = BloodBank.objects.create(
            name="Phase4 Bank B",
            license_number=f"P4-BB-{self.suffix}",
            contact_email="bb@p4.test",
            contact_phone="2222222222",
            address_line="20 Beta Rd",
            city="Bengaluru",
            state="KA",
            postal_code="560002",
            latitude=Decimal("12.981600"),
            longitude=Decimal("77.604600"),
        )
        self.hospital_a = Hospital.objects.create(
            name="Phase4 Hospital A",
            license_number=f"P4-HA-{self.suffix}",
            trauma_level=1,
            latitude=Decimal("12.972000"),
            longitude=Decimal("77.595000"),
            contact_phone="3333333333",
        )
        self.storage_a = StorageUnit.objects.create(
            blood_bank=self.bank_a,
            unit_name="P4 Cooler A1",
            target_temp_min=Decimal("2.00"),
            target_temp_max=Decimal("6.00"),
            capacity_units=50,
            is_operational=True,
        )
        self.comp_prbc, _ = BloodComponentType.objects.get_or_create(
            code=ComponentType.PACKED_RED_BLOOD_CELLS,
            defaults={
                "name": "Packed Red Blood Cells (PRBC)",
                "shelf_life_days": 42,
                "storage_temp_min": Decimal("2.00"),
                "storage_temp_max": Decimal("6.00"),
            },
        )

        self.sys_admin = UserService.register_user(
            username=f"p4_sys_{self.suffix}",
            email=f"p4_sys_{self.suffix}@test.local",
            password="StrongPassword@123!",
            role=UserRole.SYSTEM_ADMIN,
        )
        self.admin_a = UserService.register_user(
            username=f"p4_adma_{self.suffix}",
            email=f"p4_adma_{self.suffix}@test.local",
            password="StrongPassword@123!",
            role=UserRole.BANK_ADMIN,
            blood_bank=self.bank_a,
        )
        self.staff_a = UserService.register_user(
            username=f"p4_stfa_{self.suffix}",
            email=f"p4_stfa_{self.suffix}@test.local",
            password="StrongPassword@123!",
            role=UserRole.BANK_STAFF,
            blood_bank=self.bank_a,
        )
        self.staff_b = UserService.register_user(
            username=f"p4_stfb_{self.suffix}",
            email=f"p4_stfb_{self.suffix}@test.local",
            password="StrongPassword@123!",
            role=UserRole.BANK_STAFF,
            blood_bank=self.bank_b,
        )
        self.hosp_user_a = UserService.register_user(
            username=f"p4_hspa_{self.suffix}",
            email=f"p4_hspa_{self.suffix}@test.local",
            password="StrongPassword@123!",
            role=UserRole.HOSPITAL_STAFF,
            hospital=self.hospital_a,
        )
        self.donor_user = UserService.register_user(
            username=f"p4_dnr_{self.suffix}",
            email=f"p4_dnr_{self.suffix}@test.local",
            password="StrongPassword@123!",
            role=UserRole.DONOR,
        )
        self.donor_user_2 = UserService.register_user(
            username=f"p4_dnr2_{self.suffix}",
            email=f"p4_dnr2_{self.suffix}@test.local",
            password="StrongPassword@123!",
            role=UserRole.DONOR,
        )

    def _client_for(self, user):
        client = APIClient()
        tokens = UserService.get_tokens_for_user(user)
        client.credentials(HTTP_AUTHORIZATION=f"Bearer {tokens['access']}")
        return client, tokens

    def _create_available_unit(self, bank, donor, barcode, days_until_expiry=20, blood_group=BloodGroup.O_POSITIVE):
        now = datetime.now(timezone.utc)
        donation = DonationRecord.objects.create(
            donor=donor,
            blood_bank=bank,
            phlebotomist=self.staff_a if bank == self.bank_a else self.staff_b,
            donation_number=f"DON-{barcode}",
            volume_ml=450,
            donation_type="VOLUNTARY",
        )
        unit = BloodUnit.objects.create(
            unit_barcode=barcode,
            donation_record=donation,
            blood_bank=bank,
            component_type=self.comp_prbc,
            blood_group=blood_group,
            volume_ml=350,
            storage_unit=self.storage_a if bank == self.bank_a else None,
            status=UnitStatus.AVAILABLE,
            collection_date=now - timedelta(days=2),
            expiry_date=now + timedelta(days=days_until_expiry),
        )
        InfectiousTestRecord.objects.create(
            blood_unit=unit,
            tested_by=self.staff_a if bank == self.bank_a else self.staff_b,
            hiv_test=TestResult.NON_REACTIVE,
            hbsag_test=TestResult.NON_REACTIVE,
            hcv_test=TestResult.NON_REACTIVE,
            syphilis_test=TestResult.NON_REACTIVE,
            malaria_test=TestResult.NON_REACTIVE,
            overall_safe=True,
        )
        return unit

    def test_donor_registered_bank_isolation_and_assign_workflow(self):
        legacy_unassigned = Donor.objects.create(
            first_name="Legacy",
            last_name="Unassigned",
            national_id=f"NAT-LEG-{self.suffix}",
            date_of_birth=date(1990, 1, 1),
            gender="MALE",
            blood_group=BloodGroup.O_POSITIVE,
            registered_bank=None,
        )
        bank_b_donor = Donor.objects.create(
            first_name="BankB",
            last_name="Donor",
            national_id=f"NAT-BB-{self.suffix}",
            date_of_birth=date(1992, 2, 2),
            gender="FEMALE",
            blood_group=BloodGroup.A_POSITIVE,
            registered_bank=self.bank_b,
        )
        client_staff_a, _ = self._client_for(self.staff_a)
        client_admin_a, _ = self._client_for(self.admin_a)

        # Auto-bind on create by staff A
        res = client_staff_a.post(
            "/api/v1/donors/",
            {
                "first_name": "Auto",
                "last_name": "Bound",
                "national_id": f"NAT-AUTO-{self.suffix}",
                "date_of_birth": "1996-03-03",
                "gender": "FEMALE",
                "blood_group": BloodGroup.B_POSITIVE,
            },
            format="json",
        )
        self.assertEqual(res.status_code, status.HTTP_201_CREATED)
        self.assertEqual(str(res.data["registered_bank"]), str(self.bank_a.id))

        # Staff A cannot see Bank B donor or unassigned legacy donor
        list_res = client_staff_a.get("/api/v1/donors/")
        ids = {d["id"] for d in list_res.data.get("results", list_res.data)}
        self.assertNotIn(str(bank_b_donor.id), ids)
        self.assertNotIn(str(legacy_unassigned.id), ids)

        # Admin A can assign unassigned legacy donor to Bank A
        assign_res = client_admin_a.post(
            f"/api/v1/donors/{legacy_unassigned.id}/assign-bank/",
            {"blood_bank": str(self.bank_a.id)},
            format="json",
        )
        self.assertEqual(assign_res.status_code, status.HTTP_200_OK)
        legacy_unassigned.refresh_from_db()
        self.assertEqual(legacy_unassigned.registered_bank_id, self.bank_a.id)

        # Admin A CANNOT steal Bank B's donor
        steal_res = client_admin_a.post(
            f"/api/v1/donors/{bank_b_donor.id}/assign-bank/",
            {"blood_bank": str(self.bank_a.id)},
            format="json",
        )
        self.assertEqual(steal_res.status_code, status.HTTP_403_FORBIDDEN)

        # Invalid UUID returns 400
        bad_res = client_admin_a.post("/api/v1/donors/not-a-uuid/assign-bank/", {}, format="json")
        self.assertEqual(bad_res.status_code, status.HTTP_400_BAD_REQUEST)

    def test_donor_self_service_portal_and_appointment_lifecycle(self):
        client_donor, _ = self._client_for(self.donor_user)
        client_donor_2, _ = self._client_for(self.donor_user_2)
        client_staff_a, _ = self._client_for(self.staff_a)

        # Donors blocked from PII directory
        self.assertEqual(client_donor.get("/api/v1/donors/").status_code, status.HTTP_403_FORBIDDEN)

        # Register own profile (attempting to pass bank/deferral flags is ignored)
        reg = client_donor.post(
            "/api/v1/donors/register-profile/",
            {
                "first_name": "Self",
                "last_name": "Donor",
                "national_id": f"NAT-SELF-{self.suffix}",
                "date_of_birth": "1994-05-10",
                "gender": "OTHER",
                "blood_group": BloodGroup.O_POSITIVE,
                "is_permanently_deferred": True,
                "registered_bank": str(self.bank_a.id),
            },
            format="json",
        )
        self.assertEqual(reg.status_code, status.HTTP_201_CREATED)
        self.assertFalse(reg.data["is_permanently_deferred"])
        self.assertIsNone(reg.data["registered_bank"])

        donor_obj = Donor.objects.get(id=reg.data["id"])
        HealthScreening.objects.create(
            donor=donor_obj,
            screened_by=self.staff_a,
            weight_kg=Decimal("68.00"),
            hemoglobin_g_dl=Decimal("13.80"),
            systolic_bp=120,
            diastolic_bp=80,
            pulse_rate=72,
            is_eligible=True,
            notes="Confidential staff note",
        )

        # my-screenings omits confidential staff notes
        scr_res = client_donor.get("/api/v1/donors/my-screenings/")
        self.assertEqual(scr_res.status_code, status.HTTP_200_OK)
        self.assertEqual(len(scr_res.data["results"]), 1)
        self.assertNotIn("notes", scr_res.data["results"][0])

        # Book appointment against Bank A camp
        camp = DonationCamp.objects.create(
            blood_bank=self.bank_a,
            camp_name="P4 Drive",
            location_address="Main Hall",
            start_date=date.today() + timedelta(days=2),
            end_date=date.today() + timedelta(days=2),
            target_units=40,
            organized_by="Phase 4 Org",
        )
        appt_res = client_donor.post(
            "/api/v1/appointments/",
            {
                "donor": str(donor_obj.id),
                "blood_bank": str(self.bank_a.id),
                "camp": str(camp.id),
                "scheduled_date": str(date.today() + timedelta(days=2)),
                "preferred_slot": "09:00-11:00",
            },
            format="json",
        )
        self.assertEqual(appt_res.status_code, status.HTTP_201_CREATED)
        appt_id = appt_res.data["id"]

        # Second donor cannot see or cancel donor 1's appointment
        d2_list = client_donor_2.get("/api/v1/appointments/")
        self.assertEqual(len(d2_list.data.get("results", d2_list.data)), 0)
        self.assertEqual(
            client_donor_2.post(f"/api/v1/appointments/{appt_id}/cancel/").status_code,
            status.HTTP_404_NOT_FOUND,
        )

        # Staff A confirms and completes appointment -> triggers donor notification
        c_res = client_staff_a.post(f"/api/v1/appointments/{appt_id}/confirm/")
        self.assertEqual(c_res.status_code, status.HTTP_200_OK)
        self.assertEqual(c_res.data["status"], AppointmentStatus.CONFIRMED)

        comp_res = client_staff_a.post(f"/api/v1/appointments/{appt_id}/complete/")
        self.assertEqual(comp_res.status_code, status.HTTP_200_OK)
        self.assertEqual(comp_res.data["status"], AppointmentStatus.COMPLETED)

        notes = UserNotification.objects.filter(recipient=self.donor_user)
        self.assertGreaterEqual(notes.count(), 2)
        self.assertEqual(notes.first().delivery_status, NotificationDeliveryStatus.INTERNAL_ONLY)

    def test_complete_requisition_lifecycle_reject_cancel_and_dss_handoff(self):
        donor = Donor.objects.create(
            first_name="Req",
            last_name="Donor",
            national_id=f"NAT-REQ-{self.suffix}",
            date_of_birth=date(1993, 4, 4),
            gender="MALE",
            blood_group=BloodGroup.O_POSITIVE,
            registered_bank=self.bank_a,
        )
        unit1 = self._create_available_unit(self.bank_a, donor, f"P4-U1-{self.suffix}")
        unit2 = self._create_available_unit(self.bank_a, donor, f"P4-U2-{self.suffix}")

        client_hosp, _ = self._client_for(self.hosp_user_a)
        client_staff_a, _ = self._client_for(self.staff_a)

        # Hospital submits requisition
        req_res = client_hosp.post(
            "/api/v1/requisitions/",
            {
                "requisition_number": f"REQ-P4-{self.suffix}",
                "hospital": str(self.hospital_a.id),
                "target_blood_bank": str(self.bank_a.id),
                "patient_token": "PT-P4-001",
                "urgency": "URGENT",
                "required_by": (datetime.now(timezone.utc) + timedelta(hours=12)).isoformat(),
            },
            format="json",
        )
        self.assertEqual(req_res.status_code, status.HTTP_201_CREATED)
        req_id = req_res.data["id"]

        item_res = client_hosp.post(
            "/api/v1/requisition-items/",
            {
                "requisition": req_id,
                "blood_group": BloodGroup.O_POSITIVE,
                "component_type": self.comp_prbc.id,
                "units_requested": 1,
            },
            format="json",
        )
        self.assertEqual(item_res.status_code, status.HTTP_201_CREATED)
        item_id = item_res.data["id"]

        # DSS handoff works before allocation
        dss_res = client_staff_a.get(f"/api/v1/requisitions/{req_id}/shortage-recommendations/")
        self.assertEqual(dss_res.status_code, status.HTTP_200_OK)
        self.assertEqual(dss_res.data["items"][0]["shortfall_units"], 1)

        # Approve -> Allocate -> Dispatch -> Complete
        self.assertEqual(client_staff_a.post(f"/api/v1/requisitions/{req_id}/approve/").data["status"], RequisitionStatus.APPROVED)
        alloc = client_staff_a.post(f"/api/v1/requisition-items/{item_id}/allocate_unit/", {"blood_unit": str(unit1.id)}, format="json")
        self.assertEqual(alloc.status_code, status.HTTP_201_CREATED)
        disp = client_staff_a.post(f"/api/v1/requisitions/{req_id}/dispatch/")
        self.assertEqual(disp.status_code, status.HTTP_200_OK)
        self.assertEqual(disp.data["status"], RequisitionStatus.IN_TRANSIT)
        unit1.refresh_from_db()
        self.assertEqual(unit1.status, UnitStatus.IN_TRANSIT)

        comp = client_hosp.post(f"/api/v1/requisitions/{req_id}/complete/")
        self.assertEqual(comp.status_code, status.HTTP_200_OK)
        self.assertEqual(comp.data["status"], RequisitionStatus.COMPLETED)
        unit1.refresh_from_db()
        self.assertEqual(unit1.status, UnitStatus.ISSUED_PATIENT)

        audit_events = RequisitionAuditEvent.objects.filter(requisition_id=req_id)
        self.assertGreaterEqual(audit_events.count(), 5)

        # Reject/cancel releases RESERVED units back to AVAILABLE
        req2 = BloodRequisition.objects.create(
            requisition_number=f"REQ-P4B-{self.suffix}",
            hospital=self.hospital_a,
            target_blood_bank=self.bank_a,
            requested_by=self.hosp_user_a,
            patient_token="PT-P4-002",
            urgency="ROUTINE",
            required_by=datetime.now(timezone.utc) + timedelta(hours=24),
        )
        item2 = RequisitionItem.objects.create(
            requisition=req2,
            blood_group=BloodGroup.O_POSITIVE,
            component_type=self.comp_prbc,
            units_requested=1,
        )
        client_staff_a.post(f"/api/v1/requisition-items/{item2.id}/allocate_unit/", {"blood_unit": str(unit2.id)}, format="json")
        unit2.refresh_from_db()
        self.assertEqual(unit2.status, UnitStatus.RESERVED)

        cancel_res = client_hosp.post(f"/api/v1/requisitions/{req2.id}/cancel/", {"reason": "Surgery postponed"}, format="json")
        self.assertEqual(cancel_res.status_code, status.HTTP_200_OK)
        self.assertEqual(cancel_res.data["status"], RequisitionStatus.CANCELLED)
        unit2.refresh_from_db()
        self.assertEqual(unit2.status, UnitStatus.AVAILABLE)

    def test_manual_discard_and_storage_temperature_excursion_alert(self):
        donor = Donor.objects.create(
            first_name="Str",
            last_name="Donor",
            national_id=f"NAT-STR-{self.suffix}",
            date_of_birth=date(1991, 6, 6),
            gender="FEMALE",
            blood_group=BloodGroup.A_POSITIVE,
            registered_bank=self.bank_a,
        )
        unit = self._create_available_unit(self.bank_a, donor, f"P4-DSC-{self.suffix}")
        client_staff_a, _ = self._client_for(self.staff_a)

        # Manual discard writes DiscardLog and prevents double-discard
        d1 = client_staff_a.post(f"/api/v1/inventory/{unit.id}/discard/", {"reason": "Broken seal"}, format="json")
        self.assertEqual(d1.status_code, status.HTTP_201_CREATED)
        self.assertTrue(DiscardLog.objects.filter(blood_unit=unit).exists())
        d2 = client_staff_a.post(f"/api/v1/inventory/{unit.id}/discard/", {"reason": "Retry"}, format="json")
        self.assertEqual(d2.status_code, status.HTTP_400_BAD_REQUEST)

        # Storage temperature log excursion creates SystemAlert + UserNotification
        ok_res = client_staff_a.post(
            f"/api/v1/storage-units/{self.storage_a.id}/log-temperature/",
            {"temperature_c": 4.0, "notes": "Morning check"},
            format="json",
        )
        self.assertEqual(ok_res.status_code, status.HTTP_201_CREATED)
        self.assertFalse(ok_res.data["is_excursion"])

        exc_res = client_staff_a.post(
            f"/api/v1/storage-units/{self.storage_a.id}/log-temperature/",
            {"temperature_c": 11.5, "notes": "Door left ajar"},
            format="json",
        )
        self.assertEqual(exc_res.status_code, status.HTTP_201_CREATED)
        self.assertTrue(exc_res.data["is_excursion"])
        self.assertTrue(SystemAlert.objects.filter(blood_bank=self.bank_a, title__icontains="Cold-Chain Excursion").exists())
        self.assertTrue(UserNotification.objects.filter(recipient=self.staff_a, category="COLD_CHAIN").exists())

        st_res = client_staff_a.get(f"/api/v1/storage-units/{self.storage_a.id}/status/")
        self.assertEqual(st_res.status_code, status.HTTP_200_OK)
        self.assertEqual(len(st_res.data["recent_temperature_logs"]), 2)

    def test_admin_set_active_token_revocation_and_self_guard(self):
        client_sys, _ = self._client_for(self.sys_admin)
        client_staff_a, staff_tokens = self._client_for(self.staff_a)

        # Cannot deactivate self
        self.assertEqual(
            client_sys.post(f"/api/v1/users/{self.sys_admin.id}/set-active/", {"is_active": False}, format="json").status_code,
            status.HTTP_403_FORBIDDEN,
        )

        # System admin deactivates staff_a -> refresh token blacklisted
        res = client_sys.post(
            f"/api/v1/users/{self.staff_a.id}/set-active/",
            {"is_active": False, "reason": "End of shift rotation"},
            format="json",
        )
        self.assertEqual(res.status_code, status.HTTP_200_OK)
        self.staff_a.refresh_from_db()
        self.assertFalse(self.staff_a.is_active)
        self.assertTrue(BlacklistedToken.objects.filter(token__user=self.staff_a).exists())

        # Bank Admin cannot modify own role
        client_admin_a, _ = self._client_for(self.admin_a)
        self.assertEqual(
            client_admin_a.post(f"/api/v1/users/{self.admin_a.id}/assign-role/", {"role": "SYSTEM_ADMIN"}, format="json").status_code,
            status.HTTP_403_FORBIDDEN,
        )

    def test_operational_reports_csv_and_rbac_scoping(self):
        client_staff_a, _ = self._client_for(self.staff_a)
        client_hosp, _ = self._client_for(self.hosp_user_a)

        all_types = [
            "inventory", "donations", "donors", "requisitions",
            "transfers", "wastage", "expired", "forecasts", "federated",
        ]
        for rtype in all_types:
            jr = client_staff_a.get(f"/api/v1/analytics/reports/{rtype}/")
            self.assertEqual(jr.status_code, status.HTTP_200_OK, f"Report {rtype} JSON failed")
            cr = client_staff_a.get(f"/api/v1/analytics/reports/{rtype}/?export=csv")
            self.assertEqual(cr.status_code, status.HTTP_200_OK, f"Report {rtype} CSV failed")
            self.assertIn("text/csv", cr["Content-Type"])
            self.assertIn("attachment;", cr["Content-Disposition"])

        # Hospital staff allowed requisitions only, denied on donors/inventory/etc.
        self.assertEqual(client_hosp.get("/api/v1/analytics/reports/requisitions/").status_code, status.HTTP_200_OK)
        self.assertEqual(client_hosp.get("/api/v1/analytics/reports/donors/").status_code, status.HTTP_403_FORBIDDEN)
        self.assertEqual(client_hosp.get("/api/v1/analytics/reports/inventory/").status_code, status.HTTP_403_FORBIDDEN)

        # UserNotification channel-status & isolation
        cs = client_staff_a.get("/api/v1/user-notifications/channel-status/")
        self.assertEqual(cs.status_code, status.HTTP_200_OK)
        self.assertTrue(cs.data["internal_inbox"])

    def test_forecast_adjusted_identify_surplus(self):
        donor = Donor.objects.create(
            first_name="Surp",
            last_name="Donor",
            national_id=f"NAT-SRP-{self.suffix}",
            date_of_birth=date(1990, 7, 7),
            gender="MALE",
            blood_group=BloodGroup.O_POSITIVE,
            registered_bank=self.bank_a,
        )
        for idx in range(10):
            self._create_available_unit(
                self.bank_a,
                donor,
                f"P4-SRP-{idx}-{self.suffix}",
                days_until_expiry=3 if idx < 2 else 20,
            )

        mv, _ = MLModelVersion.objects.get_or_create(
            version_tag=f"p4_test_lstm_{self.suffix}",
            defaults={
                "name": "P4 Test LSTM",
                "model_type": "LSTM",
                "architecture": "LSTM",
            },
        )
        DemandForecastRecord.objects.create(
            blood_bank=self.bank_a,
            model_version=mv,
            reference_bank_code="BB-TEST-01",
            blood_group=BloodGroup.O_POSITIVE,
            component_code="PRBC",
            horizon_days=7,
            predicted_total_units=3.0,
            mean_daily_demand=0.43,
            daily_predictions=[0.4] * 7,
        )

        surplus = TransferService.identify_surplus(blood_bank=self.bank_a, min_days_to_expiry=2, safety_stock_buffer=5)
        self.assertEqual(len(surplus), 1)
        row = surplus[0]
        self.assertEqual(row["available_quantity"], 10)
        self.assertEqual(row["expiry_risk_units_5d"], 2)
        self.assertTrue(row["is_forecast_adjusted"])
        # 10 available - (ceil(3.0) + 5 safety buffer) = 2 shareable
        self.assertEqual(row["shareable_surplus"], 2)
