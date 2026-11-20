"""
Serializers for Analytics Summaries and Metrics.
"""

from rest_framework import serializers
from analytics.models import InventoryAuditSummary, TransferMetric


class InventoryAuditSummarySerializer(serializers.ModelSerializer):
    blood_bank_name = serializers.CharField(source="blood_bank.name", read_only=True)

    class Meta:
        model = InventoryAuditSummary
        fields = "__all__"
        read_only_fields = ["id", "created_at", "updated_at"]


class TransferMetricSerializer(serializers.ModelSerializer):
    class Meta:
        model = TransferMetric
        fields = "__all__"
        read_only_fields = ["id", "created_at", "updated_at"]
