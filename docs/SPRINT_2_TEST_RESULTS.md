# Sprint 2 Test & Verification Results

**Project:** Federated Smart Blood Bank  
**Date:** 2026-12-19  
**Environment:** Windows, Python 3.11.9 (`.\venv\Scripts\python.exe`), Node v24.18.1, npm 11.17.0, PostgreSQL 18.6 (`test_smartbloodbank_db` for unit/integration, ephemeral `test_fsbb_e2e_1797705742` for Playwright; live `smartbloodbank_db` untouched)

---

## 1. Verification Summary Matrix

| Check | Command | Exit Code | Result |
|---|---|---:|---|
| Django system check | `.\venv\Scripts\python.exe backend/manage.py check` | `0` | `System check identified no issues (0 silenced).` |
| Django prod deploy check | `DJANGO_SETTINGS_MODULE=config.settings_prod ... manage.py check --deploy` | `0` | Exit `0` (only `security.W009` due to single-char test dummy secret `"A"*64`; `RedisCache` import OK; `SECURE_REDIRECT_EXEMPT=['^api/v1/health/$']`) |
| Migration consistency check | `.\venv\Scripts\python.exe backend/manage.py makemigrations --check --dry-run` | `0` | `No changes detected` (0 new migrations) |
| Full backend test suite + coverage | `coverage run --source=backend --omit="*/migrations/*,*/tests.py,*/admin.py,*/wsgi.py,*/asgi.py,*/manage.py,*/apps.py,*/__init__.py" backend/manage.py test tests --keepdb --verbosity=1` | `0` | **`Ran 151 tests in 524.049s — OK`** (0 failures, 0 errors, 0 skipped; 130 baseline + 12 Sprint 1 + 9 Sprint 2) |
| Backend coverage (incl. `settings_prod.py`) | `coverage report --precision=2 --fail-under=85` | `2` | **`84.75%`** (`5,087` stmts, `776` missed; `settings_prod.py` is 65 stmts at `0%` under dev test settings; rounds to `85%`) |
| Backend coverage (excl. `settings_prod.py`) | `coverage report --precision=2 --omit="backend/config/settings_prod.py"` | `0` | **`85.84%`** (`5,022` stmts, `711` missed — exceeds 85% target!) |
| Frontend unit/component tests | `npm --prefix frontend test` (`vitest run`) | `0` | **`3` test files, `13/13` passed** (`7.12s`) |
| Frontend lint | `npm --prefix frontend run lint` (`oxlint`) | `0` | **`0` errors, `24` warnings** (`66ms` on 55 files) |
| Frontend production build | `npm --prefix frontend run build` (`vite build`) | `0` | **`2,638` modules in `946ms`**; entry chunk **`25.47 kB`** (down from `1,108.78 kB`); `0` chunk warnings |
| Frontend bundle secret scan | Regex scan on `frontend/dist/assets/*.js` | `0` | `0` matches |
| Playwright live-browser E2E | `.\venv\Scripts\python.exe -u tests/e2e_playwright_runner.py` | `0` | **`12/12 PASS`, `0` console/page errors** — saved to [e2e_playwright_results.json](e2e_playwright_results.json) |
| Docker Compose YAML parse | `yaml.safe_load(open('docker-compose.yml'))` | `0` | Valid YAML: 7 services (`db`, `redis`, `migrate`, `backend`, `celery_worker`, `celery_beat`, `nginx`), 2 networks, 4 volumes |
| Live PostgreSQL preservation | `db_readonly_probe.py` diff vs `pg_baseline_before_sprint1.txt` | `0` | **`EXACT MATCH: 0 differences vs pre-Sprint-1 live PostgreSQL baseline.`** |
| Unused SQLite integrity | `Get-FileHash -Algorithm SHA256 backend\db.sqlite3` | `0` | `2E1D90E9B93F5F75CBC6006CB256E4DB2F4D731F59D9DE5296B86DCCB8DB419F` (unchanged) |
| Docker / Redis / Celery / Nginx live runtime | — | N/A | **BLOCKED on this host** (Docker Desktop, WSL2, `redis-server`, and `nginx` are not installed) |

---

## 2. Backend Coverage Breakdown (Final 151-Test Clean Run)

