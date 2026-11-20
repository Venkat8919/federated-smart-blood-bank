"""
Serializers for Donors and Health Screenings.
"""

from rest_framework import serializers
from donors.models import Donor, HealthScreening


class HealthScreeningSerializer(serializers.ModelSerializer):
    screened_by_name = serializers.CharField(source="screened_by.username", read_only=True)

    class Meta:
        model = HealthScreening
        fields = "__all__"
        read_only_fields = ["id", "created_at", "updated_at"]


class DonorSerializer(serializers.ModelSerializer):
    blood_group_display = serializers.CharField(source="get_blood_group_display", read_only=True)
    screenings = HealthScreeningSerializer(many=True, read_only=True)

    class Meta:
        model = Donor
        fields = "__all__"
        read_only_fields = ["id", "created_at", "updated_at"]
