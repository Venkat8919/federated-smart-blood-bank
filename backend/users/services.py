"""
Business logic services for user management and RBAC.
"""

from django.db import transaction
from users.models import CustomUser, UserRoleAudit
from common.models import UserRole


class UserService:
    @staticmethod
    @transaction.atomic
    def register_user(username, email, password, role=UserRole.DONOR, **extra_fields):
        """
        Creates and registers a new user with proper password hashing.
        """
        user = CustomUser(
            username=username,
            email=email,
            role=role,
            **extra_fields
        )
        user.set_password(password)
        user.save()
        return user

    @staticmethod
    @transaction.atomic
    def update_user_role(user: CustomUser, new_role: str, assigned_by: CustomUser, reason: str = ""):
        """
        Updates user role and logs immutable audit trail.
        """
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
