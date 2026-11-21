"""
ViewSets for Inter-Bank Sharing, Transfer DSS, Multi-Party Approval Workflow, and Cold-Chain Tracking.
"""

from rest_framework import viewsets, permissions, status
from rest_framework.decorators import action
from rest_framework.response import Response
from django.db import models
from django.core.exceptions import ValidationError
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
from common.permissions import IsBankAdmin, IsBankStaff


class BloodBankLocationViewSet(viewsets.ModelViewSet):
    """
    Geographic location metadata and service radii for participating blood banks.
    """
    queryset = BloodBankLocation.objects.all().select_related("blood_bank")
    serializer_class = BloodBankLocationSerializer
    permission_classes = [permissions.IsAuthenticated]


class ShortageReportViewSet(viewsets.ModelViewSet):
    """
    Shortage reporting and tracking. Connects depleted blood banks to regional surplus.
    """
    queryset = ShortageReport.objects.all().select_related("blood_bank", "component_type", "reported_by")
    serializer_class = ShortageReportSerializer
    permission_classes = [permissions.IsAuthenticated]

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

    def perform_create(self, serializer):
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

    @action(detail=True, methods=["get"])
    def recommendations(self, request, pk=None):
        """
        Calculates and returns ranked DSS recommendations for a reported shortage.
        """
        shortage = self.get_object()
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
    permission_classes = [permissions.IsAuthenticated]


