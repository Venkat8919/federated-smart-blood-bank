# Federated Smart Blood Bank — Sprint 2 Deployment Guide

**Last Updated:** 2026-12-19  
**Target Stack:** Docker Engine + Docker Compose v2, PostgreSQL 16, Redis 7, Gunicorn (`config.settings_prod`), Celery Worker + Beat, Nginx 1.27

> [!WARNING]
> Do **not** run destructive migrations or reset volumes against an existing operational PostgreSQL database. Always back up the database and review `python manage.py showmigrations` before running `migrate` in production.

---

## 1. Prerequisites

- Linux host or Windows/macOS with **Docker Desktop (WSL2 backend)** and **Docker Compose v2**.
- *(Note: Docker Desktop / WSL2 and `redis-server` were not installed on the Sprint 2 workstation; execute Section 3–5 validation commands on a Docker-enabled host or let `.github/workflows/ci.yml` verify builds on GitHub-hosted Ubuntu runners.)*
- Outbound network access during initial image build for PyPI and `https://download.pytorch.org/whl/cpu`.

---

## 2. Environment Configuration

1. Copy the template without overwriting any existing environment file:
   ```bash
   cp -n .env.production.example .env.production
   ```
2. Generate cryptographically strong, URL-safe secrets (avoid `$` or `@` in `REDIS_PASSWORD` / `DB_PASSWORD` because passwords are interpolated into Redis URLs and shell healthchecks):
   ```bash
   openssl rand -base64 48 | tr -d '/+=' | head -c 64   # DJANGO_SECRET_KEY (>= 50 chars, >= 5 unique)
   openssl rand -hex 24                                 # DB_PASSWORD
   openssl rand -hex 24                                 # REDIS_PASSWORD
   ```
3. Edit `.env.production` (never commit it):
   - `DJANGO_ALLOWED_HOSTS=bloodbank.example.org,localhost,127.0.0.1,backend`
   - `CORS_ALLOWED_ORIGINS=https://bloodbank.example.org` (or `http://localhost` for local Compose smoke tests)
   - `CSRF_TRUSTED_ORIGINS=https://bloodbank.example.org` (or `http://localhost` for local Compose smoke tests)
   - **Internal Compose PostgreSQL (`postgres:16-alpine`):** keep `DB_SSLMODE=prefer` (default plain Postgres container has no TLS certs).
   - **Managed / TLS-enabled PostgreSQL:** set `DB_SSLMODE=require` (or `verify-full` with CA cert mounted).
   - **HTTP-only smoke test:** keep `SECURE_SSL_REDIRECT=False`.
   - **TLS production:** set `SECURE_SSL_REDIRECT=True` only after enabling `docker/nginx.tls.conf.template` and mounting certificates.
4. Export `DB_PASSWORD` and `REDIS_PASSWORD` in your shell or pass `--env-file .env.production` to Docker Compose so YAML interpolation (`${DB_PASSWORD:?...}`) resolves cleanly.

---

## 3. Starting the Stack (HTTP Smoke Test Mode)

```bash
docker compose --env-file .env.production config --quiet
docker compose --env-file .env.production build
docker compose --env-file .env.production up -d
docker compose --env-file .env.production ps
```

### Expected Startup Order
1. `db` (healthy via `pg_isready`) and `redis` (healthy via `REDISCLI_AUTH` `redis-cli ping`).
2. `migrate` (one-shot container runs `python manage.py migrate --noinput && python manage.py collectstatic --noinput` and exits `0`).
3. `backend` (Gunicorn on `:8000`, healthy via `GET /api/v1/health/` — exempt from `SECURE_SSL_REDIRECT`), `celery_worker` (healthy via `inspect ping`), and `celery_beat` (healthy via pidfile check).
4. `nginx` (starts only after `backend` reports `healthy`; serves SPA + proxies `/api/` and `/static/`).

---

## 4. Verifying All Services

```bash
# Container health summary
docker compose --env-file .env.production ps

# Backend health & DB connectivity (no raw DB errors returned when DEBUG=False)
curl -fsS http://localhost/healthz
curl -fsS http://localhost/api/v1/health/

# Redis connectivity & Django cache backend check
docker compose --env-file .env.production exec backend python -c \
  "from django.core.cache import cache; cache.set('smoke','ok',10); assert cache.get('smoke')=='ok'; print('Redis cache OK')"

# Celery worker ping & registered beat tasks
docker compose --env-file .env.production exec celery_worker celery -A config inspect ping
docker compose --env-file .env.production logs --tail=30 celery_beat

# Gunicorn & Nginx logs
docker compose --env-file .env.production logs --tail=30 backend nginx
```

---

## 5. Enabling Production TLS 1.2/1.3

1. Provision certificates (`fullchain.pem` and `privkey.pem`) via Let's Encrypt or your institutional CA and mount them at `/etc/nginx/certs` inside the `nginx` service in `docker-compose.yml` (or override file).
2. Replace `/etc/nginx/conf.d/default.conf` with `docker/nginx.tls.conf.template` (uses Nginx 1.27 `listen 443 ssl; http2 on;` and keeps `/healthz` and `/.well-known/acme-challenge/` exempt from the port-80 → 443 redirect).
3. Update `server_name`, `DJANGO_ALLOWED_HOSTS`, `CORS_ALLOWED_ORIGINS`, `CSRF_TRUSTED_ORIGINS`, and set `SECURE_SSL_REDIRECT=True`.
4. Validate Nginx syntax and reload:
   ```bash
   docker compose --env-file .env.production exec nginx nginx -t
   docker compose --env-file .env.production restart nginx backend
   ```
5. Note on `X-Forwarded-For`: only set `TRUST_X_FORWARDED_FOR=true` in `.env.production` when the backend is reachable **exclusively** through Nginx / a trusted reverse proxy.

---

## 6. Operational Backup & Existing Live DB Guidance

- **Before upgrading an existing database:**
  ```bash
  pg_dump -Fc -h <host> -U <user> smartbloodbank_db > backup_$(date +%Y%m%d_%H%M%S).dump
  ```
- **Never** run `docker compose down -v` in production (`-v` deletes `postgres_data` and `redis_data` volumes).
- For rolling updates, rebuild and recreate application containers without touching `postgres_data`:
  ```bash
  docker compose --env-file .env.production up -d --build migrate backend celery_worker celery_beat nginx
  ```
