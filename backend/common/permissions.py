"""
Role-Based Access Control (RBAC) Permission Classes
"""

from rest_framework import permissions
from common.models import UserRole


class IsSuperAdmin(permissions.BasePermission):
    """Allows access only to Super Administrators."""
    def has_permission(self, request, view):
        return bool(
            request.user and request.user.is_authenticated and
            (request.user.role == UserRole.SUPER_ADMIN or request.user.is_superuser)
        )


class IsBankAdmin(permissions.BasePermission):
    """Allows access only to Blood Bank Medical Officers / Administrators."""
    def has_permission(self, request, view):
        return bool(
            request.user and request.user.is_authenticated and
            request.user.role in [UserRole.BANK_ADMIN, UserRole.SUPER_ADMIN]
        )


class IsBankStaff(permissions.BasePermission):
    """Allows access to Blood Bank Administrators and Lab Technicians."""
    def has_permission(self, request, view):
        return bool(
            request.user and request.user.is_authenticated and
            request.user.role in [UserRole.BANK_ADMIN, UserRole.LAB_TECH, UserRole.SUPER_ADMIN]
        )


class IsHospitalUser(permissions.BasePermission):
    """Allows access to Hospital Requisition Staff."""
    def has_permission(self, request, view):
        return bool(
            request.user and request.user.is_authenticated and
            request.user.role in [UserRole.HOSPITAL_USER, UserRole.SUPER_ADMIN]
        )


class IsDonorUser(permissions.BasePermission):
    """Allows access to Registered Donors."""
    def has_permission(self, request, view):
        return bool(
            request.user and request.user.is_authenticated and
            request.user.role == UserRole.DONOR
        )


class IsBankStaffOrReadOnly(permissions.BasePermission):
    """Read access for authenticated users, write access strictly for Bank Staff."""
    def has_permission(self, request, view):
        if not (request.user and request.user.is_authenticated):
            return False
        if request.method in permissions.SAFE_METHODS:
            return True
        return request.user.role in [UserRole.BANK_ADMIN, UserRole.LAB_TECH, UserRole.SUPER_ADMIN]
