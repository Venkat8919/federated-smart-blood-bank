"""
ViewSets for Inventory, Units, Real-Time Aggregates, Components, Testing, and Audit logs.
"""

import uuid
from datetime import datetime, timezone, timedelta
from django.core.exceptions import ValidationError as DjangoValidationError
from rest_framework import viewsets, permissions, status
from rest_framework.decorators import action
from rest_framework.exceptions import PermissionDenied, ValidationError as DRFValidationError
from rest_framework.response import Response
from inventory.models import (
    BloodType, BloodComponentType, BloodUnit, BloodInventory,
    InfectiousTestRecord, InventoryAuditLog, DiscardLog,
    CLEARED_TTI_QUERY,
)
from inventory.serializers import (
    BloodTypeSerializer, BloodComponentTypeSerializer, BloodUnitSerializer,
    BloodInventorySerializer, InfectiousTestRecordSerializer,
    InventoryAuditLogSerializer, DiscardLogSerializer
)
from inventory.services import InventoryService
from common.permissions import (
    IsBankStaff,
    IsBankAdmin,
    IsClinicalStaff,
    IsSystemAdmin,
    is_hospital_staff,
    is_system_admin,
    user_bank_id,
)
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
    Enforces bank-level tenant isolation, mandatory quarantine intake, and strict state transitions.
    """
    queryset = BloodUnit.objects.all().select_related(
        "blood_bank", "component_type", "storage_unit", "tti_test", "tti_test__tested_by"
    )
    serializer_class = BloodUnitSerializer
    permission_classes = [IsBankStaff]

    def get_queryset(self):
        qs = super().get_queryset()
        user = self.request.user
        if not is_system_admin(user):
            caller_bank = user_bank_id(user)
            if not caller_bank:
                return qs.none()
            qs = qs.filter(blood_bank_id=caller_bank)

        bank_id = self.request.query_params.get("blood_bank")
        status_filter = self.request.query_params.get("status")
        blood_group = self.request.query_params.get("blood_group")
        component = self.request.query_params.get("component_type")
        is_avail = self.request.query_params.get("is_available")
        expiring_days = self.request.query_params.get("expiring_within_days")
        barcode = self.request.query_params.get("search")

        if bank_id and is_system_admin(user):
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
            qs = qs.filter(status=UnitStatus.AVAILABLE, expiry_date__gt=now).filter(CLEARED_TTI_QUERY)

        if expiring_days:
            try:
                days = int(expiring_days)
                threshold = now + timedelta(days=days)
                qs = qs.filter(expiry_date__lte=threshold, expiry_date__gt=now, status=UnitStatus.AVAILABLE)
            except ValueError:
                pass

        return qs

    def perform_create(self, serializer):
        data = serializer.validated_data
        target_bank = data["blood_bank"]
        if not is_system_admin(self.request.user):
            caller_bank = user_bank_id(self.request.user)
            if not caller_bank or str(target_bank.id) != str(caller_bank):
                raise PermissionDenied("You may only register blood units for your own blood bank.")

        requested_status = self.request.data.get("status")
        if requested_status and requested_status != UnitStatus.QUARANTINE:
            raise DRFValidationError(
                {
                    "status": (
                        "New blood units must enter inventory in QUARANTINE status pending "
                        "mandatory TTI screening."
                    )
                }
            )

        storage_unit = data.get("storage_unit")
        if storage_unit and storage_unit.blood_bank_id != target_bank.id:
            raise DRFValidationError(
                {"storage_unit": "Storage unit must belong to the same blood bank."}
            )
        donation_record = data["donation_record"]
        if donation_record.blood_bank_id != target_bank.id:
            raise DRFValidationError(
                {"donation_record": "Donation record does not belong to the specified blood bank."}
            )

        serializer.instance = InventoryService.create_blood_unit(
            unit_barcode=data["unit_barcode"],
            donation_record=data["donation_record"],
            blood_bank=target_bank,
            component_type=data["component_type"],
            blood_group=data["blood_group"],
            volume_ml=data["volume_ml"],
            storage_unit=storage_unit,
            collection_date=data.get("collection_date"),
            expiry_date=data.get("expiry_date"),
            performed_by=self.request.user,
        )

    def perform_update(self, serializer):
        if "status" in self.request.data and self.request.data.get("status") != serializer.instance.status:
            raise DRFValidationError(
                {"status": "Direct status modification is forbidden. Use the /transition/ endpoint."}
            )
        if "blood_bank" in self.request.data and str(self.request.data.get("blood_bank")) != str(serializer.instance.blood_bank_id):
            raise DRFValidationError(
                {"blood_bank": "Direct blood bank reassignment is forbidden. Use the inter-bank transfer workflow."}
            )
        new_storage = serializer.validated_data.get("storage_unit", serializer.instance.storage_unit)
        if new_storage and new_storage.blood_bank_id != serializer.instance.blood_bank_id:
            raise PermissionDenied("Storage unit must belong to the blood unit's owning blood bank.")
        for immutable_field in ("donation_record", "blood_group", "component_type"):
            if immutable_field in serializer.validated_data and serializer.validated_data[immutable_field] != getattr(serializer.instance, immutable_field):
                raise DRFValidationError(
                    {immutable_field: f"Direct modification of '{immutable_field}' is forbidden."}
                )
        serializer.save()

    def perform_destroy(self, instance):
        if not is_system_admin(self.request.user):
            raise PermissionDenied("Physical blood unit records cannot be deleted by bank staff. Use discard workflow.")
        instance.delete()

    @action(detail=True, methods=["post"])
    def transition(self, request, pk=None):
        """Transitions unit status inside an atomic transaction enforcing state-machine rules."""
        unit = self.get_object()
        new_status = request.data.get("status")
        reason = request.data.get("reason", "")
        if not new_status or new_status not in UnitStatus.values:
            return Response(
                {"error": f"Invalid or missing status. Valid choices are: {UnitStatus.values}"},
                status=status.HTTP_400_BAD_REQUEST
            )
        try:
            updated_unit = InventoryService.transition_status(
                unit=unit,
                new_status=new_status,
                performed_by=request.user,
                reason=reason
            )
        except DjangoValidationError as exc:
            return Response({"error": "; ".join(exc.messages)}, status=status.HTTP_400_BAD_REQUEST)
        return Response(self.get_serializer(updated_unit).data)

    @action(detail=True, methods=["post"])
    def discard(self, request, pk=None):
        """Manually discards a non-terminal blood unit, writing DiscardLog and InventoryAuditLog."""
        unit = self.get_object()
        reason = (request.data.get("reason") or "").strip()
        disposal_method = (request.data.get("disposal_method") or "BIOHAZARD_INCINERATION").strip()
        if not reason:
            return Response({"error": "A discard reason is required."}, status=status.HTTP_400_BAD_REQUEST)
        try:
            discard_log = InventoryService.discard_unit(
                unit=unit,
                discarded_by=request.user,
                reason=reason,
                disposal_method=disposal_method,
            )
        except DjangoValidationError as exc:
            return Response({"error": "; ".join(exc.messages)}, status=status.HTTP_400_BAD_REQUEST)
        return Response(DiscardLogSerializer(discard_log).data, status=status.HTTP_201_CREATED)

    @action(detail=False, methods=["post"], permission_classes=[IsBankAdmin])
    def sweep_expired(self, request):
        """Scans and marks all expired units across the caller's blood bank (or specified bank for System Admin)."""
        raw_bank_id = request.data.get("blood_bank")
        if raw_bank_id:
            try:
                uuid.UUID(str(raw_bank_id))
            except (ValueError, TypeError):
                return Response({"error": "Invalid blood_bank UUID."}, status=status.HTTP_400_BAD_REQUEST)

        if is_system_admin(request.user):
            target_bank_id = raw_bank_id
        else:
            caller_bank = user_bank_id(request.user)
            if not caller_bank:
                raise PermissionDenied("Your account is not affiliated with a blood bank.")
            if raw_bank_id and str(raw_bank_id) != str(caller_bank):
                raise PermissionDenied("You may only sweep expired units for your own blood bank.")
            target_bank_id = caller_bank

        count = InventoryService.sweep_expired_units(blood_bank=target_bank_id)
        return Response(
            {
                "message": f"Sweep completed. {count} units transitioned to EXPIRED.",
                "expired_units_swept": count,
            },
            status=status.HTTP_200_OK,
        )


