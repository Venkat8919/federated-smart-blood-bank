"""
ViewSets for Blood Requisitions and Item Allocations.
Enforces strict RBAC (no Donor reads/writes) and hospital/blood-bank tenant isolation.
"""

import uuid
from django.core.exceptions import ValidationError
from rest_framework import viewsets, permissions, status
from rest_framework.decorators import action
from rest_framework.exceptions import PermissionDenied, ValidationError as DRFValidationError
from rest_framework.response import Response
from blood_requests.models import (
    BloodRequisition,
    RequisitionItem,
    FulfillmentLog,
    RequisitionAuditEvent,
)
from blood_requests.serializers import (
    BloodRequisitionSerializer,
    RequisitionItemSerializer,
    FulfillmentLogSerializer,
    RequisitionAuditEventSerializer,
)
from blood_requests.services import RequisitionService
from inventory.models import BloodUnit
from notifications.models import NotificationCategory
from notifications.services import NotificationService
from common.models import AlertSeverity
from common.permissions import (
    IsBankStaff,
    is_clinical_staff,
    is_hospital_staff,
    is_system_admin,
    user_bank_id,
    user_hospital_id,
)


class CanManageRequisitions(permissions.BasePermission):
    """
    Enforces that only verified clinical personnel (Hospital Staff, Blood Bank Staff,
    Bank Admins, System Admins) can view, create, or update hospital blood requisitions.
    Donors are denied on both safe and unsafe methods.
    """
    def has_permission(self, request, view):
        return is_clinical_staff(request.user)


