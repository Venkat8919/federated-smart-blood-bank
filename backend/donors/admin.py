"""
Admin registration for Donor and HealthScreening
"""

from django.contrib import admin
from donors.models import Donor, HealthScreening


class HealthScreeningInline(admin.TabularInline):
    model = HealthScreening
    extra = 0
    readonly_fields = ("screening_date",)


@admin.register(Donor)
class DonorAdmin(admin.ModelAdmin):
    list_display = ("first_name", "last_name", "blood_group", "national_id", "last_donation_date", "is_permanently_deferred")
    list_filter = ("blood_group", "is_permanently_deferred")
    search_fields = ("first_name", "last_name", "national_id")
    inlines = [HealthScreeningInline]


@admin.register(HealthScreening)
class HealthScreeningAdmin(admin.ModelAdmin):
    list_display = ("donor", "screening_date", "weight_kg", "hemoglobin_g_dl", "is_eligible", "screened_by")
    list_filter = ("is_eligible", "screening_date")
    search_fields = ("donor__first_name", "donor__last_name", "donor__national_id")
