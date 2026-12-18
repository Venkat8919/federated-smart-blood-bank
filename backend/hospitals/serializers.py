"""
Serializers for Hospitals, BloodBanks, StorageUnits, and StorageTemperatureLogs.
"""

from rest_framework import serializers
from hospitals.models import BloodBank, Hospital, StorageUnit, StorageTemperatureLog


class StorageTemperatureLogSerializer(serializers.ModelSerializer):
    recorded_by_name = serializers.CharField(source="recorded_by.username", read_only=True)
    storage_unit_name = serializers.CharField(source="storage_unit.unit_name", read_only=True)

    class Meta:
        model = StorageTemperatureLog
        fields = "__all__"
        read_only_fields = ["id", "is_excursion", "recorded_by", "recorded_at", "created_at", "updated_at"]


class StorageUnitSerializer(serializers.ModelSerializer):
    blood_bank_name = serializers.CharField(source="blood_bank.name", read_only=True)
    current_units_count = serializers.SerializerMethodField()
    latest_temperature_c = serializers.SerializerMethodField()
    latest_excursion = serializers.SerializerMethodField()

    class Meta:
        model = StorageUnit
        fields = "__all__"
        read_only_fields = ["id", "created_at", "updated_at"]

    def get_current_units_count(self, obj):
        return obj.stored_units.filter(status__in=["QUARANTINE", "TESTED_SAFE", "AVAILABLE", "RESERVED"]).count()

    def get_latest_temperature_c(self, obj):
        latest = obj.temperature_logs.order_by("-recorded_at").first()
        return float(latest.temperature_c) if latest else None

    def get_latest_excursion(self, obj):
        latest = obj.temperature_logs.order_by("-recorded_at").first()
        return bool(latest.is_excursion) if latest else False


class BloodBankSerializer(serializers.ModelSerializer):
    storage_units = StorageUnitSerializer(many=True, read_only=True)
    storage_units_count = serializers.SerializerMethodField()
    total_capacity_units = serializers.SerializerMethodField()

    class Meta:
        model = BloodBank
        fields = "__all__"
        read_only_fields = ["id", "created_at", "updated_at"]

    def get_storage_units_count(self, obj):
        return obj.storage_units.count()

    def get_total_capacity_units(self, obj):
        return sum(u.capacity_units for u in obj.storage_units.all())


class HospitalSerializer(serializers.ModelSerializer):
    trauma_level_display = serializers.SerializerMethodField()

    class Meta:
        model = Hospital
        fields = "__all__"
        read_only_fields = ["id", "created_at", "updated_at"]

    def get_trauma_level_display(self, obj):
        labels = {
            1: "Level 1 Comprehensive Trauma",
            2: "Level 2 Regional Trauma",
            3: "Level 3 Community Hospital",
            4: "Level 4 Basic Stabilization",
        }
        return labels.get(obj.trauma_level, f"Level {obj.trauma_level}")
