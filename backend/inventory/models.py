"""
Blood Inventory, Component Separation, TTI Screening & Lifecycle Logs
"""

from datetime import datetime, timezone
from django.db import models
from django.conf import settings
from common.models import (
    TimeStampedUUIDModel, BloodGroup, ComponentType,
    UnitStatus, TestResult
)


class BloodType(models.Model):
    """
    ABO/Rh Blood Type reference entity with biological compatibility mappings.
    """
    group = models.CharField(max_length=20, choices=BloodGroup.choices, unique=True)
    abo_type = models.CharField(max_length=5, help_text="A, B, AB, or O")
    rh_factor = models.CharField(max_length=10, help_text="POSITIVE or NEGATIVE")
    can_donate_prbc_to = models.JSONField(default=list, help_text="Compatible PRBC recipient blood groups.")
    can_receive_prbc_from = models.JSONField(default=list, help_text="Compatible PRBC donor blood groups.")
    can_donate_plasma_to = models.JSONField(default=list, help_text="Compatible Plasma/FFP recipient blood groups.")
    can_receive_plasma_from = models.JSONField(default=list, help_text="Compatible Plasma/FFP donor blood groups.")

    class Meta:
        ordering = ["group"]

    def __str__(self):
        return self.get_group_display()


class BloodComponentType(models.Model):
    """
    Standard biological specifications and shelf-life policies for blood components.
    """
    code = models.CharField(
        max_length=40,
        choices=ComponentType.choices,
        unique=True,
        help_text="Canonical component type enum."
    )
    name = models.CharField(max_length=100)
    shelf_life_days = models.PositiveIntegerField(help_text="Days before expiration.")
    storage_temp_min = models.DecimalField(max_digits=5, decimal_places=2, help_text="Min storage temp in °C.")
    storage_temp_max = models.DecimalField(max_digits=5, decimal_places=2, help_text="Max storage temp in °C.")
    requires_agitation = models.BooleanField(default=False, help_text="True for Platelets.")

    class Meta:
        ordering = ["name"]

    def __str__(self):
        return f"{self.name} ({self.shelf_life_days}d shelf-life)"


# Model Alias
BloodComponent = BloodComponentType


class BloodUnit(TimeStampedUUIDModel):
    """
    An individual physical bag of blood or derived component.
    Tracked independently with unique barcode and strict lifecycle state machine.
    """
    unit_barcode = models.CharField(
        max_length=64,
        unique=True,
        help_text="ISBT-128 or standardized barcode ID on the bag."
    )
    donation_record = models.ForeignKey(
        "donations.DonationRecord",
        on_delete=models.PROTECT,
        related_name="derived_units"
    )
    blood_bank = models.ForeignKey(
        "hospitals.BloodBank",
        on_delete=models.PROTECT,
        related_name="inventory_units"
    )
    component_type = models.ForeignKey(
        BloodComponentType,
        on_delete=models.PROTECT,
        related_name="units"
    )
    blood_group = models.CharField(max_length=20, choices=BloodGroup.choices)
    volume_ml = models.PositiveIntegerField(help_text="Volume in mL.")
    storage_unit = models.ForeignKey(
        "hospitals.StorageUnit",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="stored_units"
    )
    status = models.CharField(
        max_length=30,
        choices=UnitStatus.choices,
        default=UnitStatus.COLLECTED,
        db_index=True
    )
    collection_date = models.DateTimeField()
    expiry_date = models.DateTimeField(db_index=True)

    class Meta:
        ordering = ["expiry_date"]
        indexes = [
            models.Index(fields=["blood_bank", "status"]),
            models.Index(fields=["blood_group", "component_type", "status"]),
            models.Index(fields=["expiry_date", "status"]),
        ]

    @property
    def is_expired(self) -> bool:
        return self.expiry_date <= datetime.now(timezone.utc)

    @property
    def is_allocatable(self) -> bool:
        return self.status == UnitStatus.AVAILABLE and not self.is_expired

    def __str__(self):
        return f"{self.unit_barcode} | {self.get_blood_group_display()} {self.component_type.name} [{self.get_status_display()}]"


