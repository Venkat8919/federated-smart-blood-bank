"""
Role-Based Access Control (RBAC) & Tenant Isolation Permission Classes
Enforced strictly on the backend across all API endpoints.
"""

from rest_framework import permissions
from common.models import UserRole

SYSTEM_ADMIN_ROLES = (UserRole.SYSTEM_ADMIN, UserRole.SUPER_ADMIN)
BANK_ADMIN_ROLES = (UserRole.BANK_ADMIN, UserRole.SYSTEM_ADMIN, UserRole.SUPER_ADMIN)
BANK_STAFF_ROLES = (
    UserRole.BANK_STAFF,
    UserRole.LAB_TECH,
    UserRole.BANK_ADMIN,
    UserRole.SYSTEM_ADMIN,
    UserRole.SUPER_ADMIN,
)
HOSPITAL_STAFF_ROLES = (
    UserRole.HOSPITAL_STAFF,
    UserRole.HOSPITAL_USER,
    UserRole.SYSTEM_ADMIN,
    UserRole.SUPER_ADMIN,
)
CLINICAL_STAFF_ROLES = (
    UserRole.HOSPITAL_STAFF,
    UserRole.HOSPITAL_USER,
    UserRole.BANK_STAFF,
    UserRole.LAB_TECH,
    UserRole.BANK_ADMIN,
    UserRole.SYSTEM_ADMIN,
    UserRole.SUPER_ADMIN,
)


def is_authenticated(user) -> bool:
    return bool(user and user.is_authenticated)


def is_system_admin(user) -> bool:
    return is_authenticated(user) and (
        user.role in SYSTEM_ADMIN_ROLES or bool(user.is_superuser)
    )


def is_bank_admin(user) -> bool:
    return is_authenticated(user) and (
        user.role in BANK_ADMIN_ROLES or bool(user.is_superuser)
    )


def is_bank_staff(user) -> bool:
    return is_authenticated(user) and (
        user.role in BANK_STAFF_ROLES or bool(user.is_superuser)
    )


def is_hospital_staff(user) -> bool:
    return is_authenticated(user) and (
        user.role in HOSPITAL_STAFF_ROLES or bool(user.is_superuser)
    )


def is_clinical_staff(user) -> bool:
    return is_authenticated(user) and (
        user.role in CLINICAL_STAFF_ROLES or bool(user.is_superuser)
    )


def user_bank_id(user):
    return getattr(user, "blood_bank_id", None) if is_authenticated(user) else None


def user_hospital_id(user):
    return getattr(user, "hospital_id", None) if is_authenticated(user) else None


class IsSystemAdmin(permissions.BasePermission):
    """
    Allows access only to System Administrators and superusers.
    """
    def has_permission(self, request, view):
        return is_system_admin(request.user)


# Backward-compatible alias
IsSuperAdmin = IsSystemAdmin


class IsSystemAdminOrReadOnly(permissions.BasePermission):
    """
    Read access for authenticated users; writes strictly for System Administrators.
    """
    def has_permission(self, request, view):
        if not is_authenticated(request.user):
            return False
        if request.method in permissions.SAFE_METHODS:
            return True
        return is_system_admin(request.user)


class IsBankAdmin(permissions.BasePermission):
    """
    Allows access to Blood Bank Administrators and System Administrators.
    """
    def has_permission(self, request, view):
        return is_bank_admin(request.user)


class IsBankAdminOrReadOnly(permissions.BasePermission):
    """
    Read access for authenticated users; write access for Bank Admins / System Admins.
    """
    def has_permission(self, request, view):
        if not is_authenticated(request.user):
            return False
        if request.method in permissions.SAFE_METHODS:
            return True
        return is_bank_admin(request.user)


class IsBankStaff(permissions.BasePermission):
    """
    Allows access to Blood Bank Staff, Blood Bank Administrators, and System Administrators.
    """
    def has_permission(self, request, view):
        return is_bank_staff(request.user)


class IsHospitalStaff(permissions.BasePermission):
    """
    Allows access to Hospital Staff and System Administrators.
    """
    def has_permission(self, request, view):
        return is_hospital_staff(request.user)


# Backward-compatible alias
IsHospitalUser = IsHospitalStaff


class IsClinicalStaff(permissions.BasePermission):
    """
    Allows access to clinical personnel (Hospital Staff, Bank Staff, Bank Admins, System Admins).
    Blocks Donor accounts from clinical/operational data.
    """
    def has_permission(self, request, view):
        return is_clinical_staff(request.user)


class IsDonorUser(permissions.BasePermission):
    """
    Allows access to Registered Donors.
    """
    def has_permission(self, request, view):
        return is_authenticated(request.user) and request.user.role == UserRole.DONOR


class IsBankStaffOrReadOnly(permissions.BasePermission):
    """
    Read access for authenticated users; write access strictly for Bank Staff / Admins.
    """
    def has_permission(self, request, view):
        if not is_authenticated(request.user):
            return False
        if request.method in permissions.SAFE_METHODS:
            return True
        return is_bank_staff(request.user)


class IsBankAdminOwnerOrSystemAdmin(permissions.BasePermission):
    """
    Authenticated users may read (subject to queryset scoping);
    mutations require System Admin, or Bank Admin owning the facility/object.
    """
    def has_permission(self, request, view):
        if not is_authenticated(request.user):
            return False
        if request.method in permissions.SAFE_METHODS:
            return True
        return is_bank_admin(request.user)

    def has_object_permission(self, request, view, obj):
        if request.method in permissions.SAFE_METHODS:
            return True
        if is_system_admin(request.user):
            return True
        if request.user.role == UserRole.BANK_ADMIN and request.user.blood_bank_id:
            target_bank_id = getattr(obj, "blood_bank_id", None) or getattr(obj, "id", None)
            return str(target_bank_id) == str(request.user.blood_bank_id)
        return False


class IsBankStaffOwnerOrSystemAdmin(permissions.BasePermission):
    """
    Requires Bank Staff (or System Admin) and enforces object-level blood_bank match.
    """
    def has_permission(self, request, view):
        return is_bank_staff(request.user)

    def has_object_permission(self, request, view, obj):
        if is_system_admin(request.user):
            return True
        caller_bank_id = user_bank_id(request.user)
        target_bank_id = getattr(obj, "blood_bank_id", None)
        return bool(caller_bank_id and target_bank_id and str(caller_bank_id) == str(target_bank_id))


class CanManageUser(permissions.BasePermission):
    """
    Object-level permission for user management:
    - System Administrator can manage any user.
    - Blood Bank Administrator can ONLY view/manage non-admin staff belonging to their own blood bank.
    - Regular staff and users cannot manage other users.
    """
    def has_permission(self, request, view):
        return is_bank_admin(request.user)

    def has_object_permission(self, request, view, obj):
        if is_system_admin(request.user):
            return True

        # A user can view their own profile
        if request.method in permissions.SAFE_METHODS and obj.id == request.user.id:
            return True

        # Blood Bank admin can only manage non-admin staff in their own blood bank
        if request.user.role == UserRole.BANK_ADMIN:
            if obj.role in [UserRole.SYSTEM_ADMIN, UserRole.SUPER_ADMIN, UserRole.BANK_ADMIN]:
                return False
            if obj.blood_bank_id and request.user.blood_bank_id:
                return str(obj.blood_bank_id) == str(request.user.blood_bank_id)

        return False
