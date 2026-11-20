"""
ViewSets for Blood Requisitions and Item Allocations.
"""

from rest_framework import viewsets, permissions, status
from rest_framework.decorators import action
from rest_framework.response import Response
from django.core.exceptions import ValidationError
from blood_requests.models import BloodRequisition, RequisitionItem, FulfillmentLog
from blood_requests.serializers import (
    BloodRequisitionSerializer, RequisitionItemSerializer, FulfillmentLogSerializer
)
from blood_requests.services import RequisitionService
from inventory.models import BloodUnit
from common.permissions import IsBankStaff


class BloodRequisitionViewSet(viewsets.ModelViewSet):
    queryset = BloodRequisition.objects.all().prefetch_related("items__fulfillments").select_related("hospital", "target_blood_bank", "requested_by")
    serializer_class = BloodRequisitionSerializer
    permission_classes = [permissions.IsAuthenticated]

    def perform_create(self, serializer):
        serializer.save(requested_by=self.request.user)


class RequisitionItemViewSet(viewsets.ModelViewSet):
    queryset = RequisitionItem.objects.all().select_related("requisition", "component_type")
    serializer_class = RequisitionItemSerializer
    permission_classes = [permissions.IsAuthenticated]

    @action(detail=True, methods=["post"], permission_classes=[IsBankStaff])
    def allocate_unit(self, request, pk=None):
        item = self.get_object()
        unit_id = request.data.get("blood_unit")
        try:
            unit = BloodUnit.objects.get(id=unit_id)
        except BloodUnit.DoesNotExist:
            return Response({"error": "Blood unit not found"}, status=status.HTTP_404_NOT_FOUND)

        try:
            log = RequisitionService.allocate_unit_to_item(
                item=item,
                unit=unit,
                allocated_by=request.user
            )
            return Response(FulfillmentLogSerializer(log).data, status=status.HTTP_201_CREATED)
        except ValidationError as e:
            return Response({"error": str(e)}, status=status.HTTP_400_BAD_REQUEST)
