# Sprint 1 Critical Bug Remediation Report

**Project:** Federated Smart Blood Bank  
**Baseline Audit:** [COMPLETE_PHASE_WISE_PROJECT_AUDIT.md](COMPLETE_PHASE_WISE_PROJECT_AUDIT.md) | [PROJECT_PROGRESS_DASHBOARD.md](PROJECT_PROGRESS_DASHBOARD.md)  
**Date:** 2026-12-19  
**Scope:** Sprint 1 Groups A–E critical fixes only (zero schema migrations, zero Docker remediation, zero major ML rewrites, zero IEEE manuscript edits, zero writes to live PostgreSQL `smartbloodbank_db`).

---

## 1. Executive Summary

All 24 targeted Sprint 1 code items across frontend UI/error handling, blood transfer state-machine security, clinical TTI safety and lookback recalls, backend IDOR/tenant-scoping/CSV/IP hardening, and ML/XAI domain/component alignment have been remediated with **zero new database migrations** (`makemigrations --check --dry-run` → `No changes detected`).

A new 12-test regression suite ([tests/test_sprint1_critical_remediation.py](../tests/test_sprint1_critical_remediation.py)) was added and executed as part of the full backend test suite:

- **Django checks:** `0` issues (`0 silenced`)
- **Migration check:** `No changes detected`
- **Backend test suite:** `142/142 OK` (`796.963s`, 0 failures, 0 errors, 0 skipped; 130 pre-existing + 12 new Sprint 1 regression tests)
- **Frontend lint (`oxlint`):** `0 errors`, `24 warnings` (unchanged from baseline; 0 new warnings)
- **Frontend production build (`vite build`):** succeeded in `2.56s` (`2637 modules transformed`, built into scratch directory with 0 secret-pattern matches)
- **Live PostgreSQL & unused SQLite integrity:** exact match (`0` diffs against pre-Sprint-1 snapshot; `backend/db.sqlite3` SHA-256 unchanged)

> **Verification caveat:** Backend, transfer, clinical safety, security, CSV, ML/XAI, and `admin.js` contract fixes are verified end-to-end by automated tests. React UI fixes in Group A are verified by static lint (`oxlint`) and production bundling (`vite build`), **not** by interactive browser/Playwright E2E runs against the updated pages. Those are explicitly tracked under **Fixed but not fully verified** below.

---

## 2. Changed Files Summary

