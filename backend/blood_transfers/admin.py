"""
Admin registration for Inter-Bank Sharing, Locations, Shortages, Transfers, Approvals, and Dispatches.
"""

from django.contrib import admin
from blood_transfers.models import (
    BloodBankLocation, ShortageReport, SurplusListing,
    BloodTransfer, TransferRequest, BloodTransferItem, TransferApproval,
    TransferRecommendation, TransferDispatch, ColdChainLog
)


@admin.register(BloodBankLocation)
class BloodBankLocationAdmin(admin.ModelAdmin):
    list_display = ("blood_bank", "city", "state", "service_radius_km", "max_transit_time_hours", "is_interbank_sharing_enabled")
    list_filter = ("city", "state", "is_interbank_sharing_enabled")
    search_fields = ("blood_bank__name", "city", "postal_code")


@admin.register(ShortageReport)
class ShortageReportAdmin(admin.ModelAdmin):
    list_display = ("report_number", "blood_bank", "blood_group", "component_type", "units_needed", "urgency", "is_active", "created_at")
    list_filter = ("blood_group", "urgency", "is_active")
    search_fields = ("report_number", "blood_bank__name")


@admin.register(SurplusListing)
class SurplusListingAdmin(admin.ModelAdmin):
    list_display = ("blood_bank", "blood_group", "component_type", "quantity_available", "earliest_expiry", "is_active")
    list_filter = ("blood_group", "component_type", "is_active")


class BloodTransferItemInline(admin.TabularInline):
    model = BloodTransferItem
    extra = 0
    readonly_fields = ("blood_unit", "status", "created_at")


class TransferApprovalInline(admin.TabularInline):
    model = TransferApproval
    extra = 0
    readonly_fields = ("approver", "stage", "decision", "digital_signature_hash", "approved_at")


class TransferRecommendationInline(admin.StackedInline):
    model = TransferRecommendation
    extra = 0
    readonly_fields = ("distance_km", "estimated_transit_hours", "compatibility_score", "shelf_life_margin_hours", "composite_tfi_score")


@admin.register(TransferRequest)
class BloodTransferAdmin(admin.ModelAdmin):
    list_display = ("request_number", "requesting_bank", "supplying_bank", "blood_group", "units_requested", "units_approved", "priority", "status", "created_at")
    list_filter = ("status", "priority", "blood_group")
    search_fields = ("request_number", "requesting_bank__name", "supplying_bank__name")
    inlines = [TransferRecommendationInline, BloodTransferItemInline, TransferApprovalInline]


class ColdChainLogInLine(admin.TabularInline):
    model = ColdChainLog
    extra = 0
    readonly_fields = ("logged_at",)


@admin.register(TransferDispatch)
class TransferDispatchAdmin(admin.ModelAdmin):
    list_display = ("shipping_container_code", "transfer_request", "courier_service_name", "dispatch_temperature", "arrival_temperature", "is_cold_chain_breached")
    list_filter = ("is_cold_chain_breached", "dispatched_at")
    inlines = [ColdChainLogInLine]
