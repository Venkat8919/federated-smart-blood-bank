"""
Inter-Bank Blood Sharing Integration & API Test Suite.
Validates:
1. Shortage Reporting & Regional Surplus Identification
2. Decision Support System (DSS) Multi-Factor TFI Ranking & Feasibility
3. Multi-Party Handshake & Human Authorization Workflow (Requester MO, Supplier MO)
4. Atomic Unit Reservation & Concurrency Control (select_for_update)
5. Packaging, Dispatch, and In-Transit Cold-Chain Telemetry
6. Arrival Verification & Atomic Cross-Bank Inventory Transfer
7. Edge Case: Cold-Chain Breach Failure & Automatic Biohazard Discard
8. Edge Case: Supplier Rejection with Mandatory Clinical Justification
9. Edge Case: Transfer Cancellation & Safe Inventory Rollback
10. Edge Case: Strict Exclusion of Expired and Quarantine Units
"""

import os
import sys
import uuid
from datetime import datetime, timezone, timedelta, date
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent
BACKEND_DIR = ROOT_DIR / "backend"

sys.path.insert(0, str(BACKEND_DIR))
os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings")

import django
django.setup()

from django.test import TestCase, Client
from rest_framework import status
from users.services import UserService
from common.models import (
    UserRole, BloodGroup, ComponentType, UnitStatus,
    UrgencyLevel, TransferStatus, TestResult, AlertSeverity
)
from hospitals.models import BloodBank, StorageUnit
from donors.models import Donor
from donations.models import DonationRecord
from inventory.models import (
    BloodComponentType, BloodUnit, BloodInventory,
    InfectiousTestRecord, InventoryAuditLog, DiscardLog
)
from inventory.services import InventoryService
from blood_transfers.models import (
    BloodBankLocation, ShortageReport, BloodTransfer,
    BloodTransferItem, TransferApproval, TransferDispatch, ColdChainLog
)
from blood_transfers.services import TransferService
from notifications.models import SystemAlert


