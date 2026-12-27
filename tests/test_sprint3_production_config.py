"""
Sprint 3 Production Configuration & Security Settings Test Suite.

Directly loads and validates backend/config/settings_prod.py across valid and
invalid environment matrices without weakening production defaults or relying
on coverage exclusions.
"""

import importlib
import os
import sys
import tempfile
import unittest.mock as mock

from django.core.exceptions import ImproperlyConfigured
from django.test import SimpleTestCase


BASE_PROD_ENV = {
    "DJANGO_SECRET_KEY": "ProdTest!Key#9876543210_abcdefghijklmnopqrstuvwxyz_012345",
    "DJANGO_ALLOWED_HOSTS": "bloodbank.example.org, localhost, backend",
    "DB_NAME": "smartbloodbank_prod",
    "DB_USER": "sbb_prod",
    "DB_PASSWORD": "StrongDbPassword!2026",
    "DB_HOST": "db",
    "DB_PORT": "5432",
    "DB_SSLMODE": "require",
    "DB_CONN_MAX_AGE": "120",
    "CORS_ALLOWED_ORIGINS": "https://bloodbank.example.org, *",
    "CSRF_TRUSTED_ORIGINS": "https://bloodbank.example.org",
    "CELERY_BROKER_URL": "redis://:redispass@redis:6379/0",
    "CELERY_RESULT_BACKEND": "redis://:redispass@redis:6379/1",
    "REDIS_CACHE_URL": "",
    "SECURE_SSL_REDIRECT": "True",
    "SECURE_HSTS_SECONDS": "31536000",
    "EMAIL_HOST": "smtp.example.org",
    "EMAIL_PORT": "587",
    "EMAIL_USE_TLS": "True",
    "THROTTLE_ANON": "25/min",
    "THROTTLE_USER": "250/min",
    "THROTTLE_AUTH": "8/min",
    "THROTTLE_PASSWORD_RESET": "3/hour",
    "DJANGO_LOG_DIR": "",
}


def _load_settings_prod(env_overrides=None, clear_keys=()):
    env = dict(BASE_PROD_ENV)
    for key in clear_keys:
        env.pop(key, None)
    if env_overrides:
        env.update(env_overrides)

    # Clear target env vars so ambient shell values never leak into assertions
    patch_env = {k: "" for k in (
        "DJANGO_SECRET_KEY", "DJANGO_ALLOWED_HOSTS", "DB_NAME", "DB_USER",
        "DB_PASSWORD", "DB_HOST", "DB_PORT", "DB_SSLMODE", "DB_CONN_MAX_AGE",
        "CORS_ALLOWED_ORIGINS", "CSRF_TRUSTED_ORIGINS", "CELERY_BROKER_URL",
        "CELERY_RESULT_BACKEND", "REDIS_CACHE_URL", "CACHE_DEFAULT_TIMEOUT",
        "SECURE_SSL_REDIRECT", "SECURE_HSTS_SECONDS", "EMAIL_HOST", "EMAIL_PORT",
        "EMAIL_USE_TLS", "DJANGO_EMAIL_BACKEND", "CELERY_TASK_ALWAYS_EAGER",
        "THROTTLE_ANON", "THROTTLE_USER", "THROTTLE_AUTH",
        "THROTTLE_PASSWORD_RESET", "DJANGO_LOG_DIR",
    )}
    patch_env.update(env)

    mod_name = "config.settings_prod"
    saved = sys.modules.pop(mod_name, None)
    try:
        with mock.patch.dict(os.environ, patch_env, clear=False):
            return importlib.import_module(mod_name)
    finally:
        # Leave sys.modules clean for subsequent tests
        sys.modules.pop(mod_name, None)
        if saved is not None:
            sys.modules[mod_name] = saved


