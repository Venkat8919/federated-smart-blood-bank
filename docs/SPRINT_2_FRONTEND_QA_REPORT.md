# Sprint 2 Frontend Functional QA & Automated Testing Report

**Project:** Federated Smart Blood Bank  
**Date:** 2026-12-19  
**Browser Tested:** Headless Chromium (`%LOCALAPPDATA%\ms-playwright\chromium-1234\chrome-win64\chrome.exe`) via Playwright `1.66.1`  
**Backend / DB Mode:** Threaded Django WSGI + isolated temporary PostgreSQL database (`test_fsbb_e2e_1797705742`, torn down cleanly after run; live `smartbloodbank_db` never touched)  
**Machine-Readable Results:** [e2e_playwright_results.json](e2e_playwright_results.json)

---

## 1. Executive Summary

- **Playwright Live-Browser E2E:** **`12 / 12 PASS`**, **`0` console/page errors** across all 4 primary roles (`SYSTEM_ADMIN`, `BANK_STAFF`, `HOSPITAL_STAFF`, `DONOR`).
- **Vitest + React Testing Library:** **`3` test files, `13 / 13` tests passing** (`7.12s`).
- **Lint (`oxlint`):** **`0 errors`, `24 warnings`** across `55` files (`66ms`).
- **Bundle Optimization & Build:** Entry JS bundle dropped from **`1,108.78 kB`** (`296.37 kB` gzip) to **`25.47 kB`** (`7.62 kB` gzip) via route-level `React.lazy()` code splitting and vendor chunk separation (`vite build` in `946ms`, `0` chunk-size warnings, `0` secret-pattern matches).

---

## 2. Real Bugs Found & Fixed During Live Browser QA

Running real browser journeys and auditing page logic uncovered **4 real bugs** that static linting and Vite bundling had missed:

1. **P0 — Donors could not book self-service appointments (`backend/donors/serializers.py` & `backend/donors/views.py`):**
   - *Symptom (Playwright `j4`):* Clicking `Submit Appointment Request` on `/donor-portal` displayed `donor: This field is required.` (`400 Bad Request`).
   - *Root Cause:* `DonationAppointmentSerializer` required `donor` in request payloads, even though `DonorPortalPage.jsx` omits `donor` and `DonationAppointmentViewSet.perform_create()` resolves it server-side from `request.user`.
   - *Fix:* Set `extra_kwargs = {"donor": {"required": False, "allow_null": True}}` in `DonationAppointmentSerializer`, while explicitly rejecting missing `donor` inside `perform_create()` for `BANK_STAFF` and `SYSTEM_ADMIN` callers. Verified in Playwright `j4` and `tests/test_sprint2_coverage_branches.py`.

2. **High — Premature `Package Units` & `Dispatch Shipment` buttons (`frontend/src/pages/TransferTrackingPage.jsx`):**
   - *Symptom:* UI exposed `Package Units` on `SUPPLIER_APPROVED` (before requester confirmation) and `Dispatch Shipment` on `REQUESTER_CONFIRMED` (before packaging), conflicting with Sprint 1's strict backend state machine.
   - *Fix:* Restricted `Package Units` strictly to `trf.status === "REQUESTER_CONFIRMED"` and `Dispatch Shipment` strictly to `trf.status === "PACKAGED"`. Verified in both Vitest (`clinicalPages.test.jsx`) and Playwright (`j8`).

3. **Medium — Silent `.catch()` on bank locations (`frontend/src/pages/StorageManagementPage.jsx`):**
   - *Symptom:* `getBankLocations().catch(() => [])` silently suppressed API errors.
   - *Fix:* Replaced with explicit `try/catch` displaying error text in `ErrorAlert` while still rendering loaded banks and storage units.

4. **Accessibility — Missing `role="alert"` on error banners (`frontend/src/components/common/ErrorAlert.jsx`):**
   - *Symptom:* Error banners lacked ARIA alert semantics for assistive technologies and semantic selectors.
   - *Fix:* Added `role="alert"` to the `ErrorAlert` container. Verified in Playwright `j1` and `j12`.

5. **Minor — Default HTML document title (`frontend/index.html`):**
   - Updated `<title>frontend</title>` → `<title>Federated Smart Blood Bank</title>`.

6. **Test Harness Bug Fixed (`tests/e2e_playwright_runner.py`):**
   - The pre-existing Playwright runner called `spa_server.server_port` on `socketserver.ThreadingTCPServer` (which only exposes `.server_address[1]`), raising `AttributeError` before `serve_forever()` started and deadlocking inside `finally: spa_server.shutdown()`. Also used a static `test_fsbb_e2e_db` name that blocked restarts when stale. Fixed both (plus `Connection: close` proxy hygiene and scoped card/dropdown selectors).

---

## 3. Playwright E2E Results (All 12 Journeys)