| File | Sprint 1 Group | Summary (`git diff --stat` vs HEAD) |
|---|---|---|
| `frontend/src/pages/BloodInventoryPage.jsx` | A (Frontend) | Fixed undefined `loadData()` → `loadInventory()`; added read-only aggregate view for `HOSPITAL_STAFF`/`HOSPITAL_USER` via `getAggregates()` (`/api/v1/blood-inventory/`) so `/inventory` no longer hits `403` on `/api/v1/inventory/`; hid status filter for non-mutating hospital view (`+107` / `-` lines combined: 107 changed) |
| `frontend/src/pages/DonorPortalPage.jsx` | A (Frontend) | Replaced 7 silent `.catch()` handlers with `Promise.allSettled()`, surfacing per-section failure messages in `ErrorAlert`; changed `eligibility == null` badge from false `"Deferred"` to `"Unavailable"` (`AlertTriangle`, warning variant) |
| `frontend/src/pages/AdminManagementPage.jsx` | A (Frontend) | Replaced silent `.catch(() => [])` on `getHospitals()` and `getUserRoleAudits()` with `Promise.allSettled()`, reporting load failures in `ErrorAlert` |
| `frontend/src/api/admin.js` | A (Frontend) | *Pre-existing uncommitted fix retained & verified:* sends `{ blood_bank_id, hospital_id }` payload contract to `/associate-facility/` (covered by `tests/test_phase5_hardening_tasks.py::test_user_role_audit_ip_data_minimization_and_facility_contract`) |
| `frontend/src/pages/TransferTrackingPage.jsx` | A (Frontend) | Removed pre-checked `crossmatch_acknowledged: true` in initial state and `openModal("APPROVE")`; disabled submit button until explicitly checked |
| `frontend/src/pages/BloodRequestsPage.jsx` | A (Frontend) | Restricted `Allocate Unit` button to allowlist `["PENDING", "APPROVED", "PARTIALLY_ALLOCATED", "ALLOCATED"]`, removing invalid actions on `REJECTED`, `DISPATCHED`, `IN_TRANSIT`, `CANCELLED`, and `COMPLETED` requisitions |
| `backend/blood_transfers/services.py` | B & E | Strict `REQUESTER_CONFIRMED → PACKAGED → IN_TRANSIT` enforcement; `BloodUnit` transitions to `IN_TRANSIT` with audit log on dispatch; finite & `IN_TRANSIT`-only telemetry validation; `target_storage_unit` always assigned (clearing old bank FK when `None`); `cancel_transfer()` expires overdue reserved units; TTI-safe filter (`tti_test__isnull=True \| tti_test__overall_safe=True`) in surplus/recommendation/reservation; `component_code` & `COMPONENT_FORECAST_ALIASES` mapping (`PRBC`/`FFP`/`PLATELETS`/`CRYO`) |
| `backend/blood_transfers/views.py` | B & D | Strict `_parse_bool()` for `crossmatch_acknowledged` (default `False` if omitted; rejects `"false"`/`"maybe"` with `400`); finite check in `_parse_float()`; `BloodBankLocationViewSet` restricted to `IsBankStaff` for reads and blocks non-sysadmin bank reassignment |
| `backend/inventory/services.py` | C | Full reactive/indeterminate TTI handling without migrating enums (reuses `NotificationCategory.ADMIN`): preserves `ISSUED_PATIENT`/`TRANSFERRED`/`EXPIRED`, emits `CRITICAL` lookback/recall `SystemAlert` + `InventoryAuditLog` + bank/hospital/counterpart-bank notifications for index and sibling units, auto-discards non-terminal siblings, permanently defers donor, quarantines `INDETERMINATE`/`PENDING` units, blocks downgrading prior reactive records |
| `backend/blood_requests/services.py` | C | `allocate_unit_to_item()` rejects any unit with an existing `InfectiousTestRecord` where `overall_safe=False` |
| `backend/users/serializers.py` | D | Added `is_superuser` (read-only) to `UserSerializer.Meta.fields`; made `is_active` and `is_superuser` read-only |
| `backend/users/views.py` | D | Added `_get_trusted_client_ip()` (ignores `X-Forwarded-For` unless `TRUST_X_FORWARDED_FOR=true`, takes rightmost hop, validates via `ipaddress.ip_address()`); blocked direct `UserViewSet` `POST`/`DELETE` (`403`); wired `_get_trusted_client_ip()` into `assign_role` *(also contains pre-existing uncommitted Phase 5 `assigned_from_ip` wiring)* |
| `backend/donors/serializers.py` | D | Added `screened_by` to `HealthScreeningSerializer.read_only_fields` and `user` to `DonorSerializer.read_only_fields` |
| `backend/donors/views.py` | D | Tenant-scoped `DonorViewSet.perform_update`, `HealthScreeningViewSet.perform_create`/`perform_update`, and `DonationAppointmentViewSet.perform_create`/`perform_update`/`perform_destroy` |
| `backend/donations/views.py` | D | Validated `camp.blood_bank_id == target_bank.id`; blocked tampering immutable `DonationRecord` fields and non-sysadmin deletes |
| `backend/inventory/views.py` | D | `BloodUnitViewSet.perform_update` enforces same-bank `storage_unit` and blocks changing `donation_record`, `blood_group`, or `component_type` |
| `backend/hospitals/views.py` | D | Blocked non-sysadmin `BloodBankViewSet.perform_destroy`; added `not temp_c.is_finite()` guard in `StorageUnitViewSet.log_temperature` (`url_path="log-temperature"`) |
| `backend/blood_requests/views.py` | D | Blocked updates to `COMPLETED`/`CANCELLED`/`REJECTED` requisitions; blocked deleting allocated or non-sysadmin requisitions/items and lowering `units_requested < units_allocated` |
| `backend/notifications/views.py` | D | Blocked cross-bank `SystemAlert` reassignment and non-sysadmin deletion |
| `backend/analytics/views.py` | D | Scoped `SHAPExplanationLogViewSet` queryset to caller's bank for non-sysadmins; `IndividualExplainabilityView` returns `403` on cross-bank UUID |
| `backend/analytics/reports.py` | D | Added `sanitize_csv_cell()` (CWE-1236 formula injection neutralization for `=`, `+`, `-`, `@`, `\t`, `\r` while preserving numeric literals) applied in `render_csv_response()`; fixed `"expired"` report filter to exclude `ISSUED_PATIENT`, `TRANSFERRED`, and `DISCARDED_BIOHAZARD` |
| `backend/analytics/services.py` | E | Filtered `DemandPredictionService.get_predictions()` `live_supply` by `component_type__code__in=(ComponentType.PACKED_RED_BLOOD_CELLS, "PRBC")` |
| `ml/explainability/shap_explainer.py` | E | Clamped `dengue_epidemic_index` from out-of-distribution `4.5` to `min(1.0, max(..., 0.90))` within `[0.0, 1.0]` training domain |
| `tests/test_audit_concurrency_inventory.py` | B (test update) | Updated legacy dispatch test to execute mandatory `TransferService.package_transfer()` before `dispatch_transfer()` |
| `tests/test_sprint1_critical_remediation.py` | B–E (new tests) | New 12-test PostgreSQL `TransactionTestCase` regression suite covering every Sprint 1 backend, clinical safety, transfer, security, CSV, and ML/XAI fix |

