# Sprint 2 Infrastructure, Deployment & CI/CD Report

**Project:** Federated Smart Blood Bank  
**Date:** 2026-12-19  
**Workstation Tooling Note:** Docker Engine, Docker Desktop, WSL2, and `redis-server` are **not installed** on this Windows host. Therefore, all Docker/Nginx/Redis/Celery configuration fixes below are **statically fixed and locally validated**, while live container builds and runtime startup (`docker compose up`) are honestly classified as **BLOCKED on this host** pending execution on a Docker-enabled host or GitHub Actions runner.

---

## 1. Group 1 — All 9 Docker & Deployment Defects Investigated and Fixed

| # | Defect | Root Cause Found | Fix Applied | Files Changed | Local Verification | Container Runtime |
|---|---|---|---|---|---|---|
| 1 | PyTorch CPU wheel installation | `requirements.txt` pins `torch==2.15.0+cpu`, but `docker/backend.Dockerfile` ran plain `pip install -r requirements.txt` with no CPU wheel index | Added `--extra-index-url https://download.pytorch.org/whl/cpu` to `pip install` | `docker/backend.Dockerfile` | Static inspection; same wheel (`torch 2.15.0+cpu`) verified in local `venv` | Blocked (no Docker) |
| 2 | `DB_SSLMODE` mismatch | `.env.production.example` defaulted to `DB_SSLMODE=require`, while `docker-compose.yml` runs plain `postgres:16-alpine` without TLS certs | Set `DB_SSLMODE: ${DB_SSLMODE:-prefer}` across `migrate`, `backend`, `celery_worker`, `celery_beat`; updated `.env.production.example` default to `prefer` with comments for managed/TLS DBs (`require`) | `docker-compose.yml`, `.env.production.example` | YAML parse + `settings_prod.py` load | Blocked (no Docker) |
| 3 | Nginx HTTP→HTTPS redirect loop & healthcheck `301` | `settings_prod.py` defaulted `SECURE_SSL_REDIRECT=True` while `nginx.conf` only served HTTP port 80 (sending `X-Forwarded-Proto: http`) and container `HEALTHCHECK` hit HTTP `127.0.0.1:8000/api/v1/health/` | Added `SECURE_REDIRECT_EXEMPT = [r"^api/v1/health/$"]` in `settings_prod.py`; defaulted `SECURE_SSL_REDIRECT: ${SECURE_SSL_REDIRECT:-False}` in Compose HTTP mode; kept HTTP `docker/nginx.conf` clean (`font-src 'self' data:;`) and added TLS 1.2/1.3 `docker/nginx.tls.conf.template` (Nginx 1.27 `listen 443 ssl; http2 on;` with `/healthz` and ACME exempt) | `backend/config/settings_prod.py`, `docker-compose.yml`, `docker/nginx.conf`, `docker/nginx.tls.conf.template`, `.env.production.example` | `settings_prod.py` confirmed `SECURE_REDIRECT_EXEMPT: ['^api/v1/health/$']` | Blocked (no Docker/Nginx) |
| 4 | Broken Celery healthchecks | `celery_worker` and `celery_beat` inherited Dockerfile's HTTP port `8000` healthcheck despite serving no HTTP port | Overrode `healthcheck:` in Compose: `celery_worker` runs `celery -A config inspect ping -d celery@$$HOSTNAME --timeout 5 \| grep -q pong`; `celery_beat` writes `--pidfile=/tmp/celerybeat.pid` and checks `kill -0` | `docker-compose.yml` | YAML parse & syntax inspection | Blocked (no Docker/Redis) |
| 5 | Missing migration & `collectstatic` startup strategy | `backend.Dockerfile` jumped straight to Gunicorn with no DB wait, migrations, or static collection | Added dedicated one-shot `migrate` service (`restart: "no"`, `healthcheck: { disable: true }`, runs `migrate --noinput && collectstatic --noinput`) + `docker/entrypoint.sh` (`WAIT_FOR_DB=true` psycopg2 poll + `exec "$@"`) with CRLF stripping & `chmod +x` | `docker-compose.yml`, `docker/entrypoint.sh`, `docker/backend.Dockerfile` | YAML parse & inspection (zero-race pattern) | Blocked (no Docker) |
| 6 | Missing `.dockerignore` | Root `.dockerignore` did not exist, risking copying `.env`, `venv/`, `node_modules/`, `.git/`, `.coverage`, `db.sqlite3`, `docs/`, `tests/`, `scratch/` into Docker contexts | Created comprehensive `.dockerignore` excluding secrets, caches, VCS, dev DBs, and non-runtime dirs while preserving `ml/models/`, `ml/data/processed/`, and `federated/checkpoints/` | `.dockerignore` | File verified; `.env` and `*.sqlite3` excluded | Blocked (no Docker) |
| 7 | Gunicorn installation & configuration | `gunicorn>=22.0.0` had no upper bound and lacked worker recycling / temp dir / graceful timeout / error logging flags | Bounded `gunicorn>=22.0.0,<24.0.0` in `requirements.txt` and added `--worker-tmp-dir /dev/shm --graceful-timeout 30 --max-requests 1000 --max-requests-jitter 100 --error-logfile -` | `requirements.txt`, `docker/backend.Dockerfile` | Config inspected (Gunicorn is POSIX-only, not installed in Windows `venv`) | Blocked (no Docker) |
| 8 | Missing Redis & Django `CACHES` backend | `settings_prod.py` configured Celery on Redis but had no `CACHES`, causing DRF throttles to fall back to per-worker `LocMemCache` (3× limit drift across 3 Gunicorn workers) | Configured Django 5.2 built-in `django.core.cache.backends.redis.RedisCache` on Redis DB `/2` (`REDIS_CACHE_URL`, `KEY_PREFIX: "sbb"`); updated Redis healthcheck to use `REDISCLI_AUTH` instead of `-a` argv leak | `backend/config/settings_prod.py`, `docker-compose.yml`, `.env.production.example` | `settings_prod.py` loaded cleanly; `RedisCache` import verified (`redis 8.2.1`) | Blocked (no Redis locally) |
| 9 | Container healthchecks & dependency ordering | `nginx` only used `depends_on: - backend` (no health condition); backend/workers didn't wait for migrations | Ordered `db`/`redis` (healthy) → `migrate` (`service_completed_successfully`) → `backend`/`celery_worker`/`celery_beat` (healthy) → `nginx` (`backend: service_healthy`) | `docker-compose.yml` | YAML parse: 7 services (`db`, `redis`, `migrate`, `backend`, `celery_worker`, `celery_beat`, `nginx`), 2 networks (`internal`, `web`), 4 volumes | Blocked (no Docker) |

