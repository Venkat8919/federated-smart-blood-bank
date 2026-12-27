"""
Clinical Safety Audit Regression Suite: Fail-Closed TTI Screening & Reactive Immutability.

Covers verified clinical safety defects and end-to-end guards:
1. Untested units (tti_test=None) and incomplete/non-final/tampered TTI records cannot pass
   allocation, dispatch, completion, or release validation in blood_requests/services.py.
2. Untested units and incomplete/non-final/tampered TTI records are excluded from surplus,
   recommendations, reservation, packaging, dispatch, and receipt acceptance in
   blood_transfers/services.py.
3. PENDING, INDETERMINATE, NON_REACTIVE, and REACTIVE (from CONFIRMED_POSITIVE) results
   cannot downgrade or overwrite existing reactive/confirmed-positive TTI markers in
   inventory/services.py, API endpoints, or model clean()/save().
4. State-machine transitions, BloodUnit.is_tti_cleared / is_allocatable, aggregate counts,
   inventory ?is_available=true filter, and donation/donor summary serializers fail closed.
5. Valid request, transfer, and inventory workflows remain intact.
"""

import uuid
from datetime import date, datetime, timedelta, timezone

from django.core.exceptions import ValidationError
from django.test import TestCase, override_settings
from rest_framework import status
from rest_framework.test import APIClient

from blood_requests.models import BloodRequisition, FulfillmentLog, RequisitionItem
from blood_requests.services import RequisitionService
from blood_transfers.models import BloodBankLocation, BloodTransfer, BloodTransferItem
from blood_transfers.services import TransferService
from common.models import (
    BloodGroup,
    ComponentType,
    RequisitionStatus,
    TestResult,
    TransferStatus,
    UnitStatus,
    UrgencyLevel,
    UserRole,
)
from donations.models import DonationRecord
from donations.serializers import DonationRecordSerializer
from donors.models import Donor
from hospitals.models import BloodBank, Hospital, StorageUnit
from inventory.models import (
    BloodComponentType,
    BloodInventory,
    BloodUnit,
    DiscardLog,
    InfectiousTestRecord,
    InventoryAuditLog,
    MANDATORY_TTI_FIELDS,
)
from inventory.services import InventoryService
from users.models import CustomUser
from users.services import UserService