*Note on git working tree:* Pre-existing uncommitted Phase 5 files (`backend/config/celery.py`, `backend/config/settings_prod.py`, `backend/config/__init__.py`, `backend/inventory/tasks.py`, `backend/users/models.py`, `backend/users/services.py`, `backend/users/migrations/0003_*`, `docker*`, `.env.production.example`, `federated/*`, `ml/evaluation/phase5_*`, `requirements.txt`, `scratch/`, `tests/e2e_playwright_runner.py`, `tests/test_phase5_hardening_tasks.py`) were left untouched.

---

## 3. Detailed Bug Fixes by Group

### Group A — Frontend
1. **Undefined `loadData()` in `BloodInventoryPage.jsx`:** Discarding a unit called `await loadData()` instead of `await loadInventory()`, throwing a runtime `ReferenceError` after a successful discard. Fixed to `await loadInventory()`.
2. **`HOSPITAL_STAFF` / `HOSPITAL_USER` `/inventory` 403 mismatch:** `App.jsx` and `Sidebar.jsx` allow hospital staff to open `/inventory`, but `BloodInventoryPage.jsx` unconditionally called `GET /api/v1/inventory/` (`IsBankStaff` → `403`). Rather than exposing unit barcodes or donor-linked records to hospital staff, non-mutating users now load read-only aggregate stock availability via `getAggregates()` (`GET /api/v1/blood-inventory/`, governed by `IsClinicalStaff`), with bank-operator mutations and unit-level status filters hidden.
3. **Silent `.catch()` handlers & false `"Deferred"` badge in `DonorPortalPage.jsx`:** Seven silent `.catch()` calls masked API outages, causing `eligibility === null` to render a false clinical `"Deferred"` badge. Switched to `Promise.allSettled()`, displayed failed section names in `ErrorAlert`, and rendered `"Unavailable"` (warning badge) whenever `eligibility == null`.
4. **Silent `.catch()` handlers in `AdminManagementPage.jsx`:** Removed silent `.catch(() => [])` calls on `getHospitals()` and `getUserRoleAudits()`, surfacing failures via `ErrorAlert` using `Promise.allSettled()`.
5. **`admin.js` facility payload contract:** Verified the existing uncommitted fix in `frontend/src/api/admin.js` sends `{ blood_bank_id, hospital_id }` matching `FacilityAssociationSerializer` and `AdminManagementPage.jsx`.
6. **Pre-checked clinical safety acknowledgement in `TransferTrackingPage.jsx`:** Changed `crossmatch_acknowledged` default from `true` to `false` in both initial component state and `openModal("APPROVE")`, and disabled the submit button until explicitly checked.
7. **Invalid `Allocate Unit` actions in `BloodRequestsPage.jsx`:** Replaced negative exclusion (`CANCELLED`, `COMPLETED`) with positive allowlist `["PENDING", "APPROVED", "PARTIALLY_ALLOCATED", "ALLOCATED"]`, preventing allocation attempts against `REJECTED`, `DISPATCHED`, and `IN_TRANSIT` requests (matching `RequisitionService.allocate_unit_to_item`).

