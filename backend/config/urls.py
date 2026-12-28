"""
Central URL routing configuration for Federated Smart Blood Bank.
"""

import logging
from datetime import datetime, timezone
from django.contrib import admin
from django.urls import path, include
from django.http import JsonResponse
from django.db import connection
from django.conf import settings
from rest_framework.routers import DefaultRouter
from rest_framework_simplejwt.views import (
    TokenObtainPairView,
    TokenRefreshView,
)

# Domain ViewSet & Auth View imports
from users.views import (
    UserViewSet, UserRoleAuditViewSet,
    RegisterView, LoginView, LogoutView, ProfileView, DevAccountsStatusView,
    PasswordChangeView, PasswordResetRequestView, PasswordResetConfirmView
)
from hospitals.views import BloodBankViewSet, HospitalViewSet, StorageUnitViewSet
from donors.views import DonorViewSet, HealthScreeningViewSet, DonationAppointmentViewSet
from donations.views import DonationCampViewSet, DonationRecordViewSet
from inventory.views import (
    BloodTypeViewSet, BloodComponentTypeViewSet, BloodUnitViewSet,
    BloodInventoryViewSet, InfectiousTestRecordViewSet,
    InventoryAuditLogViewSet, DiscardLogViewSet
)
from blood_requests.views import BloodRequisitionViewSet, RequisitionItemViewSet
from blood_transfers.views import (
    SurplusListingViewSet, TransferRequestViewSet, TransferDispatchViewSet,
    ShortageReportViewSet, BloodBankLocationViewSet
)
from notifications.views import SystemAlertViewSet, UserNotificationViewSet
from analytics.fl_network_views import (
    FederatedBankActionView,
    FederatedBankIdentityListView,
    FederatedBankRegisterView,
)
from analytics.fl_advanced_views import (
    FederatedHeterogeneityView,
    FederatedPartitionGenerateView,
    PersonalizedModelsView,
    PersonalizedModelTrainView,
)
from analytics.fl_views import (
    FederatedExperimentCompareView,
    FederatedExperimentConfigViewSet,
    FederatedExperimentLiveView,
    FederatedExperimentLogsView,
    FederatedExperimentResumeView,
    FederatedExperimentStartView,
    FederatedExperimentStopView,
    FederatedModelActivateView,
)
from analytics.views import (
    InventoryAuditSummaryViewSet, TransferMetricViewSet, AnalyticsOverviewView,
    GlobalExplainabilityView, IndividualExplainabilityView, ExplainabilityPlotView,
    DemandPredictionView, FederatedLearningStatusView,
    FederatedModelLifecycleView, FederatedModelRollbackView, FederatedEvaluationView,
    InventoryMonitorRunView, InventoryMonitorStatusView,
    MLModelVersionViewSet, ForecastEvaluationMetricViewSet,
    DemandForecastRecordViewSet, FederatedExperimentRunViewSet,
    SHAPExplanationLogViewSet, DSSRecommendationRecordViewSet,
    OperationalReportView,
)