| # | Journey | Status | Duration | Verified Behavior |
|---|---|---|---:|---|
| 1 | Invalid Credentials Handling | **PASS** | `2.04s` | Wrong password rejected loudly via `role="alert"` banner; stayed on `/login` |
| 2 | Login & Logout Flow | **PASS** | `2.63s` | Logged in to `/` and signed out via Topbar, clearing JWT tokens |
| 3 | Token Expiration Auto-Logout | **PASS** | `1.23s` | Expired `access_token` with no `refresh_token` cleared storage and redirected to `/login` |
| 4 | Donor Portal Registration & Appointments | **PASS** | `5.67s` | Self-registered `DONOR`, activated profile, booked appointment (`REQUESTED`), and cancelled (`CANCELLED`) |
| 5 | Role-Based Navigation & 403 Guard | **PASS** | `5.31s` | Verified Sidebar visibility for `DONOR`, `HOSPITAL_STAFF`, `BANK_STAFF` and `403 Forbidden` on `/admin` as `DONOR` |
| 6 | Blood Inventory (Staff Discard + Hospital Aggregate) | **PASS** | `6.74s` | `BANK_STAFF` cataloged `E2E-QUAR-99` & discarded `E2E-DISCARD-A3` (`loadInventory()` reload); `HOSPITAL_STAFF` saw read-only aggregate table with no `403` and no `Catalog New Unit` |
| 7 | Blood Requests Lifecycle & Status Allowlist | **PASS** | `11.72s` | `REQ-E2E-001` completed create → approve → allocate → dispatch → confirm delivery; `REQ-E2E-REJ` hid `Allocate Unit` |
| 8 | Blood Transfers Handshake & TTI Safety Ack | **PASS** | `21.17s` | Full handshake for `TRF-20261219184230-B89BFC`; verified crossmatch box starts unchecked with disabled button, `Package Units` hidden pre-confirmation, `Dispatch Shipment` hidden pre-packaging, telemetry logged in transit, delivered & verified |
| 9 | Storage Temperature Excursion & Alert | **PASS** | `5.60s` | Logged `12.5°C` excursion on `/storage` and confirmed `Cold-Chain Excursion: E2E Cooler A1` alert appeared on `/notifications` |
| 10 | Admin Management & Facility Contract | **PASS** | `5.41s` | `SYSTEM_ADMIN` loaded `/admin`, saved facility association (`blood_bank_id`/`hospital_id`), opened Role Audit Trail |
| 11 | Operational Reports & CSV Export | **PASS** | `1.62s` | Previewed Blood Inventory Report and downloaded `smartbloodbank_inventory.csv` |
| 12 | API Failure Handling (Simulated 500) | **PASS** | `5.21s` | Intercepted `500` on `/api/v1/hospitals/` and `/api/v1/donors/my-eligibility/`; both rendered error banners and Donor Portal showed `"Unavailable"` (not false `"Deferred"`) |

**Console / Uncaught Page Errors:** `0`.

---

## 4. Vitest + React Testing Library Suite (`frontend/src/test/`)

All 3 files (`13/13` tests) passed in `7.12s` via `npm --prefix frontend test`:

- **`apiClient.test.js` (3 tests):** `extractApiError` across DRF `error`, `detail`, `non_field_errors`, field dict maps, plain strings, network errors, and fallbacks; `unwrapList` normalization; `apiRequest` enriched error propagation with `.status` and `.response`.
- **`authAndRouting.test.jsx` (4 tests):** `AuthContext` login token storage, logout/expiration event handling (`auth:logout`), invalid boot token clearing & login error propagation; `ProtectedRoute` unauthenticated redirect to `/login` and `403 Forbidden` role guard; `Sidebar` link enforcement across `DONOR`, `HOSPITAL_STAFF`, `BANK_STAFF`, and `BANK_ADMIN`.
- **`clinicalPages.test.jsx` (6 tests):**
  - `BloodInventoryPage` uses `getAggregates()` (never `getInventoryUnits()`) for `HOSPITAL_STAFF` and hides mutating controls.
  - `BloodInventoryPage` discard calls `discardUnit()` and cleanly reloads via `loadInventory()`.
  - `BloodRequestsPage` hides `Allocate Unit` on `REJECTED`, `DISPATCHED`, `IN_TRANSIT`, `CANCELLED`, and `COMPLETED`.
  - `TransferTrackingPage` keeps crossmatch safety checkbox unchecked and submit disabled until checked.
  - `TransferTrackingPage` hides `Package Units` on `SUPPLIER_APPROVED` and `Dispatch Shipment` on `REQUESTER_CONFIRMED`.
  - `DonorPortalPage` surfaces partial API failures loudly and displays `"Unavailable"` instead of false `"Deferred"`.

---

## 5. Bundle Size & Code-Splitting Comparison

| Artifact | Before Sprint 2 | After Sprint 2 | Change |
|---|---:|---:|---:|
| Main entry JS chunk | `1,108.78 kB` (`296.37 kB` gzip) | **`25.47 kB`** (`7.62 kB` gzip) | **-97.7%** entry size |
| `vendor-react` | bundled inside entry | `246.56 kB` (`78.65 kB` gzip) | cacheable vendor chunk |
| `vendor-charts` (`recharts`/`d3`) | bundled inside entry | `478.01 kB` (`133.48 kB` gzip) | lazy-loaded only on chart routes |
| `vendor-http` (`axios`) | bundled inside entry | `57.39 kB` (`21.30 kB` gzip) | cacheable vendor chunk |
| `vendor-icons` (`lucide-react`) | bundled inside entry | `19.00 kB` (`6.87 kB` gzip) | cacheable vendor chunk |
| Per-page route chunks (23 pages) | bundled inside entry | `3.22 kB` – `27.21 kB` each | loaded on demand via `React.lazy()` |
| Vite >500 kB chunk warning | Present | **Eliminated (`0` warnings)** | — |

---

## 6. Remaining UI / Frontend Gaps (Out of Sprint 2 Scope)
- Pre-filled nominal temperatures (`4.2°C` / `4.4°C` / component default) in `TransferTrackingPage.jsx` modals.
- `BloodRequestsPage.jsx` UTC `datetime-local` offset and non-atomic multi-step requisition/item creation.
- `ClinicalScreeningPage.jsx` `min=45/12` HTML input constraints & raw UUID display, `DashboardPage.jsx` chart nuances, `FederatedLearningPage.jsx` status colors, `ShapExplainabilityPage.jsx` waterfall polish, full WCAG AA audit.
- Automated Playwright execution inside CI (currently `ci.yml` runs `oxlint`, `vitest`, and `vite build`; Playwright runs via `tests/e2e_playwright_runner.py`).
