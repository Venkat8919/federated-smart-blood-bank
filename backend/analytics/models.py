"""
Analytics Aggregates, Operational Reporting & Metrics
"""

from django.db import models
from common.models import TimeStampedUUIDModel


class InventoryAuditSummary(TimeStampedUUIDModel):
    """
    Daily aggregated summary of stock levels and throughput per blood bank.
    """
    blood_bank = models.ForeignKey(
        "hospitals.BloodBank",
        on_delete=models.CASCADE,
        related_name="daily_analytics"
    )
    date = models.DateField(db_index=True)
    total_units_in_stock = models.PositiveIntegerField(default=0)
    units_collected = models.PositiveIntegerField(default=0)
    units_issued = models.PositiveIntegerField(default=0)
    units_expired = models.PositiveIntegerField(default=0)
    units_transferred = models.PositiveIntegerField(default=0)

    class Meta:
        ordering = ["-date"]
        unique_together = ("blood_bank", "date")

    def __str__(self):
        return f"{self.blood_bank.name} on {self.date}: {self.total_units_in_stock} units"


class TransferMetric(TimeStampedUUIDModel):
    """
    Consortium-wide daily inter-bank blood transfer statistics and safety indicators.
    """
    date = models.DateField(unique=True, db_index=True)
    total_transfers_completed = models.PositiveIntegerField(default=0)
    units_moved = models.PositiveIntegerField(default=0)
    average_transit_hours = models.DecimalField(max_digits=4, decimal_places=2, default=0.0)
    cold_chain_breaches_detected = models.PositiveIntegerField(default=0)
    estimated_wastage_prevented_units = models.PositiveIntegerField(default=0)

    class Meta:
        ordering = ["-date"]

    def __str__(self):
        return f"Consortium Metrics for {self.date}: {self.units_moved} units transferred"