# API Router Registration
router = DefaultRouter()
router.register(r"users", UserViewSet, basename="users")
router.register(r"user-role-audits", UserRoleAuditViewSet, basename="user-role-audits")
router.register(r"blood-banks", BloodBankViewSet, basename="blood-banks")
router.register(r"bank-locations", BloodBankLocationViewSet, basename="bank-locations")
router.register(r"hospitals", HospitalViewSet, basename="hospitals")
router.register(r"storage-units", StorageUnitViewSet, basename="storage-units")
router.register(r"donors", DonorViewSet, basename="donors")
router.register(r"screenings", HealthScreeningViewSet, basename="screenings")
router.register(r"appointments", DonationAppointmentViewSet, basename="appointments")
router.register(r"camps", DonationCampViewSet, basename="camps")
router.register(r"donations", DonationRecordViewSet, basename="donations")
router.register(r"blood-types", BloodTypeViewSet, basename="blood-types")
router.register(r"components", BloodComponentTypeViewSet, basename="components")
router.register(r"inventory", BloodUnitViewSet, basename="inventory")
router.register(r"blood-inventory", BloodInventoryViewSet, basename="blood-inventory")
router.register(r"tti-tests", InfectiousTestRecordViewSet, basename="tti-tests")
router.register(r"audit-logs", InventoryAuditLogViewSet, basename="audit-logs")
router.register(r"discards", DiscardLogViewSet, basename="discards")
router.register(r"requisitions", BloodRequisitionViewSet, basename="requisitions")
router.register(r"requisition-items", RequisitionItemViewSet, basename="requisition-items")
router.register(r"shortages", ShortageReportViewSet, basename="shortages")
router.register(r"surplus", SurplusListingViewSet, basename="surplus")
router.register(r"transfers", TransferRequestViewSet, basename="transfers")
router.register(r"dispatches", TransferDispatchViewSet, basename="dispatches")
router.register(r"alerts", SystemAlertViewSet, basename="alerts")
router.register(r"user-notifications", UserNotificationViewSet, basename="user-notifications")
router.register(r"analytics/daily", InventoryAuditSummaryViewSet, basename="analytics-daily")
router.register(r"analytics/metrics", TransferMetricViewSet, basename="analytics-metrics")
router.register(r"analytics/model-versions", MLModelVersionViewSet, basename="analytics-model-versions")
router.register(r"analytics/evaluations", ForecastEvaluationMetricViewSet, basename="analytics-evaluations")
router.register(r"analytics/forecasts", DemandForecastRecordViewSet, basename="analytics-forecasts")
router.register(r"analytics/fl-experiments", FederatedExperimentRunViewSet, basename="analytics-fl-experiments")
router.register(r"analytics/fl-configs", FederatedExperimentConfigViewSet, basename="analytics-fl-configs")
router.register(r"analytics/shap-logs", SHAPExplanationLogViewSet, basename="analytics-shap-logs")
router.register(r"analytics/dss-recommendations", DSSRecommendationRecordViewSet, basename="analytics-dss-recommendations")


def health_check(request):
    """
    Comprehensive initialization and operational health check endpoint.
    Performs active database ping and reports engine status.
    """
    db_healthy = False
    db_engine = settings.DATABASES["default"]["ENGINE"].split(".")[-1]
    error_msg = None

    try:
        with connection.cursor() as cursor:
            cursor.execute("SELECT 1;")
            row = cursor.fetchone()
            if row and row[0] == 1:
                db_healthy = True
    except Exception:
        logging.getLogger("smartbloodbank").exception("Health check database ping failed.")
        error_msg = "Database connection unavailable."

    status_code = 200 if db_healthy else 503
    payload = {
        "status": "online" if db_healthy else "degraded",
        "service": "Federated Smart Blood Bank API",
        "version": "1.0.0",
        "database": {
            "backend": db_engine,
            "connected": db_healthy,
            "error": error_msg,
        },
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "message": "Django API & PostgreSQL Healthy" if db_healthy else "Database Connection Error"
    }
    if settings.DEBUG:
        payload["debug_mode"] = True
    return JsonResponse(payload, status=status_code)


