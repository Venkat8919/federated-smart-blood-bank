"""
ViewSets and API Views for Analytics Dashboards, SHAP Explainable AI,
Demand Forecasting, Federated Learning Status, and Automated Inventory Monitoring.
"""

import os
import uuid
from django.http import FileResponse, Http404
from rest_framework import viewsets, status
from rest_framework.exceptions import PermissionDenied
from rest_framework.views import APIView
from rest_framework.response import Response

from analytics.models import (
    DemandForecastRecord,
    DSSRecommendationRecord,
    FederatedExperimentRun,
    ForecastEvaluationMetric,
    InventoryAuditSummary,
    MLModelVersion,
    SHAPExplanationLog,
    TransferMetric,
)
from analytics.serializers import (
    DemandForecastRecordSerializer,
    DSSRecommendationRecordSerializer,
    FederatedExperimentRunSerializer,
    ForecastEvaluationMetricSerializer,
    InventoryAuditSummarySerializer,
    MLModelVersionSerializer,
    SHAPExplanationLogSerializer,
    TransferMetricSerializer,
)
from analytics.fl_services import (
    FederatedEvaluationService,
    FederatedModelLifecycleService,
)
from analytics.services import (
    AnalyticsService,
    ExplainabilityService,
    DemandPredictionService,
    FederatedLearningStatusService
)
from analytics.reports import REPORT_CATALOG, build_report, render_csv_response
from common.permissions import (
    IsBankStaff,
    IsClinicalStaff,
    IsSystemAdmin,
    is_hospital_staff,
    is_system_admin,
    user_bank_id,
    user_hospital_id,
)
from inventory.monitoring import InventoryMonitoringService
from hospitals.models import BloodBank


def _parse_int(value, default: int, field_name: str, min_val: int = None, max_val: int = None) -> int:
    if value is None or value == "":
        return default
    try:
        parsed = int(value)
    except (TypeError, ValueError):
        raise ValueError(f"Invalid integer value for '{field_name}'.")
    if min_val is not None and parsed < min_val:
        raise ValueError(f"'{field_name}' must be >= {min_val}.")
    if max_val is not None and parsed > max_val:
        raise ValueError(f"'{field_name}' must be <= {max_val}.")
    return parsed


def _resolve_scoped_bank(request, raw_bank_id):
    """
    Enforces bank-level isolation on analytics queries and monitoring triggers.
    Returns (blood_bank_obj_or_None, error_response_or_None).
    """
    user = request.user
    if raw_bank_id:
        try:
            uuid.UUID(str(raw_bank_id))
        except (ValueError, TypeError):
            return None, Response(
                {"error": "Invalid blood_bank UUID format."},
                status=status.HTTP_400_BAD_REQUEST,
            )

    if is_system_admin(user):
        if not raw_bank_id:
            return None, None
        bank = BloodBank.objects.filter(id=raw_bank_id).first()
        if not bank:
            return None, Response(
                {"error": "Blood bank not found."},
                status=status.HTTP_404_NOT_FOUND,
            )
        return bank, None

    caller_bank_id = user_bank_id(user)
    if not caller_bank_id:
        raise PermissionDenied("Your account is not affiliated with a blood bank.")

    if raw_bank_id and str(raw_bank_id) != str(caller_bank_id):
        raise PermissionDenied("You may only access analytics for your own blood bank.")

    return BloodBank.objects.filter(id=caller_bank_id).first(), None


class InventoryAuditSummaryViewSet(viewsets.ReadOnlyModelViewSet):
    queryset = InventoryAuditSummary.objects.all().select_related("blood_bank")
    serializer_class = InventoryAuditSummarySerializer
    permission_classes = [IsBankStaff]

    def get_queryset(self):
        qs = super().get_queryset()
        user = self.request.user
        if is_system_admin(user):
            return qs
        caller_bank_id = user_bank_id(user)
        if not caller_bank_id:
            return qs.none()
        return qs.filter(blood_bank_id=caller_bank_id)


class TransferMetricViewSet(viewsets.ReadOnlyModelViewSet):
    queryset = TransferMetric.objects.all()
    serializer_class = TransferMetricSerializer
    permission_classes = [IsBankStaff]