class BloodRequisitionViewSet(viewsets.ModelViewSet):
    queryset = BloodRequisition.objects.all().prefetch_related(
        "items__component_type",
        "items__fulfillments__blood_unit",
        "items__fulfillments__allocated_by",
        "audit_events__actor",
    ).select_related(
        "hospital", "target_blood_bank", "requested_by", "approved_by"
    )
    serializer_class = BloodRequisitionSerializer
    permission_classes = [CanManageRequisitions]

    def get_queryset(self):
        qs = super().get_queryset()
        user = self.request.user
        if is_system_admin(user):
            return qs
        if is_hospital_staff(user):
            hosp_id = user_hospital_id(user)
            return qs.filter(hospital_id=hosp_id) if hosp_id else qs.none()
        bank_id = user_bank_id(user)
        return qs.filter(target_blood_bank_id=bank_id) if bank_id else qs.none()

    def perform_create(self, serializer):
        user = self.request.user
        data = serializer.validated_data
        if not is_system_admin(user):
            if is_hospital_staff(user):
                hosp_id = user_hospital_id(user)
                if not hosp_id or str(data["hospital"].id) != str(hosp_id):
                    raise PermissionDenied("You may only submit requisitions for your own hospital.")
            else:
                bank_id = user_bank_id(user)
                if not bank_id or str(data["target_blood_bank"].id) != str(bank_id):
                    raise PermissionDenied("You may only create requisitions targeting your own blood bank.")
        req = serializer.save(requested_by=user)
        RequisitionAuditEvent.objects.create(
            requisition=req,
            actor=user,
            from_status="",
            to_status=req.status,
            action="CREATE",
            note=f"Requisition created by {user.username}.",
        )
        NotificationService.notify_bank_staff(
            blood_bank=req.target_blood_bank,
            title=f"New Blood Requisition: {req.requisition_number}",
            message=f"{req.hospital.name} submitted requisition {req.requisition_number} [{req.get_urgency_display()}].",
            category=NotificationCategory.REQUISITION,
            severity=AlertSeverity.CRITICAL if req.urgency == "EMERGENCY_CODE_RED" else AlertSeverity.WARNING,
            related_object_type="BloodRequisition",
            related_object_id=req.id,
        )

    def perform_update(self, serializer):
        from common.models import RequisitionStatus
        if serializer.instance.status in (
            RequisitionStatus.COMPLETED,
            RequisitionStatus.CANCELLED,
            RequisitionStatus.REJECTED,
        ):
            raise PermissionDenied("Completed, cancelled, or rejected requisitions cannot be modified.")
        user = self.request.user
        if not is_system_admin(user):
            if "hospital" in serializer.validated_data and serializer.validated_data["hospital"].id != serializer.instance.hospital_id:
                raise DRFValidationError({"hospital": "Cannot reassign requisition hospital."})
            if (
                "target_blood_bank" in serializer.validated_data
                and serializer.validated_data["target_blood_bank"].id != serializer.instance.target_blood_bank_id
            ):
                raise DRFValidationError({"target_blood_bank": "Cannot reassign requisition target blood bank."})
        serializer.save()

    def perform_destroy(self, instance):
        if instance.items.filter(units_allocated__gt=0).exists():
            raise PermissionDenied("Cannot delete a requisition with allocated blood units. Cancel it first.")
        if not is_system_admin(self.request.user):
            raise PermissionDenied("Requisitions are clinical audit records and cannot be deleted. Use /cancel/.")
        instance.delete()

    @action(detail=True, methods=["post"], permission_classes=[IsBankStaff])
    def approve(self, request, pk=None):
        req = self.get_object()
        try:
            updated = RequisitionService.approve_requisition(req, request.user, note=request.data.get("note", ""))
            return Response(self.get_serializer(updated).data)
        except ValidationError as e:
            return Response({"error": "; ".join(e.messages) if hasattr(e, "messages") else str(e)}, status=status.HTTP_400_BAD_REQUEST)

    @action(detail=True, methods=["post"], permission_classes=[IsBankStaff])
    def reject(self, request, pk=None):
        req = self.get_object()
        try:
            updated = RequisitionService.reject_requisition(req, request.user, reason=request.data.get("reason", ""))
            return Response(self.get_serializer(updated).data)
        except ValidationError as e:
            return Response({"error": "; ".join(e.messages) if hasattr(e, "messages") else str(e)}, status=status.HTTP_400_BAD_REQUEST)

    @action(detail=True, methods=["post"], url_path="dispatch", permission_classes=[IsBankStaff])
    def dispatch_requisition(self, request, pk=None):
        req = self.get_object()
        try:
            updated = RequisitionService.dispatch_requisition(req, request.user, note=request.data.get("note", ""))
            return Response(self.get_serializer(updated).data)
        except ValidationError as e:
            return Response({"error": "; ".join(e.messages) if hasattr(e, "messages") else str(e)}, status=status.HTTP_400_BAD_REQUEST)

    @action(detail=True, methods=["post"], permission_classes=[CanManageRequisitions])
    def complete(self, request, pk=None):
        req = self.get_object()
        try:
            updated = RequisitionService.complete_requisition(req, request.user, note=request.data.get("note", ""))
            return Response(self.get_serializer(updated).data)
        except ValidationError as e:
            return Response({"error": "; ".join(e.messages) if hasattr(e, "messages") else str(e)}, status=status.HTTP_400_BAD_REQUEST)

    @action(detail=True, methods=["post"], permission_classes=[CanManageRequisitions])
    def cancel(self, request, pk=None):
        req = self.get_object()
        try:
            updated = RequisitionService.cancel_requisition(req, request.user, reason=request.data.get("reason", ""))
            return Response(self.get_serializer(updated).data)
        except ValidationError as e:
            return Response({"error": "; ".join(e.messages) if hasattr(e, "messages") else str(e)}, status=status.HTTP_400_BAD_REQUEST)

    @action(detail=True, methods=["get"], url_path="audit-events")
    def audit_events(self, request, pk=None):
        req = self.get_object()
        return Response(RequisitionAuditEventSerializer(req.audit_events.all(), many=True).data)

    @action(detail=True, methods=["get"], url_path="shortage-recommendations", permission_classes=[IsBankStaff])
    def shortage_recommendations(self, request, pk=None):
        """
        Hands off any unfilled line items to the DSS inter-bank transfer recommender.
        """
        from blood_transfers.services import TransferService

        req = self.get_object()
        recommendations = []
        for item in req.items.select_related("component_type").all():
            shortfall = max(0, item.units_requested - item.units_allocated)
            if shortfall > 0:
                recs = TransferService.generate_transfer_recommendations(
                    requesting_bank=req.target_blood_bank,
                    blood_group=item.blood_group,
                    component_type=item.component_type,
                    units_requested=shortfall,
                    urgency=req.urgency,
                )
                recommendations.append({
                    "requisition_item_id": str(item.id),
                    "blood_group": item.blood_group,
                    "component_type_id": str(item.component_type_id),
                    "component_name": item.component_type.name,
                    "shortfall_units": shortfall,
                    "dss_candidates": recs,
                })
        return Response({"requisition_number": req.requisition_number, "items": recommendations})


