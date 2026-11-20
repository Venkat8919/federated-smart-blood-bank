"""
Inter-Bank Blood Sharing, Transfer DSS, Multi-Party Approval & Cold-Chain Logistics Models.
"""

from django.db import models
from django.conf import settings
from common.models import (
    TimeStampedUUIDModel, BloodGroup, UrgencyLevel, TransferStatus
)


class BloodBankLocation(TimeStampedUUIDModel):
    """
    Logistics and geospatial coordinates for participating blood banks.
    Enables proximity queries, service radii, and transit time calculations.
    """
    blood_bank = models.OneToOneField(
        "hospitals.BloodBank",
        on_delete=models.CASCADE,
        related_name="location_profile"
    )
    address_line = models.TextField()
    city = models.CharField(max_length=100)
    state = models.CharField(max_length=100)
    postal_code = models.CharField(max_length=20)
    latitude = models.DecimalField(max_digits=9, decimal_places=6)
    longitude = models.DecimalField(max_digits=9, decimal_places=6)
    service_radius_km = models.PositiveIntegerField(
        default=150,
        help_text="Maximum service coverage radius in km."
    )
    max_transit_time_hours = models.DecimalField(
        max_digits=4,
        decimal_places=2,
        default=4.0,
        help_text="Maximum acceptable transit time in hours."
    )
    is_interbank_sharing_enabled = models.BooleanField(
        default=True,
        help_text="Enables active participation in inter-bank transfer network."
    )

    class Meta:
        ordering = ["blood_bank__name"]

    def __str__(self):
        return f"Location: {self.blood_bank.name} ({self.city}, {self.state})"


class ShortageReport(TimeStampedUUIDModel):
    """
    Shortage declaration submitted by a blood bank facing depleted inventory.
    Triggers DSS candidate ranking and regional surplus search.
    """
    report_number = models.CharField(max_length=64, unique=True)
    blood_bank = models.ForeignKey(
        "hospitals.BloodBank",
        on_delete=models.CASCADE,
        related_name="shortage_reports"
    )
    blood_group = models.CharField(max_length=20, choices=BloodGroup.choices)
    component_type = models.ForeignKey(
        "inventory.BloodComponentType",
        on_delete=models.PROTECT,
        related_name="shortages"
    )
    units_needed = models.PositiveIntegerField(default=1)
    urgency = models.CharField(
        max_length=30,
        choices=UrgencyLevel.choices,
        default=UrgencyLevel.URGENT,
        db_index=True
    )
    clinical_reason = models.TextField(blank=True, null=True, help_text="Clinical justification for urgency.")
    is_active = models.BooleanField(default=True, db_index=True)
    reported_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        related_name="reported_shortages"
    )
    resolved_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-created_at"]
        indexes = [
            models.Index(fields=["blood_bank", "is_active"]),
            models.Index(fields=["blood_group", "component_type", "is_active"]),
        ]

    def save(self, *args, **kwargs):
        if not self.report_number:
            from datetime import datetime, timezone
            import uuid
            self.report_number = f"SHT-{datetime.now(timezone.utc).strftime('%Y%m%d%H%M%S')}-{uuid.uuid4().hex[:6].upper()}"
        super().save(*args, **kwargs)

    def __str__(self):
        return f"{self.report_number}: {self.blood_bank.name} needs {self.units_needed}x {self.get_blood_group_display()} {self.component_type.name}"


class SurplusListing(TimeStampedUUIDModel):
    """
    Blood banks advertise surplus units available for regional inter-bank transfer.
    """
    blood_bank = models.ForeignKey(
        "hospitals.BloodBank",
        on_delete=models.CASCADE,
        related_name="surplus_listings"
    )
    blood_group = models.CharField(max_length=20, choices=BloodGroup.choices)
    component_type = models.ForeignKey(
        "inventory.BloodComponentType",
        on_delete=models.PROTECT
    )
    quantity_available = models.PositiveIntegerField(default=1)
    earliest_expiry = models.DateTimeField()
    listed_at = models.DateTimeField(auto_now_add=True)
    is_active = models.BooleanField(default=True)

    class Meta:
        ordering = ["earliest_expiry"]

    def __str__(self):
        return f"{self.blood_bank.name} - {self.quantity_available}x {self.get_blood_group_display()} {self.component_type.name}"