class BloodInventoryViewSet(viewsets.ReadOnlyModelViewSet):
    """
    Real-time aggregated inventory levels per blood bank, group, and component.
    Restricted to clinical personnel; bank staff are scoped to their own bank.
    """
    queryset = BloodInventory.objects.all().select_related("blood_bank", "component_type")
    serializer_class = BloodInventorySerializer
    permission_classes = [IsClinicalStaff]

    def get_queryset(self):
        qs = super().get_queryset()
        user = self.request.user
        if not is_system_admin(user) and not is_hospital_staff(user):
            caller_bank = user_bank_id(user)
            if not caller_bank:
                return qs.none()
            qs = qs.filter(blood_bank_id=caller_bank)

        bank_id = self.request.query_params.get("blood_bank")
        blood_group = self.request.query_params.get("blood_group")
        component = self.request.query_params.get("component_type")

        if bank_id and (is_system_admin(user) or is_hospital_staff(user)):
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

    def get_queryset(self):
        qs = super().get_queryset()
        user = self.request.user
        if is_system_admin(user):
            return qs
        caller_bank = user_bank_id(user)
        if not caller_bank:
            return qs.none()
        return qs.filter(blood_unit__blood_bank_id=caller_bank)

    def create(self, request, *args, **kwargs):
        unit_id = request.data.get("blood_unit")
        if not unit_id:
            return Response({"error": "blood_unit is required."}, status=status.HTTP_400_BAD_REQUEST)
        try:
            uuid.UUID(str(unit_id))
        except (ValueError, TypeError):
            return Response({"error": "Invalid blood_unit UUID format."}, status=status.HTTP_400_BAD_REQUEST)

        try:
            unit = BloodUnit.objects.get(id=unit_id)
        except BloodUnit.DoesNotExist:
            return Response({"error": "Blood unit not found"}, status=status.HTTP_404_NOT_FOUND)

        if not is_system_admin(request.user):
            caller_bank = user_bank_id(request.user)
            if not caller_bank or str(unit.blood_bank_id) != str(caller_bank):
                raise PermissionDenied("You may only record TTI screening results for your own blood bank's units.")

        try:
            record = InventoryService.record_tti_panel(
                unit=unit,
                tested_by=request.user,
                hiv=request.data.get("hiv_test"),
                hbsag=request.data.get("hbsag_test"),
                hcv=request.data.get("hcv_test"),
                syphilis=request.data.get("syphilis_test"),
                malaria=request.data.get("malaria_test")
            )
        except DjangoValidationError as exc:
            return Response({"error": "; ".join(exc.messages)}, status=status.HTTP_400_BAD_REQUEST)
        return Response(self.get_serializer(record).data, status=status.HTTP_201_CREATED)

    def perform_update(self, serializer):
        raise PermissionDenied("Certified TTI records are immutable. Submit a new panel via POST if retesting.")

    def perform_destroy(self, instance):
        if not is_system_admin(self.request.user):
            raise PermissionDenied("Only System Administrators may remove TTI audit records.")
        instance.delete()


