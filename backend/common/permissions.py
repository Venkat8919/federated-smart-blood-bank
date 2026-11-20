"""
Role-Based Access Control (RBAC) Permission Classes
Enforced strictly on the backend across all API endpoints.
"""

from rest_framework import permissions
from common.models import UserRole


class IsSystemAdmin(permissions.BasePermission):
    """
    Allows access only to System Administrators and superusers.
    """
    def has_permission(self, request, view):
        return bool(
            request.user and request.user.is_authenticated and
            (request.user.role in [UserRole.SYSTEM_ADMIN, UserRole.SUPER_ADMIN] or request.user.is_superuser)
        )


# Backward-compatible alias
IsSuperAdmin = IsSystemAdmin


class IsBankAdmin(permissions.BasePermission):
    """
    Allows access to Blood Bank Administrators and System Administrators.
    """
    def has_permission(self, request, view):
        return bool(
            request.user and request.user.is_authenticated and
            (request.user.role in [UserRole.BANK_ADMIN, UserRole.SYSTEM_ADMIN, UserRole.SUPER_ADMIN] or request.user.is_superuser)
        )


class IsBankStaff(permissions.BasePermission):
    """
    Allows access to Blood Bank Staff, Blood Bank Administrators, and System Administrators.
    """
    def has_permission(self, request, view):
        return bool(
            request.user and request.user.is_authenticated and
            (request.user.role in [
                UserRole.BANK_STAFF, UserRole.LAB_TECH,
                UserRole.BANK_ADMIN, UserRole.SYSTEM_ADMIN, UserRole.SUPER_ADMIN
            ] or request.user.is_superuser)
        )


class IsHospitalStaff(permissions.BasePermission):
    """
    Allows access to Hospital Staff and System Administrators.
    """
    def has_permission(self, request, view):
        return bool(
            request.user and request.user.is_authenticated and
            (request.user.role in [
                UserRole.HOSPITAL_STAFF, UserRole.HOSPITAL_USER,
                UserRole.SYSTEM_ADMIN, UserRole.SUPER_ADMIN
            ] or request.user.is_superuser)
        )


# Backward-compatible alias
IsHospitalUser = IsHospitalStaff


class IsDonorUser(permissions.BasePermission):
    """
    Allows access to Registered Donors.
    """
    def has_permission(self, request, view):
        return bool(
            request.user and request.user.is_authenticated and
            request.user.role == UserRole.DONOR
        )


class IsBankStaffOrReadOnly(permissions.BasePermission):
    """
    Read access for authenticated users; write access strictly for Bank Staff / Admins.
    """
    def has_permission(self, request, view):
        if not (request.user and request.user.is_authenticated):
            return False
        if request.method in permissions.SAFE_METHODS:
            return True
        return request.user.role in [
            UserRole.BANK_STAFF, UserRole.LAB_TECH,
            UserRole.BANK_ADMIN, UserRole.SYSTEM_ADMIN, UserRole.SUPER_ADMIN
        ] or request.user.is_superuser


class CanManageUser(permissions.BasePermission):
    """
    Object-level permission for user management:
    - System Administrator can manage any user.
    - Blood Bank Administrator can ONLY view/manage staff belonging to their own blood bank.
    - Regular staff and users cannot manage other users.
    """
    def has_permission(self, request, view):
        if not (request.user and request.user.is_authenticated):
            return False
        return (
            request.user.role in [UserRole.SYSTEM_ADMIN, UserRole.SUPER_ADMIN, UserRole.BANK_ADMIN]
            or request.user.is_superuser
        )

    def has_object_permission(self, request, view, obj):
        # Super/System admin can manage anyone
        if request.user.role in [UserRole.SYSTEM_ADMIN, UserRole.SUPER_ADMIN] or request.user.is_superuser:
            return True

        # Blood Bank admin can only manage staff in their own blood bank
        if request.user.role == UserRole.BANK_ADMIN:
            # Cannot manage system admin or other bank admins
            if obj.role in [UserRole.SYSTEM_ADMIN, UserRole.SUPER_ADMIN]:
                return False
            # Target must belong to the same blood bank
            if obj.blood_bank_id and request.user.blood_bank_id:
                return str(obj.blood_bank_id) == str(request.user.blood_bank_id)

        # A user can view their own profile
        if request.method in permissions.SAFE_METHODS and obj.id == request.user.id:
            return True

        return False
