"""
Serializers for Inter-Bank Sharing, Transfer Requests, Dispatch, and Telemetry.
"""

from rest_framework import serializers
from blood_transfers.models import (
    SurplusListing, TransferRequest, TransferRecommendation,
    TransferDispatch, ColdChainLog
)


class ColdChainLogSerializer(serializers.ModelSerializer):
    class Meta:
        model = ColdChainLog
        fields = "__all__"
        read_only_fields = ["id", "logged_at", "created_at", "updated_at"]


class TransferDispatchSerializer(serializers.ModelSerializer):
    temperature_readings = ColdChainLogSerializer(many=True, read_only=True)
    receiving_officer_name = serializers.CharField(source="receiving_officer.username", read_only=True)

    class Meta:
        model = TransferDispatch
        fields = "__all__"
        read_only_fields = ["id", "dispatched_at", "created_at", "updated_at"]


class TransferRecommendationSerializer(serializers.ModelSerializer):
    class Meta:
        model = TransferRecommendation
        fields = "__all__"
        read_only_fields = ["id", "created_at", "updated_at"]


class TransferRequestSerializer(serializers.ModelSerializer):
    requesting_bank_name = serializers.CharField(source="requesting_bank.name", read_only=True)
    supplying_bank_name = serializers.CharField(source="supplying_bank.name", read_only=True)
    component_name = serializers.CharField(source="component_type.name", read_only=True)
    blood_group_display = serializers.CharField(source="get_blood_group_display", read_only=True)
    status_display = serializers.CharField(source="get_status_display", read_only=True)
    recommendation = TransferRecommendationSerializer(read_only=True)
    dispatch = TransferDispatchSerializer(read_only=True)

    class Meta:
        model = TransferRequest
        fields = "__all__"
        read_only_fields = ["id", "created_at", "updated_at"]


class SurplusListingSerializer(serializers.ModelSerializer):
    blood_bank_name = serializers.CharField(source="blood_bank.name", read_only=True)
    component_name = serializers.CharField(source="component_type.name", read_only=True)
    blood_group_display = serializers.CharField(source="get_blood_group_display", read_only=True)

    class Meta:
        model = SurplusListing
        fields = "__all__"
        read_only_fields = ["id", "listed_at", "created_at", "updated_at"]
