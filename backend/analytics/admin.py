"""
Admin registration for Analytics Summaries and Transfer Metrics
"""

from django.contrib import admin
from analytics.models import (
    FederatedClientProcess,
    FederatedExperimentConfig,
    InventoryAuditSummary,
    TransferMetric,
)


@admin.register(InventoryAuditSummary)
class InventoryAuditSummaryAdmin(admin.ModelAdmin):
    list_display = ("blood_bank", "date", "total_units_in_stock", "units_collected", "units_issued", "units_transferred")
    list_filter = ("date", "blood_bank")


@admin.register(TransferMetric)
class TransferMetricAdmin(admin.ModelAdmin):
    list_display = ("date", "total_transfers_completed", "units_moved", "average_transit_hours", "cold_chain_breaches_detected")
    list_filter = ("date",)


@admin.register(FederatedExperimentConfig)
class FederatedExperimentConfigAdmin(admin.ModelAdmin):
    list_display = ("name", "model_type", "aggregation_mode", "status", "current_round", "num_rounds", "server_pid")
    list_filter = ("status", "aggregation_mode", "model_type")


@admin.register(FederatedClientProcess)
class FederatedClientProcessAdmin(admin.ModelAdmin):
    list_display = ("experiment", "bank_id", "status", "pid", "exit_code")
    list_filter = ("status", "bank_id")