class InventoryAuditLogViewSet(viewsets.ReadOnlyModelViewSet):
    """
    Tamper-evident audit log for all unit inventory state transitions.
    """
    queryset = InventoryAuditLog.objects.all().select_related("blood_unit", "performed_by")
    serializer_class = InventoryAuditLogSerializer
    permission_classes = [IsBankStaff]

    def get_queryset(self):
        qs = super().get_queryset()
        user = self.request.user
        if not is_system_admin(user):
            caller_bank = user_bank_id(user)
            if not caller_bank:
                return qs.none()
            qs = qs.filter(blood_unit__blood_bank_id=caller_bank)
        unit_id = self.request.query_params.get("blood_unit")
        if unit_id:
            qs = qs.filter(blood_unit_id=unit_id)
        return qs


class DiscardLogViewSet(viewsets.ReadOnlyModelViewSet):
    queryset = DiscardLog.objects.all().select_related("blood_unit", "discarded_by")
    serializer_class = DiscardLogSerializer
    permission_classes = [IsBankStaff]

    def get_queryset(self):
        qs = super().get_queryset()
        user = self.request.user
        if is_system_admin(user):
            return qs
        caller_bank = user_bank_id(user)
        if not caller_bank:
            return qs.none()
        return qs.filter(blood_unit__blood_bank_id=caller_bank)