urlpatterns = [
    # Admin Interface
    path("admin/", admin.site.urls),

    # Health Check
    path("api/v1/health/", health_check, name="api-health"),

    # Authentication & Profile APIs
    path("api/v1/auth/register/", RegisterView.as_view(), name="auth-register"),
    path("api/v1/auth/login/", LoginView.as_view(), name="auth-login"),
    path("api/v1/auth/dev-accounts/", DevAccountsStatusView.as_view(), name="auth-dev-accounts"),
    path("api/v1/auth/logout/", LogoutView.as_view(), name="auth-logout"),
    path("api/v1/auth/profile/", ProfileView.as_view(), name="auth-profile"),
    path("api/v1/auth/password-change/", PasswordChangeView.as_view(), name="auth-password-change"),
    path("api/v1/auth/password-reset/", PasswordResetRequestView.as_view(), name="auth-password-reset-request"),
    path("api/v1/auth/password-reset-confirm/", PasswordResetConfirmView.as_view(), name="auth-password-reset-confirm"),

    # JWT Token Refresh Endpoint
    path("api/v1/auth/token/refresh/", TokenRefreshView.as_view(), name="token_refresh"),

    # Analytics Overview Custom View
    path("api/v1/analytics/overview/", AnalyticsOverviewView.as_view(), name="analytics-overview"),

    # Explainable AI (SHAP) Endpoints
    path("api/v1/analytics/explainability/global/", GlobalExplainabilityView.as_view(), name="explainability-global"),
    path("api/v1/analytics/explainability/individual/", IndividualExplainabilityView.as_view(), name="explainability-individual"),
    path("api/v1/analytics/shap-explainability/", IndividualExplainabilityView.as_view(), name="shap-explainability-alias"),
    path("api/v1/analytics/explainability/plots/<str:plot_type>/", ExplainabilityPlotView.as_view(), name="explainability-plot"),

    # ML Demand Prediction & Federated Learning Endpoints
    path("api/v1/analytics/demand-prediction/", DemandPredictionView.as_view(), name="analytics-demand-prediction"),
    path("api/v1/analytics/federated-learning/", FederatedLearningStatusView.as_view(), name="analytics-federated-learning"),
    path("api/v1/analytics/fl-models/lifecycle/", FederatedModelLifecycleView.as_view(), name="analytics-fl-lifecycle"),
    path("api/v1/analytics/fl-models/rollback/", FederatedModelRollbackView.as_view(), name="analytics-fl-rollback"),
    path("api/v1/analytics/fl-models/activate/", FederatedModelActivateView.as_view(), name="analytics-fl-activate"),
    path("api/v1/analytics/fl-evaluation/", FederatedEvaluationView.as_view(), name="analytics-fl-evaluation"),
    path("api/v1/analytics/fl-configs/<uuid:pk>/start/", FederatedExperimentStartView.as_view(), name="analytics-fl-start"),
    path("api/v1/analytics/fl-configs/<uuid:pk>/stop/", FederatedExperimentStopView.as_view(), name="analytics-fl-stop"),
    path("api/v1/analytics/fl-configs/<uuid:pk>/resume/", FederatedExperimentResumeView.as_view(), name="analytics-fl-resume"),
    path("api/v1/analytics/fl-configs/<uuid:pk>/live/", FederatedExperimentLiveView.as_view(), name="analytics-fl-live"),
    path("api/v1/analytics/fl-configs/<uuid:pk>/logs/", FederatedExperimentLogsView.as_view(), name="analytics-fl-logs"),
    path("api/v1/analytics/fl-configs-compare/", FederatedExperimentCompareView.as_view(), name="analytics-fl-compare"),
    path("api/v1/analytics/fl-heterogeneity/", FederatedHeterogeneityView.as_view(), name="analytics-fl-heterogeneity"),
    path("api/v1/analytics/fl-heterogeneity/partition/", FederatedPartitionGenerateView.as_view(), name="analytics-fl-partition"),
    path("api/v1/analytics/fl-personalized/", PersonalizedModelsView.as_view(), name="analytics-fl-personalized"),
    path("api/v1/analytics/fl-personalized/train/", PersonalizedModelTrainView.as_view(), name="analytics-fl-personalized-train"),
    path("api/v1/analytics/fl-network/banks/", FederatedBankIdentityListView.as_view(), name="analytics-fl-network-banks"),
    path("api/v1/analytics/fl-network/banks/register/", FederatedBankRegisterView.as_view(), name="analytics-fl-network-register"),
    path("api/v1/analytics/fl-network/banks/<uuid:pk>/action/", FederatedBankActionView.as_view(), name="analytics-fl-network-action"),

    # Automated Inventory Monitoring & Alert Endpoints
    path("api/v1/analytics/inventory-monitor/run/", InventoryMonitorRunView.as_view(), name="inventory-monitor-run"),
    path("api/v1/analytics/inventory-monitor/status/", InventoryMonitorStatusView.as_view(), name="inventory-monitor-status"),

    # Operational Reports & CSV Export
    path("api/v1/analytics/reports/<str:report_type>/", OperationalReportView.as_view(), name="analytics-reports"),

    # REST Framework Router Endpoints
    path("api/v1/", include(router.urls)),
]
