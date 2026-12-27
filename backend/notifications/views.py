"""
ViewSets for System Alerts and Personal User Notifications.
Enforces strict RBAC, blood-bank tenant isolation, and per-user inbox isolation.
"""

from datetime import datetime, timezone
from rest_framework import permissions, viewsets
from rest_framework.decorators import action
from rest_framework.exceptions import PermissionDenied
from rest_framework.response import Response
from notifications.models import SystemAlert, UserNotification
from notifications.serializers import SystemAlertSerializer, UserNotificationSerializer
from notifications.services import NotificationService
from common.permissions import IsBankStaff, is_system_admin, user_bank_id


class SystemAlertViewSet(viewsets.ModelViewSet):
    queryset = SystemAlert.objects.all().select_related("blood_bank")
    serializer_class = SystemAlertSerializer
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
        unresolved = self.request.query_params.get("unresolved")
        if bank_id and is_system_admin(user):
            qs = qs.filter(blood_bank_id=bank_id)
        if unresolved and unresolved.lower() in ["true", "1"]:
            qs = qs.filter(is_resolved=False)
        return qs

    def perform_create(self, serializer):
        target_bank = serializer.validated_data.get("blood_bank")
        if not is_system_admin(self.request.user):
            caller_bank = user_bank_id(self.request.user)
            if not caller_bank or not target_bank or str(target_bank.id) != str(caller_bank):
                raise PermissionDenied("You may only create alerts for your own blood bank.")
        serializer.save()

    def perform_update(self, serializer):
        if not is_system_admin(self.request.user):
            target_bank = serializer.validated_data.get("blood_bank", serializer.instance.blood_bank)
            caller_bank = user_bank_id(self.request.user)
            if not caller_bank or str(target_bank.id) != str(caller_bank):
                raise PermissionDenied("You cannot reassign an alert to another blood bank.")
        serializer.save()

    def perform_destroy(self, instance):
        if not is_system_admin(self.request.user):
            raise PermissionDenied("System alerts are audit records and cannot be deleted by bank staff. Use /resolve/.")
        instance.delete()

    @action(detail=True, methods=["post"], permission_classes=[IsBankStaff])
    def resolve(self, request, pk=None):
        alert = self.get_object()
        resolved = NotificationService.resolve_alert(alert)
        return Response(self.get_serializer(resolved).data)


class UserNotificationViewSet(viewsets.ReadOnlyModelViewSet):
    """
    Personal notification inbox strictly isolated to recipient == request.user.
    """
    queryset = UserNotification.objects.all().select_related("blood_bank")
    serializer_class = UserNotificationSerializer
    permission_classes = [permissions.IsAuthenticated]

    def get_queryset(self):
        qs = super().get_queryset().filter(recipient=self.request.user)
        unread = self.request.query_params.get("unread")
        category = self.request.query_params.get("category")
        if unread and unread.lower() in ("true", "1"):
            qs = qs.filter(is_read=False)
        if category:
            qs = qs.filter(category=category)
        return qs

    @action(detail=False, methods=["get"], url_path="channel-status")
    def channel_status(self, request):
        return Response(NotificationService.get_channel_status())

    @action(detail=False, methods=["get"], url_path="unread-count")
    def unread_count(self, request):
        count = UserNotification.objects.filter(recipient=request.user, is_read=False).count()
        return Response({"unread_count": count})

    @action(detail=True, methods=["post"])
    def read(self, request, pk=None):
        note = self.get_object()
        if not note.is_read:
            note.is_read = True
            note.read_at = datetime.now(timezone.utc)
            note.save(update_fields=["is_read", "read_at", "updated_at"])
        return Response(self.get_serializer(note).data)

    @action(detail=False, methods=["post"], url_path="mark-all-read")
    def mark_all_read(self, request):
        now = datetime.now(timezone.utc)
        updated = UserNotification.objects.filter(recipient=request.user, is_read=False).update(
            is_read=True, read_at=now
        )
        return Response({"marked_read": updated})
