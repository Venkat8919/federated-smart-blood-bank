"""
Business logic services for inter-bank transfer heuristics, DSS TFI calculation,
multi-stage human authorizations, atomic unit reservation, and cold-chain custody verification.
"""

import math
import hashlib
import uuid
from datetime import datetime, timezone, timedelta
from django.db import transaction
from django.core.exceptions import ValidationError
from blood_transfers.models import (
    BloodTransfer, BloodTransferItem, TransferApproval, BloodBankLocation,
    ShortageReport, SurplusListing, TransferRecommendation, TransferDispatch, ColdChainLog
)
from inventory.models import BloodUnit, InventoryAuditLog, DiscardLog, CLEARED_TTI_QUERY
from inventory.services import InventoryService
from notifications.models import NotificationCategory, SystemAlert
from notifications.services import NotificationService
from common.models import (
    TransferStatus, UnitStatus, BloodGroup, ComponentType,
    UrgencyLevel, AlertSeverity
)
from blood_requests.services import PRBC_COMPATIBLE_DONORS, PLASMA_COMPATIBLE_DONORS


# Component-specific safe transit temperature bounds (°C) per BLOOD_SHARING_WORKFLOW.md.
# Tuple format: (min_temp_c_inclusive_or_None, max_temp_c_inclusive_or_None)
COLD_CHAIN_TRANSIT_RANGES = {
    ComponentType.PACKED_RED_BLOOD_CELLS: (2.0, 10.0),
    ComponentType.WHOLE_BLOOD: (2.0, 10.0),
    ComponentType.PLATELET_CONCENTRATE: (20.0, 24.0),
    ComponentType.FRESH_FROZEN_PLASMA: (None, -18.0),
    ComponentType.CRYOPRECIPITATE: (None, -18.0),
}

SAFETY_BUFFER_HOURS = 12.0

COMPONENT_FORECAST_ALIASES = {
    ComponentType.PACKED_RED_BLOOD_CELLS: (ComponentType.PACKED_RED_BLOOD_CELLS, "PRBC"),
    "PRBC": (ComponentType.PACKED_RED_BLOOD_CELLS, "PRBC"),
    ComponentType.FRESH_FROZEN_PLASMA: (ComponentType.FRESH_FROZEN_PLASMA, "FFP"),
    "FFP": (ComponentType.FRESH_FROZEN_PLASMA, "FFP"),
    ComponentType.PLATELET_CONCENTRATE: (ComponentType.PLATELET_CONCENTRATE, "PLATELETS"),
    "PLATELETS": (ComponentType.PLATELET_CONCENTRATE, "PLATELETS"),
    ComponentType.CRYOPRECIPITATE: (ComponentType.CRYOPRECIPITATE, "CRYO"),
    "CRYO": (ComponentType.CRYOPRECIPITATE, "CRYO"),
    ComponentType.WHOLE_BLOOD: (ComponentType.WHOLE_BLOOD,),
}


def get_component_forecast_aliases(component_code: str) -> tuple[str, ...]:
    """Returns canonical and short forecast alias codes for a blood component."""
    return COMPONENT_FORECAST_ALIASES.get(component_code, (component_code,))


def is_cold_chain_temp_valid(component_code: str, temp_c: float) -> bool:
    """
    Validates temperature strictly against component-specific cold-chain bounds.
    Fails closed (returns False) for unknown components, NaN/Inf, or extreme readings.
    """
    if temp_c is None or not isinstance(temp_c, (int, float)):
        return False
    temp_val = float(temp_c)
    if math.isnan(temp_val) or math.isinf(temp_val) or temp_val < -90.0 or temp_val > 60.0:
        return False
    if component_code not in COLD_CHAIN_TRANSIT_RANGES:
        return False
    min_temp, max_temp = COLD_CHAIN_TRANSIT_RANGES[component_code]
    if min_temp is not None and temp_val < min_temp:
        return False
    if max_temp is not None and temp_val > max_temp:
        return False
    return True


def get_cold_chain_range_label(component_code: str) -> str:
    if component_code not in COLD_CHAIN_TRANSIT_RANGES:
        return "Unknown component range"
    min_temp, max_temp = COLD_CHAIN_TRANSIT_RANGES[component_code]
    if min_temp is None:
        return f"≤ {max_temp:.1f}°C"
    return f"{min_temp:.1f}°C to {max_temp:.1f}°C"


