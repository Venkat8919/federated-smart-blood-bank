"""
Authentication, Profile, Password, and Role Management API Views
"""

import ipaddress
import os
from rest_framework import viewsets, permissions, status
from rest_framework.views import APIView
from rest_framework.decorators import action
from rest_framework.response import Response
from django.core.exceptions import ValidationError, PermissionDenied

from users.models import CustomUser, UserRoleAudit
from users.serializers import (
    UserSerializer, UserRegistrationSerializer, LoginSerializer,
    ProfileUpdateSerializer, PasswordChangeSerializer,
    PasswordResetRequestSerializer, PasswordResetConfirmSerializer,
    RoleAssignmentSerializer, FacilityAssociationSerializer,
    UserRoleAuditSerializer
)
from users.services import UserService
from common.permissions import CanManageUser, IsSystemAdmin, IsBankAdmin


def _get_trusted_client_ip(request):
    """
    Returns a validated client IP string without trusting spoofable leftmost X-Forwarded-For values.
    Only inspects X-Forwarded-For when TRUST_X_FORWARDED_FOR=true (taking the proxy-appended rightmost IP).
    """
    candidate = None
    trust_xff = os.getenv("TRUST_X_FORWARDED_FOR", "false").lower() in ("true", "1", "yes")
    if trust_xff:
        forwarded = request.META.get("HTTP_X_FORWARDED_FOR", "")
        if forwarded:
            parts = [p.strip() for p in forwarded.split(",") if p.strip()]
            if parts:
                candidate = parts[-1]
    if not candidate:
        candidate = request.META.get("REMOTE_ADDR")
    if not candidate:
        return None
    try:
        return str(ipaddress.ip_address(candidate))
    except ValueError:
        return None


class RegisterView(APIView):
    """
    User registration endpoint.
    Publicly registers accounts with safe default roles; system admins can create privileged accounts.
    """
    permission_classes = [permissions.AllowAny]
    throttle_scope = "auth"

    def post(self, request):
        serializer = UserRegistrationSerializer(data=request.data, context={"request": request})
        if serializer.is_valid():
            user = serializer.save()
            tokens = UserService.get_tokens_for_user(user)
            return Response({
                "message": "User registered successfully.",
                "user": UserSerializer(user).data,
                "tokens": tokens
            }, status=status.HTTP_201_CREATED)
        return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)


class LoginView(APIView):
    """
    User login endpoint.
    Authenticates username or email and returns JWT access + refresh tokens and profile.
    """
    permission_classes = [permissions.AllowAny]
    throttle_scope = "auth"

    def post(self, request):
        serializer = LoginSerializer(data=request.data)
        if serializer.is_valid():
            user = serializer.validated_data["user"]
            tokens = UserService.get_tokens_for_user(user)
            return Response({
                "message": "Login successful.",
                "user": UserSerializer(user).data,
                "tokens": tokens
            }, status=status.HTTP_200_OK)
        return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)


class DevAccountsStatusView(APIView):
    """
    DEBUG-only read-only endpoint reporting whether the known development autofill
    test accounts are provisioned in the database. NEVER returns passwords.
    Returns 404 when DEBUG=False.
    """
    permission_classes = [permissions.AllowAny]

    def get(self, request):
        from django.conf import settings
        if not settings.DEBUG:
            return Response({"detail": "Not found."}, status=status.HTTP_404_NOT_FOUND)

        known = [
            ("admin_apex", "Bank Admin (Apex Regional)"),
            ("nurse_priya", "Hospital Staff (Victoria)"),
            ("tech_vikram", "Bank Staff / Phlebotomist"),
            ("admin_system", "System Superuser"),
        ]
        results = []
        for uname, label in known:
            user = CustomUser.objects.select_related("blood_bank", "hospital").filter(username__iexact=uname).first()
            results.append({
                "username": uname,
                "label": label,
                "provisioned": user is not None,
                "is_active": bool(user.is_active) if user else False,
                "role": user.role if user else None,
            })
        return Response({
            "accounts": results,
            "provision_command": "python backend/manage.py provision_dev_accounts",
        })


