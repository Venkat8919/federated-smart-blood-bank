"""
Serializers for Donation Camps and Donation Records.
"""

from rest_framework import serializers
from common.models import UnitStatus
from donations.models import DonationCamp, DonationRecord


class DonationCampSerializer(serializers.ModelSerializer):
    blood_bank_name = serializers.CharField(source="blood_bank.name", read_only=True)

    class Meta:
        model = DonationCamp
        fields = "__all__"
        read_only_fields = ["id", "created_at", "updated_at"]


class DonationRecordSerializer(serializers.ModelSerializer):
    donor_name = serializers.CharField(source="donor.__str__", read_only=True)
    blood_group = serializers.CharField(source="donor.blood_group", read_only=True)
    blood_group_display = serializers.CharField(source="donor.get_blood_group_display", read_only=True)
    blood_bank_name = serializers.CharField(source="blood_bank.name", read_only=True)
    phlebotomist_name = serializers.CharField(source="phlebotomist.username", read_only=True)
    donation_type_display = serializers.CharField(source="get_donation_type_display", read_only=True)
    derived_units_count = serializers.SerializerMethodField()
    tti_status = serializers.SerializerMethodField()

    class Meta:
        model = DonationRecord
        fields = "__all__"
        read_only_fields = ["id", "collection_date", "created_at", "updated_at"]

    def get_derived_units_count(self, obj):
        return obj.derived_units.count()

    def get_tti_status(self, obj):
        units = list(obj.derived_units.select_related("tti_test").all())
        if not units:
            return "PENDING_COMPONENT"
        if any(u.status == UnitStatus.DISCARDED_BIOHAZARD for u in units):
            return "REACTIVE_DISCARDED"
        tti_records = [getattr(u, "tti_test", None) for u in units]
        if any(t is not None and not t.is_cleared_safe for t in tti_records):
            return "REACTIVE_OR_UNSAFE"
        if all(t is not None and t.is_cleared_safe for t in tti_records):
            return "CLEARED_SAFE"
        return "QUARANTINE_PENDING"