@override_settings(PASSWORD_HASHERS=["django.contrib.auth.hashers.MD5PasswordHasher"])
class ClinicalSafetyTTIAuditTestCase(TestCase):
    def setUp(self):
        self.suffix = uuid.uuid4().hex[:6].upper()
        self.now = datetime.now(timezone.utc)

        self.prbc, _ = BloodComponentType.objects.get_or_create(
            code=ComponentType.PACKED_RED_BLOOD_CELLS,
            defaults={
                "name": "Packed Red Blood Cells (PRBC)",
                "shelf_life_days": 42,
                "storage_temp_min": 2.0,
                "storage_temp_max": 6.0,
                "requires_agitation": False,
            },
        )

        self.bank_a = BloodBank.objects.create(
            name=f"Safety Bank A {self.suffix}",
            license_number=f"LIC-SFA-{self.suffix}",
            address_line="1 Safety Way",
            city="Bengaluru",
            state="Karnataka",
            postal_code="560001",
            contact_email=f"banka-{self.suffix}@safety.test",
            contact_phone="9000000001",
            latitude=12.9716,
            longitude=77.5946,
            is_active=True,
        )
        self.bank_b = BloodBank.objects.create(
            name=f"Safety Bank B {self.suffix}",
            license_number=f"LIC-SFB-{self.suffix}",
            address_line="2 Safety Way",
            city="Mysuru",
            state="Karnataka",
            postal_code="570001",
            contact_email=f"bankb-{self.suffix}@safety.test",
            contact_phone="9000000002",
            latitude=12.2958,
            longitude=76.6394,
            is_active=True,
        )
        BloodBankLocation.objects.create(
            blood_bank=self.bank_a,
            address_line="1 Safety Way",
            city="Bengaluru",
            state="Karnataka",
            postal_code="560001",
            latitude=12.9716,
            longitude=77.5946,
            service_radius_km=250,
            max_transit_time_hours=6.0,
            is_interbank_sharing_enabled=True,
        )
        BloodBankLocation.objects.create(
            blood_bank=self.bank_b,
            address_line="2 Safety Way",
            city="Mysuru",
            state="Karnataka",
            postal_code="570001",
            latitude=12.2958,
            longitude=76.6394,
            service_radius_km=250,
            max_transit_time_hours=6.0,
            is_interbank_sharing_enabled=True,
        )

        self.storage_a = StorageUnit.objects.create(
            blood_bank=self.bank_a,
            unit_name=f"Cooler A {self.suffix}",
            target_temp_min=2.0,
            target_temp_max=6.0,
            capacity_units=100,
        )
        self.storage_b = StorageUnit.objects.create(
            blood_bank=self.bank_b,
            unit_name=f"Cooler B {self.suffix}",
            target_temp_min=2.0,
            target_temp_max=6.0,
            capacity_units=100,
        )
        self.hospital_a = Hospital.objects.create(
            name=f"Safety Hospital {self.suffix}",
            license_number=f"HSP-SF-{self.suffix}",
            trauma_level=1,
            latitude=12.9720,
            longitude=77.5950,
            contact_phone="9000000003",
            address_line="3 Safety Road",
            is_active=True,
        )

        self.staff_a = CustomUser.objects.create_user(
            username=f"sfa_{self.suffix}",
            email=f"sfa-{self.suffix}@safety.test",
            password="SafePassword!123",
            role=UserRole.BANK_STAFF,
            blood_bank=self.bank_a,
        )
        self.staff_b = CustomUser.objects.create_user(
            username=f"sfb_{self.suffix}",
            email=f"sfb-{self.suffix}@safety.test",
            password="SafePassword!123",
            role=UserRole.BANK_STAFF,
            blood_bank=self.bank_b,
        )
        self.hosp_user = CustomUser.objects.create_user(
            username=f"sfh_{self.suffix}",
            email=f"sfh-{self.suffix}@safety.test",
            password="SafePassword!123",
            role=UserRole.HOSPITAL_STAFF,
            hospital=self.hospital_a,
        )
        self.donor_user = CustomUser.objects.create_user(
            username=f"sfd_{self.suffix}",
            email=f"sfd-{self.suffix}@safety.test",
            password="SafePassword!123",
            role=UserRole.DONOR,
        )

        self.donor_a = self._create_donor("A", user=self.donor_user)
        self.donor_b = self._create_donor("B")

    def _client_for(self, user):
        client = APIClient()
        tokens = UserService.get_tokens_for_user(user)
        client.credentials(HTTP_AUTHORIZATION=f"Bearer {tokens['access']}")
        return client

    def _create_donor(self, tag, blood_group=BloodGroup.O_POSITIVE, user=None):
        return Donor.objects.create(
            user=user,
            first_name=f"Donor{tag}",
            last_name="Safety",
            national_id=f"NAT-SF-{tag}-{uuid.uuid4().hex[:8].upper()}",
            date_of_birth=date(1992, 5, 10),
            gender="MALE",
            blood_group=blood_group,
            registered_bank=self.bank_a,
        )

    def _create_donation(self, bank, donor=None):
        return DonationRecord.objects.create(
            donation_number=f"DIN-SF-{uuid.uuid4().hex[:8].upper()}",
            donor=donor or self._create_donor("D"),
            blood_bank=bank,
            phlebotomist=self.staff_a if bank == self.bank_a else self.staff_b,
            volume_ml=450,
            donation_type="VOLUNTARY",
        )

    def _create_unit(
        self,
        bank=None,
        blood_group=BloodGroup.O_POSITIVE,
        unit_status=UnitStatus.AVAILABLE,
        days_to_expiry=30,
        donation=None,
        tti_mode="none",
        tamper_overall_safe_true=False,
    ):
        """
        tti_mode:
          - "none": no InfectiousTestRecord (tti_test=None)
          - "safe": all 5 markers NON_REACTIVE, overall_safe=True
          - "safe_flag_false": all 5 markers NON_REACTIVE, overall_safe=False
          - "pending": hiv_test=PENDING, others NON_REACTIVE
          - "indeterminate": malaria_test=INDETERMINATE, others NON_REACTIVE
          - "reactive": hcv_test=REACTIVE, others NON_REACTIVE
          - "confirmed_positive": hiv_test=CONFIRMED_POSITIVE, others NON_REACTIVE
          - "empty_marker": syphilis_test="", others NON_REACTIVE
        """
        target_bank = bank or self.bank_a
        don = donation or self._create_donation(target_bank)
        unit = BloodUnit.objects.create(
            unit_barcode=f"SF-{uuid.uuid4().hex[:8].upper()}",
            donation_record=don,
            blood_bank=target_bank,
            storage_unit=self.storage_a if target_bank == self.bank_a else self.storage_b,
            component_type=self.prbc,
            blood_group=blood_group,
            volume_ml=300,
            status=unit_status,
            collection_date=self.now - timedelta(days=1),
            expiry_date=self.now + timedelta(days=days_to_expiry),
        )
        if tti_mode != "none":
            markers = {f: TestResult.NON_REACTIVE for f in MANDATORY_TTI_FIELDS}
            overall = True
            if tti_mode == "safe_flag_false":
                overall = False
            elif tti_mode == "pending":
                markers["hiv_test"] = TestResult.PENDING
                overall = False
            elif tti_mode == "indeterminate":
                markers["malaria_test"] = TestResult.INDETERMINATE
                overall = False
            elif tti_mode == "reactive":
                markers["hcv_test"] = TestResult.REACTIVE
                overall = False
            elif tti_mode == "confirmed_positive":
                markers["hiv_test"] = TestResult.CONFIRMED_POSITIVE
                overall = False
            elif tti_mode == "empty_marker":
                markers["syphilis_test"] = ""
                overall = False
            rec = InfectiousTestRecord.objects.create(
                blood_unit=unit,
                tested_by=self.staff_a if target_bank == self.bank_a else self.staff_b,
                overall_safe=overall,
                **markers,
            )
            if tamper_overall_safe_true:
                # Simulate corrupted/bypassed DB row where overall_safe=True contradicts marker value.
                InfectiousTestRecord.objects.filter(pk=rec.pk).update(overall_safe=True)
        return unit

    def _create_requisition_item(self, blood_group=BloodGroup.O_POSITIVE, units_requested=1):
        req = BloodRequisition.objects.create(
            requisition_number=f"REQ-SF-{uuid.uuid4().hex[:8].upper()}",
            hospital=self.hospital_a,
            target_blood_bank=self.bank_a,
            requested_by=self.hosp_user,
            patient_token="PT-SF-001",
            urgency=UrgencyLevel.URGENT,
            status=RequisitionStatus.APPROVED,
            required_by=self.now + timedelta(hours=6),
        )
        item = RequisitionItem.objects.create(
            requisition=req,
            blood_group=blood_group,
            component_type=self.prbc,
            units_requested=units_requested,
        )
        return req, item

    def _create_transfer(self, blood_group=BloodGroup.O_POSITIVE, units_requested=1):
        return TransferService.initiate_transfer(
            requesting_bank=self.bank_a,
            supplying_bank=self.bank_b,
            blood_group=blood_group,
            component_type=self.prbc,
            units_requested=units_requested,
            priority=UrgencyLevel.URGENT,
            requester_officer=self.staff_a,
            clinical_justification="Clinical safety audit test",
        )

    # =========================================================================
    # DEFECT 1: blood_requests/services.py fail-closed TTI validation
    # =========================================================================

    def test_request_allocation_rejects_untested_and_all_invalid_tti_states(self):
        invalid_cases = [
            ("none", False),
            ("pending", False),
            ("pending", True),
            ("indeterminate", False),
            ("indeterminate", True),
            ("reactive", False),
            ("reactive", True),
            ("confirmed_positive", False),
            ("empty_marker", True),
            ("safe_flag_false", False),
        ]
        client_a = self._client_for(self.staff_a)

        for tti_mode, tamper in invalid_cases:
            with self.subTest(tti_mode=tti_mode, tamper=tamper):
                unit = self._create_unit(tti_mode=tti_mode, tamper_overall_safe_true=tamper)
                req, item = self._create_requisition_item()

                with self.assertRaises(ValidationError):
                    RequisitionService.allocate_unit_to_item(item, unit, self.staff_a)

                resp = client_a.post(
                    f"/api/v1/requisition-items/{item.id}/allocate_unit/",
                    {"blood_unit": str(unit.id)},
                    format="json",
                )
                self.assertEqual(resp.status_code, status.HTTP_400_BAD_REQUEST)

                unit.refresh_from_db()
                item.refresh_from_db()
                req.refresh_from_db()
                self.assertEqual(unit.status, UnitStatus.AVAILABLE)
                self.assertEqual(item.units_allocated, 0)
                self.assertEqual(req.status, RequisitionStatus.APPROVED)
                self.assertFalse(FulfillmentLog.objects.filter(blood_unit=unit).exists())

    def test_request_dispatch_complete_and_cancel_fail_closed_if_tti_invalidated(self):
        # 1. Dispatch blocks when reserved unit loses TTI record
        unit_d = self._create_unit(tti_mode="safe")
        req_d, item_d = self._create_requisition_item()
        RequisitionService.allocate_unit_to_item(item_d, unit_d, self.staff_a)
        InfectiousTestRecord.objects.filter(blood_unit=unit_d).delete()

        with self.assertRaises(ValidationError):
            RequisitionService.dispatch_requisition(req_d, self.staff_a)
        req_d.refresh_from_db()
        unit_d.refresh_from_db()
        self.assertEqual(req_d.status, RequisitionStatus.ALLOCATED)
        self.assertEqual(unit_d.status, UnitStatus.RESERVED)

        # 2. Dispatch blocks when allocated unit was discarded after allocation
        unit_q = self._create_unit(tti_mode="safe")
        req_q, item_q = self._create_requisition_item()
        RequisitionService.allocate_unit_to_item(item_q, unit_q, self.staff_a)
        BloodUnit.objects.filter(pk=unit_q.pk).update(status=UnitStatus.DISCARDED_BIOHAZARD)

        with self.assertRaises(ValidationError):
            RequisitionService.dispatch_requisition(req_q, self.staff_a)
        req_q.refresh_from_db()
        self.assertEqual(req_q.status, RequisitionStatus.ALLOCATED)

        # 3. Complete blocks when IN_TRANSIT unit has tampered PENDING marker + overall_safe=True
        unit_c = self._create_unit(tti_mode="safe")
        req_c, item_c = self._create_requisition_item()
        RequisitionService.allocate_unit_to_item(item_c, unit_c, self.staff_a)
        RequisitionService.dispatch_requisition(req_c, self.staff_a)
        InfectiousTestRecord.objects.filter(blood_unit=unit_c).update(
            hiv_test=TestResult.PENDING, overall_safe=True
        )

        with self.assertRaises(ValidationError):
            RequisitionService.complete_requisition(req_c, self.hosp_user)
        req_c.refresh_from_db()
        unit_c.refresh_from_db()
        self.assertEqual(req_c.status, RequisitionStatus.IN_TRANSIT)
        self.assertEqual(unit_c.status, UnitStatus.IN_TRANSIT)

        # 4. Cancel holds reserved unit with missing TTI in QUARANTINE instead of AVAILABLE
        RequisitionService.cancel_requisition(req_d, self.hosp_user, "Cancelled after TTI loss")
        unit_d.refresh_from_db()
        self.assertEqual(unit_d.status, UnitStatus.QUARANTINE)
        self.assertTrue(
            InventoryAuditLog.objects.filter(
                blood_unit=unit_d, action="TTI_QUARANTINE_HOLD", new_status=UnitStatus.QUARANTINE
            ).exists()
        )

    def test_valid_requisition_workflow_preserved(self):
        # Compatible O- PRBC unit allocated to A+ request
        unit = self._create_unit(blood_group=BloodGroup.O_NEGATIVE, tti_mode="safe")
        req, item = self._create_requisition_item(blood_group=BloodGroup.A_POSITIVE)

        log = RequisitionService.allocate_unit_to_item(item, unit, self.staff_a)
        self.assertIsNotNone(log)
        RequisitionService.dispatch_requisition(req, self.staff_a)
        RequisitionService.complete_requisition(req, self.hosp_user)

        req.refresh_from_db()
        unit.refresh_from_db()
        self.assertEqual(req.status, RequisitionStatus.COMPLETED)
        self.assertEqual(unit.status, UnitStatus.ISSUED_PATIENT)

        # Valid cancel restores cleared reserved unit back to AVAILABLE
        unit2 = self._create_unit(tti_mode="safe")
        req2, item2 = self._create_requisition_item()
        RequisitionService.allocate_unit_to_item(item2, unit2, self.staff_a)
        RequisitionService.cancel_requisition(req2, self.hosp_user, "Postponed")
        unit2.refresh_from_db()
        self.assertEqual(unit2.status, UnitStatus.AVAILABLE)

    # =========================================================================
    # DEFECT 2: blood_transfers/services.py fail-closed TTI validation
    # =========================================================================

    def test_transfer_surplus_recommendations_and_reservation_exclude_untested_and_invalid_tti(self):
        for mode, tamper in [
            ("none", False),
            ("pending", False),
            ("pending", True),
            ("indeterminate", False),
            ("indeterminate", True),
            ("reactive", False),
            ("confirmed_positive", False),
            ("empty_marker", True),
            ("safe_flag_false", False),
        ]:
            self._create_unit(bank=self.bank_b, tti_mode=mode, tamper_overall_safe_true=tamper)

        self.assertEqual(TransferService.identify_surplus(blood_bank=self.bank_b), [])
        self.assertEqual(
            TransferService.generate_transfer_recommendations(
                requesting_bank=self.bank_a,
                blood_group=BloodGroup.O_POSITIVE,
                component_type=self.prbc,
                units_requested=1,
            ),
            [],
        )

        trf = self._create_transfer(units_requested=1)
        with self.assertRaises(ValidationError):
            TransferService.supplier_authorize_and_reserve(
                trf, self.staff_b, 1, crossmatch_acknowledged=True
            )
        client_b = self._client_for(self.staff_b)
        resp = client_b.post(
            f"/api/v1/transfers/{trf.id}/supplier_approve/",
            {"units_approved": 1, "crossmatch_acknowledged": True},
            format="json",
        )
        self.assertEqual(resp.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertEqual(BloodTransferItem.objects.filter(transfer=trf).count(), 0)

        # Add exactly 1 cleared compatible unit (O-): surplus, recommendations, and reservation
        # must count ONLY that 1 cleared unit and reject requests for 2.
        cleared_unit = self._create_unit(
            bank=self.bank_b, blood_group=BloodGroup.O_NEGATIVE, tti_mode="safe"
        )
        surplus = TransferService.identify_surplus(blood_bank=self.bank_b, safety_stock_buffer=0)
        self.assertEqual(len(surplus), 1)
        self.assertEqual(surplus[0]["blood_group"], BloodGroup.O_NEGATIVE)
        self.assertEqual(surplus[0]["available_quantity"], 1)

        recs = TransferService.generate_transfer_recommendations(
            requesting_bank=self.bank_a,
            blood_group=BloodGroup.O_POSITIVE,
            component_type=self.prbc,
            units_requested=1,
        )
        self.assertEqual(len(recs), 1)
        self.assertEqual(recs[0]["eligible_units_available"], 1)

        trf_two = self._create_transfer(units_requested=2)
        with self.assertRaises(ValidationError):
            TransferService.supplier_authorize_and_reserve(
                trf_two, self.staff_b, 2, crossmatch_acknowledged=True
            )

        approved = TransferService.supplier_authorize_and_reserve(
            trf, self.staff_b, 1, crossmatch_acknowledged=True
        )
        self.assertEqual(approved.status, TransferStatus.SUPPLIER_APPROVED)
        reserved_ids = list(trf.items.values_list("blood_unit_id", flat=True))
        self.assertEqual(reserved_ids, [cleared_unit.id])

    def test_transfer_package_dispatch_receipt_and_cancel_fail_closed(self):
        # 1. Package fails closed if TTI removed after reservation
        u1 = self._create_unit(bank=self.bank_b, tti_mode="safe")
        t1 = self._create_transfer(units_requested=1)
        TransferService.supplier_authorize_and_reserve(t1, self.staff_b, 1, crossmatch_acknowledged=True)
        TransferService.requester_confirm_transfer(t1, self.staff_a)
        InfectiousTestRecord.objects.filter(blood_unit=u1).delete()

        with self.assertRaises(ValidationError):
            TransferService.package_transfer(t1, self.staff_b)
        t1.refresh_from_db()
        self.assertEqual(t1.status, TransferStatus.REQUESTER_CONFIRMED)

        # Cancel holds uncleared reserved unit in QUARANTINE
        TransferService.cancel_transfer(t1, self.staff_b, "TTI record missing")
        u1.refresh_from_db()
        self.assertEqual(u1.status, UnitStatus.QUARANTINE)

        # 2. Dispatch fails closed if TTI tampered after packaging
        u2 = self._create_unit(bank=self.bank_b, tti_mode="safe")
        t2 = self._create_transfer(units_requested=1)
        TransferService.supplier_authorize_and_reserve(t2, self.staff_b, 1, crossmatch_acknowledged=True)
        TransferService.requester_confirm_transfer(t2, self.staff_a)
        TransferService.package_transfer(t2, self.staff_b)
        InfectiousTestRecord.objects.filter(blood_unit=u2).update(
            hcv_test=TestResult.INDETERMINATE, overall_safe=True
        )

        with self.assertRaises(ValidationError):
            TransferService.dispatch_transfer(t2, "BOX-SF-2", "MedCourier", "100", 4.0, self.staff_b)
        t2.refresh_from_db()
        u2.refresh_from_db()
        self.assertEqual(t2.status, TransferStatus.PACKAGED)
        self.assertEqual(u2.status, UnitStatus.RESERVED)

        # 3. Receipt acceptance (cold-chain intact) fails closed if TTI deleted in transit
        u3 = self._create_unit(bank=self.bank_b, tti_mode="safe")
        t3 = self._create_transfer(units_requested=1)
        TransferService.supplier_authorize_and_reserve(t3, self.staff_b, 1, crossmatch_acknowledged=True)
        TransferService.requester_confirm_transfer(t3, self.staff_a)
        TransferService.package_transfer(t3, self.staff_b)
        TransferService.dispatch_transfer(t3, "BOX-SF-3", "MedCourier", "100", 4.0, self.staff_b)
        InfectiousTestRecord.objects.filter(blood_unit=u3).delete()

        with self.assertRaises(ValidationError):
            TransferService.verify_and_complete_transfer(
                t3, self.staff_a, arrival_temp=4.2, target_storage_unit=self.storage_a
            )
        t3.refresh_from_db()
        u3.refresh_from_db()
        self.assertEqual(t3.status, TransferStatus.IN_TRANSIT)
        self.assertEqual(u3.blood_bank_id, self.bank_b.id)
        self.assertEqual(u3.status, UnitStatus.IN_TRANSIT)

        # Cold-chain breach STILL discards the unit as biohazard even with missing TTI
        rejected = TransferService.verify_and_complete_transfer(
            t3, self.staff_a, arrival_temp=18.0, target_storage_unit=self.storage_a
        )
        self.assertEqual(rejected.status, TransferStatus.REJECTED_ON_ARRIVAL)
        u3.refresh_from_db()
        self.assertEqual(u3.status, UnitStatus.DISCARDED_BIOHAZARD)

    def test_valid_transfer_workflow_and_cancel_restores_cleared_unit(self):
        unit = self._create_unit(bank=self.bank_b, tti_mode="safe")
        trf = self._create_transfer(units_requested=1)
        TransferService.supplier_authorize_and_reserve(trf, self.staff_b, 1, crossmatch_acknowledged=True)
        TransferService.requester_confirm_transfer(trf, self.staff_a)
        TransferService.package_transfer(trf, self.staff_b)
        TransferService.dispatch_transfer(trf, "BOX-OK-1", "MedCourier", "100", 4.0, self.staff_b)
        done = TransferService.verify_and_complete_transfer(
            trf, self.staff_a, arrival_temp=4.5, target_storage_unit=self.storage_a
        )
        self.assertEqual(done.status, TransferStatus.DELIVERED_VERIFIED)
        unit.refresh_from_db()
        self.assertEqual(unit.blood_bank_id, self.bank_a.id)
        self.assertEqual(unit.status, UnitStatus.AVAILABLE)

        # Valid pre-dispatch cancel restores cleared unit to AVAILABLE
        trf_cancel = self._create_transfer(units_requested=1)
        unit2 = self._create_unit(bank=self.bank_b, tti_mode="safe")
        TransferService.supplier_authorize_and_reserve(
            trf_cancel, self.staff_b, 1, crossmatch_acknowledged=True
        )
        TransferService.cancel_transfer(trf_cancel, self.staff_b, "No longer needed")
        unit2.refresh_from_db()
        self.assertEqual(unit2.status, UnitStatus.AVAILABLE)

    # =========================================================================
    # DEFECT 3: inventory/services.py reactive overwrite / downgrade prevention
    # =========================================================================

    def test_pending_and_indeterminate_cannot_overwrite_reactive_record(self):
        unit = self._create_unit(unit_status=UnitStatus.QUARANTINE, tti_mode="none")
        rec = InventoryService.record_tti_panel(
            unit=unit,
            tested_by=self.staff_a,
            hiv=TestResult.REACTIVE,
            hbsag=TestResult.NON_REACTIVE,
            hcv=TestResult.NON_REACTIVE,
            syphilis=TestResult.NON_REACTIVE,
            malaria=TestResult.NON_REACTIVE,
        )
        self.assertFalse(rec.overall_safe)
        unit.refresh_from_db()
        self.assertEqual(unit.status, UnitStatus.DISCARDED_BIOHAZARD)
        self.assertTrue(DiscardLog.objects.filter(blood_unit=unit).exists())

        client_a = self._client_for(self.staff_a)
        downgrade_attempts = [
            # Direct downgrade to PENDING
            (TestResult.PENDING, TestResult.NON_REACTIVE, TestResult.NON_REACTIVE, TestResult.NON_REACTIVE, TestResult.NON_REACTIVE),
            # Direct downgrade to INDETERMINATE
            (TestResult.INDETERMINATE, TestResult.NON_REACTIVE, TestResult.NON_REACTIVE, TestResult.NON_REACTIVE, TestResult.NON_REACTIVE),
            # Direct downgrade to NON_REACTIVE
            (TestResult.NON_REACTIVE, TestResult.NON_REACTIVE, TestResult.NON_REACTIVE, TestResult.NON_REACTIVE, TestResult.NON_REACTIVE),
            # Mixed panel: downgrades reactive HIV to PENDING while setting HBsAg REACTIVE
            (TestResult.PENDING, TestResult.REACTIVE, TestResult.NON_REACTIVE, TestResult.NON_REACTIVE, TestResult.NON_REACTIVE),
            # Mixed panel: downgrades reactive HIV to INDETERMINATE while setting HBsAg CONFIRMED_POSITIVE
            (TestResult.INDETERMINATE, TestResult.CONFIRMED_POSITIVE, TestResult.NON_REACTIVE, TestResult.NON_REACTIVE, TestResult.NON_REACTIVE),
        ]
        for hiv, hbsag, hcv, syphilis, malaria in downgrade_attempts:
            with self.subTest(hiv=hiv, hbsag=hbsag):
                with self.assertRaises(ValidationError):
                    InventoryService.record_tti_panel(
                        unit=unit,
                        tested_by=self.staff_a,
                        hiv=hiv,
                        hbsag=hbsag,
                        hcv=hcv,
                        syphilis=syphilis,
                        malaria=malaria,
                    )
                resp = client_a.post(
                    "/api/v1/tti-tests/",
                    {
                        "blood_unit": str(unit.id),
                        "hiv_test": hiv,
                        "hbsag_test": hbsag,
                        "hcv_test": hcv,
                        "syphilis_test": syphilis,
                        "malaria_test": malaria,
                    },
                    format="json",
                )
                self.assertEqual(resp.status_code, status.HTTP_400_BAD_REQUEST)

                rec.refresh_from_db()
                unit.refresh_from_db()
                self.assertEqual(rec.hiv_test, TestResult.REACTIVE)
                self.assertEqual(rec.hbsag_test, TestResult.NON_REACTIVE)
                self.assertFalse(rec.overall_safe)
                self.assertEqual(unit.status, UnitStatus.DISCARDED_BIOHAZARD)

        # PATCH on certified TTI record stays denied (403)
        patch_resp = client_a.patch(
            f"/api/v1/tti-tests/{rec.id}/",
            {"hiv_test": TestResult.PENDING},
            format="json",
        )
        self.assertEqual(patch_resp.status_code, status.HTTP_403_FORBIDDEN)

        # Direct ORM downgrade via save()/clean() is blocked too
        rec.hiv_test = TestResult.INDETERMINATE
        with self.assertRaises(ValidationError):
            rec.full_clean()
        with self.assertRaises(ValidationError):
            rec.save(update_fields=["hiv_test"])
        rec.refresh_from_db()
        self.assertEqual(rec.hiv_test, TestResult.REACTIVE)

        # Valid upgrade: REACTIVE -> CONFIRMED_POSITIVE (and adding second reactive marker)
        upgraded = InventoryService.record_tti_panel(
            unit=unit,
            tested_by=self.staff_a,
            hiv=TestResult.CONFIRMED_POSITIVE,
            hbsag=TestResult.REACTIVE,
            hcv=TestResult.NON_REACTIVE,
            syphilis=TestResult.NON_REACTIVE,
            malaria=TestResult.NON_REACTIVE,
        )
        self.assertEqual(upgraded.hiv_test, TestResult.CONFIRMED_POSITIVE)
        self.assertEqual(upgraded.hbsag_test, TestResult.REACTIVE)
        self.assertFalse(upgraded.overall_safe)

        # Cannot downgrade CONFIRMED_POSITIVE back to REACTIVE, PENDING, INDETERMINATE, or NON_REACTIVE
        for bad_hiv in (
            TestResult.REACTIVE,
            TestResult.PENDING,
            TestResult.INDETERMINATE,
            TestResult.NON_REACTIVE,
        ):
            with self.subTest(confirmed_downgrade_to=bad_hiv):
                with self.assertRaises(ValidationError):
                    InventoryService.record_tti_panel(
                        unit=unit,
                        tested_by=self.staff_a,
                        hiv=bad_hiv,
                        hbsag=TestResult.REACTIVE,
                        hcv=TestResult.NON_REACTIVE,
                        syphilis=TestResult.NON_REACTIVE,
                        malaria=TestResult.NON_REACTIVE,
                    )
        upgraded.refresh_from_db()
        self.assertEqual(upgraded.hiv_test, TestResult.CONFIRMED_POSITIVE)

    def test_valid_tti_progression_incomplete_api_payload_and_expired_rollback(self):
        client_a = self._client_for(self.staff_a)
        unit = self._create_unit(unit_status=UnitStatus.QUARANTINE, tti_mode="none")

        # Incomplete API payload (missing malaria_test) rejected with 400
        incomplete_resp = client_a.post(
            "/api/v1/tti-tests/",
            {
                "blood_unit": str(unit.id),
                "hiv_test": TestResult.NON_REACTIVE,
                "hbsag_test": TestResult.NON_REACTIVE,
                "hcv_test": TestResult.NON_REACTIVE,
                "syphilis_test": TestResult.NON_REACTIVE,
            },
            format="json",
        )
        self.assertEqual(incomplete_resp.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertFalse(InfectiousTestRecord.objects.filter(blood_unit=unit).exists())

        # PENDING -> INDETERMINATE -> all NON_REACTIVE clears unit to AVAILABLE
        r1 = InventoryService.record_tti_panel(
            unit, self.staff_a, TestResult.PENDING, TestResult.NON_REACTIVE,
            TestResult.NON_REACTIVE, TestResult.NON_REACTIVE, TestResult.NON_REACTIVE,
        )
        self.assertFalse(r1.overall_safe)
        unit.refresh_from_db()
        self.assertEqual(unit.status, UnitStatus.QUARANTINE)

        r2 = InventoryService.record_tti_panel(
            unit, self.staff_a, TestResult.INDETERMINATE, TestResult.NON_REACTIVE,
            TestResult.NON_REACTIVE, TestResult.NON_REACTIVE, TestResult.NON_REACTIVE,
        )
        self.assertFalse(r2.overall_safe)
        unit.refresh_from_db()
        self.assertEqual(unit.status, UnitStatus.QUARANTINE)

        r3 = InventoryService.record_tti_panel(
            unit, self.staff_a, TestResult.NON_REACTIVE, TestResult.NON_REACTIVE,
            TestResult.NON_REACTIVE, TestResult.NON_REACTIVE, TestResult.NON_REACTIVE,
        )
        self.assertTrue(r3.is_cleared_safe)
        unit.refresh_from_db()
        self.assertEqual(unit.status, UnitStatus.AVAILABLE)

        # Model save() forces overall_safe=False when any marker is non-final (even with update_fields)
        r3.hiv_test = TestResult.PENDING
        r3.save(update_fields=["hiv_test"])
        r3.refresh_from_db()
        self.assertFalse(r3.overall_safe)
        self.assertFalse(r3.is_cleared_safe)

        # Expired QUARANTINE unit cannot be cleared; transaction rolls back TTI record write
        exp_unit = self._create_unit(unit_status=UnitStatus.QUARANTINE, days_to_expiry=-1, tti_mode="none")
        with self.assertRaises(ValidationError):
            InventoryService.record_tti_panel(
                exp_unit, self.staff_a, TestResult.NON_REACTIVE, TestResult.NON_REACTIVE,
                TestResult.NON_REACTIVE, TestResult.NON_REACTIVE, TestResult.NON_REACTIVE,
            )
        self.assertFalse(InfectiousTestRecord.objects.filter(blood_unit=exp_unit).exists())

    # =========================================================================
    # State machine, model properties, aggregates, API filters, serializers
    # =========================================================================

    def test_transition_status_blocks_all_active_targets_without_cleared_tti(self):
        transitions = [
            (UnitStatus.QUARANTINE, UnitStatus.TESTED_SAFE),
            (UnitStatus.QUARANTINE, UnitStatus.AVAILABLE),
            (UnitStatus.TESTED_SAFE, UnitStatus.AVAILABLE),
            (UnitStatus.AVAILABLE, UnitStatus.RESERVED),
            (UnitStatus.AVAILABLE, UnitStatus.IN_TRANSIT),
            (UnitStatus.RESERVED, UnitStatus.AVAILABLE),
            (UnitStatus.RESERVED, UnitStatus.IN_TRANSIT),
            (UnitStatus.RESERVED, UnitStatus.ISSUED_PATIENT),
            (UnitStatus.RESERVED, UnitStatus.TRANSFERRED),
            (UnitStatus.IN_TRANSIT, UnitStatus.AVAILABLE),
            (UnitStatus.IN_TRANSIT, UnitStatus.ISSUED_PATIENT),
            (UnitStatus.IN_TRANSIT, UnitStatus.TRANSFERRED),
        ]
        for start_status, target_status in transitions:
            for tti_mode, tamper in [("none", False), ("pending", True), ("indeterminate", False)]:
                with self.subTest(start=start_status, target=target_status, tti=tti_mode, tamper=tamper):
                    unit = self._create_unit(
                        unit_status=start_status, tti_mode=tti_mode, tamper_overall_safe_true=tamper
                    )
                    with self.assertRaises(ValidationError):
                        InventoryService.transition_status(
                            unit, target_status, self.staff_a, "Should fail closed"
                        )
                    unit.refresh_from_db()
                    self.assertEqual(unit.status, start_status)

    def test_properties_aggregates_inventory_filter_and_summary_serializers_fail_closed(self):
        don = self._create_donation(self.bank_a, donor=self.donor_a)
        u_untested = self._create_unit(donation=don, tti_mode="none")
        u_tampered = self._create_unit(donation=don, tti_mode="pending", tamper_overall_safe_true=True)
        u_cleared = self._create_unit(donation=don, tti_mode="safe")

        self.assertFalse(u_untested.is_tti_cleared)
        self.assertFalse(u_untested.is_allocatable)
        self.assertFalse(u_tampered.is_tti_cleared)
        self.assertFalse(u_tampered.is_allocatable)
        self.assertTrue(u_cleared.is_tti_cleared)
        self.assertTrue(u_cleared.is_allocatable)

        # Aggregate counts only cleared unit as available; uncleared held in quarantine
        InventoryService.sync_inventory_aggregate(self.bank_a, BloodGroup.O_POSITIVE, self.prbc)
        agg = BloodInventory.objects.get(
            blood_bank=self.bank_a, blood_group=BloodGroup.O_POSITIVE, component_type=self.prbc
        )
        self.assertEqual(agg.available_units, 1)
        self.assertEqual(agg.quarantine_units, 2)
        self.assertEqual(agg.total_units, 3)

        # GET /api/v1/inventory/?is_available=true returns only cleared unit
        client_a = self._client_for(self.staff_a)
        resp = client_a.get("/api/v1/inventory/?is_available=true")
        self.assertEqual(resp.status_code, status.HTTP_200_OK)
        returned_ids = {row["id"] for row in resp.json()["results"]}
        self.assertEqual(returned_ids, {str(u_cleared.id)})

        # DonationRecordSerializer & donor my-history must NOT claim cleared
        self.assertEqual(DonationRecordSerializer(don).data["tti_status"], "REACTIVE_OR_UNSAFE")
        client_donor = self._client_for(self.donor_user)
        hist = client_donor.get("/api/v1/donors/my-history/")
        self.assertEqual(hist.status_code, status.HTTP_200_OK)
        self.assertEqual(hist.json()["results"][0]["status"], "SCREENING_IN_PROGRESS")