class LogoutView(APIView):
    """
    User logout and token invalidation endpoint.
    Blacklists the provided refresh token.
    """
    permission_classes = [permissions.IsAuthenticated]

    def post(self, request):
        refresh_token = request.data.get("refresh")
        if not refresh_token:
            return Response({"error": "Refresh token is required."}, status=status.HTTP_400_BAD_REQUEST)

        try:
            UserService.invalidate_token(refresh_token)
            return Response({"message": "Successfully logged out. Token has been blacklisted."}, status=status.HTTP_200_OK)
        except ValidationError as e:
            return Response({"error": str(e)}, status=status.HTTP_400_BAD_REQUEST)


class ProfileView(APIView):
    """
    User profile retrieval and update for the current authenticated user.
    """
    permission_classes = [permissions.IsAuthenticated]

    def get(self, request):
        serializer = UserSerializer(request.user)
        return Response(serializer.data)

    def put(self, request):
        return self._update(request, partial=False)

    def patch(self, request):
        return self._update(request, partial=True)

    def _update(self, request, partial=False):
        serializer = ProfileUpdateSerializer(
            instance=request.user,
            data=request.data,
            partial=partial,
            context={"request": request}
        )
        if serializer.is_valid():
            user = serializer.save()
            return Response({
                "message": "Profile updated successfully.",
                "user": UserSerializer(user).data
            }, status=status.HTTP_200_OK)
        return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)


class PasswordChangeView(APIView):
    """
    Password change endpoint for authenticated users.
    """
    permission_classes = [permissions.IsAuthenticated]

    def post(self, request):
        serializer = PasswordChangeSerializer(data=request.data, context={"request": request})
        if serializer.is_valid():
            try:
                UserService.change_password(
                    user=request.user,
                    old_password=serializer.validated_data["old_password"],
                    new_password=serializer.validated_data["new_password"]
                )
                return Response({"message": "Password changed successfully."}, status=status.HTTP_200_OK)
            except ValidationError as e:
                return Response({"error": str(e)}, status=status.HTTP_400_BAD_REQUEST)
        return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)


class PasswordResetRequestView(APIView):
    """
    Initiates password reset workflow out-of-band via email.
    Never discloses reset tokens or account existence in HTTP responses.
    """
    permission_classes = [permissions.AllowAny]
    throttle_scope = "password_reset"

    def post(self, request):
        serializer = PasswordResetRequestSerializer(data=request.data)
        if serializer.is_valid():
            UserService.request_password_reset(email=serializer.validated_data["email"])
            return Response(
                {
                    "message": (
                        "If an active account is associated with that email address, "
                        "password reset instructions have been sent."
                    )
                },
                status=status.HTTP_200_OK,
            )
        return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)


class PasswordResetConfirmView(APIView):
    """
    Confirms password reset using uidb64 and token.
    """
    permission_classes = [permissions.AllowAny]
    throttle_scope = "password_reset"

    def post(self, request):
        serializer = PasswordResetConfirmSerializer(data=request.data)
        if serializer.is_valid():
            try:
                UserService.confirm_password_reset(
                    uidb64=serializer.validated_data["uidb64"],
                    token=serializer.validated_data["token"],
                    new_password=serializer.validated_data["new_password"]
                )
                return Response({
                    "message": "Password has been successfully reset. You can now login with your new password."
                }, status=status.HTTP_200_OK)
            except ValidationError as e:
                return Response({"error": str(e)}, status=status.HTTP_400_BAD_REQUEST)
        return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)


