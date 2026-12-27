"""
Celery application initialization for Federated Smart Blood Bank.
Loads cleanly even in lightweight environments where Celery is optional.
"""

import os

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings")

try:
    from celery import Celery

    app = Celery("smartbloodbank")
    app.config_from_object("django.conf:settings", namespace="CELERY")
    app.autodiscover_tasks()
except ImportError:
    app = None
