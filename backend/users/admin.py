"""
Django Admin configuration for CustomUser and UserRoleAudit
"""

from django.contrib import admin
from django.contrib.auth.admin import UserAdmin
from users.models import CustomUser, UserRoleAudit


@admin.register(CustomUser)
class CustomUserAdmin(UserAdmin):
    list_display = (
        "username", "email", "role", "blood_bank",
        "hospital", "is_verified", "is_staff", "is_active"
    )
    list_filter = ("role", "is_verified", "is_staff", "is_active")
    search_fields = ("username", "email", "phone_number")
    ordering = ("username",)

    fieldsets = UserAdmin.fieldsets + (
        ("Healthcare & RBAC Details", {
            "fields": ("role", "blood_bank", "hospital", "phone_number", "is_verified")
        }),
    )

    add_fieldsets = UserAdmin.add_fieldsets + (
        ("Healthcare & RBAC Details", {
            "fields": ("role", "blood_bank", "hospital", "phone_number", "is_verified")
        }),
    )


@admin.register(UserRoleAudit)
class UserRoleAuditAdmin(admin.ModelAdmin):
    list_display = ("user", "previous_role", "new_role", "assigned_by", "created_at")
    list_filter = ("new_role", "created_at")
    search_fields = ("user__username", "assigned_by__username")
    readonly_fields = ("created_at", "updated_at")
