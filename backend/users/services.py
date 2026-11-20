"""
Business logic services for User Authentication, JWT Tokens, Passwords, and RBAC Management.
"""

from typing import Tuple, Dict, Any, Optional
from django.db import transaction
from django.utils.http import urlsafe_base64_encode, urlsafe_base64_decode
from django.utils.encoding import force_bytes, force_str
from django.contrib.auth.tokens import default_token_generator
from django.core.exceptions import ValidationError, PermissionDenied
from rest_framework_simplejwt.tokens import RefreshToken
from rest_framework_simplejwt.exceptions import TokenError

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
    def change_password(user: CustomUser, old_password: str, new_password: str) -> bool:
        """
        Verifies old password and changes to new password.
        """
        if not user.check_password(old_password):
            raise ValidationError("Current password does not match.")
        user.set_password(new_password)
        user.save(update_fields=["password", "updated_at"])
        return True

    @staticmethod
    def request_password_reset(email: str) -> Tuple[str, str, CustomUser]:
        """
        Generates a secure cryptographic password reset token and uidb64.
        """
        try:
            user = CustomUser.objects.get(email__iexact=email)
        except CustomUser.DoesNotExist:
            raise ValidationError("No user found with the provided email address.")

        token = default_token_generator.make_token(user)
        uidb64 = urlsafe_base64_encode(force_bytes(user.pk))
        return uidb64, token, user

    @staticmethod
    @transaction.atomic
    def confirm_password_reset(uidb64: str, token: str, new_password: str) -> CustomUser:
        """
        Validates reset token and sets new password.
        """
        try:
            uid = force_str(urlsafe_base64_decode(uidb64))
            user = CustomUser.objects.get(pk=uid)
        except (TypeError, ValueError, OverflowError, CustomUser.DoesNotExist):
            raise ValidationError("Invalid reset link or user ID.")

        if not default_token_generator.check_token(user, token):
            raise ValidationError("Password reset token is invalid or has expired.")

        user.set_password(new_password)
        user.save(update_fields=["password", "updated_at"])
        return user

    @staticmethod
    @transaction.atomic
    def update_user_role(
        user: CustomUser,
        new_role: str,
        assigned_by: CustomUser,
        reason: str = ""
    ) -> CustomUser:
        """
        Enforces hierarchical RBAC rules for role assignment and records an audit trail.
        """
        caller_is_sysadmin = (
            assigned_by.role in [UserRole.SYSTEM_ADMIN, UserRole.SUPER_ADMIN]
            or assigned_by.is_superuser
        )

        if not caller_is_sysadmin:
            # Blood Bank Admin can only manage staff of their own blood bank
            if assigned_by.role == UserRole.BANK_ADMIN:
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
            UserRoleAudit.objects.create(
                user=user,
                previous_role=old_role,
                new_role=new_role,
                assigned_by=assigned_by,
                reason=reason
            )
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
                if blood_bank and blood_bank.id != assigned_by.blood_bank_id:
                    raise PermissionDenied("Blood Bank Admins cannot assign staff to other blood banks.")
                if hospital is not None:
                    raise PermissionDenied("Blood Bank Admins cannot associate hospital facilities.")
            else:
                raise PermissionDenied("You do not have permission to associate facilities.")

        user.blood_bank = blood_bank
        user.hospital = hospital
        user.save(update_fields=["blood_bank", "hospital", "updated_at"])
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
