# Complete Functional Test Report
## Project: Federated Smart Blood Bank (`FedBlood.AI`)

> **Scope:** Functional and end-to-end workflow testing across all five user roles, backend REST APIs, PostgreSQL integration, React frontend, Flower Federated Learning, Machine Learning / SHAP analytics, and core business workflows. Per project instructions, this report focuses exclusively on functionality (not security audits or production deployment).

---

## 1. Application Overview

- **Backend:** Django REST Framework (`backend/`) backed by PostgreSQL (`smartbloodbank_db`, `localhost:5432`).
- **Frontend:** React 19 + Vite 8 + Tailwind CSS v4 (`frontend/`), 22 lazy-loaded pages and 11 API service modules.
- **ML & Explainability:** PyTorch LSTM/GRU and XGBoost demand forecasting with Shapley / Integrated Gradients explainability (`ml/`).
- **Federated Learning:** Flower `1.44.0` + PyTorch `2.15.0+cpu` with `WeightedFedAvg` and Bonawitz et al. (2017) Secure Aggregation (`federated/`).
- **Discovered Domain Apps:** `users`, `hospitals`, `donors`, `donations`, `inventory`, `blood_requests`, `blood_transfers`, `notifications`, `analytics`.

---

## 2. Automated Test Execution Summary

All automated checks were executed against the real codebase without mocking away backend integration:

| Test Suite / Check | Result | Duration | Notes |
| --- | --- | --- | --- |
| Frontend Vitest (`npm test`) | **24 / 24 passed** (5 files) | 5.72s | API client, auth/routing, clinical pages, modal stability, Sprint 3 guards |
| Frontend Build (`npm run build`) | **Passed** (2,641 modules) | 1.56s | Clean Vite production bundle |
| Frontend Lint (`npm run lint`) | **0 errors, 28 warnings** | 0.16s | `oxlint` warnings are `react(set-state-in-effect)` async loaders |
| Django Core, Inter-Bank Sharing & Auth (`test_core_blood_bank`, `test_inter_bank_sharing`, `test_authentication_rbac`) | **32 / 32 passed** | 63.90s | PostgreSQL-backed test DB |
| Django Phase 2, 3, 4 & 7 (`test_phase2_fullstack_contracts`, `test_phase3_ml_fl_shap_dss`, `test_phase4_workflows`, `test_phase7_fl_lifecycle`) | **27 / 27 passed** | 101.03s | Full-stack contracts, workflows, FL lifecycle |
| Django System Integration (`test_system_integration`) | **5 / 5 passed** | 8.29s | End-to-end backend integration |
| Django ML Models & SHAP (`test_explainability`, `test_ml_models`) | **12 / 12 passed** | 6.67s | Checkpoints, forecasts, Shapley efficiency |
| Real 4-Process Flower gRPC FL (`test_flower_fl_audit`) | **9 / 9 passed** | 70.74s | 1 server + 3 real OS client subprocesses over loopback TCP |
| Real 4-Process SecAgg FL (`test_secure_aggregation`) | **8 / 8 passed** (1 skipped) | 38.75s | 1 skipped standalone test requiring Django env |
| `seed_demo_data --dry-run` | **Passed** | 12.00s | Transaction rolled back cleanly; DB unchanged |
| **Total Executed** | **117 passed, 0 failed, 1 skipped** | — | Zero failures across all executed suites |

---

## 3. Live PostgreSQL State Check

Existing PostgreSQL records were **preserved without deletion or reset**:

| Model | Live Row Count | Impact |
| --- | :---: | --- |
| `CustomUser` | 5 | `admin_system`, `admin_apex`, `tech_vikram`, `nurse_priya`, `CAP00093440` (`DONOR`) |
| `BloodBank` | 1 | Only `BB-APEX-03` exists; inter-bank sharing needs ≥ 2 banks for live demo |
| `Hospital` | 1 | `HOSP-VICTORIA-01` |
| `BloodType` | 0 | Missing reference data in live DB until seeded |
| `BloodComponentType` | 0 | Missing reference data in live DB until seeded |
| `StorageUnit`, `BloodBankLocation` | 0 | Empty until created or seeded |
| `Donor`, `HealthScreening`, `DonationAppointment`, `DonationCamp`, `DonationRecord` | 0 | Empty until created or seeded |
| `BloodUnit`, `BloodInventory`, `InfectiousTestRecord`, `DiscardLog` | 0 | Empty until created or seeded |
| `BloodRequisition`, `RequisitionItem`, `TransferRequest`, `ShortageReport`, `SurplusListing` | 0 | Empty until created or seeded |
| `DemandForecastRecord` | 64 | Populated from real checkpoint inference |
| `MLModelVersion` | 1 | Active `global_fedavg_lstm` checkpoint metadata |
| `FederatedExperimentConfig`, `FederatedExperimentRun`, `FederatedBankIdentity`, `PersonalizedModelRecord` | 0 | No live DB-managed FL runs yet (dashboard displays verified simulation JSON artifact) |
| `SystemAlert`, `UserNotification` | 0 | No live alerts generated yet |

