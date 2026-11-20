"""
Business logic services for computing operational metrics, analytics snapshots,
and SHAP Explainable AI attributions.
"""

import os
from datetime import date
from typing import Dict, Any, Optional
from django.db.models import Sum, Count
from inventory.models import BloodUnit
from blood_transfers.models import TransferRequest
from analytics.models import InventoryAuditSummary, TransferMetric
from common.models import UnitStatus, TransferStatus
from ml.explainability.shap_explainer import BloodDemandShapExplainer


class AnalyticsService:
    @staticmethod
    def get_dashboard_overview(blood_bank=None) -> dict:
        """
        Computes high-level overview metrics across stock, active requisitions, and transfers.
        """
        unit_qs = BloodUnit.objects.all()
        transfer_qs = TransferRequest.objects.all()

        if blood_bank:
            unit_qs = unit_qs.filter(blood_bank=blood_bank)
            transfer_qs = transfer_qs.filter(supplying_bank=blood_bank)

        available_count = unit_qs.filter(status=UnitStatus.AVAILABLE).count()
        quarantine_count = unit_qs.filter(status=UnitStatus.QUARANTINE).count()
        reserved_count = unit_qs.filter(status=UnitStatus.RESERVED).count()
        transferred_count = unit_qs.filter(status=UnitStatus.TRANSFERRED).count()

        return {
            "total_available_units": available_count,
            "units_in_quarantine": quarantine_count,
            "units_reserved": reserved_count,
            "units_transferred": transferred_count,
            "pending_transfer_requests": transfer_qs.filter(status=TransferStatus.REQUESTED).count(),
        }


class ExplainabilityService:
    """
    Integrates TreeExplainer SHAP attribution pipeline with Django REST endpoints.
    """
    @staticmethod
    def get_global_importance(horizon_day: int = 1) -> Dict[str, Any]:
        """
        Retrieves global feature importance metrics and rankings.
        """
        explainer = BloodDemandShapExplainer.get_instance()
        return explainer.get_global_feature_importance(horizon_day=horizon_day)

    @staticmethod
    def explain_prediction(
        blood_bank_id: str = "BB-METRO-01",
        blood_group: str = "O+",
        blood_component: str = "PRBC",
        horizon_day: int = 1,
        surge_active: bool = False,
        dengue_surge: bool = False,
        elective_surgeries: Optional[int] = None
    ) -> Dict[str, Any]:
        """
        Computes exact local Shapley values and natural language clinical narrative
        for a specific blood demand prediction scenario.
        """
        explainer = BloodDemandShapExplainer.get_instance()
        return explainer.explain_scenario(
            blood_bank_id=blood_bank_id,
            blood_group=blood_group,
            blood_component=blood_component,
            horizon_day=horizon_day,
            surge_active=surge_active,
            dengue_surge=dengue_surge,
            elective_surgeries=elective_surgeries
        )

    @staticmethod
    def get_plot_path(plot_name: str) -> Optional[str]:
        """
        Returns absolute filepath to precomputed SHAP diagnostic plots.
        """
        valid_plots = {
            "beeswarm": "ml/explainability/plots/shap_summary_beeswarm.png",
            "bar": "ml/explainability/plots/shap_global_bar.png",
            "waterfall": "ml/explainability/plots/shap_waterfall_example.png"
        }
        rel_path = valid_plots.get(plot_name.lower())
        if rel_path and os.path.exists(rel_path):
            return os.path.abspath(rel_path)
        return None
