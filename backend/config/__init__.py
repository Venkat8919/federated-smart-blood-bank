"""
Ensure Celery app is imported when Django starts (if Celery is installed).
"""

from .celery import app as celery_app

__all__ = ("celery_app",)
