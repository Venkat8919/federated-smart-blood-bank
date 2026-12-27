"""
Serializers for Donors, Health Screenings, and Donation Appointments.
"""

from rest_framework import serializers
from donors.models import Donor, HealthScreening, DonationAppointment
from donors.services import DonorService


class HealthScreeningSerializer(serializers.ModelSerializer):
    screened_by_name = serializers.CharField(source="screened_by.username", read_only=True)
    donor_name = serializers.CharField(source="donor.__str__", read_only=True)

    class Meta:
        model = HealthScreening
        fields = "__all__"
        read_only_fields = ["id", "screened_by", "created_at", "updated_at"]


class DonorSerializer(serializers.ModelSerializer):
    blood_group_display = serializers.CharField(source="get_blood_group_display", read_only=True)
    registered_bank_name = serializers.CharField(source="registered_bank.name", read_only=True)
    screenings = HealthScreeningSerializer(many=True, read_only=True)
    is_eligible = serializers.SerializerMethodField()
    eligibility_reason = serializers.SerializerMethodField()
    total_donations = serializers.SerializerMethodField()

    class Meta:
        model = Donor
        fields = "__all__"
        read_only_fields = ["id", "user", "created_at", "updated_at"]

    def get_is_eligible(self, obj):
        return DonorService.check_donation_eligibility(obj)["is_eligible"]

    def get_eligibility_reason(self, obj):
        return DonorService.check_donation_eligibility(obj)["reason"]

    def get_total_donations(self, obj):
        return obj.donations.count()


class DonorSelfProfileSerializer(serializers.ModelSerializer):
    """
    Restricted serializer for donor self-service profile creation/updates.
    Prevents donors from altering deferral flags, bank assignments, or linked user.
    """
    blood_group_display = serializers.CharField(source="get_blood_group_display", read_only=True)
    registered_bank_name = serializers.CharField(source="registered_bank.name", read_only=True)
    is_eligible = serializers.SerializerMethodField()
    eligibility_reason = serializers.SerializerMethodField()
    total_donations = serializers.SerializerMethodField()

    class Meta:
        model = Donor
        fields = [
            "id",
            "first_name",
            "last_name",
            "national_id",
            "date_of_birth",
            "gender",
            "blood_group",
            "blood_group_display",
            "registered_bank",
            "registered_bank_name",
            "last_donation_date",
            "is_permanently_deferred",
            "deferral_reason",
            "is_eligible",
            "eligibility_reason",
            "total_donations",
            "created_at",
            "updated_at",
        ]
        read_only_fields = [
            "id",
            "registered_bank",
            "last_donation_date",
            "is_permanently_deferred",
            "deferral_reason",
            "created_at",
            "updated_at",
        ]

    def get_is_eligible(self, obj):
        return DonorService.check_donation_eligibility(obj)["is_eligible"]

    def get_eligibility_reason(self, obj):
        return DonorService.check_donation_eligibility(obj)["reason"]

    def get_total_donations(self, obj):
        return obj.donations.count()


class DonationAppointmentSerializer(serializers.ModelSerializer):
    donor_name = serializers.CharField(source="donor.__str__", read_only=True)
    blood_bank_name = serializers.CharField(source="blood_bank.name", read_only=True)
    camp_name = serializers.CharField(source="camp.camp_name", read_only=True)
    status_display = serializers.CharField(source="get_status_display", read_only=True)
    reviewed_by_name = serializers.CharField(source="reviewed_by.username", read_only=True)

    class Meta:
        model = DonationAppointment
        fields = "__all__"
        read_only_fields = [
            "id",
            "status",
            "rejection_reason",
            "reviewed_by",
            "reviewed_at",
            "created_at",
            "updated_at",
        ]
        extra_kwargs = {
            # Resolved server-side for self-service DONOR callers; enforced in perform_create for staff/admins.
            "donor": {"required": False, "allow_null": True},
        }
