"""
Federated Smart Blood Bank - Common Reusable Models & Domain Enums
"""

import uuid
from django.db import models


# ==============================================================================
# Domain Enumerations (Choices)
# ==============================================================================

class BloodGroup(models.TextChoices):
    A_POSITIVE = "A_POSITIVE", "A+"
    A_NEGATIVE = "A_NEGATIVE", "A-"
    B_POSITIVE = "B_POSITIVE", "B+"
    B_NEGATIVE = "B_NEGATIVE", "B-"
    AB_POSITIVE = "AB_POSITIVE", "AB+"
    AB_NEGATIVE = "AB_NEGATIVE", "AB-"
    O_POSITIVE = "O_POSITIVE", "O+"
    O_NEGATIVE = "O_NEGATIVE", "O-"


class ComponentType(models.TextChoices):
    WHOLE_BLOOD = "WHOLE_BLOOD", "Whole Blood"
    PACKED_RED_BLOOD_CELLS = "PACKED_RED_BLOOD_CELLS", "Packed Red Blood Cells (PRBC)"
    FRESH_FROZEN_PLASMA = "FRESH_FROZEN_PLASMA", "Fresh Frozen Plasma (FFP)"
    PLATELET_CONCENTRATE = "PLATELET_CONCENTRATE", "Platelet Concentrate"
    CRYOPRECIPITATE = "CRYOPRECIPITATE", "Cryoprecipitate"


class UnitStatus(models.TextChoices):
    COLLECTED = "COLLECTED", "Collected (Raw)"
    QUARANTINE = "QUARANTINE", "Quarantine (Pending TTI)"
    TESTED_SAFE = "TESTED_SAFE", "Tested Safe"
    AVAILABLE = "AVAILABLE", "Available in Inventory"
    RESERVED = "RESERVED", "Reserved for Requisition"
    IN_TRANSIT = "IN_TRANSIT", "In Transit (Inter-Bank)"
    TRANSFERRED = "TRANSFERRED", "Transferred to Another Bank"
    ISSUED_PATIENT = "ISSUED_PATIENT", "Issued for Transfusion"
    EXPIRED = "EXPIRED", "Expired"
    DISCARDED_BIOHAZARD = "DISCARDED_BIOHAZARD", "Discarded (Biohazard)"


class TestResult(models.TextChoices):
    PENDING = "PENDING", "Pending"
    NON_REACTIVE = "NON_REACTIVE", "Non-Reactive (Negative)"
    REACTIVE = "REACTIVE", "Reactive (Positive)"
    CONFIRMED_POSITIVE = "CONFIRMED_POSITIVE", "Confirmed Positive"
    INDETERMINATE = "INDETERMINATE", "Indeterminate"


class UrgencyLevel(models.TextChoices):
    ROUTINE = "ROUTINE", "Routine Restock"
    URGENT = "URGENT", "Urgent Clinical Need"
    EMERGENCY_CODE_RED = "EMERGENCY_CODE_RED", "Emergency Code Red"


class RequisitionStatus(models.TextChoices):
    PENDING = "PENDING", "Pending Allocation"
    APPROVED = "APPROVED", "Approved"
    PARTIALLY_ALLOCATED = "PARTIALLY_ALLOCATED", "Partially Allocated"
    ALLOCATED = "ALLOCATED", "Fully Allocated"
    DISPATCHED = "DISPATCHED", "Dispatched"
    IN_TRANSIT = "IN_TRANSIT", "In Transit"
    COMPLETED = "COMPLETED", "Completed"
    REJECTED = "REJECTED", "Rejected"
    CANCELLED = "CANCELLED", "Cancelled"


class TransferStatus(models.TextChoices):
    PROPOSED = "PROPOSED", "System Proposed (DSS)"
    REQUESTED = "REQUESTED", "Requested by Medical Officer"
    SUPPLIER_APPROVED = "SUPPLIER_APPROVED", "Supplier Approved & Reserved"
    SUPPLIER_REJECTED = "SUPPLIER_REJECTED", "Supplier Rejected"
    REQUESTER_CONFIRMED = "REQUESTER_CONFIRMED", "Requester Confirmed"
    PACKAGED = "PACKAGED", "Packaged in Cold-Chain Container"
    IN_TRANSIT = "IN_TRANSIT", "In Transit"
    DELIVERED_VERIFIED = "DELIVERED_VERIFIED", "Delivered & Verified"
    REJECTED_ON_ARRIVAL = "REJECTED_ON_ARRIVAL", "Rejected (Cold-Chain/Seal Failure)"
    CANCELLED = "CANCELLED", "Cancelled"


class UserRole(models.TextChoices):
    SYSTEM_ADMIN = "SYSTEM_ADMIN", "System Administrator"
    BANK_ADMIN = "BANK_ADMIN", "Blood Bank Administrator"
    HOSPITAL_STAFF = "HOSPITAL_STAFF", "Hospital Staff"
    BANK_STAFF = "BANK_STAFF", "Blood Bank Staff"
    DONOR = "DONOR", "Registered Blood Donor"
    # Legacy backward-compatibility values
    SUPER_ADMIN = "SUPER_ADMIN", "Super Administrator / Regulator"
    LAB_TECH = "LAB_TECH", "Laboratory Technician"
    HOSPITAL_USER = "HOSPITAL_USER", "Hospital Requisition Staff"


class AlertSeverity(models.TextChoices):
    INFO = "INFO", "Informational"
    WARNING = "WARNING", "Warning"
    CRITICAL = "CRITICAL", "Critical Emergency"


# ==============================================================================
# Abstract Base Models
# ==============================================================================

class UUIDModel(models.Model):
    """
    Abstract base model providing a UUID v4 primary key.
    Prevents sequential enumeration attacks on medical records.
    """
    id = models.UUIDField(
        primary_key=True,
        default=uuid.uuid4,
        editable=False,
        help_text="Universally unique identifier for this record."
    )

    class Meta:
        abstract = True


class TimeStampedModel(models.Model):
    """
    Abstract base model providing created and modified timestamps.
    Essential for auditability and regulatory traceability.
    """
    created_at = models.DateTimeField(
        auto_now_add=True,
        db_index=True,
        help_text="Timestamp when the record was initially created."
    )
    updated_at = models.DateTimeField(
        auto_now=True,
        help_text="Timestamp when the record was last modified."
    )

    class Meta:
        abstract = True


class TimeStampedUUIDModel(UUIDModel, TimeStampedModel):
    """
    Standard enterprise base model combining UUID primary keys with
    automatic creation and update timestamps.
    """
    class Meta:
        abstract = True
        ordering = ["-created_at"]
