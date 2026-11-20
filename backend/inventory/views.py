"""
ViewSets for Inventory, Testing, and Discard management.
"""

from rest_framework import viewsets, permissions, status
from rest_framework.decorators import action
from rest_framework.response import Response
from inventory.models import (
    BloodComponentType, BloodUnit, InfectiousTestRecord,
    InventoryAuditLog, DiscardLog
)
from inventory.serializers import (
    BloodComponentTypeSerializer, BloodUnitSerializer,
    InfectiousTestRecordSerializer, InventoryAuditLogSerializer, DiscardLogSerializer
)
from inventory.services import InventoryService
from common.permissions import IsBankStaff


class BloodComponentTypeViewSet(viewsets.ReadOnlyModelViewSet):
    queryset = BloodComponentType.objects.all()
    serializer_class = BloodComponentTypeSerializer
    permission_classes = [permissions.IsAuthenticated]


class BloodUnitViewSet(viewsets.ModelViewSet):
    queryset = BloodUnit.objects.all().select_related("blood_bank", "component_type", "storage_unit", "tti_test")
    serializer_class = BloodUnitSerializer
    permission_classes = [IsBankStaff]

    def get_queryset(self):
        qs = super().get_queryset()
        bank_id = self.request.query_params.get("blood_bank")
        status_filter = self.request.query_params.get("status")
        blood_group = self.request.query_params.get("blood_group")

        if bank_id:
            qs = qs.filter(blood_bank_id=bank_id)
        if status_filter:
            qs = qs.filter(status=status_filter)
        if blood_group:
            qs = qs.filter(blood_group=blood_group)
        return qs

    @action(detail=True, methods=["post"])
    def transition(self, request, pk=None):
        unit = self.get_object()
        new_status = request.data.get("status")
        reason = request.data.get("reason", "")
        updated_unit = InventoryService.transition_status(
            unit=unit,
            new_status=new_status,
            performed_by=request.user,
            reason=reason
        )
        return Response(self.get_serializer(updated_unit).data)


class InfectiousTestRecordViewSet(viewsets.ModelViewSet):
    queryset = InfectiousTestRecord.objects.all().select_related("blood_unit", "tested_by")
    serializer_class = InfectiousTestRecordSerializer
    permission_classes = [IsBankStaff]

    def create(self, request, *args, **kwargs):
        unit_id = request.data.get("blood_unit")
        try:
            unit = BloodUnit.objects.get(id=unit_id)
        except BloodUnit.DoesNotExist:
            return Response({"error": "Blood unit not found"}, status=status.HTTP_404_NOT_FOUND)

        record = InventoryService.record_tti_panel(
            unit=unit,
            tested_by=request.user,
            hiv=request.data.get("hiv_test"),
            hbsag=request.data.get("hbsag_test"),
            hcv=request.data.get("hcv_test"),
            syphilis=request.data.get("syphilis_test"),
            malaria=request.data.get("malaria_test")
        )
        return Response(self.get_serializer(record).data, status=status.HTTP_201_CREATED)


class DiscardLogViewSet(viewsets.ReadOnlyModelViewSet):
    queryset = DiscardLog.objects.all().select_related("blood_unit", "discarded_by")
    serializer_class = DiscardLogSerializer
    permission_classes = [IsBankStaff]