### Group B — Blood Transfer Security
1. **Strict transfer state sequence:** `package_transfer()` now requires `REQUESTER_CONFIRMED` (removing `SUPPLIER_APPROVED` bypass), and `dispatch_transfer()` now requires `PACKAGED` (removing `REQUESTER_CONFIRMED` bypass).
2. **`BloodUnit` state synchronization:** `dispatch_transfer()` verifies non-empty items, locks units ordered by `id`, checks `RESERVED` and unexpired status, transitions units to `IN_TRANSIT`, records `InventoryAuditLog("TRANSFER_DISPATCHED")`, and syncs supplying-bank inventory aggregates.
3. **Cold-chain telemetry guards:** `log_cold_chain_reading()` rejects non-finite (`NaN`/`Inf`) temperatures and requires `transfer_request.status == IN_TRANSIT`.
4. **Destination storage-unit integrity:** `verify_and_complete_transfer()` unconditionally assigns `unit.storage_unit = target_storage_unit`, clearing the supplying bank's old FK when `target_storage_unit` is `None`.
5. **Cancellation expiry safety:** `cancel_transfer()` marks overdue `RESERVED` units as `EXPIRED` instead of restoring them to `AVAILABLE`.
6. **Strict boolean parsing:** `supplier_approve` defaults omitted `crossmatch_acknowledged` to `False` and parses strictly via `_parse_bool()`, rejecting string `"false"` or arbitrary text with `400`.
7. **Component-aware surplus identification:** Added `component_code` to `identify_surplus()` output and resolved `PRBC`/`PACKED_RED_BLOOD_CELLS`, `FFP`/`FRESH_FROZEN_PLASMA`, `PLATELETS`/`PLATELET_CONCENTRATE`, and `CRYO`/`CRYOPRECIPITATE` aliases via `COMPONENT_FORECAST_ALIASES`.

### Group C — Clinical Safety
1. **Reactive TTI handling & terminal status preservation:** Reactive/confirmed-positive panels on `ISSUED_PATIENT` or `TRANSFERRED` units preserve chain-of-custody terminal status instead of overwriting with `DISCARDED_BIOHAZARD`. Reactive panels on `EXPIRED` units preserve `EXPIRED` with `TTI_REACTIVE_ON_EXPIRED` audit + `WARNING` alert.
2. **Recall / lookback alerting:** Added `_emit_lookback_recall()` (reusing `NotificationCategory.ADMIN` to avoid migrations) creating `InventoryAuditLog` (`TTI_REACTIVE_LOOKBACK_RECALL` / `TTI_REACTIVE_SIBLING_RECALL`), `CRITICAL` `SystemAlert`, bank staff notifications, hospital staff notifications (via `FulfillmentLog`), and counterpart blood-bank alerts/notifications (via `BloodTransferItem`).
3. **Sibling unit handling:** Non-terminal sibling units from the same donation are auto-discarded to `DISCARDED_BIOHAZARD` with `DiscardLog` and aggregate sync (plus `CRITICAL` alerts if `RESERVED`/`IN_TRANSIT`); already-issued or transferred siblings trigger lookback recalls. Donors are permanently deferred.
4. **Indeterminate / pending hold & tamper prevention:** `INDETERMINATE`/`PENDING` panels quarantine `AVAILABLE`/`TESTED_SAFE`/`RESERVED` units with `WARNING` alerts. Downgrading a prior `REACTIVE`/`CONFIRMED_POSITIVE` record to `overall_safe=True` is rejected.
5. **Allocation & transfer TTI gates:** `RequisitionService.allocate_unit_to_item()` and `TransferService` surplus/recommendation/reservation queries block any unit with an existing `InfectiousTestRecord` where `overall_safe=False` (while allowing ORM test fixtures without a TTI record).

