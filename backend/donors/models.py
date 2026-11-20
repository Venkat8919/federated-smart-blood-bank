"""
Donor Profiles, Health Screenings & Deferral Management
"""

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
        validators=[MinValueValidator(45.0)],
        help_text="Donor weight (minimum 45 kg required)."
    )
    hemoglobin_g_dl = models.DecimalField(
        max_digits=4,
        decimal_places=2,
        validators=[MinValueValidator(12.0)],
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
