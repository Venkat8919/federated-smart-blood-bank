"""
Admin registration for SurplusListing, TransferRequest, Recommendations, and Dispatches
"""

from django.contrib import admin
from blood_transfers.models import (
    SurplusListing, TransferRequest, TransferRecommendation,
    TransferDispatch, ColdChainLog
)


@admin.register(SurplusListing)
class SurplusListingAdmin(admin.ModelAdmin):
    list_display = ("blood_bank", "blood_group", "component_type", "quantity_available", "earliest_expiry", "is_active")
    list_filter = ("blood_group", "component_type", "is_active")


class TransferRecommendationInline(admin.StackedInline):
    model = TransferRecommendation
    extra = 0
    readonly_fields = ("distance_km", "estimated_transit_hours", "compatibility_score", "shelf_life_margin_hours", "composite_tfi_score")


@admin.register(TransferRequest)
class TransferRequestAdmin(admin.ModelAdmin):
    list_display = ("request_number", "requesting_bank", "supplying_bank", "blood_group", "units_requested", "priority", "status", "created_at")
    list_filter = ("status", "priority", "blood_group")
    search_fields = ("request_number", "requesting_bank__name", "supplying_bank__name")
    inlines = [TransferRecommendationInline]


class ColdChainLogInLine(admin.TabularInline):
    model = ColdChainLog
    extra = 0
    readonly_fields = ("logged_at",)


@admin.register(TransferDispatch)
class TransferDispatchAdmin(admin.ModelAdmin):
    list_display = ("shipping_container_code", "transfer_request", "courier_service_name", "dispatch_temperature", "arrival_temperature", "is_cold_chain_breached")
    list_filter = ("is_cold_chain_breached", "dispatched_at")
    inlines = [ColdChainLogInLine]