---

## 2. Group 5 — Backend Reliability & Performance Fixes

1. **Production health check error sanitization (`backend/config/urls.py`):**
   - `health_check()` previously returned raw `str(e)` database errors and `"debug_mode": settings.DEBUG`.
   - Now logs full traceback server-side via `logging.getLogger("smartbloodbank").exception(...)`, returns generic `"Database connection unavailable."` on `503`, and omits `"debug_mode"` when `settings.DEBUG` is `False`.
   - Verified by `test_health_check_masks_db_exception_when_debug_false`.
2. **N+1 Query Elimination (`backend/inventory/views.py`, `backend/blood_requests/views.py`):**
   - Added `"tti_test__tested_by"` to `BloodUnitViewSet.queryset` `select_related()`.
   - Added `"approved_by"` (`select_related`) and `"items__component_type"`, `"items__fulfillments__blood_unit"`, `"items__fulfillments__allocated_by"`, `"audit_events__actor"` (`prefetch_related`) to `BloodRequisitionViewSet.queryset`.
   - Verified constant `O(1)` query count (1 row vs 5 rows identical) by `test_requisition_list_query_count_bounded`.
3. **Production Settings Deploy Check (`backend/config/settings_prod.py`):**
   - `python backend/manage.py check --deploy` executed with `config.settings_prod` → exit `0` (only `security.W009` because the local shell test used `"A" * 64`; real random secrets >= 50 chars with >= 5 unique chars pass with `0` warnings).
   - Also added `backend` to `DJANGO_ALLOWED_HOSTS` in `.env.production.example` for internal Nginx upstream checks.

---

## 3. Group 6 — CI/CD Pipeline (`.github/workflows/ci.yml`)

Created a read-only, non-deploying GitHub Actions workflow triggered on `push`/`pull_request` to `main` and `develop`:

- **`backend` job:** PostgreSQL 16 + Redis 7 service containers, Python 3.11, `--extra-index-url https://download.pytorch.org/whl/cpu -r requirements.txt`, `manage.py check`, `config.settings_prod` `check --deploy`, `makemigrations --check --dry-run`, `coverage run` + `coverage report --fail-under=85`, coverage artifact upload.
- **`frontend` job:** Node 20, `npm ci`, `npm run lint` (`oxlint`), `npm test` (`vitest run`), `npm run build` (`vite build`).
- **`docker-validate` job:** copies `.env.production.example` → `.env.production` with CI placeholder passwords, runs `docker compose config --quiet` and `docker compose build backend nginx` (**no push, no deploy**).

---

## 4. Environment Limitations & Blocked Items (Honest Status)

| Item | Status | Reason |
|---|---|---|
| `docker compose config` / `build` / `up` | **BLOCKED (host)** | `docker`, Docker Desktop, and WSL2 are not installed on this Windows machine |
| Live PostgreSQL 16 + Redis 7 container connectivity | **BLOCKED (host)** | Depends on Docker runtime above (`redis-server` also absent on host) |
| Live Celery worker & beat container startup / `inspect ping` | **BLOCKED (host)** | Depends on Redis broker + Docker runtime above |
| Nginx `nginx -t` & HTTP/TLS proxy smoke test | **BLOCKED (host)** | `nginx` binary not installed locally; depends on Docker runtime above |
| GitHub Actions workflow remote execution | **NOT YET EXECUTED** | Workflow file created at `.github/workflows/ci.yml`; executes on next push to GitHub |

Use [SPRINT_2_DEPLOYMENT_GUIDE.md](SPRINT_2_DEPLOYMENT_GUIDE.md) to execute live stack verification on a Docker-enabled host.
