"""
Sprint 1 Critical Bug Remediation Regression Suite.

Covers every backend, clinical safety, transfer security, IDOR, CSV export,
and ML/XAI fix implemented during Sprint 1:
- Group B: Blood transfer strict sequencing, IN_TRANSIT unit sync, target storage unit clearing,
  cold-chain NaN/Inf/state checks, cancel expiration check, strict boolean crossmatch parsing,
  and component-scoped surplus forecasting with alias mapping.
- Group C: Reactive TTI lookback/recall on ISSUED_PATIENT / TRANSFERRED units & siblings,
  EXPIRED unit preservation, INDETERMINATE/PENDING quarantine hold & allocation blocking,
  and blocking downgrade of prior reactive TTI records.
- Group D: UserSerializer read-only is_active/is_superuser, UserViewSet POST/DELETE blocks,
  trusted client IP extraction (no spoofable X-Forwarded-For), tenant/IDOR scoping across
  donors, screenings, appointments, donations, inventory, storage units, requisitions,
  bank locations, system alerts, and SHAP logs/endpoint, plus CSV formula injection escaping
  and expired report status filtering.
- Group E: SHAP dengue_epidemic_index domain clamping [0.0, 1.0] and PRBC-only live_supply
  reconciliation in DemandPredictionService.
"""

import csv
import io
import os
import unittest.mock as mock
from datetime import date, datetime, timedelta, timezone

from django.core.exceptions import ValidationError
from django.test import Client, RequestFactory, TransactionTestCase
from rest_framework import status

from analytics.models import DemandForecastRecord, SHAPExplanationLog
from analytics.reports import build_report, render_csv_response, sanitize_csv_cell
from analytics.services import DemandPredictionService
from blood_requests.models import BloodRequisition, FulfillmentLog, RequisitionItem
from blood_requests.services import RequisitionService
from blood_transfers.models import (
    BloodBankLocation,
    BloodTransfer,
    BloodTransferItem,
)
from blood_transfers.services import TransferService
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
from donations.models import DonationCamp, DonationRecord
from donors.models import DonationAppointment, Donor
from hospitals.models import BloodBank, Hospital, StorageUnit
from inventory.models import (
    BloodComponentType,
    BloodUnit,
    DiscardLog,
    InfectiousTestRecord,
    InventoryAuditLog,
)
from inventory.services import InventoryService
from notifications.models import SystemAlert, UserNotification
from users.models import CustomUser
from users.services import UserService
from users.views import _get_trusted_client_ip