class MLModelVersionViewSet(viewsets.ReadOnlyModelViewSet):
    queryset = MLModelVersion.objects.all()
    serializer_class = MLModelVersionSerializer
    permission_classes = [IsBankStaff]


class ForecastEvaluationMetricViewSet(viewsets.ReadOnlyModelViewSet):
    queryset = ForecastEvaluationMetric.objects.all().select_related("model_version")
    serializer_class = ForecastEvaluationMetricSerializer
    permission_classes = [IsBankStaff]


class DemandForecastRecordViewSet(viewsets.ReadOnlyModelViewSet):
    queryset = DemandForecastRecord.objects.all().select_related("blood_bank", "model_version")
    serializer_class = DemandForecastRecordSerializer
    permission_classes = [IsBankStaff]

    def get_queryset(self):
        qs = super().get_queryset()
        user = self.request.user
        if is_system_admin(user):
            return qs
        caller_bank_id = user_bank_id(user)
        if not caller_bank_id:
            return qs.none()
        return qs.filter(blood_bank_id=caller_bank_id)


class FederatedExperimentRunViewSet(viewsets.ReadOnlyModelViewSet):
    queryset = FederatedExperimentRun.objects.all().prefetch_related("rounds__client_records")
    serializer_class = FederatedExperimentRunSerializer
    permission_classes = [IsBankStaff]


class SHAPExplanationLogViewSet(viewsets.ReadOnlyModelViewSet):
    queryset = SHAPExplanationLog.objects.all().select_related("model_version", "created_by")
    serializer_class = SHAPExplanationLogSerializer
    permission_classes = [IsBankStaff]

    def get_queryset(self):
        from django.db.models import Q
        qs = super().get_queryset()
        user = self.request.user
        if is_system_admin(user):
            return qs
        caller_bank_id = user_bank_id(user)
        if not caller_bank_id:
            return qs.none()
        return qs.filter(
            Q(blood_bank_ref=str(caller_bank_id))
            | Q(created_by__blood_bank_id=caller_bank_id)
        )


class DSSRecommendationRecordViewSet(viewsets.ReadOnlyModelViewSet):
    queryset = DSSRecommendationRecord.objects.all().select_related(
        "requesting_bank", "supplying_bank", "model_version"
    )
    serializer_class = DSSRecommendationRecordSerializer
    permission_classes = [IsBankStaff]

    def get_queryset(self):
        qs = super().get_queryset()
        user = self.request.user
        if is_system_admin(user):
            return qs
        caller_bank_id = user_bank_id(user)
        if not caller_bank_id:
            return qs.none()
        return qs.filter(requesting_bank_id=caller_bank_id)


class AnalyticsOverviewView(APIView):
    permission_classes = [IsBankStaff]

    def get(self, request):
        bank_id = request.query_params.get("blood_bank")
        blood_bank, err = _resolve_scoped_bank(request, bank_id)
        if err:
            return err
        overview = AnalyticsService.get_dashboard_overview(blood_bank=blood_bank)
        return Response(overview)


