"""
ViewSets for Donors, Health Screenings, and Donation Appointments.
Enforces strict RBAC, registered_bank tenant isolation, and donor self-service isolation.
"""

from datetime import datetime, timezone
from django.db.models import Q
from rest_framework import permissions, status, viewsets
from rest_framework.decorators import action
from rest_framework.exceptions import PermissionDenied, ValidationError as DRFValidationError
from rest_framework.response import Response

from common.models import AlertSeverity
from common.permissions import (
    IsBankAdmin,
    IsBankStaff,
    is_bank_admin,
    is_bank_staff,
    is_system_admin,
    user_bank_id,
)
from donations.models import DonationRecord
from donors.models import AppointmentStatus, DonationAppointment, Donor, HealthScreening
from donors.serializers import (
    DonationAppointmentSerializer,
    DonorSelfProfileSerializer,
    DonorSerializer,
    HealthScreeningSerializer,
)
from donors.services import DonorService
from hospitals.models import BloodBank
from notifications.models import NotificationCategory, UserNotification
from notifications.serializers import UserNotificationSerializer
from notifications.services import NotificationService


class DonorViewSet(viewsets.ModelViewSet):
    queryset = Donor.objects.all().select_related("registered_bank", "user").prefetch_related("screenings")
    serializer_class = DonorSerializer
    permission_classes = [IsBankStaff]

    def get_permissions(self):
        if self.action in ("destroy", "assign_bank"):
            return [IsBankAdmin()]
        if self.action in (
            "me",
            "register_profile",
            "my_history",
            "my_screenings",
            "my_eligibility",
            "my_notifications",
        ):
            return [permissions.IsAuthenticated()]
        return [IsBankStaff()]

    def get_queryset(self):
        qs = super().get_queryset()
        user = self.request.user
        if is_system_admin(user):
            bank_id = self.request.query_params.get("blood_bank")
            unassigned = self.request.query_params.get("unassigned")
            if bank_id:
                qs = qs.filter(registered_bank_id=bank_id)
            if unassigned and unassigned.lower() in ("true", "1"):
                qs = qs.filter(registered_bank__isnull=True)
            return qs
        caller_bank = user_bank_id(user)
        if not caller_bank:
            return qs.none()
        return qs.filter(
            Q(registered_bank_id=caller_bank)
            | Q(donations__blood_bank_id=caller_bank)
            | Q(appointments__blood_bank_id=caller_bank)
        ).distinct()

    def perform_create(self, serializer):
        user = self.request.user
        if is_system_admin(user):
            serializer.save()
            return
        caller_bank = user_bank_id(user)
        if not caller_bank:
            raise PermissionDenied("Your account is not affiliated with a blood bank.")
        requested_bank = serializer.validated_data.get("registered_bank")
        if requested_bank and str(requested_bank.id) != str(caller_bank):
            raise PermissionDenied("You may only register donors under your own blood bank.")
        serializer.save(registered_bank_id=caller_bank)

    def perform_update(self, serializer):
        user = self.request.user
        if not is_system_admin(user):
            caller_bank = user_bank_id(user)
            instance_bank_id = serializer.instance.registered_bank_id
            if instance_bank_id and str(instance_bank_id) != str(caller_bank):
                raise PermissionDenied("You cannot modify a donor registered to another blood bank.")
            requested_bank = serializer.validated_data.get("registered_bank", serializer.instance.registered_bank)
            if requested_bank and str(requested_bank.id) != str(caller_bank):
                raise PermissionDenied("You cannot reassign a donor to another blood bank.")
            if instance_bank_id is None and requested_bank is not None:
                raise PermissionDenied("Use the /assign-bank/ workflow to claim an unassigned donor.")
        serializer.save()

    @action(detail=True, methods=["post"], url_path="assign-bank", permission_classes=[IsBankAdmin])
    def assign_bank(self, request, pk=None):
        """
        Authorized workflow for assigning an unassigned (legacy/self-registered) donor
        to a blood bank. Bank Admins can only assign unassigned donors to their own bank;
        System Admins can assign/reassign any donor.
        """
        try:
            uuid_ok = pk and str(pk)
            from uuid import UUID
            UUID(str(uuid_ok))
        except (ValueError, TypeError):
            return Response({"error": "Invalid donor UUID."}, status=status.HTTP_400_BAD_REQUEST)
        if is_system_admin(request.user):
            donor = Donor.objects.filter(id=pk).first()
            if not donor:
                return Response({"error": "Donor not found."}, status=status.HTTP_404_NOT_FOUND)
            target_bank_id = request.data.get("blood_bank")
        else:
            caller_bank = user_bank_id(request.user)
            if not caller_bank:
                raise PermissionDenied("Your account is not affiliated with a blood bank.")
            donor = Donor.objects.filter(id=pk).first()
            if not donor:
                return Response({"error": "Donor not found."}, status=status.HTTP_404_NOT_FOUND)
            if donor.registered_bank_id and str(donor.registered_bank_id) != str(caller_bank):
                raise PermissionDenied("Donor is already registered with another blood bank.")
            target_bank_id = request.data.get("blood_bank") or str(caller_bank)
            if str(target_bank_id) != str(caller_bank):
                raise PermissionDenied("Bank Admins may only assign donors to their own blood bank.")

        if not target_bank_id:
            return Response({"error": "blood_bank is required."}, status=status.HTTP_400_BAD_REQUEST)
        bank = BloodBank.objects.filter(id=target_bank_id).first()
        if not bank:
            return Response({"error": "Blood bank not found."}, status=status.HTTP_404_NOT_FOUND)

        donor.registered_bank = bank
        donor.save(update_fields=["registered_bank", "updated_at"])
        if donor.user:
            NotificationService.notify_user(
                recipient=donor.user,
                title="Primary Blood Bank Assigned",
                message=f"Your donor profile is now affiliated with {bank.name}.",
                category=NotificationCategory.DONOR,
                severity=AlertSeverity.INFO,
                blood_bank=bank,
                related_object_type="Donor",
                related_object_id=donor.id,
            )
        return Response(self.get_serializer(donor).data)

    @action(detail=False, methods=["get", "patch"], url_path="me")
    def me(self, request):
        """Returns or updates safe fields of the authenticated user's own donor profile."""
        donor = Donor.objects.filter(user=request.user).select_related("registered_bank").first()
        if not donor:
            return Response(
                {"error": "No donor profile is linked to this account."},
                status=status.HTTP_404_NOT_FOUND,
            )
        if request.method == "PATCH":
            serializer = DonorSelfProfileSerializer(donor, data=request.data, partial=True)
            serializer.is_valid(raise_exception=True)
            serializer.save()
            return Response(serializer.data)
        return Response(DonorSelfProfileSerializer(donor).data)

    @action(detail=False, methods=["post"], url_path="register-profile")
    def register_profile(self, request):
        """Allows a signed-in donor without a linked profile to create their own donor record."""
        if Donor.objects.filter(user=request.user).exists():
            return Response(
                {"error": "A donor profile is already linked to this account."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        serializer = DonorSelfProfileSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        donor = serializer.save(user=request.user, registered_bank=None)
        NotificationService.notify_user(
            recipient=request.user,
            title="Donor Profile Created",
            message=f"Welcome {donor.first_name}! Your donor profile is active. You may now request donation appointments.",
            category=NotificationCategory.DONOR,
            severity=AlertSeverity.INFO,
            related_object_type="Donor",
            related_object_id=donor.id,
        )
        return Response(DonorSelfProfileSerializer(donor).data, status=status.HTTP_201_CREATED)

    @action(detail=False, methods=["get"], url_path="my-history")
    def my_history(self, request):
        """Returns personal donation history strictly for request.user's donor profile."""
        donor = Donor.objects.filter(user=request.user).first()
        if not donor:
            return Response({"results": [], "donor_profile_linked": False})
        records = (
            DonationRecord.objects.filter(donor=donor)
            .select_related("blood_bank", "camp")
            .prefetch_related("derived_units__tti_test")
            .order_by("-collection_date")
        )
        payload = []
        for rec in records:
            units = list(rec.derived_units.all())
            if not units:
                safety_summary = "PROCESSING"
            elif any(u.status == "DISCARDED_BIOHAZARD" for u in units):
                safety_summary = "FOLLOW_UP_REQUIRED"
            elif all(getattr(u, "tti_test", None) and u.tti_test.is_cleared_safe for u in units):
                safety_summary = "CLEARED"
            else:
                safety_summary = "SCREENING_IN_PROGRESS"
            payload.append({
                "id": str(rec.id),
                "donation_number": rec.donation_number,
                "collection_date": rec.collection_date.isoformat() if rec.collection_date else None,
                "volume_ml": rec.volume_ml,
                "donation_type": rec.donation_type,
                "blood_bank_name": rec.blood_bank.name,
                "camp_name": rec.camp.camp_name if rec.camp else None,
                "status": safety_summary,
                "units_derived": len(units),
            })
        return Response({"results": payload, "donor_profile_linked": True})

    @action(detail=False, methods=["get"], url_path="my-screenings")
    def my_screenings(self, request):
        """Returns donor's own vital-sign screening summary without staff notes."""
        donor = Donor.objects.filter(user=request.user).first()
        if not donor:
            return Response({"results": [], "donor_profile_linked": False})
        screenings = HealthScreening.objects.filter(donor=donor).order_by("-screening_date")
        data = [
            {
                "id": str(s.id),
                "screening_date": s.screening_date.isoformat() if s.screening_date else None,
                "weight_kg": float(s.weight_kg),
                "hemoglobin_g_dl": float(s.hemoglobin_g_dl),
                "systolic_bp": s.systolic_bp,
                "diastolic_bp": s.diastolic_bp,
                "pulse_rate": s.pulse_rate,
                "is_eligible": s.is_eligible,
            }
            for s in screenings
        ]
        return Response({"results": data, "donor_profile_linked": True})

    @action(detail=False, methods=["get"], url_path="my-eligibility")
    def my_eligibility(self, request):
        donor = Donor.objects.filter(user=request.user).first()
        if not donor:
            return Response(
                {"error": "No donor profile is linked to this account."},
                status=status.HTTP_404_NOT_FOUND,
            )
        return Response(DonorService.check_donation_eligibility(donor))

    @action(detail=False, methods=["get"], url_path="my-notifications")
    def my_notifications(self, request):
        notes = UserNotification.objects.filter(recipient=request.user).order_by("-created_at")[:50]
        return Response({"results": UserNotificationSerializer(notes, many=True).data})

    @action(detail=True, methods=["get"])
    def eligibility(self, request, pk=None):
        donor = self.get_object()
        result = DonorService.check_donation_eligibility(donor)
        return Response(result)


class HealthScreeningViewSet(viewsets.ModelViewSet):
    queryset = HealthScreening.objects.all().select_related("donor", "screened_by")
    serializer_class = HealthScreeningSerializer
    permission_classes = [IsBankStaff]

    def get_queryset(self):
        qs = super().get_queryset()
        user = self.request.user
        if is_system_admin(user):
            return qs
        caller_bank = user_bank_id(user)
        if not caller_bank:
            return qs.none()
        return qs.filter(
            Q(screened_by__blood_bank_id=caller_bank)
            | Q(donor__registered_bank_id=caller_bank)
            | Q(donor__donations__blood_bank_id=caller_bank)
        ).distinct()

    def perform_create(self, serializer):
        user = self.request.user
        if not is_system_admin(user):
            caller_bank = user_bank_id(user)
            if not caller_bank:
                raise PermissionDenied("Your account is not affiliated with a blood bank.")
            donor = serializer.validated_data.get("donor")
            donor_in_scope = donor and (
                str(donor.registered_bank_id) == str(caller_bank)
                or donor.donations.filter(blood_bank_id=caller_bank).exists()
                or donor.appointments.filter(blood_bank_id=caller_bank).exists()
            )
            if not donor_in_scope:
                raise PermissionDenied("You may only record health screenings for donors affiliated with your blood bank.")
        screening = serializer.save(screened_by=self.request.user)
        if screening.donor.user:
            NotificationService.notify_user(
                recipient=screening.donor.user,
                title="Pre-Donation Screening Recorded",
                message=(
                    f"Your health screening on {screening.screening_date.strftime('%Y-%m-%d')} "
                    f"is marked {'ELIGIBLE' if screening.is_eligible else 'DEFERRED'}."
                ),
                category=NotificationCategory.DONOR,
                severity=AlertSeverity.INFO if screening.is_eligible else AlertSeverity.WARNING,
                related_object_type="HealthScreening",
                related_object_id=screening.id,
            )

    def perform_update(self, serializer):
        if "donor" in serializer.validated_data and serializer.validated_data["donor"].id != serializer.instance.donor_id:
            raise PermissionDenied("Cannot reassign a health screening record to another donor.")
        serializer.save()


class DonationAppointmentViewSet(viewsets.ModelViewSet):
    """
    Donor self-service appointment booking and blood-bank staff review workflow.
    """
    queryset = DonationAppointment.objects.all().select_related(
        "donor", "blood_bank", "camp", "reviewed_by"
    )
    serializer_class = DonationAppointmentSerializer
    permission_classes = [permissions.IsAuthenticated]

    def get_queryset(self):
        qs = super().get_queryset()
        user = self.request.user
        if is_system_admin(user):
            return qs
        if is_bank_staff(user):
            caller_bank = user_bank_id(user)
            return qs.filter(blood_bank_id=caller_bank) if caller_bank else qs.none()
        return qs.filter(donor__user=user)

    def perform_create(self, serializer):
        user = self.request.user
        if is_bank_staff(user) and not is_system_admin(user):
            donor = serializer.validated_data.get("donor")
            if not donor:
                raise DRFValidationError({"donor": "This field is required when scheduling on behalf of a donor."})
            target_bank = serializer.validated_data.get("blood_bank")
            camp = serializer.validated_data.get("camp")
            caller_bank = user_bank_id(user)
            if not caller_bank or str(target_bank.id) != str(caller_bank):
                raise PermissionDenied("You may only schedule appointments for your own blood bank.")
            if camp and str(camp.blood_bank_id) != str(caller_bank):
                raise PermissionDenied("Selected camp does not belong to your blood bank.")
            if donor and donor.registered_bank_id and str(donor.registered_bank_id) != str(caller_bank):
                raise PermissionDenied("Donor is registered with a different blood bank.")
            appt = serializer.save()
        elif is_system_admin(user):
            donor = serializer.validated_data.get("donor")
            if not donor:
                raise DRFValidationError({"donor": "This field is required when scheduling on behalf of a donor."})
            target_bank = serializer.validated_data.get("blood_bank")
            camp = serializer.validated_data.get("camp")
            if camp and target_bank and camp.blood_bank_id != target_bank.id:
                raise DRFValidationError({"camp": "Selected camp does not belong to the chosen blood bank."})
            appt = serializer.save()
        else:
            donor = Donor.objects.filter(user=user).first()
            if not donor:
                raise DRFValidationError({"donor": "Please create your donor profile before booking an appointment."})
            target_bank = serializer.validated_data.get("blood_bank")
            camp = serializer.validated_data.get("camp")
            if camp and target_bank and camp.blood_bank_id != target_bank.id:
                raise DRFValidationError({"camp": "Selected camp does not belong to the chosen blood bank."})
            eligibility = DonorService.check_donation_eligibility(donor)
            if not eligibility.get("is_eligible"):
                raise DRFValidationError(
                    {"donor": f"Cannot book appointment right now: {eligibility.get('reason')}"}
                )
            appt = serializer.save(donor=donor)

        NotificationService.notify_bank_staff(
            blood_bank=appt.blood_bank,
            title="New Donation Appointment Request",
            message=f"{appt.donor.first_name} {appt.donor.last_name} requested an appointment on {appt.scheduled_date} ({appt.preferred_slot}).",
            category=NotificationCategory.APPOINTMENT,
            severity=AlertSeverity.INFO,
            related_object_type="DonationAppointment",
            related_object_id=appt.id,
        )

    def perform_update(self, serializer):
        instance = serializer.instance
        user = self.request.user
        data = serializer.validated_data
        if instance.status != AppointmentStatus.REQUESTED:
            raise PermissionDenied("Only REQUESTED appointments can be edited. Use workflow actions instead.")
        if "donor" in data and data["donor"].id != instance.donor_id:
            raise PermissionDenied("Cannot reassign an appointment to another donor.")
        if "blood_bank" in data and data["blood_bank"].id != instance.blood_bank_id:
            raise PermissionDenied("Cannot reassign an appointment to another blood bank.")
        if not is_system_admin(user) and not is_bank_staff(user) and instance.donor.user_id != user.id:
            raise PermissionDenied("You may only update your own appointment.")
        camp = data.get("camp")
        if camp and camp.blood_bank_id != instance.blood_bank_id:
            raise DRFValidationError({"camp": "Selected camp does not belong to the appointment's blood bank."})
        serializer.save()

    def perform_destroy(self, instance):
        if instance.status in (AppointmentStatus.CONFIRMED, AppointmentStatus.COMPLETED):
            raise PermissionDenied("Confirmed or completed appointments cannot be deleted. Use /cancel/ instead.")
        instance.delete()

    @action(detail=True, methods=["post"], permission_classes=[IsBankStaff])
    def confirm(self, request, pk=None):
        appt = self.get_object()
        if appt.status != AppointmentStatus.REQUESTED:
            return Response(
                {"error": f"Cannot confirm appointment in {appt.status} status."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        appt.status = AppointmentStatus.CONFIRMED
        appt.reviewed_by = request.user
        appt.reviewed_at = datetime.now(timezone.utc)
        appt.save(update_fields=["status", "reviewed_by", "reviewed_at", "updated_at"])
        if appt.donor.user:
            NotificationService.notify_user(
                recipient=appt.donor.user,
                title="Donation Appointment Confirmed",
                message=f"Your appointment at {appt.blood_bank.name} on {appt.scheduled_date} ({appt.preferred_slot}) is confirmed.",
                category=NotificationCategory.APPOINTMENT,
                severity=AlertSeverity.INFO,
                blood_bank=appt.blood_bank,
                related_object_type="DonationAppointment",
                related_object_id=appt.id,
            )
        return Response(self.get_serializer(appt).data)

    @action(detail=True, methods=["post"], permission_classes=[IsBankStaff])
    def reject(self, request, pk=None):
        appt = self.get_object()
        if appt.status != AppointmentStatus.REQUESTED:
            return Response(
                {"error": f"Cannot reject appointment in {appt.status} status."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        reason = (request.data.get("reason") or "Slot unavailable").strip()
        appt.status = AppointmentStatus.REJECTED
        appt.rejection_reason = reason
        appt.reviewed_by = request.user
        appt.reviewed_at = datetime.now(timezone.utc)
        appt.save(update_fields=["status", "rejection_reason", "reviewed_by", "reviewed_at", "updated_at"])
        if appt.donor.user:
            NotificationService.notify_user(
                recipient=appt.donor.user,
                title="Donation Appointment Declined",
                message=f"Your appointment request for {appt.scheduled_date} at {appt.blood_bank.name} was declined: {reason}",
                category=NotificationCategory.APPOINTMENT,
                severity=AlertSeverity.WARNING,
                blood_bank=appt.blood_bank,
                related_object_type="DonationAppointment",
                related_object_id=appt.id,
            )
        return Response(self.get_serializer(appt).data)

    @action(detail=True, methods=["post"], permission_classes=[IsBankStaff])
    def complete(self, request, pk=None):
        appt = self.get_object()
        if appt.status != AppointmentStatus.CONFIRMED:
            return Response(
                {"error": f"Cannot complete appointment in {appt.status} status."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        appt.status = AppointmentStatus.COMPLETED
        appt.reviewed_by = request.user
        appt.reviewed_at = datetime.now(timezone.utc)
        appt.save(update_fields=["status", "reviewed_by", "reviewed_at", "updated_at"])
        return Response(self.get_serializer(appt).data)

    @action(detail=True, methods=["post"])
    def cancel(self, request, pk=None):
        appt = self.get_object()
        if appt.status not in (AppointmentStatus.REQUESTED, AppointmentStatus.CONFIRMED):
            return Response(
                {"error": f"Cannot cancel appointment in {appt.status} status."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        appt.status = AppointmentStatus.CANCELLED
        appt.save(update_fields=["status", "updated_at"])
        if appt.donor.user and appt.donor.user_id != request.user.id:
            NotificationService.notify_user(
                recipient=appt.donor.user,
                title="Donation Appointment Cancelled",
                message=f"Your appointment at {appt.blood_bank.name} on {appt.scheduled_date} was cancelled.",
                category=NotificationCategory.APPOINTMENT,
                severity=AlertSeverity.INFO,
                blood_bank=appt.blood_bank,
                related_object_type="DonationAppointment",
                related_object_id=appt.id,
            )
        return Response(self.get_serializer(appt).data)
