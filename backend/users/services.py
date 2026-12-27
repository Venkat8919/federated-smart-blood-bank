"""
Business logic services for User Authentication, JWT Tokens, Passwords, and RBAC Management.
"""

import os
from typing import Dict, Any, Optional
from django.conf import settings
from django.contrib.auth.password_validation import validate_password
from django.contrib.auth.tokens import default_token_generator
from django.core.exceptions import ValidationError, PermissionDenied
from django.core.mail import send_mail
from django.db import transaction
from django.utils.encoding import force_bytes, force_str
from django.utils.http import urlsafe_base64_encode, urlsafe_base64_decode
from rest_framework_simplejwt.exceptions import TokenError
from rest_framework_simplejwt.token_blacklist.models import OutstandingToken, BlacklistedToken
from rest_framework_simplejwt.tokens import RefreshToken

from users.models import CustomUser, UserRoleAudit
from hospitals.models import BloodBank, Hospital
from common.models import UserRole


class UserService:
    @staticmethod
    def get_tokens_for_user(user: CustomUser) -> Dict[str, Any]:
        """
        Generates JWT access and refresh tokens embedding essential clinical claims.
        """
        refresh = RefreshToken.for_user(user)
        # Custom claims for rapid frontend decoding without extra roundtrips
        refresh["username"] = user.username
        refresh["role"] = user.role
        refresh["blood_bank_id"] = str(user.blood_bank_id) if user.blood_bank_id else None
        refresh["hospital_id"] = str(user.hospital_id) if user.hospital_id else None

        return {
            "refresh": str(refresh),
            "access": str(refresh.access_token),
        }

    @staticmethod
    @transaction.atomic
    def register_user(
        username: str,
        email: str,
        password: str,
        role: str = UserRole.DONOR,
        first_name: str = "",
        last_name: str = "",
        phone_number: str = "",
        blood_bank: Optional[BloodBank] = None,
        hospital: Optional[Hospital] = None,
        is_verified: bool = False
    ) -> CustomUser:
        """
        Creates a new user with hashed password and initial role.
        """
        user = CustomUser(
            username=username,
            email=email.lower(),
            role=role,
            first_name=first_name,
            last_name=last_name,
            phone_number=phone_number,
            blood_bank=blood_bank,
            hospital=hospital,
            is_verified=is_verified
        )
        user.set_password(password)
        user.save()
        return user

    @staticmethod
    def revoke_all_user_tokens(user: CustomUser) -> int:
        """
        Blacklists all active refresh tokens belonging to the given user.
        """
        revoked = 0
        for token in OutstandingToken.objects.filter(user=user):
            _, created = BlacklistedToken.objects.get_or_create(token=token)
            if created:
                revoked += 1
        return revoked

    @staticmethod
    @transaction.atomic
    def change_password(user: CustomUser, old_password: str, new_password: str) -> bool:
        """
        Verifies old password, enforces password validators, updates password,
        and revokes all outstanding refresh tokens.
        """
        if not user.check_password(old_password):
            raise ValidationError("Current password does not match.")
        validate_password(new_password, user=user)
        user.set_password(new_password)
        user.save(update_fields=["password", "updated_at"])
        UserService.revoke_all_user_tokens(user)
        return True

    @staticmethod
    def request_password_reset(email: str) -> bool:
        """
        Generates a cryptographic password reset token and delivers it out-of-band via email.
        Silently returns False for non-existent or inactive accounts to prevent email enumeration.
        """
        user = CustomUser.objects.filter(email__iexact=email, is_active=True).first()
        if not user:
            return False

        token = default_token_generator.make_token(user)
        uidb64 = urlsafe_base64_encode(force_bytes(user.pk))
        reset_base_url = os.getenv("FRONTEND_RESET_URL", "http://localhost:5173/reset-password")
        reset_link = f"{reset_base_url}?uidb64={uidb64}&token={token}"

        send_mail(
            subject="Federated Smart Blood Bank - Password Reset Request",
            message=(
                f"Hello {user.first_name or user.username},\n\n"
                "A password reset was requested for your account.\n"
                f"Use the following link to set a new password:\n{reset_link}\n\n"
                "If you did not request this change, you can safely ignore this email."
            ),
            from_email=getattr(settings, "DEFAULT_FROM_EMAIL", "no-reply@smartbloodbank.local"),
            recipient_list=[user.email],
            fail_silently=False,
        )
        return True

    @staticmethod
    @transaction.atomic
    def confirm_password_reset(uidb64: str, token: str, new_password: str) -> CustomUser:
        """
        Validates reset token, enforces password validators, sets new password,
        and revokes all outstanding refresh tokens.
        """
        try:
            uid = force_str(urlsafe_base64_decode(uidb64))
            user = CustomUser.objects.get(pk=uid, is_active=True)
        except (TypeError, ValueError, OverflowError, CustomUser.DoesNotExist):
            raise ValidationError("Invalid reset link or user ID.")

        if not default_token_generator.check_token(user, token):
            raise ValidationError("Password reset token is invalid or has expired.")

        validate_password(new_password, user=user)
        user.set_password(new_password)
        user.save(update_fields=["password", "updated_at"])
        UserService.revoke_all_user_tokens(user)
        return user

    @staticmethod
    @transaction.atomic
    def update_user_role(
        user: CustomUser,
        new_role: str,
        assigned_by: CustomUser,
        reason: str = "",
        client_ip: Optional[str] = None,
    ) -> CustomUser:
        """
        Enforces hierarchical RBAC rules for role assignment and records an audit trail.
        """
        caller_is_sysadmin = (
            assigned_by.role in [UserRole.SYSTEM_ADMIN, UserRole.SUPER_ADMIN]
            or assigned_by.is_superuser
        )

        if not caller_is_sysadmin:
            # Blood Bank Admin can only manage non-admin staff of their own blood bank
            if assigned_by.role == UserRole.BANK_ADMIN:
                if user.id == assigned_by.id:
                    raise PermissionDenied("You cannot modify your own role.")
                if user.role in [UserRole.SYSTEM_ADMIN, UserRole.SUPER_ADMIN, UserRole.BANK_ADMIN]:
                    raise PermissionDenied("Blood Bank Admins cannot modify administrative accounts.")
                if not assigned_by.blood_bank_id or assigned_by.blood_bank_id != user.blood_bank_id:
                    raise PermissionDenied("Blood Bank Admins can only assign roles within their own blood bank.")
                if new_role not in [UserRole.BANK_STAFF, UserRole.LAB_TECH]:
                    raise PermissionDenied("Blood Bank Admins can only assign Blood Bank Staff roles.")
            else:
                raise PermissionDenied("You do not have permission to modify roles.")

        old_role = user.role
        if old_role != new_role:
            user.role = new_role
            user.save(update_fields=["role", "updated_at"])
            store_ip = os.getenv("AUDIT_STORE_CLIENT_IP", "false").lower() in ("true", "1", "yes")
            UserRoleAudit.objects.create(
                user=user,
                previous_role=old_role,
                new_role=new_role,
                assigned_by=assigned_by,
                reason=reason,
                assigned_from_ip=client_ip if store_ip else None,
            )
            UserService.revoke_all_user_tokens(user)
        return user

    @staticmethod
    @transaction.atomic
    def associate_facility(
        user: CustomUser,
        blood_bank: Optional[BloodBank],
        hospital: Optional[Hospital],
        assigned_by: CustomUser
    ) -> CustomUser:
        """
        Associates user with a healthcare facility with permission checks.
        """
        caller_is_sysadmin = (
            assigned_by.role in [UserRole.SYSTEM_ADMIN, UserRole.SUPER_ADMIN]
            or assigned_by.is_superuser
        )

        if not caller_is_sysadmin:
            if assigned_by.role == UserRole.BANK_ADMIN:
                if user.role in [UserRole.SYSTEM_ADMIN, UserRole.SUPER_ADMIN, UserRole.BANK_ADMIN]:
                    raise PermissionDenied("Blood Bank Admins cannot modify administrative accounts.")
                if not assigned_by.blood_bank_id or user.blood_bank_id != assigned_by.blood_bank_id:
                    raise PermissionDenied("Blood Bank Admins can only manage staff within their own blood bank.")
                if not blood_bank or blood_bank.id != assigned_by.blood_bank_id:
                    raise PermissionDenied("Blood Bank Admins cannot assign or detach staff from their blood bank.")
                if hospital is not None:
                    raise PermissionDenied("Blood Bank Admins cannot associate hospital facilities.")
            else:
                raise PermissionDenied("You do not have permission to associate facilities.")

        user.blood_bank = blood_bank
        user.hospital = hospital
        user.save(update_fields=["blood_bank", "hospital", "updated_at"])
        return user

    @staticmethod
    @transaction.atomic
    def set_user_active(
        user: CustomUser,
        is_active: bool,
        acted_by: CustomUser,
        reason: str = "",
    ) -> CustomUser:
        """
        Activates or deactivates a user account with hierarchical RBAC and self-lockout protection.
        Deactivation immediately revokes all outstanding JWT refresh tokens.
        """
        if user.id == acted_by.id and not is_active:
            raise PermissionDenied("You cannot deactivate your own account.")

        caller_is_sysadmin = (
            acted_by.role in [UserRole.SYSTEM_ADMIN, UserRole.SUPER_ADMIN]
            or acted_by.is_superuser
        )
        if not caller_is_sysadmin:
            if acted_by.role == UserRole.BANK_ADMIN:
                if user.role in [UserRole.SYSTEM_ADMIN, UserRole.SUPER_ADMIN, UserRole.BANK_ADMIN]:
                    raise PermissionDenied("Blood Bank Admins cannot modify administrative accounts.")
                if not acted_by.blood_bank_id or user.blood_bank_id != acted_by.blood_bank_id:
                    raise PermissionDenied("Blood Bank Admins can only manage staff within their own blood bank.")
            else:
                raise PermissionDenied("You do not have permission to activate or deactivate accounts.")

        user.is_active = bool(is_active)
        user.save(update_fields=["is_active", "updated_at"])
        if not user.is_active:
            UserService.revoke_all_user_tokens(user)

        from notifications.models import NotificationCategory
        from notifications.services import NotificationService
        from common.models import AlertSeverity

        NotificationService.notify_user(
            recipient=user,
            title="Account Activated" if user.is_active else "Account Deactivated",
            message=(
                f"Your account was {'activated' if user.is_active else 'deactivated'} by {acted_by.username}."
                + (f" Reason: {reason}" if reason else "")
            ),
            category=NotificationCategory.ADMIN,
            severity=AlertSeverity.INFO if user.is_active else AlertSeverity.WARNING,
            blood_bank=user.blood_bank,
            related_object_type="CustomUser",
            related_object_id=user.id,
        )
        return user

    @staticmethod
    def invalidate_token(refresh_token_str: str) -> bool:
        """
        Blacklists a JWT refresh token to prevent further access.
        """
        try:
            token = RefreshToken(refresh_token_str)
            token.blacklist()
            return True
        except TokenError as e:
            raise ValidationError(str(e))
