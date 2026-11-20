"""
Business logic services for blood requisitions, compatibility checks, and atomic allocations.
"""

from datetime import datetime, timezone
from django.db import transaction
from django.core.exceptions import ValidationError
from blood_requests.models import BloodRequisition, RequisitionItem, FulfillmentLog
from inventory.models import BloodUnit, InventoryAuditLog
from inventory.services import InventoryService
from common.models import UnitStatus, RequisitionStatus, BloodGroup, ComponentType


PRBC_COMPATIBLE_DONORS = {
    BloodGroup.O_NEGATIVE: [BloodGroup.O_NEGATIVE],
    BloodGroup.O_POSITIVE: [BloodGroup.O_POSITIVE, BloodGroup.O_NEGATIVE],
    BloodGroup.A_NEGATIVE: [BloodGroup.A_NEGATIVE, BloodGroup.O_NEGATIVE],
    BloodGroup.A_POSITIVE: [BloodGroup.A_POSITIVE, BloodGroup.A_NEGATIVE, BloodGroup.O_POSITIVE, BloodGroup.O_NEGATIVE],
    BloodGroup.B_NEGATIVE: [BloodGroup.B_NEGATIVE, BloodGroup.O_NEGATIVE],
    BloodGroup.B_POSITIVE: [BloodGroup.B_POSITIVE, BloodGroup.B_NEGATIVE, BloodGroup.O_POSITIVE, BloodGroup.O_NEGATIVE],
    BloodGroup.AB_NEGATIVE: [BloodGroup.AB_NEGATIVE, BloodGroup.A_NEGATIVE, BloodGroup.B_NEGATIVE, BloodGroup.O_NEGATIVE],
    BloodGroup.AB_POSITIVE: [
        BloodGroup.AB_POSITIVE, BloodGroup.AB_NEGATIVE,
        BloodGroup.A_POSITIVE, BloodGroup.A_NEGATIVE,
        BloodGroup.B_POSITIVE, BloodGroup.B_NEGATIVE,
        BloodGroup.O_POSITIVE, BloodGroup.O_NEGATIVE
    ],
}

PLASMA_COMPATIBLE_DONORS = {
    BloodGroup.AB_POSITIVE: [BloodGroup.AB_POSITIVE, BloodGroup.AB_NEGATIVE],
    BloodGroup.AB_NEGATIVE: [BloodGroup.AB_POSITIVE, BloodGroup.AB_NEGATIVE],
    BloodGroup.A_POSITIVE: [BloodGroup.A_POSITIVE, BloodGroup.A_NEGATIVE, BloodGroup.AB_POSITIVE, BloodGroup.AB_NEGATIVE],
    BloodGroup.A_NEGATIVE: [BloodGroup.A_POSITIVE, BloodGroup.A_NEGATIVE, BloodGroup.AB_POSITIVE, BloodGroup.AB_NEGATIVE],
    BloodGroup.B_POSITIVE: [BloodGroup.B_POSITIVE, BloodGroup.B_NEGATIVE, BloodGroup.AB_POSITIVE, BloodGroup.AB_NEGATIVE],
    BloodGroup.B_NEGATIVE: [BloodGroup.B_POSITIVE, BloodGroup.B_NEGATIVE, BloodGroup.AB_POSITIVE, BloodGroup.AB_NEGATIVE],
    BloodGroup.O_POSITIVE: [
        BloodGroup.O_POSITIVE, BloodGroup.O_NEGATIVE,
        BloodGroup.A_POSITIVE, BloodGroup.A_NEGATIVE,
        BloodGroup.B_POSITIVE, BloodGroup.B_NEGATIVE,
        BloodGroup.AB_POSITIVE, BloodGroup.AB_NEGATIVE
    ],
    BloodGroup.O_NEGATIVE: [
        BloodGroup.O_POSITIVE, BloodGroup.O_NEGATIVE,
        BloodGroup.A_POSITIVE, BloodGroup.A_NEGATIVE,
        BloodGroup.B_POSITIVE, BloodGroup.B_NEGATIVE,
        BloodGroup.AB_POSITIVE, BloodGroup.AB_NEGATIVE
    ],
}


