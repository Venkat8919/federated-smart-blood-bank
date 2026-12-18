"""
Business logic services for alert generation, personal user notifications,
and env-gated optional email/SMS delivery.
"""

import json
import logging
import os
from datetime import datetime, timezone
from urllib import request as urllib_request
from urllib.error import URLError

from django.conf import settings
from django.core.mail import send_mail

from notifications.models import (
    NotificationCategory,
    NotificationDeliveryStatus,
    SystemAlert,
    UserNotification,
)
from common.models import AlertSeverity, UserRole

logger = logging.getLogger(__name__)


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

    @staticmethod
    def get_channel_status() -> dict:
        """
        Reports truthfully which external notification channels are configured via env vars.
        Never exposes credentials or API keys.
        """
        email_enabled = os.getenv("EMAIL_NOTIFICATIONS_ENABLED", "false").lower() in ("true", "1", "yes")
        sms_configured = bool(os.getenv("SMS_WEBHOOK_URL", "").strip())
        return {
            "internal_inbox": True,
            "email_enabled": email_enabled,
            "email_backend": getattr(settings, "EMAIL_BACKEND", ""),
            "sms_enabled": sms_configured,
            "default_mode": (
                "MULTI_CHANNEL"
                if (email_enabled or sms_configured)
                else NotificationDeliveryStatus.INTERNAL_ONLY
            ),
        }

    @staticmethod
    def notify_user(
        recipient,
        title: str,
        message: str,
        category: str = NotificationCategory.ADMIN,
        severity: str = AlertSeverity.INFO,
        blood_bank=None,
        related_object_type: str = "",
        related_object_id: str = "",
    ) -> UserNotification:
        """
        Persists an internal UserNotification and attempts optional email / SMS webhook
        delivery strictly when enabled via environment variables.
        """
        if recipient is None:
            return None

        email_enabled = os.getenv("EMAIL_NOTIFICATIONS_ENABLED", "false").lower() in ("true", "1", "yes")
        sms_url = os.getenv("SMS_WEBHOOK_URL", "").strip()
        sms_api_key = os.getenv("SMS_API_KEY", "").strip()

        channels_sent = []
        channel_errors = []

        if email_enabled and getattr(recipient, "email", ""):
            try:
                send_mail(
                    subject=f"[Smart Blood Bank] {title}",
                    message=message,
                    from_email=getattr(settings, "DEFAULT_FROM_EMAIL", "no-reply@smartbloodbank.local"),
                    recipient_list=[recipient.email],
                    fail_silently=False,
                )
                channels_sent.append("EMAIL")
            except Exception as exc:
                logger.warning("Email notification delivery failed for user %s: %s", recipient.id, exc)
                channel_errors.append("email_failed")

        if sms_url and getattr(recipient, "phone_number", ""):
            try:
                payload = json.dumps({
                    "to": recipient.phone_number,
                    "title": title,
                    "message": message,
                    "category": category,
                }).encode("utf-8")
                headers = {"Content-Type": "application/json"}
                if sms_api_key:
                    headers["Authorization"] = f"Bearer {sms_api_key}"
                req = urllib_request.Request(sms_url, data=payload, headers=headers, method="POST")
                with urllib_request.urlopen(req, timeout=5):
                    channels_sent.append("SMS")
            except (URLError, OSError, ValueError) as exc:
                logger.warning("SMS webhook delivery failed for user %s: %s", recipient.id, exc)
                channel_errors.append("sms_failed")

        if len(channels_sent) > 1:
            delivery_status = NotificationDeliveryStatus.SENT_MULTI
            detail = f"Delivered via {', '.join(channels_sent)}"
        elif channels_sent == ["EMAIL"]:
            delivery_status = NotificationDeliveryStatus.SENT_EMAIL
            detail = "Delivered via email"
        elif channels_sent == ["SMS"]:
            delivery_status = NotificationDeliveryStatus.SENT_SMS
            detail = "Delivered via SMS webhook"
        elif channel_errors:
            delivery_status = NotificationDeliveryStatus.FAILED_EXTERNAL
            detail = f"Internal saved; external errors: {', '.join(channel_errors)}"
        else:
            delivery_status = NotificationDeliveryStatus.INTERNAL_ONLY
            detail = "External email/SMS not enabled; saved to internal inbox."

        return UserNotification.objects.create(
            recipient=recipient,
            blood_bank=blood_bank,
            category=category,
            severity=severity,
            title=title[:200],
            message=message,
            delivery_status=delivery_status,
            delivery_detail=detail[:255],
            related_object_type=related_object_type[:64],
            related_object_id=str(related_object_id)[:64] if related_object_id else "",
        )

    @staticmethod
    def notify_bank_staff(
        blood_bank,
        title: str,
        message: str,
        category: str = NotificationCategory.ADMIN,
        severity: str = AlertSeverity.INFO,
        related_object_type: str = "",
        related_object_id: str = "",
    ) -> int:
        from users.models import CustomUser

        if not blood_bank:
            return 0
        recipients = CustomUser.objects.filter(
            blood_bank=blood_bank,
            is_active=True,
            role__in=[UserRole.BANK_ADMIN, UserRole.BANK_STAFF, UserRole.LAB_TECH],
        )
        count = 0
        for recipient in recipients:
            NotificationService.notify_user(
                recipient=recipient,
                title=title,
                message=message,
                category=category,
                severity=severity,
                blood_bank=blood_bank,
                related_object_type=related_object_type,
                related_object_id=related_object_id,
            )
            count += 1
        return count

    @staticmethod
    def notify_hospital_staff(
        hospital,
        title: str,
        message: str,
        category: str = NotificationCategory.REQUISITION,
        severity: str = AlertSeverity.INFO,
        blood_bank=None,
        related_object_type: str = "",
        related_object_id: str = "",
    ) -> int:
        from users.models import CustomUser

        if not hospital:
            return 0
        recipients = CustomUser.objects.filter(
            hospital=hospital,
            is_active=True,
            role__in=[UserRole.HOSPITAL_STAFF, UserRole.HOSPITAL_USER],
        )
        count = 0
        for recipient in recipients:
            NotificationService.notify_user(
                recipient=recipient,
                title=title,
                message=message,
                category=category,
                severity=severity,
                blood_bank=blood_bank,
                related_object_type=related_object_type,
                related_object_id=related_object_id,
            )
            count += 1
        return count
