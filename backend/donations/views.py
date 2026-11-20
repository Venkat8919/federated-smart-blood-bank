"""
ViewSets for Donation Camps and Donation Records.
"""

from rest_framework import viewsets, permissions
from donations.models import DonationCamp, DonationRecord
from donations.serializers import DonationCampSerializer, DonationRecordSerializer
from common.permissions import IsBankStaff


class DonationCampViewSet(viewsets.ModelViewSet):
    queryset = DonationCamp.objects.all().select_related("blood_bank")
    serializer_class = DonationCampSerializer
    permission_classes = [permissions.IsAuthenticated]


class DonationRecordViewSet(viewsets.ModelViewSet):
    queryset = DonationRecord.objects.all().select_related("donor", "blood_bank", "phlebotomist")
    serializer_class = DonationRecordSerializer
    permission_classes = [IsBankStaff]

    def perform_create(self, serializer):
        serializer.save(phlebotomist=self.request.user)
