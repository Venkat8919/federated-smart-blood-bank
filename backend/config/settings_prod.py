"""
Production Django settings for Federated Smart Blood Bank.
Requires explicit environment variables; refuses to start with insecure defaults.
Usage: DJANGO_SETTINGS_MODULE=config.settings_prod
"""

import importlib.util
import os
from django.core.exceptions import ImproperlyConfigured

from .settings import *  # noqa: F401, F403

DEBUG = False

# Mandatory strong secret key (never fall back to insecure dev key)
_raw_secret = os.getenv("DJANGO_SECRET_KEY", "").strip()
if not _raw_secret or _raw_secret.startswith("django-insecure") or len(_raw_secret) < 50:
    raise ImproperlyConfigured(
        "DJANGO_SECRET_KEY must be set to a unique random value >= 50 chars in production."
    )
SECRET_KEY = _raw_secret

# Strict host allowlist
_hosts = [h.strip() for h in os.getenv("DJANGO_ALLOWED_HOSTS", "").split(",") if h.strip()]
if not _hosts:
    raise ImproperlyConfigured("DJANGO_ALLOWED_HOSTS must be explicitly configured in production.")
ALLOWED_HOSTS = _hosts

# Strict PostgreSQL (never SQLite in production)
DATABASES = {
    "default": {
        "ENGINE": "django.db.backends.postgresql",
        "NAME": os.getenv("DB_NAME", "smartbloodbank_db"),
        "USER": os.getenv("DB_USER", "postgres"),
        "PASSWORD": os.environ.get("DB_PASSWORD", ""),
        "HOST": os.getenv("DB_HOST", "db"),
        "PORT": os.getenv("DB_PORT", "5432"),
        "CONN_MAX_AGE": int(os.getenv("DB_CONN_MAX_AGE", "").strip() or "60"),
        "OPTIONS": {
            "sslmode": os.getenv("DB_SSLMODE", "prefer"),
        },
    }
}
if not DATABASES["default"]["PASSWORD"]:
    raise ImproperlyConfigured("DB_PASSWORD must be explicitly configured in production.")

# HTTPS / TLS / Secure Cookies / Security Headers
SECURE_SSL_REDIRECT = os.getenv("SECURE_SSL_REDIRECT", "True").lower() in ("true", "1")
# Keep internal container health probe exempt so HTTP localhost checks never 301-redirect
SECURE_REDIRECT_EXEMPT = [r"^api/v1/health/$"]
SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")
SECURE_HSTS_SECONDS = int(os.getenv("SECURE_HSTS_SECONDS", "").strip() or "31536000")
SECURE_HSTS_INCLUDE_SUBDOMAINS = True
SECURE_HSTS_PRELOAD = True
SESSION_COOKIE_SECURE = True
SESSION_COOKIE_HTTPONLY = True
SESSION_COOKIE_SAMESITE = "Lax"
CSRF_COOKIE_SECURE = True
CSRF_COOKIE_HTTPONLY = True
CSRF_COOKIE_SAMESITE = "Lax"
SECURE_CONTENT_TYPE_NOSNIFF = True
SECURE_REFERRER_POLICY = "same-origin"
X_FRAME_OPTIONS = "DENY"

# CORS & CSRF strict allowlists (no wildcard allowed)
CORS_ALLOWED_ORIGINS = [
    o.strip() for o in os.getenv("CORS_ALLOWED_ORIGINS", "").split(",") if o.strip() and o.strip() != "*"
]
CORS_ALLOW_ALL_ORIGINS = False
CSRF_TRUSTED_ORIGINS = [
    o.strip() for o in os.getenv("CSRF_TRUSTED_ORIGINS", "").split(",") if o.strip()
]

# Static assets via WhiteNoise if installed
if importlib.util.find_spec("whitenoise") is not None:
    MIDDLEWARE = [
        MIDDLEWARE[0],  # CorsMiddleware
        MIDDLEWARE[1],  # SecurityMiddleware
        "whitenoise.middleware.WhiteNoiseMiddleware",
        *MIDDLEWARE[2:],
    ]
    STORAGES = {
        "default": {"BACKEND": "django.core.files.storage.FileSystemStorage"},
        "staticfiles": {"BACKEND": "whitenoise.storage.CompressedManifestStaticFilesStorage"},
    }

