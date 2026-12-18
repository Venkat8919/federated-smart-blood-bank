"""
Serializers for Analytics Summaries, Transfer Metrics, and Phase 3 ML/FL/SHAP/DSS Traceability.
"""

from rest_framework import serializers
from analytics.models import (
    DemandForecastRecord,
    DSSRecommendationRecord,
    FederatedClientParticipation,
    FederatedExperimentRun,
    FederatedRoundRecord,
    ForecastEvaluationMetric,
    InventoryAuditSummary,
    MLModelVersion,
    SHAPExplanationLog,
    TransferMetric,
)


class InventoryAuditSummarySerializer(serializers.ModelSerializer):
    blood_bank_name = serializers.CharField(source="blood_bank.name", read_only=True)

    class Meta:
        model = InventoryAuditSummary
        fields = "__all__"


class TransferMetricSerializer(serializers.ModelSerializer):
    class Meta:
        model = TransferMetric
        fields = "__all__"


class MLModelVersionSerializer(serializers.ModelSerializer):
    class Meta:
        model = MLModelVersion
        fields = "__all__"


class ForecastEvaluationMetricSerializer(serializers.ModelSerializer):
    model_version_tag = serializers.CharField(source="model_version.version_tag", read_only=True)
    model_type = serializers.CharField(source="model_version.model_type", read_only=True)

    class Meta:
        model = ForecastEvaluationMetric
        fields = "__all__"


class DemandForecastRecordSerializer(serializers.ModelSerializer):
    blood_bank_name = serializers.CharField(source="blood_bank.name", read_only=True)
    model_version_tag = serializers.CharField(source="model_version.version_tag", read_only=True)

    class Meta:
        model = DemandForecastRecord
        fields = "__all__"


class FederatedClientParticipationSerializer(serializers.ModelSerializer):
    class Meta:
        model = FederatedClientParticipation
        fields = "__all__"


class FederatedRoundRecordSerializer(serializers.ModelSerializer):
    client_records = FederatedClientParticipationSerializer(many=True, read_only=True)

    class Meta:
        model = FederatedRoundRecord
        fields = "__all__"


class FederatedExperimentRunSerializer(serializers.ModelSerializer):
    rounds = FederatedRoundRecordSerializer(many=True, read_only=True)

    class Meta:
        model = FederatedExperimentRun
        fields = "__all__"


class SHAPExplanationLogSerializer(serializers.ModelSerializer):
    model_version_tag = serializers.CharField(source="model_version.version_tag", read_only=True)

    class Meta:
        model = SHAPExplanationLog
        fields = "__all__"


class DSSRecommendationRecordSerializer(serializers.ModelSerializer):
    requesting_bank_name = serializers.CharField(source="requesting_bank.name", read_only=True)
    supplying_bank_name = serializers.CharField(source="supplying_bank.name", read_only=True)
    model_version_tag = serializers.CharField(source="model_version.version_tag", read_only=True)

    class Meta:
        model = DSSRecommendationRecord
        fields = "__all__"
