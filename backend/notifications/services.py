"""
Business logic services for alert generation and lifecycle resolution.
"""

from datetime import datetime, timezone
from notifications.models import SystemAlert
from common.models import AlertSeverity


class NotificationService:
    @staticmethod
    def create_alert(blood_bank, title: str, message: str, severity=AlertSeverity.WARNING) -> SystemAlert:
        """
        Creates an operational notification for blood bank dashboard.
        """
        return SystemAlert.objects.create(
            blood_bank=blood_bank,
            title=title,
            message=message,
            severity=severity
        )

    @staticmethod
    def resolve_alert(alert: SystemAlert) -> SystemAlert:
        """
        Acknowledge and mark alert as resolved.
        """
        alert.is_resolved = True
        alert.resolved_at = datetime.now(timezone.utc)
        alert.save(update_fields=["is_resolved", "resolved_at", "updated_at"])
        return alert
