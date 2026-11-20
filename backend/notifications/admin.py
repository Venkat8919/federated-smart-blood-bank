"""
Admin registration for SystemAlert
"""

from django.contrib import admin
from notifications.models import SystemAlert


@admin.register(SystemAlert)
class SystemAlertAdmin(admin.ModelAdmin):
    list_display = ("title", "blood_bank", "severity", "is_resolved", "created_at", "resolved_at")
    list_filter = ("severity", "is_resolved", "created_at")
    search_fields = ("title", "message", "blood_bank__name")
