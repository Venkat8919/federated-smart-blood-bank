"""
Idempotent background tasks for expiry sweeps, shortage alerts, temperature excursions,
forecast refreshes, notification delivery summaries, and daily audit rollups.

Every task:
- Uses database-level idempotency / deduplication (no duplicate alerts or double state changes).
- Declares explicit retry/backoff policy when Celery is active.
- Also exposes plain callable Python functions so unit tests execute deterministically
  without requiring a live Redis broker.
"""

import logging
from datetime import date, datetime, timedelta, timezone

from django.db import transaction

from common.models import AlertSeverity, UnitStatus
from hospitals.models import BloodBank, StorageUnit
from inventory.models import BloodInventory, BloodUnit
from inventory.services import InventoryService
from notifications.models import NotificationCategory, SystemAlert, UserNotification
from notifications.services import NotificationService

logger = logging.getLogger("smartbloodbank.tasks")

try:
    from celery import shared_task
except ImportError:
    def shared_task(*_args, **_kwargs):
        def decorator(fn):
            fn.delay = fn
            return fn
        return decorator


def _deduplicated_alert(blood_bank, title: str, message: str, severity: str) -> bool:
    """
    Creates an unresolved SystemAlert only if no identical unresolved alert already exists
    for the given blood bank and title (prevents alert storms across repeated task runs).
    """
    exists = SystemAlert.objects.filter(
        blood_bank=blood_bank, title=title, is_resolved=False
    ).exists()
    if exists:
        return False
    SystemAlert.objects.create(
        blood_bank=blood_bank,
        title=title,
        message=message,
        severity=severity,
    )
    return True


@shared_task(bind=True, autoretry_for=(Exception,), retry_backoff=True, retry_jitter=True, max_retries=3)
def sweep_expired_units_task(_self=None) -> dict:
    """Transitions expired non-terminal units to EXPIRED idempotently across all banks."""
    swept = InventoryService.sweep_expired_units()
    logger.info("sweep_expired_units_task completed: swept=%d", swept)
    return {"expired_units_swept": swept}


@shared_task(bind=True, autoretry_for=(Exception,), retry_backoff=True, retry_jitter=True, max_retries=3)
def check_shortages_and_alerts_task(_self=None, low_stock_threshold: int = 3) -> dict:
    """
    Scans BloodInventory aggregates and creates deduplicated low-stock alerts.
    Automatically skips alerts that are already open/unresolved for the same bank + group + component.
    """
    created = 0
    for inv in BloodInventory.objects.select_related("blood_bank", "component_type").filter(
        available_units__lt=low_stock_threshold
    ):
        title = f"Low Stock: {inv.blood_group} {inv.component_type.code}"
        msg = (
            f"Only {inv.available_units} available unit(s) of {inv.blood_group} "
            f"{inv.component_type.name} at {inv.blood_bank.name} (threshold: {low_stock_threshold})."
        )
        sev = AlertSeverity.CRITICAL if inv.available_units == 0 else AlertSeverity.WARNING
        if _deduplicated_alert(inv.blood_bank, title, msg, sev):
            created += 1
    logger.info("check_shortages_and_alerts_task completed: alerts_created=%d", created)
    return {"alerts_created": created, "threshold": low_stock_threshold}


@shared_task(bind=True, autoretry_for=(Exception,), retry_backoff=True, retry_jitter=True, max_retries=3)
def check_storage_excursions_task(_self=None, lookback_minutes: int = 60) -> dict:
    """
    Inspects recent StorageTemperatureLog readings for unresolved cold-chain excursions
    and emits deduplicated alerts + bank staff notifications.
    """
    cutoff = datetime.now(timezone.utc) - timedelta(minutes=lookback_minutes)
    alerts_created = 0
    units_checked = 0
    for su in StorageUnit.objects.select_related("blood_bank").all():
        units_checked += 1
        latest_exc = (
            su.temperature_logs.filter(is_excursion=True, recorded_at__gte=cutoff)
            .order_by("-recorded_at")
            .first()
        )
        if not latest_exc:
            continue
        title = f"Cold-Chain Excursion: {su.unit_name}"
        msg = (
            f"Recent reading {latest_exc.temperature_c}°C in {su.unit_name} "
            f"exceeds permissible bounds [{su.target_temp_min}°C, {su.target_temp_max}°C]."
        )
        if _deduplicated_alert(su.blood_bank, title, msg, AlertSeverity.CRITICAL):
            alerts_created += 1
            NotificationService.notify_bank_staff(
                blood_bank=su.blood_bank,
                title=title,
                message=msg,
                category=NotificationCategory.COLD_CHAIN,
                severity=AlertSeverity.CRITICAL,
                related_object_type="StorageUnit",
                related_object_id=su.id,
            )
    return {"storage_units_checked": units_checked, "alerts_created": alerts_created}


@shared_task(bind=True, autoretry_for=(Exception,), retry_backoff=True, retry_jitter=True, max_retries=3)
def generate_daily_audit_summary_task(_self=None, target_date_iso: str = None) -> dict:
    """
    Idempotently writes/updates daily InventoryAuditSummary rows per active blood bank.
    """
    from analytics.models import InventoryAuditSummary

    target_date = date.fromisoformat(target_date_iso) if target_date_iso else datetime.now(timezone.utc).date()
    updated = 0
    with transaction.atomic():
        for bank in BloodBank.objects.filter(is_active=True):
            units_qs = BloodUnit.objects.filter(blood_bank=bank)
            in_stock = units_qs.filter(status__in=[UnitStatus.AVAILABLE, UnitStatus.RESERVED, UnitStatus.QUARANTINE]).count()
            expired = units_qs.filter(status=UnitStatus.EXPIRED).count()
            issued = units_qs.filter(status=UnitStatus.ISSUED_PATIENT).count()
            transferred = units_qs.filter(status=UnitStatus.TRANSFERRED).count()
            collected = units_qs.filter(collection_date__date=target_date).count()
            InventoryAuditSummary.objects.update_or_create(
                blood_bank=bank,
                date=target_date,
                defaults={
                    "total_units_in_stock": in_stock,
                    "units_collected": collected,
                    "units_issued": issued,
                    "units_expired": expired,
                    "units_transferred": transferred,
                },
            )
            updated += 1
    return {"date": target_date.isoformat(), "banks_updated": updated}


@shared_task(bind=True, autoretry_for=(Exception,), retry_backoff=True, retry_jitter=True, max_retries=2)
def refresh_demand_forecasts_task(_self=None, horizon_days: int = 7) -> dict:
    """
    Refreshes persisted 7-day DemandForecastRecord snapshots using the primary FedAvg LSTM model.
    """
    from analytics.services import DemandPredictionService

    refreshed = 0
    for bank in BloodBank.objects.filter(is_active=True):
        DemandPredictionService.get_predictions(
            blood_bank_id=str(bank.id),
            horizon_days=horizon_days,
            model_type="fedavg_lstm",
            persist=True,
        )
        refreshed += 1
    return {"banks_refreshed": refreshed, "horizon_days": horizon_days}


@shared_task(bind=True, autoretry_for=(Exception,), retry_backoff=True, max_retries=3)
def deliver_pending_notifications_task(_self=None) -> dict:
    """
    Reports counts of unread internal notifications (does not fabricate external sends).
    When SMTP/SMS providers are configured, outbound dispatch occurs on creation via NotificationService.
    """
    unread_total = UserNotification.objects.filter(is_read=False).count()
    return {
        "unread_internal_notifications": unread_total,
        "channel_status": NotificationService.get_channel_status(),
    }