class TransferRequest(TimeStampedUUIDModel):
    """
    Formal inter-bank transfer request requiring bi-directional medical officer sign-off,
    cold-chain tracking, and atomic inventory handoff.
    """
    request_number = models.CharField(max_length=64, unique=True)
    requesting_bank = models.ForeignKey(
        "hospitals.BloodBank",
        on_delete=models.PROTECT,
        related_name="outgoing_transfer_requests"
    )
    supplying_bank = models.ForeignKey(
        "hospitals.BloodBank",
        on_delete=models.PROTECT,
        related_name="incoming_transfer_requests"
    )
    blood_group = models.CharField(max_length=20, choices=BloodGroup.choices)
    component_type = models.ForeignKey(
        "inventory.BloodComponentType",
        on_delete=models.PROTECT
    )
    units_requested = models.PositiveIntegerField(default=1)
    units_approved = models.PositiveIntegerField(default=0)
    priority = models.CharField(
        max_length=30,
        choices=UrgencyLevel.choices,
        default=UrgencyLevel.ROUTINE
    )
    status = models.CharField(
        max_length=30,
        choices=TransferStatus.choices,
        default=TransferStatus.PROPOSED,
        db_index=True
    )
    requester_officer = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="initiated_transfers"
    )
    supplier_officer = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="approved_transfers"
    )
    clinical_justification = models.TextField(
        blank=True, null=True,
        help_text="Clinical justification for shortage and transfer request."
    )
    clinical_verification_notes = models.TextField(
        blank=True, null=True,
        help_text="Supplying officer verification notes confirming physical eligibility."
    )
    rejection_reason = models.TextField(blank=True, null=True)
    cancellation_reason = models.TextField(blank=True, null=True)
    shortage_report = models.ForeignKey(
        ShortageReport,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="linked_transfers"
    )

    class Meta:
        ordering = ["-created_at"]

    @property
    def transfer_number(self):
        return self.request_number

    @transfer_number.setter
    def transfer_number(self, value):
        self.request_number = value

    def save(self, *args, **kwargs):
        if not self.request_number:
            from datetime import datetime, timezone
            import uuid
            self.request_number = f"TRF-{datetime.now(timezone.utc).strftime('%Y%m%d%H%M%S')}-{uuid.uuid4().hex[:6].upper()}"
        super().save(*args, **kwargs)

    def __str__(self):
        return f"{self.request_number}: {self.requesting_bank.name} <- {self.supplying_bank.name} [{self.get_status_display()}]"


# Primary Model Alias
BloodTransfer = TransferRequest


class BloodTransferItem(TimeStampedUUIDModel):
    """
    Individual physical blood units allocated and locked for an inter-bank transfer.
    Maintains independent custody status per bag.
    """
    transfer = models.ForeignKey(
        TransferRequest,
        on_delete=models.CASCADE,
        related_name="items"
    )
    blood_unit = models.ForeignKey(
        "inventory.BloodUnit",
        on_delete=models.PROTECT,
        related_name="transfer_items"
    )
    status = models.CharField(
        max_length=30,
        choices=[
            ("RESERVED", "Reserved"),
            ("PACKAGED", "Packaged in Shipper"),
            ("IN_TRANSIT", "In Transit"),
            ("DELIVERED_VERIFIED", "Delivered & Verified"),
            ("REJECTED_ON_ARRIVAL", "Rejected on Arrival"),
            ("CANCELLED", "Reservation Cancelled")
        ],
        default="RESERVED",
        db_index=True
    )
    notes = models.TextField(blank=True, null=True)

    class Meta:
        ordering = ["created_at"]
        unique_together = ("transfer", "blood_unit")

    def __str__(self):
        return f"Transfer Item {self.blood_unit.unit_barcode} for {self.transfer.request_number} [{self.status}]"


