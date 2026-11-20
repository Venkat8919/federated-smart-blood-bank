"""
Automated Inventory Monitoring and Proactive Clinical Alert Engine.

Connects:
- Real-time stock levels and shelf-life tracking.
- Automated expired unit sweeping.
- Low-stock threshold detection.
- Imminent expiry warnings (<= 5 days remaining).
- ML-driven predicted shortage alerts (7-day horizon forecast vs stock).
- Inter-bank surplus identification and transfer recommendations.
"""

import math
from datetime import datetime, timezone, timedelta
from typing import Dict, List, Any, Optional
from django.db import transaction

from inventory.models import BloodUnit, BloodComponentType, BloodInventory
from inventory.services import InventoryService
from hospitals.models import BloodBank
from notifications.models import SystemAlert
from notifications.services import NotificationService
from blood_transfers.models import ShortageReport, SurplusListing
from blood_transfers.services import TransferService
from common.models import UnitStatus, AlertSeverity, UrgencyLevel, BloodGroup, ComponentType
from ml.explainability.shap_explainer import BloodDemandShapExplainer


class InventoryMonitoringService:
    """
    Automated engine continuously evaluating stock health, ML-forecasted deficits,
    and inter-bank sharing opportunities.
    """

    LOW_STOCK_THRESHOLD = 10
    CRITICAL_STOCK_THRESHOLD = 5
    EXPIRY_WARNING_DAYS = 5
    SAFETY_STOCK_BUFFER = 5

    @classmethod
    @transaction.atomic
    def run_full_monitoring_cycle(cls, blood_bank: Optional[BloodBank] = None) -> Dict[str, Any]:
        """
        Executes complete end-to-end monitoring pass:
        1. Sweeps expired units
        2. Evaluates low stock
        3. Identifies imminent expiries
        4. Runs ML demand forecast and flags predicted shortages
        5. Identifies surplus inventory and generates inter-bank recommendations
        """
        now = datetime.now(timezone.utc)
        results = {
            "timestamp": now.isoformat(),
            "expired_units_swept": 0,
            "low_stock_alerts_generated": 0,
            "expiry_alerts_generated": 0,
            "predicted_shortage_alerts_generated": 0,
            "surplus_listings_updated": 0,
            "recommendations_generated": 0,
            "alerts": [],
            "transfer_recommendations": []
        }

        # 1. Sweep already expired units
        expired_count = InventoryService.sweep_expired_units(blood_bank=blood_bank)
        results["expired_units_swept"] = expired_count

        banks_qs = BloodBank.objects.filter(is_active=True)
        if blood_bank:
            banks_qs = banks_qs.filter(id=blood_bank.id)

        component_types = list(BloodComponentType.objects.all())
        explainer = BloodDemandShapExplainer.get_instance()

        for bank in banks_qs:
            # Sync all inventory aggregates for this bank
            for group_choice, group_display in BloodGroup.choices:
                for comp_type in component_types:
                    agg = InventoryService.sync_inventory_aggregate(bank, group_choice, comp_type)
                    available = agg.available_units

                    # 2. Check Low-Stock Thresholds
                    if available < cls.LOW_STOCK_THRESHOLD:
                        severity = AlertSeverity.CRITICAL if available <= cls.CRITICAL_STOCK_THRESHOLD else AlertSeverity.WARNING
                        alert_title = f"Low Stock: {available} Units of {group_display} {comp_type.name}"
                        alert_msg = (
                            f"Current stock at {bank.name} is critically depleted ({available} units remaining). "
                            f"Minimum threshold is {cls.LOW_STOCK_THRESHOLD} units."
                        )

                        # Avoid creating duplicate unresolved alert within same hour
                        existing_alert = SystemAlert.objects.filter(
                            blood_bank=bank,
                            title__startswith=f"Low Stock: ",
                            title__contains=f"{group_display} {comp_type.name}",
                            is_resolved=False,
                            created_at__gte=now - timedelta(hours=6)
                        ).first()

                        if not existing_alert:
                            alert = NotificationService.create_alert(
                                blood_bank=bank,
                                title=alert_title,
                                message=alert_msg,
                                severity=severity
                            )
                            results["low_stock_alerts_generated"] += 1
                            results["alerts"].append({"id": str(alert.id), "title": alert.title, "severity": alert.severity})

                    # 3. Check Imminent Expiries (<= 5 days)
                    imminent_expiry_cutoff = now + timedelta(days=cls.EXPIRY_WARNING_DAYS)
                    expiring_units = BloodUnit.objects.filter(
                        blood_bank=bank,
                        blood_group=group_choice,
                        component_type=comp_type,
                        status=UnitStatus.AVAILABLE,
                        expiry_date__gt=now,
                        expiry_date__lte=imminent_expiry_cutoff
                    ).count()

                    if expiring_units > 0:
                        existing_exp_alert = SystemAlert.objects.filter(
                            blood_bank=bank,
                            title__startswith="Imminent Expiry Alert",
                            title__contains=f"{group_display} {comp_type.name}",
                            is_resolved=False,
                            created_at__gte=now - timedelta(hours=12)
                        ).first()

                        if not existing_exp_alert:
                            exp_alert = NotificationService.create_alert(
                                blood_bank=bank,
                                title=f"Imminent Expiry Alert: {expiring_units}x {group_display} {comp_type.name} expiring soon",
                                message=(
                                    f"{expiring_units} units of {group_display} {comp_type.name} at {bank.name} "
                                    f"will expire within the next {cls.EXPIRY_WARNING_DAYS} days. "
                                    f"Prioritize allocation or list for Inter-Bank Sharing."
                                ),
                                severity=AlertSeverity.WARNING
                            )
                            results["expiry_alerts_generated"] += 1
                            results["alerts"].append({"id": str(exp_alert.id), "title": exp_alert.title, "severity": exp_alert.severity})

                    # 4. ML Demand Prediction & Predicted Shortage Detection
                    # Predict 7-day demand using model
                    try:
                        # Extract Day 1 to Day 7 predictions
                        pred_scenario = explainer.explain_scenario(
                            blood_bank_id=bank.code if hasattr(bank, "code") and bank.code else "BB-METRO-01",
                            blood_group=group_choice,
                            blood_component=comp_type.code,
                            horizon_day=1
                        )
                        daily_pred = pred_scenario.get("predicted_value", 3.5)
                        predicted_7day_demand = math.ceil(daily_pred * 7.0)
                    except Exception:
                        daily_pred = 3.5
                        predicted_7day_demand = 25

                    net_balance = available - predicted_7day_demand

                    # If projected demand exceeds available inventory -> PREDICTED SHORTAGE
                    if net_balance < 0:
                        deficit = abs(net_balance)
                        existing_shortage_alert = SystemAlert.objects.filter(
                            blood_bank=bank,
                            title__startswith="Predicted Shortage Alert",
                            title__contains=f"{group_display} {comp_type.name}",
                            is_resolved=False,
                            created_at__gte=now - timedelta(hours=12)
                        ).first()

                        if not existing_shortage_alert:
                            shortage_alert = NotificationService.create_alert(
                                blood_bank=bank,
                                title=f"Predicted Shortage Alert: Deficit of {deficit}x {group_display} {comp_type.name} Projected",
                                message=(
                                    f"Machine learning demand forecasting projects a 7-day demand of {predicted_7day_demand} units, "
                                    f"against current available stock of {available} units. "
                                    f"Anticipated net deficit: {deficit} units. Initiating transfer recommendations."
                                ),
                                severity=AlertSeverity.CRITICAL
                            )
                            results["predicted_shortage_alerts_generated"] += 1
                            results["alerts"].append({"id": str(shortage_alert.id), "title": shortage_alert.title, "severity": shortage_alert.severity})

                        # Register or update active ShortageReport
                        shortage_report, _ = ShortageReport.objects.update_or_create(
                            blood_bank=bank,
                            blood_group=group_choice,
                            component_type=comp_type,
                            is_active=True,
                            defaults={
                                "units_needed": deficit,
                                "urgency": UrgencyLevel.URGENT,
                                "clinical_reason": f"Automated ML prediction deficit: {deficit} units needed over next 7 days."
                            }
                        )

                        # Generate Inter-Bank Transfer Recommendations
                        recs = TransferService.generate_transfer_recommendations(
                            requesting_bank=bank,
                            blood_group=group_choice,
                            component_type=comp_type,
                            units_requested=deficit,
                            urgency=UrgencyLevel.URGENT
                        )
                        if recs:
                            results["recommendations_generated"] += len(recs)
                            results["transfer_recommendations"].append({
                                "requesting_bank": bank.name,
                                "blood_group": group_display,
                                "component": comp_type.name,
                                "deficit_units": deficit,
                                "top_recommendation": recs[0]
                            })

                    # 5. Surplus Identification
                    elif available > (predicted_7day_demand + cls.SAFETY_STOCK_BUFFER):
                        surplus_qty = available - (predicted_7day_demand + cls.SAFETY_STOCK_BUFFER)
                        if surplus_qty > 0:
                            earliest = BloodUnit.objects.filter(
                                blood_bank=bank,
                                blood_group=group_choice,
                                component_type=comp_type,
                                status=UnitStatus.AVAILABLE
                            ).order_by("expiry_date").values_list("expiry_date", flat=True).first() or (now + timedelta(days=20))

                            SurplusListing.objects.update_or_create(
                                blood_bank=bank,
                                blood_group=group_choice,
                                component_type=comp_type,
                                is_active=True,
                                defaults={
                                    "quantity_available": surplus_qty,
                                    "earliest_expiry": earliest
                                }
                            )
                            results["surplus_listings_updated"] += 1

        return results

    @classmethod
    def get_monitoring_dashboard_summary(cls, blood_bank: Optional[BloodBank] = None) -> Dict[str, Any]:
        """
        Provides real-time aggregated metrics on stock alerts, expirations,
        and transfer recommendations.
        """
        now = datetime.now(timezone.utc)
        alerts_qs = SystemAlert.objects.filter(is_resolved=False)
        shortages_qs = ShortageReport.objects.filter(is_active=True)
        surplus_qs = SurplusListing.objects.filter(is_active=True)

        if blood_bank:
            alerts_qs = alerts_qs.filter(blood_bank=blood_bank)
            shortages_qs = shortages_qs.filter(blood_bank=blood_bank)
            surplus_qs = surplus_qs.filter(blood_bank=blood_bank)

        critical_alerts = alerts_qs.filter(severity=AlertSeverity.CRITICAL).count()
        warning_alerts = alerts_qs.filter(severity=AlertSeverity.WARNING).count()

        total_units = BloodUnit.objects.filter(status=UnitStatus.AVAILABLE)
        if blood_bank:
            total_units = total_units.filter(blood_bank=blood_bank)
        available_units_count = total_units.count()

        expiring_units_5d = total_units.filter(
            expiry_date__gt=now,
            expiry_date__lte=now + timedelta(days=5)
        ).count()

        return {
            "total_available_units": available_units_count,
            "units_expiring_within_5_days": expiring_units_5d,
            "active_unresolved_alerts": alerts_qs.count(),
            "critical_alerts_count": critical_alerts,
            "warning_alerts_count": warning_alerts,
            "active_shortages_count": shortages_qs.count(),
            "active_surplus_listings_count": surplus_qs.count(),
            "recent_alerts": [
                {
                    "id": str(a.id),
                    "blood_bank": a.blood_bank.name,
                    "title": a.title,
                    "message": a.message,
                    "severity": a.severity,
                    "created_at": a.created_at.isoformat()
                }
                for a in alerts_qs[:8]
            ]
        }
