"""
System Alerts, Shortage & Imminent Expiry Notifications
"""

from django.db import models
from common.models import TimeStampedUUIDModel, AlertSeverity


class SystemAlert(TimeStampedUUIDModel):
    """
    Automated and operational alerts for inventory shortages, expirations, and cold-chain issues.
    """
    blood_bank = models.ForeignKey(
        "hospitals.BloodBank",
        on_delete=models.CASCADE,
        related_name="alerts"
    )
    severity = models.CharField(
        max_length=20,
        choices=AlertSeverity.choices,
        default=AlertSeverity.WARNING,
        db_index=True
    )
    title = models.CharField(max_length=200)
    message = models.TextField()
    is_resolved = models.BooleanField(default=False, db_index=True)
    resolved_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-created_at"]
        indexes = [
            models.Index(fields=["blood_bank", "is_resolved", "severity"]),
        ]

    def __str__(self):
        return f"[{self.get_severity_display()}] {self.title} ({self.blood_bank.name})"