> **Note:** Running `python backend/manage.py seed_demo_data` (verified via `--dry-run`) populates `BloodType`, `BloodComponentType`, 2 more blood banks, 3 hospitals, 9 storage units, 10 donors, 10 donations, 27 TTI-safe units, requisitions, shortages, surplus listings, transfers, and alerts using `get_or_create` without modifying existing accounts.

---

## 4. Role-Wise Functional Testing Results

| Role | Functional Scope Tested | Key Results |
| --- | --- | --- |
| **`SYSTEM_ADMIN`** | Dashboard, Blood Banks, Hospitals, Admin Console (users/roles/facility links/active status/audit logs), Inventory, Requests, Sharing, Transfers, FL management, Forecasting, SHAP, Reports (all 9), Alerts, Profile | **All core APIs & workflows passed** in Django test suites; dev login verified against PostgreSQL. |
| **`BANK_ADMIN`** | Bank-scoped Dashboard, own bank edit & capacity, same-bank non-admin staff management, Donor assign/delete, Inventory & `sweep_expired`, Requisitions, Inter-Bank Sharing, Transfers, Forecasts, SHAP, Reports (all 9), FL read-only view | **All bank-scoped workflows passed.** Note: FL control buttons in the UI are backend-restricted to `SYSTEM_ADMIN` (`403` for `BANK_ADMIN`). |
| **`BANK_STAFF`** | Staff Dashboard, Donors & Appointments, Screenings, Camps, Donations, Storage & Temp Logs, Inventory & TTI panels, Requisitions, Sharing, Transfers, Forecasts, SHAP, Reports (all 9), Alerts | **All operational workflows passed.** Note: UI hides `/federated-learning` even though read-only FL endpoints allow `IsBankStaff`. |
| **`HOSPITAL_STAFF`** | Hospital Dashboard, aggregate Blood Availability (`blood-inventory/`), Blood Requests CRUD/track/complete/cancel, Hospital/Bank directories, `requisitions` Report & CSV export, Notifications, Profile | **All hospital workflows passed.** Unit-level inventory, transfer tracking, and non-requisition reports are intentionally restricted. |
| **`DONOR`** | Self-registration (`DONOR` forced), Login, Donor Dashboard (profile + camps), Donor Portal (profile create/edit, blood group, history, screening summary, eligibility), Appointments (book if eligible, edit/cancel own), Notifications, Profile | **Registration, login, and self-service workflows passed** against PostgreSQL and Django test DB. |

---

## 5. Module-Wise & End-to-End Workflow Results

1. **Blood Donation Workflow** (*Donor Registration → Donor Record → Screening → Donation → Blood Unit in `QUARANTINE` → TTI Panel → `AVAILABLE` → Inventory Aggregate → Donor History*): **Verified via `test_core_blood_bank` & `test_phase4_workflows` (passed).**
2. **Hospital Blood Request Workflow** (*Hospital Check Availability → Create Requisition + Items → Bank Receives Notification → Approve → Allocate Unit → Dispatch → Complete/Cancel + Audit Events*): **Verified via `test_core_blood_bank`, `test_phase4_workflows`, and `sprint3Polish.test.jsx` (passed).**
3. **Inter-Bank Blood Sharing Workflow** (*Shortage Report → DSS Recommendation → Initiate Transfer → Supplier Approve & Reserve → Requester Confirm → Package → Dispatch → Cold-Chain Telemetry → Verify Arrival → Atomic Inventory Transfer*): **Verified via `test_inter_bank_sharing` (passed).**
4. **Expiry Management Workflow** (*Unit Expiry Check → `sweep_expired` → Transition to `EXPIRED` → Inventory Sync → Alerting*): **Verified via `test_core_blood_bank` & `test_phase4_workflows` (passed).**
5. **Federated Learning Workflow** (*Flower gRPC Server + 3 Independent Client Subprocesses → Local Training on CSV Partitions → FedAvg Aggregation → Checkpointing → Global Evaluation*): **Verified via live 4-process tests (`test_flower_fl_audit` & `test_secure_aggregation`, passed).**
   - Live 4-process FedAvg proof: `server_pid=8040`, `client_pids=[26120, 27020, 27328]`, `bytes=3,301,200`, `global_delta_l2=[0.4038, 0.39686]`, `r0_mae=4.73 → r2_mae=4.653`.
   - Live 4-process SecAgg proof: `server_pid=26676`, `client_pids=[16836, 27292, 28220]`, `dW_L2=[0.4038, 0.39686]`, `bytes=4,951,800`, dropout recovery `U1=3 → U3=2`, `status=AGGREGATED`.
