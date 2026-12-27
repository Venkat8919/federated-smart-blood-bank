"""
Business logic services for blood inventory, TTI safety checks, and atomic state machines.
"""

from datetime import datetime, timezone, timedelta
from typing import Optional
from django.db import transaction
from django.core.exceptions import ValidationError
from inventory.models import (
    BloodUnit, BloodComponentType, BloodInventory,
    InfectiousTestRecord, InventoryAuditLog, DiscardLog,
    CLEARED_TTI_QUERY, MANDATORY_TTI_FIELDS, POSITIVE_TTI_RESULTS,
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

TTI_REQUIRED_TARGET_STATUSES = {
    UnitStatus.TESTED_SAFE,
    UnitStatus.AVAILABLE,
    UnitStatus.RESERVED,
    UnitStatus.IN_TRANSIT,
    UnitStatus.ISSUED_PATIENT,
    UnitStatus.TRANSFERRED,
}


class InventoryService:
    @staticmethod
    def get_locked_tti_record(unit: BloodUnit) -> Optional[InfectiousTestRecord]:
        """
        Fetches and row-locks the unit's TTI record inside transaction.atomic().
        Always call after locking the parent BloodUnit row to preserve lock order.
        """
        return (
            InfectiousTestRecord.objects.select_for_update()
            .filter(blood_unit_id=unit.id)
            .first()
        )

    @staticmethod
    def assert_unit_tti_cleared(
        unit: BloodUnit, action_label: str = "release or transfer"
    ) -> InfectiousTestRecord:
        """
        Fail-closed TTI eligibility gate. Requires an existing InfectiousTestRecord
        with overall_safe=True and all 5 mandatory markers confirmed NON_REACTIVE.
        """
        tti_record = InventoryService.get_locked_tti_record(unit)
        if tti_record is None or not tti_record.is_cleared_safe:
            raise ValidationError(
                f"Unit {unit.unit_barcode} does not have a complete, certified "
                f"non-reactive 5-marker TTI screening panel and is not eligible for {action_label}."
            )
        return tti_record

    @staticmethod
    def assert_units_tti_cleared(
        units: list[BloodUnit], action_label: str = "release or transfer"
    ) -> dict:
        """
        Batch fail-closed TTI eligibility gate. Locks InfectiousTestRecord rows in
        deterministic blood_unit_id order after parent BloodUnit rows are locked.
        """
        unit_ids = sorted({u.id for u in units}, key=str)
        if not unit_ids:
            return {}
        tti_map = {
            rec.blood_unit_id: rec
            for rec in InfectiousTestRecord.objects.select_for_update()
            .filter(blood_unit_id__in=unit_ids)
            .order_by("blood_unit_id")
        }
        for unit in units:
            rec = tti_map.get(unit.id)
            if rec is None or not rec.is_cleared_safe:
                raise ValidationError(
                    f"Unit {unit.unit_barcode} does not have a complete, certified "
                    f"non-reactive 5-marker TTI screening panel and is not eligible for {action_label}."
                )
        return tti_map

    @staticmethod
    def sync_inventory_aggregate(blood_bank, blood_group: str, component_type: BloodComponentType) -> BloodInventory:
        """
        Recalculates real-time aggregate stock for a blood bank, blood group, and component.
        Only unexpired AVAILABLE units with a certified non-reactive 5-marker TTI panel
        are counted as available_units; any uncleared unexpired AVAILABLE units are held
        in quarantine_units so eligibility counts fail closed.
        """
        now = datetime.now(timezone.utc)
        units_qs = BloodUnit.objects.filter(
            blood_bank=blood_bank,
            blood_group=blood_group,
            component_type=component_type
        )

        unexpired_available_qs = units_qs.filter(status=UnitStatus.AVAILABLE, expiry_date__gt=now)
        unexpired_available_total = unexpired_available_qs.count()
        available_count = unexpired_available_qs.filter(CLEARED_TTI_QUERY).count()
        uncleared_available_count = unexpired_available_total - available_count
        reserved_count = units_qs.filter(status=UnitStatus.RESERVED).count()
        quarantine_count = units_qs.filter(status=UnitStatus.QUARANTINE).count() + uncleared_available_count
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

        # Enforce mandatory complete non-reactive TTI panel before entering any cleared/release/transfer state
        if new_status in TTI_REQUIRED_TARGET_STATUSES:
            InventoryService.assert_unit_tti_cleared(
                locked_unit, action_label=f"transition to {new_status}"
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
            name: val
            for name, val in marker_map.items()
            if not isinstance(val, str) or val not in TestResult.values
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
        is_positive = any(t in POSITIVE_TTI_RESULTS for t in tests)

        # Lock existing TTI record (consistent order: BloodUnit -> InfectiousTestRecord)
        # and prohibit downgrading any prior REACTIVE or CONFIRMED_POSITIVE marker to
        # PENDING, INDETERMINATE, NON_REACTIVE (or CONFIRMED_POSITIVE -> REACTIVE).
        existing_record = InventoryService.get_locked_tti_record(locked_unit)
        if existing_record:
            downgraded_markers = []
            for field in MANDATORY_TTI_FIELDS:
                prev_val = getattr(existing_record, field)
                new_val = marker_map[field]
                if prev_val == TestResult.CONFIRMED_POSITIVE and new_val != TestResult.CONFIRMED_POSITIVE:
                    downgraded_markers.append(f"{field}: {prev_val} -> {new_val}")
                elif prev_val == TestResult.REACTIVE and new_val not in POSITIVE_TTI_RESULTS:
                    downgraded_markers.append(f"{field}: {prev_val} -> {new_val}")
            if downgraded_markers:
                raise ValidationError(
                    f"Cannot downgrade prior reactive/positive TTI result(s) for unit "
                    f"{locked_unit.unit_barcode}: {', '.join(downgraded_markers)}."
                )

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

        from common.models import AlertSeverity
        from notifications.models import NotificationCategory, SystemAlert
        from notifications.services import NotificationService

        def _emit_lookback_recall(target_unit: BloodUnit, is_sibling: bool, source_barcode: str, reactive_label: str):
            """
            Creates CRITICAL recall/lookback alert, audit log, and staff notifications for
            already-released (ISSUED_PATIENT / TRANSFERRED) units without destroying custody status.
            """
            scope = "Sibling Unit" if is_sibling else "Unit"
            title = f"URGENT RECALL / LOOKBACK: {scope} {target_unit.unit_barcode} ({target_unit.status})"
            msg = (
                f"Reactive TTI screening ({reactive_label}) detected on unit {source_barcode} "
                f"(same donation). Affected {scope.lower()} {target_unit.unit_barcode} is already "
                f"{target_unit.status}; initiate immediate clinical lookback and recipient notification."
            )
            InventoryAuditLog.objects.create(
                blood_unit=target_unit,
                performed_by=tested_by,
                action="TTI_REACTIVE_SIBLING_RECALL" if is_sibling else "TTI_REACTIVE_LOOKBACK_RECALL",
                previous_status=target_unit.status,
                new_status=target_unit.status,
                reason=msg,
            )
            SystemAlert.objects.create(
                blood_bank=target_unit.blood_bank,
                severity=AlertSeverity.CRITICAL,
                title=title[:200],
                message=msg,
            )
            NotificationService.notify_bank_staff(
                blood_bank=target_unit.blood_bank,
                title=title[:200],
                message=msg,
                category=NotificationCategory.RECALL,
                severity=AlertSeverity.CRITICAL,
                related_object_type="BloodUnit",
                related_object_id=target_unit.id,
            )
            if target_unit.status == UnitStatus.ISSUED_PATIENT:
                from blood_requests.models import FulfillmentLog
                fulfillments = FulfillmentLog.objects.filter(
                    blood_unit=target_unit
                ).select_related("requisition_item__requisition__hospital")
                notified_hospitals = set()
                for fl in fulfillments:
                    hosp = fl.requisition_item.requisition.hospital
                    if hosp.id not in notified_hospitals:
                        notified_hospitals.add(hosp.id)
                        NotificationService.notify_hospital_staff(
                            hospital=hosp,
                            title=title[:200],
                            message=msg,
                            category=NotificationCategory.RECALL,
                            severity=AlertSeverity.CRITICAL,
                            related_object_type="BloodUnit",
                            related_object_id=target_unit.id,
                        )
            elif target_unit.status == UnitStatus.TRANSFERRED:
                from blood_transfers.models import BloodTransferItem
                tr_items = BloodTransferItem.objects.filter(
                    blood_unit=target_unit
                ).select_related("transfer__requesting_bank", "transfer__supplying_bank")
                notified_banks = {target_unit.blood_bank_id}
                for ti in tr_items:
                    for b in (ti.transfer.requesting_bank, ti.transfer.supplying_bank):
                        if b.id not in notified_banks:
                            notified_banks.add(b.id)
                            SystemAlert.objects.create(
                                blood_bank=b,
                                severity=AlertSeverity.CRITICAL,
                                title=title[:200],
                                message=msg,
                            )
                            NotificationService.notify_bank_staff(
                                blood_bank=b,
                                title=title[:200],
                                message=msg,
                                category=NotificationCategory.RECALL,
                                severity=AlertSeverity.CRITICAL,
                                related_object_type="BloodUnit",
                                related_object_id=target_unit.id,
                            )

        if is_positive:
            reactive_names = [
                k for k, v in marker_map.items()
                if v in (TestResult.REACTIVE, TestResult.CONFIRMED_POSITIVE)
            ]
            reactive_label = ", ".join(reactive_names)

            if locked_unit.status in (UnitStatus.ISSUED_PATIENT, UnitStatus.TRANSFERRED):
                # Preserve terminal chain-of-custody status; trigger immediate recall/lookback.
                _emit_lookback_recall(locked_unit, False, locked_unit.unit_barcode, reactive_label)
            elif locked_unit.status == UnitStatus.EXPIRED:
                InventoryAuditLog.objects.create(
                    blood_unit=locked_unit,
                    performed_by=tested_by,
                    action="TTI_REACTIVE_ON_EXPIRED",
                    previous_status=UnitStatus.EXPIRED,
                    new_status=UnitStatus.EXPIRED,
                    reason=f"Reactive TTI ({reactive_label}) recorded on already-EXPIRED unit.",
                )
                SystemAlert.objects.create(
                    blood_bank=locked_unit.blood_bank,
                    severity=AlertSeverity.WARNING,
                    title=f"Reactive TTI on Expired Unit: {locked_unit.unit_barcode}"[:200],
                    message=(
                        f"Expired unit {locked_unit.unit_barcode} tested reactive ({reactive_label}). "
                        "Verify sibling units and donor deferral."
                    ),
                )
            else:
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
                        reason=f"Automatic discard triggered by reactive TTI screening result ({reactive_label})."
                    )
                    InventoryService.sync_inventory_aggregate(
                        locked_unit.blood_bank, locked_unit.blood_group, locked_unit.component_type
                    )
                    if old_status in (UnitStatus.RESERVED, UnitStatus.IN_TRANSIT):
                        alert_title = f"URGENT: Reactive TTI on {old_status} Unit {locked_unit.unit_barcode}"
                        alert_msg = (
                            f"Unit {locked_unit.unit_barcode} ({old_status}) tested TTI reactive ({reactive_label}) "
                            "and has been biohazard-discarded. Halt dispatch/transfusion immediately."
                        )
                        SystemAlert.objects.create(
                            blood_bank=locked_unit.blood_bank,
                            severity=AlertSeverity.CRITICAL,
                            title=alert_title[:200],
                            message=alert_msg,
                        )
                        NotificationService.notify_bank_staff(
                            blood_bank=locked_unit.blood_bank,
                            title=alert_title[:200],
                            message=alert_msg,
                            category=NotificationCategory.RECALL,
                            severity=AlertSeverity.CRITICAL,
                            related_object_type="BloodUnit",
                            related_object_id=locked_unit.id,
                        )
                DiscardLog.objects.get_or_create(
                    blood_unit=locked_unit,
                    defaults={
                        "discarded_by": tested_by,
                        "reason": "TTI_REACTIVE_POSITIVE",
                        "disposal_method": "AUTOCLAVE_INCINERATION_BIOHAZARD",
                    },
                )

            # Inspect ALL sibling components derived from the same donation
            all_siblings = (
                BloodUnit.objects.select_for_update(of=("self",))
                .filter(donation_record_id=locked_unit.donation_record_id)
                .exclude(id=locked_unit.id)
                .order_by("id")
            )
            for sibling in all_siblings:
                if sibling.status in (UnitStatus.ISSUED_PATIENT, UnitStatus.TRANSFERRED):
                    _emit_lookback_recall(sibling, True, locked_unit.unit_barcode, reactive_label)
                elif sibling.status not in TERMINAL_UNIT_STATUSES:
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
                            f"from the same donation tested TTI reactive ({reactive_label})."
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
                    if sib_old_status in (UnitStatus.RESERVED, UnitStatus.IN_TRANSIT):
                        alert_title = f"URGENT: Sibling Unit {sibling.unit_barcode} ({sib_old_status}) Discarded"
                        alert_msg = (
                            f"Sibling unit {sibling.unit_barcode} from donation {locked_unit.donation_record_id} "
                            f"was auto-discarded after {locked_unit.unit_barcode} tested reactive ({reactive_label})."
                        )
                        SystemAlert.objects.create(
                            blood_bank=sibling.blood_bank,
                            severity=AlertSeverity.CRITICAL,
                            title=alert_title[:200],
                            message=alert_msg,
                        )
                        NotificationService.notify_bank_staff(
                            blood_bank=sibling.blood_bank,
                            title=alert_title[:200],
                            message=alert_msg,
                            category=NotificationCategory.RECALL,
                            severity=AlertSeverity.CRITICAL,
                            related_object_type="BloodUnit",
                            related_object_id=sibling.id,
                        )

            # Defer donor to prevent future unsafe collections
            donor = locked_unit.donation_record.donor
            if not donor.is_permanently_deferred:
                donor.is_permanently_deferred = True
                donor.deferral_reason = (
                    f"TTI reactive/positive screening ({reactive_label}) on unit "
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
        elif not is_safe:
            # INDETERMINATE / PENDING result: never leave unit allocatable!
            if locked_unit.status in (UnitStatus.AVAILABLE, UnitStatus.TESTED_SAFE, UnitStatus.RESERVED):
                old_status = locked_unit.status
                locked_unit.status = UnitStatus.QUARANTINE
                locked_unit.save(update_fields=["status", "updated_at"])
                InventoryAuditLog.objects.create(
                    blood_unit=locked_unit,
                    performed_by=tested_by,
                    action="TTI_QUARANTINE_HOLD",
                    previous_status=old_status,
                    new_status=UnitStatus.QUARANTINE,
                    reason="Non-cleared TTI result (INDETERMINATE/PENDING); unit returned to QUARANTINE hold."
                )
                InventoryService.sync_inventory_aggregate(
                    locked_unit.blood_bank, locked_unit.blood_group, locked_unit.component_type
                )
                alert_title = f"TTI Hold: Unit {locked_unit.unit_barcode} Quarantined"
                alert_msg = (
                    f"Unit {locked_unit.unit_barcode} moved from {old_status} to QUARANTINE due to "
                    "PENDING or INDETERMINATE TTI marker(s)."
                )
                SystemAlert.objects.create(
                    blood_bank=locked_unit.blood_bank,
                    severity=AlertSeverity.WARNING,
                    title=alert_title[:200],
                    message=alert_msg,
                )
                NotificationService.notify_bank_staff(
                    blood_bank=locked_unit.blood_bank,
                    title=alert_title[:200],
                    message=alert_msg,
                    category=NotificationCategory.RECALL,
                    severity=AlertSeverity.WARNING,
                    related_object_type="BloodUnit",
                    related_object_id=locked_unit.id,
                )
            elif locked_unit.status in (UnitStatus.ISSUED_PATIENT, UnitStatus.TRANSFERRED):
                alert_title = f"TTI Lookback Warning: {locked_unit.unit_barcode} ({locked_unit.status})"
                alert_msg = (
                    f"INDETERMINATE/PENDING TTI update recorded on already-{locked_unit.status} unit "
                    f"{locked_unit.unit_barcode}. Verify confirmatory testing immediately."
                )
                InventoryAuditLog.objects.create(
                    blood_unit=locked_unit,
                    performed_by=tested_by,
                    action="TTI_INDETERMINATE_LOOKBACK",
                    previous_status=locked_unit.status,
                    new_status=locked_unit.status,
                    reason=alert_msg,
                )
                SystemAlert.objects.create(
                    blood_bank=locked_unit.blood_bank,
                    severity=AlertSeverity.WARNING,
                    title=alert_title[:200],
                    message=alert_msg,
                )
                NotificationService.notify_bank_staff(
                    blood_bank=locked_unit.blood_bank,
                    title=alert_title[:200],
                    message=alert_msg,
                    category=NotificationCategory.RECALL,
                    severity=AlertSeverity.WARNING,
                    related_object_type="BloodUnit",
                    related_object_id=locked_unit.id,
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
