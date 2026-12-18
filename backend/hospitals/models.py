"""
Hospital and Blood Bank Facilities & Storage Assets
"""

from django.db import models
from django.core.validators import MinValueValidator, MaxValueValidator
from common.models import TimeStampedUUIDModel


class BloodBank(TimeStampedUUIDModel):
    """
    Licensed Blood Bank center profile with location and contact metadata.
    """
    name = models.CharField(max_length=255, help_text="Official name of the blood center.")
    license_number = models.CharField(max_length=100, unique=True, help_text="Regulatory license code.")
    contact_email = models.EmailField(help_text="24/7 operational email address.")
    contact_phone = models.CharField(max_length=30, help_text="Emergency hotline number.")
    address_line = models.TextField(help_text="Physical facility address.")
    city = models.CharField(max_length=100)
    state = models.CharField(max_length=100)
    postal_code = models.CharField(max_length=20)
    latitude = models.DecimalField(max_digits=9, decimal_places=6, help_text="Latitude coordinate for routing.")
    longitude = models.DecimalField(max_digits=9, decimal_places=6, help_text="Longitude coordinate for routing.")
    is_active = models.BooleanField(default=True)

    class Meta:
        ordering = ["name"]
        indexes = [
            models.Index(fields=["city", "is_active"]),
        ]

    def __str__(self):
        return f"{self.name} ({self.city})"


class Hospital(TimeStampedUUIDModel):
    """
    Registered client hospital that requisitions blood units.
    """
    name = models.CharField(max_length=255, help_text="Hospital name.")
    license_number = models.CharField(max_length=100, unique=True, help_text="Accreditation ID.")
    trauma_level = models.PositiveSmallIntegerField(
        default=2,
        validators=[MinValueValidator(1), MaxValueValidator(4)],
        help_text="Trauma Center Level: 1 (Comprehensive) to 4 (Basic)."
    )
    latitude = models.DecimalField(max_digits=9, decimal_places=6)
    longitude = models.DecimalField(max_digits=9, decimal_places=6)
    contact_phone = models.CharField(max_length=30)
    address_line = models.TextField(blank=True, null=True)
    is_active = models.BooleanField(default=True)

    class Meta:
        ordering = ["name"]

    def __str__(self):
        return f"{self.name} (Trauma Level {self.trauma_level})"


class StorageUnit(TimeStampedUUIDModel):
    """
    Physical cold-storage assets within a blood bank (e.g. walk-in coolers, platelet agitators).
    """
    blood_bank = models.ForeignKey(
        BloodBank,
        on_delete=models.CASCADE,
        related_name="storage_units"
    )
    unit_name = models.CharField(max_length=100, help_text="E.g., Walk-in Cooler 01, Deep Freezer A.")
    target_temp_min = models.DecimalField(max_digits=5, decimal_places=2, help_text="Min permissible temp in °C.")
    target_temp_max = models.DecimalField(max_digits=5, decimal_places=2, help_text="Max permissible temp in °C.")
    capacity_units = models.PositiveIntegerField(help_text="Maximum standard blood bags capacity.")
    is_operational = models.BooleanField(default=True)

    class Meta:
        ordering = ["blood_bank", "unit_name"]

    def __str__(self):
        return f"{self.blood_bank.name} - {self.unit_name} ({self.target_temp_min}°C to {self.target_temp_max}°C)"


class StorageTemperatureLog(TimeStampedUUIDModel):
    """
    Cold-chain temperature reading recorded against a physical storage unit.
    Readings outside [target_temp_min, target_temp_max] are flagged as excursions.
    """
    storage_unit = models.ForeignKey(
        StorageUnit,
        on_delete=models.CASCADE,
        related_name="temperature_logs",
    )
    recorded_by = models.ForeignKey(
        "users.CustomUser",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="storage_temperature_logs",
    )
    temperature_c = models.DecimalField(max_digits=5, decimal_places=2)
    is_excursion = models.BooleanField(default=False, db_index=True)
    notes = models.TextField(blank=True, default="")
    recorded_at = models.DateTimeField(auto_now_add=True, db_index=True)

    class Meta:
        ordering = ["-recorded_at"]
        indexes = [
            models.Index(fields=["storage_unit", "is_excursion"]),
        ]

    def __str__(self):
        flag = "EXCURSION" if self.is_excursion else "OK"
        return f"{self.storage_unit.unit_name}: {self.temperature_c}°C [{flag}]"
