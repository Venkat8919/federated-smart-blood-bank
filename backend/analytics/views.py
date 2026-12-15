"""
ViewSets and API Views for Analytics Dashboards, SHAP Explainable AI,
Demand Forecasting, Federated Learning Status, and Automated Inventory Monitoring.
"""

import os
from django.http import FileResponse, Http404
from rest_framework import viewsets, permissions, status
from rest_framework.views import APIView
from rest_framework.response import Response

from analytics.models import InventoryAuditSummary, TransferMetric
from analytics.serializers import InventoryAuditSummarySerializer, TransferMetricSerializer
from analytics.services import (
    AnalyticsService,
    ExplainabilityService,
    DemandPredictionService,
    FederatedLearningStatusService
)
from inventory.monitoring import InventoryMonitoringService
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
    permission_classes = [permissions.IsAuthenticated]

    def get(self, request):
        horizon_day = int(request.query_params.get("horizon_day", 1))
        data = ExplainabilityService.get_global_importance(horizon_day=horizon_day)
        return Response(data)


class IndividualExplainabilityView(APIView):
    """
    Explains an individual blood demand prediction using exact Shapley attributions,
    waterfall breakdown, and clinical natural language narratives.
    """
    permission_classes = [permissions.IsAuthenticated]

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
    permission_classes = [permissions.IsAuthenticated]

    def get(self, request, plot_type="beeswarm"):
        file_path = ExplainabilityService.get_plot_path(plot_type)
        if not file_path or not os.path.exists(file_path):
            raise Http404(f"SHAP plot '{plot_type}' not found.")
        return FileResponse(open(file_path, "rb"), content_type="image/png")


class DemandPredictionView(APIView):
    """
    Returns multi-step blood demand forecasts, multi-model trajectories,
    and blood group-wise supply vs demand deficit analysis.
    """
    permission_classes = [permissions.IsAuthenticated]

    def get(self, request):
        bank_id = request.query_params.get("blood_bank")
        horizon = int(request.query_params.get("horizon_days", 7))
        data = DemandPredictionService.get_predictions(blood_bank_id=bank_id, horizon_days=horizon)
        return Response(data)


class FederatedLearningStatusView(APIView):
    """
    Returns Flower federated learning grid status, round convergence loss curves,
    and connected client node metrics.
    """
    permission_classes = [permissions.IsAuthenticated]

    def get(self, request):
        data = FederatedLearningStatusService.get_federated_status()
        return Response(data)


from common.permissions import IsBankStaff


class InventoryMonitorRunView(APIView):
    """
    Triggers an automated inventory monitoring sweep:
    - Sweeps expired units
    - Evaluates low stock
    - Generates imminent expiry alerts
    - Runs ML demand prediction and flags predicted shortage alerts
    - Identifies surplus and computes inter-bank transfer recommendations
    """
    permission_classes = [IsBankStaff]

    def post(self, request):
        bank_id = request.data.get("blood_bank")
        blood_bank = None
        if bank_id:
            blood_bank = BloodBank.objects.filter(id=bank_id).first()

        results = InventoryMonitoringService.run_full_monitoring_cycle(blood_bank=blood_bank)
        return Response(results)


class InventoryMonitorStatusView(APIView):
    """
    Returns real-time inventory health overview including active alerts,
    expirations, and transfer recommendations.
    """
    permission_classes = [permissions.IsAuthenticated]

    def get(self, request):
        bank_id = request.query_params.get("blood_bank")
        blood_bank = None
        if bank_id:
            blood_bank = BloodBank.objects.filter(id=bank_id).first()

        summary = InventoryMonitoringService.get_monitoring_dashboard_summary(blood_bank=blood_bank)
        return Response(summary)
