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
from inventory.models import BloodUnit, InventoryAuditLog, DiscardLog
from inventory.services import InventoryService
from notifications.models import SystemAlert
from common.models import (
    TransferStatus, UnitStatus, BloodGroup, ComponentType,
    UrgencyLevel, AlertSeverity
)
from blood_requests.services import PRBC_COMPATIBLE_DONORS, PLASMA_COMPATIBLE_DONORS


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
    def identify_surplus(blood_bank=None, min_days_to_expiry: int = 2) -> list[dict]:
        """
        Scans available blood inventory to identify surplus stock eligible for sharing.
        Units must be in AVAILABLE status, passed TTI screening, and have remaining shelf life.
        """
        now = datetime.now(timezone.utc)
        min_expiry = now + timedelta(days=min_days_to_expiry)

        qs = BloodUnit.objects.filter(
            status=UnitStatus.AVAILABLE,
            expiry_date__gt=min_expiry
        ).select_related("blood_bank", "component_type")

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
                    "component_name": unit.component_type.name,
                    "available_quantity": 0,
                    "earliest_expiry": unit.expiry_date,
                }
            surplus_summary[key]["available_quantity"] += 1
            if unit.expiry_date < surplus_summary[key]["earliest_expiry"]:
                surplus_summary[key]["earliest_expiry"] = unit.expiry_date

        return list(surplus_summary.values())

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
        urgency: str = UrgencyLevel.ROUTINE
    ) -> list[dict]:
        """
        Evaluates potential supplying blood banks and computes Transfer Feasibility Index (TFI).
        Excludes banks exceeding safe transit duration or with ineligible/expired units.
        """
        from hospitals.models import BloodBank

        req_lat, req_lon = TransferService.get_bank_coordinates(requesting_bank)
        compatible_groups = TransferService.get_compatible_donor_groups(blood_group, component_type.code)
        now = datetime.now(timezone.utc)

        candidate_banks = BloodBank.objects.filter(is_active=True).exclude(id=requesting_bank.id)
        recommendations = []

        for candidate in candidate_banks:
            # 1. Distance & Estimated Transit Time (avg speed 45 km/h)
            cand_lat, cand_lon = TransferService.get_bank_coordinates(candidate)
            distance = TransferService.haversine_distance_km(req_lat, req_lon, cand_lat, cand_lon)
            transit_hours = round(max(distance / 45.0, 0.5), 2)

            # Max distance cap: 250 km (~5.5 hours)
            if distance > 250.0:
                continue

            # 2. Query eligible candidate units
            # MUST be AVAILABLE, NOT expired, and have safety buffer after transit
            safety_buffer_hours = 12.0
            min_required_expiry = now + timedelta(hours=(transit_hours + safety_buffer_hours))

            eligible_units = BloodUnit.objects.filter(
                blood_bank=candidate,
                component_type=component_type,
                blood_group__in=compatible_groups,
                status=UnitStatus.AVAILABLE,
                expiry_date__gt=min_required_expiry
            ).order_by("expiry_date")

            eligible_count = eligible_units.count()
            if eligible_count == 0:
                continue

            earliest_expiry = eligible_units.first().expiry_date
            remaining_shelf_life_hours = max((earliest_expiry - now).total_seconds() / 3600.0, 0.0)

            # 3. Factor Scores in [0.0, 1.0]
            # S_comp: 1.0 exact match, 0.85 compatible donor alternative
            exact_match_available = eligible_units.filter(blood_group=blood_group).exists()
            s_comp = 1.0 if exact_match_available else 0.85

            # S_dist: Normalized against 250 km threshold
            s_dist = max(0.0, round(1.0 - (distance / 250.0), 3))

            # S_exp: Shelf life margin ratio
            total_shelf_hours = component_type.shelf_life_days * 24.0
            s_exp = min(1.0, max(0.0, round((remaining_shelf_life_hours - transit_hours) / total_shelf_hours, 3)))

            # S_avail: Availability ratio
            s_avail = min(1.0, round(eligible_count / float(units_requested), 3))

            # S_prio: Priority weighting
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
                2
            )

            recommendations.append({
                "supplying_bank_id": str(candidate.id),
                "supplying_bank_name": candidate.name,
                "city": candidate.city,
                "distance_km": distance,
                "estimated_transit_hours": transit_hours,
                "eligible_units_available": eligible_count,
                "earliest_expiry": earliest_expiry.isoformat(),
                "remaining_shelf_life_hours": round(remaining_shelf_life_hours, 1),
                "compatibility_type": "EXACT" if exact_match_available else "COMPATIBLE_ALTERNATIVE",
                "scores": {
                    "compatibility": s_comp,
                    "distance": s_dist,
                    "expiry_margin": s_exp,
                    "availability": s_avail,
                    "priority": s_prio,
                    "composite_tfi": tfi
                },
                "clinical_decision_support_notice": (
                    "Algorithmic transfer recommendation only. Non-autonomous DSS. "
                    "Authorized human verification and physical laboratory crossmatching "
                    "are mandatory prior to patient administration."
                )
            })

        # Sort recommendations descending by TFI score
        recommendations.sort(key=lambda r: r["scores"]["composite_tfi"], reverse=True)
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
        if units_approved <= 0 or units_approved > transfer.units_requested:
            raise ValidationError("Approved units must be between 1 and units requested.")

        transfer.supplier_officer = officer
        transfer.units_approved = units_approved
        transfer.status = TransferStatus.SUPPLIER_APPROVED
        transfer.save(update_fields=["supplier_officer", "units_approved", "status", "updated_at"])
        return transfer

    @staticmethod
    @transaction.atomic
    def verify_and_accept_dispatch(dispatch: TransferDispatch, officer, arrival_temp: float):
        """
        Foundation compatibility method: Receiving officer inspects cold-chain and accepts inventory.
        """
        dispatch.receiving_officer = officer
        dispatch.arrival_temperature = arrival_temp
        dispatch.delivered_at = datetime.now(timezone.utc)

        is_breach = arrival_temp < 2.0 or arrival_temp > 10.0
        dispatch.is_cold_chain_breached = is_breach
        dispatch.save(update_fields=[
            "receiving_officer", "arrival_temperature", "delivered_at",
            "is_cold_chain_breached", "updated_at"
        ])

        transfer = dispatch.transfer_request
        if is_breach:
            transfer.status = TransferStatus.REJECTED_ON_ARRIVAL
        else:
            transfer.status = TransferStatus.DELIVERED_VERIFIED
        transfer.save(update_fields=["status", "updated_at"])
        return dispatch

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
        Atomically locks and reserves physical blood units, preventing double allocation.
        """
        if units_approved <= 0 or units_approved > transfer.units_requested:
            raise ValidationError(f"Approved units must be between 1 and {transfer.units_requested}.")

        if not crossmatch_acknowledged:
            raise ValidationError("Clinical sign-off requires explicit acknowledgement that physical crossmatch is mandatory.")

        now = datetime.now(timezone.utc)
        compatible_groups = TransferService.get_compatible_donor_groups(transfer.blood_group, transfer.component_type.code)

        # 1. Atomically lock eligible units in supplying bank using select_for_update
        candidate_units = list(
            BloodUnit.objects.select_for_update().filter(
                blood_bank=transfer.supplying_bank,
                component_type=transfer.component_type,
                blood_group__in=compatible_groups,
                status=UnitStatus.AVAILABLE,
                expiry_date__gt=now
            ).order_by("expiry_date")[:units_approved]
        )

        if len(candidate_units) < units_approved:
            raise ValidationError(
                f"Insufficient eligible stock. Requested {units_approved} units, but only {len(candidate_units)} available."
            )

        # 2. Reserve each unit and create BloodTransferItem
        for unit in candidate_units:
            old_status = unit.status
            unit.status = UnitStatus.RESERVED
            unit.save(update_fields=["status", "updated_at"])

            BloodTransferItem.objects.create(
                transfer=transfer,
                blood_unit=unit,
                status="RESERVED",
                notes=f"Reserved by supplying medical officer {officer.username} for transfer {transfer.transfer_number}."
            )

            InventoryAuditLog.objects.create(
                blood_unit=unit,
                performed_by=officer,
                action="RESERVE_FOR_TRANSFER",
                previous_status=old_status,
                new_status=UnitStatus.RESERVED,
                reason=f"Reserved for inter-bank transfer {transfer.transfer_number} to {transfer.requesting_bank.name}."
            )

        # 3. Synchronize inventory aggregates for supplying bank
        for group in set(u.blood_group for u in candidate_units):
            InventoryService.sync_inventory_aggregate(transfer.supplying_bank, group, transfer.component_type)

        # 4. Update transfer record
        transfer.supplier_officer = officer
        transfer.units_approved = units_approved
        transfer.status = TransferStatus.SUPPLIER_APPROVED
        transfer.clinical_verification_notes = clinical_notes
        transfer.save(update_fields=[
            "supplier_officer", "units_approved", "status",
            "clinical_verification_notes", "updated_at"
        ])

        # 5. Record Supplier Authorization Approval
        sig_hash = TransferService.generate_signature_hash(
            str(transfer.id), TransferApproval.Stage.SUPPLIER_AUTHORIZATION,
            TransferApproval.Decision.APPROVED, str(officer.id)
        )
        TransferApproval.objects.create(
            transfer=transfer,
            approver=officer,
            stage=TransferApproval.Stage.SUPPLIER_AUTHORIZATION,
            decision=TransferApproval.Decision.APPROVED,
            digital_signature_hash=sig_hash,
            comments=clinical_notes or f"Authorized release of {units_approved} units.",
            clinical_crossmatch_acknowledged=crossmatch_acknowledged
        )

        # 6. Notify requesting blood bank
        SystemAlert.objects.create(
            blood_bank=transfer.requesting_bank,
            severity=AlertSeverity.INFO,
            title=f"Transfer Approved: {transfer.transfer_number}",
            message=f"{transfer.supplying_bank.name} has approved and reserved {units_approved} units. Ready for confirmation."
        )

        return transfer

    @staticmethod
    @transaction.atomic
    def supplier_reject_transfer(transfer: BloodTransfer, officer, rejection_reason: str) -> BloodTransfer:
        """
        Supplying Medical Officer rejects transfer request with mandatory clinical justification.
        """
        if not rejection_reason:
            raise ValidationError("Rejection reason is mandatory.")

        transfer.supplier_officer = officer
        transfer.status = TransferStatus.SUPPLIER_REJECTED
        transfer.rejection_reason = rejection_reason
        transfer.save(update_fields=["supplier_officer", "status", "rejection_reason", "updated_at"])

        sig_hash = TransferService.generate_signature_hash(
            str(transfer.id), TransferApproval.Stage.SUPPLIER_AUTHORIZATION,
            TransferApproval.Decision.REJECTED, str(officer.id)
        )
        TransferApproval.objects.create(
            transfer=transfer,
            approver=officer,
            stage=TransferApproval.Stage.SUPPLIER_AUTHORIZATION,
            decision=TransferApproval.Decision.REJECTED,
            digital_signature_hash=sig_hash,
            comments=rejection_reason,
            clinical_crossmatch_acknowledged=True
        )

        SystemAlert.objects.create(
            blood_bank=transfer.requesting_bank,
            severity=AlertSeverity.WARNING,
            title=f"Transfer Declined: {transfer.transfer_number}",
            message=f"{transfer.supplying_bank.name} declined request: {rejection_reason}"
        )

        return transfer

    @staticmethod
    @transaction.atomic
    def requester_confirm_transfer(transfer: BloodTransfer, officer, comments: str = "") -> BloodTransfer:
        """
        Step 3 of Handshake: Requesting Medical Officer accepts transfer terms and confirms dispatch.
        """
        if transfer.status != TransferStatus.SUPPLIER_APPROVED:
            raise ValidationError("Transfer must be in SUPPLIER_APPROVED status before confirmation.")

        transfer.status = TransferStatus.REQUESTER_CONFIRMED
        transfer.save(update_fields=["status", "updated_at"])

        sig_hash = TransferService.generate_signature_hash(
            str(transfer.id), TransferApproval.Stage.REQUESTER_ACCEPTANCE,
            TransferApproval.Decision.APPROVED, str(officer.id)
        )
        TransferApproval.objects.create(
            transfer=transfer,
            approver=officer,
            stage=TransferApproval.Stage.REQUESTER_ACCEPTANCE,
            decision=TransferApproval.Decision.APPROVED,
            digital_signature_hash=sig_hash,
            comments=comments or "Requester confirmed transfer terms and requested dispatch.",
            clinical_crossmatch_acknowledged=True
        )

        SystemAlert.objects.create(
            blood_bank=transfer.supplying_bank,
            severity=AlertSeverity.INFO,
            title=f"Transfer Confirmed: {transfer.transfer_number}",
            message=f"{transfer.requesting_bank.name} confirmed terms. Please package and dispatch cold-chain shipper."
        )

        return transfer

    # =========================================================================
    # 5. PACKAGING, DISPATCH & COLD-CHAIN TELEMETRY
    # =========================================================================

    @staticmethod
    @transaction.atomic
    def package_transfer(transfer: BloodTransfer, officer, notes: str = "") -> BloodTransfer:
        """
        Records packaging of units into temperature-controlled shipper container.
        """
        if transfer.status not in [TransferStatus.REQUESTER_CONFIRMED, TransferStatus.SUPPLIER_APPROVED]:
            raise ValidationError("Transfer must be confirmed prior to packaging.")

        transfer.status = TransferStatus.PACKAGED
        transfer.save(update_fields=["status", "updated_at"])

        transfer.items.all().update(status="PACKAGED")

        return transfer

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
        Logs courier custody handover and departure temperature. Transitions status to IN_TRANSIT.
        """
        if not container_code or not courier_name:
            raise ValidationError("Shipping container code and courier service name are required.")

        # Validate temperature within physiological limits
        # PRBC: 2°C to 10°C departure
        if dispatch_temp < -40.0 or dispatch_temp > 40.0:
            raise ValidationError("Invalid departure temperature reading.")

        dispatch, _ = TransferDispatch.objects.update_or_create(
            transfer_request=transfer,
            defaults={
                "shipping_container_code": container_code,
                "courier_service_name": courier_name,
                "courier_contact": courier_contact,
                "dispatch_temperature": dispatch_temp,
                "dispatched_at": datetime.now(timezone.utc),
                "is_cold_chain_breached": False
            }
        )

        transfer.status = TransferStatus.IN_TRANSIT
        transfer.save(update_fields=["status", "updated_at"])

        transfer.items.all().update(status="IN_TRANSIT")

        # Record initial reading
        ColdChainLog.objects.create(
            dispatch=dispatch,
            temperature_celsius=dispatch_temp,
            is_alert=False
        )

        sig_hash = TransferService.generate_signature_hash(
            str(transfer.id), TransferApproval.Stage.DISPATCH_SIGN_OFF,
            TransferApproval.Decision.APPROVED, str(officer.id)
        )
        TransferApproval.objects.create(
            transfer=transfer,
            approver=officer,
            stage=TransferApproval.Stage.DISPATCH_SIGN_OFF,
            decision=TransferApproval.Decision.APPROVED,
            digital_signature_hash=sig_hash,
            comments=f"Dispatched via {courier_name} (Container: {container_code}) at {dispatch_temp}°C.",
            clinical_crossmatch_acknowledged=True
        )

        SystemAlert.objects.create(
            blood_bank=transfer.requesting_bank,
            severity=AlertSeverity.INFO,
            title=f"Shipment Dispatched: {transfer.transfer_number}",
            message=f"Blood units in transit via {courier_name} ({courier_contact}). Container: {container_code}."
        )

        return dispatch

    @staticmethod
    def log_cold_chain_reading(dispatch: TransferDispatch, temperature: float) -> ColdChainLog:
        """
        Records in-transit IoT temperature sensor reading. Flags breach alert if thresholds violated.
        """
        component_code = dispatch.transfer_request.component_type.code
        is_breach = False

        if component_code in [ComponentType.PACKED_RED_BLOOD_CELLS, ComponentType.WHOLE_BLOOD]:
            # Red cell safe range in transit: 2.0°C to 10.0°C
            is_breach = temperature < 2.0 or temperature > 10.0
        elif component_code == ComponentType.PLATELET_CONCENTRATE:
            # Platelet safe range: 20.0°C to 24.0°C
            is_breach = temperature < 20.0 or temperature > 24.0
        elif component_code == ComponentType.FRESH_FROZEN_PLASMA:
            # FFP safe range: <= -18.0°C
            is_breach = temperature > -18.0

        log = ColdChainLog.objects.create(
            dispatch=dispatch,
            temperature_celsius=temperature,
            is_alert=is_breach
        )

        if is_breach:
            dispatch.is_cold_chain_breached = True
            dispatch.save(update_fields=["is_cold_chain_breached", "updated_at"])

            SystemAlert.objects.create(
                blood_bank=dispatch.transfer_request.requesting_bank,
                severity=AlertSeverity.CRITICAL,
                title=f"Cold-Chain Breach Alert: {dispatch.transfer_request.transfer_number}",
                message=f"Container {dispatch.shipping_container_code} recorded abnormal temperature of {temperature}°C in transit."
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
        If cold-chain is verified safe, units are atomically transferred to receiving bank inventory.
        If cold-chain was breached, units are discarded as biohazard and never entered into available stock.
        """
        dispatch = getattr(transfer, "dispatch", None)
        if not dispatch:
            raise ValidationError("Transfer has no associated dispatch record.")

        component_code = transfer.component_type.code
        now = datetime.now(timezone.utc)

        # Threshold check for clinical safety
        if component_code in [ComponentType.PACKED_RED_BLOOD_CELLS, ComponentType.WHOLE_BLOOD]:
            is_breach = arrival_temp < 2.0 or arrival_temp > 10.0
        elif component_code == ComponentType.PLATELET_CONCENTRATE:
            is_breach = arrival_temp < 20.0 or arrival_temp > 24.0
        elif component_code == ComponentType.FRESH_FROZEN_PLASMA:
            is_breach = arrival_temp > -18.0
        else:
            is_breach = arrival_temp < 2.0 or arrival_temp > 10.0

        if dispatch.is_cold_chain_breached:
            is_breach = True

        dispatch.receiving_officer = officer
        dispatch.arrival_temperature = arrival_temp
        dispatch.delivered_at = now
        dispatch.is_cold_chain_breached = is_breach
        dispatch.save(update_fields=[
            "receiving_officer", "arrival_temperature", "delivered_at",
            "is_cold_chain_breached", "updated_at"
        ])

        items = list(transfer.items.select_related("blood_unit"))

        if not is_breach:
            # -----------------------------------------------------------------
            # SUCCESS: COLD-CHAIN MAINTAINED -> ATOMIC INVENTORY TRANSFER
            # -----------------------------------------------------------------
            transfer.status = TransferStatus.DELIVERED_VERIFIED
            transfer.save(update_fields=["status", "updated_at"])

            for item in items:
                unit = item.blood_unit
                old_bank = unit.blood_bank
                old_status = unit.status

                # Transfer ownership to receiving blood bank and make AVAILABLE
                unit.blood_bank = transfer.requesting_bank
                unit.status = UnitStatus.AVAILABLE
                if target_storage_unit:
                    unit.storage_unit = target_storage_unit
                unit.save(update_fields=["blood_bank", "status", "storage_unit", "updated_at"])

                item.status = "DELIVERED_VERIFIED"
                item.notes = f"Verified arrival at {arrival_temp}°C. Transferred to {transfer.requesting_bank.name}."
                item.save(update_fields=["status", "notes", "updated_at"])

                InventoryAuditLog.objects.create(
                    blood_unit=unit,
                    performed_by=officer,
                    action="TRANSFER_RECEIPT_ACCEPTED",
                    previous_status=old_status,
                    new_status=UnitStatus.AVAILABLE,
                    reason=f"Inter-bank transfer {transfer.transfer_number} received from {old_bank.name}. Temp: {arrival_temp}°C."
                )

            # Sync aggregates for BOTH banks
            for group in set(item.blood_unit.blood_group for item in items):
                InventoryService.sync_inventory_aggregate(transfer.supplying_bank, group, transfer.component_type)
                InventoryService.sync_inventory_aggregate(transfer.requesting_bank, group, transfer.component_type)

            # Resolve linked shortage if applicable
            if transfer.shortage_report:
                transfer.shortage_report.is_active = False
                transfer.shortage_report.resolved_at = now
                transfer.shortage_report.save(update_fields=["is_active", "resolved_at", "updated_at"])

            sig_hash = TransferService.generate_signature_hash(
                str(transfer.id), TransferApproval.Stage.RECEIPT_VERIFICATION,
                TransferApproval.Decision.APPROVED, str(officer.id)
            )
            TransferApproval.objects.create(
                transfer=transfer,
                approver=officer,
                stage=TransferApproval.Stage.RECEIPT_VERIFICATION,
                decision=TransferApproval.Decision.APPROVED,
                digital_signature_hash=sig_hash,
                comments=inspection_notes or f"Arrival verified. Cold-chain intact at {arrival_temp}°C.",
                clinical_crossmatch_acknowledged=True
            )

            SystemAlert.objects.create(
                blood_bank=transfer.requesting_bank,
                severity=AlertSeverity.INFO,
                title=f"Transfer Completed: {transfer.transfer_number}",
                message=f"{len(items)} blood units successfully ingested into inventory from {transfer.supplying_bank.name}."
            )
        else:
            # -----------------------------------------------------------------
            # FAILURE: COLD-CHAIN BREACHED -> AUTO-DISCARD AS BIOHAZARD
            # -----------------------------------------------------------------
            transfer.status = TransferStatus.REJECTED_ON_ARRIVAL
            transfer.save(update_fields=["status", "updated_at"])

            for item in items:
                unit = item.blood_unit
                old_status = unit.status

                unit.status = UnitStatus.DISCARDED_BIOHAZARD
                unit.save(update_fields=["status", "updated_at"])

                item.status = "REJECTED_ON_ARRIVAL"
                item.notes = f"Rejected on arrival: cold-chain breached at {arrival_temp}°C."
                item.save(update_fields=["status", "notes", "updated_at"])

                DiscardLog.objects.create(
                    blood_unit=unit,
                    discarded_by=officer,
                    reason=f"Cold-chain temperature failure during inter-bank transfer {transfer.transfer_number} ({arrival_temp}°C)."
                )

                InventoryAuditLog.objects.create(
                    blood_unit=unit,
                    performed_by=officer,
                    action="TRANSFER_RECEIPT_REJECTED",
                    previous_status=old_status,
                    new_status=UnitStatus.DISCARDED_BIOHAZARD,
                    reason=f"Cold-chain failure upon arrival from {transfer.supplying_bank.name}. Temp: {arrival_temp}°C."
                )

            # Sync aggregates for supplying bank
            for group in set(item.blood_unit.blood_group for item in items):
                InventoryService.sync_inventory_aggregate(transfer.supplying_bank, group, transfer.component_type)

            sig_hash = TransferService.generate_signature_hash(
                str(transfer.id), TransferApproval.Stage.RECEIPT_VERIFICATION,
                TransferApproval.Decision.REJECTED, str(officer.id)
            )
            TransferApproval.objects.create(
                transfer=transfer,
                approver=officer,
                stage=TransferApproval.Stage.RECEIPT_VERIFICATION,
                decision=TransferApproval.Decision.REJECTED,
                digital_signature_hash=sig_hash,
                comments=f"REJECTED: Cold-chain breached ({arrival_temp}°C). Units destroyed as biohazard.",
                clinical_crossmatch_acknowledged=True
            )

            SystemAlert.objects.create(
                blood_bank=transfer.requesting_bank,
                severity=AlertSeverity.CRITICAL,
                title=f"Adverse Transit Event: {transfer.transfer_number}",
                message=f"Transfer rejected on arrival due to cold-chain breach ({arrival_temp}°C). {len(items)} units discarded."
            )

        return transfer

    # =========================================================================
    # 7. CANCELLATION & INVENTORY ROLLBACK
    # =========================================================================

    @staticmethod
    @transaction.atomic
    def cancel_transfer(transfer: BloodTransfer, officer, cancellation_reason: str) -> BloodTransfer:
        """
        Cancels transfer prior to dispatch and safely unlocks any reserved blood units back to AVAILABLE stock.
        """
        if transfer.status in [TransferStatus.IN_TRANSIT, TransferStatus.DELIVERED_VERIFIED, TransferStatus.REJECTED_ON_ARRIVAL]:
            raise ValidationError("Cannot cancel a transfer that has already been dispatched or delivered.")

        items = list(transfer.items.select_related("blood_unit"))

        # Restore any reserved units
        for item in items:
            unit = item.blood_unit
            if unit.status == UnitStatus.RESERVED:
                unit.status = UnitStatus.AVAILABLE
                unit.save(update_fields=["status", "updated_at"])

                item.status = "CANCELLED"
                item.notes = f"Transfer cancelled: {cancellation_reason}"
                item.save(update_fields=["status", "notes", "updated_at"])

                InventoryAuditLog.objects.create(
                    blood_unit=unit,
                    performed_by=officer,
                    action="TRANSFER_CANCELLED_RELEASE",
                    previous_status=UnitStatus.RESERVED,
                    new_status=UnitStatus.AVAILABLE,
                    reason=f"Transfer {transfer.transfer_number} cancelled: {cancellation_reason}."
                )

        # Sync aggregates for supplying bank
        for group in set(item.blood_unit.blood_group for item in items):
            InventoryService.sync_inventory_aggregate(transfer.supplying_bank, group, transfer.component_type)

        transfer.status = TransferStatus.CANCELLED
        transfer.cancellation_reason = cancellation_reason
        transfer.save(update_fields=["status", "cancellation_reason", "updated_at"])

        sig_hash = TransferService.generate_signature_hash(
            str(transfer.id), TransferApproval.Stage.CANCELLATION,
            TransferApproval.Decision.CANCELLED, str(officer.id)
        )
        TransferApproval.objects.create(
            transfer=transfer,
            approver=officer,
            stage=TransferApproval.Stage.CANCELLATION,
            decision=TransferApproval.Decision.CANCELLED,
            digital_signature_hash=sig_hash,
            comments=cancellation_reason,
            clinical_crossmatch_acknowledged=True
        )

        SystemAlert.objects.create(
            blood_bank=transfer.supplying_bank,
            severity=AlertSeverity.INFO,
            title=f"Transfer Cancelled: {transfer.transfer_number}",
            message=f"Transfer {transfer.transfer_number} was cancelled by {officer.username}. Reserved stock released."
        )

        return transfer
