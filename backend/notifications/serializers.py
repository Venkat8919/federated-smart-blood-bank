"""
Serializers for System Alerts and Personal User Notifications.
"""

from rest_framework import serializers
from notifications.models import SystemAlert, UserNotification


class SystemAlertSerializer(serializers.ModelSerializer):
    blood_bank_name = serializers.CharField(source="blood_bank.name", read_only=True)
    severity_display = serializers.CharField(source="get_severity_display", read_only=True)

    class Meta:
        model = SystemAlert
        fields = "__all__"
        read_only_fields = ["id", "created_at", "updated_at"]


class UserNotificationSerializer(serializers.ModelSerializer):
    blood_bank_name = serializers.CharField(source="blood_bank.name", read_only=True)
    category_display = serializers.CharField(source="get_category_display", read_only=True)
    severity_display = serializers.CharField(source="get_severity_display", read_only=True)
    delivery_status_display = serializers.CharField(source="get_delivery_status_display", read_only=True)

    class Meta:
        model = UserNotification
        fields = [
            "id",
            "recipient",
            "blood_bank",
            "blood_bank_name",
            "category",
            "category_display",
            "severity",
            "severity_display",
            "title",
            "message",
            "is_read",
            "read_at",
            "delivery_status",
            "delivery_status_display",
            "delivery_detail",
            "related_object_type",
            "related_object_id",
            "created_at",
            "updated_at",
        ]
        read_only_fields = fields
