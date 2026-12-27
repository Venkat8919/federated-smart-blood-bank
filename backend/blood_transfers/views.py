"""
ViewSets for Inter-Bank Sharing, Transfer DSS, Multi-Party Approval Workflow, and Cold-Chain Tracking.
Enforces strict RBAC, dual-party bank ownership, state-machine lifecycle routing, and component cold-chain limits.
"""

import math
import uuid
from django.core.exceptions import ValidationError
from django.db import models
from rest_framework import viewsets, status
from rest_framework.decorators import action
from rest_framework.exceptions import PermissionDenied, ValidationError as DRFValidationError
from rest_framework.response import Response
from blood_transfers.models import (
    BloodBankLocation, ShortageReport, SurplusListing,
    BloodTransfer, BloodTransferItem, TransferApproval,
    TransferRecommendation, TransferDispatch, ColdChainLog
)
from blood_transfers.serializers import (
    BloodBankLocationSerializer, ShortageReportSerializer, SurplusListingSerializer,
    BloodTransferSerializer, BloodTransferItemSerializer, TransferApprovalSerializer,
    TransferRecommendationSerializer, TransferDispatchSerializer, ColdChainLogSerializer
)
from blood_transfers.services import TransferService
from hospitals.models import BloodBank, StorageUnit
from inventory.models import BloodComponentType
from common.permissions import (
    IsBankAdminOwnerOrSystemAdmin,
    IsBankStaff,
    is_system_admin,
    user_bank_id,
)


def _validate_uuid(val, field_name: str):
    try:
        return uuid.UUID(str(val))
    except (TypeError, ValueError):
        raise DRFValidationError({field_name: f"Invalid UUID format for '{field_name}'."})


def _parse_float(val, field_name: str) -> float:
    try:
        parsed = float(val)
    except (TypeError, ValueError):
        raise DRFValidationError({field_name: f"Invalid numeric value for '{field_name}'."})
    if not math.isfinite(parsed):
        raise DRFValidationError({field_name: f"Numeric value for '{field_name}' must be finite."})
    return parsed


def _parse_bool(val, field_name: str) -> bool:
    if isinstance(val, bool):
        return val
    if isinstance(val, (int,)) and val in (0, 1):
        return bool(val)
    if isinstance(val, str):
        norm = val.strip().lower()
        if norm in ("true", "1", "yes"):
            return True
        if norm in ("false", "0", "no"):
            return False
    raise DRFValidationError({field_name: f"Invalid boolean value for '{field_name}'. Expected true/false."})


def _parse_int(val, field_name: str) -> int:
    try:
        return int(val)
    except (TypeError, ValueError):
        raise DRFValidationError({field_name: f"Invalid integer value for '{field_name}'."})


def _assert_transfer_party(user, expected_bank_id, action_label: str):
    """
    Strictly enforces dual-party ownership on transfer handshake actions.
    Even non-affiliated users cannot approve/confirm/dispatch/verify transfers for banks they do not belong to.
    """
    caller_bank = user_bank_id(user)
    if not caller_bank or str(caller_bank) != str(expected_bank_id):
        raise PermissionDenied(
            f"Only authorized staff of the designated {action_label} blood bank may perform this action."
        )


class BloodBankLocationViewSet(viewsets.ModelViewSet):
    """
    Geographic location metadata and service radii for participating blood banks.
    """
    queryset = BloodBankLocation.objects.all().select_related("blood_bank")
    serializer_class = BloodBankLocationSerializer
    permission_classes = [IsBankAdminOwnerOrSystemAdmin]

    def get_permissions(self):
        if self.action in ("list", "retrieve"):
            return [IsBankStaff()]
        return [IsBankAdminOwnerOrSystemAdmin()]

    def perform_create(self, serializer):
        target_bank = serializer.validated_data.get("blood_bank")
        if not is_system_admin(self.request.user):
            caller_bank = user_bank_id(self.request.user)
            if not caller_bank or not target_bank or str(target_bank.id) != str(caller_bank):
                raise PermissionDenied("You may only configure location metadata for your own blood bank.")
        serializer.save()

    def perform_update(self, serializer):
        if "blood_bank" in serializer.validated_data and serializer.validated_data["blood_bank"].id != serializer.instance.blood_bank_id:
            if not is_system_admin(self.request.user):
                raise PermissionDenied("You cannot reassign location metadata to another blood bank.")
        serializer.save()


