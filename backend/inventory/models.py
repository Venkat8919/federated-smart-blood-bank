"""
Blood Inventory, Component Separation, TTI Screening & Lifecycle Logs
"""

from datetime import datetime, timezone
from django.core.exceptions import ValidationError
from django.db import models
from django.conf import settings
from common.models import (
    TimeStampedUUIDModel, BloodGroup, ComponentType,
    UnitStatus, TestResult
)


MANDATORY_TTI_FIELDS = (
    "hiv_test",
    "hbsag_test",
    "hcv_test",
    "syphilis_test",
    "malaria_test",
)

POSITIVE_TTI_RESULTS = (
    TestResult.REACTIVE,
    TestResult.CONFIRMED_POSITIVE,
)

# Single source of truth for ORM queries selecting TTI-cleared blood units.
# Requires a present InfectiousTestRecord with overall_safe=True AND every
# mandatory marker explicitly confirmed NON_REACTIVE (fail-closed).
CLEARED_TTI_QUERY = models.Q(
    tti_test__isnull=False,
    tti_test__overall_safe=True,
    tti_test__hiv_test=TestResult.NON_REACTIVE,
    tti_test__hbsag_test=TestResult.NON_REACTIVE,
    tti_test__hcv_test=TestResult.NON_REACTIVE,
    tti_test__syphilis_test=TestResult.NON_REACTIVE,
    tti_test__malaria_test=TestResult.NON_REACTIVE,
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
    def is_tti_cleared(self) -> bool:
        try:
            tti_record = self.tti_test
        except InfectiousTestRecord.DoesNotExist:
            return False
        return tti_record is not None and tti_record.is_cleared_safe

    @property
    def is_allocatable(self) -> bool:
        return (
            self.status == UnitStatus.AVAILABLE
            and not self.is_expired
            and self.is_tti_cleared
        )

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

    @property
    def has_reactive_marker(self) -> bool:
        return any(
            getattr(self, field, None) in POSITIVE_TTI_RESULTS
            for field in MANDATORY_TTI_FIELDS
        )

    @property
    def all_markers_non_reactive(self) -> bool:
        return all(
            getattr(self, field, None) == TestResult.NON_REACTIVE
            for field in MANDATORY_TTI_FIELDS
        )

    @property
    def is_cleared_safe(self) -> bool:
        return bool(self.overall_safe) and self.all_markers_non_reactive

    def get_downgraded_markers(self, existing_record) -> list[str]:
        downgraded = []
        for field in MANDATORY_TTI_FIELDS:
            prev_val = getattr(existing_record, field, None)
            new_val = getattr(self, field, None)
            if prev_val == TestResult.CONFIRMED_POSITIVE and new_val != TestResult.CONFIRMED_POSITIVE:
                downgraded.append(f"{field}: {prev_val} -> {new_val}")
            elif prev_val == TestResult.REACTIVE and new_val not in POSITIVE_TTI_RESULTS:
                downgraded.append(f"{field}: {prev_val} -> {new_val}")
        return downgraded

    def clean(self):
        invalid_markers = {
            field: getattr(self, field, None)
            for field in MANDATORY_TTI_FIELDS
            if not isinstance(getattr(self, field, None), str)
            or getattr(self, field, None) not in TestResult.values
        }
        if invalid_markers:
            raise ValidationError(
                f"Invalid TTI test result value(s): {invalid_markers}. "
                f"Valid choices: {list(TestResult.values)}"
            )
        if not self._state.adding and self.pk:
            existing = type(self).objects.filter(pk=self.pk).first()
            if existing:
                downgraded = self.get_downgraded_markers(existing)
                if downgraded:
                    raise ValidationError(
                        f"Cannot downgrade prior reactive/positive TTI result(s): {', '.join(downgraded)}."
                    )
        if not self.all_markers_non_reactive:
            self.overall_safe = False

    def save(self, *args, **kwargs):
        if not self._state.adding and self.pk:
            existing = type(self).objects.filter(pk=self.pk).first()
            if existing:
                downgraded = self.get_downgraded_markers(existing)
                if downgraded:
                    raise ValidationError(
                        f"Cannot downgrade prior reactive/positive TTI result(s): {', '.join(downgraded)}."
                    )
        if not self.all_markers_non_reactive:
            self.overall_safe = False
            update_fields = kwargs.get("update_fields")
            if update_fields is not None and "overall_safe" not in update_fields:
                kwargs["update_fields"] = list(update_fields) + ["overall_safe"]
        super().save(*args, **kwargs)

    def __str__(self):
        verdict = "PASSED SAFE" if self.is_cleared_safe else "UNSAFE / PENDING"
        return f"TTI Panel for {self.blood_unit.unit_barcode}: {verdict}"


class InventoryAuditLog(TimeStampedUUIDModel):
    """
    Tamper-evident audit trail for every state change of a blood unit.
    """
    blood_unit = models.ForeignKey(
        BloodUnit,
        on_delete=models.PROTECT,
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
        on_delete=models.PROTECT,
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
