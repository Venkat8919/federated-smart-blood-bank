"""
ViewSets for Inter-Bank Sharing, Transfer Requests, and Dispatches.
"""

from rest_framework import viewsets, permissions, status
from rest_framework.decorators import action
from rest_framework.response import Response
from django.core.exceptions import ValidationError
from blood_transfers.models import (
    SurplusListing, TransferRequest, TransferRecommendation,
    TransferDispatch, ColdChainLog
)
from blood_transfers.serializers import (
    SurplusListingSerializer, TransferRequestSerializer,
    TransferRecommendationSerializer, TransferDispatchSerializer, ColdChainLogSerializer
)
from blood_transfers.services import TransferService
from common.permissions import IsBankAdmin, IsBankStaff


class SurplusListingViewSet(viewsets.ModelViewSet):
    queryset = SurplusListing.objects.all().select_related("blood_bank", "component_type")
    serializer_class = SurplusListingSerializer
    permission_classes = [permissions.IsAuthenticated]


class TransferRequestViewSet(viewsets.ModelViewSet):
    queryset = TransferRequest.objects.all().select_related(
        "requesting_bank", "supplying_bank", "component_type",
        "requester_officer", "supplier_officer"
    ).prefetch_related("recommendation", "dispatch")
    serializer_class = TransferRequestSerializer
    permission_classes = [permissions.IsAuthenticated]

    def perform_create(self, serializer):
        req = serializer.save(requester_officer=self.request.user)
        TransferService.calculate_tfi(req)

    @action(detail=True, methods=["post"], permission_classes=[IsBankAdmin])
    def approve(self, request, pk=None):
        transfer = self.get_object()
        units = request.data.get("units_approved", transfer.units_requested)
        try:
            approved = TransferService.supplier_approve_transfer(
                transfer=transfer,
                officer=request.user,
                units_approved=int(units)
            )
            return Response(self.get_serializer(approved).data)
        except ValidationError as e:
            return Response({"error": str(e)}, status=status.HTTP_400_BAD_REQUEST)


class TransferDispatchViewSet(viewsets.ModelViewSet):
    queryset = TransferDispatch.objects.all().select_related("transfer_request", "receiving_officer").prefetch_related("temperature_readings")
    serializer_class = TransferDispatchSerializer
    permission_classes = [IsBankStaff]

    @action(detail=True, methods=["post"])
    def verify_arrival(self, request, pk=None):
        dispatch = self.get_object()
        arrival_temp = request.data.get("arrival_temperature")
        if arrival_temp is None:
            return Response({"error": "arrival_temperature is required"}, status=status.HTTP_400_BAD_REQUEST)

        updated = TransferService.verify_and_accept_dispatch(
            dispatch=dispatch,
            officer=request.user,
            arrival_temp=float(arrival_temp)
        )
        return Response(self.get_serializer(updated).data)
