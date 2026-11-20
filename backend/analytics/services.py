"""
Business logic services for computing operational metrics and analytics snapshots.
"""

from datetime import date
from django.db.models import Sum, Count
from inventory.models import BloodUnit
from blood_transfers.models import TransferRequest
from analytics.models import InventoryAuditSummary, TransferMetric
from common.models import UnitStatus, TransferStatus


class AnalyticsService:
    @staticmethod
    def get_dashboard_overview(blood_bank=None) -> dict:
        """
        Computes high-level overview metrics across stock, active requisitions, and transfers.
        """
        unit_qs = BloodUnit.objects.all()
        transfer_qs = TransferRequest.objects.all()

        if blood_bank:
            unit_qs = unit_qs.filter(blood_bank=blood_bank)
            transfer_qs = transfer_qs.filter(supplying_bank=blood_bank)

        available_count = unit_qs.filter(status=UnitStatus.AVAILABLE).count()
        quarantine_count = unit_qs.filter(status=UnitStatus.QUARANTINE).count()
        reserved_count = unit_qs.filter(status=UnitStatus.RESERVED).count()
        transferred_count = unit_qs.filter(status=UnitStatus.TRANSFERRED).count()

        return {
            "total_available_units": available_count,
            "units_in_quarantine": quarantine_count,
            "units_reserved": reserved_count,
            "units_transferred": transferred_count,
            "pending_transfer_requests": transfer_qs.filter(status=TransferStatus.REQUESTED).count(),
        }
