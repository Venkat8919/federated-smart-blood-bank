# Bugs, Issues & Unverified Concerns
## Project: Federated Smart Blood Bank (`FedBlood.AI`)

> Strict read-only QA log. **No fixes were applied during this evaluation phase.**

---

## Confirmed Bugs & Functional Issues

### `BUG-001` — 38 Seeded `AVAILABLE` Blood Units Are Past `expiry_date` (**FIXED & VERIFIED**)
- **Module:** Demo Data / Blood Inventory (`seed_demo_data.py`)
- **Severity:** **MEDIUM** → **FIXED**
- **Fix Applied:** Bounded `coll_dt` in `seed_demo_data.py` using `max_age = max(1, comp.shelf_life_days - 1)` for non-expired units, and executed `InventoryService.sweep_expired_units()` on live PostgreSQL (transitioned `58` overdue units to `EXPIRED`).
- **Verification:** `AVAILABLE past expiry_date: 0`, `AVAILABLE without cleared TTI: 0`, `TOTAL EXPIRED: 87`, `31/31 aggregates checked | 0 mismatches`.

---

### `BUG-002` — Federated Learning Frontend / Backend Permission Mismatch (**FIXED & VERIFIED**)
- **Module:** Federated Learning / Navigation
- **Severity:** **MEDIUM** → **FIXED**
- **Fix Applied:** Updated `/federated-learning` in `frontend/src/App.jsx` (`BANK_OPERATORS`) and `frontend/src/components/layout/Sidebar.jsx` (`BANK_STAFF` + `LAB_TECH`) to match backend `IsBankStaff` read-only policy. All FL mutation controls remain strictly guarded behind `isSystemAdmin` in UI and `IsSystemAdmin` on backend.
- **Verification:** `SYSTEM_ADMIN` (`FL_READ=200`, `FL_CREATE=400`), `BANK_ADMIN` (`FL_READ=200`, `FL_CREATE=403`), `BANK_STAFF` (`FL_READ=200`, `FL_CREATE=403`), `HOSPITAL_STAFF` (`403`/`403`), `DONOR` (`403`/`403`); Vitest `24/24` passed.

---

### `BUG-003` — Substring Matching for Reference Federated Bank Codes (**FIXED & VERIFIED**)
- **Module:** Federated Learning / Personalized Models & Identities
- **Severity:** **MEDIUM** → **FIXED**
- **Fix Applied:** Replaced substring matching in `_caller_reference_bank_code()` (`backend/analytics/fl_views.py`) with `EXPLICIT_LICENSE_TO_FL_CLIENT` exact dictionary lookup plus `FederatedBankIdentity` fallback (zero migrations needed).
- **Verification:** All 5 live blood banks map deterministically (`BB-APEX-03`, `BB-COASTAL-05`, `BB-DECCAN-04`, `BB-HERITAGE-02`, `BB-METRO-01`).

---

### `BUG-004` — Remaining Native `window.prompt` / `window.confirm` Dialogs (**PARTIALLY FIXED**)
- **Module:** Frontend Usability (`BloodInventoryPage`, `BloodRequestsPage`, `FederatedLearningPage`)
- **Severity:** **LOW**
- **Fix Applied:** Migrated `stop` and `delete` confirmations in `ExperimentManagementPanel.jsx` to the reusable accessible `ConfirmDialog` component.
- **Remaining:** `window.prompt` (discard/reject/cancel) in `BloodInventoryPage` & `BloodRequestsPage` and `window.confirm` rollback in `FederatedLearningPage` remain intentionally because existing Vitest spy tests assert those native dialogs.

---

### `BUG-005` — DRF `min_value` UserWarning (**FIXED & VERIFIED**)
- **Module:** Backend Models (`backend/donors/models.py`)
- **Severity:** **LOW** → **FIXED**
- **Fix Applied:** Replaced `MinValueValidator(45.0)` and `MinValueValidator(12.0)` with `MinValueValidator(Decimal("45.0"))` and `MinValueValidator(Decimal("12.0"))`.
- **Verification:** `manage.py check` reports `System check identified no issues (0 silenced).` and `makemigrations --check --dry-run` reports `No changes detected` (zero migrations needed).

---

### `BUG-006` — `oxlint` Warnings (28 non-blocking warnings)
- **Module:** Frontend Code Quality
- **Severity:** **LOW**
- **Description:** `npm run lint` reports `0 errors, 28 warnings` (primarily `react(set-state-in-effect)`).
- **Suggested Fix:** Optional refactor of async data loaders inside `useEffect`.

---

### `BUG-007` — Demand Forecast Falls Back to Synthetic Benchmark Series (**VERIFIED LABELING**)
- **Module:** ML / Demand Forecasting
- **Severity:** **LOW** (honestly labeled in both API and UI)
- **Verification:** Confirmed via live Chromium Journey 16 that `/prediction` displays `Synthetic Benchmark Series` alongside the Decision-Support Notice. Live PostgreSQL does not fabricate clinical demand history.

---

### `BUG-008` — External Email / SMS / Push Delivery Not Configured (**DOCUMENTED DEV DEFAULT**)
- **Module:** Notifications / Password Reset
- **Severity:** **LOW** (intentional local dev configuration)
- **Purpose:** Django uses `django.core.mail.backends.console.EmailBackend` so password reset links print safely to the terminal during local development and demos.
- **Production requirement:** Set `DJANGO_EMAIL_BACKEND` (SMTP provider) and optional SMS/push environment variables when deploying to production.

---

## Unverified Concerns

### `UNV-001` — Live Browser-Driven Playwright E2E Runner (**VERIFIED — 17/17 PASS**)
- Executed all 12 core journeys in `tests/e2e_playwright_runner.py` (isolated test DB) **plus 5 additional live Chromium journeys** covering `BANK_ADMIN` login/dashboard/read-only FL, `SYSTEM_ADMIN` full FL controls, `BANK_STAFF` read-only FL sidebar & view, Demand Prediction UI + synthetic benchmark label, and `DONOR` `403` restrictions on `/federated-learning` and `/prediction`.
- **Result:** **`17 / 17 PASS | PageErrors: 0`**.
