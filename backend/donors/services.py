"""
Business logic services for donor eligibility and screening.
"""

from datetime import date, timedelta
from donors.models import Donor, HealthScreening


class DonorService:
    @staticmethod
    def check_donation_eligibility(donor: Donor) -> dict:
        """
        Validates clinical eligibility rules:
        1. Not permanently deferred
        2. Minimum 56-day gap since last donation
        """
        if donor.is_permanently_deferred:
            return {
                "is_eligible": False,
                "reason": f"Permanently deferred: {donor.deferral_reason}"
            }

        if donor.last_donation_date:
            min_next_date = donor.last_donation_date + timedelta(days=56)
            today = date.today()
            if today < min_next_date:
                days_left = (min_next_date - today).days
                return {
                    "is_eligible": False,
                    "reason": f"Waiting period active. Eligible in {days_left} days (on {min_next_date})."
                }

        return {"is_eligible": True, "reason": "Eligible to donate."}
