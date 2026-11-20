"""
Donation Events, Camps & Phlebotomy Records
"""

from django.db import models
from django.conf import settings
from common.models import TimeStampedUUIDModel


class DonationCamp(TimeStampedUUIDModel):
    """
    Mobile or external blood donation drive hosted by an organization/community.
    """
    blood_bank = models.ForeignKey(
        "hospitals.BloodBank",
        on_delete=models.CASCADE,
        related_name="donation_camps"
    )
    camp_name = models.CharField(max_length=200)
    location_address = models.TextField()
    start_date = models.DateField()
    end_date = models.DateField()
    target_units = models.PositiveIntegerField(default=100)
    organized_by = models.CharField(max_length=200, help_text="Sponsor or community organizer.")
    is_completed = models.BooleanField(default=False)

    class Meta:
        ordering = ["-start_date"]

    def __str__(self):
        return f"{self.camp_name} ({self.start_date})"


class DonationRecord(TimeStampedUUIDModel):
    """
    Individual phlebotomy event linking a screened donor to the collected whole blood unit.
    """
    donation_number = models.CharField(
        max_length=64,
        unique=True,
        help_text="Unique Donation Identification Number (DIN)."
    )
    donor = models.ForeignKey(
        "donors.Donor",
        on_delete=models.PROTECT,
        related_name="donations"
    )
    blood_bank = models.ForeignKey(
        "hospitals.BloodBank",
        on_delete=models.PROTECT,
        related_name="collected_donations"
    )
    camp = models.ForeignKey(
        DonationCamp,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="donations"
    )
    phlebotomist = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        related_name="collected_phlebotomies"
    )
    collection_date = models.DateTimeField(auto_now_add=True)
    volume_ml = models.PositiveIntegerField(
        choices=[(350, "350 mL"), (450, "450 mL")],
        default=450,
        help_text="Volume of blood drawn."
    )
    donation_type = models.CharField(
        max_length=30,
        default="VOLUNTARY",
        choices=[("VOLUNTARY", "Voluntary"), ("REPLACEMENT", "Replacement"), ("AUTOLOGOUS", "Autologous")]
    )

    class Meta:
        ordering = ["-collection_date"]
        indexes = [
            models.Index(fields=["donation_number"]),
            models.Index(fields=["blood_bank", "collection_date"]),
        ]

    def __str__(self):
        return f"DIN: {self.donation_number} - {self.donor} ({self.volume_ml}mL)"


# Model Alias
Donation = DonationRecord