### Group D — Backend Security
1. **Read-only privilege & status fields:** `UserSerializer` exposes read-only `is_superuser` and marks `is_active` read-only; `UserViewSet` disables direct `POST` and `DELETE` (`403`).
2. **Spoofable forwarded-IP fix:** `_get_trusted_client_ip()` ignores `HTTP_X_FORWARDED_FOR` by default (`TRUST_X_FORWARDED_FOR=false`), extracts only the rightmost proxy-appended hop when enabled, and validates via `ipaddress.ip_address()`.
3. **IDOR & tenant-scoping hardening:** Hardened `DonorViewSet`, `HealthScreeningViewSet`, `DonationAppointmentViewSet`, `DonationRecordViewSet`, `BloodUnitViewSet`, `BloodBankViewSet`, `StorageUnitViewSet` (`is_finite()`), `BloodRequisitionViewSet`, `RequisitionItemViewSet`, `BloodBankLocationViewSet` (`IsBankStaff` + no bank reassignment), `SystemAlertViewSet`, `SHAPExplanationLogViewSet`, and `IndividualExplainabilityView` (cross-bank UUID returns `403`). Also made `HealthScreeningSerializer.screened_by` and `DonorSerializer.user` read-only.
4. **CSV formula injection (CWE-1236) & expired report accuracy:** `sanitize_csv_cell()` prefixes leading `=`, `+`, `-`, `@`, `\t`, `\r` with `'` while preserving `int`/`float`/`None` and numeric literals (`"-12.5"`). Fixed `"expired"` report query to exclude `ISSUED_PATIENT`, `TRANSFERRED`, and `DISCARDED_BIOHAZARD`.

### Group E — ML & Explainable AI
1. **SHAP out-of-distribution perturbation:** Clamped `dengue_epidemic_index` inside `ml/explainability/shap_explainer.py` to `[0.0, 1.0]` (`min(1.0, max(..., 0.90))`) instead of `4.5`.
2. **PRBC forecast vs live supply mismatch:** Filtered `DemandPredictionService.get_predictions()` `live_supply` strictly to `component_type__code__in=(ComponentType.PACKED_RED_BLOOD_CELLS, "PRBC")` instead of counting all blood components.
3. **Component compatibility in recommendations:** Verified `TransferService.identify_surplus()` and `generate_transfer_recommendations()` filter forecasts strictly via component alias lists and `inventory/monitoring.py` already filters by `comp_type` / `COMPONENT_MAP`.

---

## 4. Status Classification

### Fixed and verified
- **Group B (Blood transfer security):** All 7 fixes verified by existing tests + `tests/test_sprint1_critical_remediation.py` (`test_transfer_strict_sequence_and_in_transit_sync`, `test_cancel_transfer_expires_overdue_reserved_unit`, `test_supplier_approve_strict_boolean_crossmatch_parsing`, `test_identify_surplus_component_code_and_alias_isolation`) and updated `tests/test_audit_concurrency_inventory.py`.
- **Group C (Clinical safety):** All 5 fixes verified by `test_reactive_tti_lookback_on_issued_and_transferred_siblings` and `test_indeterminate_tti_quarantines_unit_and_blocks_allocation_and_transfer` plus full `tests` suite (`142/142 OK`).
- **Group D (Backend security):** `UserSerializer` `is_active`/`is_superuser`, `UserViewSet` `POST`/`DELETE`, `_get_trusted_client_ip()`, all 12 IDOR/tenant-scoping checks, `sanitize_csv_cell()` / CSV export, and `"expired"` report filter verified by `test_user_serializer_and_viewset_hardening`, `test_trusted_client_ip_blocks_spoofed_xff`, `test_idor_and_tenant_scoping_controls`, and `test_csv_formula_injection_sanitization_and_expired_report_filter`.
- **Group E (ML & XAI):** `dengue_epidemic_index` clamping and PRBC-only `live_supply` verified by `test_shap_dengue_epidemic_index_clamped_to_training_domain` and `test_demand_prediction_live_supply_counts_prbc_only`.
- **`frontend/src/api/admin.js` payload contract:** Verified against backend contract test in `tests/test_phase5_hardening_tasks.py`.

