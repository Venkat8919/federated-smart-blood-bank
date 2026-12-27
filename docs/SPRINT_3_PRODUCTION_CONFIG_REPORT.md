# Sprint 3 Production Configuration Report

**Project:** Federated Smart Blood Bank  
**Date:** 2026-12-20  
**Module Tested:** [settings_prod.py](file:///c:/Users/venka/Desktop/smartbloodbank/backend/config/settings_prod.py)  
**Test Suite:** [test_sprint3_production_config.py](file:///c:/Users/venka/Desktop/smartbloodbank/tests/test_sprint3_production_config.py)  
**CI Enforcement:** [.github/workflows/ci.yml](file:///c:/Users/venka/Desktop/smartbloodbank/.github/workflows/ci.yml)

---

## 1. Summary

Sprint 3 removed the `*/settings_prod.py` coverage exclusion from CI and added direct unit tests loading `backend/config/settings_prod.py` across valid and invalid environment matrices. Running those tests uncovered a **real production startup bug**: empty-string environment variables (e.g., `CACHE_DEFAULT_TIMEOUT=""` from `.env` templates) crashed `int(os.getenv(..., "..."))` with `ValueError`. Fixing all five empty-string fallback expressions resolved the startup crash and achieved **`100.00%` coverage on `settings_prod.py` (`65/65` statements)** and **`86.03%` unfiltered coverage across `backend/`** (exceeding the `>= 85.00%` target with **zero** exclusion inflation).

---

## 2. Production Bug Found & Fixed

| File & Lines | Defect Found by Sprint 3 Tests | Fix Applied |
|---|---|---|
| `backend/config/settings_prod.py:38` | `int(os.getenv("DB_CONN_MAX_AGE", "60"))` crashed if `DB_CONN_MAX_AGE=""` | `int(os.getenv("DB_CONN_MAX_AGE", "").strip() or "60")` |
| `backend/config/settings_prod.py:52` | `int(os.getenv("SECURE_HSTS_SECONDS", "31536000"))` crashed if empty string | `int(os.getenv("SECURE_HSTS_SECONDS", "").strip() or "31536000")` |
| `backend/config/settings_prod.py:107` | `os.getenv("DJANGO_EMAIL_BACKEND", ...)` returned `""` if key existed blank | `os.getenv("DJANGO_EMAIL_BACKEND", "").strip() or "django.core.mail.backends.smtp.EmailBackend"` |
| `backend/config/settings_prod.py:109` | `int(os.getenv("EMAIL_PORT", "587"))` crashed if empty string | `int(os.getenv("EMAIL_PORT", "").strip() or "587")` |
| `backend/config/settings_prod.py:127` | `int(os.getenv("CACHE_DEFAULT_TIMEOUT", "300"))` crashed if `CACHE_DEFAULT_TIMEOUT=""` (`task-759` reproduced `ValueError` in 3 tests!) | `int(os.getenv("CACHE_DEFAULT_TIMEOUT", "").strip() or "300")` |

---

## 3. Verification Matrix (`6/6 PASS`, `0.049s`)

| Test Method (`ProductionSettingsValidationTestCase`) | Verified Behaviors |
|---|---|
| `test_valid_production_settings_hardening` | `DEBUG=False`; explicit `ALLOWED_HOSTS`; PostgreSQL engine, `CONN_MAX_AGE=120`, `sslmode=require`; `SECURE_SSL_REDIRECT=True`, `SECURE_REDIRECT_EXEMPT=[r"^api/v1/health/$"]`, `SECURE_PROXY_SSL_HEADER`; HSTS `31536000` + subdomains + preload; secure/HttpOnly/Lax session & CSRF cookies; `nosniff`, `same-origin`, `DENY`; wildcard `*` stripped from `CORS_ALLOWED_ORIGINS` (`CORS_ALLOW_ALL_ORIGINS=False`); `RedisCache` auto-derived to DB `/2` from `CELERY_BROKER_URL`; DRF JSON-only renderer & throttle rates; SMTP backend; Celery beat schedules & `ACKS_LATE` |
| `test_explicit_redis_cache_url_sslmode_and_http_redirect_toggle` | `DB_SSLMODE=prefer`, `SECURE_SSL_REDIRECT=False`, explicit `REDIS_CACHE_URL` (DB `/5`), `CACHE_DEFAULT_TIMEOUT=600`, `EMAIL_USE_TLS=False`, `CELERY_TASK_ALWAYS_EAGER=True` |
| `test_invalid_secret_keys_rejected` | Rejects `""`, `"short"`, and `"django-insecure-..."` (`60+` chars) with `ImproperlyConfigured` |
| `test_missing_allowed_hosts_and_db_password_rejected` | Rejects blank/comma-only `DJANGO_ALLOWED_HOSTS` and empty `DB_PASSWORD` with `ImproperlyConfigured` |
| `test_optional_rotating_file_logging_directory` | `DJANGO_LOG_DIR` attaches `RotatingFileHandler` (`smartbloodbank.log`) to `root`, `django`, `django.request`, and `smartbloodbank` loggers and cleans up handlers safely |
| `test_whitenoise_middleware_when_installed` | Inserts `WhiteNoiseMiddleware` and configures `CompressedManifestStaticFilesStorage` |

---

## 4. `check --deploy` & Coverage Proof

- **Django Deploy Check:** `DJANGO_SETTINGS_MODULE=config.settings_prod` with `CACHE_DEFAULT_TIMEOUT=""` and valid `DJANGO_SECRET_KEY` → `System check identified no issues (0 silenced).` (**exit `0`**).
- **`settings_prod.py` Coverage:** `65` statements, `0` missed, **`100.00%`**.
- **Unfiltered `backend/` Coverage:** `5,091` statements, `711` missed, **`86.03%`** (`12` files skipped at `100.00%`, **zero exclusion of `settings_prod.py`**).
- **CI Enforcement:** `.github/workflows/ci.yml:94-97` now omits only `*/migrations/*,*/tests.py,*/admin.py,*/wsgi.py,*/asgi.py,*/manage.py,*/apps.py,*/__init__.py` and enforces `--fail-under=85`.

---

## 5. Remaining Production Gaps (Not Locally Runnable)

- Remote execution of `.github/workflows/ci.yml` on GitHub Actions (**Implemented but not verified**).
- Live Docker Compose / Gunicorn / PostgreSQL / Redis / Celery / Nginx TLS container startup (**Blocked** locally — Docker Desktop, WSL2, `redis-server`, and `nginx` are not installed on this Windows host).