class BloodTransferViewSet(viewsets.ModelViewSet):
    """
    Complete lifecycle management for Inter-Bank Blood Sharing.
    Equipped with DSS recommendations, multi-party approvals, atomic reservation, and cold-chain receipt.
    """
    queryset = BloodTransfer.objects.all().select_related(
        "requesting_bank", "supplying_bank", "component_type",
        "requester_officer", "supplier_officer", "shortage_report"
    ).prefetch_related("recommendation", "dispatch", "items__blood_unit", "approvals__approver")
    serializer_class = BloodTransferSerializer
    permission_classes = [permissions.IsAuthenticated]

    def get_queryset(self):
        qs = super().get_queryset()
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
            qs = qs.filter(models.Q(requesting_bank_id=bank_id) | models.Q(supplying_bank_id=bank_id))
        return qs

    def perform_create(self, serializer):
        transfer = serializer.save(requester_officer=self.request.user)
        TransferService.calculate_tfi(transfer)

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
            try:
                shortage = ShortageReport.objects.get(id=shortage_id)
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
            except ShortageReport.DoesNotExist:
                return Response({"error": "Shortage report not found."}, status=status.HTTP_404_NOT_FOUND)

        req_bank_id = request.query_params.get("blood_bank")
        blood_group = request.query_params.get("blood_group")
        comp_id = request.query_params.get("component_type")
        units = request.query_params.get("units_requested", 1)
        urgency = request.query_params.get("urgency", "ROUTINE")

        if not req_bank_id or not blood_group or not comp_id:
            return Response(
                {"error": "blood_bank, blood_group, and component_type query params are required."},
                status=status.HTTP_400_BAD_REQUEST
            )

        try:
            req_bank = BloodBank.objects.get(id=req_bank_id)
            comp_type = BloodComponentType.objects.get(id=comp_id)
            recs = TransferService.generate_transfer_recommendations(
                requesting_bank=req_bank,
                blood_group=blood_group,
                component_type=comp_type,
                units_requested=int(units),
                urgency=urgency
            )
            return Response({"requesting_bank": req_bank.name, "recommendations": recs})
        except (BloodBank.DoesNotExist, BloodComponentType.DoesNotExist):
            return Response({"error": "Blood bank or component type not found."}, status=status.HTTP_404_NOT_FOUND)

    @action(detail=False, methods=["get"])
    def surplus(self, request):
        """
        Identifies all active surplus inventory eligible for sharing across the network.
        """
        bank_id = request.query_params.get("blood_bank")
        min_days = int(request.query_params.get("min_days_to_expiry", 2))
        surplus = TransferService.identify_surplus(blood_bank=bank_id, min_days_to_expiry=min_days)
        return Response({"surplus_inventory": surplus})

    @action(detail=False, methods=["get"])
    def shortages(self, request):
        """
        Returns all active shortage reports across blood banks.
        """
        bank_id = request.query_params.get("blood_bank")
        shortages = TransferService.identify_shortages(blood_bank=bank_id)
        return Response(ShortageReportSerializer(shortages, many=True).data)

    # -------------------------------------------------------------------------
    # MULTI-PARTY APPROVAL & HANDSHAKE ACTIONS
    # -------------------------------------------------------------------------

    @action(detail=True, methods=["post"], permission_classes=[IsBankStaff])
    def supplier_approve(self, request, pk=None):
        """
        Supplying Medical Officer authorizes release and atomically reserves blood units.
        """
        transfer = self.get_object()
        units = request.data.get("units_approved", transfer.units_requested)
        notes = request.data.get("clinical_verification_notes", "")
        crossmatch_ack = request.data.get("crossmatch_acknowledged", True)

        try:
            approved = TransferService.supplier_authorize_and_reserve(
                transfer=transfer,
                officer=request.user,
                units_approved=int(units),
                clinical_notes=notes,
                crossmatch_acknowledged=bool(crossmatch_ack)
            )
            return Response(self.get_serializer(approved).data)
        except ValidationError as e:
            return Response({"error": str(e)}, status=status.HTTP_400_BAD_REQUEST)

    @action(detail=True, methods=["post"], permission_classes=[IsBankStaff])
    def supplier_reject(self, request, pk=None):
        """
        Supplying Medical Officer declines the transfer request with mandatory reason.
        """
        transfer = self.get_object()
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
            return Response({"error": str(e)}, status=status.HTTP_400_BAD_REQUEST)

    @action(detail=True, methods=["post"], permission_classes=[IsBankStaff])
    def requester_confirm(self, request, pk=None):
        """
        Requesting Medical Officer confirms acceptance of approved terms.
        """
        transfer = self.get_object()
        comments = request.data.get("comments", "")
        try:
            confirmed = TransferService.requester_confirm_transfer(
                transfer=transfer,
                officer=request.user,
                comments=comments
            )
            return Response(self.get_serializer(confirmed).data)
        except ValidationError as e:
            return Response({"error": str(e)}, status=status.HTTP_400_BAD_REQUEST)

    @action(detail=True, methods=["post"], permission_classes=[IsBankStaff])
    def package(self, request, pk=None):
        """
        Supplying staff logs packaging into insulated container.
        """
        transfer = self.get_object()
        try:
            packaged = TransferService.package_transfer(
                transfer=transfer,
                officer=request.user,
                notes=request.data.get("notes", "")
            )
            return Response(self.get_serializer(packaged).data)
        except ValidationError as e:
            return Response({"error": str(e)}, status=status.HTTP_400_BAD_REQUEST)

    @action(detail=True, methods=["post"], url_path="dispatch", permission_classes=[IsBankStaff])
    def dispatch_transfer(self, request, pk=None):
        """
        Supplying staff logs departure, container code, and initial temperature.
        """
        transfer = self.get_object()
        container_code = request.data.get("shipping_container_code")
        courier_name = request.data.get("courier_service_name")
        courier_contact = request.data.get("courier_contact", "")
        dispatch_temp = request.data.get("dispatch_temperature")

        if not container_code or not courier_name or dispatch_temp is None:
            return Response(
                {"error": "shipping_container_code, courier_service_name, and dispatch_temperature are required."},
                status=status.HTTP_400_BAD_REQUEST
            )

        try:
            dispatch_obj = TransferService.dispatch_transfer(
                transfer=transfer,
                container_code=container_code,
                courier_name=courier_name,
                courier_contact=courier_contact,
                dispatch_temp=float(dispatch_temp),
                officer=request.user
            )
            return Response(TransferDispatchSerializer(dispatch_obj).data, status=status.HTTP_201_CREATED)
        except ValidationError as e:
            return Response({"error": str(e)}, status=status.HTTP_400_BAD_REQUEST)

    @action(detail=True, methods=["post"], permission_classes=[IsBankStaff])
    def verify_arrival(self, request, pk=None):
        """
        Receiving Medical Officer inspects arrival temperature and cold-chain integrity.
        Performs atomic transfer of inventory if safe, or destroys biohazards if breached.
        """
        transfer = self.get_object()
        arrival_temp = request.data.get("arrival_temperature")
        storage_unit_id = request.data.get("target_storage_unit")
        inspection_notes = request.data.get("inspection_notes", "")

        if arrival_temp is None:
            return Response({"error": "arrival_temperature is required"}, status=status.HTTP_400_BAD_REQUEST)

        storage_unit = None
        if storage_unit_id:
            try:
                storage_unit = StorageUnit.objects.get(id=storage_unit_id)
            except StorageUnit.DoesNotExist:
                return Response({"error": "Target storage unit not found"}, status=status.HTTP_404_NOT_FOUND)

        try:
            completed = TransferService.verify_and_complete_transfer(
                transfer=transfer,
                officer=request.user,
                arrival_temp=float(arrival_temp),
                target_storage_unit=storage_unit,
                inspection_notes=inspection_notes
            )
            return Response(self.get_serializer(completed).data)
        except ValidationError as e:
            return Response({"error": str(e)}, status=status.HTTP_400_BAD_REQUEST)

    @action(detail=True, methods=["post"], permission_classes=[IsBankStaff])
    def cancel(self, request, pk=None):
        """
        Cancels the transfer prior to dispatch and safely unlocks any reserved units.
        """
        transfer = self.get_object()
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
            return Response({"error": str(e)}, status=status.HTTP_400_BAD_REQUEST)


class TransferDispatchViewSet(viewsets.ModelViewSet):
    """
    Logistics tracking and telemetry monitoring for active transfers.
    """
    queryset = TransferDispatch.objects.all().select_related("transfer_request", "receiving_officer").prefetch_related("temperature_readings")
    serializer_class = TransferDispatchSerializer
    permission_classes = [IsBankStaff]

    @action(detail=True, methods=["post"])
    def add_telemetry(self, request, pk=None):
        """
        Appends an IoT temperature reading and triggers alerts if temperature excursions occur.
        """
        dispatch = self.get_object()
        temp = request.data.get("temperature")
        if temp is None:
            return Response({"error": "temperature is required"}, status=status.HTTP_400_BAD_REQUEST)

        log = TransferService.log_cold_chain_reading(dispatch=dispatch, temperature=float(temp))
        return Response(ColdChainLogSerializer(log).data, status=status.HTTP_201_CREATED)


# Alias
TransferRequestViewSet = BloodTransferViewSet
