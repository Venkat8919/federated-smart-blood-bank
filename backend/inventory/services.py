"""
Business logic services for blood inventory, TTI safety checks, and atomic state machines.
"""

from datetime import datetime, timezone, timedelta
from typing import Optional
from django.db import transaction
from django.core.exceptions import ValidationError
from inventory.models import (
    BloodUnit, BloodComponentType, BloodInventory,
    InfectiousTestRecord, InventoryAuditLog, DiscardLog
)
from common.models import UnitStatus, TestResult, BloodGroup


ALLOWED_UNIT_TRANSITIONS = {
    UnitStatus.COLLECTED: {
        UnitStatus.QUARANTINE,
        UnitStatus.EXPIRED,
        UnitStatus.DISCARDED_BIOHAZARD,
    },
    UnitStatus.QUARANTINE: {
        UnitStatus.TESTED_SAFE,
        UnitStatus.AVAILABLE,
        UnitStatus.EXPIRED,
        UnitStatus.DISCARDED_BIOHAZARD,
    },
    UnitStatus.TESTED_SAFE: {
        UnitStatus.AVAILABLE,
        UnitStatus.EXPIRED,
        UnitStatus.DISCARDED_BIOHAZARD,
    },
    UnitStatus.AVAILABLE: {
        UnitStatus.AVAILABLE,
        UnitStatus.RESERVED,
        UnitStatus.IN_TRANSIT,
        UnitStatus.EXPIRED,
        UnitStatus.DISCARDED_BIOHAZARD,
    },
    UnitStatus.RESERVED: {
        UnitStatus.AVAILABLE,
        UnitStatus.IN_TRANSIT,
        UnitStatus.ISSUED_PATIENT,
        UnitStatus.TRANSFERRED,
        UnitStatus.EXPIRED,
        UnitStatus.DISCARDED_BIOHAZARD,
    },
    UnitStatus.IN_TRANSIT: {
        UnitStatus.AVAILABLE,
        UnitStatus.ISSUED_PATIENT,
        UnitStatus.TRANSFERRED,
        UnitStatus.EXPIRED,
        UnitStatus.DISCARDED_BIOHAZARD,
    },
    # Terminal states: NO outgoing transitions permitted
    UnitStatus.ISSUED_PATIENT: set(),
    UnitStatus.TRANSFERRED: set(),
    UnitStatus.EXPIRED: set(),
    UnitStatus.DISCARDED_BIOHAZARD: set(),
}

TERMINAL_UNIT_STATUSES = {
    UnitStatus.ISSUED_PATIENT,
    UnitStatus.TRANSFERRED,
    UnitStatus.EXPIRED,
    UnitStatus.DISCARDED_BIOHAZARD,
}


