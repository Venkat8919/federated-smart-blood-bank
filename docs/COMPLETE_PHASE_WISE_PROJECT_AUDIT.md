# Complete Independent Phase-Wise Project Audit: Federated Smart Blood Bank

**Project Title:** Federated Smart Blood Bank  
**Audit Date:** December 19, 2026  
**Audit Role:** Senior Software Architect, Independent QA Auditor & Project Progress Analyst  
**Audit Mode:** Strictly Read-Only Inspection, Safe Isolated Verification & Reporting (zero existing source files, configs, docs, or live database records modified; zero credentials exposed)  
**Git Baseline:** Commit `37792ff` (*verified Phases 1–4 baseline*) + **uncommitted Phase 5 hardening changes** (8 modified tracked files, 15+ untracked files/dirs)  
**Active Environment Verified:** Windows 10 (AMD64) / Python `3.11.9` / Django `5.2.19` / DRF `3.18.3` / SimpleJWT `5.5.1` / PostgreSQL `18.6` / PyTorch `2.15.0+cpu` / XGBoost `3.2.0` / SHAP `0.51.0` / Flower `1.44.0` / Opacus `1.6.0` / Celery `5.7.0` / Redis `8.2.1` / Node `v24.18.1` / npm `11.17.0` / React `19.3.1` / Vite `8.3.6` (CLI `v8.3.8`) / Tailwind `4.3.5` / `oxlint` `1.90.0`

---

## 1. Executive Summary

The **Federated Smart Blood Bank** has matured into a substantial, genuinely engineered full-stack and AI/FL prototype — **130/130 automated Django/PostgreSQL tests pass** on an isolated test database, `manage.py check` reports **0 issues**, `config.settings_prod` passes `check --deploy` with **0 issues** (with valid env vars), `oxlint` passes with **0 errors (24 warnings)**, `vite build` succeeds cleanly with zero mock wrappers in `src/api/`, and real trained PyTorch LSTM/GRU/FedAvg-LSTM, XGBoost, Flower gRPC/TLS, TreeSHAP, and Integrated Gradients code runs end-to-end.

However, acting strictly as an **independent technical auditor** rather than trusting prior self-reports (`"GRADE A / PRODUCTION-READY"` in Nov 21 audits or **`"87.26%"`** in the Dec 18 Phase 4 report), **direct line-by-line inspection across every subsystem uncovered serious clinical-safety bugs, transfer handshake bypasses, IDOR/mass-assignment holes, a frontend `ReferenceError` crash, a hospital-role `403` routing mismatch, an ML stock-vs-forecast component mismatch, an out-of-distribution SHAP bug, prototype-only DP-SGD/SecAgg, a non-bootable Docker/Nginx stack, and major factual contradictions in the IEEE research paper.**

### Headline Verified Metrics (Zero Double-Counting, Strict `1.0 / 0.5 / 0.0` Rubric)

| Metric | Value | Calculation / Basis |
|---|---|---|
| **Overall Project Completion (Weighted)** | **`52.8%`** (`52.75%`) | `(24 × 1.0 + 67 × 0.5 + 18 × 0.0) / 109` unique requirements |
| **Strict Defect-Free Complete Rate** | **`22.0%`** (`22.02%`) | `24 / 109` requirements strictly complete with zero open blocking defects |
| **Backend (Phases 1 + 3 + 5)** | **`51.5%`** | `6C, 22P, 5N` of `33` requirements |
| **Frontend (Phase 4)** | **`45.5%`** | `1C, 8P, 2N` of `11` requirements |
| **Database (Phase 2)** | **`55.0%`** | `4C, 3P, 3N` of `10` requirements |
| **Machine Learning Forecasting (Phase 6)** | **`60.0%`** | `3C, 6P, 1N` of `10` requirements |
| **Federated Learning — Flower (Phase 7)** | **`45.5%`** | `2C, 6P, 3N` of `11` requirements |
| **Explainable AI & DSS (Phase 8)** | **`62.5%`** | `2C, 6P, 0N` of `8` requirements |
| **Testing & Security (Phase 9)** | **`45.0%`** | `1C, 7P, 2N` of `10` requirements |
| **Documentation & IEEE Paper (Phase 10, excl. Deploy)** | **`50.0%`** | `1C, 5P, 1N` of `7` requirements (`P10-01`..`P10-07`) |
| **Phase 10 Combined (incl. Final Deployment)** | **`43.8%`** | `1C, 5P, 2N` of `8` requirements (`P10-01`..`P10-08`) |

> [!IMPORTANT]
> **Why `52.8%` differs sharply from Phase 4's self-reported `87.26%`:**  
> Code *existence* for core happy-path workflows is substantially higher than `52.8%` — most CRUD screens, API endpoints, ML/FL scripts, and 130 automated tests already run cleanly. The `34.5`-point gap arises because: (1) this audit demotes any requirement containing a verified safety, security, contract, or correctness bug from `1.0` to `0.5` rather than granting full credit, (2) dozens of real defects were uncovered for the **first time** in this audit (e.g., `BloodInventoryPage` discard crash, transfer handshake bypass, reactive TTI on issued units, `identify_surplus` missing `component_code`, PRBC-only vs all-component stock comparison, non-bootable Docker/Nginx stack, `UserSerializer.is_active` bypass, CSV formula injection), and (3) Phase 10's IEEE paper and live deployment readiness were rigorously verified rather than excluded or assumed.

**Overall Readiness Verdict:** **NOT ready for clinical/production deployment or IEEE submission as-is.** Strong academic capstone foundation that requires one focused **Stabilization, Safety-Bug & Reconciliation Sprint** before final defense or publication.

---

## 2. Project Architecture Overview (Actual Verified State)

```mermaid
flowchart TB
    subgraph Client["Presentation Tier — React 19 + Vite 8 + Tailwind 4"]
        SPA["23 React Pages (1.1 MB unsplit bundle)<br/>localStorage JWT + Axios single-flight refresh<br/>0 mock API wrappers; 4 pages w/ silent .catch()"]
    end

    subgraph Edge["Gateway / Container Tier — docker/ (NOT BOOTABLE AS-IS)"]
        NGINX["Nginx 1.27 (Port 80 only; TLS 1.3 commented out)<br/>docker-compose.yml (no Flower, no migrate/collectstatic)"]
    end

    subgraph Backend["Application Tier — Django 5.2.19 + DRF 3.18.3"]
        APPS["9 Domain Apps: users, hospitals, donors, donations,<br/>inventory, blood_requests, blood_transfers, notifications, analytics<br/>+ common/ + config/ (settings.py, settings_prod.py, celery.py)"]
        CELERY["Celery 5.7 + Redis 8.2 Task Definitions<br/>(unit-tested sync only; never run w/ live broker)"]
    end

    subgraph Data["Persistence Tier"]
        PG[("PostgreSQL 18.6: smartbloodbank_db<br/>54 public tables, 55 applied migrations<br/>(6 ComponentType rows incl. dup PRBC id=60)")]
        SQLITE[("Stale backend/db.sqlite3 (131 KB)<br/>InconsistentMigrationHistory — unused")]
    end

    subgraph AI["ML, Federated Learning & XAI Tier (OFFLINE SYNTHETIC CSVs)"]
        ML["ml/: 126,600 raw / 123,000 processed rows (3 banks, 2.89 yrs)<br/>Unidirectional LSTM (68,775p), GRU (31,591p), XGBoost (150x7)<br/>Direct 7d + iterative 14/30d rollout (14 features frozen)"]
        FL["federated/: Flower 1.44 NumPyClient + WeightedFedAvg<br/>gRPC server-auth TLS loopback verified (NO mTLS)<br/>NO run_fl_client cmd; NO live PG training; NO FedProx<br/>Opacus DP-SGD & secure_agg.py = unintegrated prototypes"]
        XAI["ml/explainability/: XGB TreeExplainer + PyTorch Integrated Gradients<br/>ClinicalShapNarrator (rule-based); sync execution only<br/>3 PNG plots (XGBoost only) served via JWT blob"]
    end

    SPA -->|"/api/v1/* (Vite proxy in dev)"| APPS
    NGINX -.->|"broken redirect loop / torch+cpu build fail"| APPS
    APPS --> PG
    APPS -.-> CELERY
    APPS -->|"global_fedavg_lstm.pt (cached, no hot-reload)"| ML
    APPS --> XAI
    FL -->|"offline checkpoints"| ML
```

### Actual Technology Stack vs. Documented Stack

| Layer | Documented (`README` / `SYSTEM_ARCHITECTURE` / `DATABASE_DESIGN`) | Actual Verified Implementation |
|---|---|---|
| Backend | Django 5.x, DRF, Celery + Redis, `apps.*` layout | Django `5.2.19`, DRF `3.18.3`, SimpleJWT `5.5.1`, flat 9 apps (not `apps.*`), Celery `5.7.0` / Redis `8.2.1` installed but unverified live |
| Database | PostgreSQL 16, native SQL `ENUM` & `CHECK` constraints, `CrossMatchLog` | PostgreSQL `18.6`, 54 tables, `CharField(choices)`, no DB `CHECK` constraints, **no `CrossMatchLog`**, unused broken `db.sqlite3` |
| Frontend | React 18, TanStack Query, ESLint/Prettier, WCAG 2.1 AA | React `19.3.1`, Vite `8.3.6`, Tailwind `4.3.5`, **no TanStack Query**, `oxlint` `1.90.0` (no ESLint/Prettier), accessibility gaps |
| ML | Bi-LSTM / GRU / XGBoost, 5 banks × 3 yrs, live DB consumption, 95% CI | **Unidirectional** 2-layer LSTM, GRU (`hidden=48`), XGBoost (`150×7`), **3 synthetic banks × 2.89 yrs**, heuristic CI (`0.85×`/`1.20×+1`) |
| FL | Flower gRPC mesh, `run_fl_client`, local PG, FedProx, DP-SGD, SecAgg+, mTLS | Flower `1.44.0` over synthetic CSVs, **no `run_fl_client`**, **no FedProx**, server-auth TLS only (no mTLS), Opacus & `secure_agg.py` unintegrated |
| XAI | SHAP `DeepExplainer` / `KernelExplainer` / `TreeExplainer`, async Celery | `TreeExplainer` (XGB) + `IntegratedGradients` (LSTM/GRU/FL); **no `KernelSHAP`/`DeepExplainer`**; **100% synchronous** |
| DevOps | Docker, Nginx TLS 1.3, PITR backups, CI/CD | Draft Docker/Nginx files exist untracked (non-bootable as-is; TLS commented out); **no `.dockerignore`, no `.github/` CI, no backups** |

---

## 3. Original Project Phase Roadmap & Cross-Mapping

The repository actually contains **two** internal roadmaps alongside the **11-phase audit structure (Phases 0–10)** requested for this audit. All three are preserved and cross-mapped below:

