"""
Business logic services for facilities and cold-chain capacity validation.
"""

from django.db import transaction
from hospitals.models import BloodBank, Hospital, StorageUnit


class FacilityService:
    @staticmethod
    def get_bank_storage_capacity(blood_bank: BloodBank) -> dict:
        """
        Calculates total vs operational storage capacity across all units in a bank.
        """
        units = blood_bank.storage_units.all()
        total_capacity = sum(u.capacity_units for u in units)
        operational_capacity = sum(u.capacity_units for u in units if u.is_operational)
        return {
            "total_capacity": total_capacity,
            "operational_capacity": operational_capacity,
            "active_units_count": units.filter(is_operational=True).count(),
        }
