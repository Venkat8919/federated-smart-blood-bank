"""
URL configuration for Federated Smart Blood Bank.
"""

from django.contrib import admin
from django.urls import path, include
from django.http import JsonResponse
from django.conf import settings
from datetime import datetime, timezone

def health_check(request):
    """
    Basic initialization health check endpoint.
    Reports API status and configured database engine.
    """
    db_engine = settings.DATABASES["default"]["ENGINE"].split(".")[-1]
    return JsonResponse({
        "status": "online",
        "service": "Federated Smart Blood Bank API",
        "version": "1.0.0",
        "database_backend": db_engine,
        "debug_mode": settings.DEBUG,
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "message": "Django API Online & Initialized"
    })

urlpatterns = [
    path("admin/", admin.site.urls),
    path("api/v1/health/", health_check, name="api-health"),
]