class ShortageReportViewSet(viewsets.ModelViewSet):
    """
    Shortage reporting and tracking. Connects depleted blood banks to regional surplus.
    """
    queryset = ShortageReport.objects.all().select_related("blood_bank", "component_type", "reported_by")
    serializer_class = ShortageReportSerializer
    permission_classes = [IsBankStaff]

    def get_queryset(self):
        qs = super().get_queryset()
        params = getattr(self.request, "query_params", getattr(self.request, "GET", {}))
        bank_id = params.get("blood_bank")
        blood_group = params.get("blood_group")
        is_active = params.get("is_active")

        if bank_id:
            qs = qs.filter(blood_bank_id=bank_id)
        if blood_group:
            qs = qs.filter(blood_group=blood_group)
        if is_active is not None:
            active_bool = is_active.lower() in ["true", "1"]
            qs = qs.filter(is_active=active_bool)
        return qs

    def _assert_shortage_owner(self, target_bank_id):
        if is_system_admin(self.request.user):
            return
        caller_bank = user_bank_id(self.request.user)
        if not caller_bank or str(target_bank_id) != str(caller_bank):
            raise PermissionDenied("You may only create or modify shortage reports for your own blood bank.")

    def perform_create(self, serializer):
        target_bank = serializer.validated_data.get("blood_bank")
        self._assert_shortage_owner(target_bank.id if target_bank else None)
        shortage = serializer.save(reported_by=self.request.user)
        from notifications.models import SystemAlert
        from common.models import AlertSeverity, UrgencyLevel
        severity = AlertSeverity.CRITICAL if shortage.urgency == UrgencyLevel.EMERGENCY_CODE_RED else AlertSeverity.WARNING
        SystemAlert.objects.create(
            blood_bank=shortage.blood_bank,
            severity=severity,
            title=f"Inventory Shortage: {shortage.units_needed}x {shortage.get_blood_group_display()} {shortage.component_type.name}",
            message=f"Urgent shortage reported by {shortage.blood_bank.name}. Seeking regional inter-bank surplus."
        )

    def perform_update(self, serializer):
        self._assert_shortage_owner(serializer.instance.blood_bank_id)
        target_bank = serializer.validated_data.get("blood_bank", serializer.instance.blood_bank)
        self._assert_shortage_owner(target_bank.id)
        serializer.save()

    def perform_destroy(self, instance):
        self._assert_shortage_owner(instance.blood_bank_id)
        instance.delete()

    @action(detail=True, methods=["get"])
    def recommendations(self, request, pk=None):
        """
        Calculates and returns ranked DSS recommendations for a reported shortage.
        """
        shortage = self.get_object()
        self._assert_shortage_owner(shortage.blood_bank_id)
        recs = TransferService.generate_transfer_recommendations(
            requesting_bank=shortage.blood_bank,
            blood_group=shortage.blood_group,
            component_type=shortage.component_type,
            units_requested=shortage.units_needed,
            urgency=shortage.urgency
        )
        return Response({"shortage_id": str(shortage.id), "recommendations": recs})


class SurplusListingViewSet(viewsets.ModelViewSet):
    """
    Listings of surplus blood units advertised across the regional network.
    """
    queryset = SurplusListing.objects.all().select_related("blood_bank", "component_type")
    serializer_class = SurplusListingSerializer
    permission_classes = [IsBankStaff]

    def _assert_surplus_owner(self, target_bank_id):
        if is_system_admin(self.request.user):
            return
        caller_bank = user_bank_id(self.request.user)
        if not caller_bank or str(target_bank_id) != str(caller_bank):
            raise PermissionDenied("You may only manage surplus listings for your own blood bank.")

    def perform_create(self, serializer):
        target_bank = serializer.validated_data.get("blood_bank")
        self._assert_surplus_owner(target_bank.id if target_bank else None)
        serializer.save()

    def perform_update(self, serializer):
        self._assert_surplus_owner(serializer.instance.blood_bank_id)
        target_bank = serializer.validated_data.get("blood_bank", serializer.instance.blood_bank)
        self._assert_surplus_owner(target_bank.id)
        serializer.save()

    def perform_destroy(self, instance):
        self._assert_surplus_owner(instance.blood_bank_id)
        instance.delete()


