"""
Audit Test Suite: Concurrency, Inventory Integrity, Double-Allocation Prevention,
Biological Compatibility, Expiry Enforcement, and Cold-Chain Safety.
"""

import uuid
import threading
from datetime import datetime, date, timezone, timedelta
from django.test import TransactionTestCase
from django.core.exceptions import ValidationError

from common.models import (
    UserRole, BloodGroup, ComponentType, UnitStatus,
    UrgencyLevel, AlertSeverity, TransferStatus, TestResult
)
from hospitals.models import BloodBank, Hospital, StorageUnit
from donors.models import Donor
from donations.models import DonationRecord
from inventory.models import BloodComponentType, BloodUnit, BloodInventory, InfectiousTestRecord, DiscardLog
from inventory.services import InventoryService
from blood_requests.models import BloodRequisition, RequisitionItem, FulfillmentLog
from blood_requests.services import RequisitionService
from blood_transfers.models import BloodTransfer, BloodTransferItem, TransferDispatch, ColdChainLog
from blood_transfers.services import TransferService
from users.services import UserService


class ConcurrencyAndInventoryIntegrityAuditTestCase(TransactionTestCase):
    """
    TransactionTestCase allows testing actual multi-threaded DB transactions and row-level locking.
    """

    def setUp(self):
        self.now = datetime.now(timezone.utc)

        # 1. Setup Blood Component Types
        self.comp_prbc, _ = BloodComponentType.objects.get_or_create(
            code=ComponentType.PACKED_RED_BLOOD_CELLS,
            defaults={
                "name": "Packed Red Blood Cells (PRBC)",
                "shelf_life_days": 42,
                "storage_temp_min": 2.0,
                "storage_temp_max": 6.0,
                "requires_agitation": False
            }
        )
        self.comp_ffp, _ = BloodComponentType.objects.get_or_create(
            code=ComponentType.FRESH_FROZEN_PLASMA,
            defaults={
                "name": "Fresh Frozen Plasma (FFP)",
                "shelf_life_days": 365,
                "storage_temp_min": -40.0,
                "storage_temp_max": -18.0,
                "requires_agitation": False
            }
        )
        self.comp_plt, _ = BloodComponentType.objects.get_or_create(
            code=ComponentType.PLATELET_CONCENTRATE,
            defaults={
                "name": "Platelet Concentrate",
                "shelf_life_days": 5,
                "storage_temp_min": 20.0,
                "storage_temp_max": 24.0,
                "requires_agitation": True
            }
        )

        # 2. Setup Blood Banks
        self.bank_metro = BloodBank.objects.create(
            name="Metro Central Blood Bank",
            license_number=f"LIC-M-{uuid.uuid4().hex[:6].upper()}",
            contact_email="metro@bloodbank.org",
            contact_phone="+91-11-20000101",
            address_line="100 Metro Ave",
            city="New Delhi",
            state="Delhi",
            postal_code="110001",
            latitude=28.6139,
            longitude=77.2090
        )
        self.bank_heritage = BloodBank.objects.create(
            name="Heritage Regional Blood Center",
            license_number=f"LIC-H-{uuid.uuid4().hex[:6].upper()}",
            contact_email="heritage@bloodbank.org",
            contact_phone="+91-11-20000102",
            address_line="200 Heritage Blvd",
            city="Rohini",
            state="Delhi",
            postal_code="110085",
            latitude=28.7041,
            longitude=77.1025
        )

        # 3. Setup Hospital
        self.hospital = Hospital.objects.create(
            name="City Emergency Hospital",
            license_number=f"LIC-HOSP-{uuid.uuid4().hex[:6].upper()}",
            trauma_level=1,
            contact_phone="+91-11-20000103",
            address_line="300 Hospital Rd",
            latitude=28.6200,
            longitude=77.2100
        )

        # 4. Storage Units
        self.storage_m = StorageUnit.objects.create(
            blood_bank=self.bank_metro,
            unit_name="Metro Cooler 01",
            target_temp_min=2.0,
            target_temp_max=6.0,
            capacity_units=100,
            is_operational=True
        )
        self.storage_h = StorageUnit.objects.create(
            blood_bank=self.bank_heritage,
            unit_name="Heritage Cooler 01",
            target_temp_min=2.0,
            target_temp_max=6.0,
            capacity_units=100,
            is_operational=True
        )

        # 5. Staff and Donors
        self.officer_metro = UserService.register_user(
            username=f"dr_metro_{uuid.uuid4().hex[:6]}",
            email="dr.metro@bloodbank.org",
            password="Password123!",
            role=UserRole.BANK_ADMIN,
            blood_bank=self.bank_metro
        )
        self.officer_heritage = UserService.register_user(
            username=f"dr_heritage_{uuid.uuid4().hex[:6]}",
            email="dr.heritage@bloodbank.org",
            password="Password123!",
            role=UserRole.BANK_ADMIN,
            blood_bank=self.bank_heritage
        )

        self.donor = Donor.objects.create(
            first_name="Ramesh",
            last_name="Kumar",
            national_id=f"NID-{uuid.uuid4().hex[:6].upper()}",
            date_of_birth=date(1992, 4, 15),
            gender="MALE",
            blood_group=BloodGroup.O_NEGATIVE
        )
        self.donation = DonationRecord.objects.create(
            donation_number=f"DN-{uuid.uuid4().hex[:8].upper()}",
            donor=self.donor,
            blood_bank=self.bank_metro,
            phlebotomist=self.officer_metro,
            volume_ml=450,
            donation_type="VOLUNTARY"
        )

    def _create_unit(self, bank, group, comp, status_val=UnitStatus.AVAILABLE, days_to_expiry=30, tti_safe=True):
        unit = BloodUnit.objects.create(
            donation_record=self.donation,
            blood_bank=bank,
            storage_unit=self.storage_m if bank == self.bank_metro else self.storage_h,
            unit_barcode=f"UNIT-{uuid.uuid4().hex[:8].upper()}",
            blood_group=group,
            component_type=comp,
            collection_date=self.now - timedelta(days=2),
            expiry_date=self.now + timedelta(days=days_to_expiry),
            volume_ml=300,
            status=status_val
        )
        if tti_safe:
            InfectiousTestRecord.objects.create(
                blood_unit=unit,
                tested_by=self.officer_metro,
                hiv_test=TestResult.NON_REACTIVE,
                hbsag_test=TestResult.NON_REACTIVE,
                hcv_test=TestResult.NON_REACTIVE,
                syphilis_test=TestResult.NON_REACTIVE,
                malaria_test=TestResult.NON_REACTIVE,
                overall_safe=True
            )
        InventoryService.sync_inventory_aggregate(bank, group, comp)
        return unit

    def test_concurrent_allocation_prevents_double_allocation(self):
        """
        AUDIT: Concurrency & Double-Allocation Prevention.
        Simulates two concurrent requisition fulfillments attempting to allocate the
        EXACT SAME single physical blood unit simultaneously.
        Verifies select_for_update() serializes access: exactly ONE succeeds,
        the other is rejected with ValidationError, and zero duplicate allocation occurs.
        """
        # Create 1 single available unit of O- PRBC
        target_unit = self._create_unit(
            bank=self.bank_metro,
            group=BloodGroup.O_NEGATIVE,
            comp=self.comp_prbc,
            status_val=UnitStatus.AVAILABLE,
            days_to_expiry=30
        )

        # Create 2 separate requisitions from hospital
        req1 = BloodRequisition.objects.create(
            requisition_number=f"REQ-{uuid.uuid4().hex[:6].upper()}",
            hospital=self.hospital,
            target_blood_bank=self.bank_metro,
            patient_token="TOKEN-PATIENT-ALPHA",
            urgency=UrgencyLevel.EMERGENCY_CODE_RED,
            status="PENDING",
            required_by=self.now + timedelta(hours=2)
        )
        item1 = RequisitionItem.objects.create(
            requisition=req1,
            blood_group=BloodGroup.O_NEGATIVE,
            component_type=self.comp_prbc,
            units_requested=1
        )

        req2 = BloodRequisition.objects.create(
            requisition_number=f"REQ-{uuid.uuid4().hex[:6].upper()}",
            hospital=self.hospital,
            target_blood_bank=self.bank_metro,
            patient_token="TOKEN-PATIENT-BETA",
            urgency=UrgencyLevel.EMERGENCY_CODE_RED,
            status="PENDING",
            required_by=self.now + timedelta(hours=2)
        )
        item2 = RequisitionItem.objects.create(
            requisition=req2,
            blood_group=BloodGroup.O_NEGATIVE,
            component_type=self.comp_prbc,
            units_requested=1
        )

        results = []
        errors = []

        def attempt_allocate(item):
            from django.db import connection
            try:
                log = RequisitionService.allocate_unit_to_item(
                    item=item,
                    unit=target_unit,
                    allocated_by=self.officer_metro
                )
                results.append(log)
            except ValidationError as e:
                errors.append(str(e))
            finally:
                connection.close()

        t1 = threading.Thread(target=attempt_allocate, args=(item1,))
        t2 = threading.Thread(target=attempt_allocate, args=(item2,))

        t1.start()
        t2.start()
        t1.join()
        t2.join()

        # Exactly 1 thread must succeed
        self.assertEqual(len(results), 1, "Concurrency violation: Expected exactly 1 successful allocation.")
        # Exactly 1 thread must receive ValidationError
        self.assertEqual(len(errors), 1, "Concurrency violation: Expected exactly 1 rejected allocation.")
        self.assertIn("not in AVAILABLE status", errors[0])

        # Verify database state
        target_unit.refresh_from_db()
        self.assertEqual(target_unit.status, UnitStatus.RESERVED)
        self.assertEqual(FulfillmentLog.objects.filter(blood_unit=target_unit).count(), 1)

    def test_cannot_allocate_expired_or_quarantined_units(self):
        """
        AUDIT: Clinical Expiry & Safety Enforcement.
        Attempts to allocate expired or quarantined units must fail with ValidationError.
        """
        # Expired unit
        expired_unit = self._create_unit(
            bank=self.bank_metro,
            group=BloodGroup.O_NEGATIVE,
            comp=self.comp_prbc,
            status_val=UnitStatus.AVAILABLE,
            days_to_expiry=-3  # expired 3 days ago
        )
        # Quarantined unit
        quarantine_unit = self._create_unit(
            bank=self.bank_metro,
            group=BloodGroup.O_NEGATIVE,
            comp=self.comp_prbc,
            status_val=UnitStatus.QUARANTINE,
            days_to_expiry=30
        )

        req = BloodRequisition.objects.create(
            requisition_number=f"REQ-{uuid.uuid4().hex[:6].upper()}",
            hospital=self.hospital,
            target_blood_bank=self.bank_metro,
            patient_token="TOKEN-PATIENT-SAFE",
            urgency=UrgencyLevel.ROUTINE,
            status="PENDING",
            required_by=self.now + timedelta(hours=4)
        )
        item = RequisitionItem.objects.create(
            requisition=req,
            blood_group=BloodGroup.O_NEGATIVE,
            component_type=self.comp_prbc,
            units_requested=1
        )

        # 1. Expired allocation rejected with ValidationError
        with self.assertRaises(ValidationError) as ctx_exp:
            RequisitionService.allocate_unit_to_item(item, expired_unit, self.officer_metro)
        self.assertIn("expired", str(ctx_exp.exception).lower())

        # Sweep expired units officially transitions it to EXPIRED
        InventoryService.sweep_expired_units(self.bank_metro)
        expired_unit.refresh_from_db()
        self.assertEqual(expired_unit.status, UnitStatus.EXPIRED)

        # 2. Quarantined allocation rejected
        with self.assertRaises(ValidationError) as ctx_quar:
            RequisitionService.allocate_unit_to_item(item, quarantine_unit, self.officer_metro)
        self.assertIn("not in AVAILABLE status", str(ctx_quar.exception))

    def test_biological_compatibility_matrix_enforcement(self):
        """
        AUDIT: Biological & Immunological Transfusion Rules.
        1. PRBC: O- recipient cannot receive A+ unit (ABO incompatible).
        2. PRBC: AB+ recipient CAN receive O- unit (Universal Donor).
        3. FFP: AB plasma is compatible with all recipient groups.
        4. FFP: O plasma CANNOT be given to A+ recipient.
        """
        req_o_neg = BloodRequisition.objects.create(
            requisition_number=f"REQ-{uuid.uuid4().hex[:6].upper()}",
            hospital=self.hospital,
            target_blood_bank=self.bank_metro,
            patient_token="TOKEN-PATIENT-O-NEG",
            urgency=UrgencyLevel.URGENT,
            required_by=self.now + timedelta(hours=2)
        )
        item_o_prbc = RequisitionItem.objects.create(
            requisition=req_o_neg,
            blood_group=BloodGroup.O_NEGATIVE,
            component_type=self.comp_prbc,
            units_requested=1
        )

        # Incompatible donor: A+ PRBC
        unit_a_pos = self._create_unit(self.bank_metro, BloodGroup.A_POSITIVE, self.comp_prbc)

        # Must raise ValidationError for incompatible PRBC
        with self.assertRaises(ValidationError) as ctx_incomp:
            RequisitionService.allocate_unit_to_item(item_o_prbc, unit_a_pos, self.officer_metro)
        self.assertIn("Incompatible blood group", str(ctx_incomp.exception))

        # Compatible donor: Universal O- PRBC given to AB+ recipient
        req_ab_pos = BloodRequisition.objects.create(
            requisition_number=f"REQ-{uuid.uuid4().hex[:6].upper()}",
            hospital=self.hospital,
            target_blood_bank=self.bank_metro,
            patient_token="TOKEN-PATIENT-AB-POS",
            urgency=UrgencyLevel.URGENT,
            required_by=self.now + timedelta(hours=2)
        )
        item_ab_prbc = RequisitionItem.objects.create(
            requisition=req_ab_pos,
            blood_group=BloodGroup.AB_POSITIVE,
            component_type=self.comp_prbc,
            units_requested=1
        )
        unit_o_neg = self._create_unit(self.bank_metro, BloodGroup.O_NEGATIVE, self.comp_prbc)
        log = RequisitionService.allocate_unit_to_item(item_ab_prbc, unit_o_neg, self.officer_metro)
        self.assertIsNotNone(log)

        # FFP Transfusion Rules:
        # A+ patient receiving O plasma -> INCOMPATIBLE (anti-A in O plasma will hemolyze patient RBCs)
        unit_o_plasma = self._create_unit(self.bank_metro, BloodGroup.O_POSITIVE, self.comp_ffp)
        is_comp = RequisitionService.check_clinical_compatibility(unit_o_plasma, BloodGroup.A_POSITIVE, ComponentType.FRESH_FROZEN_PLASMA)
        self.assertFalse(is_comp, "Clinical safety error: O plasma must not be declared compatible for A+ recipient.")

        # AB plasma to A+ patient -> COMPATIBLE (universal plasma donor)
        unit_ab_plasma = self._create_unit(self.bank_metro, BloodGroup.AB_POSITIVE, self.comp_ffp)
        is_comp_ab = RequisitionService.check_clinical_compatibility(unit_ab_plasma, BloodGroup.A_POSITIVE, ComponentType.FRESH_FROZEN_PLASMA)
        self.assertTrue(is_comp_ab, "Clinical rule error: AB plasma must be compatible for A+ recipient.")

    def test_inter_bank_cold_chain_breach_auto_discards_units(self):
        """
        AUDIT: Cold-Chain Telemetry & Adverse Event Handling.
        When blood units arrive at the destination bank with a breached temperature
        (e.g., 14.5°C for PRBC, safe range 2-10°C), they must be AUTOMATICALLY
        transitioned to DISCARDED_BIOHAZARD and NEVER added to available stock.
        """
        # Supplying bank (Heritage) has 2 units of O- PRBC
        unit1 = self._create_unit(self.bank_heritage, BloodGroup.O_NEGATIVE, self.comp_prbc, status_val=UnitStatus.AVAILABLE)
        unit2 = self._create_unit(self.bank_heritage, BloodGroup.O_NEGATIVE, self.comp_prbc, status_val=UnitStatus.AVAILABLE)

        transfer = BloodTransfer.objects.create(
            transfer_number=f"TRF-{uuid.uuid4().hex[:6].upper()}",
            requesting_bank=self.bank_metro,
            supplying_bank=self.bank_heritage,
            blood_group=BloodGroup.O_NEGATIVE,
            component_type=self.comp_prbc,
            units_requested=2,
            priority=UrgencyLevel.URGENT,
            status=TransferStatus.REQUESTED
        )

        # Authorize and reserve
        TransferService.supplier_authorize_and_reserve(
            transfer=transfer,
            officer=self.officer_heritage,
            units_approved=2,
            crossmatch_acknowledged=True
        )

        # Confirm, package, and dispatch
        TransferService.requester_confirm_transfer(transfer, self.officer_metro)
        TransferService.package_transfer(transfer, self.officer_heritage)
        dispatch = TransferService.dispatch_transfer(
            transfer=transfer,
            container_code="CONTAINER-COOL-99",
            courier_name="ColdChain Express",
            courier_contact="+91-9876500000",
            dispatch_temp=4.0,
            officer=self.officer_heritage
        )

        # Simulate arrival with severe thermal breach: 15.0°C
        TransferService.verify_and_complete_transfer(
            transfer=transfer,
            officer=self.officer_metro,
            arrival_temp=15.0,
            inspection_notes="Insulation failure. Container warm upon arrival."
        )

        transfer.refresh_from_db()
        self.assertEqual(transfer.status, TransferStatus.REJECTED_ON_ARRIVAL)

        unit1.refresh_from_db()
        unit2.refresh_from_db()

        # Both units MUST be quarantined as DISCARDED_BIOHAZARD
        self.assertEqual(unit1.status, UnitStatus.DISCARDED_BIOHAZARD)
        self.assertEqual(unit2.status, UnitStatus.DISCARDED_BIOHAZARD)

        # DiscardLogs must be registered
        self.assertTrue(DiscardLog.objects.filter(blood_unit=unit1).exists())
        self.assertTrue(DiscardLog.objects.filter(blood_unit=unit2).exists())

        # Receiving bank Metro MUST have 0 available units from this transfer
        agg_metro = InventoryService.sync_inventory_aggregate(self.bank_metro, BloodGroup.O_NEGATIVE, self.comp_prbc)
        self.assertEqual(agg_metro.available_units, 0)

    def test_transfer_cancellation_releases_reserved_stock(self):
        """
        AUDIT: Inventory Reservation Rollback on Cancellation.
        When a transfer is cancelled prior to dispatch, reserved blood units
        must be unlocked back to AVAILABLE status and aggregate inventory resynced.
        """
        unit = self._create_unit(self.bank_heritage, BloodGroup.O_NEGATIVE, self.comp_prbc, status_val=UnitStatus.AVAILABLE)

        transfer = BloodTransfer.objects.create(
            transfer_number=f"TRF-CANC-{uuid.uuid4().hex[:6].upper()}",
            requesting_bank=self.bank_metro,
            supplying_bank=self.bank_heritage,
            blood_group=BloodGroup.O_NEGATIVE,
            component_type=self.comp_prbc,
            units_requested=1,
            priority=UrgencyLevel.ROUTINE,
            status=TransferStatus.REQUESTED
        )

        TransferService.supplier_authorize_and_reserve(
            transfer=transfer,
            officer=self.officer_heritage,
            units_approved=1,
            crossmatch_acknowledged=True
        )

        unit.refresh_from_db()
        self.assertEqual(unit.status, UnitStatus.RESERVED)

        # Cancel transfer
        TransferService.cancel_transfer(
            transfer=transfer,
            officer=self.officer_metro,
            cancellation_reason="Patient condition stabilized; transfer unneeded."
        )

        unit.refresh_from_db()
        self.assertEqual(unit.status, UnitStatus.AVAILABLE)

        # Aggregate inventory must reflect unit is available again
        agg = InventoryService.sync_inventory_aggregate(self.bank_heritage, BloodGroup.O_NEGATIVE, self.comp_prbc)
        self.assertEqual(agg.available_units, 1)
        self.assertEqual(agg.reserved_units, 0)
