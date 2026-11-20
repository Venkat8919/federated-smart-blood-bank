"""
ViewSets and API Views for Analytics Dashboards and SHAP Explainable AI.
"""

import os
from django.http import FileResponse, Http404
from rest_framework import viewsets, permissions, status
from rest_framework.views import APIView
from rest_framework.response import Response

from analytics.models import InventoryAuditSummary, TransferMetric
from analytics.serializers import InventoryAuditSummarySerializer, TransferMetricSerializer
from analytics.services import AnalyticsService, ExplainabilityService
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


class GlobalExplainabilityView(APIView):
    """
    Returns global feature importance, mean absolute SHAP values, and baseline demand.
    """
    permission_classes = [permissions.AllowAny]

    def get(self, request):
        horizon_day = int(request.query_params.get("horizon_day", 1))
        data = ExplainabilityService.get_global_importance(horizon_day=horizon_day)
        return Response(data)


class IndividualExplainabilityView(APIView):
    """
    Explains an individual blood demand prediction using exact Shapley attributions,
    waterfall breakdown, and clinical natural language narratives.
    """
    permission_classes = [permissions.AllowAny]

    def _process_explanation(self, params: dict) -> Response:
        blood_bank_id = params.get("blood_bank_id", "BB-METRO-01")
        blood_group = params.get("blood_group", "O+").replace(" ", "+")
        blood_component = params.get("blood_component", "PRBC")
        horizon_day = int(params.get("horizon_day", 1))

        # Scenario triggers
        surge_active = str(params.get("surge_active", "false")).lower() in ["true", "1", "yes"]
        dengue_surge = str(params.get("dengue_surge", "false")).lower() in ["true", "1", "yes"]
        elective_surgeries = params.get("elective_surgeries")
        if elective_surgeries is not None:
            elective_surgeries = int(elective_surgeries)

        explanation = ExplainabilityService.explain_prediction(
            blood_bank_id=blood_bank_id,
            blood_group=blood_group,
            blood_component=blood_component,
            horizon_day=horizon_day,
            surge_active=surge_active,
            dengue_surge=dengue_surge,
            elective_surgeries=elective_surgeries
        )
        return Response(explanation)

    def get(self, request):
        return self._process_explanation(request.query_params)

    def post(self, request):
        return self._process_explanation(request.data)


class ExplainabilityPlotView(APIView):
    """
    Serves high-resolution SHAP summary plots (beeswarm, bar, waterfall).
    """
    permission_classes = [permissions.AllowAny]

    def get(self, request, plot_type="beeswarm"):
        file_path = ExplainabilityService.get_plot_path(plot_type)
        if not file_path or not os.path.exists(file_path):
            raise Http404(f"SHAP plot '{plot_type}' not found.")
        return FileResponse(open(file_path, "rb"), content_type="image/png")
