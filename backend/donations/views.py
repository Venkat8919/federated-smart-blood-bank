"""
ViewSets for Donation Camps and Donation Records.
Enforces strict RBAC, bank-level isolation, and donor eligibility checks.
"""

from rest_framework import viewsets
from rest_framework.exceptions import PermissionDenied
from donations.models import DonationCamp, DonationRecord
from donations.serializers import DonationCampSerializer, DonationRecordSerializer
from donations.services import DonationService
from common.permissions import (
    IsBankStaff,
    IsBankStaffOrReadOnly,
    is_system_admin,
    user_bank_id,
)


class DonationCampViewSet(viewsets.ModelViewSet):
    queryset = DonationCamp.objects.all().select_related("blood_bank")
    serializer_class = DonationCampSerializer
    permission_classes = [IsBankStaffOrReadOnly]

    def _assert_bank_ownership(self, target_bank_id):
        if is_system_admin(self.request.user):
            return
        caller_bank = user_bank_id(self.request.user)
        if not caller_bank or str(target_bank_id) != str(caller_bank):
            raise PermissionDenied("You may only manage donation camps for your own blood bank.")

    def perform_create(self, serializer):
        target_bank = serializer.validated_data.get("blood_bank")
        self._assert_bank_ownership(target_bank.id if target_bank else None)
        serializer.save()

    def perform_update(self, serializer):
        self._assert_bank_ownership(serializer.instance.blood_bank_id)
        target_bank = serializer.validated_data.get("blood_bank", serializer.instance.blood_bank)
        self._assert_bank_ownership(target_bank.id)
        serializer.save()

    def perform_destroy(self, instance):
        self._assert_bank_ownership(instance.blood_bank_id)
        instance.delete()


class DonationRecordViewSet(viewsets.ModelViewSet):
    queryset = DonationRecord.objects.all().select_related("donor", "blood_bank", "phlebotomist")
    serializer_class = DonationRecordSerializer
    permission_classes = [IsBankStaff]

    def get_queryset(self):
        qs = super().get_queryset()
        user = self.request.user
        if is_system_admin(user):
            return qs
        caller_bank = user_bank_id(user)
        if not caller_bank:
            return qs.none()
        return qs.filter(blood_bank_id=caller_bank)

    def perform_create(self, serializer):
        data = serializer.validated_data
        target_bank = data["blood_bank"]
        if not is_system_admin(self.request.user):
            caller_bank = user_bank_id(self.request.user)
            if not caller_bank or str(target_bank.id) != str(caller_bank):
                raise PermissionDenied("You may only record donations for your own blood bank.")
        camp = data.get("camp")
        if camp and camp.blood_bank_id != target_bank.id:
            raise PermissionDenied("Selected camp does not belong to the collecting blood bank.")

        serializer.instance = DonationService.process_phlebotomy_intake(
            donor=data["donor"],
            blood_bank=target_bank,
            phlebotomist=self.request.user,
            volume_ml=data["volume_ml"],
            donation_number=data["donation_number"],
            camp=camp,
            donation_type=data.get("donation_type", "VOLUNTARY"),
        )

    def perform_update(self, serializer):
        instance = serializer.instance
        data = serializer.validated_data
        for field in ("donor", "blood_bank", "phlebotomist", "donation_number", "volume_ml"):
            if field in data and data[field] != getattr(instance, field):
                raise PermissionDenied(f"Direct modification of '{field}' on a donation record is forbidden.")
        serializer.save()

    def perform_destroy(self, instance):
        if not is_system_admin(self.request.user):
            raise PermissionDenied("Donation records are clinical audit trails and cannot be deleted by bank staff.")
        instance.delete()