class UserViewSet(viewsets.ModelViewSet):
    """
    Administrative management of users and role assignments.
    Governed strictly by CanManageUser backend permissions.
    """
    queryset = CustomUser.objects.all().select_related("blood_bank", "hospital")
    serializer_class = UserSerializer
    permission_classes = [CanManageUser]

    def get_queryset(self):
        user = self.request.user
        if not user.is_authenticated:
            return CustomUser.objects.none()

        # System Administrator views all users
        if user.role in ["SYSTEM_ADMIN", "SUPER_ADMIN"] or user.is_superuser:
            return CustomUser.objects.all().select_related("blood_bank", "hospital")

        # Blood Bank Administrator views only users in their own blood bank
        if user.role == "BANK_ADMIN" and user.blood_bank_id:
            return CustomUser.objects.filter(blood_bank_id=user.blood_bank_id).select_related("blood_bank", "hospital")

        # Regular users only see themselves
        return CustomUser.objects.filter(id=user.id)

    def perform_create(self, serializer):
        raise PermissionDenied(
            "Direct user creation via /users/ is disabled. Use /api/v1/auth/register/."
        )

    def perform_destroy(self, instance):
        raise PermissionDenied(
            "User accounts cannot be deleted to preserve audit trails. Use /set-active/ to deactivate."
        )

    @action(detail=False, methods=["get"], permission_classes=[permissions.IsAuthenticated])
    def me(self, request):
        """Current user profile shortcut."""
        return Response(self.get_serializer(request.user).data)

    @action(detail=True, methods=["post"], url_path="assign-role", permission_classes=[CanManageUser])
    def assign_role(self, request, pk=None):
        """
        Assigns a new operational role to a user.
        Enforces hierarchical permissions and writes to UserRoleAudit.
        """
        target_user = self.get_object()
        serializer = RoleAssignmentSerializer(data=request.data, context={"request": request})
        if serializer.is_valid():
            try:
                client_ip = _get_trusted_client_ip(request)
                updated_user = UserService.update_user_role(
                    user=target_user,
                    new_role=serializer.validated_data["role"],
                    assigned_by=request.user,
                    reason=serializer.validated_data.get("reason", ""),
                    client_ip=client_ip,
                )
                return Response({
                    "message": f"Role updated to {updated_user.get_role_display()}.",
                    "user": self.get_serializer(updated_user).data
                }, status=status.HTTP_200_OK)
            except PermissionDenied as e:
                return Response({"error": str(e)}, status=status.HTTP_403_FORBIDDEN)
            except ValidationError as e:
                return Response({"error": str(e)}, status=status.HTTP_400_BAD_REQUEST)
        return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)

    @action(detail=True, methods=["post"], url_path="associate-facility", permission_classes=[CanManageUser])
    def associate_facility(self, request, pk=None):
        """
        Associates user with a blood bank or hospital.
        """
        target_user = self.get_object()
        serializer = FacilityAssociationSerializer(data=request.data)
        if serializer.is_valid():
            try:
                updated_user = UserService.associate_facility(
                    user=target_user,
                    blood_bank=serializer.validated_data.get("blood_bank"),
                    hospital=serializer.validated_data.get("hospital"),
                    assigned_by=request.user
                )
                return Response({
                    "message": "Facility association updated successfully.",
                    "user": self.get_serializer(updated_user).data
                }, status=status.HTTP_200_OK)
            except PermissionDenied as e:
                return Response({"error": str(e)}, status=status.HTTP_403_FORBIDDEN)
        return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)

    @action(detail=True, methods=["post"], url_path="set-active", permission_classes=[CanManageUser])
    def set_active(self, request, pk=None):
        """Activates or deactivates a user account, revoking refresh tokens on deactivation."""
        target_user = self.get_object()
        if "is_active" not in request.data:
            return Response({"error": "is_active boolean is required."}, status=status.HTTP_400_BAD_REQUEST)
        raw_active = request.data.get("is_active")
        if isinstance(raw_active, str):
            is_active = raw_active.lower() in ("true", "1", "yes")
        else:
            is_active = bool(raw_active)
        reason = (request.data.get("reason") or "").strip()
        try:
            updated_user = UserService.set_user_active(
                user=target_user,
                is_active=is_active,
                acted_by=request.user,
                reason=reason,
            )
            return Response({
                "message": f"Account {'activated' if updated_user.is_active else 'deactivated'} successfully.",
                "user": self.get_serializer(updated_user).data,
            })
        except PermissionDenied as e:
            return Response({"error": str(e)}, status=status.HTTP_403_FORBIDDEN)


class UserRoleAuditViewSet(viewsets.ReadOnlyModelViewSet):
    """
    Read-only audit trail of role transitions.
    """
    queryset = UserRoleAudit.objects.all().select_related("user", "assigned_by")
    serializer_class = UserRoleAuditSerializer
    permission_classes = [IsSystemAdmin]
