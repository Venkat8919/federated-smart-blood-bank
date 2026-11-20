"""
Serializers for Hospitals, BloodBanks, and StorageUnits.
"""

from rest_framework import serializers
from hospitals.models import BloodBank, Hospital, StorageUnit


class StorageUnitSerializer(serializers.ModelSerializer):
    class Meta:
        model = StorageUnit
        fields = "__all__"
        read_only_fields = ["id", "created_at", "updated_at"]


class BloodBankSerializer(serializers.ModelSerializer):
    storage_units = StorageUnitSerializer(many=True, read_only=True)

    class Meta:
        model = BloodBank
        fields = "__all__"
        read_only_fields = ["id", "created_at", "updated_at"]


class HospitalSerializer(serializers.ModelSerializer):
    class Meta:
        model = Hospital
        fields = "__all__"
        read_only_fields = ["id", "created_at", "updated_at"]
