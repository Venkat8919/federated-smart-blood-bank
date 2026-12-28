"""
Donor Profiles, Health Screenings & Deferral Management
"""

from decimal import Decimal
from django.db import models
from django.conf import settings
from django.core.validators import MinValueValidator
from common.models import TimeStampedUUIDModel, BloodGroup


class Donor(TimeStampedUUIDModel):
    """
    Registered voluntary or replacement blood donor profile.
    """
    user = models.OneToOneField(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="donor_profile",
        help_text="Optional linked portal user account."
    )
    registered_bank = models.ForeignKey(
        "hospitals.BloodBank",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="registered_donors",
        help_text="Primary blood bank managing this donor profile (nullable for legacy/self-registered donors)."
    )
    first_name = models.CharField(max_length=100)
    last_name = models.CharField(max_length=100)
    national_id = models.CharField(max_length=50, unique=True, help_text="National identification code.")
    date_of_birth = models.DateField()
    gender = models.CharField(max_length=20)
    blood_group = models.CharField(max_length=20, choices=BloodGroup.choices)
    last_donation_date = models.DateField(null=True, blank=True)
    is_permanently_deferred = models.BooleanField(
        default=False,
        help_text="Set true if donor tested positive for TTI or has medical disqualification."
    )
    deferral_reason = models.TextField(blank=True, null=True)

    class Meta:
        ordering = ["last_name", "first_name"]
        indexes = [
            models.Index(fields=["blood_group", "is_permanently_deferred"]),
        ]

    def __str__(self):
        return f"{self.first_name} {self.last_name} ({self.get_blood_group_display()})"


class HealthScreening(TimeStampedUUIDModel):
    """
    Pre-donation medical screening vitals and questionnaire evaluation.
    """
    donor = models.ForeignKey(
        Donor,
        on_delete=models.CASCADE,
        related_name="screenings"
    )
    screened_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        related_name="conducted_screenings"
    )
    screening_date = models.DateTimeField(auto_now_add=True)
    weight_kg = models.DecimalField(
        max_digits=5,
        decimal_places=2,
        validators=[MinValueValidator(Decimal("45.0"))],
        help_text="Donor weight (minimum 45 kg required)."
    )
    hemoglobin_g_dl = models.DecimalField(
        max_digits=4,
        decimal_places=2,
        validators=[MinValueValidator(Decimal("12.0"))],
        help_text="Hemoglobin level in g/dL (minimum 12.0 g/dL required)."
    )
    systolic_bp = models.PositiveIntegerField(help_text="Systolic blood pressure (mmHg).")
    diastolic_bp = models.PositiveIntegerField(help_text="Diastolic blood pressure (mmHg).")
    pulse_rate = models.PositiveIntegerField(help_text="Pulse rate (beats per minute).")
    is_eligible = models.BooleanField(help_text="Medical officer sign-off on eligibility.")
    notes = models.TextField(blank=True, null=True)

    class Meta:
        ordering = ["-screening_date"]

    def __str__(self):
        status = "Eligible" if self.is_eligible else "Deferred"
        return f"Screening for {self.donor} on {self.screening_date.strftime('%Y-%m-%d')} - {status}"


class AppointmentStatus(models.TextChoices):
    REQUESTED = "REQUESTED", "Requested"
    CONFIRMED = "CONFIRMED", "Confirmed"
    REJECTED = "REJECTED", "Rejected"
    CANCELLED = "CANCELLED", "Cancelled"
    COMPLETED = "COMPLETED", "Completed"


class DonationAppointment(TimeStampedUUIDModel):
    """
    Donor self-service appointment request against a blood bank or camp.
    """
    donor = models.ForeignKey(
        Donor,
        on_delete=models.CASCADE,
        related_name="appointments",
    )
    blood_bank = models.ForeignKey(
        "hospitals.BloodBank",
        on_delete=models.PROTECT,
        related_name="appointments",
    )
    camp = models.ForeignKey(
        "donations.DonationCamp",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="appointments",
    )
    scheduled_date = models.DateField(db_index=True)
    preferred_slot = models.CharField(max_length=40, default="09:00-11:00")
    status = models.CharField(
        max_length=20,
        choices=AppointmentStatus.choices,
        default=AppointmentStatus.REQUESTED,
        db_index=True,
    )
    notes = models.TextField(blank=True, default="")
    rejection_reason = models.TextField(blank=True, default="")
    reviewed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="reviewed_appointments",
    )
    reviewed_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-scheduled_date", "-created_at"]
        indexes = [
            models.Index(fields=["blood_bank", "status", "scheduled_date"]),
            models.Index(fields=["donor", "status"]),
        ]

    def __str__(self):
        return f"Appt {self.donor} @ {self.blood_bank.name} on {self.scheduled_date} [{self.status}]"
