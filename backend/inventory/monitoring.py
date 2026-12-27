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

from inventory.models import BloodUnit, BloodComponentType, BloodInventory, CLEARED_TTI_QUERY
from inventory.services import InventoryService
from hospitals.models import BloodBank
from notifications.models import SystemAlert
from notifications.services import NotificationService
from blood_transfers.models import ShortageReport, SurplusListing
from blood_transfers.services import TransferService
from common.models import UnitStatus, AlertSeverity, UrgencyLevel, BloodGroup, ComponentType
from ml.models.inference import COMPONENT_MAP, get_default_predictor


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
        predictor = get_default_predictor()
        from analytics.models import DemandForecastRecord
        from analytics.services import get_or_register_model_version, resolve_reference_bank_code

        predictor._get_or_load_model("fedavg_lstm")
        primary_mv = get_or_register_model_version(
            model_key="fedavg_lstm",
            artifact_path=predictor.artifact_paths.get("fedavg_lstm", ""),
            artifact_sha256=predictor.artifact_hashes.get("fedavg_lstm", ""),
        )
        # Lightweight per-cycle forecast cache (prevents redundant forward passes across DB rows)
        forecast_cache = {}

        for bank in banks_qs:
            ref_bank_code, _ = resolve_reference_bank_code(blood_bank=bank)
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

                        existing_alert = SystemAlert.objects.filter(
                            blood_bank=bank,
                            title__startswith="Low Stock: ",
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

                    # 4. Real Federated LSTM 7-Day Demand Forecast & Predicted Shortage Detection
                    comp_key = COMPONENT_MAP.get(comp_type.code, "PRBC")
                    cache_key = (ref_bank_code, group_choice, comp_key)
                    if cache_key in forecast_cache:
                        predicted_7day_demand = forecast_cache[cache_key]
                        fc_data = None
                    else:
                        fc_data = predictor.predict(
                            blood_bank_id=ref_bank_code,
                            blood_group=group_choice,
                            blood_component=comp_key,
                            horizon_days=7,
                            model_type="fedavg_lstm",
                        )
                        predicted_7day_demand = max(1, math.ceil(float(fc_data["total_predicted_float"])))
                        forecast_cache[cache_key] = predicted_7day_demand
                        try:
                            DemandForecastRecord.objects.create(
                                blood_bank=bank,
                                model_version=primary_mv,
                                reference_bank_code=ref_bank_code,
                                blood_group=group_choice,
                                component_code=comp_type.code,
                                horizon_days=7,
                                reference_date=now.date(),
                                data_source=fc_data["data_source"],
                                predicted_total_units=fc_data["total_predicted_float"],
                                mean_daily_demand=fc_data["mean_daily_demand"],
                                surge_risk_detected=fc_data["surge_risk_detected"],
                                daily_predictions=fc_data["daily_forecasts"],
                            )
                        except Exception:
                            pass

                    net_balance = available - predicted_7day_demand

                    # If projected demand exceeds available inventory -> PREDICTED SHORTAGE
                    if net_balance < 0:
                        deficit = abs(net_balance)
                        # Deactivate stale surplus listing for this depleted group/component
                        SurplusListing.objects.filter(
                            blood_bank=bank,
                            blood_group=group_choice,
                            component_type=comp_type,
                            is_active=True,
                        ).update(is_active=False)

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
                                    f"Federated LSTM (FedAvg) forecasts 7-day demand of {predicted_7day_demand} units "
                                    f"against current available stock of {available} units at {bank.name}. "
                                    f"Anticipated net deficit: {deficit} units. Initiating DSS recommendations."
                                ),
                                severity=AlertSeverity.CRITICAL
                            )
                            results["predicted_shortage_alerts_generated"] += 1
                            results["alerts"].append({"id": str(shortage_alert.id), "title": shortage_alert.title, "severity": shortage_alert.severity})

                        shortage_report, _ = ShortageReport.objects.update_or_create(
                            blood_bank=bank,
                            blood_group=group_choice,
                            component_type=comp_type,
                            is_active=True,
                            defaults={
                                "units_needed": deficit,
                                "urgency": UrgencyLevel.EMERGENCY_CODE_RED if available == 0 else UrgencyLevel.URGENT,
                                "clinical_reason": f"FedAvg LSTM 7-day predicted deficit: {deficit} units needed (stock {available} vs forecast {predicted_7day_demand})."
                            }
                        )

                        recs = TransferService.generate_transfer_recommendations(
                            requesting_bank=bank,
                            blood_group=group_choice,
                            component_type=comp_type,
                            units_requested=deficit,
                            urgency=shortage_report.urgency,
                            shortage_report=shortage_report,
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

                    # 5. Stock Recovered -> Deactivate resolved ShortageReport; update Surplus if above buffer
                    else:
                        ShortageReport.objects.filter(
                            blood_bank=bank,
                            blood_group=group_choice,
                            component_type=comp_type,
                            is_active=True,
                        ).update(is_active=False, resolved_at=now)

                        if available > (predicted_7day_demand + cls.SAFETY_STOCK_BUFFER):
                            surplus_qty = available - (predicted_7day_demand + cls.SAFETY_STOCK_BUFFER)
                            earliest = BloodUnit.objects.filter(
                                blood_bank=bank,
                                blood_group=group_choice,
                                component_type=comp_type,
                                status=UnitStatus.AVAILABLE,
                                expiry_date__gt=now,
                            ).filter(CLEARED_TTI_QUERY).order_by("expiry_date").values_list("expiry_date", flat=True).first() or (now + timedelta(days=20))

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
                        else:
                            SurplusListing.objects.filter(
                                blood_bank=bank,
                                blood_group=group_choice,
                                component_type=comp_type,
                                is_active=True,
                            ).update(is_active=False)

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