class BloodTransferViewSet(viewsets.ModelViewSet):
    """
    Complete lifecycle management for Inter-Bank Blood Sharing.
    Enforces bank-level isolation, dual-party ownership, row-level locking, and component cold-chain limits.
    """
    queryset = BloodTransfer.objects.all().select_related(
        "requesting_bank", "supplying_bank", "component_type",
        "requester_officer", "supplier_officer", "shortage_report"
    ).prefetch_related("recommendation", "dispatch", "items__blood_unit", "approvals__approver")
    serializer_class = BloodTransferSerializer
    permission_classes = [IsBankStaff]

    def get_queryset(self):
        qs = super().get_queryset()
        user = self.request.user
        if not is_system_admin(user):
            caller_bank = user_bank_id(user)
            if not caller_bank:
                return qs.none()
            qs = qs.filter(
                models.Q(requesting_bank_id=caller_bank)
                | models.Q(supplying_bank_id=caller_bank)
            )

        params = getattr(self.request, "query_params", getattr(self.request, "GET", {}))
        status_filter = params.get("status")
        priority = params.get("priority")
        blood_group = params.get("blood_group")
        bank_id = params.get("blood_bank")

        if status_filter:
            qs = qs.filter(status=status_filter)
        if priority:
            qs = qs.filter(priority=priority)
        if blood_group:
            qs = qs.filter(blood_group=blood_group)
        if bank_id:
            if not is_system_admin(user) and str(bank_id) != str(user_bank_id(user)):
                return qs.none()
            qs = qs.filter(models.Q(requesting_bank_id=bank_id) | models.Q(supplying_bank_id=bank_id))
        return qs

    def perform_create(self, serializer):
        data = serializer.validated_data
        req_bank = data["requesting_bank"]
        sup_bank = data["supplying_bank"]

        if not is_system_admin(self.request.user):
            caller_bank = user_bank_id(self.request.user)
            if not caller_bank or str(req_bank.id) != str(caller_bank):
                raise PermissionDenied("You may only initiate transfers on behalf of your own blood bank.")

        try:
            serializer.instance = TransferService.initiate_transfer(
                requesting_bank=req_bank,
                supplying_bank=sup_bank,
                blood_group=data["blood_group"],
                component_type=data["component_type"],
                units_requested=data["units_requested"],
                priority=data.get("priority", "ROUTINE"),
                requester_officer=self.request.user,
                clinical_justification=data.get("clinical_justification") or "",
                shortage_report=data.get("shortage_report"),
            )
        except ValidationError as exc:
            raise DRFValidationError({"error": "; ".join(exc.messages) if hasattr(exc, "messages") else str(exc)})

    def perform_update(self, serializer):
        raise PermissionDenied("Direct modification of transfer records is forbidden. Use workflow actions.")

    def perform_destroy(self, instance):
        raise PermissionDenied("Transfer records are immutable clinical audit trails and cannot be deleted.")

    # -------------------------------------------------------------------------
    # DECISION SUPPORT & EXPLORATION ACTIONS
    # -------------------------------------------------------------------------

    @action(detail=False, methods=["get"])
    def recommendations(self, request):
        """
        Standalone DSS recommendation query given query parameters.
        Supports either explicit parameters (blood_bank, blood_group, component_type)
        or a shortage_id lookup.
        """
        shortage_id = request.query_params.get("shortage_id") or request.query_params.get("shortage")
        if shortage_id:
            _validate_uuid(shortage_id, "shortage_id")
            try:
                shortage = ShortageReport.objects.get(id=shortage_id)
            except ShortageReport.DoesNotExist:
                return Response({"error": "Shortage report not found."}, status=status.HTTP_404_NOT_FOUND)
            if not is_system_admin(request.user):
                caller_bank = user_bank_id(request.user)
                if not caller_bank or str(shortage.blood_bank_id) != str(caller_bank):
                    raise PermissionDenied("You may only query transfer recommendations for your own blood bank.")
            recs = TransferService.generate_transfer_recommendations(
                requesting_bank=shortage.blood_bank,
                blood_group=shortage.blood_group,
                component_type=shortage.component_type,
                units_requested=shortage.units_needed,
                urgency=shortage.urgency
            )
            return Response({
                "requesting_bank": shortage.blood_bank.name,
                "shortage_id": str(shortage.id),
                "recommendations": recs
            })

        req_bank_id = request.query_params.get("blood_bank")
        blood_group = request.query_params.get("blood_group")
        comp_id = request.query_params.get("component_type")
        units = _parse_int(request.query_params.get("units_requested", 1), "units_requested")
        urgency = request.query_params.get("urgency", "ROUTINE")

        if not req_bank_id or not blood_group or not comp_id:
            return Response(
                {"error": "blood_bank, blood_group, and component_type query params are required."},
                status=status.HTTP_400_BAD_REQUEST
            )
        _validate_uuid(req_bank_id, "blood_bank")
        if not is_system_admin(request.user):
            caller_bank = user_bank_id(request.user)
            if not caller_bank or str(req_bank_id) != str(caller_bank):
                raise PermissionDenied("You may only query transfer recommendations for your own blood bank.")

        try:
            req_bank = BloodBank.objects.get(id=req_bank_id)
            comp_type = BloodComponentType.objects.get(id=comp_id)
            recs = TransferService.generate_transfer_recommendations(
                requesting_bank=req_bank,
                blood_group=blood_group,
                component_type=comp_type,
                units_requested=units,
                urgency=urgency
            )
            return Response({"requesting_bank": req_bank.name, "recommendations": recs})
        except (BloodBank.DoesNotExist, BloodComponentType.DoesNotExist):
            return Response({"error": "Blood bank or component type not found."}, status=status.HTTP_404_NOT_FOUND)
        except ValueError:
            return Response({"error": "Invalid component_type identifier."}, status=status.HTTP_400_BAD_REQUEST)

    @action(detail=False, methods=["get"])
    def surplus(self, request):
        """
        Identifies anonymized regional surplus aggregate counts eligible for sharing across the network.
        """
        bank_id = request.query_params.get("blood_bank")
        if bank_id:
            _validate_uuid(bank_id, "blood_bank")
        min_days = _parse_int(request.query_params.get("min_days_to_expiry", 2), "min_days_to_expiry")
        surplus = TransferService.identify_surplus(blood_bank=bank_id, min_days_to_expiry=min_days)
        return Response({"surplus_inventory": surplus})

    @action(detail=False, methods=["get"])
    def shortages(self, request):
        """
        Returns all active shortage reports across blood banks.
        """
        bank_id = request.query_params.get("blood_bank")
        if bank_id:
            _validate_uuid(bank_id, "blood_bank")
        shortages = TransferService.identify_shortages(blood_bank=bank_id)
        return Response(ShortageReportSerializer(shortages, many=True).data)

    # -------------------------------------------------------------------------
    # MULTI-PARTY APPROVAL & HANDSHAKE ACTIONS (STRICT DUAL-PARTY OWNERSHIP)
    # -------------------------------------------------------------------------

    @action(detail=True, methods=["post"], permission_classes=[IsBankStaff])
    def supplier_approve(self, request, pk=None):
        """
        Supplying Medical Officer authorizes release and atomically reserves blood units.
        """
        transfer = self.get_object()
        _assert_transfer_party(request.user, transfer.supplying_bank_id, "supplying")

        units = _parse_int(request.data.get("units_approved", transfer.units_requested), "units_approved")
        notes = request.data.get("clinical_verification_notes", "")
        if "crossmatch_acknowledged" not in request.data:
            crossmatch_ack = False
        else:
            crossmatch_ack = _parse_bool(request.data.get("crossmatch_acknowledged"), "crossmatch_acknowledged")

        try:
            approved = TransferService.supplier_authorize_and_reserve(
                transfer=transfer,
                officer=request.user,
                units_approved=units,
                clinical_notes=notes,
                crossmatch_acknowledged=crossmatch_ack
            )
            return Response(self.get_serializer(approved).data)
        except ValidationError as e:
            return Response({"error": "; ".join(e.messages) if hasattr(e, "messages") else str(e)}, status=status.HTTP_400_BAD_REQUEST)

    @action(detail=True, methods=["post"], permission_classes=[IsBankStaff])
    def supplier_reject(self, request, pk=None):
        """
        Supplying Medical Officer declines the transfer request with mandatory reason.
        """
        transfer = self.get_object()
        _assert_transfer_party(request.user, transfer.supplying_bank_id, "supplying")

        reason = request.data.get("rejection_reason")
        if not reason:
            return Response({"error": "rejection_reason is required"}, status=status.HTTP_400_BAD_REQUEST)

        try:
            declined = TransferService.supplier_reject_transfer(
                transfer=transfer,
                officer=request.user,
                rejection_reason=reason
            )
            return Response(self.get_serializer(declined).data)
        except ValidationError as e:
            return Response({"error": "; ".join(e.messages) if hasattr(e, "messages") else str(e)}, status=status.HTTP_400_BAD_REQUEST)

    @action(detail=True, methods=["post"], permission_classes=[IsBankStaff])
    def requester_confirm(self, request, pk=None):
        """
        Requesting Medical Officer confirms acceptance of approved terms.
        """
        transfer = self.get_object()
        _assert_transfer_party(request.user, transfer.requesting_bank_id, "requesting")

        comments = request.data.get("comments", "")
        try:
            confirmed = TransferService.requester_confirm_transfer(
                transfer=transfer,
                officer=request.user,
                comments=comments
            )
            return Response(self.get_serializer(confirmed).data)
        except ValidationError as e:
            return Response({"error": "; ".join(e.messages) if hasattr(e, "messages") else str(e)}, status=status.HTTP_400_BAD_REQUEST)

    @action(detail=True, methods=["post"], permission_classes=[IsBankStaff])
    def package(self, request, pk=None):
        """
        Supplying staff logs packaging into insulated container.
        """
        transfer = self.get_object()
        _assert_transfer_party(request.user, transfer.supplying_bank_id, "supplying")

        try:
            packaged = TransferService.package_transfer(
                transfer=transfer,
                officer=request.user,
                notes=request.data.get("notes", "")
            )
            return Response(self.get_serializer(packaged).data)
        except ValidationError as e:
            return Response({"error": "; ".join(e.messages) if hasattr(e, "messages") else str(e)}, status=status.HTTP_400_BAD_REQUEST)

    @action(detail=True, methods=["post"], url_path="dispatch", permission_classes=[IsBankStaff])
    def dispatch_transfer(self, request, pk=None):
        """
        Supplying staff logs departure, container code, and initial temperature.
        """
        transfer = self.get_object()
        _assert_transfer_party(request.user, transfer.supplying_bank_id, "supplying")

        container_code = request.data.get("shipping_container_code")
        courier_name = request.data.get("courier_service_name")
        courier_contact = request.data.get("courier_contact", "")
        dispatch_temp = request.data.get("dispatch_temperature")

        if not container_code or not courier_name or dispatch_temp is None:
            return Response(
                {"error": "shipping_container_code, courier_service_name, and dispatch_temperature are required."},
                status=status.HTTP_400_BAD_REQUEST
            )

        temp_val = _parse_float(dispatch_temp, "dispatch_temperature")
        try:
            dispatch_obj = TransferService.dispatch_transfer(
                transfer=transfer,
                container_code=container_code,
                courier_name=courier_name,
                courier_contact=courier_contact,
                dispatch_temp=temp_val,
                officer=request.user
            )
            return Response(TransferDispatchSerializer(dispatch_obj).data, status=status.HTTP_201_CREATED)
        except ValidationError as e:
            return Response({"error": "; ".join(e.messages) if hasattr(e, "messages") else str(e)}, status=status.HTTP_400_BAD_REQUEST)

    @action(detail=True, methods=["post"], permission_classes=[IsBankStaff])
    def verify_arrival(self, request, pk=None):
        """
        Receiving Medical Officer inspects arrival temperature and cold-chain integrity.
        Performs atomic transfer of inventory if safe, or destroys biohazards if breached.
        """
        transfer = self.get_object()
        _assert_transfer_party(request.user, transfer.requesting_bank_id, "requesting")

        arrival_temp = request.data.get("arrival_temperature")
        storage_unit_id = request.data.get("target_storage_unit")
        inspection_notes = request.data.get("inspection_notes", "")

        if arrival_temp is None:
            return Response({"error": "arrival_temperature is required"}, status=status.HTTP_400_BAD_REQUEST)

        temp_val = _parse_float(arrival_temp, "arrival_temperature")
        storage_unit = None
        if storage_unit_id:
            _validate_uuid(storage_unit_id, "target_storage_unit")
            try:
                storage_unit = StorageUnit.objects.get(id=storage_unit_id)
            except StorageUnit.DoesNotExist:
                return Response({"error": "Target storage unit not found"}, status=status.HTTP_404_NOT_FOUND)
            if str(storage_unit.blood_bank_id) != str(transfer.requesting_bank_id):
                raise PermissionDenied("Target storage unit does not belong to the requesting blood bank.")

        try:
            completed = TransferService.verify_and_complete_transfer(
                transfer=transfer,
                officer=request.user,
                arrival_temp=temp_val,
                target_storage_unit=storage_unit,
                inspection_notes=inspection_notes
            )
            return Response(self.get_serializer(completed).data)
        except ValidationError as e:
            return Response({"error": "; ".join(e.messages) if hasattr(e, "messages") else str(e)}, status=status.HTTP_400_BAD_REQUEST)

    @action(detail=True, methods=["post"], permission_classes=[IsBankStaff])
    def cancel(self, request, pk=None):
        """
        Cancels the transfer prior to dispatch and safely unlocks any reserved units.
        Allowed for either requesting or supplying blood bank staff (or System Admin).
        """
        transfer = self.get_object()
        if not is_system_admin(request.user):
            caller_bank = user_bank_id(request.user)
            if not caller_bank or str(caller_bank) not in (
                str(transfer.requesting_bank_id), str(transfer.supplying_bank_id)
            ):
                raise PermissionDenied("Only participating blood banks may cancel this transfer.")

        reason = request.data.get("cancellation_reason")
        if not reason:
            return Response({"error": "cancellation_reason is required"}, status=status.HTTP_400_BAD_REQUEST)

        try:
            cancelled = TransferService.cancel_transfer(
                transfer=transfer,
                officer=request.user,
                cancellation_reason=reason
            )
            return Response(self.get_serializer(cancelled).data)
        except ValidationError as e:
            return Response({"error": "; ".join(e.messages) if hasattr(e, "messages") else str(e)}, status=status.HTTP_400_BAD_REQUEST)