### Fixed but not fully verified
- **Group A React UI interactions** (`BloodInventoryPage.jsx`, `DonorPortalPage.jsx`, `AdminManagementPage.jsx`, `TransferTrackingPage.jsx`, `BloodRequestsPage.jsx`): Syntax, imports, static rules (`oxlint`: `0 errors / 24 warnings`), and production bundling (`vite build`: `2.56s`) passed, and underlying API endpoints are tested, **but** live interactive browser rendering/clicking (e.g., Playwright or Vitest component tests across `HOSPITAL_STAFF`, `DONOR`, `BANK_ADMIN`, and simulated API 500 states) was **not** executed during Sprint 1.

### Still pending (outside Sprint 1 scope)
- **Production deployment / Docker:** Docker/Nginx boot blockers, TLS/mTLS configuration, production secrets validation.
- **Federated Learning & Privacy:** `Opacus` DP-SGD utility collapse, demo-only `secure_agg.py`, live PostgreSQL-backed `run_fl_client`, real multi-host Flower gRPC deployment.
- **Database hygiene:** Duplicate live PostgreSQL `PRBC` component row (`id=60`), unused `backend/db.sqlite3` (`InconsistentMigrationHistory`), `CustomUser.email` uniqueness constraint, `UserRoleAudit`/`InventoryAuditLog` `CASCADE` → `PROTECT` and DB-level immutability.
- **Clinical & operational enhancements:** `CrossMatchLog` model, component separation workflow, Redis `CACHES`-backed auth throttling, account lockout, `health_check` raw error message suppression, dedicated `NotificationCategory.RECALL` migration (replacing reused `ADMIN` category).
- **Remaining frontend polish:** `TransferTrackingPage.jsx` pre-filled nominal temperatures (`4.2°C` / `4.4°C` / `defaultT`), `BloodRequestsPage.jsx` UTC shift & non-atomic creation, `ClinicalScreeningPage.jsx` `min=45/12` & raw UUID display, `DashboardPage.jsx` chart bugs, `FederatedLearningPage.jsx` status colors, `ShapExplainabilityPage.jsx` waterfall layout, WCAG AA & Vite code-splitting (bundle chunk `1,108.78 kB`).
- **Testing & paper:** Vitest/Playwright E2E suite execution against updated UI, line-coverage target `≥ 85%`, IEEE manuscript reconciliation & rewriting.

### Blocked
- None for Sprint 1 deliverables. *(Docker/multi-node FL runtime checks remain deferred to a dedicated infrastructure sprint.)*

---

## 5. Recommendations for Next Sprint (Sprint 2)

1. Run Playwright / Vitest tests specifically covering the 5 modified Group A pages (especially `HOSPITAL_STAFF` `/inventory` aggregate view, `DonorPortalPage` partial-failure banner + `"Unavailable"` badge, and `TransferTrackingPage` unchecked crossmatch box).
2. Add a small, reviewed migration sprint for `NotificationCategory.RECALL`, `CustomUser.email` uniqueness, `PROTECT` on audit logs, and live `PRBC` duplicate cleanup (`id=60`, with backup first).
3. Address `health_check` error disclosure, Redis throttling, and Docker/Nginx startup verification before production deployment.
4. Plan separate ML/FL sprints for `Opacus` tuning, real SecAgg, and IEEE manuscript alignment.