class RequisitionItemViewSet(viewsets.ModelViewSet):
    queryset = RequisitionItem.objects.all().select_related("requisition", "component_type")
    serializer_class = RequisitionItemSerializer
    permission_classes = [CanManageRequisitions]

    def get_queryset(self):
        qs = super().get_queryset()
        user = self.request.user
        if is_system_admin(user):
            return qs
        if is_hospital_staff(user):
            hosp_id = user_hospital_id(user)
            return qs.filter(requisition__hospital_id=hosp_id) if hosp_id else qs.none()
        bank_id = user_bank_id(user)
        return qs.filter(requisition__target_blood_bank_id=bank_id) if bank_id else qs.none()

    def perform_create(self, serializer):
        user = self.request.user
        req = serializer.validated_data["requisition"]
        if not is_system_admin(user):
            if is_hospital_staff(user):
                hosp_id = user_hospital_id(user)
                if not hosp_id or str(req.hospital_id) != str(hosp_id):
                    raise PermissionDenied("You may only add items to your own hospital's requisitions.")
            else:
                bank_id = user_bank_id(user)
                if not bank_id or str(req.target_blood_bank_id) != str(bank_id):
                    raise PermissionDenied("You may only add items to your own blood bank's requisitions.")
        serializer.save()

    def perform_update(self, serializer):
        instance = serializer.instance
        data = serializer.validated_data
        if instance.units_allocated > 0:
            if "units_requested" in data and data["units_requested"] < instance.units_allocated:
                raise DRFValidationError({"units_requested": "Cannot reduce requested units below allocated count."})
            for immutable in ("blood_group", "component_type", "requisition"):
                if immutable in data and data[immutable] != getattr(instance, immutable):
                    raise DRFValidationError({immutable: f"Cannot change '{immutable}' after units are allocated."})
        serializer.save()

    def perform_destroy(self, instance):
        if instance.units_allocated > 0:
            raise PermissionDenied("Cannot delete a requisition item with allocated units.")
        instance.delete()

    @action(detail=True, methods=["post"], permission_classes=[IsBankStaff])
    def allocate_unit(self, request, pk=None):
        item = self.get_object()
        if not is_system_admin(request.user):
            caller_bank = user_bank_id(request.user)
            if not caller_bank or str(item.requisition.target_blood_bank_id) != str(caller_bank):
                raise PermissionDenied("You may only allocate units for requisitions targeting your own blood bank.")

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

        if not is_system_admin(request.user) and str(unit.blood_bank_id) != str(user_bank_id(request.user)):
            raise PermissionDenied("You may only allocate blood units owned by your own blood bank.")

        try:
            log = RequisitionService.allocate_unit_to_item(
                item=item,
                unit=unit,
                allocated_by=request.user
            )
            return Response(FulfillmentLogSerializer(log).data, status=status.HTTP_201_CREATED)
        except ValidationError as e:
            return Response({"error": "; ".join(e.messages) if hasattr(e, "messages") else str(e)}, status=status.HTTP_400_BAD_REQUEST)
