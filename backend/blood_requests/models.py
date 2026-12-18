"""
Hospital Blood Requisitions & Triage Allocation Entities
"""

from django.db import models
from django.conf import settings
from common.models import (
    TimeStampedUUIDModel, BloodGroup, UrgencyLevel, RequisitionStatus
)


class BloodRequisition(TimeStampedUUIDModel):
    """
    Clinical blood requisition submitted by client hospital.
    """
    requisition_number = models.CharField(
        max_length=64,
        unique=True,
        help_text="Unique tracking code for requisition."
    )
    hospital = models.ForeignKey(
        "hospitals.Hospital",
        on_delete=models.PROTECT,
        related_name="requisitions"
    )
    target_blood_bank = models.ForeignKey(
        "hospitals.BloodBank",
        on_delete=models.PROTECT,
        related_name="received_requisitions"
    )
    requested_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        related_name="submitted_requisitions"
    )
    patient_token = models.CharField(
        max_length=64,
        help_text="Anonymized token representing patient (GDPR/HIPAA compliance)."
    )
    urgency = models.CharField(
        max_length=30,
        choices=UrgencyLevel.choices,
        default=UrgencyLevel.ROUTINE,
        db_index=True
    )
    status = models.CharField(
        max_length=30,
        choices=RequisitionStatus.choices,
        default=RequisitionStatus.PENDING,
        db_index=True
    )
    required_by = models.DateTimeField(help_text="Clinical deadline when blood is needed.")
    approved_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="approved_requisitions",
    )
    approved_at = models.DateTimeField(null=True, blank=True)
    dispatched_at = models.DateTimeField(null=True, blank=True)
    completed_at = models.DateTimeField(null=True, blank=True)
    rejection_reason = models.TextField(blank=True, default="")
    cancellation_reason = models.TextField(blank=True, default="")
    notes = models.TextField(blank=True, default="")

    class Meta:
        ordering = ["-created_at"]
        indexes = [
            models.Index(fields=["status", "urgency"]),
            models.Index(fields=["target_blood_bank", "status"]),
        ]

    def __str__(self):
        return f"{self.requisition_number} ({self.hospital.name}) - [{self.get_urgency_display()}]"


class RequisitionItem(TimeStampedUUIDModel):
    """
    Line items inside a blood requisition specifying required group and component.
    """
    requisition = models.ForeignKey(
        BloodRequisition,
        on_delete=models.CASCADE,
        related_name="items"
    )
    blood_group = models.CharField(max_length=20, choices=BloodGroup.choices)
    component_type = models.ForeignKey(
        "inventory.BloodComponentType",
        on_delete=models.PROTECT
    )
    units_requested = models.PositiveIntegerField(default=1)
    units_allocated = models.PositiveIntegerField(default=0)

    def __str__(self):
        return f"{self.requisition.requisition_number}: {self.units_requested}x {self.get_blood_group_display()} {self.component_type.name}"


class FulfillmentLog(TimeStampedUUIDModel):
    """
    Tracks the reservation and allocation of specific physical units to a requisition.
    """
    requisition_item = models.ForeignKey(
        RequisitionItem,
        on_delete=models.CASCADE,
        related_name="fulfillments"
    )
    blood_unit = models.ForeignKey(
        "inventory.BloodUnit",
        on_delete=models.PROTECT,
        related_name="fulfillments"
    )
    allocated_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True
    )
    allocated_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f"Allocated unit {self.blood_unit.unit_barcode} for {self.requisition_item}"


class RequisitionAuditEvent(TimeStampedUUIDModel):
    """
    Immutable audit trail for every requisition lifecycle transition.
    """
    requisition = models.ForeignKey(
        BloodRequisition,
        on_delete=models.CASCADE,
        related_name="audit_events",
    )
    actor = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="requisition_audit_events",
    )
    from_status = models.CharField(max_length=30, blank=True, default="")
    to_status = models.CharField(max_length=30)
    action = models.CharField(max_length=64)
    note = models.TextField(blank=True, default="")

    class Meta:
        ordering = ["-created_at"]
        indexes = [
            models.Index(fields=["requisition", "created_at"]),
        ]

    def __str__(self):
        return f"{self.requisition.requisition_number}: {self.action} ({self.from_status} -> {self.to_status})"


# Model Aliases
BloodRequest = BloodRequisition
BloodRequestItem = RequisitionItem
