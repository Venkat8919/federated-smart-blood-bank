"""
Serializers for Inter-Bank Sharing, Transfer DSS, Multi-Stage Approvals, Dispatch, and Telemetry.
"""

from rest_framework import serializers
from blood_transfers.models import (
    BloodBankLocation, ShortageReport, SurplusListing,
    BloodTransfer, BloodTransferItem, TransferApproval,
    TransferRecommendation, TransferDispatch, ColdChainLog
)


class BloodBankLocationSerializer(serializers.ModelSerializer):
    blood_bank_name = serializers.CharField(source="blood_bank.name", read_only=True)

    class Meta:
        model = BloodBankLocation
        fields = "__all__"
        read_only_fields = ["id", "created_at", "updated_at"]


class ShortageReportSerializer(serializers.ModelSerializer):
    blood_bank_name = serializers.CharField(source="blood_bank.name", read_only=True)
    component_name = serializers.CharField(source="component_type.name", read_only=True)
    blood_group_display = serializers.CharField(source="get_blood_group_display", read_only=True)
    urgency_display = serializers.CharField(source="get_urgency_display", read_only=True)
    reported_by_name = serializers.CharField(source="reported_by.username", read_only=True)
    report_number = serializers.CharField(required=False)

    class Meta:
        model = ShortageReport
        fields = "__all__"
        read_only_fields = ["id", "report_number", "reported_by", "resolved_at", "created_at", "updated_at"]


class ColdChainLogSerializer(serializers.ModelSerializer):
    class Meta:
        model = ColdChainLog
        fields = "__all__"
        read_only_fields = ["id", "logged_at", "is_alert", "created_at", "updated_at"]


class TransferDispatchSerializer(serializers.ModelSerializer):
    temperature_readings = ColdChainLogSerializer(many=True, read_only=True)
    receiving_officer_name = serializers.CharField(source="receiving_officer.username", read_only=True)

    class Meta:
        model = TransferDispatch
        fields = "__all__"
        read_only_fields = [
            "id", "dispatched_at", "receiving_officer", "arrival_temperature",
            "delivered_at", "is_cold_chain_breached", "created_at", "updated_at",
        ]


class TransferRecommendationSerializer(serializers.ModelSerializer):
    class Meta:
        model = TransferRecommendation
        fields = "__all__"
        read_only_fields = ["id", "created_at", "updated_at"]


class BloodTransferItemSerializer(serializers.ModelSerializer):
    unit_barcode = serializers.CharField(source="blood_unit.unit_barcode", read_only=True)
    blood_group = serializers.CharField(source="blood_unit.blood_group", read_only=True)
    blood_group_display = serializers.CharField(source="blood_unit.get_blood_group_display", read_only=True)
    component_name = serializers.CharField(source="blood_unit.component_type.name", read_only=True)
    expiry_date = serializers.DateTimeField(source="blood_unit.expiry_date", read_only=True)

    class Meta:
        model = BloodTransferItem
        fields = "__all__"
        read_only_fields = ["id", "created_at", "updated_at"]


class TransferApprovalSerializer(serializers.ModelSerializer):
    approver_name = serializers.CharField(source="approver.username", read_only=True)
    stage_display = serializers.CharField(source="get_stage_display", read_only=True)
    decision_display = serializers.CharField(source="get_decision_display", read_only=True)

    class Meta:
        model = TransferApproval
        fields = "__all__"
        read_only_fields = ["id", "approved_at", "created_at", "updated_at"]


class BloodTransferSerializer(serializers.ModelSerializer):
    requesting_bank_name = serializers.CharField(source="requesting_bank.name", read_only=True)
    supplying_bank_name = serializers.CharField(source="supplying_bank.name", read_only=True)
    component_name = serializers.CharField(source="component_type.name", read_only=True)
    component_code = serializers.CharField(source="component_type.code", read_only=True)
    blood_group_display = serializers.CharField(source="get_blood_group_display", read_only=True)
    status_display = serializers.CharField(source="get_status_display", read_only=True)
    priority_display = serializers.CharField(source="get_priority_display", read_only=True)
    recommendation = TransferRecommendationSerializer(read_only=True)
    dispatch = TransferDispatchSerializer(read_only=True)
    items = BloodTransferItemSerializer(many=True, read_only=True)
    approvals = TransferApprovalSerializer(many=True, read_only=True)
    request_number = serializers.CharField(read_only=True)
    transfer_number = serializers.CharField(source="request_number", read_only=True)

    class Meta:
        model = BloodTransfer
        fields = "__all__"
        read_only_fields = [
            "id", "request_number", "status", "units_approved",
            "requester_officer", "supplier_officer", "clinical_verification_notes",
            "rejection_reason", "cancellation_reason", "created_at", "updated_at",
        ]


class SurplusListingSerializer(serializers.ModelSerializer):
    blood_bank_name = serializers.CharField(source="blood_bank.name", read_only=True)
    component_name = serializers.CharField(source="component_type.name", read_only=True)
    blood_group_display = serializers.CharField(source="get_blood_group_display", read_only=True)

    class Meta:
        model = SurplusListing
        fields = "__all__"
        read_only_fields = ["id", "listed_at", "created_at", "updated_at"]


# Serializer Aliases
TransferRequestSerializer = BloodTransferSerializer
