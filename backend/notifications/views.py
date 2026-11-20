"""
ViewSets for System Alerts.
"""

from rest_framework import viewsets, permissions
from rest_framework.decorators import action
from rest_framework.response import Response
from notifications.models import SystemAlert
from notifications.serializers import SystemAlertSerializer
from notifications.services import NotificationService
from common.permissions import IsBankStaff


class SystemAlertViewSet(viewsets.ModelViewSet):
    queryset = SystemAlert.objects.all().select_related("blood_bank")
    serializer_class = SystemAlertSerializer
    permission_classes = [permissions.IsAuthenticated]

    def get_queryset(self):
        qs = super().get_queryset()
        bank_id = self.request.query_params.get("blood_bank")
        unresolved = self.request.query_params.get("unresolved")
        if bank_id:
            qs = qs.filter(blood_bank_id=bank_id)
        if unresolved and unresolved.lower() in ["true", "1"]:
            qs = qs.filter(is_resolved=False)
        return qs

    @action(detail=True, methods=["post"], permission_classes=[IsBankStaff])
    def resolve(self, request, pk=None):
        alert = self.get_object()
        resolved = NotificationService.resolve_alert(alert)
        return Response(self.get_serializer(resolved).data)