class TransferService:
    """
    Core Domain Service orchestrating the Inter-Bank Blood Sharing and Decision Support System (DSS).
    """

    @staticmethod
    def haversine_distance_km(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
        """
        Calculates great-circle distance between two geographic coordinates in kilometers.
        """
        r = 6371.0  # Earth's radius in kilometers
        d_lat = math.radians(lat2 - lat1)
        d_lon = math.radians(lon2 - lon1)
        a = (
            math.sin(d_lat / 2) ** 2
            + math.cos(math.radians(lat1))
            * math.cos(math.radians(lat2))
            * math.sin(d_lon / 2) ** 2
        )
        c = 2 * math.atan2(math.sqrt(a), math.sqrt(1 - a))
        return round(r * c, 2)

    @staticmethod
    def get_bank_coordinates(blood_bank) -> tuple[float, float]:
        """
        Retrieves latitude and longitude from BloodBankLocation profile or BloodBank base record.
        Includes safe fallback if coordinates are unconfigured.
        """
        if hasattr(blood_bank, "location_profile") and blood_bank.location_profile:
            loc = blood_bank.location_profile
            if loc.latitude is not None and loc.longitude is not None:
                return float(loc.latitude), float(loc.longitude)
        if blood_bank and blood_bank.latitude is not None and blood_bank.longitude is not None:
            return float(blood_bank.latitude), float(blood_bank.longitude)
        return 28.6139, 77.2090  # Default geographic anchor

    @staticmethod
    def generate_signature_hash(transfer_id: str, stage: str, decision: str, user_id: str) -> str:
        """
        Generates SHA-256 cryptographic audit signature for human transfer authorizations.
        """
        timestamp = datetime.now(timezone.utc).isoformat()
        payload = f"{transfer_id}:{stage}:{decision}:{user_id}:{timestamp}"
        return hashlib.sha256(payload.encode()).hexdigest()

    # =========================================================================
    # 1. SHORTAGE REPORTING & IDENTIFICATION
    # =========================================================================

    @staticmethod
    def report_shortage(
        blood_bank,
        blood_group: str,
        component_type,
        units_needed: int,
        urgency: str = UrgencyLevel.URGENT,
        reported_by=None,
        clinical_reason: str = ""
    ) -> ShortageReport:
        """
        Records a formal shortage declaration and generates an urgent system alert.
        """
        if units_needed <= 0:
            raise ValidationError("Units needed must be at least 1.")

        report_num = f"SHT-{datetime.now(timezone.utc).strftime('%Y%m%d%H%M%S')}-{uuid.uuid4().hex[:6].upper()}"
        shortage = ShortageReport.objects.create(
            report_number=report_num,
            blood_bank=blood_bank,
            blood_group=blood_group,
            component_type=component_type,
            units_needed=units_needed,
            urgency=urgency,
            clinical_reason=clinical_reason,
            reported_by=reported_by,
            is_active=True
        )

        severity = AlertSeverity.CRITICAL if urgency == UrgencyLevel.EMERGENCY_CODE_RED else AlertSeverity.WARNING
        SystemAlert.objects.create(
            blood_bank=blood_bank,
            severity=severity,
            title=f"Inventory Shortage: {units_needed}x {shortage.get_blood_group_display()} {component_type.name}",
            message=f"Urgent shortage reported by {blood_bank.name}. Seeking regional inter-bank surplus."
        )

        return shortage

    @staticmethod
    def identify_shortages(blood_bank=None):
        """
        Returns all active shortage reports across the regional network.
        """
        qs = ShortageReport.objects.filter(is_active=True).select_related(
            "blood_bank", "component_type", "reported_by"
        )
        if blood_bank:
            qs = qs.filter(blood_bank=blood_bank)
        return qs

    # =========================================================================
    # 2. SURPLUS IDENTIFICATION
    # =========================================================================

    @staticmethod
    def identify_surplus(blood_bank=None, min_days_to_expiry: int = 2, safety_stock_buffer: int = 5) -> list[dict]:
        """
        Scans available blood inventory to identify surplus stock eligible for sharing.
        Units must be in AVAILABLE status, passed TTI screening, and have remaining shelf life.
        Adjusts shareable surplus by subtracting cached 7-day forecasted demand + safety stock buffer,
        while preserving `available_quantity` for backward compatibility.
        """
        from analytics.models import DemandForecastRecord

        now = datetime.now(timezone.utc)
        min_expiry = now + timedelta(days=min_days_to_expiry)
        expiry_risk_cutoff = now + timedelta(days=5)

        qs = BloodUnit.objects.filter(
            status=UnitStatus.AVAILABLE,
            expiry_date__gt=min_expiry,
        ).filter(CLEARED_TTI_QUERY).select_related("blood_bank", "component_type")

        if blood_bank:
            qs = qs.filter(blood_bank=blood_bank)

        # Aggregate surplus by blood bank, group, and component
        surplus_summary = {}
        for unit in qs:
            key = (unit.blood_bank_id, unit.blood_group, unit.component_type_id)
            if key not in surplus_summary:
                surplus_summary[key] = {
                    "blood_bank_id": unit.blood_bank_id,
                    "blood_bank_name": unit.blood_bank.name,
                    "blood_group": unit.blood_group,
                    "blood_group_display": unit.get_blood_group_display(),
                    "component_type_id": unit.component_type_id,
                    "component_code": unit.component_type.code,
                    "component_name": unit.component_type.name,
                    "available_quantity": 0,
                    "expiry_risk_units_5d": 0,
                    "earliest_expiry": unit.expiry_date,
                }
            surplus_summary[key]["available_quantity"] += 1
            if unit.expiry_date <= expiry_risk_cutoff:
                surplus_summary[key]["expiry_risk_units_5d"] += 1
            if unit.expiry_date < surplus_summary[key]["earliest_expiry"]:
                surplus_summary[key]["earliest_expiry"] = unit.expiry_date

        # Attach forecast-adjusted shareable surplus matching the exact component (and known aliases)
        results = []
        for entry in surplus_summary.values():
            comp_aliases = get_component_forecast_aliases(entry["component_code"])
            fc_row = (
                DemandForecastRecord.objects.filter(
                    blood_bank_id=entry["blood_bank_id"],
                    blood_group=entry["blood_group"],
                    component_code__in=comp_aliases,
                    horizon_days=7,
                )
                .order_by("-created_at")
                .first()
            )
            forecast_7d = round(float(fc_row.predicted_total_units), 2) if fc_row else 0.0
            reserved_needed = math.ceil(forecast_7d) + safety_stock_buffer if fc_row else safety_stock_buffer
            entry["forecast_demand_7d"] = forecast_7d
            entry["safety_stock_buffer"] = safety_stock_buffer
            entry["shareable_surplus"] = max(0, entry["available_quantity"] - reserved_needed)
            entry["is_forecast_adjusted"] = fc_row is not None
            entry["expiry_priority_score"] = (
                round(entry["expiry_risk_units_5d"] / max(1, entry["available_quantity"]), 2)
            )
            results.append(entry)

        results.sort(key=lambda r: (-r["expiry_risk_units_5d"], -r["shareable_surplus"]))
        return results

    # =========================================================================
    # 3. DECISION SUPPORT SYSTEM (DSS) & TRANSFER RECOMMENDATIONS
    # =========================================================================

    @staticmethod
    def get_compatible_donor_groups(recipient_group: str, component_code: str) -> list[str]:
        """
        Determines compatible blood groups based on cellular vs plasma transfusion rules.
        """
        if component_code in [ComponentType.PACKED_RED_BLOOD_CELLS, ComponentType.WHOLE_BLOOD]:
            return PRBC_COMPATIBLE_DONORS.get(recipient_group, [recipient_group])
        elif component_code in [ComponentType.FRESH_FROZEN_PLASMA, ComponentType.CRYOPRECIPITATE]:
            return PLASMA_COMPATIBLE_DONORS.get(recipient_group, [recipient_group])
        # Platelets: strongly prefer identical
        return [recipient_group]

    @staticmethod
    def generate_transfer_recommendations(
        requesting_bank,
        blood_group: str,
        component_type,
        units_requested: int,
        urgency: str = UrgencyLevel.ROUTINE,
        shortage_report=None,
    ) -> list[dict]:
        """
        Evaluates potential supplying blood banks using:
        1. BloodBankLocation policy (sharing enabled, service radius km, max transit hours).
        2. Biological ABO/Rh & component compatibility rules.
        3. Transit-adjusted shelf-life margin (>= transit + 12h safety buffer).
        4. Supplying bank's forecasted 7-day demand (cached DemandForecastRecord) and safety buffer.
        5. Human-readable explanation text & DSSRecommendationRecord persistence.
        """
        from hospitals.models import BloodBank
        from analytics.models import DSSRecommendationRecord, DemandForecastRecord, MLModelVersion

        req_lat, req_lon = TransferService.get_bank_coordinates(requesting_bank)
        compatible_groups = TransferService.get_compatible_donor_groups(blood_group, component_type.code)
        now = datetime.now(timezone.utc)
        safety_stock_buffer = 5

        active_mv = MLModelVersion.objects.filter(model_type="FEDAVG_LSTM", is_active=True).first()
        candidate_banks = (
            BloodBank.objects.filter(is_active=True)
            .exclude(id=requesting_bank.id)
            .select_related("location_profile")
        )
        recommendations = []

        for candidate in candidate_banks:
            loc = getattr(candidate, "location_profile", None)
            if loc is not None and not loc.is_interbank_sharing_enabled:
                continue

            max_distance_km = float(loc.service_radius_km) if (loc is not None and loc.service_radius_km) else 250.0
            max_transit_hrs = float(loc.max_transit_time_hours) if (loc is not None and loc.max_transit_time_hours) else 6.0

            # 1. Distance & Estimated Transit Time (avg speed 45 km/h)
            cand_lat, cand_lon = TransferService.get_bank_coordinates(candidate)
            distance = TransferService.haversine_distance_km(req_lat, req_lon, cand_lat, cand_lon)
            transit_hours = round(max(distance / 45.0, 0.5), 2)

            if distance > max_distance_km or transit_hours > max_transit_hrs:
                continue

            # 2. Query eligible candidate units (AVAILABLE, unexpired, safety margin > transit + 12h)
            min_required_expiry = now + timedelta(hours=(transit_hours + SAFETY_BUFFER_HOURS))
            eligible_units = BloodUnit.objects.filter(
                blood_bank=candidate,
                component_type=component_type,
                blood_group__in=compatible_groups,
                status=UnitStatus.AVAILABLE,
                expiry_date__gt=min_required_expiry,
            ).filter(CLEARED_TTI_QUERY).order_by("expiry_date")

            eligible_count = eligible_units.count()
            if eligible_count == 0:
                continue

            earliest_expiry = eligible_units.first().expiry_date
            remaining_shelf_life_hours = max((earliest_expiry - now).total_seconds() / 3600.0, 0.0)

            # 3. Look up supplying bank's latest forecasted 7-day demand (fast DB query, preserves <100ms SLA)
            latest_fc = (
                DemandForecastRecord.objects.filter(
                    blood_bank=candidate,
                    blood_group=blood_group,
                    component_code__in=get_component_forecast_aliases(component_type.code),
                    horizon_days=7,
                )
                .order_by("-created_at")
                .first()
            )
            supplier_forecast_demand = round(float(latest_fc.predicted_total_units), 2) if latest_fc else 0.0
            shareable_surplus = int(eligible_count - math.ceil(supplier_forecast_demand) - (safety_stock_buffer if latest_fc else 0))
            is_safe_recommended = True if not latest_fc else (shareable_surplus >= 1)

            # 4. Factor Scores in [0.0, 1.0]
            exact_match_available = eligible_units.filter(blood_group=blood_group).exists()
            compat_label = "EXACT" if exact_match_available else "COMPATIBLE_ALTERNATIVE"
            s_comp = 1.0 if exact_match_available else 0.85

            s_dist = max(0.0, round(1.0 - (distance / max(max_distance_km, 1.0)), 3))
            total_shelf_hours = max(component_type.shelf_life_days * 24.0, 1.0)
            s_exp = min(1.0, max(0.0, round((remaining_shelf_life_hours - transit_hours) / total_shelf_hours, 3)))

            # Penalize availability score if supplying bank lacks post-forecast buffer
            effective_avail = max(0, shareable_surplus) if latest_fc else eligible_count
            if effective_avail > 0:
                s_avail = min(1.0, round(effective_avail / float(max(units_requested, 1)), 3))
            else:
                s_avail = min(0.35, round((eligible_count / float(max(units_requested, 1))) * 0.35, 3))

            if urgency == UrgencyLevel.EMERGENCY_CODE_RED:
                s_prio = 1.0
            elif urgency == UrgencyLevel.URGENT:
                s_prio = 0.75
            else:
                s_prio = 0.50

            # Composite TFI: w1=0.30, w2=0.25, w3=0.20, w4=0.15, w5=0.10
            tfi = round(
                (0.30 * s_comp) +
                (0.25 * s_dist) +
                (0.20 * s_exp) +
                (0.15 * s_avail) +
                (0.10 * s_prio),
                2,
            )

            surplus_clause = (
                f"Supplier 7-day forecast demand is {supplier_forecast_demand:.1f} units "
                f"(shareable surplus after {safety_stock_buffer}-unit buffer: {shareable_surplus} units)."
                if latest_fc
                else "No recent supplier forecast snapshot found; surplus computed from live eligible stock only."
            )
            explanation_text = (
                f"{candidate.name} ({distance:.1f} km, ~{transit_hours:.2f} h transit) holds "
                f"{eligible_count} compatible ({compat_label}) unexpired {component_type.name} unit(s) "
                f"with {remaining_shelf_life_hours:.0f} h earliest shelf life. {surplus_clause} "
                f"Composite TFI: {tfi:.2f}."
            )
            if not is_safe_recommended:
                explanation_text += " Caution: transferring may dip supplier below its 7-day forecasted demand + buffer."

            scores_payload = {
                "compatibility": s_comp,
                "distance": s_dist,
                "expiry_margin": s_exp,
                "availability": s_avail,
                "priority": s_prio,
                "composite_tfi": tfi,
            }

            try:
                DSSRecommendationRecord.objects.create(
                    requesting_bank=requesting_bank,
                    supplying_bank=candidate,
                    shortage_report=shortage_report,
                    forecast_record=latest_fc,
                    model_version=active_mv,
                    blood_group=blood_group,
                    component_code=component_type.code,
                    units_requested=units_requested,
                    supplying_available_units=eligible_count,
                    supplying_forecast_demand=supplier_forecast_demand,
                    supplying_shareable_surplus=shareable_surplus,
                    distance_km=distance,
                    estimated_transit_hours=transit_hours,
                    compatibility_type=compat_label,
                    composite_tfi_score=tfi,
                    scores=scores_payload,
                    explanation_text=explanation_text,
                    is_safe_recommended=is_safe_recommended,
                )
            except Exception:
                pass

            recommendations.append({
                "supplying_bank_id": str(candidate.id),
                "supplying_bank_name": candidate.name,
                "city": candidate.city,
                "distance_km": distance,
                "estimated_transit_hours": transit_hours,
                "eligible_units_available": eligible_count,
                "supplying_forecast_demand": supplier_forecast_demand,
                "supplying_shareable_surplus": shareable_surplus,
                "is_safe_recommended": is_safe_recommended,
                "earliest_expiry": earliest_expiry.isoformat(),
                "remaining_shelf_life_hours": round(remaining_shelf_life_hours, 1),
                "compatibility_type": compat_label,
                "explanation_text": explanation_text,
                "scores": scores_payload,
                "clinical_decision_support_notice": (
                    "Algorithmic transfer recommendation only. Non-autonomous DSS. "
                    "Authorized human verification and physical laboratory crossmatching "
                    "are mandatory prior to patient administration."
                ),
            })

        # Sort descending by (is_safe_recommended, composite_tfi) so surplus banks always rank first
        recommendations.sort(key=lambda r: (r["is_safe_recommended"], r["scores"]["composite_tfi"]), reverse=True)
        return recommendations

    # =========================================================================
    # 4. TRANSFER CREATION & MULTI-PARTY AUTHORIZATION WORKFLOW
    # =========================================================================

    @staticmethod
    def initiate_transfer(
        requesting_bank,
        supplying_bank,
        blood_group: str,
        component_type,
        units_requested: int,
        priority: str = UrgencyLevel.ROUTINE,
        requester_officer=None,
        clinical_justification: str = "",
        shortage_report: ShortageReport = None
    ) -> BloodTransfer:
        """
        Step 1 of Handshake: Requesting Medical Officer creates formal transfer request.
        """
        if units_requested <= 0:
            raise ValidationError("Units requested must be at least 1.")
        if requesting_bank.id == supplying_bank.id:
            raise ValidationError("Requesting and supplying blood banks must be different.")
        if shortage_report and shortage_report.blood_bank_id != requesting_bank.id:
            raise ValidationError("Shortage report does not belong to the requesting blood bank.")

        transfer_num = f"TRF-{datetime.now(timezone.utc).strftime('%Y%m%d%H%M%S')}-{uuid.uuid4().hex[:6].upper()}"
        transfer = BloodTransfer.objects.create(
            transfer_number=transfer_num,
            requesting_bank=requesting_bank,
            supplying_bank=supplying_bank,
            blood_group=blood_group,
            component_type=component_type,
            units_requested=units_requested,
            units_approved=0,
            priority=priority,
            status=TransferStatus.REQUESTED,
            requester_officer=requester_officer,
            clinical_justification=clinical_justification,
            shortage_report=shortage_report
        )

        # Compute initial TFI
        TransferService.calculate_tfi(transfer)

        # Record Initiation Approval
        sig_hash = TransferService.generate_signature_hash(
            str(transfer.id), TransferApproval.Stage.REQUEST_INITIATION,
            TransferApproval.Decision.APPROVED, str(requester_officer.id if requester_officer else "system")
        )
        TransferApproval.objects.create(
            transfer=transfer,
            approver=requester_officer,
            stage=TransferApproval.Stage.REQUEST_INITIATION,
            decision=TransferApproval.Decision.APPROVED,
            digital_signature_hash=sig_hash,
            comments=f"Requisition initiated for {units_requested} units of {transfer.get_blood_group_display()} {component_type.name}.",
            clinical_crossmatch_acknowledged=True
        )

        # Notify supplying blood bank
        SystemAlert.objects.create(
            blood_bank=supplying_bank,
            severity=AlertSeverity.WARNING,
            title=f"Incoming Blood Transfer Request {transfer.transfer_number}",
            message=f"{requesting_bank.name} has requested {units_requested}x {transfer.get_blood_group_display()} {component_type.name} [{transfer.get_priority_display()}]."
        )
        NotificationService.notify_bank_staff(
            blood_bank=supplying_bank,
            title=f"Incoming Transfer Request: {transfer.transfer_number}",
            message=f"{requesting_bank.name} requested {units_requested}x {transfer.get_blood_group_display()} {component_type.name}.",
            category=NotificationCategory.TRANSFER,
            severity=AlertSeverity.WARNING,
            related_object_type="BloodTransfer",
            related_object_id=transfer.id,
        )

        return transfer

    @staticmethod
    def calculate_tfi(transfer: BloodTransfer) -> TransferRecommendation:
        """
        Calculates and persists Transfer Feasibility Index (TFI) metrics for decision support.
        """
        req_lat, req_lon = TransferService.get_bank_coordinates(transfer.requesting_bank)
        sup_lat, sup_lon = TransferService.get_bank_coordinates(transfer.supplying_bank)

        dist = TransferService.haversine_distance_km(req_lat, req_lon, sup_lat, sup_lon)
        est_hours = round(max(dist / 45.0, 0.5), 2)
        comp_score = 1.0
        shelf_life_margin = 48.0

        tfi = round(max(0.0, min(1.0, 1.0 - (dist / 250.0) * 0.3)), 2)

        rec, _ = TransferRecommendation.objects.update_or_create(
            transfer_request=transfer,
            defaults={
                "distance_km": dist,
                "estimated_transit_hours": est_hours,
                "compatibility_score": comp_score,
                "shelf_life_margin_hours": shelf_life_margin,
                "composite_tfi_score": tfi
            }
        )
        return rec

    @staticmethod
    @transaction.atomic
    def supplier_approve_transfer(transfer: BloodTransfer, officer, units_approved: int):
        """
        Foundation compatibility method: Supplying medical officer authorizes unit reservation.
        """
        locked_transfer = BloodTransfer.objects.select_for_update(of=("self",)).get(id=transfer.id)
        if locked_transfer.status not in (TransferStatus.PROPOSED, TransferStatus.REQUESTED):
            raise ValidationError(
                f"Transfer cannot be approved from {locked_transfer.status} status."
            )
        if units_approved <= 0 or units_approved > locked_transfer.units_requested:
            raise ValidationError("Approved units must be between 1 and units requested.")

        locked_transfer.supplier_officer = officer
        locked_transfer.units_approved = units_approved
        locked_transfer.status = TransferStatus.SUPPLIER_APPROVED
        locked_transfer.save(update_fields=["supplier_officer", "units_approved", "status", "updated_at"])
        return locked_transfer

    @staticmethod
    @transaction.atomic
    def verify_and_accept_dispatch(dispatch: TransferDispatch, officer, arrival_temp: float):
        """
        Foundation compatibility method: Receiving officer inspects cold-chain and accepts inventory.
        Uses component-specific cold-chain temperature validation.
        """
        locked_dispatch = (
            TransferDispatch.objects.select_for_update(of=("self",))
            .select_related("transfer_request__component_type")
            .get(id=dispatch.id)
        )
        locked_transfer = locked_dispatch.transfer_request
        component_code = locked_transfer.component_type.code
        is_breach = (not is_cold_chain_temp_valid(component_code, arrival_temp)) or locked_dispatch.is_cold_chain_breached

        locked_dispatch.receiving_officer = officer
        locked_dispatch.arrival_temperature = arrival_temp
        locked_dispatch.delivered_at = datetime.now(timezone.utc)
        locked_dispatch.is_cold_chain_breached = is_breach
        locked_dispatch.save(update_fields=[
            "receiving_officer", "arrival_temperature", "delivered_at",
            "is_cold_chain_breached", "updated_at"
        ])

        if is_breach:
            locked_transfer.status = TransferStatus.REJECTED_ON_ARRIVAL
        else:
            locked_transfer.status = TransferStatus.DELIVERED_VERIFIED
        locked_transfer.save(update_fields=["status", "updated_at"])

        # Keep caller's in-memory reference consistent for compatibility tests
        dispatch.is_cold_chain_breached = is_breach
        dispatch.arrival_temperature = arrival_temp
        dispatch.receiving_officer = officer
        dispatch.delivered_at = locked_dispatch.delivered_at
        return locked_dispatch

    @staticmethod
    @transaction.atomic
    def supplier_authorize_and_reserve(
        transfer: BloodTransfer,
        officer,
        units_approved: int,
        clinical_notes: str = "",
        crossmatch_acknowledged: bool = True
    ) -> BloodTransfer:
        """
        Step 2 of Handshake: Supplying Medical Officer authorizes release.
        Locks TransferRequest and eligible BloodUnits atomically to prevent double-reservation.
        Enforces transit time + safety buffer expiry margin and prefers exact ABO/Rh match.
        """
        locked_transfer = (
            BloodTransfer.objects.select_for_update(of=("self",))
            .select_related("requesting_bank", "supplying_bank", "component_type")
            .get(id=transfer.id)
        )
        if locked_transfer.status not in (TransferStatus.PROPOSED, TransferStatus.REQUESTED):
            raise ValidationError(
                f"Transfer cannot be approved from {locked_transfer.status} status."
            )
        if locked_transfer.requesting_bank_id == locked_transfer.supplying_bank_id:
            raise ValidationError("Requesting and supplying blood banks must be different.")
        if units_approved <= 0 or units_approved > locked_transfer.units_requested:
            raise ValidationError(f"Approved units must be between 1 and {locked_transfer.units_requested}.")

        if not crossmatch_acknowledged:
            raise ValidationError("Clinical sign-off requires explicit acknowledgement that physical crossmatch is mandatory.")

        now = datetime.now(timezone.utc)
        req_lat, req_lon = TransferService.get_bank_coordinates(locked_transfer.requesting_bank)
        sup_lat, sup_lon = TransferService.get_bank_coordinates(locked_transfer.supplying_bank)
        distance_km = TransferService.haversine_distance_km(req_lat, req_lon, sup_lat, sup_lon)
        transit_hours = max(distance_km / 45.0, 0.5)
        min_required_expiry = now + timedelta(hours=(transit_hours + SAFETY_BUFFER_HOURS))

        compatible_groups = TransferService.get_compatible_donor_groups(
            locked_transfer.blood_group, locked_transfer.component_type.code
        )

        # 1. Atomically lock eligible units (prefer exact ABO/Rh match, FEFO within each tier)
        exact_units = list(
            BloodUnit.objects.select_for_update(of=("self",)).filter(
                blood_bank=locked_transfer.supplying_bank,
                component_type=locked_transfer.component_type,
                blood_group=locked_transfer.blood_group,
                status=UnitStatus.AVAILABLE,
                expiry_date__gt=min_required_expiry,
            ).filter(CLEARED_TTI_QUERY).order_by("expiry_date", "id")[:units_approved]
        )
        candidate_units = exact_units
        remaining = units_approved - len(candidate_units)
        if remaining > 0:
            alt_groups = [g for g in compatible_groups if g != locked_transfer.blood_group]
            if alt_groups:
                alt_units = list(
                    BloodUnit.objects.select_for_update(of=("self",)).filter(
                        blood_bank=locked_transfer.supplying_bank,
                        component_type=locked_transfer.component_type,
                        blood_group__in=alt_groups,
                        status=UnitStatus.AVAILABLE,
                        expiry_date__gt=min_required_expiry,
                    ).filter(CLEARED_TTI_QUERY).order_by("expiry_date", "id")[:remaining]
                )
                candidate_units.extend(alt_units)

        if len(candidate_units) < units_approved:
            raise ValidationError(
                f"Insufficient eligible stock with required transit + {int(SAFETY_BUFFER_HOURS)}h safety margin. "
                f"Requested {units_approved} units, but only {len(candidate_units)} available."
            )

        # Re-verify TTI clearance under row locks on InfectiousTestRecord (fail-closed)
        InventoryService.assert_units_tti_cleared(
            candidate_units, action_label="transfer reservation"
        )

        # 2. Reserve each unit and create BloodTransferItem
        for unit in candidate_units:
            old_status = unit.status
            unit.status = UnitStatus.RESERVED
            unit.save(update_fields=["status", "updated_at"])

            BloodTransferItem.objects.create(
                transfer=locked_transfer,
                blood_unit=unit,
                status="RESERVED",
                notes=f"Reserved by supplying medical officer {officer.username} for transfer {locked_transfer.transfer_number}."
            )

            InventoryAuditLog.objects.create(
                blood_unit=unit,
                performed_by=officer,
                action="RESERVE_FOR_TRANSFER",
                previous_status=old_status,
                new_status=UnitStatus.RESERVED,
                reason=f"Reserved for inter-bank transfer {locked_transfer.transfer_number} to {locked_transfer.requesting_bank.name}."
            )

        # 3. Synchronize inventory aggregates for supplying bank
        for group in set(u.blood_group for u in candidate_units):
            InventoryService.sync_inventory_aggregate(
                locked_transfer.supplying_bank, group, locked_transfer.component_type
            )

        # 4. Update transfer record
        locked_transfer.supplier_officer = officer
        locked_transfer.units_approved = units_approved
        locked_transfer.status = TransferStatus.SUPPLIER_APPROVED
        locked_transfer.clinical_verification_notes = clinical_notes
        locked_transfer.save(update_fields=[
            "supplier_officer", "units_approved", "status",
            "clinical_verification_notes", "updated_at"
        ])

        # 5. Record Supplier Authorization Approval
        sig_hash = TransferService.generate_signature_hash(
            str(locked_transfer.id), TransferApproval.Stage.SUPPLIER_AUTHORIZATION,
            TransferApproval.Decision.APPROVED, str(officer.id)
        )
        TransferApproval.objects.create(
            transfer=locked_transfer,
            approver=officer,
            stage=TransferApproval.Stage.SUPPLIER_AUTHORIZATION,
            decision=TransferApproval.Decision.APPROVED,
            digital_signature_hash=sig_hash,
            comments=clinical_notes or f"Authorized release of {units_approved} units.",
            clinical_crossmatch_acknowledged=crossmatch_acknowledged
        )

        # 6. Notify requesting blood bank
        SystemAlert.objects.create(
            blood_bank=locked_transfer.requesting_bank,
            severity=AlertSeverity.INFO,
            title=f"Transfer Approved: {locked_transfer.transfer_number}",
            message=f"{locked_transfer.supplying_bank.name} has approved and reserved {units_approved} units. Ready for confirmation."
        )
        NotificationService.notify_bank_staff(
            blood_bank=locked_transfer.requesting_bank,
            title=f"Transfer Approved: {locked_transfer.transfer_number}",
            message=f"{locked_transfer.supplying_bank.name} approved {units_approved} units for transfer {locked_transfer.transfer_number}.",
            category=NotificationCategory.TRANSFER,
            severity=AlertSeverity.INFO,
            related_object_type="BloodTransfer",
            related_object_id=locked_transfer.id,
        )

        return locked_transfer

    @staticmethod
    @transaction.atomic
    def supplier_reject_transfer(transfer: BloodTransfer, officer, rejection_reason: str) -> BloodTransfer:
        """
        Supplying Medical Officer rejects transfer request with mandatory clinical justification.
        """
        if not rejection_reason:
            raise ValidationError("Rejection reason is mandatory.")

        locked_transfer = (
            BloodTransfer.objects.select_for_update(of=("self",))
            .select_related("requesting_bank", "supplying_bank")
            .get(id=transfer.id)
        )
        if locked_transfer.status not in (TransferStatus.PROPOSED, TransferStatus.REQUESTED):
            raise ValidationError(
                f"Transfer cannot be rejected from {locked_transfer.status} status."
            )

        locked_transfer.supplier_officer = officer
        locked_transfer.status = TransferStatus.SUPPLIER_REJECTED
        locked_transfer.rejection_reason = rejection_reason
        locked_transfer.save(update_fields=["supplier_officer", "status", "rejection_reason", "updated_at"])

        sig_hash = TransferService.generate_signature_hash(
            str(locked_transfer.id), TransferApproval.Stage.SUPPLIER_AUTHORIZATION,
            TransferApproval.Decision.REJECTED, str(officer.id)
        )
        TransferApproval.objects.create(
            transfer=locked_transfer,
            approver=officer,
            stage=TransferApproval.Stage.SUPPLIER_AUTHORIZATION,
            decision=TransferApproval.Decision.REJECTED,
            digital_signature_hash=sig_hash,
            comments=rejection_reason,
            clinical_crossmatch_acknowledged=True
        )

        SystemAlert.objects.create(
            blood_bank=locked_transfer.requesting_bank,
            severity=AlertSeverity.WARNING,
            title=f"Transfer Declined: {locked_transfer.transfer_number}",
            message=f"{locked_transfer.supplying_bank.name} declined request: {rejection_reason}"
        )
        NotificationService.notify_bank_staff(
            blood_bank=locked_transfer.requesting_bank,
            title=f"Transfer Declined: {locked_transfer.transfer_number}",
            message=f"{locked_transfer.supplying_bank.name} declined {locked_transfer.transfer_number}: {rejection_reason}",
            category=NotificationCategory.TRANSFER,
            severity=AlertSeverity.WARNING,
            related_object_type="BloodTransfer",
            related_object_id=locked_transfer.id,
        )

        return locked_transfer

    @staticmethod
    @transaction.atomic
    def requester_confirm_transfer(transfer: BloodTransfer, officer, comments: str = "") -> BloodTransfer:
        """
        Step 3 of Handshake: Requesting Medical Officer accepts transfer terms and confirms dispatch.
        """
        locked_transfer = (
            BloodTransfer.objects.select_for_update(of=("self",))
            .select_related("requesting_bank", "supplying_bank")
            .get(id=transfer.id)
        )
        if locked_transfer.status != TransferStatus.SUPPLIER_APPROVED:
            raise ValidationError("Transfer must be in SUPPLIER_APPROVED status before confirmation.")

        locked_transfer.status = TransferStatus.REQUESTER_CONFIRMED
        locked_transfer.save(update_fields=["status", "updated_at"])

        sig_hash = TransferService.generate_signature_hash(
            str(locked_transfer.id), TransferApproval.Stage.REQUESTER_ACCEPTANCE,
            TransferApproval.Decision.APPROVED, str(officer.id)
        )
        TransferApproval.objects.create(
            transfer=locked_transfer,
            approver=officer,
            stage=TransferApproval.Stage.REQUESTER_ACCEPTANCE,
            decision=TransferApproval.Decision.APPROVED,
            digital_signature_hash=sig_hash,
            comments=comments or "Requester confirmed transfer terms and requested dispatch.",
            clinical_crossmatch_acknowledged=True
        )

        SystemAlert.objects.create(
            blood_bank=locked_transfer.supplying_bank,
            severity=AlertSeverity.INFO,
            title=f"Transfer Confirmed: {locked_transfer.transfer_number}",
            message=f"{locked_transfer.requesting_bank.name} confirmed terms. Please package and dispatch cold-chain shipper."
        )

        return locked_transfer

    # =========================================================================
    # 5. PACKAGING, DISPATCH & COLD-CHAIN TELEMETRY
    # =========================================================================

    @staticmethod
    @transaction.atomic
    def package_transfer(transfer: BloodTransfer, officer, notes: str = "") -> BloodTransfer:
        """
        Records packaging of units into temperature-controlled shipper container.
        """
        locked_transfer = BloodTransfer.objects.select_for_update(of=("self",)).get(id=transfer.id)
        if locked_transfer.status != TransferStatus.REQUESTER_CONFIRMED:
            raise ValidationError(
                f"Transfer must be in REQUESTER_CONFIRMED status prior to packaging (current: {locked_transfer.status})."
            )

        now = datetime.now(timezone.utc)
        items = list(locked_transfer.items.select_related("blood_unit"))
        if not items:
            raise ValidationError("Cannot package a transfer with no reserved blood units.")
        unit_ids = [item.blood_unit_id for item in items]
        locked_units = list(
            BloodUnit.objects.select_for_update(of=("self",))
            .filter(id__in=unit_ids)
            .order_by("id")
        )
        locked_units_map = {u.id: u for u in locked_units}
        for item in items:
            unit = locked_units_map[item.blood_unit_id]
            if unit.status != UnitStatus.RESERVED:
                raise ValidationError(
                    f"Cannot package unit {unit.unit_barcode}: expected RESERVED status, found {unit.status}."
                )
            if unit.expiry_date <= now:
                raise ValidationError(
                    f"Cannot package expired unit {unit.unit_barcode}."
                )
        InventoryService.assert_units_tti_cleared(
            locked_units, action_label="transfer packaging"
        )

        locked_transfer.status = TransferStatus.PACKAGED
        locked_transfer.save(update_fields=["status", "updated_at"])

        locked_transfer.items.all().update(status="PACKAGED")

        return locked_transfer

    @staticmethod
    @transaction.atomic
    def dispatch_transfer(
        transfer: BloodTransfer,
        container_code: str,
        courier_name: str,
        courier_contact: str,
        dispatch_temp: float,
        officer
    ) -> TransferDispatch:
        """
        Logs courier custody handover and departure temperature.
        Enforces strict PACKAGED state guard, component-specific cold-chain departure limits,
        and transitions reserved BloodUnit rows to IN_TRANSIT atomically.
        """
        if not container_code or not courier_name:
            raise ValidationError("Shipping container code and courier service name are required.")

        locked_transfer = (
            BloodTransfer.objects.select_for_update(of=("self",))
            .select_related("component_type", "requesting_bank", "supplying_bank")
            .get(id=transfer.id)
        )
        if locked_transfer.status != TransferStatus.PACKAGED:
            raise ValidationError(
                f"Transfer must be PACKAGED before dispatch (current: {locked_transfer.status})."
            )

        component_code = locked_transfer.component_type.code
        if not is_cold_chain_temp_valid(component_code, dispatch_temp):
            expected = get_cold_chain_range_label(component_code)
            raise ValidationError(
                f"Unsafe departure temperature ({dispatch_temp}°C) for {locked_transfer.component_type.name}. "
                f"Required cold-chain transit range: {expected}."
            )

        now = datetime.now(timezone.utc)
        items = list(locked_transfer.items.select_related("blood_unit"))
        if not items:
            raise ValidationError("Cannot dispatch a transfer with no reserved blood units.")
        unit_ids = [item.blood_unit_id for item in items]
        locked_units_map = {
            u.id: u
            for u in BloodUnit.objects.select_for_update(of=("self",)).filter(id__in=unit_ids).order_by("id")
        }
        for item in items:
            unit = locked_units_map[item.blood_unit_id]
            if unit.status != UnitStatus.RESERVED:
                raise ValidationError(
                    f"Cannot dispatch unit {unit.unit_barcode}: expected RESERVED status, found {unit.status}."
                )
            if unit.expiry_date <= now:
                raise ValidationError(
                    f"Cannot dispatch expired unit {unit.unit_barcode}."
                )
        InventoryService.assert_units_tti_cleared(
            list(locked_units_map.values()), action_label="transfer dispatch"
        )

        dispatch, _ = TransferDispatch.objects.update_or_create(
            transfer_request=locked_transfer,
            defaults={
                "shipping_container_code": container_code,
                "courier_service_name": courier_name,
                "courier_contact": courier_contact,
                "dispatch_temperature": dispatch_temp,
                "dispatched_at": now,
                "is_cold_chain_breached": False
            }
        )

        locked_transfer.status = TransferStatus.IN_TRANSIT
        locked_transfer.save(update_fields=["status", "updated_at"])

        for item in items:
            unit = locked_units_map[item.blood_unit_id]
            unit.status = UnitStatus.IN_TRANSIT
            unit.save(update_fields=["status", "updated_at"])
            item.status = "IN_TRANSIT"
            item.save(update_fields=["status", "updated_at"])
            InventoryAuditLog.objects.create(
                blood_unit=unit,
                performed_by=officer,
                action="TRANSFER_DISPATCHED",
                previous_status=UnitStatus.RESERVED,
                new_status=UnitStatus.IN_TRANSIT,
                reason=f"Dispatched in container {container_code} for transfer {locked_transfer.transfer_number}."
            )

        for group in set(locked_units_map[item.blood_unit_id].blood_group for item in items):
            InventoryService.sync_inventory_aggregate(
                locked_transfer.supplying_bank, group, locked_transfer.component_type
            )

        # Record initial reading
        ColdChainLog.objects.create(
            dispatch=dispatch,
            temperature_celsius=dispatch_temp,
            is_alert=False
        )

        sig_hash = TransferService.generate_signature_hash(
            str(locked_transfer.id), TransferApproval.Stage.DISPATCH_SIGN_OFF,
            TransferApproval.Decision.APPROVED, str(officer.id)
        )
        TransferApproval.objects.create(
            transfer=locked_transfer,
            approver=officer,
            stage=TransferApproval.Stage.DISPATCH_SIGN_OFF,
            decision=TransferApproval.Decision.APPROVED,
            digital_signature_hash=sig_hash,
            comments=f"Dispatched via {courier_name} (Container: {container_code}) at {dispatch_temp}°C.",
            clinical_crossmatch_acknowledged=True
        )

        SystemAlert.objects.create(
            blood_bank=locked_transfer.requesting_bank,
            severity=AlertSeverity.INFO,
            title=f"Shipment Dispatched: {locked_transfer.transfer_number}",
            message=f"Blood units in transit via {courier_name} ({courier_contact}). Container: {container_code}."
        )

        return dispatch

    @staticmethod
    @transaction.atomic
    def log_cold_chain_reading(dispatch: TransferDispatch, temperature: float) -> ColdChainLog:
        """
        Records in-transit IoT temperature sensor reading.
        Uses component-specific cold-chain bounds (incl. Cryoprecipitate <= -18.0°C).
        """
        if temperature is None or not isinstance(temperature, (int, float)) or not math.isfinite(float(temperature)):
            raise ValidationError("Temperature reading must be a finite numeric value.")
        locked_dispatch = (
            TransferDispatch.objects.select_for_update(of=("self",))
            .select_related("transfer_request__component_type", "transfer_request__requesting_bank")
            .get(id=dispatch.id)
        )
        if locked_dispatch.transfer_request.status != TransferStatus.IN_TRANSIT:
            raise ValidationError(
                f"Cold-chain telemetry can only be logged while transfer is IN_TRANSIT (current: {locked_dispatch.transfer_request.status})."
            )
        component_code = locked_dispatch.transfer_request.component_type.code
        is_breach = not is_cold_chain_temp_valid(component_code, temperature)

        log = ColdChainLog.objects.create(
            dispatch=locked_dispatch,
            temperature_celsius=temperature,
            is_alert=is_breach
        )

        if is_breach:
            locked_dispatch.is_cold_chain_breached = True
            locked_dispatch.save(update_fields=["is_cold_chain_breached", "updated_at"])

            SystemAlert.objects.create(
                blood_bank=locked_dispatch.transfer_request.requesting_bank,
                severity=AlertSeverity.CRITICAL,
                title=f"Cold-Chain Breach Alert: {locked_dispatch.transfer_request.transfer_number}",
                message=(
                    f"Container {locked_dispatch.shipping_container_code} recorded abnormal temperature "
                    f"of {temperature}°C in transit (required: {get_cold_chain_range_label(component_code)})."
                )
            )

        return log

    # =========================================================================
    # 6. ARRIVAL INSPECTION & ATOMIC INVENTORY HANDOFF
    # =========================================================================

    @staticmethod
    @transaction.atomic
    def verify_and_complete_transfer(
        transfer: BloodTransfer,
        officer,
        arrival_temp: float,
        target_storage_unit=None,
        inspection_notes: str = ""
    ) -> BloodTransfer:
        """
        Final Handshake & Receipt: Receiving Medical Officer inspects container on arrival.
        If cold-chain is verified safe across component-specific bounds, units transfer atomically.
        If cold-chain was breached, units are discarded as biohazard and never entered into stock.
        """
        locked_transfer = (
            BloodTransfer.objects.select_for_update(of=("self",))
            .select_related("requesting_bank", "supplying_bank", "component_type", "shortage_report")
            .get(id=transfer.id)
        )
        if locked_transfer.status != TransferStatus.IN_TRANSIT:
            raise ValidationError(
                f"Transfer must be IN_TRANSIT for arrival verification (current: {locked_transfer.status})."
            )
        if target_storage_unit and target_storage_unit.blood_bank_id != locked_transfer.requesting_bank_id:
            raise ValidationError("Target storage unit does not belong to the requesting blood bank.")

        dispatch = TransferDispatch.objects.select_for_update(of=("self",)).filter(transfer_request=locked_transfer).first()
        if not dispatch:
            raise ValidationError("Transfer has no associated dispatch record.")

        component_code = locked_transfer.component_type.code
        now = datetime.now(timezone.utc)

        is_breach = (not is_cold_chain_temp_valid(component_code, arrival_temp)) or dispatch.is_cold_chain_breached

        dispatch.receiving_officer = officer
        dispatch.arrival_temperature = arrival_temp
        dispatch.delivered_at = now
        dispatch.is_cold_chain_breached = is_breach
        dispatch.save(update_fields=[
            "receiving_officer", "arrival_temperature", "delivered_at",
            "is_cold_chain_breached", "updated_at"
        ])

        items = list(locked_transfer.items.select_related("blood_unit"))
        unit_ids = [item.blood_unit_id for item in items]
        locked_units_map = {
            u.id: u
            for u in BloodUnit.objects.select_for_update(of=("self",)).filter(id__in=unit_ids).order_by("id")
        }

        if not is_breach:
            # -----------------------------------------------------------------
            # SUCCESS: COLD-CHAIN MAINTAINED -> ATOMIC INVENTORY TRANSFER
            # -----------------------------------------------------------------
            for item in items:
                unit = locked_units_map[item.blood_unit_id]
                if unit.status != UnitStatus.IN_TRANSIT:
                    raise ValidationError(
                        f"Cannot admit unit {unit.unit_barcode}: expected IN_TRANSIT status, found {unit.status}."
                    )
                if unit.expiry_date <= now:
                    raise ValidationError(
                        f"Cannot admit expired unit {unit.unit_barcode} into inventory."
                    )
            InventoryService.assert_units_tti_cleared(
                list(locked_units_map.values()), action_label="transfer receipt acceptance"
            )

            locked_transfer.status = TransferStatus.DELIVERED_VERIFIED
            locked_transfer.save(update_fields=["status", "updated_at"])

            for item in items:
                unit = locked_units_map[item.blood_unit_id]
                old_bank = unit.blood_bank
                old_status = unit.status

                unit.blood_bank = locked_transfer.requesting_bank
                unit.status = UnitStatus.AVAILABLE
                # Always reassign storage_unit so old supplying bank FK is never retained.
                unit.storage_unit = target_storage_unit
                unit.save(update_fields=["blood_bank", "status", "storage_unit", "updated_at"])

                item.status = "DELIVERED_VERIFIED"
                item.notes = f"Verified arrival at {arrival_temp}°C. Transferred to {locked_transfer.requesting_bank.name}."
                item.save(update_fields=["status", "notes", "updated_at"])

                InventoryAuditLog.objects.create(
                    blood_unit=unit,
                    performed_by=officer,
                    action="TRANSFER_RECEIPT_ACCEPTED",
                    previous_status=old_status,
                    new_status=UnitStatus.AVAILABLE,
                    reason=f"Inter-bank transfer {locked_transfer.transfer_number} received from {old_bank.name}. Temp: {arrival_temp}°C."
                )

            # Sync aggregates for BOTH banks
            for group in set(locked_units_map[item.blood_unit_id].blood_group for item in items):
                InventoryService.sync_inventory_aggregate(locked_transfer.supplying_bank, group, locked_transfer.component_type)
                InventoryService.sync_inventory_aggregate(locked_transfer.requesting_bank, group, locked_transfer.component_type)

            # Resolve linked shortage if applicable
            if locked_transfer.shortage_report:
                locked_transfer.shortage_report.is_active = False
                locked_transfer.shortage_report.resolved_at = now
                locked_transfer.shortage_report.save(update_fields=["is_active", "resolved_at", "updated_at"])

            sig_hash = TransferService.generate_signature_hash(
                str(locked_transfer.id), TransferApproval.Stage.RECEIPT_VERIFICATION,
                TransferApproval.Decision.APPROVED, str(officer.id)
            )
            TransferApproval.objects.create(
                transfer=locked_transfer,
                approver=officer,
                stage=TransferApproval.Stage.RECEIPT_VERIFICATION,
                decision=TransferApproval.Decision.APPROVED,
                digital_signature_hash=sig_hash,
                comments=inspection_notes or f"Arrival verified. Cold-chain intact at {arrival_temp}°C.",
                clinical_crossmatch_acknowledged=True
            )

            SystemAlert.objects.create(
                blood_bank=locked_transfer.requesting_bank,
                severity=AlertSeverity.INFO,
                title=f"Transfer Completed: {locked_transfer.transfer_number}",
                message=f"{len(items)} blood units successfully ingested into inventory from {locked_transfer.supplying_bank.name}."
            )
        else:
            # -----------------------------------------------------------------
            # FAILURE: COLD-CHAIN BREACHED -> AUTO-DISCARD AS BIOHAZARD
            # -----------------------------------------------------------------
            arrival_ok = is_cold_chain_temp_valid(component_code, arrival_temp)
            breach_desc = (
                f"cold-chain breached on arrival at {arrival_temp}°C"
                if not arrival_ok
                else f"prior in-transit cold-chain breach (arrival reading: {arrival_temp}°C)"
            )
            locked_transfer.status = TransferStatus.REJECTED_ON_ARRIVAL
            locked_transfer.save(update_fields=["status", "updated_at"])

            for item in items:
                unit = locked_units_map[item.blood_unit_id]
                old_status = unit.status

                unit.status = UnitStatus.DISCARDED_BIOHAZARD
                unit.save(update_fields=["status", "updated_at"])

                item.status = "REJECTED_ON_ARRIVAL"
                item.notes = f"Rejected on arrival: {breach_desc}."
                item.save(update_fields=["status", "notes", "updated_at"])

                DiscardLog.objects.get_or_create(
                    blood_unit=unit,
                    defaults={
                        "discarded_by": officer,
                        "reason": f"Cold-chain temperature failure during inter-bank transfer {locked_transfer.transfer_number} ({arrival_temp}°C).",
                    },
                )

                InventoryAuditLog.objects.create(
                    blood_unit=unit,
                    performed_by=officer,
                    action="TRANSFER_RECEIPT_REJECTED",
                    previous_status=old_status,
                    new_status=UnitStatus.DISCARDED_BIOHAZARD,
                    reason=f"Cold-chain failure upon arrival from {locked_transfer.supplying_bank.name}. Temp: {arrival_temp}°C."
                )

            # Sync aggregates for supplying bank
            for group in set(locked_units_map[item.blood_unit_id].blood_group for item in items):
                InventoryService.sync_inventory_aggregate(locked_transfer.supplying_bank, group, locked_transfer.component_type)

            sig_hash = TransferService.generate_signature_hash(
                str(locked_transfer.id), TransferApproval.Stage.RECEIPT_VERIFICATION,
                TransferApproval.Decision.REJECTED, str(officer.id)
            )
            TransferApproval.objects.create(
                transfer=locked_transfer,
                approver=officer,
                stage=TransferApproval.Stage.RECEIPT_VERIFICATION,
                decision=TransferApproval.Decision.REJECTED,
                digital_signature_hash=sig_hash,
                comments=f"REJECTED: Cold-chain breached ({arrival_temp}°C). Units destroyed as biohazard.",
                clinical_crossmatch_acknowledged=True
            )

            SystemAlert.objects.create(
                blood_bank=locked_transfer.requesting_bank,
                severity=AlertSeverity.CRITICAL,
                title=f"Adverse Transit Event: {locked_transfer.transfer_number}",
                message=f"Transfer rejected on arrival due to cold-chain breach ({arrival_temp}°C). {len(items)} units discarded."
            )

        return locked_transfer

    # =========================================================================
    # 7. CANCELLATION & INVENTORY ROLLBACK
    # =========================================================================

    @staticmethod
    @transaction.atomic
    def cancel_transfer(transfer: BloodTransfer, officer, cancellation_reason: str) -> BloodTransfer:
        """
        Cancels transfer prior to dispatch and safely unlocks any reserved blood units back to AVAILABLE stock.
        """
        locked_transfer = (
            BloodTransfer.objects.select_for_update(of=("self",))
            .select_related("requesting_bank", "supplying_bank", "component_type")
            .get(id=transfer.id)
        )
        cancellable_statuses = (
            TransferStatus.PROPOSED,
            TransferStatus.REQUESTED,
            TransferStatus.SUPPLIER_APPROVED,
            TransferStatus.REQUESTER_CONFIRMED,
            TransferStatus.PACKAGED,
        )
        if locked_transfer.status not in cancellable_statuses:
            raise ValidationError(
                f"Cannot cancel a transfer in {locked_transfer.status} status."
            )

        items = list(locked_transfer.items.select_related("blood_unit"))
        unit_ids = [item.blood_unit_id for item in items]
        locked_units_map = {
            u.id: u
            for u in BloodUnit.objects.select_for_update(of=("self",))
            .filter(id__in=unit_ids)
            .order_by("id")
        }

        # Restore any reserved units (expire if past shelf life, hold in QUARANTINE if TTI uncleared)
        cancel_now = datetime.now(timezone.utc)
        for item in items:
            unit = locked_units_map[item.blood_unit_id]
            if unit.status == UnitStatus.RESERVED:
                tti_record = InventoryService.get_locked_tti_record(unit)
                if unit.expiry_date <= cancel_now:
                    restored_status = UnitStatus.EXPIRED
                    release_reason = f"Transfer {locked_transfer.transfer_number} cancelled (expired): {cancellation_reason}."
                elif tti_record is not None and tti_record.is_cleared_safe:
                    restored_status = UnitStatus.AVAILABLE
                    release_reason = f"Transfer {locked_transfer.transfer_number} cancelled: {cancellation_reason}."
                else:
                    restored_status = UnitStatus.QUARANTINE
                    release_reason = (
                        f"Transfer {locked_transfer.transfer_number} cancelled (held in QUARANTINE: "
                        f"missing or non-cleared TTI panel): {cancellation_reason}."
                    )
                unit.status = restored_status
                unit.save(update_fields=["status", "updated_at"])

                item.status = "CANCELLED"
                item.notes = f"Transfer cancelled: {cancellation_reason}"
                item.save(update_fields=["status", "notes", "updated_at"])

                InventoryAuditLog.objects.create(
                    blood_unit=unit,
                    performed_by=officer,
                    action="TRANSFER_CANCELLED_RELEASE",
                    previous_status=UnitStatus.RESERVED,
                    new_status=restored_status,
                    reason=release_reason,
                )

        # Sync aggregates for supplying bank
        for group in set(locked_units_map[item.blood_unit_id].blood_group for item in items):
            InventoryService.sync_inventory_aggregate(locked_transfer.supplying_bank, group, locked_transfer.component_type)

        locked_transfer.status = TransferStatus.CANCELLED
        locked_transfer.cancellation_reason = cancellation_reason
        locked_transfer.save(update_fields=["status", "cancellation_reason", "updated_at"])

        sig_hash = TransferService.generate_signature_hash(
            str(locked_transfer.id), TransferApproval.Stage.CANCELLATION,
            TransferApproval.Decision.CANCELLED, str(officer.id)
        )
        TransferApproval.objects.create(
            transfer=locked_transfer,
            approver=officer,
            stage=TransferApproval.Stage.CANCELLATION,
            decision=TransferApproval.Decision.CANCELLED,
            digital_signature_hash=sig_hash,
            comments=cancellation_reason,
            clinical_crossmatch_acknowledged=True
        )

        SystemAlert.objects.create(
            blood_bank=locked_transfer.supplying_bank,
            severity=AlertSeverity.INFO,
            title=f"Transfer Cancelled: {locked_transfer.transfer_number}",
            message=f"Transfer {locked_transfer.transfer_number} was cancelled by {officer.username}. Reserved stock released."
        )

        return locked_transfer
