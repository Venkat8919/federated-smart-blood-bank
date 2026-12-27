"""
Admin registration for Inventory, Components, Testing, Real-Time Stock, and Discard Logs
"""

from django.contrib import admin
from inventory.models import (
    BloodType, BloodComponentType, BloodUnit, BloodInventory,
    InfectiousTestRecord, InventoryAuditLog, DiscardLog
)


@admin.register(BloodType)
class BloodTypeAdmin(admin.ModelAdmin):
    list_display = ("group", "abo_type", "rh_factor")
    search_fields = ("group",)


@admin.register(BloodComponentType)
class BloodComponentTypeAdmin(admin.ModelAdmin):
    list_display = ("code", "name", "shelf_life_days", "storage_temp_min", "storage_temp_max", "requires_agitation")
    list_filter = ("requires_agitation",)


@admin.register(BloodInventory)
class BloodInventoryAdmin(admin.ModelAdmin):
    list_display = ("blood_bank", "blood_group", "component_type", "available_units", "reserved_units", "quarantine_units", "total_units")
    list_filter = ("blood_bank", "blood_group", "component_type")
    readonly_fields = ("created_at", "updated_at")


class InfectiousTestRecordInline(admin.StackedInline):
    model = InfectiousTestRecord
    extra = 0
    readonly_fields = ("overall_safe", "tested_at")


class InventoryAuditLogInline(admin.TabularInline):
    model = InventoryAuditLog
    extra = 0
    readonly_fields = ("performed_by", "action", "previous_status", "new_status", "reason", "created_at")


@admin.register(BloodUnit)
class BloodUnitAdmin(admin.ModelAdmin):
    list_display = ("unit_barcode", "blood_group", "component_type", "blood_bank", "status", "collection_date", "expiry_date")
    list_filter = ("blood_group", "component_type", "status", "blood_bank")
    search_fields = ("unit_barcode", "blood_bank__name")
    inlines = [InfectiousTestRecordInline, InventoryAuditLogInline]


@admin.register(InfectiousTestRecord)
class InfectiousTestRecordAdmin(admin.ModelAdmin):
    list_display = ("blood_unit", "overall_safe", "hiv_test", "hbsag_test", "hcv_test", "syphilis_test", "malaria_test", "tested_by")
    list_filter = ("overall_safe", "hiv_test", "hbsag_test")
    search_fields = ("blood_unit__unit_barcode", "tested_by__username")
    readonly_fields = ("overall_safe", "tested_at")


@admin.register(InventoryAuditLog)
class InventoryAuditLogAdmin(admin.ModelAdmin):
    list_display = ("blood_unit", "action", "previous_status", "new_status", "performed_by", "created_at")
    list_filter = ("new_status", "action", "created_at")
    search_fields = ("blood_unit__unit_barcode", "performed_by__username")
    readonly_fields = ("created_at", "updated_at")


@admin.register(DiscardLog)
class DiscardLogAdmin(admin.ModelAdmin):
    list_display = ("blood_unit", "reason", "disposal_method", "discarded_by", "discard_timestamp")
    list_filter = ("reason", "discard_timestamp")
    search_fields = ("blood_unit__unit_barcode", "reason")