class InterBankBloodSharingTestCase(TestCase):
    """
    Comprehensive test suite covering the entire Inter-Bank Blood Sharing workflow and edge cases.
    """

    def setUp(self):
        self.client = Client()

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
        # Bank A: Requesting Bank (Bengaluru)
        self.bank_a = BloodBank.objects.create(
            name="Apex Central Blood Bank",
            license_number=f"LIC-APEX-{uuid.uuid4().hex[:4].upper()}",
            contact_email="apex@bloodbank.org",
            contact_phone="+91-9123456780",
            address_line="100 MG Road",
            city="Bengaluru",
            state="Karnataka",
            postal_code="560001",
            latitude=12.9716,
            longitude=77.5946
        )
        self.loc_a = BloodBankLocation.objects.create(
            blood_bank=self.bank_a,
            address_line="100 MG Road",
            city="Bengaluru",
            state="Karnataka",
            postal_code="560001",
            latitude=12.9716,
            longitude=77.5946,
            service_radius_km=150
        )
        self.storage_a = StorageUnit.objects.create(
            blood_bank=self.bank_a,
            unit_name="Apex Cooler 01",
            target_temp_min=2.0,
            target_temp_max=6.0,
            capacity_units=150,
            is_operational=True
        )

        # Bank B: Supplying Bank (Mysuru ~140 km from Bengaluru)
        self.bank_b = BloodBank.objects.create(
            name="Heritage Regional Blood Bank",
            license_number=f"LIC-HERITAGE-{uuid.uuid4().hex[:4].upper()}",
            contact_email="heritage@bloodbank.org",
            contact_phone="+91-9123456781",
            address_line="50 Palace Road",
            city="Mysuru",
            state="Karnataka",
            postal_code="570001",
            latitude=12.2958,
            longitude=76.6394
        )
        self.loc_b = BloodBankLocation.objects.create(
            blood_bank=self.bank_b,
            address_line="50 Palace Road",
            city="Mysuru",
            state="Karnataka",
            postal_code="570001",
            latitude=12.2958,
            longitude=76.6394,
            service_radius_km=200
        )
        self.storage_b = StorageUnit.objects.create(
            blood_bank=self.bank_b,
            unit_name="Heritage Cooler 01",
            target_temp_min=2.0,
            target_temp_max=6.0,
            capacity_units=200,
            is_operational=True
        )

        # 3. Setup Medical Officers & Staff
        self.officer_a = UserService.register_user(
            username=f"dr_sharma_{uuid.uuid4().hex[:4]}",
            email="sharma@apexbank.org",
            password="Password123!",
            role=UserRole.BANK_ADMIN,
            blood_bank=self.bank_a
        )
        self.officer_b = UserService.register_user(
            username=f"dr_patil_{uuid.uuid4().hex[:4]}",
            email="patil@heritagebank.org",
            password="Password123!",
            role=UserRole.BANK_ADMIN,
            blood_bank=self.bank_b
        )

        self.token_a = UserService.get_tokens_for_user(self.officer_a)["access"]
        self.token_b = UserService.get_tokens_for_user(self.officer_b)["access"]

        # 4. Donor & Base Donation Record for Supplying Bank
        self.donor_b = Donor.objects.create(
            first_name="Ravi",
            last_name="Shankar",
            national_id=f"NID-{uuid.uuid4().hex[:8].upper()}",
            date_of_birth=date(1992, 5, 10),
            gender="MALE",
            blood_group=BloodGroup.O_NEGATIVE,
            last_donation_date=date.today() - timedelta(days=90)
        )
        self.donation_b = DonationRecord.objects.create(
            donation_number=f"DIN-{uuid.uuid4().hex[:8].upper()}",
            donor=self.donor_b,
            blood_bank=self.bank_b,
            phlebotomist=self.officer_b,
            volume_ml=450,
            donation_type="VOLUNTARY"
        )

    def _auth(self, token):
        return {"HTTP_AUTHORIZATION": f"Bearer {token}"}

    def _create_unit(self, bank, group, comp, status_val, days_to_expiry=30, tti_safe=True):
        """Helper to create unit with TTI panel and sync aggregate."""
        now = datetime.now(timezone.utc)
        unit = BloodUnit.objects.create(
            donation_record=self.donation_b,
            blood_bank=bank,
            storage_unit=self.storage_b if bank == self.bank_b else self.storage_a,
            unit_barcode=f"UNIT-{uuid.uuid4().hex[:8].upper()}",
            blood_group=group,
            component_type=comp,
            collection_date=now - timedelta(days=2),
            expiry_date=now + timedelta(days=days_to_expiry),
            volume_ml=300,
            status=status_val
        )
        if tti_safe:
            InfectiousTestRecord.objects.create(
                blood_unit=unit,
                tested_by=self.officer_b,
                hiv_test=TestResult.NON_REACTIVE,
                hbsag_test=TestResult.NON_REACTIVE,
                hcv_test=TestResult.NON_REACTIVE,
                syphilis_test=TestResult.NON_REACTIVE,
                malaria_test=TestResult.NON_REACTIVE,
                overall_safe=True
            )
        InventoryService.sync_inventory_aggregate(bank, group, comp)
        return unit

    # =========================================================================
    # TEST SUITE
    # =========================================================================

    def test_01_shortage_reporting_and_alert_generation(self):
        """Verify blood bank reporting shortage creates record and emits critical alert."""
        resp = self.client.post(
            "/api/v1/shortages/",
            data={
                "blood_bank": str(self.bank_a.id),
                "blood_group": BloodGroup.O_NEGATIVE,
                "component_type": str(self.comp_prbc.id),
                "units_needed": 2,
                "urgency": UrgencyLevel.EMERGENCY_CODE_RED,
                "clinical_reason": "Severe multi-vehicle collision trauma in ER."
            },
            content_type="application/json",
            **self._auth(self.token_a)
        )
        self.assertEqual(resp.status_code, status.HTTP_201_CREATED)
        data = resp.json()
        self.assertEqual(data["units_needed"], 2)
        self.assertEqual(data["urgency"], UrgencyLevel.EMERGENCY_CODE_RED)
        self.assertTrue(data["is_active"])

        # Verify SystemAlert created
        alert_exists = SystemAlert.objects.filter(
            blood_bank=self.bank_a,
            severity=AlertSeverity.CRITICAL
        ).exists()
        self.assertTrue(alert_exists)

    def test_02_surplus_identification_excludes_expired_and_quarantine(self):
        """Verify surplus scan counts ONLY available, tested, unexpired units."""
        # 2 available PRBC units in Bank B
        self._create_unit(self.bank_b, BloodGroup.A_POSITIVE, self.comp_prbc, UnitStatus.AVAILABLE, days_to_expiry=25)
        self._create_unit(self.bank_b, BloodGroup.A_POSITIVE, self.comp_prbc, UnitStatus.AVAILABLE, days_to_expiry=20)
        # 1 expired unit
        self._create_unit(self.bank_b, BloodGroup.A_POSITIVE, self.comp_prbc, UnitStatus.EXPIRED, days_to_expiry=-2)
        # 1 quarantine unit
        self._create_unit(self.bank_b, BloodGroup.A_POSITIVE, self.comp_prbc, UnitStatus.QUARANTINE, days_to_expiry=35, tti_safe=False)

        resp = self.client.get(
            f"/api/v1/transfers/surplus/?blood_bank={self.bank_b.id}",
            **self._auth(self.token_b)
        )
        self.assertEqual(resp.status_code, status.HTTP_200_OK)
        surplus_list = resp.json()["surplus_inventory"]
        a_pos_surplus = [s for s in surplus_list if s["blood_group"] == BloodGroup.A_POSITIVE]
        self.assertEqual(len(a_pos_surplus), 1)
        self.assertEqual(a_pos_surplus[0]["available_quantity"], 2)

    def test_03_dss_transfer_recommendations_and_tfi_calculation(self):
        """Verify DSS evaluates Haversine distance, travel time, compatibility, and TFI."""
        # Bank B has available O_NEGATIVE units (Universal donor, compatible with A_POSITIVE)
        self._create_unit(self.bank_b, BloodGroup.O_NEGATIVE, self.comp_prbc, UnitStatus.AVAILABLE, days_to_expiry=30)
        self._create_unit(self.bank_b, BloodGroup.O_NEGATIVE, self.comp_prbc, UnitStatus.AVAILABLE, days_to_expiry=28)

        resp = self.client.get(
            f"/api/v1/transfers/recommendations/?blood_bank={self.bank_a.id}&blood_group={BloodGroup.A_POSITIVE}&component_type={self.comp_prbc.id}&units_requested=2&urgency=EMERGENCY_CODE_RED",
            **self._auth(self.token_a)
        )
        self.assertEqual(resp.status_code, status.HTTP_200_OK)
        recs = resp.json()["recommendations"]
        self.assertGreaterEqual(len(recs), 1)

        rec = recs[0]
        self.assertEqual(rec["supplying_bank_id"], str(self.bank_b.id))
        self.assertGreater(rec["distance_km"], 100.0)  # ~130-150 km between BLR and Mysuru
        self.assertGreater(rec["estimated_transit_hours"], 2.0)
        self.assertGreater(rec["scores"]["composite_tfi"], 0.5)
        self.assertIn("non-autonomous dss", rec["clinical_decision_support_notice"].lower())

    def test_04_full_transfer_lifecycle_and_atomic_inventory_handoff(self):
        """
        Complete end-to-end multi-party handshake:
        1. Bank A requests 1 unit from Bank B.
        2. Bank B Medical Officer authorizes and atomically reserves unit.
        3. Bank A Medical Officer confirms transfer terms.
        4. Bank B packages and dispatches container with courier.
        5. In-transit cold-chain reading logged.
        6. Bank A receives container at 4°C -> Verified delivery!
        7. Unit's blood_bank updates to Bank A, unit becomes AVAILABLE, aggregates update.
        """
        # 1. Bank B has 1 available unit
        unit = self._create_unit(self.bank_b, BloodGroup.B_POSITIVE, self.comp_prbc, UnitStatus.AVAILABLE, days_to_expiry=30)

        # Initial aggregates check
        agg_b_before = BloodInventory.objects.get(blood_bank=self.bank_b, blood_group=BloodGroup.B_POSITIVE, component_type=self.comp_prbc)
        self.assertEqual(agg_b_before.available_units, 1)

        # 1. Initiate transfer
        transfer = TransferService.initiate_transfer(
            requesting_bank=self.bank_a,
            supplying_bank=self.bank_b,
            blood_group=BloodGroup.B_POSITIVE,
            component_type=self.comp_prbc,
            units_requested=1,
            priority=UrgencyLevel.URGENT,
            requester_officer=self.officer_a,
            clinical_justification="Elective cardiovascular surgery."
        )
        self.assertEqual(transfer.status, TransferStatus.REQUESTED)
        self.assertTrue(TransferApproval.objects.filter(transfer=transfer, stage="REQUEST_INITIATION").exists())

        # 2. Bank B MO authorizes and reserves
        auth_resp = self.client.post(
            f"/api/v1/transfers/{transfer.id}/supplier_approve/",
            data={
                "units_approved": 1,
                "clinical_verification_notes": "Units inspected. Packaging in validated insulated shipper.",
                "crossmatch_acknowledged": True
            },
            content_type="application/json",
            **self._auth(self.token_b)
        )
        self.assertEqual(auth_resp.status_code, status.HTTP_200_OK)

        # Unit should now be RESERVED
        unit.refresh_from_db()
        self.assertEqual(unit.status, UnitStatus.RESERVED)
        self.assertTrue(BloodTransferItem.objects.filter(transfer=transfer, blood_unit=unit, status="RESERVED").exists())

        # Bank B inventory aggregate updated
        agg_b_mid = BloodInventory.objects.get(blood_bank=self.bank_b, blood_group=BloodGroup.B_POSITIVE, component_type=self.comp_prbc)
        self.assertEqual(agg_b_mid.available_units, 0)
        self.assertEqual(agg_b_mid.reserved_units, 1)

        # 3. Bank A MO confirms
        conf_resp = self.client.post(
            f"/api/v1/transfers/{transfer.id}/requester_confirm/",
            data={"comments": "Terms accepted. Fast-track dispatch requested."},
            content_type="application/json",
            **self._auth(self.token_a)
        )
        self.assertEqual(conf_resp.status_code, status.HTTP_200_OK)

        # 4. Packaging
        pack_resp = self.client.post(
            f"/api/v1/transfers/{transfer.id}/package/",
            data={"notes": "Pre-chilled gel packs packed around container."},
            content_type="application/json",
            **self._auth(self.token_b)
        )
        self.assertEqual(pack_resp.status_code, status.HTTP_200_OK)

        # 5. Dispatch
        disp_resp = self.client.post(
            f"/api/v1/transfers/{transfer.id}/dispatch/",
            data={
                "shipping_container_code": "BOX-COOLER-88",
                "courier_service_name": "MediExpress Rapid Courier",
                "courier_contact": "+91-9988776655",
                "dispatch_temperature": 4.2
            },
            content_type="application/json",
            **self._auth(self.token_b)
        )
        self.assertEqual(disp_resp.status_code, status.HTTP_201_CREATED)
        dispatch_id = disp_resp.json()["id"]

        # 6. In-Transit Telemetry
        tele_resp = self.client.post(
            f"/api/v1/dispatches/{dispatch_id}/add_telemetry/",
            data={"temperature": 4.5},
            content_type="application/json",
            **self._auth(self.token_b)
        )
        self.assertEqual(tele_resp.status_code, status.HTTP_201_CREATED)
        self.assertFalse(tele_resp.json()["is_alert"])

        # 7. Arrival Verification (Temp 4.0°C - Cold-chain intact)
        arr_resp = self.client.post(
            f"/api/v1/transfers/{transfer.id}/verify_arrival/",
            data={
                "arrival_temperature": 4.0,
                "target_storage_unit": str(self.storage_a.id),
                "inspection_notes": "Physical seals intact. Vials clear, no hemolysis."
            },
            content_type="application/json",
            **self._auth(self.token_a)
        )
        self.assertEqual(arr_resp.status_code, status.HTTP_200_OK)
        self.assertEqual(arr_resp.json()["status"], TransferStatus.DELIVERED_VERIFIED)

        # 8. VERIFY ATOMIC HANDOFF & INVENTORY SYNC:
        unit.refresh_from_db()
        self.assertEqual(unit.blood_bank_id, self.bank_a.id)  # Transferred to Bank A!
        self.assertEqual(unit.status, UnitStatus.AVAILABLE)    # Available in Bank A!
        self.assertEqual(unit.storage_unit_id, self.storage_a.id)

        # Supplying Bank B inventory aggregate decremented
        agg_b_after = BloodInventory.objects.get(blood_bank=self.bank_b, blood_group=BloodGroup.B_POSITIVE, component_type=self.comp_prbc)
        self.assertEqual(agg_b_after.available_units, 0)
        self.assertEqual(agg_b_after.reserved_units, 0)
        self.assertEqual(agg_b_after.total_units, 0)

        # Requesting Bank A inventory aggregate incremented
        agg_a_after = BloodInventory.objects.get(blood_bank=self.bank_a, blood_group=BloodGroup.B_POSITIVE, component_type=self.comp_prbc)
        self.assertEqual(agg_a_after.available_units, 1)
        self.assertEqual(agg_a_after.total_units, 1)

        # Audit log verified
        audit_exists = InventoryAuditLog.objects.filter(
            blood_unit=unit,
            action="TRANSFER_RECEIPT_ACCEPTED"
        ).exists()
        self.assertTrue(audit_exists)

    def test_05_cold_chain_breach_auto_discards_units_as_biohazard(self):
        """Edge Case 1: In-transit thermal excursion causes rejection and auto-discard as biohazard."""
        unit = self._create_unit(self.bank_b, BloodGroup.O_POSITIVE, self.comp_prbc, UnitStatus.AVAILABLE, days_to_expiry=30)
        transfer = TransferService.initiate_transfer(self.bank_a, self.bank_b, BloodGroup.O_POSITIVE, self.comp_prbc, 1, UrgencyLevel.ROUTINE, self.officer_a)
        TransferService.supplier_authorize_and_reserve(transfer, self.officer_b, 1)
        TransferService.requester_confirm_transfer(transfer, self.officer_a)
        TransferService.package_transfer(transfer, self.officer_b)
        TransferService.dispatch_transfer(transfer, "CONTAINER-FAIL-1", "FastCourier", "+91-9999", 4.0, self.officer_b)

        # Arrival inspection with temperature breach: 15.5°C (PRBC max is 10°C)
        resp = self.client.post(
            f"/api/v1/transfers/{transfer.id}/verify_arrival/",
            data={"arrival_temperature": 15.5, "inspection_notes": "Container was warm to touch. Ice packs completely melted."},
            content_type="application/json",
            **self._auth(self.token_a)
        )
        self.assertEqual(resp.status_code, status.HTTP_200_OK)
        self.assertEqual(resp.json()["status"], TransferStatus.REJECTED_ON_ARRIVAL)

        # Unit must be marked DISCARDED_BIOHAZARD and NOT added to Bank A
        unit.refresh_from_db()
        self.assertEqual(unit.status, UnitStatus.DISCARDED_BIOHAZARD)
        self.assertEqual(unit.blood_bank_id, self.bank_b.id)  # Did not transfer ownership
        self.assertTrue(DiscardLog.objects.filter(blood_unit=unit).exists())

        # Bank A available units must be 0
        agg_a = BloodInventory.objects.filter(blood_bank=self.bank_a, blood_group=BloodGroup.O_POSITIVE, component_type=self.comp_prbc).first()
        self.assertTrue(agg_a is None or agg_a.available_units == 0)

        # Critical alert generated
        self.assertTrue(SystemAlert.objects.filter(blood_bank=self.bank_a, severity=AlertSeverity.CRITICAL).exists())

    def test_06_supplier_rejection_workflow(self):
        """Edge Case 2: Supplying Medical Officer declines transfer request with mandatory justification."""
        transfer = TransferService.initiate_transfer(self.bank_a, self.bank_b, BloodGroup.AB_POSITIVE, self.comp_prbc, 1, UrgencyLevel.ROUTINE, self.officer_a)

        resp = self.client.post(
            f"/api/v1/transfers/{transfer.id}/supplier_reject/",
            data={"rejection_reason": "Stock reserved for scheduled local organ transplant surgery."},
            content_type="application/json",
            **self._auth(self.token_b)
        )
        self.assertEqual(resp.status_code, status.HTTP_200_OK)
        transfer.refresh_from_db()
        self.assertEqual(transfer.status, TransferStatus.SUPPLIER_REJECTED)
        self.assertIn("organ transplant", transfer.rejection_reason)

        approval = TransferApproval.objects.get(transfer=transfer, stage="SUPPLIER_AUTHORIZATION")
        self.assertEqual(approval.decision, "REJECTED")

    def test_07_transfer_cancellation_safely_rolls_back_inventory(self):
        """Edge Case 3: Transfer cancellation unlocks reserved units back to AVAILABLE stock."""
        unit = self._create_unit(self.bank_b, BloodGroup.A_NEGATIVE, self.comp_prbc, UnitStatus.AVAILABLE, days_to_expiry=30)
        transfer = TransferService.initiate_transfer(self.bank_a, self.bank_b, BloodGroup.A_NEGATIVE, self.comp_prbc, 1, UrgencyLevel.ROUTINE, self.officer_a)
        TransferService.supplier_authorize_and_reserve(transfer, self.officer_b, 1)

        unit.refresh_from_db()
        self.assertEqual(unit.status, UnitStatus.RESERVED)

        # Cancel transfer before dispatch
        resp = self.client.post(
            f"/api/v1/transfers/{transfer.id}/cancel/",
            data={"cancellation_reason": "Patient stable; transfusion no longer required."},
            content_type="application/json",
            **self._auth(self.token_a)
        )
        self.assertEqual(resp.status_code, status.HTTP_200_OK)
        transfer.refresh_from_db()
        self.assertEqual(transfer.status, TransferStatus.CANCELLED)

        # Unit should be safely rolled back to AVAILABLE
        unit.refresh_from_db()
        self.assertEqual(unit.status, UnitStatus.AVAILABLE)

        # Aggregates restored
        agg_b = BloodInventory.objects.get(blood_bank=self.bank_b, blood_group=BloodGroup.A_NEGATIVE, component_type=self.comp_prbc)
        self.assertEqual(agg_b.available_units, 1)
        self.assertEqual(agg_b.reserved_units, 0)

    def test_08_double_allocation_prevention(self):
        """Edge Case 4: Cannot allocate the same unit to multiple concurrent transfers."""
        unit = self._create_unit(self.bank_b, BloodGroup.B_NEGATIVE, self.comp_prbc, UnitStatus.AVAILABLE, days_to_expiry=30)
        transfer_1 = TransferService.initiate_transfer(self.bank_a, self.bank_b, BloodGroup.B_NEGATIVE, self.comp_prbc, 1, UrgencyLevel.URGENT, self.officer_a)
        transfer_2 = TransferService.initiate_transfer(self.bank_a, self.bank_b, BloodGroup.B_NEGATIVE, self.comp_prbc, 1, UrgencyLevel.URGENT, self.officer_a)

        # Approve Transfer 1 -> Unit gets reserved
        TransferService.supplier_authorize_and_reserve(transfer_1, self.officer_b, 1)

        # Attempt to approve Transfer 2 -> Must fail because only 1 unit existed and is now RESERVED
        with self.assertRaises(Exception):
            TransferService.supplier_authorize_and_reserve(transfer_2, self.officer_b, 1)
