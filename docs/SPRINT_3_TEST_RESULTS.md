# Sprint 3 Verification & Test Results

**Project:** Federated Smart Blood Bank  
**Date:** 2026-12-20  
**Operational DB Status:** PostgreSQL 18.6 (`smartbloodbank_db`) — **ZERO mutations; exact match to pre-Sprint-1 baseline**

---

## 1. End-to-End Verification Matrix

| Suite / Check | Exit Code | Result | Evidence / Notes |
|---|---:|---|---|
| Pre-audit `pg_dump` backup + `pg_restore --list` | `0` | **PASS** | `smartbloodbank_db_backup_sprint3.dump` (`271,715` B, SHA-256 `31a6fa4e9746229cdce1793c87ddc50e68f10f19e309b3f3519b4d11d8d5fe5b`, `509` TOC entries) |
| Django system check (`manage.py check`) | `0` | **PASS** | `System check identified no issues (0 silenced).` |
| Production deploy check (`settings_prod.py` + `CACHE_DEFAULT_TIMEOUT=""`) | `0` | **PASS** | `System check identified no issues (0 silenced).` |
| Migration consistency (`makemigrations --check --dry-run`) | `0` | **PASS** | `No changes detected` (4 Sprint 3 migrations generated, not applied to live DB) |
| Isolated PG migration forward + rollback + re-apply (`task-694`) | `0` | **PASS** | Verified `RECALL` choice, `uniq_customuser_email_ci` duplicate rejection, `PROTECT` `ProtectedError`, rollback to `0003`/`0002`, re-apply, temp DB dropped |
| Backend full test run (`task-759`, 157 tests) | `1` | **154 PASS / 3 ERR** | All **151/151 pre-existing tests PASSED** (`0` regressions from `PROTECT` FKs / `email` constraint / `RECALL`). The 3 errors were identical `ValueError: invalid literal for int() with base 10: ''` at `settings_prod.py:127` when `CACHE_DEFAULT_TIMEOUT=""` |
| `settings_prod.py` fix + targeted re-run (`task-801`, `--append`) | `0` | **`6 / 6 OK`** | `0.049s` after fixing empty-string env fallbacks in `settings_prod.py` lines 38, 52, 107, 109, 127 |
| **Combined Verified Backend Tests** | **`0`** | **`157 / 157 PASS`** | `151` (`task-759`, `1102.821s` with coverage tracing) + `6` (`task-801`, `0.049s`; only `settings_prod.py` modified between runs) |
| **Unfiltered Backend Coverage (incl. `settings_prod.py`)** | **`0`** | **`86.03%`** | `5,091` stmts, `711` missed, `12` files at `100.00%` (including `backend/config/settings_prod.py`: `65/65`, **`100.00%`**); `--fail-under=85` PASSED |
| Frontend Vitest + RTL (`npm --prefix frontend test`) | `0` | **`15 / 15 PASS`** | `4` test files in `7.05s` (added `sprint3Polish.test.jsx`: Modal ARIA/Escape/focus restore + `BloodRequestsPage` orphan auto-cancel) |
| Frontend Lint (`oxlint`) | `0` | **PASS (Warnings)** | `Found 24 warnings and 0 errors.` |
| Frontend Production Build (`vite build`) | `0` | **PASS** | Built in `1.83s`; entry chunk `index-B83XkfYT.js` = **`25.47 kB`** (`7.63 kB` gzip) |
| Playwright Headless Chromium E2E (`tests/e2e_playwright_runner.py`) | `0` | **`12 / 12 PASS`** | `PageErrors: 0`; saved in [e2e_playwright_results.json](e2e_playwright_results.json); Journey 8 verified blank measured temperature inputs (`4.2`, `4.4`, `4.5` °C) |
| IEEE Aligned Word Manuscript (`build_ieee_revised_sprint3.py`) | `0` | **PASS** | `1,327,499` B, `6` embedded 300-DPI PNGs, `7` tables, `15` refs, `0` stale unverified SLA/row claims |
| Live PostgreSQL Preservation Check | `0` | **EXACT MATCH** | `0` differences vs `pg_baseline_before_sprint1.txt` (`TOTAL PUBLIC TABLES: 54`) |
| `backend/db.sqlite3` Integrity Check | `0` | **UNCHANGED** | SHA-256 `2E1D90E9B93F5F75CBC6006CB256E4DB2F4D731F59D9DE5296B86DCCB8DB419F` |

---

## 2. Coverage Highlights & Remaining Lower-Coverage Modules

Unfiltered `backend/` coverage (`--omit="*/migrations/*,*/tests.py,*/admin.py,*/wsgi.py,*/asgi.py,*/manage.py,*/apps.py,*/__init__.py"`):

- **`100.00%` (12 files):** Includes `backend/config/settings_prod.py` (`65/65`).
- **Lowest remaining files (candidates for Sprint 4 unit tests):**
  - `backend/common/pagination.py` (`0.00%`, `5/5` missed)
  - `backend/notifications/services.py` (`69.23%`, `28` missed)
  - `backend/donors/views.py` (`69.38%`, `94` missed)
  - `backend/inventory/views.py` (`70.80%`, `66` missed)
  - `backend/blood_requests/views.py` (`70.88%`, `53` missed)
  - `backend/blood_transfers/views.py` (`71.51%`, `104` missed)

---

## 3. Frontend Polish Verified in Sprint 3 (`task-705`)

- [Modal.jsx](file:///c:/Users/venka/Desktop/smartbloodbank/frontend/src/components/common/Modal.jsx): `role="dialog"`, `aria-modal="true"`, `aria-labelledby`, `aria-label="Close modal"`, Escape dismiss, Tab/Shift+Tab focus trap, focus restoration.
- [TransferTrackingPage.jsx](file:///c:/Users/venka/Desktop/smartbloodbank/frontend/src/pages/TransferTrackingPage.jsx): Removed pre-filled nominal temperatures (`"4.2"`/`"4.4"`); blank inputs require explicit measured entry.
- [StorageManagementPage.jsx](file:///c:/Users/venka/Desktop/smartbloodbank/frontend/src/pages/StorageManagementPage.jsx): Removed pre-filled `"4.0"` °C default.
- [BloodRequestsPage.jsx](file:///c:/Users/venka/Desktop/smartbloodbank/frontend/src/pages/BloodRequestsPage.jsx): Fixed UTC shift in `defaultRequiredBy()` (local wall-clock formatting) and added compensating `cancelRequisition()` rollback if initial `addItem()` fails.
- [ClinicalScreeningPage.jsx](file:///c:/Users/venka/Desktop/smartbloodbank/frontend/src/pages/ClinicalScreeningPage.jsx): Replaced raw UUID fallbacks with short labels, added `aria-label`s, threshold placeholders, and helper guidance (`weight >= 45 kg`, `Hb >= 12.0 g/dL`; backend validation unchanged).
- [DashboardPage.jsx](file:///c:/Users/venka/Desktop/smartbloodbank/frontend/src/pages/DashboardPage.jsx): Replaced dead `actual` (`null` on future dates) and mislabeled `lstm` series with `fedavg_lstm` (`FedAvg LSTM`) and `xgboost` (`XGBoost`).