class TransferApproval(TimeStampedUUIDModel):
    """
    Multi-stage human authorization log for clinical transfer governance.
    Captures digital signature hashes and explicit crossmatch disclaimers.
    """
    class Stage(models.TextChoices):
        REQUEST_INITIATION = "REQUEST_INITIATION", "Request Initiation (Requester MO)"
        SUPPLIER_AUTHORIZATION = "SUPPLIER_AUTHORIZATION", "Supplier Authorization (Supplier MO)"
        REQUESTER_ACCEPTANCE = "REQUESTER_ACCEPTANCE", "Requester Acceptance (Requester MO)"
        DISPATCH_SIGN_OFF = "DISPATCH_SIGN_OFF", "Dispatch Sign-Off (Courier Handover)"
        RECEIPT_VERIFICATION = "RECEIPT_VERIFICATION", "Receipt & Cold-Chain Verification (Receiving MO)"
        CANCELLATION = "CANCELLATION", "Transfer Cancellation"

    class Decision(models.TextChoices):
        APPROVED = "APPROVED", "Approved"
        REJECTED = "REJECTED", "Rejected"
        CANCELLED = "CANCELLED", "Cancelled"

    transfer = models.ForeignKey(
        TransferRequest,
        on_delete=models.CASCADE,
        related_name="approvals"
    )
    approver = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        related_name="transfer_approvals"
    )
    stage = models.CharField(max_length=40, choices=Stage.choices)
    decision = models.CharField(max_length=20, choices=Decision.choices)
    digital_signature_hash = models.CharField(
        max_length=128,
        blank=True,
        null=True,
        help_text="SHA-256 cryptographic audit signature."
    )
    comments = models.TextField(blank=True, null=True)
    clinical_crossmatch_acknowledged = models.BooleanField(
        default=True,
        help_text="Explicit confirmation that physical crossmatch is mandatory prior to patient administration."
    )
    approved_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-approved_at"]

    def __str__(self):
        return f"{self.transfer.request_number} - {self.get_stage_display()}: {self.decision} by {self.approver}"


class TransferRecommendation(TimeStampedUUIDModel):
    """
    Algorithmic decision support metrics for the Transfer Feasibility Index (TFI).
    """
    transfer_request = models.OneToOneField(
        TransferRequest,
        on_delete=models.CASCADE,
        related_name="recommendation"
    )
    distance_km = models.DecimalField(max_digits=6, decimal_places=2)
    estimated_transit_hours = models.DecimalField(max_digits=4, decimal_places=2)
    compatibility_score = models.DecimalField(max_digits=3, decimal_places=2, help_text="ABO/Rh score (0.0 to 1.0).")
    shelf_life_margin_hours = models.DecimalField(max_digits=6, decimal_places=2)
    composite_tfi_score = models.DecimalField(max_digits=3, decimal_places=2, help_text="Composite TFI score (0.0 to 1.0).")

    def __str__(self):
        return f"TFI Score: {self.composite_tfi_score} for {self.transfer_request.request_number}"


class TransferDispatch(TimeStampedUUIDModel):
    """
    Transit custody, thermal packaging, and arrival inspection tracking.
    """
    transfer_request = models.OneToOneField(
        TransferRequest,
        on_delete=models.CASCADE,
        related_name="dispatch"
    )
    shipping_container_code = models.CharField(max_length=64, help_text="Insulated container barcode.")
    courier_service_name = models.CharField(max_length=100)
    courier_contact = models.CharField(max_length=30)
    dispatch_temperature = models.DecimalField(max_digits=5, decimal_places=2, help_text="Measured temp on departure in °C.")
    dispatched_at = models.DateTimeField(auto_now_add=True)
    arrival_temperature = models.DecimalField(max_digits=5, decimal_places=2, null=True, blank=True)
    delivered_at = models.DateTimeField(null=True, blank=True)
    receiving_officer = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="received_transfers"
    )
    is_cold_chain_breached = models.BooleanField(default=False)

    def __str__(self):
        return f"Dispatch {self.shipping_container_code} ({self.courier_service_name})"


class ColdChainLog(TimeStampedUUIDModel):
    """
    IoT telemetry readings during transport.
    """
    dispatch = models.ForeignKey(
        TransferDispatch,
        on_delete=models.CASCADE,
        related_name="temperature_readings"
    )
    temperature_celsius = models.DecimalField(max_digits=5, decimal_places=2)
    logged_at = models.DateTimeField(auto_now_add=True)
    is_alert = models.BooleanField(default=False)

    class Meta:
        ordering = ["-logged_at"]

    def __str__(self):
        return f"Temp {self.temperature_celsius}°C at {self.logged_at.strftime('%H:%M:%S')}"