class ProductionSettingsValidationTestCase(SimpleTestCase):
    def test_valid_production_settings_hardening(self):
        mod = _load_settings_prod()
        self.assertFalse(mod.DEBUG)
        self.assertEqual(mod.ALLOWED_HOSTS, ["bloodbank.example.org", "localhost", "backend"])

        # PostgreSQL & SSL settings
        db = mod.DATABASES["default"]
        self.assertEqual(db["ENGINE"], "django.db.backends.postgresql")
        self.assertEqual(db["NAME"], "smartbloodbank_prod")
        self.assertEqual(db["USER"], "sbb_prod")
        self.assertEqual(db["HOST"], "db")
        self.assertEqual(db["PORT"], "5432")
        self.assertEqual(db["CONN_MAX_AGE"], 120)
        self.assertEqual(db["OPTIONS"]["sslmode"], "require")

        # HTTPS / TLS / Secure cookie headers
        self.assertTrue(mod.SECURE_SSL_REDIRECT)
        self.assertEqual(mod.SECURE_REDIRECT_EXEMPT, [r"^api/v1/health/$"])
        self.assertEqual(mod.SECURE_PROXY_SSL_HEADER, ("HTTP_X_FORWARDED_PROTO", "https"))
        self.assertEqual(mod.SECURE_HSTS_SECONDS, 31536000)
        self.assertTrue(mod.SECURE_HSTS_INCLUDE_SUBDOMAINS)
        self.assertTrue(mod.SECURE_HSTS_PRELOAD)
        self.assertTrue(mod.SESSION_COOKIE_SECURE)
        self.assertTrue(mod.SESSION_COOKIE_HTTPONLY)
        self.assertEqual(mod.SESSION_COOKIE_SAMESITE, "Lax")
        self.assertTrue(mod.CSRF_COOKIE_SECURE)
        self.assertTrue(mod.CSRF_COOKIE_HTTPONLY)
        self.assertEqual(mod.CSRF_COOKIE_SAMESITE, "Lax")
        self.assertTrue(mod.SECURE_CONTENT_TYPE_NOSNIFF)
        self.assertEqual(mod.SECURE_REFERRER_POLICY, "same-origin")
        self.assertEqual(mod.X_FRAME_OPTIONS, "DENY")

        # CORS strips wildcard '*' and forbids allow-all
        self.assertFalse(mod.CORS_ALLOW_ALL_ORIGINS)
        self.assertEqual(mod.CORS_ALLOWED_ORIGINS, ["https://bloodbank.example.org"])
        self.assertEqual(mod.CSRF_TRUSTED_ORIGINS, ["https://bloodbank.example.org"])

        # Redis cache auto-derived to DB /2 from CELERY_BROKER_URL
        cache_cfg = mod.CACHES["default"]
        self.assertEqual(cache_cfg["BACKEND"], "django.core.cache.backends.redis.RedisCache")
        self.assertEqual(cache_cfg["LOCATION"], "redis://:redispass@redis:6379/2")
        self.assertEqual(cache_cfg["KEY_PREFIX"], "sbb")
        self.assertEqual(cache_cfg["TIMEOUT"], 300)

        # DRF JSON-only renderer & throttle rates
        self.assertEqual(mod.REST_FRAMEWORK["DEFAULT_RENDERER_CLASSES"], ("rest_framework.renderers.JSONRenderer",))
        self.assertEqual(mod.REST_FRAMEWORK["DEFAULT_THROTTLE_RATES"]["anon"], "25/min")
        self.assertEqual(mod.REST_FRAMEWORK["DEFAULT_THROTTLE_RATES"]["user"], "250/min")
        self.assertEqual(mod.REST_FRAMEWORK["DEFAULT_THROTTLE_RATES"]["auth"], "8/min")
        self.assertEqual(mod.REST_FRAMEWORK["DEFAULT_THROTTLE_RATES"]["password_reset"], "3/hour")

        # Email & Celery schedule
        self.assertEqual(mod.EMAIL_BACKEND, "django.core.mail.backends.smtp.EmailBackend")
        self.assertEqual(mod.EMAIL_HOST, "smtp.example.org")
        self.assertEqual(mod.EMAIL_PORT, 587)
        self.assertTrue(mod.EMAIL_USE_TLS)
        self.assertFalse(mod.CELERY_TASK_ALWAYS_EAGER)
        self.assertTrue(mod.CELERY_TASK_ACKS_LATE)
        self.assertIn("sweep-expired-units-hourly", mod.CELERY_BEAT_SCHEDULE)
        self.assertIn("check-shortages-and-alerts-30m", mod.CELERY_BEAT_SCHEDULE)

    def test_explicit_redis_cache_url_sslmode_and_http_redirect_toggle(self):
        mod = _load_settings_prod(
            {
                "DB_SSLMODE": "prefer",
                "SECURE_SSL_REDIRECT": "False",
                "REDIS_CACHE_URL": "redis://:custom@cache-host:6380/5",
                "CACHE_DEFAULT_TIMEOUT": "600",
                "EMAIL_USE_TLS": "False",
                "CELERY_TASK_ALWAYS_EAGER": "True",
            }
        )
        self.assertEqual(mod.DATABASES["default"]["OPTIONS"]["sslmode"], "prefer")
        self.assertFalse(mod.SECURE_SSL_REDIRECT)
        self.assertEqual(mod.CACHES["default"]["LOCATION"], "redis://:custom@cache-host:6380/5")
        self.assertEqual(mod.CACHES["default"]["TIMEOUT"], 600)
        self.assertFalse(mod.EMAIL_USE_TLS)
        self.assertTrue(mod.CELERY_TASK_ALWAYS_EAGER)

    def test_invalid_secret_keys_rejected(self):
        for bad_secret in ("", "short", "django-insecure-" + "x" * 60):
            with self.subTest(secret=bad_secret[:20]):
                with self.assertRaises(ImproperlyConfigured):
                    _load_settings_prod({"DJANGO_SECRET_KEY": bad_secret})

    def test_missing_allowed_hosts_and_db_password_rejected(self):
        with self.assertRaises(ImproperlyConfigured):
            _load_settings_prod({"DJANGO_ALLOWED_HOSTS": "  ,  "})
        with self.assertRaises(ImproperlyConfigured):
            _load_settings_prod({"DB_PASSWORD": ""})

    def test_optional_rotating_file_logging_directory(self):
        import logging
        with tempfile.TemporaryDirectory() as tmpdir:
            mod = _load_settings_prod({"DJANGO_LOG_DIR": tmpdir})
            try:
                self.assertIn("file", mod.LOGGING["handlers"])
                self.assertEqual(
                    mod.LOGGING["handlers"]["file"]["filename"],
                    os.path.join(tmpdir, "smartbloodbank.log"),
                )
                self.assertIn("file", mod.LOGGING["root"]["handlers"])
            finally:
                mod.LOGGING["handlers"].pop("file", None)
                mod.LOGGING["root"]["handlers"] = ["console"]
                for logger_name in ("django", "django.request", "smartbloodbank"):
                    mod.LOGGING["loggers"][logger_name]["handlers"] = ["console"]
                for h in list(logging.root.handlers):
                    if getattr(h, "baseFilename", "").startswith(tmpdir):
                        h.close()
                        logging.root.removeHandler(h)

    def test_whitenoise_middleware_when_installed(self):
        mod = _load_settings_prod()
        self.assertIn("whitenoise.middleware.WhiteNoiseMiddleware", mod.MIDDLEWARE)
        self.assertEqual(
            mod.STORAGES["staticfiles"]["BACKEND"],
            "whitenoise.storage.CompressedManifestStaticFilesStorage",
        )
