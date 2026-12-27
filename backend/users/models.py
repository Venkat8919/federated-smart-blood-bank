"""
Custom User Model & RBAC Audit Entities
"""

import uuid
from django.contrib.auth.models import AbstractUser
from django.db import models
from django.db.models import Q
from django.db.models.functions import Lower
from common.models import UserRole, TimeStampedUUIDModel


class CustomUser(AbstractUser):
    """
    Enterprise Custom User with UUID PK and multi-tenant organizational linkages.
    """
    id = models.UUIDField(
        primary_key=True,
        default=uuid.uuid4,
        editable=False,
        help_text="Unique user identifier."
    )
    role = models.CharField(
        max_length=30,
        choices=UserRole.choices,
        default=UserRole.DONOR,
        help_text="Operational role determining RBAC permissions."
    )
    blood_bank = models.ForeignKey(
        "hospitals.BloodBank",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="staff_members",
        help_text="Associated blood bank facility if staff or admin."
    )
    hospital = models.ForeignKey(
        "hospitals.Hospital",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="staff_members",
        help_text="Associated hospital if hospital requisition officer."
    )
    phone_number = models.CharField(
        max_length=20,
        blank=True,
        null=True,
        help_text="Contact telephone number for emergency notifications."
    )
    is_verified = models.BooleanField(
        default=False,
        help_text="Whether medical/staff credentials have been verified."
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-date_joined"]
        constraints = [
            models.UniqueConstraint(
                Lower("email"),
                condition=~Q(email=""),
                name="uniq_customuser_email_ci",
            ),
        ]

    def __str__(self):
        return f"{self.username} ({self.get_role_display()})"


class UserRoleAudit(TimeStampedUUIDModel):
    """
    Immutable audit log for role changes and privilege escalations.
    """
    user = models.ForeignKey(
        CustomUser,
        on_delete=models.PROTECT,
        related_name="role_audits"
    )
    previous_role = models.CharField(
        max_length=30,
        choices=UserRole.choices
    )
    new_role = models.CharField(
        max_length=30,
        choices=UserRole.choices
    )
    assigned_by = models.ForeignKey(
        CustomUser,
        on_delete=models.SET_NULL,
        null=True,
        related_name="assigned_roles"
    )
    reason = models.TextField(blank=True, null=True)
    assigned_from_ip = models.GenericIPAddressField(
        null=True,
        blank=True,
        help_text="Populated strictly when AUDIT_STORE_CLIENT_IP=true (data-minimization default: null).",
    )

    def __str__(self):
        return f"Role change for {self.user.username}: {self.previous_role} -> {self.new_role}"
