"""
Inter-Bank Blood Sharing, Transfer DSS, Handshake & Cold-Chain Logistics
"""

from django.db import models
from django.conf import settings
from common.models import (
    TimeStampedUUIDModel, BloodGroup, UrgencyLevel, TransferStatus
)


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
    Formal inter-bank transfer request requiring bi-directional medical officer sign-off.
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
        related_name="initiated_transfers"
    )
    supplier_officer = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="approved_transfers"
    )

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        return f"{self.request_number}: {self.requesting_bank.name} <- {self.supplying_bank.name} [{self.get_status_display()}]"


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
