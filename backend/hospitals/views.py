"""
ViewSets for BloodBanks, Hospitals, and StorageUnits.
Enforces strict RBAC and bank-level tenant isolation.
"""

from datetime import datetime, timedelta, timezone
from decimal import Decimal, InvalidOperation
from rest_framework import status, viewsets
from rest_framework.decorators import action
from rest_framework.exceptions import PermissionDenied
from rest_framework.response import Response
from hospitals.models import BloodBank, Hospital, StorageUnit, StorageTemperatureLog
from hospitals.serializers import (
    BloodBankSerializer,
    HospitalSerializer,
    StorageTemperatureLogSerializer,
    StorageUnitSerializer,
)
from hospitals.services import FacilityService
from notifications.models import NotificationCategory, SystemAlert
from notifications.services import NotificationService
from common.models import AlertSeverity, UnitStatus
from common.permissions import (
    IsBankAdminOwnerOrSystemAdmin,
    IsBankStaffOwnerOrSystemAdmin,
    IsClinicalStaff,
    IsSystemAdmin,
    is_system_admin,
    user_bank_id,
)


class BloodBankViewSet(viewsets.ModelViewSet):
    queryset = BloodBank.objects.all().prefetch_related("storage_units")
    serializer_class = BloodBankSerializer
    permission_classes = [IsBankAdminOwnerOrSystemAdmin]

    def perform_create(self, serializer):
        if not is_system_admin(self.request.user):
            raise PermissionDenied("Only System Administrators may register new blood banks.")
        serializer.save()

    def perform_destroy(self, instance):
        if not is_system_admin(self.request.user):
            raise PermissionDenied("Only System Administrators may delete blood banks.")
        instance.delete()

    @action(detail=True, methods=["get"])
    def capacity(self, request, pk=None):
        blood_bank = self.get_object()
        if not is_system_admin(request.user):
            caller_bank = user_bank_id(request.user)
            if not caller_bank or str(caller_bank) != str(blood_bank.id):
                raise PermissionDenied("You may only inspect storage capacity for your own blood bank.")
        capacity_info = FacilityService.get_bank_storage_capacity(blood_bank)
        return Response(capacity_info)


class HospitalViewSet(viewsets.ModelViewSet):
    queryset = Hospital.objects.all()
    serializer_class = HospitalSerializer

    def get_permissions(self):
        if self.action in ["list", "retrieve"]:
            return [IsClinicalStaff()]
        return [IsSystemAdmin()]


class StorageUnitViewSet(viewsets.ModelViewSet):
    queryset = StorageUnit.objects.all().select_related("blood_bank")
    serializer_class = StorageUnitSerializer
    permission_classes = [IsBankStaffOwnerOrSystemAdmin]

    def get_queryset(self):
        qs = super().get_queryset()
        user = self.request.user
        if not is_system_admin(user):
            caller_bank = user_bank_id(user)
            if not caller_bank:
                return qs.none()
            qs = qs.filter(blood_bank_id=caller_bank)
        bank_id = self.request.query_params.get("blood_bank")
        if bank_id and is_system_admin(user):
            qs = qs.filter(blood_bank_id=bank_id)
        return qs

    def perform_create(self, serializer):
        target_bank = serializer.validated_data.get("blood_bank")
        if not is_system_admin(self.request.user):
            caller_bank = user_bank_id(self.request.user)
            if not caller_bank or not target_bank or str(target_bank.id) != str(caller_bank):
                raise PermissionDenied("You may only create storage units for your own blood bank.")
        serializer.save()

    def perform_update(self, serializer):
        target_bank = serializer.validated_data.get("blood_bank", serializer.instance.blood_bank)
        if not is_system_admin(self.request.user):
            caller_bank = user_bank_id(self.request.user)
            if not caller_bank or str(target_bank.id) != str(caller_bank):
                raise PermissionDenied("You cannot move a storage unit to another blood bank.")
        serializer.save()

    @action(detail=True, methods=["post"], url_path="log-temperature")
    def log_temperature(self, request, pk=None):
        """
        Records a cold-chain temperature reading for a storage unit.
        Automatically flags excursions outside [target_temp_min, target_temp_max],
        raising a SystemAlert and notifying bank staff.
        """
        unit = self.get_object()
        raw_temp = request.data.get("temperature_c")
        if raw_temp is None or raw_temp == "":
            return Response({"error": "temperature_c is required."}, status=status.HTTP_400_BAD_REQUEST)
        try:
            temp_c = Decimal(str(raw_temp))
        except (InvalidOperation, ValueError):
            return Response({"error": "temperature_c must be a valid number."}, status=status.HTTP_400_BAD_REQUEST)

        if not temp_c.is_finite() or temp_c < Decimal("-90") or temp_c > Decimal("60"):
            return Response({"error": "temperature_c out of plausible sensor bounds (-90 to 60°C)."}, status=status.HTTP_400_BAD_REQUEST)

        is_excursion = temp_c < unit.target_temp_min or temp_c > unit.target_temp_max
        notes = (request.data.get("notes") or "").strip()

        log = StorageTemperatureLog.objects.create(
            storage_unit=unit,
            recorded_by=request.user,
            temperature_c=temp_c,
            is_excursion=is_excursion,
            notes=notes,
        )

        if is_excursion:
            title = f"Cold-Chain Excursion: {unit.unit_name}"
            msg = (
                f"Recorded {temp_c}°C in {unit.unit_name} ({unit.blood_bank.name}), "
                f"outside safe range {unit.target_temp_min}°C to {unit.target_temp_max}°C."
            )
            SystemAlert.objects.create(
                blood_bank=unit.blood_bank,
                severity=AlertSeverity.CRITICAL,
                title=title,
                message=msg,
            )
            NotificationService.notify_bank_staff(
                blood_bank=unit.blood_bank,
                title=title,
                message=msg,
                category=NotificationCategory.COLD_CHAIN,
                severity=AlertSeverity.CRITICAL,
                related_object_type="StorageUnit",
                related_object_id=unit.id,
            )

        return Response(StorageTemperatureLogSerializer(log).data, status=status.HTTP_201_CREATED)

    @action(detail=True, methods=["get"])
    def status(self, request, pk=None):
        """
        Live storage unit occupancy, expiring-5d count, component breakdown, and recent temperature logs.
        """
        unit = self.get_object()
        now = datetime.now(timezone.utc)
        soon = now + timedelta(days=5)
        active_statuses = [
            UnitStatus.QUARANTINE,
            UnitStatus.TESTED_SAFE,
            UnitStatus.AVAILABLE,
            UnitStatus.RESERVED,
        ]
        stored_qs = unit.stored_units.filter(status__in=active_statuses).select_related("component_type")
        current_count = stored_qs.count()
        expiring_5d = stored_qs.filter(status=UnitStatus.AVAILABLE, expiry_date__gt=now, expiry_date__lte=soon).count()
        by_component = {}
        for bu in stored_qs:
            cname = bu.component_type.name
            by_component[cname] = by_component.get(cname, 0) + 1
        recent_logs = unit.temperature_logs.order_by("-recorded_at")[:10]
        return Response({
            "storage_unit": StorageUnitSerializer(unit).data,
            "current_units_count": current_count,
            "capacity_units": unit.capacity_units,
            "available_slots": max(0, unit.capacity_units - current_count),
            "utilization_pct": round((current_count / unit.capacity_units) * 100, 1) if unit.capacity_units else 0.0,
            "expiring_within_5d": expiring_5d,
            "component_breakdown": by_component,
            "recent_temperature_logs": StorageTemperatureLogSerializer(recent_logs, many=True).data,
        })
