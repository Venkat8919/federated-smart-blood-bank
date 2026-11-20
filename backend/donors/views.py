"""
ViewSets for Donors and Health Screenings.
"""

from rest_framework import viewsets, permissions
from rest_framework.decorators import action
from rest_framework.response import Response
from donors.models import Donor, HealthScreening
from donors.serializers import DonorSerializer, HealthScreeningSerializer
from donors.services import DonorService
from common.permissions import IsBankStaff


class DonorViewSet(viewsets.ModelViewSet):
    queryset = Donor.objects.all().prefetch_related("screenings")
    serializer_class = DonorSerializer
    permission_classes = [permissions.IsAuthenticated]

    @action(detail=True, methods=["get"])
    def eligibility(self, request, pk=None):
        donor = self.get_object()
        result = DonorService.check_donation_eligibility(donor)
        return Response(result)


class HealthScreeningViewSet(viewsets.ModelViewSet):
    queryset = HealthScreening.objects.all().select_related("donor", "screened_by")
    serializer_class = HealthScreeningSerializer
    permission_classes = [IsBankStaff]

    def perform_create(self, serializer):
        serializer.save(screened_by=self.request.user)
