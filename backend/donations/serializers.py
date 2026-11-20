"""
Serializers for Donation Camps and Donation Records.
"""

from rest_framework import serializers
from donations.models import DonationCamp, DonationRecord


class DonationCampSerializer(serializers.ModelSerializer):
    blood_bank_name = serializers.CharField(source="blood_bank.name", read_only=True)

    class Meta:
        model = DonationCamp
        fields = "__all__"
        read_only_fields = ["id", "created_at", "updated_at"]


class DonationRecordSerializer(serializers.ModelSerializer):
    donor_name = serializers.CharField(source="donor.__str__", read_only=True)
    blood_bank_name = serializers.CharField(source="blood_bank.name", read_only=True)
    phlebotomist_name = serializers.CharField(source="phlebotomist.username", read_only=True)

    class Meta:
        model = DonationRecord
        fields = "__all__"
        read_only_fields = ["id", "collection_date", "created_at", "updated_at"]
