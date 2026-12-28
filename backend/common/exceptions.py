"""
Centralized DRF exception handler to prevent leaking internal tracebacks
and return clinically safe HTTP status codes for domain/integrity errors.
"""

from django.core.exceptions import (
    PermissionDenied as DjangoPermissionDenied,
    ValidationError as DjangoValidationError,
)
from django.db import DatabaseError, IntegrityError, OperationalError
from django.db.models.deletion import ProtectedError
from rest_framework import status
from rest_framework.response import Response
from rest_framework.views import exception_handler


def custom_exception_handler(exc, context):
    response = exception_handler(exc, context)
    if response is not None:
        return response

    if isinstance(exc, ProtectedError):
        return Response(
            {
                "error": (
                    "Cannot delete this record because it is referenced by "
                    "protected clinical or audit records."
                )
            },
            status=status.HTTP_409_CONFLICT,
        )

    if isinstance(exc, IntegrityError):
        return Response(
            {
                "error": (
                    "A record with this unique information already exists "
                    "or violates a database constraint."
                )
            },
            status=status.HTTP_409_CONFLICT,
        )

    if isinstance(exc, (OperationalError, DatabaseError)):
        return Response(
            {
                "error": (
                    "Database service is temporarily unavailable. "
                    "Please verify PostgreSQL is running and try again."
                )
            },
            status=status.HTTP_503_SERVICE_UNAVAILABLE,
        )

    if isinstance(exc, DjangoValidationError):
        if hasattr(exc, "message_dict"):
            return Response(exc.message_dict, status=status.HTTP_400_BAD_REQUEST)
        messages = exc.messages if hasattr(exc, "messages") else [str(exc)]
        return Response({"error": "; ".join(messages)}, status=status.HTTP_400_BAD_REQUEST)

    if isinstance(exc, DjangoPermissionDenied):
        return Response(
            {"error": str(exc) or "Permission denied."},
            status=status.HTTP_403_FORBIDDEN,
        )

    return None
