"""
Admin registration for DonationCamp and DonationRecord
"""

from django.contrib import admin
from donations.models import DonationCamp, DonationRecord


@admin.register(DonationCamp)
class DonationCampAdmin(admin.ModelAdmin):
    list_display = ("camp_name", "blood_bank", "start_date", "end_date", "target_units", "is_completed")
    list_filter = ("is_completed", "start_date")
    search_fields = ("camp_name", "organized_by", "blood_bank__name")


@admin.register(DonationRecord)
class DonationRecordAdmin(admin.ModelAdmin):
    list_display = ("donation_number", "donor", "blood_bank", "volume_ml", "donation_type", "collection_date")
    list_filter = ("donation_type", "collection_date", "blood_bank")
    search_fields = ("donation_number", "donor__first_name", "donor__last_name", "donor__national_id")
    readonly_fields = ("collection_date",)
