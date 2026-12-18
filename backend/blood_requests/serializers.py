"""
Serializers for Blood Requisitions, Items, Fulfillments, and Lifecycle Audit Events.
"""

from rest_framework import serializers
from blood_requests.models import (
    BloodRequisition,
    RequisitionItem,
    FulfillmentLog,
    RequisitionAuditEvent,
)


class RequisitionAuditEventSerializer(serializers.ModelSerializer):
    actor_name = serializers.CharField(source="actor.username", read_only=True)

    class Meta:
        model = RequisitionAuditEvent
        fields = "__all__"
        read_only_fields = ["id", "created_at", "updated_at"]


class FulfillmentLogSerializer(serializers.ModelSerializer):
    unit_barcode = serializers.CharField(source="blood_unit.unit_barcode", read_only=True)
    allocated_by_name = serializers.CharField(source="allocated_by.username", read_only=True)

    class Meta:
        model = FulfillmentLog
        fields = "__all__"
        read_only_fields = ["id", "allocated_at", "created_at", "updated_at"]


class RequisitionItemSerializer(serializers.ModelSerializer):
    component_name = serializers.CharField(source="component_type.name", read_only=True)
    blood_group_display = serializers.CharField(source="get_blood_group_display", read_only=True)
    fulfillments = FulfillmentLogSerializer(many=True, read_only=True)

    class Meta:
        model = RequisitionItem
        fields = "__all__"
        read_only_fields = ["id", "units_allocated", "created_at", "updated_at"]


class BloodRequisitionSerializer(serializers.ModelSerializer):
    hospital_name = serializers.CharField(source="hospital.name", read_only=True)
    target_blood_bank_name = serializers.CharField(source="target_blood_bank.name", read_only=True)
    requested_by_name = serializers.CharField(source="requested_by.username", read_only=True)
    approved_by_name = serializers.CharField(source="approved_by.username", read_only=True)
    urgency_display = serializers.CharField(source="get_urgency_display", read_only=True)
    status_display = serializers.CharField(source="get_status_display", read_only=True)
    items = RequisitionItemSerializer(many=True, read_only=True)
    audit_events = RequisitionAuditEventSerializer(many=True, read_only=True)

    class Meta:
        model = BloodRequisition
        fields = "__all__"
        read_only_fields = [
            "id",
            "status",
            "requested_by",
            "approved_by",
            "approved_at",
            "dispatched_at",
            "completed_at",
            "rejection_reason",
            "cancellation_reason",
            "created_at",
            "updated_at",
        ]