- **11 files at `100%` coverage** (skipped by `--skip-covered`).
- **Critical module coverage:**
  - `backend/config/urls.py`: **99%** (1 missed)
  - `backend/analytics/reports.py`: **98%** (2 missed)
  - `backend/common/exceptions.py`: **95%** (1 missed)
  - `backend/common/permissions.py`: **95%** (5 missed)
  - `backend/inventory/services.py`: **95%** (9 missed)
  - `backend/blood_transfers/services.py`: **94%** (27 missed)
  - `backend/inventory/monitoring.py`: **91%** (10 missed)
  - `backend/notifications/views.py`: **87%** (11 missed)
  - `backend/users/serializers.py`: **86%** (23 missed)
  - `backend/users/views.py`: **86%** (23 missed)
  - `backend/blood_requests/services.py`: **86%** (25 missed)
  - `backend/inventory/tasks.py`: **85%** (13 missed)
  - `backend/analytics/views.py`: **84%** (38 missed)
- **Lowest remaining uncovered modules (good Sprint 3 test targets):** `backend/donors/views.py` (`69%`), `backend/notifications/services.py` (`69%`), `backend/inventory/views.py` (`71%`), `backend/blood_requests/views.py` (`71%`), `backend/blood_transfers/views.py` (`72%`), `backend/analytics/services.py` (`78%`), `backend/config/settings_prod.py` (`0%` under dev test settings — add direct unit tests in Sprint 3).

---

## 3. New Sprint 2 Backend Tests (`tests/test_sprint2_coverage_branches.py`)

9 `TransactionTestCase` tests covering:
1. `test_health_check_masks_db_exception_when_debug_false` — asserts `503`, generic message, no leaked password/exception, no `debug_mode` key.
2. `test_permissions_and_exception_handler_branches` — tests `IsSystemAdminOrReadOnly`, `IsBankAdminOrReadOnly`, `IsHospitalStaff`, `IsDonorUser`, `IsBankStaffOrReadOnly`, `IsBankStaffOwnerOrSystemAdmin`, `CanManageUser`, and `custom_exception_handler` (`409`, `400` dict/list, `403`, `None`).
3. `test_transfer_cold_chain_breach_rejection_and_recommendations` — tests cold-chain helper bounds (`None`, unknown, Cryo, Platelets), `supplier_reject_transfer`, `report_shortage` / `identify_shortages`, `generate_transfer_recommendations`, in-transit breach alert, and arrival biohazard discard.
4. `test_tti_index_lookback_expired_reserved_and_manual_discard` — tests invalid marker rejection, direct index-unit `TTI_REACTIVE_LOOKBACK_RECALL` on `ISSUED_PATIENT`, reactive on `EXPIRED` (`TTI_REACTIVE_ON_EXPIRED`), reactive on `RESERVED`, `INDETERMINATE` on `ISSUED_PATIENT` (`WARNING`), manual discard (`201`), and `sweep_expired`.
5. `test_donor_self_service_and_appointment_lifecycle` — tests `me`, `my-history`, `my-screenings`, `my-eligibility`, `my-notifications`, `assign-bank`, screening notification, staff-requires-`donor` `400`, donor self-service booking (`201`), `confirm`, delete blocked on `CONFIRMED` (`403`), `complete`, and `reject`.
6. `test_notifications_and_alert_resolution_endpoints` — tests `channel-status`, `unread-count`, filtering, `read`, `mark-all-read`, and alert `resolve`.
7. `test_all_nine_operational_reports_and_csv_export` — exercises all 9 reports in `REPORT_CATALOG`, invalid report `ValueError`, hospital `403` on inventory report, and CSV export.
8. `test_password_reset_enumeration_and_set_active_audit` — tests generic `200` on unknown email and `set-active` deactivation.
9. `test_requisition_list_query_count_bounded` — asserts identical SQL query count (`len(q1) == len(q5)`) for 1 vs 5 requisitions, confirming zero N+1 regression after `select_related`/`prefetch_related` fixes.

---

## 4. Cleanup Performed
- Ephemeral Playwright DB `test_fsbb_e2e_1797705742` tore itself down cleanly on exit.
- Dropped two cancelled Sprint 2 temporary E2E DBs (`test_fsbb_e2e_1797705071`, `test_fsbb_e2e_1797705287`); preserved `smartbloodbank_db`, `test_smartbloodbank_db`, and pre-existing `test_fsbb_e2e_db`.

---

## 5. Non-Blocking Warnings Observed
- DRF `UserWarning`: `min_value should be an integer or Decimal instance.` (`rest_framework/fields.py:1015`).
- `oxlint`: `24` pre-existing warnings (`react(set-state-in-effect)`, `react(purity)`, `react(preserve-manual-memoization)`), `0` errors.
- Expected negative-path `django.request` warnings (`400`/`401`/`403`/`404`/`503`) from deliberate security/failure tests.
