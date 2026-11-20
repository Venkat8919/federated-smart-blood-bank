"""
Serializers for Inventory, Components, Testing, Real-Time Aggregates, and Audit logs.
"""

from rest_framework import serializers
from inventory.models import (
    BloodType, BloodComponentType, BloodUnit, BloodInventory,
    InfectiousTestRecord, InventoryAuditLog, DiscardLog
)


class BloodTypeSerializer(serializers.ModelSerializer):
    group_display = serializers.CharField(source="get_group_display", read_only=True)

    class Meta:
        model = BloodType
        fields = "__all__"


class BloodComponentTypeSerializer(serializers.ModelSerializer):
    class Meta:
        model = BloodComponentType
        fields = "__all__"


# Serializer Alias
BloodComponentSerializer = BloodComponentTypeSerializer


class InfectiousTestRecordSerializer(serializers.ModelSerializer):
    tested_by_name = serializers.CharField(source="tested_by.username", read_only=True)

    class Meta:
        model = InfectiousTestRecord
        fields = "__all__"
        read_only_fields = ["id", "overall_safe", "tested_at", "created_at", "updated_at"]


class InventoryAuditLogSerializer(serializers.ModelSerializer):
    performed_by_name = serializers.CharField(source="performed_by.username", read_only=True)

    class Meta:
        model = InventoryAuditLog
        fields = "__all__"
        read_only_fields = ["id", "created_at", "updated_at"]


# Serializer Alias
AuditLogSerializer = InventoryAuditLogSerializer


class DiscardLogSerializer(serializers.ModelSerializer):
    discarded_by_name = serializers.CharField(source="discarded_by.username", read_only=True)

    class Meta:
        model = DiscardLog
        fields = "__all__"
        read_only_fields = ["id", "discard_timestamp", "created_at", "updated_at"]


class BloodUnitSerializer(serializers.ModelSerializer):
    blood_group_display = serializers.CharField(source="get_blood_group_display", read_only=True)
    component_name = serializers.CharField(source="component_type.name", read_only=True)
    status_display = serializers.CharField(source="get_status_display", read_only=True)
    blood_bank_name = serializers.CharField(source="blood_bank.name", read_only=True)
    storage_unit_name = serializers.CharField(source="storage_unit.unit_name", read_only=True)
    tti_test = InfectiousTestRecordSerializer(read_only=True)
    is_expired = serializers.BooleanField(read_only=True)
    is_allocatable = serializers.BooleanField(read_only=True)
    expiry_date = serializers.DateTimeField(required=False)

    class Meta:
        model = BloodUnit
        fields = "__all__"
        read_only_fields = ["id", "created_at", "updated_at"]


class BloodInventorySerializer(serializers.ModelSerializer):
    blood_bank_name = serializers.CharField(source="blood_bank.name", read_only=True)
    component_name = serializers.CharField(source="component_type.name", read_only=True)
    blood_group_display = serializers.CharField(source="get_blood_group_display", read_only=True)

    class Meta:
        model = BloodInventory
        fields = "__all__"
        read_only_fields = ["id", "created_at", "updated_at"]