class TransferDispatchViewSet(viewsets.ModelViewSet):
    """
    Logistics tracking and telemetry monitoring for active transfers.
    Scoped to participating blood banks; direct mutations bypass workflow are denied.
    """
    queryset = TransferDispatch.objects.all().select_related(
        "transfer_request", "receiving_officer"
    ).prefetch_related("temperature_readings")
    serializer_class = TransferDispatchSerializer
    permission_classes = [IsBankStaff]

    def get_queryset(self):
        qs = super().get_queryset()
        user = self.request.user
        if is_system_admin(user):
            return qs
        caller_bank = user_bank_id(user)
        if not caller_bank:
            return qs.none()
        return qs.filter(
            models.Q(transfer_request__requesting_bank_id=caller_bank)
            | models.Q(transfer_request__supplying_bank_id=caller_bank)
        )

    def perform_create(self, serializer):
        raise PermissionDenied("Use POST /api/v1/transfers/{id}/dispatch/ to create dispatch records.")

    def perform_update(self, serializer):
        raise PermissionDenied("Direct dispatch modification is forbidden. Use workflow actions.")

    def perform_destroy(self, instance):
        raise PermissionDenied("Dispatch records cannot be deleted.")

    @action(detail=True, methods=["post"])
    def add_telemetry(self, request, pk=None):
        """
        Appends an IoT temperature reading and triggers alerts if temperature excursions occur.
        """
        dispatch = self.get_object()
        transfer = dispatch.transfer_request
        if not is_system_admin(request.user):
            caller_bank = user_bank_id(request.user)
            if not caller_bank or str(caller_bank) not in (
                str(transfer.requesting_bank_id), str(transfer.supplying_bank_id)
            ):
                raise PermissionDenied("Only participating blood banks may log telemetry for this transfer.")

        temp = request.data.get("temperature")
        if temp is None:
            return Response({"error": "temperature is required"}, status=status.HTTP_400_BAD_REQUEST)

        temp_val = _parse_float(temp, "temperature")
        log = TransferService.log_cold_chain_reading(dispatch=dispatch, temperature=temp_val)
        return Response(ColdChainLogSerializer(log).data, status=status.HTTP_201_CREATED)


# Alias
TransferRequestViewSet = BloodTransferViewSet
