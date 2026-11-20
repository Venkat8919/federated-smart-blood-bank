"""
Business logic services for blood inventory, TTI safety checks, and atomic state machines.
"""

from django.db import transaction
from inventory.models import (
    BloodUnit, InfectiousTestRecord, InventoryAuditLog, DiscardLog
)
from common.models import UnitStatus, TestResult


class InventoryService:
    @staticmethod
    @transaction.atomic
    def transition_status(unit: BloodUnit, new_status: str, performed_by, reason: str = "") -> BloodUnit:
        """
        Safely transitions unit status inside an atomic transaction with audit logging.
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
