"""
ViewSets and API Views for Analytics Dashboards.
"""

from rest_framework import viewsets, permissions
from rest_framework.views import APIView
from rest_framework.response import Response
from analytics.models import InventoryAuditSummary, TransferMetric
from analytics.serializers import InventoryAuditSummarySerializer, TransferMetricSerializer
from analytics.services import AnalyticsService
from hospitals.models import BloodBank


class InventoryAuditSummaryViewSet(viewsets.ReadOnlyModelViewSet):
    queryset = InventoryAuditSummary.objects.all().select_related("blood_bank")
    serializer_class = InventoryAuditSummarySerializer
    permission_classes = [permissions.IsAuthenticated]


class TransferMetricViewSet(viewsets.ReadOnlyModelViewSet):
    queryset = TransferMetric.objects.all()
    serializer_class = TransferMetricSerializer
    permission_classes = [permissions.IsAuthenticated]


class AnalyticsOverviewView(APIView):
    permission_classes = [permissions.IsAuthenticated]

    def get(self, request):
        bank_id = request.query_params.get("blood_bank")
        blood_bank = None
        if bank_id:
            try:
                blood_bank = BloodBank.objects.get(id=bank_id)
            except BloodBank.DoesNotExist:
                pass
        overview = AnalyticsService.get_dashboard_overview(blood_bank=blood_bank)
        return Response(overview)
