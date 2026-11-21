"""
ViewSets for Inventory, Units, Real-Time Aggregates, Components, Testing, and Audit logs.
"""

from datetime import datetime, timezone, timedelta
from rest_framework import viewsets, permissions, status
from rest_framework.decorators import action
from rest_framework.response import Response
from inventory.models import (
    BloodType, BloodComponentType, BloodUnit, BloodInventory,
    InfectiousTestRecord, InventoryAuditLog, DiscardLog
)
from inventory.serializers import (
    BloodTypeSerializer, BloodComponentTypeSerializer, BloodUnitSerializer,
    BloodInventorySerializer, InfectiousTestRecordSerializer,
    InventoryAuditLogSerializer, DiscardLogSerializer
)
from inventory.services import InventoryService
from common.permissions import IsBankStaff, IsBankAdmin
from common.models import UnitStatus


class BloodTypeViewSet(viewsets.ReadOnlyModelViewSet):
    """
    Read-only reference data for ABO/Rh blood groups and clinical compatibility.
    """
    queryset = BloodType.objects.all()
    serializer_class = BloodTypeSerializer
    permission_classes = [permissions.IsAuthenticated]


class BloodComponentTypeViewSet(viewsets.ReadOnlyModelViewSet):
    """
    Read-only reference data for biological blood components and shelf-life policies.
    """
    queryset = BloodComponentType.objects.all()
    serializer_class = BloodComponentTypeSerializer
    permission_classes = [permissions.IsAuthenticated]


class BloodUnitViewSet(viewsets.ModelViewSet):
    """
    Full CRUD management for individual physical blood units.
    Equipped with granular query filtering: status, blood_group, expiring soon, and availability.
    """
    queryset = BloodUnit.objects.all().select_related(
        "blood_bank", "component_type", "storage_unit", "tti_test"
    )
    serializer_class = BloodUnitSerializer
    permission_classes = [IsBankStaff]

    def get_queryset(self):
        qs = super().get_queryset()
        bank_id = self.request.query_params.get("blood_bank")
        status_filter = self.request.query_params.get("status")
        blood_group = self.request.query_params.get("blood_group")
        component = self.request.query_params.get("component_type")
        is_avail = self.request.query_params.get("is_available")
        expiring_days = self.request.query_params.get("expiring_within_days")
        barcode = self.request.query_params.get("search")

        if bank_id:
            qs = qs.filter(blood_bank_id=bank_id)
        if status_filter:
            qs = qs.filter(status=status_filter)
        if blood_group:
            qs = qs.filter(blood_group=blood_group)
        if component:
            qs = qs.filter(component_type_id=component)
        if barcode:
            qs = qs.filter(unit_barcode__icontains=barcode)

        now = datetime.now(timezone.utc)
        if is_avail and is_avail.lower() in ["true", "1"]:
            qs = qs.filter(status=UnitStatus.AVAILABLE, expiry_date__gt=now)

        if expiring_days:
            try:
                days = int(expiring_days)
                threshold = now + timedelta(days=days)
                qs = qs.filter(expiry_date__lte=threshold, expiry_date__gt=now, status=UnitStatus.AVAILABLE)
            except ValueError:
                pass

        return qs

    def perform_create(self, serializer):
        component_type = serializer.validated_data["component_type"]
        col_date = serializer.validated_data.get("collection_date") or datetime.now(timezone.utc)
        exp_date = serializer.validated_data.get("expiry_date")
        if not exp_date:
            exp_date = col_date + timedelta(days=component_type.shelf_life_days)

        unit = serializer.save(
            collection_date=col_date,
            expiry_date=exp_date
        )
        InventoryService.transition_status(
            unit=unit,
            new_status=unit.status,
            performed_by=self.request.user,
            reason="Blood unit created via API."
        )

    @action(detail=True, methods=["post"])
    def transition(self, request, pk=None):
        """Transitions unit status inside an atomic transaction with audit logging."""
        unit = self.get_object()
        new_status = request.data.get("status")
        reason = request.data.get("reason", "")
        if not new_status or new_status not in UnitStatus.values:
            return Response(
                {"error": f"Invalid or missing status. Valid choices are: {UnitStatus.values}"},
                status=status.HTTP_400_BAD_REQUEST
            )
        updated_unit = InventoryService.transition_status(
            unit=unit,
            new_status=new_status,
            performed_by=request.user,
            reason=reason
        )
        return Response(self.get_serializer(updated_unit).data)

    @action(detail=False, methods=["post"], permission_classes=[IsBankAdmin])
    def sweep_expired(self, request):
        """Scans and marks all expired units across blood bank."""
        bank_id = request.data.get("blood_bank")
        count = InventoryService.sweep_expired_units(blood_bank=bank_id)
        return Response({"message": f"Sweep completed. {count} units transitioned to EXPIRED."}, status=status.HTTP_200_OK)


class BloodInventoryViewSet(viewsets.ReadOnlyModelViewSet):
    """
    Real-time aggregated inventory levels per blood bank, group, and component.
    """
    queryset = BloodInventory.objects.all().select_related("blood_bank", "component_type")
    serializer_class = BloodInventorySerializer
    permission_classes = [permissions.IsAuthenticated]

    def get_queryset(self):
        qs = super().get_queryset()
        bank_id = self.request.query_params.get("blood_bank")
        blood_group = self.request.query_params.get("blood_group")
        component = self.request.query_params.get("component_type")

        if bank_id:
            qs = qs.filter(blood_bank_id=bank_id)
        if blood_group:
            qs = qs.filter(blood_group=blood_group)
        if component:
            qs = qs.filter(component_type_id=component)
        return qs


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


class InventoryAuditLogViewSet(viewsets.ReadOnlyModelViewSet):
    """
    Tamper-evident audit log for all unit inventory state transitions.
    """
    queryset = InventoryAuditLog.objects.all().select_related("blood_unit", "performed_by")
    serializer_class = InventoryAuditLogSerializer
    permission_classes = [IsBankStaff]

    def get_queryset(self):
        qs = super().get_queryset()
        unit_id = self.request.query_params.get("blood_unit")
        if unit_id:
            qs = qs.filter(blood_unit_id=unit_id)
        return qs


class DiscardLogViewSet(viewsets.ReadOnlyModelViewSet):
    queryset = DiscardLog.objects.all().select_related("blood_unit", "discarded_by")
    serializer_class = DiscardLogSerializer
    permission_classes = [IsBankStaff]
