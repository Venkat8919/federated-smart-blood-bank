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
            status=UnitStatus.QUARANTINE,  # Initial state is Quarantine until TTI screening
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
        Safely transitions unit status inside an atomic transaction with audit logging and aggregate sync.
        """
        old_status = unit.status
        unit.status = new_status
        unit.save(update_fields=["status", "updated_at"])

        InventoryAuditLog.objects.create(
            blood_unit=unit,
            performed_by=performed_by,
            action=f"TRANSITION_{new_status}",
            previous_status=old_status,
            new_status=new_status,
            reason=reason
        )

        InventoryService.sync_inventory_aggregate(unit.blood_bank, unit.blood_group, unit.component_type)
        return unit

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
        Certifies TTI screening results.
        If any test is REACTIVE or CONFIRMED_POSITIVE, the unit is immediately
        locked into DISCARDED_BIOHAZARD.
        """
        tests = [hiv, hbsag, hcv, syphilis, malaria]
        is_safe = all(t == TestResult.NON_REACTIVE for t in tests)
        is_positive = any(t in [TestResult.REACTIVE, TestResult.CONFIRMED_POSITIVE] for t in tests)

        record, _ = InfectiousTestRecord.objects.update_or_create(
            blood_unit=unit,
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
            InventoryService.transition_status(
                unit=unit,
                new_status=UnitStatus.DISCARDED_BIOHAZARD,
                performed_by=tested_by,
                reason="Automatic discard triggered by reactive TTI screening result."
            )
            DiscardLog.objects.create(
                blood_unit=unit,
                discarded_by=tested_by,
                reason="TTI_REACTIVE_POSITIVE",
                disposal_method="AUTOCLAVE_INCINERATION_BIOHAZARD"
            )
        elif is_safe:
            InventoryService.transition_status(
                unit=unit,
                new_status=UnitStatus.AVAILABLE,
                performed_by=tested_by,
                reason="All 5 TTI screening markers confirmed non-reactive. Released to inventory."
            )

        return record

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
