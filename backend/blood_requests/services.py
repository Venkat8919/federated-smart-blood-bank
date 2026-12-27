"""
Business logic services for blood requisitions, compatibility checks, and atomic allocations.
"""

from datetime import datetime, timezone
from django.db import transaction
from django.core.exceptions import ValidationError
from blood_requests.models import (
    BloodRequisition,
    RequisitionItem,
    FulfillmentLog,
    RequisitionAuditEvent,
)
from inventory.models import BloodUnit, InventoryAuditLog
from inventory.services import InventoryService, TERMINAL_UNIT_STATUSES
from common.models import UnitStatus, RequisitionStatus, BloodGroup, ComponentType, AlertSeverity
from notifications.models import NotificationCategory
from notifications.services import NotificationService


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
    def allocate_unit_to_item(item: RequisitionItem, unit: BloodUnit, allocated_by) -> FulfillmentLog:
        """
        Atomically allocates a compatible unit to a requisition item.
        - Persists expired-unit transition in a committed transaction before rejecting.
        - Acquires row-level select_for_update() locks on BOTH RequisitionItem and BloodUnit
          (consistent lock ordering) to prevent over-allocation and double-allocation.
        - Enforces bank ownership match between unit and requisition target blood bank.
        """
        now = datetime.now(timezone.utc)

        # Phase A: Commit EXPIRED status independently so ValidationError does not roll it back
        expired_error = None
        with transaction.atomic():
            check_unit = (
                BloodUnit.objects.select_for_update(of=("self",))
                .select_related("blood_bank", "component_type")
                .get(id=unit.id)
            )
            if check_unit.expiry_date <= now:
                if check_unit.status not in TERMINAL_UNIT_STATUSES:
                    old_status = check_unit.status
                    check_unit.status = UnitStatus.EXPIRED
                    check_unit.save(update_fields=["status", "updated_at"])
                    InventoryAuditLog.objects.create(
                        blood_unit=check_unit,
                        performed_by=allocated_by,
                        action="AUTO_MARK_EXPIRED",
                        previous_status=old_status,
                        new_status=UnitStatus.EXPIRED,
                        reason="Automatically marked EXPIRED during rejected allocation attempt.",
                    )
                    InventoryService.sync_inventory_aggregate(
                        check_unit.blood_bank, check_unit.blood_group, check_unit.component_type
                    )
                expired_error = (
                    f"Cannot allocate expired blood unit {check_unit.unit_barcode} "
                    f"(Expired on: {check_unit.expiry_date.strftime('%Y-%m-%d %H:%M')})."
                )
        if expired_error:
            raise ValidationError(expired_error)

        # Phase B: Lock RequisitionItem first, then BloodUnit (prevents concurrent over-allocation & deadlocks)
        with transaction.atomic():
            locked_item = (
                RequisitionItem.objects.select_for_update(of=("self",))
                .select_related("requisition", "requisition__hospital", "component_type")
                .get(id=item.id)
            )
            locked_unit = (
                BloodUnit.objects.select_for_update(of=("self",))
                .select_related("blood_bank", "component_type")
                .get(id=unit.id)
            )
            req = locked_item.requisition

            # 0. Prevent cross-bank unit allocation
            if locked_unit.blood_bank_id != req.target_blood_bank_id:
                raise ValidationError(
                    "Blood unit does not belong to the requisition's target blood bank."
                )

            # 0b. Prevent allocation on terminal or in-flight requisitions
            if req.status in (
                RequisitionStatus.CANCELLED,
                RequisitionStatus.REJECTED,
                RequisitionStatus.COMPLETED,
                RequisitionStatus.DISPATCHED,
                RequisitionStatus.IN_TRANSIT,
            ):
                raise ValidationError(
                    f"Cannot allocate units to a requisition in {req.status} status."
                )

            # 1. Re-verify expiry inside allocation transaction
            if locked_unit.expiry_date <= datetime.now(timezone.utc):
                raise ValidationError(
                    f"Cannot allocate expired blood unit {locked_unit.unit_barcode} "
                    f"(Expired on: {locked_unit.expiry_date.strftime('%Y-%m-%d %H:%M')})."
                )

            # 2. Prevent non-available or TTI-uncleared units from being allocated (fail-closed)
            if locked_unit.status != UnitStatus.AVAILABLE:
                raise ValidationError(
                    f"Unit {locked_unit.unit_barcode} is not in AVAILABLE status "
                    f"(Current status: {locked_unit.get_status_display()})."
                )
            InventoryService.assert_unit_tti_cleared(
                locked_unit, action_label="allocation"
            )

            # 3. Component matching check
            if locked_unit.component_type_id != locked_item.component_type_id:
                raise ValidationError(
                    f"Component mismatch: unit is {locked_unit.component_type.name}, "
                    f"item requires {locked_item.component_type.name}."
                )

            # 4. Biological compatibility check
            is_compatible = RequisitionService.check_clinical_compatibility(
                unit=locked_unit,
                requested_group=locked_item.blood_group,
                component_code=locked_item.component_type.code
            )
            if not is_compatible:
                raise ValidationError(
                    f"Incompatible blood group: Donor unit {locked_unit.get_blood_group_display()} "
                    f"is not compatible with recipient {locked_item.get_blood_group_display()}."
                )

            # 5. Locked quota check
            if locked_item.units_allocated >= locked_item.units_requested:
                raise ValidationError(
                    "Requisition item has already reached its requested allocation quota."
                )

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
                reason=f"Allocated to requisition {req.requisition_number} for {req.hospital.name}."
            )

            # Create fulfillment log
            log = FulfillmentLog.objects.create(
                requisition_item=locked_item,
                blood_unit=locked_unit,
                allocated_by=allocated_by
            )

            locked_item.units_allocated += 1
            locked_item.save(update_fields=["units_allocated", "updated_at"])

            # Update requisition status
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

            RequisitionAuditEvent.objects.create(
                requisition=req,
                actor=allocated_by,
                from_status=req.status,
                to_status=req.status,
                action="ALLOCATE_UNIT",
                note=f"Allocated {locked_unit.unit_barcode} ({locked_unit.get_blood_group_display()} {locked_unit.component_type.name}).",
            )

            return log

    @staticmethod
    @transaction.atomic
    def approve_requisition(requisition: BloodRequisition, actor, note: str = "") -> BloodRequisition:
        req = BloodRequisition.objects.select_for_update(of=("self",)).select_related("hospital", "target_blood_bank").get(id=requisition.id)
        if req.status != RequisitionStatus.PENDING:
            raise ValidationError(f"Only PENDING requisitions can be approved (current: {req.status}).")
        prev = req.status
        req.status = RequisitionStatus.APPROVED
        req.approved_by = actor
        req.approved_at = datetime.now(timezone.utc)
        req.save(update_fields=["status", "approved_by", "approved_at", "updated_at"])
        RequisitionAuditEvent.objects.create(
            requisition=req,
            actor=actor,
            from_status=prev,
            to_status=req.status,
            action="APPROVE",
            note=note or "Requisition approved by blood bank staff.",
        )
        NotificationService.notify_hospital_staff(
            hospital=req.hospital,
            title=f"Requisition Approved: {req.requisition_number}",
            message=f"{req.target_blood_bank.name} approved your requisition {req.requisition_number}.",
            category=NotificationCategory.REQUISITION,
            severity=AlertSeverity.INFO,
            blood_bank=req.target_blood_bank,
            related_object_type="BloodRequisition",
            related_object_id=req.id,
        )
        return req

    @staticmethod
    @transaction.atomic
    def reject_requisition(requisition: BloodRequisition, actor, reason: str) -> BloodRequisition:
        reason = (reason or "").strip()
        if not reason:
            raise ValidationError("A rejection reason is required.")
        req = BloodRequisition.objects.select_for_update(of=("self",)).select_related("hospital", "target_blood_bank").get(id=requisition.id)
        if req.status not in (
            RequisitionStatus.PENDING,
            RequisitionStatus.APPROVED,
            RequisitionStatus.PARTIALLY_ALLOCATED,
        ):
            raise ValidationError(f"Cannot reject requisition in {req.status} status.")

        prev = req.status
        RequisitionService._release_reserved_units(req, actor, f"Requisition rejected: {reason}")
        req.status = RequisitionStatus.REJECTED
        req.rejection_reason = reason
        req.save(update_fields=["status", "rejection_reason", "updated_at"])
        RequisitionAuditEvent.objects.create(
            requisition=req,
            actor=actor,
            from_status=prev,
            to_status=req.status,
            action="REJECT",
            note=reason,
        )
        NotificationService.notify_hospital_staff(
            hospital=req.hospital,
            title=f"Requisition Rejected: {req.requisition_number}",
            message=f"{req.target_blood_bank.name} rejected {req.requisition_number}: {reason}",
            category=NotificationCategory.REQUISITION,
            severity=AlertSeverity.WARNING,
            blood_bank=req.target_blood_bank,
            related_object_type="BloodRequisition",
            related_object_id=req.id,
        )
        return req

    @staticmethod
    @transaction.atomic
    def dispatch_requisition(requisition: BloodRequisition, actor, note: str = "") -> BloodRequisition:
        req = BloodRequisition.objects.select_for_update(of=("self",)).select_related("hospital", "target_blood_bank").get(id=requisition.id)
        if req.status not in (RequisitionStatus.ALLOCATED, RequisitionStatus.PARTIALLY_ALLOCATED):
            raise ValidationError(
                f"Requisition must have allocated units before dispatch (current: {req.status})."
            )
        logs = list(
            FulfillmentLog.objects.filter(requisition_item__requisition=req)
            .select_related("blood_unit__blood_bank", "blood_unit__component_type")
        )
        if not logs:
            raise ValidationError("Cannot dispatch a requisition with zero allocated blood units.")

        unit_ids = [lg.blood_unit_id for lg in logs]
        locked_units = list(
            BloodUnit.objects.select_for_update(of=("self",))
            .filter(id__in=unit_ids)
            .select_related("blood_bank", "component_type")
            .order_by("id")
        )
        now = datetime.now(timezone.utc)
        if len(locked_units) != len(set(unit_ids)):
            raise ValidationError("One or more allocated blood units could not be found for dispatch.")
        for u in locked_units:
            if u.status != UnitStatus.RESERVED:
                raise ValidationError(
                    f"Cannot dispatch unit {u.unit_barcode}: expected RESERVED status, found {u.status}."
                )
            if u.expiry_date <= now:
                raise ValidationError(
                    f"Cannot dispatch expired blood unit {u.unit_barcode}."
                )
        InventoryService.assert_units_tti_cleared(locked_units, action_label="dispatch")
        for u in locked_units:
            InventoryService.transition_status(
                unit=u,
                new_status=UnitStatus.IN_TRANSIT,
                performed_by=actor,
                reason=f"Dispatched for requisition {req.requisition_number} to {req.hospital.name}.",
            )
        prev = req.status
        req.status = RequisitionStatus.IN_TRANSIT
        req.dispatched_at = datetime.now(timezone.utc)
        req.save(update_fields=["status", "dispatched_at", "updated_at"])
        RequisitionAuditEvent.objects.create(
            requisition=req,
            actor=actor,
            from_status=prev,
            to_status=req.status,
            action="DISPATCH",
            note=note or f"Dispatched {len(locked_units)} unit(s) to {req.hospital.name}.",
        )
        NotificationService.notify_hospital_staff(
            hospital=req.hospital,
            title=f"Requisition Dispatched: {req.requisition_number}",
            message=f"{len(locked_units)} blood unit(s) for {req.requisition_number} are now in transit from {req.target_blood_bank.name}.",
            category=NotificationCategory.REQUISITION,
            severity=AlertSeverity.INFO,
            blood_bank=req.target_blood_bank,
            related_object_type="BloodRequisition",
            related_object_id=req.id,
        )
        return req

    @staticmethod
    @transaction.atomic
    def complete_requisition(requisition: BloodRequisition, actor, note: str = "") -> BloodRequisition:
        req = BloodRequisition.objects.select_for_update(of=("self",)).select_related("hospital", "target_blood_bank").get(id=requisition.id)
        if req.status not in (
            RequisitionStatus.IN_TRANSIT,
            RequisitionStatus.DISPATCHED,
            RequisitionStatus.ALLOCATED,
        ):
            raise ValidationError(f"Cannot complete requisition from {req.status} status.")

        logs = list(FulfillmentLog.objects.filter(requisition_item__requisition=req))
        unit_ids = [lg.blood_unit_id for lg in logs]
        locked_units = list(
            BloodUnit.objects.select_for_update(of=("self",))
            .filter(id__in=unit_ids)
            .select_related("blood_bank", "component_type")
            .order_by("id")
        )
        if len(locked_units) != len(set(unit_ids)):
            raise ValidationError("One or more allocated blood units could not be found for completion.")
        for u in locked_units:
            if u.status not in (UnitStatus.RESERVED, UnitStatus.IN_TRANSIT):
                raise ValidationError(
                    f"Cannot complete requisition for unit {u.unit_barcode}: "
                    f"expected RESERVED or IN_TRANSIT status, found {u.status}."
                )
        InventoryService.assert_units_tti_cleared(locked_units, action_label="patient release")
        for u in locked_units:
            InventoryService.transition_status(
                unit=u,
                new_status=UnitStatus.ISSUED_PATIENT,
                performed_by=actor,
                reason=f"Delivered and issued for requisition {req.requisition_number} ({req.hospital.name}).",
            )
        prev = req.status
        req.status = RequisitionStatus.COMPLETED
        req.completed_at = datetime.now(timezone.utc)
        req.save(update_fields=["status", "completed_at", "updated_at"])
        RequisitionAuditEvent.objects.create(
            requisition=req,
            actor=actor,
            from_status=prev,
            to_status=req.status,
            action="COMPLETE",
            note=note or f"Delivery confirmed; {len(locked_units)} unit(s) marked ISSUED_PATIENT.",
        )
        NotificationService.notify_bank_staff(
            blood_bank=req.target_blood_bank,
            title=f"Requisition Completed: {req.requisition_number}",
            message=f"{req.hospital.name} confirmed receipt for {req.requisition_number}.",
            category=NotificationCategory.REQUISITION,
            severity=AlertSeverity.INFO,
            related_object_type="BloodRequisition",
            related_object_id=req.id,
        )
        return req

    @staticmethod
    @transaction.atomic
    def cancel_requisition(requisition: BloodRequisition, actor, reason: str = "") -> BloodRequisition:
        req = BloodRequisition.objects.select_for_update(of=("self",)).select_related("hospital", "target_blood_bank").get(id=requisition.id)
        if req.status in (
            RequisitionStatus.IN_TRANSIT,
            RequisitionStatus.DISPATCHED,
            RequisitionStatus.COMPLETED,
            RequisitionStatus.REJECTED,
            RequisitionStatus.CANCELLED,
        ):
            raise ValidationError(f"Cannot cancel requisition in {req.status} status.")

        prev = req.status
        reason = (reason or "Cancelled by authorized user.").strip()
        RequisitionService._release_reserved_units(req, actor, f"Requisition cancelled: {reason}")
        req.status = RequisitionStatus.CANCELLED
        req.cancellation_reason = reason
        req.save(update_fields=["status", "cancellation_reason", "updated_at"])
        RequisitionAuditEvent.objects.create(
            requisition=req,
            actor=actor,
            from_status=prev,
            to_status=req.status,
            action="CANCEL",
            note=reason,
        )
        NotificationService.notify_bank_staff(
            blood_bank=req.target_blood_bank,
            title=f"Requisition Cancelled: {req.requisition_number}",
            message=f"Requisition {req.requisition_number} was cancelled: {reason}",
            category=NotificationCategory.REQUISITION,
            severity=AlertSeverity.INFO,
            related_object_type="BloodRequisition",
            related_object_id=req.id,
        )
        return req

    @staticmethod
    def _release_reserved_units(req: BloodRequisition, actor, reason: str) -> int:
        released = 0
        items = list(req.items.all())
        for item in items:
            logs = list(FulfillmentLog.objects.filter(requisition_item=item))
            if not logs:
                continue
            unit_ids = [lg.blood_unit_id for lg in logs]
            units = list(
                BloodUnit.objects.select_for_update(of=("self",))
                .filter(id__in=unit_ids)
                .select_related("blood_bank", "component_type")
                .order_by("id")
            )
            now = datetime.now(timezone.utc)
            for u in units:
                if u.status == UnitStatus.RESERVED:
                    tti_record = InventoryService.get_locked_tti_record(u)
                    if u.expiry_date <= now:
                        InventoryService.transition_status(
                            unit=u,
                            new_status=UnitStatus.EXPIRED,
                            performed_by=actor,
                            reason=f"{reason} (Unit expired while reserved.)",
                        )
                    elif tti_record is not None and tti_record.is_cleared_safe:
                        InventoryService.transition_status(
                            unit=u,
                            new_status=UnitStatus.AVAILABLE,
                            performed_by=actor,
                            reason=reason,
                        )
                    else:
                        u.status = UnitStatus.QUARANTINE
                        u.save(update_fields=["status", "updated_at"])
                        InventoryAuditLog.objects.create(
                            blood_unit=u,
                            performed_by=actor,
                            action="TTI_QUARANTINE_HOLD",
                            previous_status=UnitStatus.RESERVED,
                            new_status=UnitStatus.QUARANTINE,
                            reason=f"{reason} (Held in QUARANTINE: missing or non-cleared TTI panel.)",
                        )
                        InventoryService.sync_inventory_aggregate(
                            u.blood_bank, u.blood_group, u.component_type
                        )
                    released += 1
            item.units_allocated = 0
            item.save(update_fields=["units_allocated", "updated_at"])
        return released
