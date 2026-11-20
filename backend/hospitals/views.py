"""
ViewSets for BloodBanks, Hospitals, and StorageUnits.
"""

from rest_framework import viewsets, permissions
from rest_framework.decorators import action
from rest_framework.response import Response
from hospitals.models import BloodBank, Hospital, StorageUnit
from hospitals.serializers import BloodBankSerializer, HospitalSerializer, StorageUnitSerializer
from hospitals.services import FacilityService
from common.permissions import IsSuperAdmin, IsBankAdmin, IsBankStaffOrReadOnly


class BloodBankViewSet(viewsets.ModelViewSet):
    queryset = BloodBank.objects.all().prefetch_related("storage_units")
    serializer_class = BloodBankSerializer
    permission_classes = [IsBankStaffOrReadOnly]

    @action(detail=True, methods=["get"])
    def capacity(self, request, pk=None):
        blood_bank = self.get_object()
        capacity_info = FacilityService.get_bank_storage_capacity(blood_bank)
        return Response(capacity_info)


class HospitalViewSet(viewsets.ModelViewSet):
    queryset = Hospital.objects.all()
    serializer_class = HospitalSerializer
    permission_classes = [permissions.IsAuthenticated]


class StorageUnitViewSet(viewsets.ModelViewSet):
    queryset = StorageUnit.objects.all().select_related("blood_bank")
    serializer_class = StorageUnitSerializer
    permission_classes = [IsBankStaffOrReadOnly]

    def get_queryset(self):
        qs = super().get_queryset()
        bank_id = self.request.query_params.get("blood_bank")
        if bank_id:
            qs = qs.filter(blood_bank_id=bank_id)
        return qs
