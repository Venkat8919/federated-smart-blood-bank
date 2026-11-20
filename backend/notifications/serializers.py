"""
Serializers for System Alerts.
"""

from rest_framework import serializers
from notifications.models import SystemAlert


class SystemAlertSerializer(serializers.ModelSerializer):
    blood_bank_name = serializers.CharField(source="blood_bank.name", read_only=True)
    severity_display = serializers.CharField(source="get_severity_display", read_only=True)

    class Meta:
        model = SystemAlert
        fields = "__all__"
        read_only_fields = ["id", "created_at", "updated_at"]