6. **User Management Workflow** (*Admin Views Users → Assign Role → Associate Facility → Activate/Deactivate → Audit Log Recorded*): **Verified via `test_authentication_rbac` & `test_phase4_workflows` (passed).**

---

## 6. Machine Learning & Analytics Verification

- **Demand Forecasting (`DemandPredictionService`)**:
  - Loaded real checkpoint `global_fedavg_lstm_v20261227_leakfree_r10_6de77829.pt`.
  - Returned 7-day forecast trajectory (`trend_data`: 7 entries) and 8 blood-group breakdowns (`predicted_total_demand: 400`, `mae_score: 1.487`, `rmse_score: 2.936`, `wape_percent: 41.1`, `r2_score: 0.8466`).
  - Honestly reports `data_source: SYNTHETIC_BENCHMARK_SERIES` because live PostgreSQL has 0 days of historical demand.
- **SHAP Explainability (`ExplainabilityService`)**:
  - Global importance top 3: `roll_mean_14d` (`2.0684`), `roll_mean_30d` (`1.4126`), `day_of_week` (`0.8655`).
  - Efficiency axiom verified: `True` (`max_err: 1.696e-05`).
  - Individual explanation (`BB-METRO-01`, `O+`, `PRBC`, `xgboost`): `predicted_value: 17.64`, `base_value: 3.63`, `efficiency_axiom_verified: True`, full clinical narrative returned.
- **FL Status Service (`FederatedLearningStatusService`)**:
  - Honestly reports `source: SIMULATION_ARTIFACT_JSON`, `server_status: OFFLINE_ARTIFACT_LOADED`, `10 / 10` rounds, `3` clients, `test_mae: 1.508`, `test_rmse: 3.089`, `total_comm_mb: 15.74`.

---

## 7. Bugs Discovered & Fixes Implemented

| # | Location | Bug / Root Cause | Fix Implemented | Verification |
| --- | --- | --- | --- | --- |
| 1 | `backend/users/management/commands/provision_dev_accounts.py` | Passed invalid fields (`contact_email`, `city`, `state`, `postal_code`) to `Hospital.objects.get_or_create()`, crashing before creating any dev users. | Removed invalid kwargs and placed full address in `address_line`. | Re-ran twice: 4 dev accounts created cleanly, 0 duplicates on re-run, all `pw_ok=True`. |
| 2 | `frontend/src/context/AuthContext.jsx` | `login()` and `register()` dropped DRF field-level errors and stripped `err.response`, showing generic status-code errors on registration failures. | Switched to `extractApiError()`, validated `tokens.access` and user payload, preserved `status`/`response`. | Vitest 24/24 passed. |
| 3 | `frontend/src/pages/RegisterPage.jsx` | Missing duplicate-submit guard, input trimming, and success confirmation message. | Added `if (loading) return;`, trimmed fields, displayed clear error/success messages. | Vitest 24/24 passed. |
| 4 | `backend/users/serializers.py` | `UserRegistrationSerializer.email` was not explicitly `required=True, allow_blank=False`; whitespace not stripped. | Enforced required non-blank `email`, normalized/trimmed `email` and `username`. | 16/16 backend auth checks passed. |
| 5 | `backend/common/exceptions.py` | `IntegrityError` and `OperationalError`/`DatabaseError` could bubble as raw HTML 500s. | Added safe JSON `409 Conflict` / `503 Service Unavailable` responses. | Verified in exception handler code & tests. |
| 6 | `frontend/src/api/ai.js` | `listFlConfigs()` used `apiRequest()` instead of `fetchAllPages()`, risking silent truncation above 25 FL experiment configs. | Updated `listFlConfigs()` to use `fetchAllPages()`. | Vitest 24/24 passed after change. |

---

## 8. Remaining Functional Limitations

- **Live PostgreSQL reference/demo data is currently empty** (`BloodType: 0`, `BloodComponentType: 0`, 1 `BloodBank`). Run `python backend/manage.py seed_demo_data` for a populated live demonstration.
- **No live browser-driven Playwright E2E run executed** in this session (relying on Vitest + Django API tests + real 4-process Flower tests).
- **`oxlint` has 28 non-blocking warnings** (`react(set-state-in-effect)`).
- **Email delivery uses Django's console backend** by default (`django.core.mail.backends.console.EmailBackend`); external SMTP/SMS/push notifications are not configured.
- **Single frontend route `/` after login** dynamically adapts by role rather than redirecting to separate role URLs.
- **FL UI/backend discrepancy:** `BANK_STAFF` has read-only FL backend access but `/federated-learning` is hidden in `Sidebar.jsx`.
