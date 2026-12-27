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


class NotificationCategory(models.TextChoices):
    INVENTORY_LOW = "INVENTORY_LOW", "Low Inventory"
    SHORTAGE = "SHORTAGE", "Blood Shortage"
    EXPIRING = "EXPIRING", "Expiring Unit"
    TRANSFER = "TRANSFER", "Inter-Bank Transfer"
    REQUISITION = "REQUISITION", "Hospital Requisition"
    DONOR = "DONOR", "Donor Activity"
    APPOINTMENT = "APPOINTMENT", "Donation Appointment"
    COLD_CHAIN = "COLD_CHAIN", "Cold-Chain Excursion"
    RECALL = "RECALL", "Lookback Recall"
    ADMIN = "ADMIN", "Administrative"


class NotificationDeliveryStatus(models.TextChoices):
    INTERNAL_ONLY = "INTERNAL_ONLY", "Internal Inbox Only"
    SENT_EMAIL = "SENT_EMAIL", "Sent via Email"
    SENT_SMS = "SENT_SMS", "Sent via SMS"
    SENT_MULTI = "SENT_MULTI", "Sent via Multiple Channels"
    FAILED_EXTERNAL = "FAILED_EXTERNAL", "Internal Saved (External Failed)"


class UserNotification(TimeStampedUUIDModel):
    """
    Personal, RBAC-isolated notification inbox entry for any authenticated user
    (donors, blood bank staff/admins, hospital staff, system admins).
    """
    recipient = models.ForeignKey(
        "users.CustomUser",
        on_delete=models.CASCADE,
        related_name="notifications",
        db_index=True,
    )
    blood_bank = models.ForeignKey(
        "hospitals.BloodBank",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="user_notifications",
    )
    category = models.CharField(
        max_length=32,
        choices=NotificationCategory.choices,
        default=NotificationCategory.ADMIN,
        db_index=True,
    )
    severity = models.CharField(
        max_length=20,
        choices=AlertSeverity.choices,
        default=AlertSeverity.INFO,
        db_index=True,
    )
    title = models.CharField(max_length=200)
    message = models.TextField()
    is_read = models.BooleanField(default=False, db_index=True)
    read_at = models.DateTimeField(null=True, blank=True)
    delivery_status = models.CharField(
        max_length=32,
        choices=NotificationDeliveryStatus.choices,
        default=NotificationDeliveryStatus.INTERNAL_ONLY,
    )
    delivery_detail = models.CharField(max_length=255, blank=True, default="")
    related_object_type = models.CharField(max_length=64, blank=True, default="")
    related_object_id = models.CharField(max_length=64, blank=True, default="")

    class Meta:
        ordering = ["-created_at"]
        indexes = [
            models.Index(fields=["recipient", "is_read", "created_at"]),
        ]

    def __str__(self):
        return f"[{self.category}] {self.title} -> {self.recipient_id}"
