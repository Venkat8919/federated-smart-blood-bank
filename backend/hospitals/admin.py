"""
Admin registration for BloodBank, Hospital, and StorageUnit
"""

from django.contrib import admin
from hospitals.models import BloodBank, Hospital, StorageUnit


class StorageUnitInline(admin.TabularInline):
    model = StorageUnit
    extra = 1


@admin.register(BloodBank)
class BloodBankAdmin(admin.ModelAdmin):
    list_display = ("name", "license_number", "city", "state", "contact_phone", "is_active")
    list_filter = ("city", "state", "is_active")
    search_fields = ("name", "license_number", "city")
    inlines = [StorageUnitInline]


@admin.register(Hospital)
class HospitalAdmin(admin.ModelAdmin):
    list_display = ("name", "license_number", "trauma_level", "contact_phone", "is_active")
    list_filter = ("trauma_level", "is_active")
    search_fields = ("name", "license_number")


@admin.register(StorageUnit)
class StorageUnitAdmin(admin.ModelAdmin):
    list_display = ("unit_name", "blood_bank", "target_temp_min", "target_temp_max", "capacity_units", "is_operational")
    list_filter = ("is_operational", "blood_bank")
    search_fields = ("unit_name", "blood_bank__name")
