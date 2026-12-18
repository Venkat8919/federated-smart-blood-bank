"""
Business logic services for phlebotomy and donation tracking.
"""

from datetime import date
from django.core.exceptions import ValidationError
from django.db import transaction
from donations.models import DonationRecord
from donors.services import DonorService


class DonationService:
    @staticmethod
    @transaction.atomic
    def process_phlebotomy_intake(donor, blood_bank, phlebotomist, volume_ml, donation_number, camp=None, donation_type="VOLUNTARY"):
        """
        Validates donor eligibility, records a donation, and updates the donor's last_donation_date.
        """
        eligibility = DonorService.check_donation_eligibility(donor)
        if not eligibility["is_eligible"]:
            raise ValidationError(f"Donor is not eligible to donate: {eligibility['reason']}")

        record = DonationRecord.objects.create(
            donation_number=donation_number,
            donor=donor,
            blood_bank=blood_bank,
            camp=camp,
            phlebotomist=phlebotomist,
            volume_ml=volume_ml,
            donation_type=donation_type
        )
        donor.last_donation_date = date.today()
        donor.save(update_fields=["last_donation_date", "updated_at"])
        return record