class RequisitionService:
    @staticmethod
    def check_clinical_compatibility(unit: BloodUnit, requested_group: str, component_code: str) -> bool:
        """
        Validates clinical compatibility between donor unit and requested blood group.
        """
        # Exact match is always compatible
        if unit.blood_group == requested_group:
            return True

        if component_code in [ComponentType.PACKED_RED_BLOOD_CELLS, ComponentType.WHOLE_BLOOD]:
            valid_donors = PRBC_COMPATIBLE_DONORS.get(requested_group, [])
            return unit.blood_group in valid_donors

        elif component_code in [ComponentType.FRESH_FROZEN_PLASMA, ComponentType.CRYOPRECIPITATE]:
            valid_donors = PLASMA_COMPATIBLE_DONORS.get(requested_group, [])
            return unit.blood_group in valid_donors

        # Platelets: prefer identical
        return unit.blood_group == requested_group

    @staticmethod
    @transaction.atomic
    def allocate_unit_to_item(item: RequisitionItem, unit: BloodUnit, allocated_by) -> FulfillmentLog:
        """
        Locks unit row using select_for_update to prevent race condition double-allocation.
        Validates availability, expiration date, and biological compatibility.
        """
        locked_unit = BloodUnit.objects.select_for_update().get(id=unit.id)
        now = datetime.now(timezone.utc)

        # 1. Prevent expired units from being allocated
        if locked_unit.expiry_date <= now:
            # Auto-mark as expired
            locked_unit.status = UnitStatus.EXPIRED
            locked_unit.save(update_fields=["status", "updated_at"])
            InventoryService.sync_inventory_aggregate(
                locked_unit.blood_bank, locked_unit.blood_group, locked_unit.component_type
            )
            raise ValidationError(
                f"Cannot allocate expired blood unit {locked_unit.unit_barcode} (Expired on: {locked_unit.expiry_date.strftime('%Y-%m-%d %H:%M')})."
            )

        # 2. Prevent non-available units from being allocated
        if locked_unit.status != UnitStatus.AVAILABLE:
            raise ValidationError(
                f"Unit {locked_unit.unit_barcode} is not in AVAILABLE status (Current status: {locked_unit.get_status_display()})."
            )

        # 3. Component matching check
        if locked_unit.component_type_id != item.component_type_id:
            raise ValidationError(
                f"Component mismatch: unit is {locked_unit.component_type.name}, item requires {item.component_type.name}."
            )

        # 4. Biological compatibility check
        is_compatible = RequisitionService.check_clinical_compatibility(
            unit=locked_unit,
            requested_group=item.blood_group,
            component_code=item.component_type.code
        )
        if not is_compatible:
            raise ValidationError(
                f"Incompatible blood group: Donor unit {locked_unit.get_blood_group_display()} is not compatible with recipient {item.get_blood_group_display()}."
            )

        # 5. Quota check
        if item.units_allocated >= item.units_requested:
            raise ValidationError("Requisition item has already reached its requested allocation quota.")

        # Transition unit to RESERVED
        old_status = locked_unit.status
        locked_unit.status = UnitStatus.RESERVED
        locked_unit.save(update_fields=["status", "updated_at"])

        # Audit logging on the unit
        InventoryAuditLog.objects.create(
            blood_unit=locked_unit,
            performed_by=allocated_by,
            action="ALLOCATE_TO_REQUISITION",
            previous_status=old_status,
            new_status=UnitStatus.RESERVED,
            reason=f"Allocated to requisition {item.requisition.requisition_number} for {item.requisition.hospital.name}."
        )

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

        # Sync inventory aggregate
        InventoryService.sync_inventory_aggregate(
            locked_unit.blood_bank, locked_unit.blood_group, locked_unit.component_type
        )

        return log