class InventoryService:
    @staticmethod
    def sync_inventory_aggregate(blood_bank, blood_group: str, component_type: BloodComponentType) -> BloodInventory:
        """
        Recalculates real-time aggregate stock for a blood bank, blood group, and component.
        """
        now = datetime.now(timezone.utc)
        units_qs = BloodUnit.objects.filter(
            blood_bank=blood_bank,
            blood_group=blood_group,
            component_type=component_type
        )

        available_count = units_qs.filter(status=UnitStatus.AVAILABLE, expiry_date__gt=now).count()
        reserved_count = units_qs.filter(status=UnitStatus.RESERVED).count()
        quarantine_count = units_qs.filter(status=UnitStatus.QUARANTINE).count()
        expired_count = units_qs.filter(status=UnitStatus.EXPIRED).count()
        total_count = available_count + reserved_count + quarantine_count

        aggregate, _ = BloodInventory.objects.update_or_create(
            blood_bank=blood_bank,
            blood_group=blood_group,
            component_type=component_type,
            defaults={
                "available_units": available_count,
                "reserved_units": reserved_count,
                "quarantine_units": quarantine_count,
                "expired_units": expired_count,
                "total_units": total_count,
            }
        )
        return aggregate

    @staticmethod
    @transaction.atomic
    def create_blood_unit(
        unit_barcode: str,
        donation_record,
        blood_bank,
        component_type: BloodComponentType,
        blood_group: str,
        volume_ml: int,
        storage_unit=None,
        collection_date: Optional[datetime] = None,
        expiry_date: Optional[datetime] = None,
        performed_by=None
    ) -> BloodUnit:
        """
        Creates and registers an individual blood unit with automatic shelf-life calculation.
        """
        if storage_unit and storage_unit.blood_bank_id != blood_bank.id:
            raise ValidationError("Storage unit does not belong to the specified blood bank.")

        if not collection_date:
            collection_date = datetime.now(timezone.utc)

        if not expiry_date:
            expiry_date = collection_date + timedelta(days=component_type.shelf_life_days)

        unit = BloodUnit.objects.create(
            unit_barcode=unit_barcode,
            donation_record=donation_record,
            blood_bank=blood_bank,
            component_type=component_type,
            blood_group=blood_group,
            volume_ml=volume_ml,
            storage_unit=storage_unit,
            status=UnitStatus.QUARANTINE,  # Initial state is strictly Quarantine until TTI screening
            collection_date=collection_date,
            expiry_date=expiry_date
        )

        InventoryAuditLog.objects.create(
            blood_unit=unit,
            performed_by=performed_by,
            action="UNIT_INTAKE",
            previous_status=UnitStatus.COLLECTED,
            new_status=UnitStatus.QUARANTINE,
            reason="Blood unit derived and registered in quarantine storage."
        )

        InventoryService.sync_inventory_aggregate(blood_bank, blood_group, component_type)
        return unit

    @staticmethod
    @transaction.atomic
    def transition_status(unit: BloodUnit, new_status: str, performed_by, reason: str = "") -> BloodUnit:
        """
        Safely transitions unit status inside an atomic transaction enforcing
        strict state-machine rules, TTI clearance gates, expiry checks, and audit logging.
        """
        if new_status not in UnitStatus.values:
            raise ValidationError(f"Invalid unit status '{new_status}'.")

        locked_unit = (
            BloodUnit.objects.select_for_update(of=("self",))
            .select_related("blood_bank", "component_type")
            .get(id=unit.id)
        )
        old_status = locked_unit.status
        now = datetime.now(timezone.utc)

        allowed_targets = ALLOWED_UNIT_TRANSITIONS.get(old_status, set())
        if new_status not in allowed_targets:
            raise ValidationError(
                f"Invalid unit status transition from {old_status} to {new_status}."
            )

        # Prevent reviving expired units into active/allocatable states
        if (
            new_status in (UnitStatus.TESTED_SAFE, UnitStatus.AVAILABLE, UnitStatus.RESERVED)
            and locked_unit.expiry_date <= now
        ):
            raise ValidationError(
                f"Cannot transition expired unit {locked_unit.unit_barcode} to {new_status}."
            )

        # Enforce mandatory negative TTI panel before clearing to TESTED_SAFE or AVAILABLE
        if new_status in (UnitStatus.TESTED_SAFE, UnitStatus.AVAILABLE) and old_status in (
            UnitStatus.COLLECTED,
            UnitStatus.QUARANTINE,
            UnitStatus.TESTED_SAFE,
            UnitStatus.AVAILABLE,
        ):
            tti_record = InfectiousTestRecord.objects.filter(blood_unit=locked_unit).first()
            if not tti_record or not tti_record.overall_safe:
                raise ValidationError(
                    f"Unit {locked_unit.unit_barcode} cannot enter {new_status} without a passed "
                    "non-reactive 5-marker TTI screening panel."
                )

        if old_status != new_status:
            locked_unit.status = new_status
            locked_unit.save(update_fields=["status", "updated_at"])

            InventoryAuditLog.objects.create(
                blood_unit=locked_unit,
                performed_by=performed_by,
                action=f"TRANSITION_{new_status}",
                previous_status=old_status,
                new_status=new_status,
                reason=reason
            )

            InventoryService.sync_inventory_aggregate(
                locked_unit.blood_bank, locked_unit.blood_group, locked_unit.component_type
            )

        return locked_unit

    @staticmethod
    @transaction.atomic
    def record_tti_panel(
        unit: BloodUnit,
        tested_by,
        hiv: str,
        hbsag: str,
        hcv: str,
        syphilis: str,
        malaria: str
    ) -> InfectiousTestRecord:
        """
        Certifies TTI screening results with strict enum validation.
        If any test is REACTIVE or CONFIRMED_POSITIVE:
          - Locks the unit and all non-terminal sibling components from the same donation
            into DISCARDED_BIOHAZARD with idempotent DiscardLogs.
          - Permanently defers the donor to prevent unsafe re-collection.
        """
        marker_map = {
            "hiv_test": hiv,
            "hbsag_test": hbsag,
            "hcv_test": hcv,
            "syphilis_test": syphilis,
            "malaria_test": malaria,
        }
        invalid_markers = {
            name: val for name, val in marker_map.items() if val not in TestResult.values
        }
        if invalid_markers:
            raise ValidationError(
                f"Invalid TTI test result value(s): {invalid_markers}. "
                f"Valid choices: {list(TestResult.values)}"
            )

        locked_unit = (
            BloodUnit.objects.select_for_update(of=("self",))
            .select_related("donation_record__donor", "blood_bank", "component_type")
            .get(id=unit.id)
        )

        tests = list(marker_map.values())
        is_safe = all(t == TestResult.NON_REACTIVE for t in tests)
        is_positive = any(t in [TestResult.REACTIVE, TestResult.CONFIRMED_POSITIVE] for t in tests)

        # Prevent overwriting terminal biohazard/issued/transferred/expired units back to safe/available
        if is_safe and locked_unit.status in TERMINAL_UNIT_STATUSES:
            raise ValidationError(
                f"Cannot mark unit {locked_unit.unit_barcode} as safe/available from terminal status "
                f"{locked_unit.status}."
            )

        record, _ = InfectiousTestRecord.objects.update_or_create(
            blood_unit=locked_unit,
            defaults={
                "tested_by": tested_by,
                "hiv_test": hiv,
                "hbsag_test": hbsag,
                "hcv_test": hcv,
                "syphilis_test": syphilis,
                "malaria_test": malaria,
                "overall_safe": is_safe
            }
        )

        if is_positive:
            if locked_unit.status != UnitStatus.DISCARDED_BIOHAZARD:
                old_status = locked_unit.status
                locked_unit.status = UnitStatus.DISCARDED_BIOHAZARD
                locked_unit.save(update_fields=["status", "updated_at"])
                InventoryAuditLog.objects.create(
                    blood_unit=locked_unit,
                    performed_by=tested_by,
                    action="TRANSITION_DISCARDED_BIOHAZARD",
                    previous_status=old_status,
                    new_status=UnitStatus.DISCARDED_BIOHAZARD,
                    reason="Automatic discard triggered by reactive TTI screening result."
                )
                InventoryService.sync_inventory_aggregate(
                    locked_unit.blood_bank, locked_unit.blood_group, locked_unit.component_type
                )
            DiscardLog.objects.get_or_create(
                blood_unit=locked_unit,
                defaults={
                    "discarded_by": tested_by,
                    "reason": "TTI_REACTIVE_POSITIVE",
                    "disposal_method": "AUTOCLAVE_INCINERATION_BIOHAZARD",
                },
            )

            # Auto-discard any non-terminal sibling components derived from the same donation
            sibling_units = (
                BloodUnit.objects.select_for_update(of=("self",))
                .filter(donation_record_id=locked_unit.donation_record_id)
                .exclude(id=locked_unit.id)
                .exclude(status__in=TERMINAL_UNIT_STATUSES)
            )
            for sibling in sibling_units:
                sib_old_status = sibling.status
                sibling.status = UnitStatus.DISCARDED_BIOHAZARD
                sibling.save(update_fields=["status", "updated_at"])
                InventoryAuditLog.objects.create(
                    blood_unit=sibling,
                    performed_by=tested_by,
                    action="TRANSITION_DISCARDED_BIOHAZARD",
                    previous_status=sib_old_status,
                    new_status=UnitStatus.DISCARDED_BIOHAZARD,
                    reason=(
                        f"Co-discarded: sibling component {locked_unit.unit_barcode} "
                        "from the same donation tested TTI reactive."
                    ),
                )
                DiscardLog.objects.get_or_create(
                    blood_unit=sibling,
                    defaults={
                        "discarded_by": tested_by,
                        "reason": "TTI_REACTIVE_SIBLING_COMPONENT",
                        "disposal_method": "AUTOCLAVE_INCINERATION_BIOHAZARD",
                    },
                )
                InventoryService.sync_inventory_aggregate(
                    sibling.blood_bank, sibling.blood_group, sibling.component_type
                )

            # Defer donor to prevent future unsafe collections
            donor = locked_unit.donation_record.donor
            reactive_names = [
                k for k, v in marker_map.items()
                if v in (TestResult.REACTIVE, TestResult.CONFIRMED_POSITIVE)
            ]
            if not donor.is_permanently_deferred:
                donor.is_permanently_deferred = True
                donor.deferral_reason = (
                    f"TTI reactive/positive screening ({', '.join(reactive_names)}) on unit "
                    f"{locked_unit.unit_barcode}."
                )
                donor.save(update_fields=["is_permanently_deferred", "deferral_reason", "updated_at"])
        elif is_safe and locked_unit.status in (
            UnitStatus.QUARANTINE,
            UnitStatus.TESTED_SAFE,
            UnitStatus.AVAILABLE,
        ):
            InventoryService.transition_status(
                unit=locked_unit,
                new_status=UnitStatus.AVAILABLE,
                performed_by=tested_by,
                reason="All 5 TTI screening markers confirmed non-reactive. Released to inventory."
            )

        return record

    @staticmethod
    @transaction.atomic
    def discard_unit(
        unit: BloodUnit,
        discarded_by,
        reason: str,
        disposal_method: str = "BIOHAZARD_INCINERATION",
    ) -> DiscardLog:
        """
        Manually discards a non-terminal blood unit, writing DiscardLog + InventoryAuditLog
        and synchronizing aggregate inventory counts.
        """
        locked_unit = (
            BloodUnit.objects.select_for_update(of=("self",))
            .select_related("blood_bank", "component_type")
            .get(id=unit.id)
        )
        if locked_unit.status in TERMINAL_UNIT_STATUSES:
            raise ValidationError(
                f"Unit {locked_unit.unit_barcode} is already in terminal status {locked_unit.status}."
            )
        old_status = locked_unit.status
        locked_unit.status = UnitStatus.DISCARDED_BIOHAZARD
        locked_unit.save(update_fields=["status", "updated_at"])

        InventoryAuditLog.objects.create(
            blood_unit=locked_unit,
            performed_by=discarded_by,
            action="MANUAL_DISCARD",
            previous_status=old_status,
            new_status=UnitStatus.DISCARDED_BIOHAZARD,
            reason=reason,
        )
        discard_log, _ = DiscardLog.objects.get_or_create(
            blood_unit=locked_unit,
            defaults={
                "discarded_by": discarded_by,
                "reason": reason,
                "disposal_method": disposal_method or "BIOHAZARD_INCINERATION",
            },
        )
        InventoryService.sync_inventory_aggregate(
            locked_unit.blood_bank, locked_unit.blood_group, locked_unit.component_type
        )
        return discard_log

    @staticmethod
    @transaction.atomic
    def sweep_expired_units(blood_bank=None) -> int:
        """
        Scans for units whose expiry date has passed and moves them to EXPIRED status.
        """
        now = datetime.now(timezone.utc)
        qs = BloodUnit.objects.filter(
            expiry_date__lte=now,
            status__in=[UnitStatus.AVAILABLE, UnitStatus.QUARANTINE, UnitStatus.RESERVED]
        )
        if blood_bank:
            qs = qs.filter(blood_bank=blood_bank)

        expired_count = 0
        for unit in qs:
            InventoryService.transition_status(
                unit=unit,
                new_status=UnitStatus.EXPIRED,
                performed_by=None,
                reason="System automated sweep: expiry date reached."
            )
            expired_count += 1

        return expired_count