# Production DRF: JSON-only + strict rate limiting
REST_FRAMEWORK = {
    **REST_FRAMEWORK,
    "DEFAULT_RENDERER_CLASSES": (
        "rest_framework.renderers.JSONRenderer",
    ),
    "DEFAULT_THROTTLE_CLASSES": (
        "rest_framework.throttling.AnonRateThrottle",
        "rest_framework.throttling.UserRateThrottle",
        "rest_framework.throttling.ScopedRateThrottle",
    ),
    "DEFAULT_THROTTLE_RATES": {
        "anon": os.getenv("THROTTLE_ANON", "30/min"),
        "user": os.getenv("THROTTLE_USER", "300/min"),
        "auth": os.getenv("THROTTLE_AUTH", "10/min"),
        "password_reset": os.getenv("THROTTLE_PASSWORD_RESET", "5/hour"),
    },
}

# Email: require explicit SMTP config in production (never leak tokens to stdout)
EMAIL_BACKEND = os.getenv("DJANGO_EMAIL_BACKEND", "").strip() or "django.core.mail.backends.smtp.EmailBackend"
EMAIL_HOST = os.getenv("EMAIL_HOST", "")
EMAIL_PORT = int(os.getenv("EMAIL_PORT", "").strip() or "587")
EMAIL_HOST_USER = os.getenv("EMAIL_HOST_USER", "")
EMAIL_HOST_PASSWORD = os.getenv("EMAIL_HOST_PASSWORD", "")
EMAIL_USE_TLS = os.getenv("EMAIL_USE_TLS", "True").lower() in ("true", "1")

# Celery + Redis scheduler & shared cache (prevents per-worker LocMem throttle drift)
CELERY_BROKER_URL = os.getenv("CELERY_BROKER_URL", "redis://redis:6379/0")
CELERY_RESULT_BACKEND = os.getenv("CELERY_RESULT_BACKEND", "redis://redis:6379/1")
_redis_cache_url = os.getenv("REDIS_CACHE_URL", "").strip()
if not _redis_cache_url:
    _redis_base = CELERY_BROKER_URL.rsplit("/", 1)[0] if "/" in CELERY_BROKER_URL else CELERY_BROKER_URL
    _redis_cache_url = f"{_redis_base}/2"

CACHES = {
    "default": {
        "BACKEND": "django.core.cache.backends.redis.RedisCache",
        "LOCATION": _redis_cache_url,
        "KEY_PREFIX": "sbb",
        "TIMEOUT": int(os.getenv("CACHE_DEFAULT_TIMEOUT", "").strip() or "300"),
    }
}
CELERY_TASK_ALWAYS_EAGER = os.getenv("CELERY_TASK_ALWAYS_EAGER", "False").lower() in ("true", "1")
CELERY_TASK_ACKS_LATE = True
CELERY_WORKER_PREFETCH_MULTIPLIER = 1
CELERY_TIMEZONE = TIME_ZONE
CELERY_BEAT_SCHEDULE = {
    "sweep-expired-units-hourly": {
        "task": "inventory.tasks.sweep_expired_units_task",
        "schedule": 3600.0,
    },
    "check-shortages-and-alerts-30m": {
        "task": "inventory.tasks.check_shortages_and_alerts_task",
        "schedule": 1800.0,
    },
    "check-storage-excursions-15m": {
        "task": "inventory.tasks.check_storage_excursions_task",
        "schedule": 900.0,
    },
    "refresh-forecasts-daily": {
        "task": "inventory.tasks.refresh_demand_forecasts_task",
        "schedule": 86400.0,
    },
    "daily-audit-summary-rollup": {
        "task": "inventory.tasks.generate_daily_audit_summary_task",
        "schedule": 86400.0,
    },
}

# Production logging (optional rotating file when DJANGO_LOG_DIR is provided)
_log_dir = os.getenv("DJANGO_LOG_DIR", "").strip()
if _log_dir:
    os.makedirs(_log_dir, exist_ok=True)
    LOGGING["handlers"]["file"] = {
        "class": "logging.handlers.RotatingFileHandler",
        "filename": os.path.join(_log_dir, "smartbloodbank.log"),
        "maxBytes": 10 * 1024 * 1024,
        "backupCount": 5,
        "formatter": "verbose",
    }
    LOGGING["root"]["handlers"] = ["console", "file"]
    LOGGING["loggers"]["django"]["handlers"] = ["console", "file"]
    LOGGING["loggers"]["django.request"]["handlers"] = ["console", "file"]
    LOGGING["loggers"]["smartbloodbank"]["handlers"] = ["console", "file"]
    LOGGING["loggers"]["smartbloodbank"]["level"] = "INFO"
