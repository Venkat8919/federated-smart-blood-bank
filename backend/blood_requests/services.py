"""
Business logic services for blood requisitions and atomic allocations.
"""

from django.db import transaction
from django.core.exceptions import ValidationError
from blood_requests.models import BloodRequisition, RequisitionItem, FulfillmentLog
from inventory.models import BloodUnit
from common.models import UnitStatus, RequisitionStatus


class RequisitionService:
    @staticmethod
    @transaction.atomic
    def allocate_unit_to_item(item: RequisitionItem, unit: BloodUnit, allocated_by) -> FulfillmentLog:
        """
        Locks unit row using select_for_update to prevent race condition double-allocation.
        """
        locked_unit = BloodUnit.objects.select_for_update().get(id=unit.id)

        if locked_unit.status != UnitStatus.AVAILABLE:
            raise ValidationError(f"Unit {locked_unit.unit_barcode} is not in AVAILABLE status (Current: {locked_unit.status}).")

        if item.units_allocated >= item.units_requested:
            raise ValidationError("Requisition item has already reached allocated quota.")

        # Transition unit to RESERVED
        locked_unit.status = UnitStatus.RESERVED
        locked_unit.save(update_fields=["status", "updated_at"])

        # Create fulfillment log
        log = FulfillmentLog.objects.create(
            requisition_item=item,
            blood_unit=locked_unit,
            allocated_by=allocated_by
        )

        item.units_allocated += 1
        item.save(update_fields=["units_allocated", "updated_at"])

        # Update requisition status
        req = item.requisition
        all_items = req.items.all()
        total_requested = sum(i.units_requested for i in all_items)
        total_allocated = sum(i.units_allocated for i in all_items)

        if total_allocated >= total_requested:
            req.status = RequisitionStatus.ALLOCATED
        else:
            req.status = RequisitionStatus.PARTIALLY_ALLOCATED
        req.save(update_fields=["status", "updated_at"])

        return log
