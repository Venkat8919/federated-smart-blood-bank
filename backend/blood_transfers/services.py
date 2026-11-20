"""
Business logic services for inter-bank transfer heuristics, TFI calculation, and custody verification.
"""

import math
from datetime import datetime, timezone
from django.db import transaction
from django.core.exceptions import ValidationError
from blood_transfers.models import (
    TransferRequest, TransferRecommendation, TransferDispatch, ColdChainLog
)
from common.models import TransferStatus


class TransferService:
    @staticmethod
    def haversine_distance_km(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
        """
        Calculates great-circle distance between two geographic coordinates.
        """
        r = 6371.0  # Earth radius in kilometers
        d_lat = math.radians(lat2 - lat1)
        d_lon = math.radians(lon2 - lon1)
        a = (
            math.sin(d_lat / 2) ** 2
            + math.cos(math.radians(lat1))
            * math.cos(math.radians(lat2))
            * math.sin(d_lon / 2) ** 2
        )
        c = 2 * math.atan2(math.sqrt(a), math.sqrt(1 - a))
        return round(r * c, 2)

    @staticmethod
    def calculate_tfi(transfer: TransferRequest) -> TransferRecommendation:
        """
        Computes Transfer Feasibility Index (TFI) heuristic for decision support.
        """
        req_bank = transfer.requesting_bank
        sup_bank = transfer.supplying_bank

        dist = TransferService.haversine_distance_km(
            float(req_bank.latitude), float(req_bank.longitude),
            float(sup_bank.latitude), float(sup_bank.longitude)
        )

        avg_speed_kmh = 45.0  # Conservative urban/intercity medical courier speed
        est_hours = round(max(dist / avg_speed_kmh, 0.5), 2)
        comp_score = 1.0  # Default exact match
        shelf_life_margin = 72.0  # Estimated safety margin

        # Weighted calculation
        tfi = round(max(0.0, min(1.0, 1.0 - (dist / 300.0) * 0.3)), 2)

        rec, _ = TransferRecommendation.objects.update_or_create(
            transfer_request=transfer,
            defaults={
                "distance_km": dist,
                "estimated_transit_hours": est_hours,
                "compatibility_score": comp_score,
                "shelf_life_margin_hours": shelf_life_margin,
                "composite_tfi_score": tfi
            }
        )
        return rec

    @staticmethod
    @transaction.atomic
    def supplier_approve_transfer(transfer: TransferRequest, officer, units_approved: int):
        """
        Second step of handshake: Supplying medical officer authorizes unit reservation.
        """
        if units_approved <= 0 or units_approved > transfer.units_requested:
            raise ValidationError("Approved units must be between 1 and units requested.")

        transfer.supplier_officer = officer
        transfer.units_approved = units_approved
        transfer.status = TransferStatus.SUPPLIER_APPROVED
        transfer.save(update_fields=["supplier_officer", "units_approved", "status", "updated_at"])
        return transfer

    @staticmethod
    @transaction.atomic
    def verify_and_accept_dispatch(dispatch: TransferDispatch, officer, arrival_temp: float):
        """
        Final arrival step: Receiving officer inspects cold-chain and accepts inventory.
        """
        dispatch.receiving_officer = officer
        dispatch.arrival_temperature = arrival_temp
        dispatch.delivered_at = datetime.now(timezone.utc)

        # PRBC/Whole Blood safe range: 2°C to 10°C
        is_breach = arrival_temp < 2.0 or arrival_temp > 10.0
        dispatch.is_cold_chain_breached = is_breach
        dispatch.save(update_fields=[
            "receiving_officer", "arrival_temperature", "delivered_at",
            "is_cold_chain_breached", "updated_at"
        ])

        transfer = dispatch.transfer_request
        if is_breach:
            transfer.status = TransferStatus.REJECTED_ON_ARRIVAL
        else:
            transfer.status = TransferStatus.DELIVERED_VERIFIED
        transfer.save(update_fields=["status", "updated_at"])
        return dispatch
