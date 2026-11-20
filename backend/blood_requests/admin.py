"""
Admin registration for BloodRequisition, RequisitionItem, and FulfillmentLog
"""

from django.contrib import admin
from blood_requests.models import BloodRequisition, RequisitionItem, FulfillmentLog


class RequisitionItemInline(admin.TabularInline):
    model = RequisitionItem
    extra = 1


@admin.register(BloodRequisition)
class BloodRequisitionAdmin(admin.ModelAdmin):
    list_display = ("requisition_number", "hospital", "target_blood_bank", "urgency", "status", "required_by", "created_at")
    list_filter = ("urgency", "status", "target_blood_bank")
    search_fields = ("requisition_number", "hospital__name", "patient_token")
    inlines = [RequisitionItemInline]


@admin.register(RequisitionItem)
class RequisitionItemAdmin(admin.ModelAdmin):
    list_display = ("requisition", "blood_group", "component_type", "units_requested", "units_allocated")
    list_filter = ("blood_group", "component_type")


@admin.register(FulfillmentLog)
class FulfillmentLogAdmin(admin.ModelAdmin):
    list_display = ("requisition_item", "blood_unit", "allocated_by", "allocated_at")
    readonly_fields = ("allocated_at",)
