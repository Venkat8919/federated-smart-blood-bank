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
from common.models import UserRole


class CanManageRequisitions(permissions.BasePermission):
    """
    Enforces that only clinical personnel (Hospital Staff, Blood Bank Staff, Bank Admins, System Admins)
    can create or update hospital blood requisitions. Donors cannot create requisitions.
    """
    def has_permission(self, request, view):
        if not (request.user and request.user.is_authenticated):
            return False
        if request.method in permissions.SAFE_METHODS:
            return True
        return (
            request.user.role in [
                UserRole.HOSPITAL_STAFF, UserRole.HOSPITAL_USER,
                UserRole.BANK_STAFF, UserRole.BANK_ADMIN,
                UserRole.SYSTEM_ADMIN, UserRole.SUPER_ADMIN
            ] or request.user.is_superuser
        )


class BloodRequisitionViewSet(viewsets.ModelViewSet):
    queryset = BloodRequisition.objects.all().prefetch_related("items__fulfillments").select_related("hospital", "target_blood_bank", "requested_by")
    serializer_class = BloodRequisitionSerializer
    permission_classes = [CanManageRequisitions]

    def perform_create(self, serializer):
        serializer.save(requested_by=self.request.user)


class RequisitionItemViewSet(viewsets.ModelViewSet):
    queryset = RequisitionItem.objects.all().select_related("requisition", "component_type")
    serializer_class = RequisitionItemSerializer
    permission_classes = [CanManageRequisitions]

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