class Sprint1CriticalRemediationTestCase(TransactionTestCase):
    def setUp(self):
        self.client = Client()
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
        self.ffp, _ = BloodComponentType.objects.get_or_create(
            code=ComponentType.FRESH_FROZEN_PLASMA,
            defaults={
                "name": "Fresh Frozen Plasma (FFP)",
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
            name="Sprint1 Bank Alpha",
            license_number="S1-BB-A",
            contact_email="alpha@sprint1.test",
            contact_phone="9000000001",
            address_line="1 Alpha Way",
            city="Metro",
            state="TS",
            postal_code="500001",
            latitude="17.385000",
            longitude="78.486700",
            is_active=True,
        )
        self.bank_b = BloodBank.objects.create(
            name="Sprint1 Bank Beta",
            license_number="S1-BB-B",
            contact_email="beta@sprint1.test",
            contact_phone="9000000002",
            address_line="2 Beta Way",
            city="Metro",
            state="TS",
            postal_code="500002",
            latitude="17.440000",
            longitude="78.348900",
            is_active=True,
        )
        self.hospital_a = Hospital.objects.create(
            name="Sprint1 Hospital Alpha",
            license_number="S1-HOSP-A",
            trauma_level=1,
            latitude="17.400000",
            longitude="78.470000",
            contact_phone="9000000003",
            address_line="10 Hosp Ave",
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
        self.loc_a = BloodBankLocation.objects.create(
            blood_bank=self.bank_a,
            address_line="1 Alpha Way",
            city="Metro",
            state="TS",
            postal_code="500001",
            latitude="17.385000",
            longitude="78.486700",
            service_radius_km=50,
        )
        self.loc_b = BloodBankLocation.objects.create(
            blood_bank=self.bank_b,
            address_line="2 Beta Way",
            city="Metro",
            state="TS",
            postal_code="500002",
            latitude="17.440000",
            longitude="78.348900",
            service_radius_km=50,
        )

        self.sysadmin = CustomUser.objects.create_user(
            username="s1_sysadmin",
            email="sys@sprint1.test",
            password="StrongPass!123",
            role=UserRole.SYSTEM_ADMIN,
        )
        self.admin_a = CustomUser.objects.create_user(
            username="s1_admin_a",
            email="admina@sprint1.test",
            password="StrongPass!123",
            role=UserRole.BANK_ADMIN,
            blood_bank=self.bank_a,
        )
        self.admin_b = CustomUser.objects.create_user(
            username="s1_admin_b",
            email="adminb@sprint1.test",
            password="StrongPass!123",
            role=UserRole.BANK_ADMIN,
            blood_bank=self.bank_b,
        )
        self.hosp_user = CustomUser.objects.create_user(
            username="s1_hosp_a",
            email="hospuser@sprint1.test",
            password="StrongPass!123",
            role=UserRole.HOSPITAL_STAFF,
            hospital=self.hospital_a,
        )
        self.donor_user = CustomUser.objects.create_user(
            username="s1_donor",
            email="donor@sprint1.test",
            password="StrongPass!123",
            role=UserRole.DONOR,
        )
        self.donor_a = Donor.objects.create(
            user=self.donor_user,
            registered_bank=self.bank_a,
            first_name="Alice",
            last_name="Donor",
            national_id="S1-NID-001",
            date_of_birth=date(1994, 5, 1),
            gender="F",
            blood_group=BloodGroup.O_POSITIVE,
            is_permanently_deferred=False,
        )
        self.camp_a = DonationCamp.objects.create(
            blood_bank=self.bank_a,
            camp_name="Alpha Drive",
            location_address="Alpha Hall",
            start_date=date.today(),
            end_date=date.today() + timedelta(days=1),
            target_units=50,
            organized_by="Alpha Team",
        )
        self.donation_a = DonationRecord.objects.create(
            donor=self.donor_a,
            blood_bank=self.bank_a,
            camp=self.camp_a,
            phlebotomist=self.admin_a,
            donation_number="DIN-S1-0001",
            volume_ml=450,
            donation_type="VOLUNTARY",
        )

    def _auth_header(self, user):
        tokens = UserService.get_tokens_for_user(user)
        return {"HTTP_AUTHORIZATION": f"Bearer {tokens['access']}"}

    def _create_unit(
        self,
        barcode,
        bank=None,
        comp=None,
        group=BloodGroup.O_POSITIVE,
        unit_status=UnitStatus.AVAILABLE,
        storage=None,
        days_to_expiry=20,
        donation=None,
        with_safe_tti=None,
    ):
        unit = BloodUnit.objects.create(
            unit_barcode=barcode,
            donation_record=donation or self.donation_a,
            blood_bank=bank or self.bank_a,
            blood_group=group,
            component_type=comp or self.prbc,
            volume_ml=300,
            storage_unit=storage,
            collection_date=self.now - timedelta(days=1),
            expiry_date=self.now + timedelta(days=days_to_expiry),
            status=unit_status,
        )
        if with_safe_tti is None:
            with_safe_tti = unit_status == UnitStatus.AVAILABLE and days_to_expiry > 0
        if with_safe_tti:
            InfectiousTestRecord.objects.create(
                blood_unit=unit,
                tested_by=self.admin_a,
                hiv_test=TestResult.NON_REACTIVE,
                hbsag_test=TestResult.NON_REACTIVE,
                hcv_test=TestResult.NON_REACTIVE,
                syphilis_test=TestResult.NON_REACTIVE,
                malaria_test=TestResult.NON_REACTIVE,
                overall_safe=True,
            )
        return unit

    def _create_requested_transfer(self, units_requested=1, group=BloodGroup.O_POSITIVE):
        return TransferService.initiate_transfer(
            requesting_bank=self.bank_b,
            supplying_bank=self.bank_a,
            blood_group=group,
            component_type=self.prbc,
            units_requested=units_requested,
            priority=UrgencyLevel.ROUTINE,
            requester_officer=self.admin_b,
            clinical_justification="Sprint 1 test transfer",
        )

    # =========================================================================
    # GROUP B: Blood transfer security & state machine
    # =========================================================================

    def test_transfer_strict_sequence_and_in_transit_sync(self):
        unit = self._create_unit("S1-TRF-001", storage=self.storage_a)
        trf = self._create_requested_transfer(units_requested=1)

        TransferService.supplier_authorize_and_reserve(
            transfer=trf,
            officer=self.admin_a,
            units_approved=1,
            crossmatch_acknowledged=True,
        )
        trf.refresh_from_db()
        self.assertEqual(trf.status, TransferStatus.SUPPLIER_APPROVED)

        # Packaging MUST be blocked before REQUESTER_CONFIRMED
        with self.assertRaises(ValidationError):
            TransferService.package_transfer(trf, self.admin_a)

        TransferService.requester_confirm_transfer(trf, self.admin_b, "Confirmed")
        trf.refresh_from_db()
        self.assertEqual(trf.status, TransferStatus.REQUESTER_CONFIRMED)

        # Dispatch MUST be blocked before PACKAGED
        with self.assertRaises(ValidationError):
            TransferService.dispatch_transfer(
                trf, "BOX-1", "Courier", "123", 4.0, self.admin_a
            )

        TransferService.package_transfer(trf, self.admin_a)
        trf.refresh_from_db()
        self.assertEqual(trf.status, TransferStatus.PACKAGED)

        dispatch = TransferService.dispatch_transfer(
            trf, "BOX-1", "Courier", "123", 4.0, self.admin_a
        )
        unit.refresh_from_db()
        self.assertEqual(unit.status, UnitStatus.IN_TRANSIT)
        self.assertTrue(
            InventoryAuditLog.objects.filter(
                blood_unit=unit, action="TRANSFER_DISPATCHED", new_status=UnitStatus.IN_TRANSIT
            ).exists()
        )

        # NaN / Inf cold-chain readings rejected
        with self.assertRaises(ValidationError):
            TransferService.log_cold_chain_reading(dispatch, float("nan"))
        with self.assertRaises(ValidationError):
            TransferService.log_cold_chain_reading(dispatch, float("inf"))

        # Verify arrival WITHOUT target_storage_unit clears old bank's storage_unit FK
        completed = TransferService.verify_and_complete_transfer(
            transfer=trf,
            officer=self.admin_b,
            arrival_temp=4.5,
            target_storage_unit=None,
            inspection_notes="Seal intact",
        )
        self.assertEqual(completed.status, TransferStatus.DELIVERED_VERIFIED)
        unit.refresh_from_db()
        self.assertEqual(unit.blood_bank_id, self.bank_b.id)
        self.assertIsNone(unit.storage_unit_id)

        # Telemetry MUST be rejected after delivery (not IN_TRANSIT)
        with self.assertRaises(ValidationError):
            TransferService.log_cold_chain_reading(dispatch, 4.2)

    def test_cancel_transfer_expires_overdue_reserved_unit(self):
        unit = self._create_unit("S1-TRF-EXP", storage=self.storage_a, days_to_expiry=5)
        trf = self._create_requested_transfer(units_requested=1)
        TransferService.supplier_authorize_and_reserve(
            trf, self.admin_a, 1, crossmatch_acknowledged=True
        )
        BloodUnit.objects.filter(id=unit.id).update(expiry_date=self.now - timedelta(hours=1))

        TransferService.cancel_transfer(trf, self.admin_a, "Delayed pickup")
        unit.refresh_from_db()
        self.assertEqual(unit.status, UnitStatus.EXPIRED)

    def test_supplier_approve_strict_boolean_crossmatch_parsing(self):
        self._create_unit("S1-TRF-BOOL", storage=self.storage_a)
        trf = self._create_requested_transfer(units_requested=1)
        url = f"/api/v1/transfers/{trf.id}/supplier_approve/"
        headers = self._auth_header(self.admin_a)

        for payload in (
            {"units_approved": 1},
            {"units_approved": 1, "crossmatch_acknowledged": "false"},
            {"units_approved": 1, "crossmatch_acknowledged": False},
            {"units_approved": 1, "crossmatch_acknowledged": "maybe"},
        ):
            resp = self.client.post(url, payload, content_type="application/json", **headers)
            self.assertEqual(resp.status_code, status.HTTP_400_BAD_REQUEST, msg=str(payload))

        ok_resp = self.client.post(
            url,
            {"units_approved": 1, "crossmatch_acknowledged": True},
            content_type="application/json",
            **headers,
        )
        self.assertEqual(ok_resp.status_code, status.HTTP_200_OK)

    def test_identify_surplus_component_code_and_alias_isolation(self):
        for i in range(10):
            self._create_unit(f"S1-SUR-PRBC-{i}", comp=self.prbc, storage=self.storage_a)
        # FFP forecast must NOT reduce PRBC surplus
        DemandForecastRecord.objects.create(
            blood_bank=self.bank_a,
            reference_bank_code="BB-METRO-01",
            blood_group=BloodGroup.O_POSITIVE,
            component_code="FFP",
            horizon_days=7,
            predicted_total_units=99.0,
            mean_daily_demand=14.1,
            daily_predictions=[14.0] * 7,
        )
        surplus_before = TransferService.identify_surplus(blood_bank=self.bank_a, safety_stock_buffer=2)
        prbc_row = [r for r in surplus_before if r["component_code"] == ComponentType.PACKED_RED_BLOOD_CELLS][0]
        self.assertEqual(prbc_row["forecast_demand_7d"], 0.0)
        self.assertEqual(prbc_row["shareable_surplus"], 8)

        # PRBC short alias forecast MUST apply to PACKED_RED_BLOOD_CELLS
        DemandForecastRecord.objects.create(
            blood_bank=self.bank_a,
            reference_bank_code="BB-METRO-01",
            blood_group=BloodGroup.O_POSITIVE,
            component_code="PRBC",
            horizon_days=7,
            predicted_total_units=4.0,
            mean_daily_demand=0.57,
            daily_predictions=[0.57] * 7,
        )
        surplus_after = TransferService.identify_surplus(blood_bank=self.bank_a, safety_stock_buffer=2)
        prbc_row_after = [r for r in surplus_after if r["component_code"] == ComponentType.PACKED_RED_BLOOD_CELLS][0]
        self.assertEqual(prbc_row_after["forecast_demand_7d"], 4.0)
        self.assertEqual(prbc_row_after["shareable_surplus"], 4)

    # =========================================================================
    # GROUP C: Clinical safety (TTI reactive lookback, indeterminate hold)
    # =========================================================================

    def test_reactive_tti_lookback_on_issued_and_transferred_siblings(self):
        issued_unit = self._create_unit(
            "S1-TTI-ISSUED", unit_status=UnitStatus.ISSUED_PATIENT, storage=self.storage_a
        )
        transferred_unit = self._create_unit(
            "S1-TTI-XFER", bank=self.bank_b, unit_status=UnitStatus.TRANSFERRED, storage=self.storage_b
        )
        quarantine_unit = self._create_unit(
            "S1-TTI-QUAR", unit_status=UnitStatus.QUARANTINE, storage=self.storage_a
        )

        # Link issued_unit to hospital_a via FulfillmentLog
        req = BloodRequisition.objects.create(
            hospital=self.hospital_a,
            target_blood_bank=self.bank_a,
            requested_by=self.hosp_user,
            requisition_number="REQ-S1-LOOKBACK",
            patient_token="PAT-S1-001",
            required_by=self.now + timedelta(days=1),
            urgency=UrgencyLevel.EMERGENCY_CODE_RED,
            status=RequisitionStatus.COMPLETED,
        )
        item = RequisitionItem.objects.create(
            requisition=req,
            blood_group=BloodGroup.O_POSITIVE,
            component_type=self.prbc,
            units_requested=1,
            units_allocated=1,
        )
        FulfillmentLog.objects.create(
            requisition_item=item,
            blood_unit=issued_unit,
            allocated_by=self.admin_a,
        )

        # Link transferred_unit to bank_a -> bank_b via BloodTransferItem
        trf = BloodTransfer.objects.create(
            transfer_number="TRF-S1-LOOKBACK",
            requesting_bank=self.bank_b,
            supplying_bank=self.bank_a,
            blood_group=BloodGroup.O_POSITIVE,
            component_type=self.prbc,
            units_requested=1,
            units_approved=1,
            status=TransferStatus.DELIVERED_VERIFIED,
        )
        BloodTransferItem.objects.create(
            transfer=trf, blood_unit=transferred_unit, status="DELIVERED"
        )

        InventoryService.record_tti_panel(
            unit=quarantine_unit,
            tested_by=self.admin_a,
            hiv=TestResult.REACTIVE,
            hbsag=TestResult.NON_REACTIVE,
            hcv=TestResult.NON_REACTIVE,
            syphilis=TestResult.NON_REACTIVE,
            malaria=TestResult.NON_REACTIVE,
        )

        quarantine_unit.refresh_from_db()
        issued_unit.refresh_from_db()
        transferred_unit.refresh_from_db()
        self.donor_a.refresh_from_db()

        self.assertEqual(quarantine_unit.status, UnitStatus.DISCARDED_BIOHAZARD)
        self.assertTrue(DiscardLog.objects.filter(blood_unit=quarantine_unit).exists())
        self.assertEqual(issued_unit.status, UnitStatus.ISSUED_PATIENT)
        self.assertEqual(transferred_unit.status, UnitStatus.TRANSFERRED)
        self.assertTrue(self.donor_a.is_permanently_deferred)

        self.assertTrue(
            SystemAlert.objects.filter(
                blood_bank=self.bank_a, severity=AlertSeverity.CRITICAL
            ).exists()
        )
        self.assertTrue(
            SystemAlert.objects.filter(
                blood_bank=self.bank_b, severity=AlertSeverity.CRITICAL
            ).exists()
        )
        self.assertTrue(
            InventoryAuditLog.objects.filter(
                blood_unit=issued_unit, action="TTI_REACTIVE_SIBLING_RECALL"
            ).exists()
        )
        self.assertTrue(
            InventoryAuditLog.objects.filter(
                blood_unit=transferred_unit, action="TTI_REACTIVE_SIBLING_RECALL"
            ).exists()
        )
        self.assertTrue(UserNotification.objects.filter(recipient=self.hosp_user).exists())
        self.assertTrue(UserNotification.objects.filter(recipient=self.admin_b).exists())

        # Cannot downgrade reactive TTI record to NON_REACTIVE
        with self.assertRaises(ValidationError):
            InventoryService.record_tti_panel(
                unit=quarantine_unit,
                tested_by=self.admin_a,
                hiv=TestResult.NON_REACTIVE,
                hbsag=TestResult.NON_REACTIVE,
                hcv=TestResult.NON_REACTIVE,
                syphilis=TestResult.NON_REACTIVE,
                malaria=TestResult.NON_REACTIVE,
            )

    def test_indeterminate_tti_quarantines_unit_and_blocks_allocation_and_transfer(self):
        unit = self._create_unit("S1-TTI-INDET", unit_status=UnitStatus.AVAILABLE, storage=self.storage_a)
        InventoryService.record_tti_panel(
            unit=unit,
            tested_by=self.admin_a,
            hiv=TestResult.INDETERMINATE,
            hbsag=TestResult.NON_REACTIVE,
            hcv=TestResult.NON_REACTIVE,
            syphilis=TestResult.NON_REACTIVE,
            malaria=TestResult.NON_REACTIVE,
        )
        unit.refresh_from_db()
        self.assertEqual(unit.status, UnitStatus.QUARANTINE)

        # Even if status were tampered back to AVAILABLE, allocation & transfer must block it
        BloodUnit.objects.filter(id=unit.id).update(status=UnitStatus.AVAILABLE)
        unit.refresh_from_db()

        req = BloodRequisition.objects.create(
            hospital=self.hospital_a,
            target_blood_bank=self.bank_a,
            requested_by=self.hosp_user,
            requisition_number="REQ-S1-INDET",
            patient_token="PAT-S1-002",
            required_by=self.now + timedelta(days=1),
            urgency=UrgencyLevel.ROUTINE,
            status=RequisitionStatus.APPROVED,
        )
        item = RequisitionItem.objects.create(
            requisition=req,
            blood_group=BloodGroup.O_POSITIVE,
            component_type=self.prbc,
            units_requested=1,
        )
        with self.assertRaises(ValidationError):
            RequisitionService.allocate_unit_to_item(item, unit, self.admin_a)

        trf = self._create_requested_transfer(units_requested=1)
        with self.assertRaises(ValidationError):
            TransferService.supplier_authorize_and_reserve(
                trf, self.admin_a, 1, crossmatch_acknowledged=True
            )

    # =========================================================================
    # GROUP D: Backend security, IDOR, forwarded IP, CSV injection
    # =========================================================================

    def test_user_serializer_and_viewset_hardening(self):
        # Self-PATCH by BANK_ADMIN is blocked by CanManageUser (403)
        self_resp = self.client.patch(
            f"/api/v1/users/{self.admin_a.id}/",
            {"is_active": False, "is_superuser": True},
            content_type="application/json",
            **self._auth_header(self.admin_a),
        )
        self.assertEqual(self_resp.status_code, status.HTTP_403_FORBIDDEN)

        # Even SYSTEM_ADMIN cannot mutate read-only is_active / is_superuser via PATCH
        resp = self.client.patch(
            f"/api/v1/users/{self.admin_a.id}/",
            {"is_active": False, "is_superuser": True},
            content_type="application/json",
            **self._auth_header(self.sysadmin),
        )
        self.assertEqual(resp.status_code, status.HTTP_200_OK)
        self.assertIn("is_superuser", resp.data)
        self.assertFalse(resp.data["is_superuser"])
        self.admin_a.refresh_from_db()
        self.assertTrue(self.admin_a.is_active)
        self.assertFalse(self.admin_a.is_superuser)

        # Direct DELETE on /users/ blocked even for system admin
        del_resp = self.client.delete(
            f"/api/v1/users/{self.donor_user.id}/",
            **self._auth_header(self.sysadmin),
        )
        self.assertEqual(del_resp.status_code, status.HTTP_403_FORBIDDEN)

        # Direct POST on /users/ blocked
        post_resp = self.client.post(
            "/api/v1/users/",
            {"username": "bypass_user", "email": "bypass@sprint1.test", "role": UserRole.DONOR},
            content_type="application/json",
            **self._auth_header(self.sysadmin),
        )
        self.assertEqual(post_resp.status_code, status.HTTP_403_FORBIDDEN)

    def test_trusted_client_ip_blocks_spoofed_xff(self):
        rf = RequestFactory()
        req = rf.post(
            "/",
            REMOTE_ADDR="10.0.0.5",
            HTTP_X_FORWARDED_FOR="1.2.3.4, 203.0.113.99",
        )
        with mock.patch.dict(os.environ, {"TRUST_X_FORWARDED_FOR": "false"}):
            self.assertEqual(_get_trusted_client_ip(req), "10.0.0.5")
        with mock.patch.dict(os.environ, {"TRUST_X_FORWARDED_FOR": "true"}):
            self.assertEqual(_get_trusted_client_ip(req), "203.0.113.99")

        bad_req = rf.post("/", REMOTE_ADDR="not-an-ip")
        with mock.patch.dict(os.environ, {"TRUST_X_FORWARDED_FOR": "false"}):
            self.assertIsNone(_get_trusted_client_ip(bad_req))

    def test_idor_and_tenant_scoping_controls(self):
        # 1. DONOR blocked from /api/v1/bank-locations/
        loc_resp = self.client.get(
            "/api/v1/bank-locations/", **self._auth_header(self.donor_user)
        )
        self.assertEqual(loc_resp.status_code, status.HTTP_403_FORBIDDEN)

        # 2. Bank A cannot reassign BloodBankLocation to another bank (fresh bank without OneToOne collision)
        bank_c = BloodBank.objects.create(
            name="Sprint1 Bank Gamma",
            license_number="S1-BB-C",
            contact_email="gamma@sprint1.test",
            contact_phone="9000000099",
            address_line="3 Gamma Way",
            city="Metro",
            state="TS",
            postal_code="500009",
            latitude="17.500000",
            longitude="78.500000",
            is_active=True,
        )
        reassign_loc = self.client.patch(
            f"/api/v1/bank-locations/{self.loc_a.id}/",
            {"blood_bank": str(bank_c.id)},
            content_type="application/json",
            **self._auth_header(self.admin_a),
        )
        self.assertEqual(reassign_loc.status_code, status.HTTP_403_FORBIDDEN)
        self.loc_a.refresh_from_db()
        self.assertEqual(self.loc_a.blood_bank_id, self.bank_a.id)

        # 3. Bank B cannot edit Bank A's registered donor
        edit_donor = self.client.patch(
            f"/api/v1/donors/{self.donor_a.id}/",
            {"first_name": "Tampered"},
            content_type="application/json",
            **self._auth_header(self.admin_b),
        )
        self.assertIn(edit_donor.status_code, (status.HTTP_403_FORBIDDEN, status.HTTP_404_NOT_FOUND))

        # 4. Bank B cannot create HealthScreening for Bank A's donor
        scr_resp = self.client.post(
            "/api/v1/screenings/",
            {
                "donor": str(self.donor_a.id),
                "hemoglobin_g_dl": "13.50",
                "weight_kg": "65.00",
                "systolic_bp": 120,
                "diastolic_bp": 80,
                "pulse_rate": 72,
                "is_eligible": True,
            },
            content_type="application/json",
            **self._auth_header(self.admin_b),
        )
        self.assertEqual(scr_resp.status_code, status.HTTP_403_FORBIDDEN)

        # 5. Bank A cannot assign Bank B's storage_unit to Bank A's BloodUnit
        unit_a = self._create_unit("S1-IDOR-UNIT", storage=self.storage_a)
        unit_patch = self.client.patch(
            f"/api/v1/inventory/{unit_a.id}/",
            {"storage_unit": str(self.storage_b.id)},
            content_type="application/json",
            **self._auth_header(self.admin_a),
        )
        self.assertEqual(unit_patch.status_code, status.HTTP_403_FORBIDDEN)

        # 6. Bank A cannot tamper DonationRecord.volume_ml or delete it
        don_patch = self.client.patch(
            f"/api/v1/donations/{self.donation_a.id}/",
            {"volume_ml": 350},
            content_type="application/json",
            **self._auth_header(self.admin_a),
        )
        self.assertEqual(don_patch.status_code, status.HTTP_403_FORBIDDEN)
        don_del = self.client.delete(
            f"/api/v1/donations/{self.donation_a.id}/",
            **self._auth_header(self.admin_a),
        )
        self.assertEqual(don_del.status_code, status.HTTP_403_FORBIDDEN)

        # 7. DonationAppointmentViewSet blocks donor reassignment
        appt = DonationAppointment.objects.create(
            donor=self.donor_a,
            blood_bank=self.bank_a,
            scheduled_date=date.today() + timedelta(days=3),
            preferred_slot="09:00-11:00",
            status="REQUESTED",
        )
        appt_patch = self.client.patch(
            f"/api/v1/appointments/{appt.id}/",
            {"blood_bank": str(self.bank_b.id)},
            content_type="application/json",
            **self._auth_header(self.donor_user),
        )
        self.assertEqual(appt_patch.status_code, status.HTTP_403_FORBIDDEN)

        # 8. SystemAlertViewSet blocks bank reassignment and non-sysadmin delete
        alert = SystemAlert.objects.create(
            blood_bank=self.bank_a,
            severity=AlertSeverity.WARNING,
            title="Alpha Alert",
            message="Test",
        )
        alert_patch = self.client.patch(
            f"/api/v1/alerts/{alert.id}/",
            {"blood_bank": str(self.bank_b.id)},
            content_type="application/json",
            **self._auth_header(self.admin_a),
        )
        self.assertEqual(alert_patch.status_code, status.HTTP_403_FORBIDDEN)
        alert_del = self.client.delete(
            f"/api/v1/alerts/{alert.id}/",
            **self._auth_header(self.admin_a),
        )
        self.assertEqual(alert_del.status_code, status.HTTP_403_FORBIDDEN)

        # 9. BloodRequisitionViewSet blocks editing COMPLETED requisition
        done_req = BloodRequisition.objects.create(
            hospital=self.hospital_a,
            target_blood_bank=self.bank_a,
            requested_by=self.hosp_user,
            requisition_number="REQ-S1-DONE",
            patient_token="PAT-S1-003",
            required_by=self.now + timedelta(days=1),
            urgency=UrgencyLevel.ROUTINE,
            status=RequisitionStatus.COMPLETED,
        )
        req_patch = self.client.patch(
            f"/api/v1/requisitions/{done_req.id}/",
            {"notes": "Changed"},
            content_type="application/json",
            **self._auth_header(self.hosp_user),
        )
        self.assertEqual(req_patch.status_code, status.HTTP_403_FORBIDDEN)

        # 10. StorageUnitViewSet.log_temperature rejects NaN
        temp_resp = self.client.post(
            f"/api/v1/storage-units/{self.storage_a.id}/log-temperature/",
            {"temperature_c": "NaN"},
            content_type="application/json",
            **self._auth_header(self.admin_a),
        )
        self.assertEqual(temp_resp.status_code, status.HTTP_400_BAD_REQUEST)

        # 11. SHAPExplanationLogViewSet tenant isolation
        SHAPExplanationLog.objects.create(
            explainer_type="TREE_EXPLAINER",
            blood_bank_ref=str(self.bank_a.id),
            blood_group="O+",
            component_code="PRBC",
            horizon_day=1,
            base_value=1.0,
            predicted_value=2.0,
            top_features=[],
            scenario_params={},
            created_by=self.admin_a,
        )
        shap_b = self.client.get(
            "/api/v1/analytics/shap-logs/", **self._auth_header(self.admin_b)
        )
        self.assertEqual(shap_b.status_code, status.HTTP_200_OK)
        results = shap_b.data.get("results", shap_b.data)
        self.assertEqual(len(results), 0)

        # 12. IndividualExplainabilityView rejects cross-bank UUID
        explain_b = self.client.get(
            f"/api/v1/analytics/explainability/individual/?blood_bank_id={self.bank_a.id}",
            **self._auth_header(self.admin_b),
        )
        self.assertEqual(explain_b.status_code, status.HTTP_403_FORBIDDEN)

    def test_csv_formula_injection_sanitization_and_expired_report_filter(self):
        self.assertEqual(sanitize_csv_cell("=CMD|' /C calc'!A0"), "'=CMD|' /C calc'!A0")
        self.assertEqual(sanitize_csv_cell("+1+1"), "'+1+1")
        self.assertEqual(sanitize_csv_cell("-2+3"), "'-2+3")
        self.assertEqual(sanitize_csv_cell("@SUM(1,2)"), "'@SUM(1,2)")
        self.assertEqual(sanitize_csv_cell("\t=1"), "'\t=1")
        self.assertEqual(sanitize_csv_cell("\r=1"), "'\r=1")
        self.assertEqual(sanitize_csv_cell("-12.5"), "-12.5")
        self.assertEqual(sanitize_csv_cell(42), 42)
        self.assertEqual(sanitize_csv_cell(3.14), 3.14)
        self.assertIsNone(sanitize_csv_cell(None))

        resp = render_csv_response("wastage", ["reason"], [{"reason": "=1+1"}])
        rows = list(csv.DictReader(io.StringIO(resp.content.decode("utf-8"))))
        self.assertEqual(rows[0]["reason"], "'=1+1")

        # Expired report must exclude ISSUED_PATIENT / TRANSFERRED / DISCARDED_BIOHAZARD even if expiry passed
        past_exp = self.now - timedelta(days=5)
        u_exp = self._create_unit("S1-RPT-EXP", unit_status=UnitStatus.EXPIRED)
        u_iss = self._create_unit("S1-RPT-ISS", unit_status=UnitStatus.ISSUED_PATIENT)
        u_trf = self._create_unit("S1-RPT-TRF", unit_status=UnitStatus.TRANSFERRED)
        u_dis = self._create_unit("S1-RPT-DIS", unit_status=UnitStatus.DISCARDED_BIOHAZARD)
        BloodUnit.objects.filter(id__in=[u_exp.id, u_iss.id, u_trf.id, u_dis.id]).update(
            expiry_date=past_exp
        )
        _, _, report_rows = build_report("expired", self.admin_a, blood_bank=self.bank_a)
        barcodes = {r["unit_barcode"] for r in report_rows}
        self.assertIn("S1-RPT-EXP", barcodes)
        self.assertNotIn("S1-RPT-ISS", barcodes)
        self.assertNotIn("S1-RPT-TRF", barcodes)
        self.assertNotIn("S1-RPT-DIS", barcodes)

    # =========================================================================
    # GROUP E: ML & XAI domain bounds and component stock reconciliation
    # =========================================================================

    def test_shap_dengue_epidemic_index_clamped_to_training_domain(self):
        from ml.explainability.shap_explainer import BloodDemandShapExplainer

        explainer = BloodDemandShapExplainer()
        captured_raw = []
        original_scale = explainer._scale_raw_vec

        def spy_scale(raw_vec):
            captured_raw.append(raw_vec.copy())
            return original_scale(raw_vec)

        with mock.patch.object(explainer, "_scale_raw_vec", side_effect=spy_scale):
            explainer.explain_scenario(
                blood_bank_id="BB-METRO-01",
                blood_group="O+",
                blood_component="PLATELETS",
                horizon_day=1,
                dengue_surge=True,
                model_type="xgboost",
            )
        self.assertEqual(len(captured_raw), 1)
        dengue_val = float(captured_raw[0][explainer.col_to_idx["dengue_epidemic_index"]])
        self.assertGreaterEqual(dengue_val, 0.0)
        self.assertLessEqual(dengue_val, 1.0)

    def test_demand_prediction_live_supply_counts_prbc_only(self):
        self._create_unit("S1-ML-PRBC", comp=self.prbc, storage=self.storage_a)
        self._create_unit("S1-ML-FFP", comp=self.ffp, storage=self.storage_a)
        self._create_unit("S1-ML-PLT", comp=self.plt, storage=self.storage_a)

        result = DemandPredictionService.get_predictions(
            blood_bank_id=str(self.bank_a.id),
            horizon_days=7,
            model_type="xgboost",
            persist=False,
        )
        o_pos_rows = [
            row for row in result["group_breakdown"]
            if row["blood_group"] == BloodGroup.O_POSITIVE
        ]
        self.assertEqual(len(o_pos_rows), 1)
        self.assertEqual(o_pos_rows[0]["supply"], 1)