class GlobalExplainabilityView(APIView):
    """
    Returns global feature importance, mean absolute SHAP/IG values, and baseline demand.
    """
    permission_classes = [IsBankStaff]

    def get(self, request):
        model_type = str(request.query_params.get("model_type", "xgboost")).lower().strip()
        if model_type not in ("xgboost", "xgb", "fedavg_lstm", "lstm", "gru"):
            return Response(
                {"error": "Invalid model_type. Choose 'xgboost', 'fedavg_lstm', 'lstm', or 'gru'."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        try:
            horizon_day = _parse_int(request.query_params.get("horizon_day"), 1, "horizon_day", 1, 7)
            data = ExplainabilityService.get_global_importance(
                horizon_day=horizon_day,
                model_type=model_type,
            )
        except ValueError as exc:
            return Response({"error": str(exc)}, status=status.HTTP_400_BAD_REQUEST)
        return Response(data)


class IndividualExplainabilityView(APIView):
    """
    Explains an individual blood demand prediction using exact Shapley attributions,
    waterfall breakdown, and clinical natural language narratives.
    """
    permission_classes = [IsBankStaff]

    def _process_explanation(self, params: dict, user=None) -> Response:
        blood_bank_id = params.get("blood_bank_id", "BB-METRO-01")
        if user is not None and not is_system_admin(user):
            try:
                parsed_bank_uuid = uuid.UUID(str(blood_bank_id))
            except (TypeError, ValueError):
                parsed_bank_uuid = None
            if parsed_bank_uuid is not None:
                caller_bank_id = user_bank_id(user)
                if not caller_bank_id or str(parsed_bank_uuid) != str(caller_bank_id):
                    return Response(
                        {"error": "You may only request explanations for your own blood bank."},
                        status=status.HTTP_403_FORBIDDEN,
                    )
        blood_group = params.get("blood_group", "O+").replace(" ", "+")
        blood_component = params.get("blood_component", "PRBC")
        model_type = str(params.get("model_type", "xgboost")).lower().strip()
        if model_type not in ("xgboost", "xgb", "fedavg_lstm", "lstm", "gru"):
            return Response(
                {"error": "Invalid model_type. Choose 'xgboost', 'fedavg_lstm', 'lstm', or 'gru'."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        ig_quadrature = str(params.get("ig_quadrature", "gauss_legendre")).lower().strip()
        if ig_quadrature not in ("gauss_legendre", "trapezoid", "midpoint", "riemann_right"):
            return Response(
                {"error": "Invalid ig_quadrature. Choose 'gauss_legendre', 'trapezoid', 'midpoint', or 'riemann_right'."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        try:
            horizon_day = _parse_int(params.get("horizon_day"), 1, "horizon_day", 1, 7)
            ig_steps = _parse_int(params.get("ig_steps"), 256, "ig_steps", 16, 1024)
            elective_surgeries = params.get("elective_surgeries")
            if elective_surgeries is not None and elective_surgeries != "":
                elective_surgeries = _parse_int(elective_surgeries, 0, "elective_surgeries", 0, 500)
            else:
                elective_surgeries = None
        except ValueError as exc:
            return Response({"error": str(exc)}, status=status.HTTP_400_BAD_REQUEST)

        # Scenario triggers
        surge_active = str(params.get("surge_active", "false")).lower() in ["true", "1", "yes"]
        dengue_surge = str(params.get("dengue_surge", "false")).lower() in ["true", "1", "yes"]

        try:
            explanation = ExplainabilityService.explain_prediction(
                blood_bank_id=blood_bank_id,
                blood_group=blood_group,
                blood_component=blood_component,
                horizon_day=horizon_day,
                surge_active=surge_active,
                dengue_surge=dengue_surge,
                elective_surgeries=elective_surgeries,
                model_type=model_type,
                ig_steps=ig_steps,
                ig_quadrature=ig_quadrature,
                user=user,
            )
        except ValueError as exc:
            return Response({"error": str(exc)}, status=status.HTTP_400_BAD_REQUEST)
        return Response(explanation)

    def get(self, request):
        return self._process_explanation(request.query_params, user=request.user)

    def post(self, request):
        return self._process_explanation(request.data, user=request.user)


class ExplainabilityPlotView(APIView):
    """
    Serves high-resolution SHAP summary plots (beeswarm, bar, waterfall).
    """
    permission_classes = [IsBankStaff]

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
    permission_classes = [IsBankStaff]

    def get(self, request):
        bank_id = request.query_params.get("blood_bank")
        blood_bank, err = _resolve_scoped_bank(request, bank_id)
        if err:
            return err
        try:
            horizon = _parse_int(request.query_params.get("horizon_days"), 7, "horizon_days", 1, 30)
            model_type = str(request.query_params.get("model_type", "fedavg_lstm")).lower().strip()
            scoped_id = str(blood_bank.id) if blood_bank else None
            data = DemandPredictionService.get_predictions(
                blood_bank_id=scoped_id,
                horizon_days=horizon,
                model_type=model_type,
                persist=True,
                user=request.user,
            )
        except ValueError as exc:
            return Response({"error": str(exc)}, status=status.HTTP_400_BAD_REQUEST)
        return Response(data)


class FederatedLearningStatusView(APIView):
    """
    Returns Flower federated learning grid status, round convergence loss curves,
    and connected client node metrics.
    """
    permission_classes = [IsBankStaff]

    def get(self, request):
        data = FederatedLearningStatusService.get_federated_status()
        return Response(data)


class FederatedModelLifecycleView(APIView):
    """
    Task 3: Returns checkpoint registry, PostgreSQL model versions, and persisted
    federated experiment history for version comparison and rollback selection.
    """
    permission_classes = [IsBankStaff]

    def get(self, request):
        return Response(FederatedModelLifecycleService.get_lifecycle_overview())


class FederatedModelRollbackView(APIView):
    """
    Task 3: Admin-only rollback to a verified archived/versioned federated checkpoint.
    """
    permission_classes = [IsSystemAdmin]

    def post(self, request):
        target = request.data.get("target") or request.data.get("version") or request.data.get("sha256")
        model_type = str(request.data.get("model_type") or "lstm").lower()
        if not target:
            return Response({"error": "Missing 'target' checkpoint filename or SHA-256 prefix."}, status=status.HTTP_400_BAD_REQUEST)
        try:
            res = FederatedModelLifecycleService.rollback_to_checkpoint(str(target), model_type=model_type)
            return Response(res)
        except FileNotFoundError as exc:
            return Response({"error": str(exc)}, status=status.HTTP_404_NOT_FOUND)
        except ValueError as exc:
            return Response({"error": str(exc)}, status=status.HTTP_400_BAD_REQUEST)


class FederatedEvaluationView(APIView):
    """
    Task 4: Returns held-out global vs local vs centralized benchmarks, per-blood-group
    FedAvg evaluation metrics, and plain-language metric explanations.
    """
    permission_classes = [IsBankStaff]

    def get(self, request):
        include_pg = str(request.query_params.get("per_group", "true")).lower() != "false"
        return Response(FederatedEvaluationService.get_evaluation_summary(include_per_group=include_pg))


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
        blood_bank, err = _resolve_scoped_bank(request, bank_id)
        if err:
            return err

        results = InventoryMonitoringService.run_full_monitoring_cycle(blood_bank=blood_bank)
        return Response(results)


class InventoryMonitorStatusView(APIView):
    """
    Returns real-time inventory health overview including active alerts,
    expirations, and transfer recommendations.
    """
    permission_classes = [IsBankStaff]

    def get(self, request):
        bank_id = request.query_params.get("blood_bank")
        blood_bank, err = _resolve_scoped_bank(request, bank_id)
        if err:
            return err

        summary = InventoryMonitoringService.get_monitoring_dashboard_summary(blood_bank=blood_bank)
        return Response(summary)


class OperationalReportView(APIView):
    """
    RBAC- and tenant-scoped operational reports supporting JSON preview and RFC-4180 CSV export.
    GET /api/v1/analytics/reports/<report_type>/?export=csv
    """
    permission_classes = [IsClinicalStaff]

    def get(self, request, report_type="inventory"):
        if report_type not in REPORT_CATALOG:
            return Response(
                {"error": f"Unknown report '{report_type}'.", "available_reports": list(REPORT_CATALOG.keys())},
                status=status.HTTP_400_BAD_REQUEST,
            )

        user = request.user
        is_sysadmin = is_system_admin(user)
        hosp_id = user_hospital_id(user) if is_hospital_staff(user) and not is_sysadmin else None

        # Only requisitions report is accessible to hospital staff
        if hosp_id and report_type != "requisitions":
            raise PermissionDenied("Hospital staff may only access the requisitions report.")

        blood_bank = None
        if not hosp_id:
            raw_bank_id = request.query_params.get("blood_bank")
            blood_bank, err = _resolve_scoped_bank(request, raw_bank_id)
            if err:
                return err

        title, columns, rows = build_report(
            report_type=report_type,
            user=user,
            blood_bank=blood_bank,
            hospital_id=hosp_id,
            is_sysadmin=is_sysadmin,
        )

        if request.query_params.get("export", "").lower() == "csv":
            return render_csv_response(report_type, columns, rows)

        return Response({
            "report_type": report_type,
            "title": title,
            "available_reports": [
                {"key": k, "title": v}
                for k, v in REPORT_CATALOG.items()
                if (not hosp_id or k == "requisitions")
            ],
            "columns": columns,
            "row_count": len(rows),
            "rows": rows,
            "scoped_blood_bank": blood_bank.name if blood_bank else ("Hospital Scoped" if hosp_id else "All Banks (System Admin)"),
        })