| Audit Phase | Original 7-Phase Roadmap ([DEVELOPMENT_ROADMAP.md](file:///c:/Users/venka/Desktop/smartbloodbank/docs/DEVELOPMENT_ROADMAP.md)) | Remediation Roadmap ([PROJECT_COMPLETION_ROADMAP.md](file:///c:/Users/venka/Desktop/smartbloodbank/docs/PROJECT_COMPLETION_ROADMAP.md)) | Current Git State |
|---|---|---|---|
| **Phase 0:** Planning, Requirements & Architecture | Pre-Phase 1 Specifications (`PROJECT_REQUIREMENTS.md`, etc.) | Baseline Audit (Dec 18, 2026) | Committed (`7136d08`, `f7e694c`) |
| **Phase 1:** Backend Foundation & Django Config | Phase 1 (Django scaffold, Docker dev env) + Phase 3 (Celery Beat) | Phase 5 (Hardening, Docker, Celery) | Core committed; `celery.py`, `settings_prod.py`, `docker/`, `requirements.txt` **uncommitted** |
| **Phase 2:** Database Design, Models & Migrations | Phases 1–3, 5–6 (PostgreSQL schema, models, migrations) | Phases 3 & 4 (additive migrations) + Phase 5 (`0003`) | 54 tables committed; `users/0003_assigned_from_ip` **uncommitted** |
| **Phase 3:** Auth, Authorization & Role Management | Phase 1 (JWT, `CustomUser`, RBAC, tenant isolation) | Phase 1 (ADV-01..03b) + Phase 4 (Admin/Reset) | Core committed; `assigned_from_ip`, `throttle_scope`, `admin.js` fix **uncommitted** |
| **Phase 4:** Frontend Dev & Integration | Phase 7 (React SPA, Vite, Tailwind, 5 persona views) | Phase 2 (23 pages, mock removal) + Phase 4 (7 new pages) | Committed; `admin.js` fix **uncommitted** |
| **Phase 5:** Blood Bank Ops & Workflows | Phases 2 (Donors/TTI/Inv), 3 (Reqs/Alerts), 6 (Sharing) | Phase 1 (Safety) + Phase 4 (Lifecycle/Reports) | Committed (`37792ff`) |
| **Phase 6:** ML & Demand Forecasting | Phase 4 (Dataset, LSTM/GRU/XGB, evaluation, endpoints) | Phase 3 (Real checkpoints, 14/30d rollout) | Core committed; `phase5_multiseed_validation.*` **untracked** |
| **Phase 7:** Federated Learning (Flower) | Phase 5 (Flower FedAvg, `run_fl_client`, 10r, hot-reload) | Phase 3 (gRPC, dropout, DB models) + Phase 5 (TLS/DP/SecAgg) | Core committed; `tls_certs`, `secure_agg`, `phase5_privacy_*` **untracked** |
| **Phase 8:** XAI, SHAP & DSS | Phase 4 (SHAP) + Phase 6 (DSS, TFI, surplus/deficit) | Phase 3 (Scaling, IG, DSS wiring) + Phase 4 (Surplus) | Committed (`37792ff`) |
| **Phase 9:** Security, Testing & QA | Phase 7 (E2E testing, verification) + NFR-03/08 | Phases 1–4 tests + Phase 5 (Coverage, Playwright) | 127 tests committed; `test_phase5_*` (3 tests) & `e2e_playwright_runner.py` **untracked** |
| **Phase 10:** Docs, IEEE Paper & Final Deploy | Phase 7 (Final docs, seed data, capstone polish) | Phase 5 (IEEE reconciliation, prod deploy) | Docs committed; no `PHASE_5_REMEDIATION_REPORT.md`; `scratch/` **untracked** |

---

## 4. Detailed Audit of Every Phase (Phases 0–10)

> **Scoring Rubric (applied identically across all 109 unique, non-overlapping requirements):**  
> - **Completed (`1.0`):** Implemented, integrated where applicable, verified working with **zero blocking defects**.  
> - **Partial (`0.5`):** Meaningful implementation exists, **but** verified bugs, missing sub-requirements, prototype-only scope, or unverified execution remain.  
> - **Pending (`0.0`):** Not implemented, broken/non-bootable, or unstarted.  
> - **Status Thresholds:** `COMPLETE` (≥95%, 0 critical pending), `MOSTLY COMPLETE` (75%–94.9%), `PARTIALLY COMPLETE` (50%–74.9%), `IN PROGRESS` (1%–49.9%), `NOT STARTED` (0%), `BLOCKED`.

---

### Phase 0: Project Planning, Requirements & Architecture
**Score: `75.0%` (`6.0 / 8.0`) — `4 Completed, 4 Partial, 0 Pending` — Status: `MOSTLY COMPLETE`**

- **Objectives:** Define problem statement, FR/NFR requirements, clinical safety boundaries, system/DB/ML/FL/XAI specifications, and phased roadmap.
- **Completed (4):**
  - `P0-01` Problem statement, scope & non-autonomous DSS boundaries ([PROJECT_REQUIREMENTS.md](file:///c:/Users/venka/Desktop/smartbloodbank/docs/PROJECT_REQUIREMENTS.md)).
  - `P0-02` FR-01..FR-12 and NFR-01..NFR-08 specification.
  - `P0-05` Original 7-phase roadmap + risk register ([DEVELOPMENT_ROADMAP.md](file:///c:/Users/venka/Desktop/smartbloodbank/docs/DEVELOPMENT_ROADMAP.md)) and 5-phase remediation roadmap ([PROJECT_COMPLETION_ROADMAP.md](file:///c:/Users/venka/Desktop/smartbloodbank/docs/PROJECT_COMPLETION_ROADMAP.md)).
  - `P0-08` Clinical safety & regulatory boundary matrix (WHO/AABB/SaMD disclaimers).
- **Partial (4):**
  - `P0-03` [SYSTEM_ARCHITECTURE.md](file:///c:/Users/venka/Desktop/smartbloodbank/docs/SYSTEM_ARCHITECTURE.md): Blueprint specifies `apps.*`, TanStack Query, PostGIS, Redis cache, TLS/mTLS, Nginx — actual implementation diverges without updated Architecture Decision Records.
  - `P0-04` [DATABASE_DESIGN.md](file:///c:/Users/venka/Desktop/smartbloodbank/docs/DATABASE_DESIGN.md): Uses outdated table/app names, omits 16 implemented models, specifies native `ENUM`/`CHECK`/`CrossMatchLog` absent in code.
  - `P0-06` ML/Dataset/FL/XAI/Sharing specs: Thoroughly written, but contain inaccurate claims (`5 banks / 3 yrs`, `Bi-LSTM`, `12.18% WAPE`, `KernelSHAP`, `67 features`, `1.38–1.42` MAE).
  - `P0-07` Repo layout & env templates (`.env.example`, `.env.production.example`, `README.md`): Clean structure, but `README.md` is stale (React 18, no Docker/Celery/Phase 4 updates) and `.dockerignore`/CI absent.
- **Docs/Tests:** Planning artifacts present; require synchronization with actual codebase (tracked in Phase 10).

---

### Phase 1: Backend Foundation & Django Configuration
**Score: `50.0%` (`5.0 / 10.0`) — `2 Completed, 6 Partial, 2 Pending` — Status: `PARTIALLY COMPLETE`**

- **Completed (2):**
  - `P1-01` Modular Django `5.2.19` backend with 9 domain apps + `common/` + `config/` (`urls.py` registers 34 router resources + auth/analytics/health paths).
  - `P1-03` Environment-driven `settings.py` via `python-dotenv`, logging config; `manage.py check` returns **`0 issues (0 silenced)`**.
- **Partial (6):**
  - `P1-02` DRF config & exception handler (`backend/common/exceptions.py`): Works cleanly (`ProtectedError` → 409, `ValidationError` → 400), **but** `common/pagination.py` (`StandardResultsSetPagination`) is unused, no `page_size_query_param`, and default `settings.py` omits `DEFAULT_THROTTLE_CLASSES` / `DEFAULT_THROTTLE_RATES` (making `throttle_scope` inert in dev).
  - `P1-04` `/api/v1/health/` ([urls.py:86-117](file:///c:/Users/venka/Desktop/smartbloodbank/backend/config/urls.py#L86-L117)): Unauthenticated DB error leak (`error_msg = str(e)`), exposes `debug_mode`, hardcodes `"Django API & PostgreSQL Healthy"` even on SQLite.
  - `P1-05` `backend/config/settings_prod.py` *(untracked)*: Passes `manage.py check --deploy` **`0 issues (0 silenced)`** with process-local dummy env vars, **but** configures **no Redis `CACHES` backend** (throttling falls back to per-worker `LocMemCache` across 3 gunicorn workers!), does not enforce `EMAIL_HOST` despite comment claiming so (`:104-110`), defaults `DB_SSLMODE` to `"prefer"` (`:40`), sets `CSRF_COOKIE_HTTPONLY=True` (`:57`), and keeps `smartbloodbank` logger at `DEBUG` when `DJANGO_LOG_DIR` is unset.
  - `P1-06` Celery + Redis (`config/celery.py`, `inventory/tasks.py`, `settings_prod.py:113-140`, uncommitted): Celery `5.7.0` and Redis `8.2.1` installed; Beat defines 5 periodic tasks; unit tests pass synchronously. **However:** never verified against a live Redis/Celery worker/beat; `generate_daily_audit_summary_task` (`:135-138`) mixes all-time cumulative `expired`/`issued`/`transferred` with single-day `collected`; `check_shortages_and_alerts_task` (`:64-73`) uses hardcoded threshold `3` (missing 0-row groups and diverging from `monitoring.py`'s threshold `10`); `deliver_pending_notifications_task` (`:173-183`) is a reporting stub omitted from Beat; no `TransferMetric` rollup task.
  - `P1-07` `requirements.txt` *(modified, uncommitted)*: Pinned Python 3.11 versions (installed in `venv`), **but** `gunicorn>=22.0.0` is unpinned (absent on Windows venv), `torch==2.15.0+cpu` lacks PyTorch `--extra-index-url`, and `playwright==1.66.1` is omitted.
  - `P1-10` Django Admin: Core models registered, **but** 11 newer models are missing from admin (`StorageTemperatureLog`, `DonationAppointment`, `RequisitionAuditEvent`, `UserNotification`, and all 8 Phase 3 `analytics` models), and `UserRoleAuditAdmin` allows add/change/delete (`users/admin.py:34-38`).
- **Pending / Broken (2):**
  - `P1-08` **Docker & Nginx containerized stack** (`docker-compose.yml`, `docker/*`, `.env.production.example` — *untracked*): **Will NOT boot as-is:**
    1. `docker/backend.Dockerfile:18` runs `pip install -r requirements.txt` with `torch==2.15.0+cpu` and **no** `--extra-index-url https://download.pytorch.org/whl/cpu` → pip install failure.
    2. `.env.production.example:14` sets `DB_SSLMODE=require`, while `docker-compose.yml:5-20` runs vanilla `postgres:16-alpine` with no TLS config → DB connection failure.
    3. `docker/nginx.conf:8-61` enables port 80 only (lines 18–19 and 51–61 TLS 1.3 block are **commented out**) while `settings_prod.py:48` / `.env.production.example:26` sets `SECURE_SSL_REDIRECT=True` → **infinite HTTP→HTTPS redirect loop**.
    4. `docker/backend.Dockerfile:32-33` `HEALTHCHECK` curls `http://127.0.0.1:8000/api/v1/health/` (hits 301 SSL redirect + 400 because `.env.production.example:6` omits `127.0.0.1` from `DJANGO_ALLOWED_HOSTS`), and `celery_worker`/`celery_beat` inherit the HTTP healthcheck → permanently unhealthy.
    5. Neither Dockerfile nor Compose runs `migrate` or `collectstatic` (breaks WhiteNoise `CompressedManifestStaticFilesStorage` & Nginx `/static/`); `media_volume` unmounted in Nginx; no `.dockerignore`; no Flower FL service; `REDIS_PASSWORD` passed on CLI (`--requirepass`, `-a`) and unescaped in URL.
  - `P1-09` CI/CD & automated backup/PITR scripts: No `.github/` workflows, no automated DB backup/restore scripts, no bootstrap `Makefile`.

---

### Phase 2: Database Design, Models & Migrations
**Score: `55.0%` (`5.5 / 10.0`) — `4 Completed, 3 Partial, 3 Pending` — Status: `PARTIALLY COMPLETE`**

- **Live Operational DB Verified (Read-Only Probe):** `PostgreSQL 18.6 on x86_64-windows` (`smartbloodbank_db`), **54 public tables**, **55 applied migrations** (including uncommitted `users/0003_userroleaudit_assigned_from_ip`), `makemigrations --check --dry-run` → `No changes detected`. Offline `MigrationAutodetector` confirmed zero drift across all 9 apps.
- **Completed (4):**
  - `P2-01` Live PostgreSQL 18.6 schema, 54 tables, 55 applied migrations, zero model-vs-migration drift.
  - `P2-02` Complete core entity model layer across all 9 domain apps.
  - `P2-05` Extended Phase 4 additive models (`StorageTemperatureLog`, `DonationAppointment`, `RequisitionAuditEvent`, `UserNotification`, nullable `Donor.registered_bank` FK with **5/5 legacy donors preserved `NULL`**).
  - `P2-06` Phase 3 AI/FL/XAI/DSS persistence models (`analytics/0002_*`, **populated live**: `MLModelVersion: 8`, `ForecastEvaluationMetric: 18`, `FederatedExperimentRun: 2`, `FederatedRoundRecord: 8`, `FederatedClientParticipation: 24`, `DemandForecastRecord: 32`, `SHAPExplanationLog: 2`, `DSSRecommendationRecord: 0`).
- **Partial (3):**
  - `P2-03` UUID PKs, timestamps & FK integrity: Solid `TimeStampedUUIDModel` and composite indexes, **but** `CustomUser.email` lacks `unique=True` / `NOT NULL` (allows duplicates causing 500 in `LoginSerializer`!), `UserRoleAudit.user` and `InventoryAuditLog.blood_unit` use `on_delete=CASCADE` (contradicting immutability), and multiple actor FKs (`screened_by`, `phlebotomist`, `tested_by`, `discarded_by`, `allocated_by`) are nullable.
  - `P2-04` DB-level constraints & enums: No native PG `ENUM` or SQL `CHECK` constraints (`capacity_units`, `units_requested`, `quantity_available` allow `0`; missing `units_allocated <= units_requested`, `units_approved <= units_requested`, `end_date >= start_date`, `target_temp_min < target_temp_max`, partial unique constraint for single active `ShortageReport`/`SurplusListing`). Conversely, `HealthScreening` has `MinValueValidator(45.0)` / `(12.0)` floats that emit DRF warnings and **block recording deferred screenings for underweight/anemic donors**.
  - `P2-08` Seed script & live DB cleanliness: `seed_blood_bank_data.py` works, **but** live DB contains duplicate 6th `BloodComponentType` (`id=56 PACKED_RED_BLOOD_CELLS` AND `id=60 PRBC`), leftover test users (`bench_admin_1795242125`, `donor_audit`), hardcoded dev password in seed command, missing `BloodBankLocation` rows (`0`), and 0 rows in all 9 inter-bank transfer tables (`donor_rahul` from old audit doc does not exist).
- **Pending (3):**
  - `P2-07` **Missing `CrossMatchLog`** model (`DATABASE_DESIGN.md:36`) and overwriting `OneToOneField` on `InfectiousTestRecord` (1:1 instead of immutable 1:N history) + dead `TransferMetric` table (never written anywhere).
  - `P2-09` **Corrupted unused `backend/db.sqlite3`** (131 KB, last modified `2026-11-20 23:00`): fails `makemigrations --check` with `InconsistentMigrationHistory: admin.0001_initial applied before users.0001_initial`.
  - `P2-10` Encryption at rest (`pgcrypto`/column encryption; Donor `national_id`, DOB, `patient_token` stored in plaintext) and automated backups / PITR (NFR-01.2, NFR-04.3).

---

### Phase 3: Authentication, Authorization & Role Management
**Score: `60.0%` (`6.0 / 10.0`) — `3 Completed, 6 Partial, 1 Pending` — Status: `PARTIALLY COMPLETE`**

- **Completed (3):**
  - `P3-01` JWT login, logout, rotation (`ROTATE_REFRESH_TOKENS=True`, `BLACKLIST_AFTER_ROTATION=True`) & PostgreSQL token blacklisting (`SimpleJWT`) + single-flight refresh persistence in `client.js`.
  - `P3-02` Public self-registration locked to un-affiliated `DONOR` with Django `validate_password()` (ADV-01 verified fixed).
  - `P3-09` Frontend auth lifecycle (`AuthContext`, `ProtectedRoute`, `Sidebar`, `Topbar`): zero auto-login, `switchDemoRole` removed, dev credential autofill gated behind `import.meta.env.DEV` and verified **0 matches** in both existing `frontend/dist/` and fresh scratch production build.
- **Partial (6):**
  - `P3-03` Password change, reset & Forgot/Reset UI: Core reset hides tokens & prevents email enumeration for console backend; refresh tokens revoked on reset/change. **Gaps:** if SMTP `EMAIL_HOST` is blank/misconfigured in prod, `send_mail(fail_silently=False)` throws 500 only for existing users (enumeration oracle); `PasswordResetConfirmSerializer:210` omits `user=` in `validate_password()`; `AuthContext.jsx:65-72,90-97` strips `err.response`, breaking DRF field-level errors on `RegisterPage`.
  - `P3-04` Role hierarchy & DRF default `IsAuthenticated`: **Gaps:** `UserSerializer` (`users/serializers.py:16-32`) omits `is_superuser` (breaks frontend superuser checks); `App.jsx:113-118` routes `HOSPITAL_STAFF`/`HOSPITAL_USER` to `/inventory` where backend `BloodUnitViewSet` requires `IsBankStaff` → **403 Forbidden**; `AdminManagementPage` shows all 6 roles to `BANK_ADMIN`; legacy role checks (`SUPER_ADMIN`, `LAB_TECH`, `HOSPITAL_USER`) inconsistent in `Topbar`/`Sidebar`/`UserProfilePage`.
  - `P3-05` Multi-tenant facility isolation across all ViewSets: Major Phase 1 fixes active, **but 8 IDOR/scoping holes remain**:
    1. `HealthScreeningViewSet.perform_create` (`donors/views.py:268-303`) skips verifying `donor` belongs to caller's bank; `donor`/`screened_by` writable on PATCH.
    2. `DonationAppointmentViewSet` (`donors/views.py:306-356`, `serializers.py:106-113`): donor can PATCH `donor`/`blood_bank` (IDOR) or mutate `CONFIRMED`/delete `COMPLETED`.
    3. `DonorViewSet` (`donors/views.py:70-74,89-96`): once a donor books an appointment at Bank B, Bank B can edit the donor's entire profile, defer them, reassign `user`, or steal `registered_bank` from Bank A.
    4. `BloodUnitViewSet.perform_update` (`inventory/views.py:148-157`): allows assigning another bank's `StorageUnit`.
    5. `BloodBankLocationViewSet` (`blood_transfers/views.py:67-82`): allows `DONOR` read (exact GPS coords) and `BANK_ADMIN` reassigning `blood_bank` FK.
    6. `BloodBankViewSet` (`hospitals/views.py:33-51`): exposes all banks + nested `storage_units` (temps/excursions) to `DONOR` and lets `BANK_ADMIN` DELETE their own `BloodBank`.
    7. `ShortageReportViewSet`/`SurplusListingViewSet` (`blood_transfers/views.py:84-185`): unscoped reads leak `clinical_reason`, `reported_by_name`, and bank IDs network-wide.
    8. `SHAPExplanationLogViewSet` (`analytics/views.py:159-163`) unscoped; `IndividualExplainabilityView` skips bank ownership check; `SystemAlertViewSet` (`notifications/views.py:17-52`) allows bank reassignment and DELETE.
  - `P3-07` `UserRoleAudit` with `assigned_from_ip` (`users/0003`, uncommitted): Default-null GDPR minimization works, **but** `users/views.py:225-226` trusts spoofable leftmost `HTTP_X_FORWARDED_FOR.split(",")[0]`, lacks model-level append-only `save`/`delete` guards, uses `on_delete=CASCADE`, and Django Admin permits edits/deletes.
  - `P3-08` Rate limiting & lockout: `throttle_scope` added on 4 auth views (uncommitted), **but** inert in default `settings.py`, `TokenRefreshView` unthrottled, prod lacks Redis `CACHES`, and **zero account lockout** exists.
  - `P3-10` `AdminManagementPage.jsx` + uncommitted `frontend/src/api/admin.js` fix: Committed Phase 4 `admin.js` sent `{ blood_bank, hospital }` instead of `{ blood_bank_id, hospital_id }` (silently nulling associations); uncommitted diff fixes it! Remaining: silent `.catch(() => [])`, hardcoded audit reasons, no confirmation modal, no search/filter.
- **Pending (1):**
  - `P3-06` **`UserViewSet` mass-assignment & `is_active` bypass** (`users/serializers.py:32`, `users/views.py:185-208`): `is_active` is writable on `PATCH /api/v1/users/{id}/`, letting `BANK_ADMIN` bypass `set-active` (token revocation, self-lockout guard, notification); `POST` (passwordless user) and `DELETE` (cascades `UserRoleAudit`) remain enabled.

---

### Phase 4: Frontend Development & Integration
**Score: `45.5%` (`5.0 / 11.0`) — `1 Completed, 8 Partial, 2 Pending` — Status: `IN PROGRESS`**

- **Build & Lint Verified:** `oxlint` → **`0 errors, 24 warnings`** across 51 files (19 `set-state-in-effect`, 2 `purity`, 1 `only-export-components`, 1 `preserve-manual-memoization`, 1 unused `formatDateTime`). `vite build` → **`2,637` modules, `2.51s`**, single chunk **`1,104.77 kB`** (`295.57 kB` gzip) with chunk-size advisory warning. Zero XSS sinks (`dangerouslySetInnerHTML`/`innerHTML`/`eval`/`document.write`).
- **Completed (1):**
  - `P4-01` React 19 + Vite 8 + Tailwind 4 + React Router 7 + Recharts + Axios scaffold, build & lint pipeline.
- **Partial (8):**
  - `P4-02` Mock fallback removal: All 11 `src/api/*.js` wrappers are clean (`0` imports of `fixtures.js`; fail loudly via `apiRequest()`), **but** 4 pages still mask errors via silent `.catch(() => ...)` (`AdminManagementPage`, `DonorPortalPage` ×7 — API error falsely displays `"Deferred"`!, `StorageManagementPage`, `NotificationsPage`), and dead `fixtures.js` (573 lines) remains on disk.
  - `P4-03` Auth & Profile pages (`Login`, `Register`, `ForgotPassword`, `ResetPassword`, `UserProfile`): Core flows work, **but** `RegisterPage` labels username `"Institutional ID"` and loses field-level DRF errors; `UserProfilePage` has no profile edit form despite backend `PUT`/`PATCH`; `LoginPage` drops query/hash on redirect.
  - `P4-04` `DashboardPage.jsx`: Real role-aware KPIs via `/analytics/overview/`, **but** line 528 plots always-`null` `actual` series, line 529 plots `lstm` instead of `fedavg_lstm`, Hospital Staff view lacks refresh/disclaimer, Donor view lacks link to `/donor-portal`, `Sync Telemetry` button lacks disabled state.
  - `P4-05` Registry & Intake pages (`BloodBanks`, `Hospitals`, `Donors`, `Donations`): Core list/create flows aligned, **but** no edit/deactivate/deferral/eligibility/screening-history modals despite exported API helpers; shared modal/page `error` state renders duplicate banners; `DonationRecordsPage` camp dropdown unfiltered & partial form reset.
  - `P4-06` Inventory & Requisition pages (`BloodInventoryPage`, `BloodRequestsPage`):
    - **CRITICAL BUG (`BloodInventoryPage.jsx:337`):** Calls **`await loadData();`** — function is `loadInventory`! Every discard succeeds on backend then crashes with **`ReferenceError: loadData is not defined`**.
    - **RBAC BUG:** `/inventory` allows `HOSPITAL_STAFF` → immediate **403**.
    - **`BloodRequestsPage.jsx:445`:** Renders **"Allocate Unit"** on `REJECTED`, `IN_TRANSIT`, and `DISPATCHED` requisitions; `:29` uses UTC `toISOString()` in local `datetime-local`; `:122-127` non-atomic 2-call create can orphan 0-item requisitions; missing `DISPATCHED` filter; no compatible-group unit filter; raw `window.prompt()` on discard/reject/cancel; no button loading/disable states; no unit transition/audit/discard log UIs.
  - `P4-07` Secondary pages (`DonorPortal`, `ClinicalScreening`, `StorageManagement`, `Notifications`, `Reports`):
    - `ClinicalScreeningPage`: `min="45"` / `min="12"` (`:296-297`) blocks deferred screenings; `t.unit_barcode` absent from backend serializer (`:266`) → renders raw UUIDs; missing `CONFIRMED_POSITIVE`; hardcoded reject reason; no reactive-TTI confirmation modal; unused `formatDateTime`.
    - `DonorPortalPage`: 7 silent `.catch()`; free-text `gender` defaulting to `"Prefer not to say"` vs `MALE`/`FEMALE`/`OTHER` select; unfiltered camps.
    - `StorageManagementPage`: silent `.catch()`; no edit/delete unit UI; stale `locForm` after save.
    - `ReportsPage`: 9 reports + CSV work, **but** no PDF export, no date/bank filters, crash risk if `rows`/`columns` missing; `api/ai.js` blob errors unparsed.
    - `NotificationsPage`: no unread badge; `Topbar` hides bell icon for Hospital Staff & Donors despite Personal Inbox access.
  - `P4-08` AI/FL/XAI pages (`DemandPrediction`, `FederatedLearning`, `ShapExplainability`): Real data & JWT blob PNGs work, **but** `FederatedLearningPage` ignores `source`/`experiment_name`/`execution_mode`/`dropout_events`/`final_metrics`, renders `EXPERIMENT_COMPLETED` grey & dropped clients emerald, hardcodes 3 client keys; `ShapExplainabilityPage` draws non-cumulative delta bars from `y=0` (not a true waterfall), hardcodes 3 banks/5 components, shows Beeswarm guide on all plot tabs; `DemandPredictionPage` displays literal backticks and drops context on `/sharing` links.
  - `P4-09` Sharing & Transfer pages (`InterBankSharingPage`, `TransferTrackingPage`): Complete dual-party workflow & Cryo breach UI, **but** `TransferTrackingPage.jsx:101` pre-checks `crossmatch_acknowledged: true`, `:163/166/172` pre-fill nominal temps (`4.2`/`22.0`/`-20.0`) risking rubber-stamping, missing page-level clinical disclaimer banners, hardcoded package note, uncleaned `setTimeout`s.
- **Pending (2):**
  - `P4-10` Code splitting & asset hygiene: 1.1 MB unsplit single bundle (0 `React.lazy`), unused `App.css`, unused Vite SVGs/PNG, dead `fixtures.js`, `index.html:7` `<title>frontend</title>`, duplicate exports in `constants.js`, 9 missing status styles in `formatters.js`.
  - `P4-11` Accessibility (WCAG 2.1 AA, NFR-06.1): `Modal.jsx` lacks `role="dialog"`, `aria-modal`, `aria-labelledby`, focus trap/backdrop close; systematic missing `<label>`/`htmlFor`/`aria-label` across auth/donor/clinical/storage/admin forms; clickable `<div>`s; widespread low-contrast `text-[10px]` `text-slate-400`; no `aria-live` banners.

*(Note: Frontend `localStorage` JWT storage carries inherent XSS exfiltration risk if any XSS is ever introduced, mitigated currently by zero XSS sinks. Automated frontend testing is scored in Phase 9 to avoid double-counting.)*

---

### Phase 5: Blood Bank Management & Operational Workflows
**Score: `46.2%` (`6.0 / 13.0`) — `1 Completed, 10 Partial, 2 Pending` — Status: `IN PROGRESS`**

*(While CRUD and happy-path service workflows are broadly built across all clinical apps, 10 of 13 areas contain verified safety, concurrency, or logic defects.)*

- **Completed (1):**
  - `P5-13` Biological ABO/Rh compatibility matrix (PRBC cellular rules, FFP inverse plasma rules, exact-match-first FEFO preference in transfer reservation — verified by tests).
- **Partial (10):**
  - `P5-01` Donor management & eligibility (`donors/`): 56-day gap & permanent deferral work, **but** ignores age 18–65, temp screening deferrals, and 112-day double-RBC; `HealthScreening` min validators block recording low-Hb/weight deferrals; naive `date.today()`.
  - `P5-02` Phlebotomy intake & camps (`donations/`): Routed through `DonationService` with eligibility check, **but** lacks `select_for_update` on `Donor` (concurrent double-donation race), doesn't verify a recent passing `HealthScreening`, unprotected `PATCH`/`DELETE` (staff can reassign `blood_bank`/`donor`), no `end_date >= start_date` check, no auto-DIN generator.
  - `P5-04` Blood unit quarantine & state machine (`inventory/`): Mandatory `QUARANTINE` intake + `ALLOWED_UNIT_TRANSITIONS`, **but** `/transition/` lets `BANK_STAFF` jump `RESERVED -> ISSUED_PATIENT/TRANSFERRED` & `IN_TRANSIT -> AVAILABLE` (bypassing requisition/transfer workflows), `AVAILABLE -> AVAILABLE` self-loop, no donor blood-group match check or storage temp/capacity check on intake, arbitrary `expiry_date` accepted, `perform_update` skips `sync_inventory_aggregate`, logs `previous_status=COLLECTED` on `QUARANTINE` create.
  - `P5-05` TTI 5-marker panel & auto-discard (`inventory/services.py:265-367`): Reactive unit + non-terminal siblings auto-discard & donor permanently deferred. **CRITICAL GAPS:** (1) `if is_safe and locked_unit.status in TERMINAL_UNIT_STATUSES` (`:265`) **fails to block/alert when `is_positive=True`** on `ISSUED_PATIENT`/`TRANSFERRED` units (zero recall/lookback alert!), (2) issued/transferred sibling units (`:314`) generate **no recall/lookback alert**, (3) `INDETERMINATE`/`PENDING` sets `overall_safe=False` while leaving `AVAILABLE` units allocatable, (4) `update_or_create` overwrites certified history, (5) no dual-tech separation of duties.
  - `P5-06` Expiry sweep & aggregate sync: Works on happy path + Phase A commits expiry outside rollback, **but** `sweep_expired_units` omits `TESTED_SAFE`/`COLLECTED` and `.order_by("id")`; `sync_inventory_aggregate` omits `TESTED_SAFE`/`IN_TRANSIT`/`COLLECTED` from `total_units`.
  - `P5-07` Hospital requisition lifecycle & atomic allocation (`blood_requests/`): Dual row-lock prevents double-alloc & over-alloc, **but** no urgency sorting (`ordering = ["-created_at"]`), allocation allowed on `PENDING`, `RequisitionAuditEvent` logs **`from_status == to_status`** (`services.py:234-241`), `_release_reserved_units` (`:471`) fails to cancel if reserved unit expired (and leaves stale `FulfillmentLog` rows), `dispatch` succeeds with 0 reserved units, `complete` can skip `IN_TRANSIT`, unprotected `DELETE` orphans `RESERVED` units.
  - `P5-09` Inter-bank surplus/shortage & TFI (`blood_transfers/services.py`): Haversine & `BloodBankLocation` checks work, **but** `identify_surplus` (`:221-225`) **omits `component_code` filter** when fetching `DemandForecastRecord`, `calculate_tfi()` (`:536-539`) **hardcodes `comp_score=1.0`, `shelf_life_margin=48.0`, and uses a dummy linear formula**, GET `recommendations` mutates DB, radius/transit defaults mismatch (`250km/6h` vs `150km/4h`), `S_cold` rating missing, `s_exp` uses oldest bag only, `ShortageReportViewSet.perform_create` accepts `units_needed=0`.
  - `P5-10` Dual-party transfer handshake (`blood_transfers/services.py`): Bank ownership & row locks work, **but**:
    - **CRITICAL HANDSHAKE BYPASS (`:864, :896`):** `package_transfer` accepts `SUPPLIER_APPROVED` (skips `REQUESTER_CONFIRMED`) and `dispatch_transfer` accepts `REQUESTER_CONFIRMED` (skips `PACKAGED`)!
    - **`views.py:365,373`:** `bool("false")` evaluates to **`True`** for `crossmatch_acknowledged`.
    - **`services.py:921-925`:** `dispatch_transfer` never sets `BloodUnit.status = IN_TRANSIT` (stays `RESERVED`).
    - **`services.py:1061-1063`:** `verify_and_complete_transfer` leaves **old bank's `storage_unit` FK attached** when `target_storage_unit=None`; never checks expiry during transit.
    - **`services.py:106-112`:** `generate_signature_hash` is unkeyed SHA-256 with discarded timestamp (not verifiable digital signature).
    - Legacy `supplier_approve_transfer` / `verify_and_accept_dispatch` still sit in service bypassing locks; `cancel_transfer` lacks expiry check and only notifies supplier.
  - `P5-11` Cold-chain validation & telemetry: Fail-closed `COLD_CHAIN_TRANSIT_RANGES` covers all 5 components incl. Cryo `<= -18°C` at dispatch/telemetry/arrival, **but** `log_cold_chain_reading` accepts `NaN`/`Inf` (500) and doesn't require `IN_TRANSIT`; `hospitals/views.py:114` `NaN` 500; storage excursions don't quarantine affected units; breach log text wrong on prior in-transit breach with normal arrival temp; 3 different `disposal_method` strings across services.
  - `P5-12` Alerts, notifications & CSV reports (`notifications/`, `analytics/reports.py`): Real env-gated email/SMS (default `INTERNAL_ONLY`) & 9 RBAC reports, **but** **CSV export has zero formula-injection escaping (`=`, `+`, `-`, `@`)** (`reports.py:278-287`) and silently truncates at 500 rows; `"expired"` report includes non-expired terminal statuses; donor PII exported to any `BANK_STAFF` with N+1 query; email/SMS runs synchronously inside HTTP requests (up to 5s/recipient); no `SMS_WEBHOOK_URL` scheme allowlist; `monitoring.py` holds `@transaction.atomic` during ML inference and swallows DB exceptions.
- **Pending (2):**
  - `P5-03` **Component separation workflow** (whole blood → PRBC/FFP/Platelets/Cryo) & **auto-generated DIN / ISBT-128 barcodes**.
  - `P5-08` **Serological cross-matching workflow** (`CrossMatchLog`, IAT/antibody check) & **dual-technologist verification** (NFR-02.2).

---

### Phase 6: Machine Learning & Blood Demand Forecasting
**Score: `60.0%` (`6.0 / 10.0`) — `3 Completed, 6 Partial, 1 Pending` — Status: `PARTIALLY COMPLETE`**

- **Verified Dataset Ground Truth:** `ml/data/raw/blood_demand_raw_synthetic.csv` = **`126,600` rows** (`19.06 MiB`, `1,055` days `2024-01-01`–`2026-11-20`, 3 banks × 8 groups × 5 components). Processed (`metadata.json`): **`123,000` rows** (`94,920` train / `18,360` val / `9,720` test), **62 features** (`39` continuous scaled train-only + `23` binary/one-hot).

#### Verified Multi-Horizon Benchmarks (`ml/evaluation/phase3_benchmarks.json`, `SYNTHETIC_BENCHMARK`)

| Horizon | Model | MAE | RMSE | WAPE | MAPE (`y>0`) | R² |
|---|---|---:|---:|---:|---:|---:|
| **7d Direct** (`n=5,400`) | **Centralized GRU** (`hidden=48`, 31,591p) | **1.275** | **2.452** | **35.22%** | 45.12% | **0.8930** |
| **7d Direct** | Centralized XGBoost (`150×7`) | 1.294 | 2.519 | 35.76% | 47.03% | 0.8871 |
| **7d Direct** | Centralized LSTM (unidir., 68,775p) | 1.360 | 2.526 | 37.58% | **38.42%** | 0.8864 |
| **7d Direct** | **FedAvg Global LSTM (10r FL)** | 1.508 | 3.089 | 41.67% | 40.00% | 0.8302 |
| **7d Direct** | *MA-7 / Naive Lag-1 Baselines* | 1.842 / 2.389 | 3.819 / 5.192 | 50.89% / 66.02% | 68.16% / 88.44% | 0.7404 / 0.5203 |
| **14d Rollout** (`n=120`) | **XGBoost** / GRU / LSTM / FedAvg | **1.269** / 1.299 / 1.360 / 1.554 | **2.928** / 3.150 / 3.102 / 3.789 | **35.82%** / 36.66% / 38.40% / 43.88% | — | **0.8569** / 0.8344 / 0.8394 / 0.7604 |
| **30d Rollout** (`n=120`) | **XGBoost** / GRU / LSTM / FedAvg | **1.310** / 1.420 / 1.628 / 1.695 | **2.590** / 3.097 / 3.715 / 3.829 | **36.52%** / 39.58% / 45.39% / 47.27% | — | **0.8824** / 0.8319 / 0.7581 / 0.7430 |
| **30d Baseline** | *MA-7 / Naive Lag-1* | 1.828 / 2.319 | 3.779 / 4.584 | 50.96% / 64.64% | — | **0.7496** / 0.6316 |

*(Untracked `phase5_multiseed_validation.json`: 3 seeds `[42, 123, 2026]` on short 150-step budget → MAE `1.838 ± 0.016`, WAPE `50.78 ± 0.43%`, R² `0.7388 ± 0.0063` — stability check, not full convergence. Subgroup `error_analysis.json`: rare Rh-negative groups `O-/B-/A-/AB-` and `CRYO` have `93%–157%` WAPE due to near-zero daily counts.)*

- **Completed (3):** `P6-03` Multi-model architectures & checkpoints (`lstm.py`, `gru.py`, `xgboost_baseline.py`); `P6-04` Comparative multi-horizon evaluation vs `MA-7`/`Naive Lag-1` + subgroup error analysis; `P6-10` Inference latency (`< 1.0s` NFR-03.2: 0.03–0.19s batch, ~74ms warm; 561ms cold start noted).
- **Partial (6):**
  - `P6-01` Dataset: **Purely synthetic**, **3 banks** (not 5 per roadmap), **2.89 years** (not 3); zero real hospital EHR data exists.
  - `P6-02` Preprocessing & anti-leakage: Train-only `StandardScaler` & chronological split OK, **but** pre-split `ffill/bfill/median` imputation leaks val/test info (`pipeline.py:30-41`), contemporaneous `num_requests`/`num_fulfilled_requests`/`fulfillment_ratio` act as day-`t` demand proxies, and `dataset.py:78` falsely says "non-overlapping" (actually stride-1 overlapping).
  - `P6-05` Multi-horizon 7/14/30d: Genuine iterative 7d-block rollout, **but** `_advance_feature_row` (`inference.py:269-331`) **freezes 14 exogenous/same-day features** for all 30 steps; `fedavg_lstm` 30d R² (`0.7430`) trails `MA-7` (`0.7496`).
  - `P6-06` Serving & persistence (`inference.py`, `analytics/services.py`): Loads real checkpoints (`strict=True, weights_only=True`), **but** **`analytics/services.py:448-467` compares PRBC-only forecast against ALL-component `live_supply`!** `artifact_sha256` never updates on retrain; unknown bank silently maps to `BB-METRO-01`.
  - `P6-08` Live PG consumption ETL: `extract_pg_daily_records` switches at `>= 30` days, **but** live DB has `< 30` days (falls back to `SYNTHETIC_BENCHMARK_SERIES`), and even at `>= 30` days copies 14+ features from synthetic CSV template (`inference.py:432-447`).
  - `P6-09` Forecast snapshot & drift tracking: `DemandForecastRecord` persists snapshots (**32 live rows**, mutated on GET!), **but zero drift detection** (no PSI/KS/actual-vs-predicted monitor).
- **Pending (1):**
  - `P6-07` Statistical 95% confidence intervals (FR-12.2): Purely heuristic `lower = 0.85×`, `upper = 1.20× + 1` (`inference.py:533-536`); no CI columns on `DemandForecastRecord`.

---

### Phase 7: Federated Learning Implementation Using Flower
**Score: `45.5%` (`5.0 / 11.0`) — `2 Completed, 6 Partial, 3 Pending` — Status: `IN PROGRESS`**

- **Completed (2):**
  - `P7-01` Flower `1.44.0` server (`server.py`), `BloodBankFlowerClient(NumPyClient)` with `.copy()` fix, `WeightedFedAvg` strategy, aligned GRU `hidden_dim=48`.
  - `P7-08` Zero-raw-data-transmission payload verification (`ParameterPrivacyAuditor`): verified **14 float32 tensors, 68,775 floats, 275,100 bytes (268.65 KiB), 0 raw clinical/patient records**, SHA-256 logged. *(Only `client_id`/`bank_name` strings accompany scalar metrics.)*
- **Partial (6):**
  - `P7-02` Isolated client silos: 3 disjoint CSV folders (`31,640` train / `6,120` val / `3,240` test each = `107.11 MiB`), **but** sliced from globally scaled CSVs and reads centralized `metadata.json` (`target_mean_train`/`target_std_train`) — leaking global scaler statistics across clients.
  - `P7-04` Local training, FedAvg aggregation & convergence: Verified 10-round in-process (`federated_lstm_history.json`, `15.74 MiB` fit-only traffic) & 4-round `phase3_experiments.json` (`fedavg_max_abs_diff = 3e-08`, `dW` confirmed). **Issues:** 10r run **overfit after Round 4** (R4 peak `MAE=1.462 / WAPE=40.41%` vs saved R10 `1.508 / 41.67%` — always saves final round, no best-round checkpointing); `phase3_experiments.json` local-only `dW=0.0` aliasing artifact was never re-run; `weighted_fedavg.py` omits `evaluate()` download & gRPC framing bytes; `compare_federated.py` hardcodes `36.9 MB` raw data (actual raw `19.06 MiB`, processed `107.11 MiB`).
  - `P7-05` Multi-process gRPC & fault tolerance: Verified 4-process loopback (plain `127.0.0.1:8091` `37.68s` & server-TLS `127.0.0.1:8097` `62.58s`, `SERVER_RC=0`, `CLIENT_RCS=[0,0,0]`) + in-process R2 dropout recovery (`BB-APEX-03`). **Issues:** `start_flower_grpc_server` (`server.py:188-233`) **never wires `evaluate_fn` or calls `save_global_checkpoint()`** (gRPC CLI never saves models!); no `FedProx` or `FedAsync` for non-IID drift/stragglers; no multi-process dropout test.
  - `P7-06` Global checkpoint deployment into Django: `global_fedavg_lstm.pt` IS loaded as default `fedavg_lstm`, **but zero hot-reloading** (`_default_predictor.models` caches forever until server restart).
  - `P7-07` DB tracking & FL status API: `FederatedExperimentRun` (2), `RoundRecord` (8), `ClientParticipation` (24) persisted & served, **but** `PRIVACY_HONESTY` hardcoded `False` (`analytics/services.py:597-609`), JSON fallback hardcodes `31640`/`0.333`/3 bank names, no live Flower server probe or UI round trigger.
  - `P7-09` Transport security (`federated/security/tls_certs.py`, uncommitted): Generates valid X.509 RSA-2048 CA + server (SAN `localhost`/`127.0.0.1`) + client certs; **server-auth TLS verified** over 4-process gRPC. **Gap:** **mTLS client-cert enforcement is NOT active** (`fl.server.start_server()` lacks `require_client_auth=True`; requires Envoy/Nginx proxy).
- **Pending (3):**
  - `P7-03` **Missing `python manage.py run_fl_client --bank-id`** Django management command and **zero live PostgreSQL client training** (100% synthetic CSVs; `client_runner.py` hardcodes 3 synthetic IDs).
  - `P7-10` **Differential Privacy (`DP-SGD` via Opacus) NOT integrated into Flower FL:** Untracked `phase5_privacy_experiments.py` runs real Opacus `DPLSTM` on a **standalone `DPDemandLSTM`** (`64→32→7`, not production `64→32→16→7`), capped at 80 batches/round, creates a fresh `PrivacyEngine()` every round (uncomposed `ε=0.1321` reported identically for R1 & R2!), and **utility collapsed (`MAE=3.922`, `WAPE=108.37%`, `R²=0.0064`)**!
  - `P7-11` **Cryptographic Secure Aggregation (`SecAgg`/`SecAgg+`) NOT integrated into Flower FL:** Untracked `federated/security/secure_agg.py` is a **toy math prototype** using deterministic `sha256("ephemeral-demo:{round_id}:{cid_i}:{cid_j}")` seeds (`:47-49`), no ECDH/PKI, no Shamir dropout recovery, verified only on `(16,8)`/`(8,)` random tensors (`max_abs_err=3.97e-08`).

---

### Phase 8: Explainable AI, SHAP & Decision Support System
**Score: `62.5%` (`5.0 / 8.0`) — `2 Completed, 6 Partial, 0 Pending` — Status: `PARTIALLY COMPLETE`**

- **Completed (2):**
  - `P8-01` Genuine `shap.TreeExplainer` over all 7 XGBoost horizon estimators with efficiency axiom (`err < 1e-4`).
  - `P8-04` `ClinicalShapNarrator`: Deterministic rule-based clinical prose with corrected `net_gap_lag1` surplus/deficit wording and `raw_input_value` reporting.
- **Partial (6):**
  - `P8-02` Scenario perturbation scaling: `feature_scaler.pkl` scaling fixed, **but** **`shap_explainer.py:354` sets `dengue_epidemic_index = max(..., 4.5)` — 4.5× outside `[0.0, 1.0]` training range** (OOD bug); unknown bank falls back to `BB-METRO-01`.
  - `P8-03` Neural model explanations (`lstm_explainer.py`): Real PyTorch autograd 32-step Integrated Gradients directly on `global_fedavg_lstm.pt`/`lstm`/`gru` (NOT proxied via XGBoost), **but** loose completeness tolerance (`max(0.25, 0.08×|Δ|)`), keys mislabeled `shap_value`, no IG plots, **100% synchronous** (no Celery SHAP task).
  - `P8-05` Diagnostic plots: 3 PNGs regenerated `2026-12-18 23:14` & served via CWD-independent `REPO_ROOT` + Bearer JWT blob URL, **but** XGBoost-only (sampled from `test.csv`), no force plot.
  - `P8-06` `SHAPExplanationLog` persistence & isolation: 2 rows live, **but** `SHAPExplanationLogViewSet` lacks tenant scoping, `IndividualExplainabilityView` skips bank ownership check & writes DB rows on GET.
  - `P8-07` `InventoryMonitoringService` DSS integration: `bank.code` bug fixed, real `fedavg_lstm` wired, resolved shortages/surpluses deactivated, **but** wraps ML loop in `@transaction.atomic`, uses uniform `10/5/5d` thresholds vs FR-10.2 time-based coverage (`<24h`/`<72h`, Platelets 48h, PRBC 7d), swallows DB exceptions silently, lacks cross-dedup with `inventory/tasks.py`, `update_or_create` risks `MultipleObjectsReturned`.
  - `P8-08` Non-autonomous DSS guardrails & disclaimers: `DSSRecommendationRecord` persisted & core human handshake modeled, **but** bypassed by transfer `package`/`dispatch` skip bug, `BloodRequestsPage` allocate button, pre-checked `crossmatch_acknowledged: true`, and missing disclaimers on Sharing/Tracking/FL/Hospital Dashboard views.

---

### Phase 9: Security, Integration Testing, Performance & Quality Assurance
**Score: `45.0%` (`4.5 / 10.0`) — `1 Completed, 7 Partial, 2 Pending` — Status: `IN PROGRESS`**

- **Completed (1):**
  - `P9-01` **Automated Django/PostgreSQL Test Suite (Verified Directly):**
    - Command: `.\venv\Scripts\python.exe backend/manage.py test tests --keepdb --verbosity=1`
    - Result: **`Ran 130 tests in 508.511s — OK`** (exit code `0`; `0` failures, `0` errors, `0` runtime skips; AST-counted `130` `test_*` methods across `19` test modules — note 2 conditional `skipTest` guards exist and all 9 `backend/<app>/tests.py` files are empty 63-byte stubs).
- **Partial (7):**
  - `P9-02` **Backend code coverage (NFR-08.2 ≥ 85%):** Read-only `coverage report` from existing `.coverage` (`2026-12-19 00:05`) shows **`84%` overall (`4,725` stmts, `740` miss)** — **just below the 85% threshold**, excluding `ml/`, `federated/`, and `settings_prod.py`. Weakest modules: `notifications/views.py` `62%`, `donors/views.py` `62%`, `notifications/services.py` `69%`, `blood_transfers/views.py` `70%`, `inventory/views.py` `70%`, `blood_requests/views.py` `77%`, `analytics/services.py` `77%`, `users/services.py` `78%`, `common/permissions.py` `79%`. Core services strong: `inventory/services.py` `97%`, `blood_transfers/services.py` `92%`, `blood_requests/services.py` `86%`.
  - `P9-03` Frontend lint & prod build: `oxlint` `0 errors / 24 warnings`; `vite build` clean (`2.51s`, zero dev creds in `dist/`), **but** no ESLint/Prettier config and `1.1 MB` bundle warning.
  - `P9-05` Playwright E2E (`tests/e2e_playwright_runner.py`, untracked + `playwright 1.66.1`): Spins up isolated `test_fsbb_e2e_db` + threaded WSGI/SPA proxy, **but** **`docs/e2e_playwright_results.json` does NOT exist** (no verified execution artifact!), hardcodes `chromium-1234`, `j5` only verifies page titles load (doesn't execute a transfer), `j3` skips TTI panel.
  - `P9-06` Concurrency & locking: Requisition same-unit/quota locks & transfer double-approve verified PASS on PostgreSQL, **but** `DonationService.process_phlebotomy_intake` lacks `Donor` lock, `Appointment` actions lack locks, `sweep_expired_units` & `blood_requests` lack `.order_by("id")` deadlock prevention.
  - `P9-07` Security audit & OWASP hardening: ADV-01..08a fixed, SQLi-safe ORM, zero React XSS sinks, **but** newly discovered IDORs (8 endpoints), `UserSerializer.is_active` bypass, handshake bypass, reactive TTI on issued unit, CSV formula injection, spoofable `X-Forwarded-For[0]`, `bool("false")`, `health_check` info leak, `localStorage` JWTs, no account lockout.
  - `P9-08` Performance & SLA benchmarking (NFR-03: 100 rps < 200ms): Single-user warm latencies measured previously (74ms pred, 6ms SHAP, 2.7ms DSS, 1.4ms sweep), **but zero concurrent 100 rps load test** (no Locust/k6/wrk), and `scratch/independent_performance_benchmark.py` references missing `train_features.pt` + typo `PACKED_RED_BLOOL_CELLS` and writes no JSON output.
  - `P9-09` Deploy & dependency security: `settings_prod.py` passes `check --deploy` `0 issues` with env vars, **but** dev `.env` has `DEBUG=True`, Docker/Nginx fails boot, no `pip-audit`/`bandit`/`npm audit`/SBOM.
- **Pending (2):**
  - `P9-04` **Frontend unit/component tests** (Vitest/Jest/RTL — zero installed or written).
  - `P9-10` **Regression tests for newly discovered bugs** (`BloodInventoryPage` discard crash, `HOSPITAL_STAFF` `/inventory` 403, transfer handshake bypass, reactive TTI on issued unit, `identify_surplus` component filter, PRBC vs all-component stock, CSV formula injection, `dengue_epidemic_index=4.5`).

---

### Phase 10: Documentation, IEEE Research Paper & Final Deployment Readiness
**Score: `43.8%` (`3.5 / 8.0`) — `1 Completed, 5 Partial, 2 Pending` — Status: `IN PROGRESS`**  
*(Documentation & IEEE Paper sub-score excluding `P10-08` Deployment Readiness: **`50.0%`**, `3.5 / 7.0`.)*

- **Completed (1):**
  - `P10-05` Original draft `Federated_Smart_Blood_Bank_IEEE_Final.docx` preserved untouched (55 paragraphs, 1 table, 0 images); revised `.docx` parses cleanly with OpenXML, keeps 2-column IEEE layout and all 15 original references verbatim.
- **Partial (5):**
  - `P10-01` `README.md`: Good structure/quickstart, **but** outdated (React 18, omits Docker/Celery/Phase 4 pages/130 tests).
  - `P10-02` Technical specs (`SYSTEM_INTEGRATION`, `FEDERATED_LEARNING_DESIGN`, `EXPLAINABLE_AI_SHAP`, `DATABASE_DESIGN`, `EXPERIMENT_RESULTS`): Major factual drift vs code (`12.18%` WAPE, `Bi-LSTM`, `98.4%`, `1.38–1.42` MAE, 71 tests, old DB table names).
  - `P10-03` Audit reports: Dec 18 reports (`COMPLETE_FEATURE_AUDIT`, `PHASE_1..4_REMEDIATION_REPORT`) are honest and thorough, **but** older reports still assert `"GRADE A"` / nonexistent test filenames / wrong versions / missing `donor_rahul`, and **no `PHASE_5_REMEDIATION_REPORT.md`** exists for uncommitted Phase 5 work.
  - `P10-06` Experiment reproducibility: Good JSON outputs (`phase3_benchmarks.json`, `phase3_experiments.json`, `phase5_privacy_results.json`, `phase5_multiseed_validation.json`), **but** `dW=0.0` local aliasing artifact not re-run, `compare_federated.py` hardcodes `36.9 MB`, `build_paper.py` & benchmark scripts stranded in `scratch/`.
  - `P10-07` Git hygiene: 16 clean commits through `37792ff`, **but** 8 modified tracked files + 15+ untracked Phase 5 / `scratch/` files uncommitted; no release tag.
- **Pending (2):**
  - `P10-04` **IEEE Research Paper Accuracy** (`Federated_Smart_Blood_Bank_IEEE_Revised.docx`, `31,353` bytes, 156 paragraphs, 6 tables, **`0 inline_shapes`**): Verified directly via `python-docx` and `scratch/build_paper.py` — **Table IV centralized 7d metrics match**, **but almost every other empirical/architectural claim contradicts the codebase:**

    | Paper Claim (`.docx` / `build_paper.py`) | Verified Ground Truth |
    |---|---|
    | `Bi-LSTM` / `Bi-directional` (`×5` occurrences) | Unidirectional 2-layer LSTM (`bidirectional=False`) |
    | `82,680` rows, `689` days, `51,000` train *(pulled from `test_ml_dataset.py` stdout!)* vs Table V `94,920` | `126,600` raw / `123,000` processed, `1,055` days, `94,920` train (**self-contradicting inside paper!**) |
    | `67-dimensional` features; Table III sums to `50`; `T_in = 14d` | `62` features, `seq_len = 30d` |
    | FL `5` rounds, `MAE 1.392`, `RMSE 2.581`, `WAPE 38.45%`, `"within 2.3%"` | `10` rounds, final `MAE 1.508`, `RMSE 3.089`, `WAPE 41.67%` (**+10.9% worse** than centralized `1.360`; best R4 `1.462`) |
    | Bandwidth `268.65 KB` vs hardcoded `36.9 MB` raw | 10-round FL fit traffic = **`15.74 MiB`**; actual raw CSV = `19.06 MiB` (`107.11 MiB` processed) |
    | `KernelSHAP` & Fig. 3 features (`emergency_ratio`, `is_friday`, `current_safety_stock`) | No `KernelSHAP` (`TreeExplainer` + `IntegratedGradients`); none of those feature names exist in `metadata.json` |
    | `"4 high-resolution schematics"` (`PAPER_REVISION_REPORT.md`) | **`0 inline_shapes`** embedded inside `.docx` |
    | `TLS 1.3` encrypted gRPC & `96` tests | Uncommitted server-auth TLS only (no mTLS); `130` tests passing |
    | Table VI latencies (`184.2ms`, `89.5ms`, `34.1ms`, `412.0ms`, `12.4ms`) | Unverified; no saved benchmark JSON exists (`independent_performance_benchmark.py` broken) |

  - `P10-08` **Final Deployment Readiness**: Docker stack won't boot, Nginx TLS 1.3 commented out, no live Celery/Redis smoke test, no backups/PITR, no monitoring/observability (Prometheus/Sentry), no runbook.

---

## 5. Phase-Wise Completion Table

| Phase | Total Requirements | Completed | Partial | Pending | Completion % | Status |
|---|---:|---:|---:|---:|---:|---|
| Phase 0: Project Planning, Requirements & Architecture | 8 | 4 | 4 | 0 | **75.0%** | MOSTLY COMPLETE |
| Phase 1: Backend Foundation & Django Configuration | 10 | 2 | 6 | 2 | **50.0%** | PARTIALLY COMPLETE |
| Phase 2: Database Design, Models & Migrations | 10 | 4 | 3 | 3 | **55.0%** | PARTIALLY COMPLETE |
| Phase 3: Authentication, Authorization & Role Management | 10 | 3 | 6 | 1 | **60.0%** | PARTIALLY COMPLETE |
| Phase 4: Frontend Development & Integration | 11 | 1 | 8 | 2 | **45.5%** | IN PROGRESS |
| Phase 5: Blood Bank Management & Operational Workflows | 13 | 1 | 10 | 2 | **46.2%** | IN PROGRESS |
| Phase 6: Machine Learning & Blood Demand Forecasting | 10 | 3 | 6 | 1 | **60.0%** | PARTIALLY COMPLETE |
| Phase 7: Federated Learning Implementation (Flower) | 11 | 2 | 6 | 3 | **45.5%** | IN PROGRESS |
| Phase 8: Explainable AI, SHAP & Decision Support System | 8 | 2 | 6 | 0 | **62.5%** | PARTIALLY COMPLETE |
| Phase 9: Security, Integration Testing, Performance & QA | 10 | 1 | 7 | 2 | **45.0%** | IN PROGRESS |
| Phase 10: Docs, IEEE Research Paper & Final Deployment | 8 | 1 | 5 | 2 | **43.8%** | IN PROGRESS |
| **TOTAL (All Unique Requirements, Zero Double-Counting)** | **109** | **24** | **67** | **18** | **52.75%** | **PARTIALLY COMPLETE** |

**Formula:** `Phase % = (Completed × 1.0 + Partial × 0.5 + Pending × 0.0) / Total × 100`.  
**Overall:** `(24 + 67 × 0.5 + 18 × 0.0) / 109 = 57.5 / 109 = 52.75%` *(strict defect-free `Completed / Total = 24 / 109 = 22.02%`)*.

---

## 6. Previous Report Verification & Claim Comparison

| Previous Claim / Report | Independent Verification Verdict | Details |
|---|---|---|
| `FINAL_PROJECT_AUDIT.md` (Nov 21): `"PRODUCTION-READY / GRADE A"`, `"100% schema alignment"` | **FALSE / REGRESSED CLAIM** | Already refuted by Dec 18 Phase 1–2 remediations; still leaves critical defects (handshake bypass, reactive TTI on issued unit, IDORs, non-bootable Docker). |
| `TEST_REPORT.md` (Nov 21): `96/96`, Python `3.12` / PG `16` / Django `5.1.7` / Flower `1.15`, lists `test_authentication.py`, `test_core_models_and_apis.py`, etc. | **INACCURATE FILENAMES & VERSIONS** | Actual: `130/130` PASS on Python `3.11.9` / PG `18.6` / Django `5.2.19` / Flower `1.44.0`; cited filenames do not exist. |
| `AUTHENTICATION_AUDIT_REPORT.md` (Nov 22): Auth hardened, `donor_rahul` seeded, `16` pages | **PARTIALLY VERIFIED / STALE** | Auto-login removal & blacklisting **still work**; `donor_rahul` **does not exist** in live PG (has `donor_audit`, `bench_admin_1795242125`); now `23` pages; `is_active` bypass & `UserSerializer.is_superuser` omission remain. |
| `PHASE_9_INDEPENDENT_VERIFICATION.md` (Nov 21): PG 18.6, `96/96`, no DP-SGD/SecAgg, cold `561ms` / warm `74ms` | **MOSTLY ACCURATE (for Nov 21)** | Versions & privacy warning were honest; `2` conditional `skipTest` guards exist; `82,680` / `689d` conflicted with disk CSV (`126,600` / `1,055d`). |
| `PAPER_REVISION_REPORT.md` (Nov 21): `"4 high-resolution schematics"`, `Bi-LSTM`, `1.392` FL MAE, `67` features | **CONTRADICTED** | `.docx` has **`0 inline_shapes`**, unidirectional LSTM, `1.508` FL MAE, `62` features, self-contradictory `51,000` vs `94,920` rows. |
| `PHASE_1..3_REMEDIATION_REPORT.md` (Dec 18): ADV-01..08a, mock removal, real ML/FL/SHAP wiring | **LARGELY VERIFIED — WITH NEWLY DISCOVERED GAPS** | All core fixes remain active & `130/130` pass; **missed:** `package`/`dispatch` handshake skip, reactive TTI on issued unit, `identify_surplus` missing `component_code`, PRBC vs all-component stock mismatch, `dengue_epidemic_index=4.5`, `start_flower_grpc_server` no checkpoint save, `blood_bank_id` bug in `admin.js` (fixed uncommitted!). |
| `PHASE_4_REMEDIATION_REPORT.md` (Dec 18): **`87.26%`**, `127/127`, `93.18%` integration | **OVERSTATED — NEWLY DISCOVERED BUGS** | Additive migrations, Donor Portal, Reports, Admin Console, Storage pages exist and tests pass; **missed:** `BloodInventoryPage` `ReferenceError: loadData`, `HOSPITAL_STAFF` 403 on `/inventory`, `admin.js` `{blood_bank}` bug, `ClinicalScreeningPage` `min=45/12` & raw UUIDs, `BloodRequestsPage` Allocate on REJECTED/IN_TRANSIT/DISPATCHED, CSV formula injection, `from_status==to_status`, `UserSerializer.is_active` bypass, 8 IDORs. |
| **Uncommitted Phase 5 work** (`docker/`, `settings_prod.py`, `celery.py`, `tasks.py`, `secure_agg.py`, `tls_certs.py`, `e2e_playwright_runner.py`, `phase5_*`) | **NEWLY COMPLETED (Partial) — NO REPORT** | `settings_prod.py` passes `check --deploy` `0 issues`; 3 Phase 5 tests pass; **newly discovered:** Docker stack won't boot, Opacus DP-SGD collapsed (`R²=0.0064`), `secure_agg.py` is demo-only, `e2e_playwright_results.json` missing, `X-Forwarded-For[0]` spoofable. |

**Regression Status:** No previously verified passing test regressed (`130/130` PASS). Live `smartbloodbank_db` gained `32` `DemandForecastRecord` and `2` `SHAPExplanationLog` rows since Phase 4's snapshot; all 22 original operational tables and `5/5` `NULL` legacy donors remain intact.

---

## 7. Prioritized Remaining Work & Pending Tasks

### Critical Priority (Must Fix Immediately — Safety, Security, Broken Boot/Crash)

| # | Phase | Task | Why Necessary / Impact | Status | Dependencies | Exact Files / Modules | Recommended Approach & Verification |
|---|---|---|---|---|---|---|---|
| **C-01** | P4 | Fix `loadData()` → `loadInventory()` crash after discard | Every blood unit discard crashes UI with `ReferenceError` | Broken | None | `frontend/src/pages/BloodInventoryPage.jsx:337` | Replace `loadData()` with `loadInventory()` and swap `window.prompt` for `Modal`. Verify in Playwright discard flow. |
| **C-02** | P5 | Block/trigger recall alerts for reactive TTI on `ISSUED_PATIENT`/`TRANSFERRED` units & siblings; handle `INDETERMINATE`/`PENDING` | Direct patient safety / lookback failure; `INDETERMINATE` leaves `AVAILABLE` unit allocatable | Broken | None | `backend/inventory/services.py:265-367` | Reject silent status overwrite on terminal units, emit `CRITICAL` recall `SystemAlert` + staff/hospital notifications for issued/transferred units & siblings, move `INDETERMINATE`/`PENDING` units to `QUARANTINE`. Add regression tests. |
| **C-03** | P5 | Fix inter-bank two-party handshake bypass, `IN_TRANSIT` unit status, old `storage_unit` FK & `bool("false")` | Supplier can bypass `REQUESTER_CONFIRMED`; unit stays `RESERVED` in transit; cross-bank FK corruption on arrival | Broken | None | `backend/blood_transfers/services.py:864,896,921-925,1059-1063`, `views.py:365,373` | Require `REQUESTER_CONFIRMED` for `package`, `PACKAGED` for `dispatch`, transition `BloodUnit` to `IN_TRANSIT`, clear/require `target_storage_unit`, check transit expiry, parse boolean strictly (`val is True` or `"true"`). Add tests. |
| **C-04** | P3 | Close `UserViewSet` `is_active` mass-assignment bypass & 8 IDOR/tenant-scoping gaps | `BANK_ADMIN` bypasses token revocation; cross-bank donor stealing/screening/storage/alert tampering; `DONOR` sees GPS coords | Broken | None | `users/serializers.py:32`, `users/views.py:185`, `donors/views.py`, `donors/serializers.py`, `donations/views.py`, `inventory/views.py:148`, `hospitals/views.py:33`, `blood_requests/views.py`, `blood_transfers/views.py`, `notifications/views.py`, `analytics/views.py:159` | Mark `is_active` read-only on `UserSerializer`, restrict `UserViewSet` `POST`/`DELETE`; enforce bank ownership on `HealthScreening`, `DonationAppointment`, `Donor`, `DonationRecord`, `BloodUnit.storage_unit`, `BloodBankLocation`, `SystemAlert`, `SHAPExplanationLog`, `ShortageReport`/`SurplusListing`. Add adversarial tests. |
| **C-05** | P4/P3 | Fix `HOSPITAL_STAFF` `403` on `/inventory` & commit `frontend/src/api/admin.js` fix | Hospital users hit immediate 403 in Sidebar; committed `admin.js` nulls facility associations | Broken / Uncommitted | None | `frontend/src/App.jsx:113-118`, `Sidebar.jsx`, `BloodInventoryPage.jsx`, `frontend/src/api/admin.js` | Either point hospital role to `/blood-inventory/` aggregate view or restrict `/inventory` to `BANK_OPERATORS`; commit `admin.js` `blood_bank_id`/`hospital_id` fix. |
| **C-06** | P1/P10 | Fix Docker / Nginx / `settings_prod` boot blockers | Stack cannot build or boot (PyTorch wheel fail, SSL redirect loop, PG SSL mismatch, unhealthy Celery) | Broken | None | `docker/backend.Dockerfile`, `docker/nginx.conf`, `docker-compose.yml`, `.env.production.example`, `backend/config/settings_prod.py`, add `.dockerignore` | Add `--extra-index-url https://download.pytorch.org/whl/cpu`; match `DB_SSLMODE` to PG container (or mount PG certs); enable TLS server block or dev HTTP override + `127.0.0.1` in `ALLOWED_HOSTS`; override Celery `HEALTHCHECK`; add `migrate` + `collectstatic` entrypoint & Redis `CACHES`. Test `docker compose build && up`. |
| **C-07** | P10 | Reconcile IEEE paper (`Federated_Smart_Blood_Bank_IEEE_Revised.docx`) & core docs with verified reality | Submitting contradicted claims (`Bi-LSTM`, `1.392`, `12.18%`, `82,680`, `KernelSHAP`, `0` images) risks academic rejection | Pending / Contradicted | Re-run benchmark JSON if needed | `scratch/build_paper.py`, `Federated_Smart_Blood_Bank_IEEE_Revised.docx`, `docs/SYSTEM_INTEGRATION.md`, `DATABASE_DESIGN.md`, `EXPERIMENT_RESULTS.md`, `README.md` | Pull **all** numbers programmatically from `metadata.json`, `phase3_benchmarks.json`, `phase3_experiments.json`, and real PNG plots embedded as `inline_shapes`; document synthetic data, unidirectional LSTM, `1.508` FL MAE (`41.67%` WAPE), and prototype status of DP-SGD/SecAgg. |

### High Priority (Core Accuracy, Safety UX & Verification)

| # | Phase | Task | Exact Files / Modules | Notes / Verification |
|---|---|---|---|---|
| **H-01** | P5 | Fix `identify_surplus` missing `component_code` filter & replace hardcoded `calculate_tfi()` formula | `backend/blood_transfers/services.py:221-225,527-551` | Filter `DemandForecastRecord` by `component_code`; unify 5-factor TFI with `S_cold`; verify via unit test. |
| **H-02** | P6 | Fix PRBC-only forecast vs all-component `live_supply` mismatch in `DemandPredictionService` | `backend/analytics/services.py:448-467` | Add `component_type__code=ComponentType.PACKED_RED_BLOOD_CELLS` filter to `live_supply` query. |
| **H-03** | P5 | Fix CSV formula-injection escaping, silent `[:500]` truncation & `"expired"` report filter | `backend/analytics/reports.py:67,203,278-287` | Prefix `=,+,-,@,\t,\r` cells with `'`; filter `"expired"` strictly to `status=EXPIRED`; paginate/cap explicitly & mask `national_id`. |
| **H-04** | P5 | Fix `RequisitionService` bugs (`from_status==to_status`, allocate on `PENDING`, cancel w/ expired reserved unit, `complete` skip `IN_TRANSIT`, `DELETE` orphan) & `BloodRequestsPage` bugs (`Allocate` button visibility, UTC shift, non-atomic create) | `backend/blood_requests/{services,views}.py`, `frontend/src/pages/BloodRequestsPage.jsx` | Save old status before mutating; check expiry in `_release_reserved_units`; block `DELETE`; gate UI Allocate to `APPROVED`/`PARTIALLY_ALLOCATED`; fix local datetime default. |
| **H-05** | P4/P5 | Fix `HealthScreening` `min=45/12` blocking deferred screenings + `InfectiousTestRecordSerializer` missing `unit_barcode` + `CONFIRMED_POSITIVE` option + `UserSerializer.is_superuser` + `AuthContext` field error pass-through | `backend/donors/models.py`, `backend/inventory/serializers.py`, `backend/users/serializers.py`, `frontend/src/pages/ClinicalScreeningPage.jsx`, `AuthContext.jsx` | Allow low Hb/weight to persist with `is_eligible=False`; expose `unit_barcode` and `is_superuser`; preserve DRF field errors. |
| **H-06** | P4 | Remove pre-checked `crossmatch_acknowledged: true`, pre-filled nominal temps, and add clinical disclaimers on Sharing/Tracking/FL/Hospital Dashboard views | `TransferTrackingPage.jsx:101,163-172`, `InterBankSharingPage.jsx`, `FederatedLearningPage.jsx`, `DashboardPage.jsx` | Require explicit clinician checkbox and manual temp entry. |
| **H-07** | P8 | Fix `shap_explainer.py:354` `dengue_epidemic_index=4.5` OOD bug & make `start_flower_grpc_server` save/eval checkpoints | `ml/explainability/shap_explainer.py:354`, `federated/server/server.py:188-233` | Clamp `dengue_epidemic_index` to `[0.0, 1.0]`; add `evaluate_fn` + `save_global_checkpoint()` + best-round checkpointing to FL server. |
| **H-08** | P7 | Clarify / complete FL scope: `run_fl_client` management cmd + per-client local scalers + `FedProx` (if keeping claim) + integrate or transparently label DP-SGD & SecAgg | `federated/*`, `ml/preprocessing/pipeline.py` | Either tune & compose Opacus DP-SGD inside `BloodBankFlowerClient` (targeting usable `R²`, not `0.0064`) or clearly separate as future-work prototype; fix `PRIVACY_HONESTY` dynamic reporting. |
| **H-09** | P9 | Run & verify `e2e_playwright_runner.py` (saving `docs/e2e_playwright_results.json`), expand `j3` (TTI) & `j5` (full transfer), add regression tests for C-01..C-05, raise coverage from `84%` to `≥ 85%` | `tests/`, `frontend/package.json` | Avoid hardcoded `chromium-1234`; add Vitest + RTL smoke tests; cover `donors/views.py` & `notifications/views.py`. |
| **H-10** | P3/P1 | Fix spoofable `X-Forwarded-For[0]`, `CustomUser.email` unique constraint, `UserRoleAudit`/`InventoryAuditLog` immutability, Redis `CACHES` for throttling, account lockout, and `health_check` error leak | `users/{views,models,serializers}.py`, `config/{urls,settings_prod}.py` | Use trusted-proxy IP parsing + validate IP; add `unique=True` after checking live duplicates; override `save()`/`delete()` on audit models; configure `django.core.cache.backends.redis.RedisCache`. |

### Medium & Low Priority (Architecture Polish, Clinical Extensions & Hygiene)

| # | Phase | Task | Exact Files | Category |
|---|---|---|---|---|
| **M-01** | P5 | Add `CrossMatchLog` model, immutable 1:N `InfectiousTestRecord` history & dual-tech verification (NFR-02.2) | `blood_requests/`, `inventory/` | Missing Clinical Feature |
| **M-02** | P5 | Add component separation service/endpoint + auto-DIN / ISBT-128 barcode generator + age/temp deferral/112d eligibility rules | `donations/`, `inventory/`, `donors/` | Missing Clinical Feature |
| **M-03** | P6 | Fix pre-split imputation & contemporaneous proxy features; train native 14/30d heads (or advance exogenous features); add conformal/quantile 95% CIs & drift detector | `ml/preprocessing/pipeline.py`, `ml/models/inference.py` | ML Rigor Enhancement |
| **M-04** | P7 | Add checkpoint hot-reload (mtime/SHA check) & live PG client data loader; re-run `phase3_experiments.json` after `.copy()` fix | `ml/models/inference.py`, `federated/` | FL Integration |
| **M-05** | P4 | Fix `DashboardPage` `actual`/`fedavg_lstm` chart, `FederatedLearningPage` provenance/status/dropout colors, `ShapExplainabilityPage` true cumulative waterfall, silent `.catch()` in 4 pages, `ReportsPage` PDF/filters | `frontend/src/pages/*` | UI Defect / Polish |
| **M-06** | P1 | Fix `inventory/tasks.py` (`generate_daily_audit_summary_task` daily vs cumulative delta, align FR-10.2 thresholds w/ `monitoring.py`, async email/SMS via Celery, `TransferMetric` rollup) + run live Redis/Celery smoke test | `backend/inventory/tasks.py`, `monitoring.py`, `notifications/services.py` | Async Quality |
| **M-07** | P2 | Clean live DB duplicate `BloodComponentType` (`id=60 PRBC`) & leftover users (`bench_admin_*`, `donor_audit`) via reviewed admin plan; resolve or remove stale `backend/db.sqlite3`; register 11 missing models in Django Admin; add DB `CHECK` constraints | Live DB (backup first), `admin.py`, `models.py` | DB Hygiene |
| **M-08** | P9 | Run concurrent 100 rps load test (Locust/k6), fix `scratch/independent_performance_benchmark.py` (`train_features.pt`, typo `PACKED_RED_BLOOL_CELLS`), add `.github/workflows/ci.yml` & `pip-audit`/`bandit` | `scratch/`, `.github/` | QA / CI |
| **M-09** | P4 | Add `React.lazy` code splitting (fix 1.1 MB bundle), WCAG 2.1 AA fixes (`Modal.jsx` ARIA/focus trap, `<label htmlFor>`, contrast, `aria-live`), clean unused `fixtures.js`/`App.css`/assets & 24 `oxlint` warnings, set `<title>` | `frontend/src/*`, `frontend/index.html` | Optional / Polish |
| **L-01** | P10 | Move `build_paper.py` to `scripts/`, delete/clean `scratch/`, commit Phase 5 work + write `PHASE_5_REMEDIATION_REPORT.md`, unify `disposal_method` constants, encrypt PII at rest (`pgcrypto`), add backup/PITR docs | Repo-wide | Hygiene / Prod |

---

## 8. Recommended Next Development Phase & Path to 100%

**Recommended Next Phase:** **Immediate Stabilization & Safety-Bug Remediation Sprint (Targeted Fixes across Phases 3, 4, 5, 6, 8) → followed by Phase 1/10 (Docker Boot Fix, Live E2E & IEEE Paper Reconciliation).**

**Why NOT jump straight to new features (like Opacus tuning or component separation)?**
1. **Highest risk-per-line-of-code:** Fixing `C-01`–`C-05` + `H-01`–`H-07` (~15 targeted surgical edits, zero architectural rewrite!) immediately eliminates the crash on unit discard, hospital 403, reactive-TTI recall gap, transfer handshake bypass, 8 IDORs, `is_active` bypass, PRBC-only stock mismatch, `identify_surplus` bug, CSV injection, and `dengue_epidemic_index=4.5` — closing real safety and defense-demo landmines.
2. **Highest completion ROI:** Closing `C-01`–`C-07` and `H-01`–`H-09` turns dozens of `0.5` Partial items straight into `1.0` Verified Complete, lifting verified completion from **`52.8%`** into the **`~78–83%`** range rapidly before tackling heavier extensions (`CrossMatchLog`, component separation, `run_fl_client` + live PG FL, full DP-SGD/SecAgg, 100 rps load tests).
3. **Protects academic credibility:** `C-07` (reconciling the IEEE `.docx` and embedding real plots generated straight from verified JSONs) ensures you never present stale or contradictory numbers to evaluators or IEEE reviewers.

---

## 9. Final Project Readiness Assessment

| Target Context | Ready? | Assessment |
|---|---|---|
| **Local Academic Code Review / Prototype Walkthrough** | **CONDITIONAL (After `C-01`–`C-05`)** | Core workflows, real ML/FL/SHAP models, and `130/130` tests impress, **but** live demoing Discard (`ReferenceError`) or Hospital → Blood Inventory (`403`) will fail right now. |
| **Containerized Staging Deployment (`docker compose up`)** | **NO** | Fails build (`torch==2.15.0+cpu`), fails PG SSL (`DB_SSLMODE=require`), loops HTTP→HTTPS, breaks Celery healthchecks, skips `migrate`/`collectstatic`. |
| **IEEE Conference / Journal Submission** | **NO (Must Reconcile `C-07`)** | `.docx` contradicts code on LSTM directionality, row count, feature count, FL MAE/WAPE, bandwidth, `KernelSHAP`, `TLS 1.3`, test count, latencies, and contains `0` embedded images. |
| **Live Clinical / Hospital Production (SaMD)** | **NO** | Lacks `CrossMatchLog` / dual-tech verification, recall alerting on issued reactive units, real EHR validation, formal DP-SGD/SecAgg/mTLS, encryption at rest, PITR backups, SaMD/IEC 62304/ISO 14971 compliance. |

---

## 10. Audit Verification Evidence Log

- **Commands Executed (Read-Only / Isolated Test DB Only):**
  - `git status -s`, `git log -n 30 --oneline`, `git diff --stat`, `git diff`
  - `Get-FileHash backend\db.sqlite3 -Algorithm SHA256` → unchanged before & after (`2E1D90E9B93F5F75CBC6006CB256E4DB2F4D731F59D9DE5296B86DCCB8DB419F`)
  - `.\venv\Scripts\python.exe backend/manage.py check` → `System check identified no issues (0 silenced).`
  - `.\venv\Scripts\python.exe backend/manage.py makemigrations --check --dry-run` → `No changes detected` (PostgreSQL)
  - `.\venv\Scripts\python.exe backend/manage.py check --deploy` → `6 warnings` (`W004`, `W008`, `W009`, `W012`, `W016`, `W018`) on dev `settings.py`
  - `.\venv\Scripts\python.exe backend/manage.py check --deploy` (with process-local `config.settings_prod` + dummy env vars) → `System check identified no issues (0 silenced).`
  - `.\venv\Scripts\python.exe backend/manage.py showmigrations` → all 55 migrations applied `[X]` (incl. `users/0003`)
  - `.\venv\Scripts\python.exe backend/manage.py makemigrations --check --dry-run --no-input` (against SQLite) → `FAIL: InconsistentMigrationHistory`
  - `.\venv\Scripts\python.exe backend/manage.py test tests --keepdb --verbosity=1` → **`Ran 130 tests in 508.511s — OK`** (isolated `test_smartbloodbank_db`, exit `0`)
  - `.\venv\Scripts\python.exe -m coverage report --sort=cover` (read-only on existing `.coverage`) → **`TOTAL 4,725 stmts, 740 miss, 84%`**
  - `.\venv\Scripts\python.exe -m pip list` → verified all pinned packages (`gunicorn` absent on Windows; `playwright 1.66.1` installed but absent from `requirements.txt`)
  - `npm --prefix frontend run lint` (`oxlint`) → **`0 errors, 24 warnings`** (51 files, `185ms`)
  - `.\frontend\node_modules\.bin\vite.cmd build frontend --outDir <scratch>` → **`2,637 modules, built in 2.51s`**, `index-DQEH4t3R.js` `1,104.77 kB`; `0` secret/mock matches in both scratch dist and `frontend/dist/`
  - Read-only `db_readonly_probe.py` on live `smartbloodbank_db` → `PostgreSQL 18.6`, `54` tables, verified unchanged before & after full test suite
  - AST enumeration of `tests/*.py` (`130` `test_*` methods across `19` modules), CSV row counts (`126,600` raw / `123,000` processed), `python-docx` inspection of both IEEE `.docx` files
- **Note on Audit Hygiene:** No tracked or untracked project files were modified and no database records were created/updated/deleted. One read-only subagent inadvertently executed `vite build --emptyOutDir false` writing only to gitignored `frontend/dist/` (verified `git status -s` completely unchanged; `0` source files touched). Only the two requested audit reports were created: `docs/COMPLETE_PHASE_WISE_PROJECT_AUDIT.md` and `docs/PROJECT_PROGRESS_DASHBOARD.md`.