class BloodInventory(TimeStampedUUIDModel):
    """
    Real-time inventory levels aggregated per blood bank, blood group, and component.
    Updated atomically upon unit status transitions for sub-millisecond stock queries.
    """
    blood_bank = models.ForeignKey(
        "hospitals.BloodBank",
        on_delete=models.CASCADE,
        related_name="inventory_aggregates"
    )
    blood_group = models.CharField(max_length=20, choices=BloodGroup.choices)
    component_type = models.ForeignKey(
        BloodComponentType,
        on_delete=models.PROTECT,
        related_name="inventory_aggregates"
    )
    available_units = models.PositiveIntegerField(default=0)
    reserved_units = models.PositiveIntegerField(default=0)
    quarantine_units = models.PositiveIntegerField(default=0)
    expired_units = models.PositiveIntegerField(default=0)
    total_units = models.PositiveIntegerField(default=0)

    class Meta:
        unique_together = ("blood_bank", "blood_group", "component_type")
        ordering = ["blood_bank", "blood_group", "component_type"]
        indexes = [
            models.Index(fields=["blood_bank", "blood_group", "component_type"]),
        ]

    def __str__(self):
        return f"{self.blood_bank.name} - {self.get_blood_group_display()} {self.component_type.name}: {self.available_units} Available"


class InfectiousTestRecord(TimeStampedUUIDModel):
    """
    Mandatory Transfusion-Transmissible Infection (TTI) lab screening panel.
    """
    blood_unit = models.OneToOneField(
        BloodUnit,
        on_delete=models.CASCADE,
        related_name="tti_test"
    )
    tested_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        related_name="certified_tests"
    )
    hiv_test = models.CharField(max_length=30, choices=TestResult.choices, default=TestResult.PENDING)
    hbsag_test = models.CharField(max_length=30, choices=TestResult.choices, default=TestResult.PENDING)
    hcv_test = models.CharField(max_length=30, choices=TestResult.choices, default=TestResult.PENDING)
    syphilis_test = models.CharField(max_length=30, choices=TestResult.choices, default=TestResult.PENDING)
    malaria_test = models.CharField(max_length=30, choices=TestResult.choices, default=TestResult.PENDING)
    overall_safe = models.BooleanField(
        default=False,
        help_text="True ONLY when all 5 tests are confirmed NON_REACTIVE."
    )
    tested_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        verdict = "PASSED SAFE" if self.overall_safe else "UNSAFE / PENDING"
        return f"TTI Panel for {self.blood_unit.unit_barcode}: {verdict}"


class InventoryAuditLog(TimeStampedUUIDModel):
    """
    Tamper-evident audit trail for every state change of a blood unit.
    """
    blood_unit = models.ForeignKey(
        BloodUnit,
        on_delete=models.CASCADE,
        related_name="audit_logs"
    )
    performed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True
    )
    action = models.CharField(max_length=100)
    previous_status = models.CharField(max_length=30, choices=UnitStatus.choices)
    new_status = models.CharField(max_length=30, choices=UnitStatus.choices)
    reason = models.TextField(blank=True, null=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        return f"{self.blood_unit.unit_barcode}: {self.previous_status} -> {self.new_status}"


# Model Alias
AuditLog = InventoryAuditLog


class DiscardLog(TimeStampedUUIDModel):
    """
    Regulatory log for destroyed biohazards or expired units.
    """
    blood_unit = models.OneToOneField(
        BloodUnit,
        on_delete=models.CASCADE,
        related_name="discard_record"
    )
    discarded_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True
    )
    reason = models.CharField(max_length=100)
    disposal_method = models.CharField(max_length=100, default="INCINERATION_BIOHAZARD")
    discard_timestamp = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f"Discarded {self.blood_unit.unit_barcode}: {self.reason}"
