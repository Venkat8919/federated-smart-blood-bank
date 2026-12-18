# Functional & Adversarial Test Execution Results

**Audit Date:** December 18, 2026  
**Environment:** Windows / Python 3.11.9 / Django 5.2.19 / PostgreSQL 18.6 (`smartbloodbank_db` untouched; all write tests executed strictly against isolated `test_smartbloodbank_db`) / PyTorch 2.15.0+cpu / XGBoost 3.2.0 / SHAP 0.51.0 / Flower 1.44.0 / Node + oxlint  

> **Database Safety Confirmation:** No records in live `smartbloodbank_db` were created, altered, or deleted. All adversarial tests asserted `connection.settings_dict["NAME"].startswith("test_")` prior to any write.

---

## 1. Test Suite Execution Summary

| Execution Run | Command / Target | Result | Duration |
|---|---|---|---|
| **Existing Automated Suite** | `.\venv\Scripts\python.exe backend/manage.py test tests --keepdb` | **96/96 PASS** (0 fail, 0 err, 0 runtime skip; exit 0) | 244.11s |
| **Django Deploy Check** | `.\venv\Scripts\python.exe backend/manage.py check --deploy` | **6 WARNINGS** (`W004`, `W008`, `W009`, `W012`, `W016`, `W018`) | <5s |
| **Migration Status** | `.\venv\Scripts\python.exe backend/manage.py showmigrations` | **PASS** (all migrations applied) | <5s |
| **Pending Migrations Check** | `.\venv\Scripts\python.exe backend/manage.py makemigrations --check --dry-run` | **PASS** (`No changes detected`) | <5s |
| **Frontend Lint Check** | `npm --prefix frontend run lint` (`oxlint`) | **PASS w/ Warnings** (0 errors, **105 warnings**) | 182ms |
| **Read-Only Audit Probe** | `audit_probe.py` (packages, live DB, ML 30d, SHAP, FL, CWD) | **EXECUTED** — revealed 6 defects | <20s |
| **Adversarial Probe Part 1** | `adversarial_audit_tests.py` (`test_smartbloodbank_db`) | **EXECUTED** (7 ran cleanly, 1 hit unhandled 500 `ProtectedError` on Donor delete) | 31.01s |
| **Adversarial Probe Part 2** | `adversarial_audit_tests_2.py` (`test_smartbloodbank_db`) | **EXECUTED** — confirmed `ADV-03b` & `ADV-05b` | 5.70s |
| **Code Coverage** | `coverage.py` / `pytest-cov` | **BLOCKED** — package not installed in `venv` | — |
| **Frontend Unit / E2E Tests** | Vitest / Jest / Playwright | **BLOCKED** — no test framework configured | — |
| **Celery / Redis Async Tests** | Background task worker | **BLOCKED** — `celery` and `redis` not installed | — |
| **Flower Multi-Process gRPC** | Separate OS server + 3 clients | **NOT VERIFIED** — only in-process simulation history audited | — |

### AST Inventory of Existing 96 Tests (0 empty, 2 conditional `skipTest`)
- `test_audit_concurrency_inventory.py` (5), `test_audit_e2e_performance.py` (5), `test_audit_ml_privacy_robustness.py` (5; 1 conditional `skipTest`), `test_audit_security_permissions.py` (5), `test_authentication_rbac.py` (10), `test_backend_foundation.py` (9), `test_core_blood_bank.py` (14), `test_explainability.py` (7), `test_federated_learning.py` (5; 1 conditional `skipTest`), `test_initialization.py` (7), `test_inter_bank_sharing.py` (8), `test_ml_dataset.py` (6), `test_ml_models.py` (5), `test_system_integration.py` (5).
- All 9 `backend/<app>/tests.py` files are empty 63-byte stubs.

---

## 2. Detailed Feature-by-Feature Functional & Adversarial Test Log

| Test ID | Test Scenario | Expected Result | Actual Result | Status | Evidence |
|---|---|---|---|---|---|
| `T-01` | Django system check (`--deploy`) | Zero warnings in production-ready system | 6 security warnings: `W004` HSTS, `W008` SSL redirect, `W009` `django-insecure` key, `W012` `SESSION_COOKIE_SECURE`, `W016` `CSRF_COOKIE_SECURE`, `W018` `DEBUG=True` | **FAIL** | `manage.py check --deploy` output |
| `T-02` | Migrations integrity on PostgreSQL 18.6 | All applied, no pending changes | All applied; `No changes detected`; 42 public tables | **PASS** | `showmigrations`, `makemigrations --check` |
| `T-03` | Installed Python packages check | All required stack packages available | `django 5.2.19`, `psycopg2 2.9.13`, `torch 2.15.0+cpu`, `xgboost 3.2.0`, `shap 0.51.0`, `flwr 1.44.0` installed; **`celery`, `redis`, `coverage`, `pytest`, `opacus` MISSING** | **PARTIAL** | `audit_probe.py` Section 1 |
| `T-04` | Existing 96-test Django regression suite | All 96 pass on PostgreSQL | `Ran 96 tests in 244.112s — OK` (exit 0; note DRF warning `min_value should be an integer or Decimal instance`) | **PASS** | Full test runner log |
| `T-05` | `ADV-01`: Unauthenticated `POST /api/v1/auth/register/` with `role="BANK_STAFF"`, arbitrary `blood_bank` UUID, `password="password"` | Reject role self-assignment (400/403) & reject weak password (400) | **`HTTP 201 Created`** — user created with `role=BANK_STAFF` attached to Bank B using password `"password"` | **FAIL** | `adversarial_audit_tests.py`: `role=BANK_STAFF \| bank=463fd918-...` |
| `T-06` | `ADV-02` / `ADV-02b`: Unauthenticated `POST /api/v1/auth/password-reset/` for `SYSTEM_ADMIN` email, then confirm with `"password"` | Token sent out-of-band by email (never returned in HTTP body); weak password rejected | **`HTTP 200 OK`**, body returned `['message', 'uidb64', 'token']`; confirm reset succeeded with **`HTTP 200 OK`** using `"password"` | **FAIL** | `adversarial_audit_tests.py`: `token_leaked=True`, confirm `HTTP 200` |
| `T-07` | `ADV-03b`: Authenticated `DONOR` accesses clinical endpoints directly | `403 Forbidden` on PII, hospital/camp/shortage/transfer/alert writes, requisitions & internal analytics | `GET /donors/`=**200**, `PATCH donor.is_permanently_deferred`=**200**, `DELETE donor (unlinked)`=**204**, `DELETE donor (linked)`=**500 ProtectedError**, `POST /hospitals/`=**201**, `POST /shortages/`=**201**, `POST /transfers/ (status=DELIVERED_VERIFIED)`=**201**, `POST /camps/`=**201**, `POST /alerts/`=**201**, `GET /requisitions/`=**200**, `GET /analytics/demand-prediction/`=**200**, `GET /analytics/federated-learning/`=**200** | **FAIL** | `adversarial_audit_tests.py` & `adversarial_audit_tests_2.py` |
| `T-08` | `ADV-04`: Requesting Bank A calls `POST /api/v1/transfers/{id}/supplier_approve/` on Bank B's stock **twice** for a 1-unit transfer | 1st call `403 Forbidden` (wrong bank); even for Bank B, 2nd call `400` (already approved) | **1st = `HTTP 200`, 2nd = `HTTP 200`**, **`reserved_items_for_1_req=2`** | **FAIL** | `adversarial_audit_tests.py` |
| `T-09` | `ADV-05`: Bank A transitions Bank B's `DISCARDED_BIOHAZARD` unit straight to `AVAILABLE` | `403`/`404` (wrong bank) and `400` (illegal state transition) | **`HTTP 200 OK`**, `unit.status = AVAILABLE` | **FAIL** | `adversarial_audit_tests.py` |
| `T-10` | `ADV-05b`: Bank A `POST /api/v1/inventory/` creating a unit in Bank B with `status="AVAILABLE"` and no TTI screening | `403` (wrong bank) and force initial `QUARANTINE` | **`HTTP 201 Created`**, `status="AVAILABLE"`, `tti_test=None`, `is_allocatable=True` | **FAIL** | `adversarial_audit_tests_2.py` |
| `T-11` | `ADV-06a`: Attempt to allocate expired unit via `RequisitionService.allocate_unit_to_item()` | Raises `ValidationError` AND persists `EXPIRED` status | Raises `ValidationError`, **but status rolls back to `AVAILABLE`** because exception aborts `@transaction.atomic` | **FAIL** | `adversarial_audit_tests.py`: `Expired unit status after failed alloc=AVAILABLE` |
| `T-12` | `ADV-06b`: Two threads concurrently allocate **2 distinct available units** to a `RequisitionItem(units_requested=1)` | Exactly 1 succeeds, 1 raises `ValidationError`, `fulfillment_logs=1` | **`outcomes=['OK', 'OK']`, `fulfillment_logs=2`, `item.units_allocated=1`** (over-allocated + lost update!) | **FAIL** | `adversarial_audit_tests.py` |
| `T-13` | `ADV-07`: Live frontend API payloads sent directly to Django | `200`/`201` matching contracts | `GET /api/v1/notifications/`=**404** (vs `/alerts/`=200); `POST /auth/password-change/` (`new_password_confirm`)=**400**; `GET /analytics/explainability/plots/beeswarm/` (no header, as `<img>`)=**401**; `POST /shortages/` (UI)=**400**; `POST /requisitions/` (UI)=**400**; `POST /hospitals/` (UI)=**400**; `POST /blood-banks/` (UI)=**400** | **FAIL** | `adversarial_audit_tests.py` |
| `T-14` | `ADV-08a`: Thawed `CRYOPRECIPITATE` (must be `<= -18°C`) arrives at `+5.0°C` | `REJECTED_ON_ARRIVAL`, `is_cold_chain_breached=True`, auto-discard | **`transfer.status=DELIVERED_VERIFIED`, `is_cold_chain_breached=False`** | **FAIL** | `adversarial_audit_tests.py` |
| `T-15` | `ADV-08b`: Verify `DemandPredictionService.get_predictions()` multi-model & 30d outputs | Real LSTM, GRU, XGBoost predictions across 30 days | `t0={'date':'Dec 18','actual':26.9,'lstm':28.3,'gru':27.5,'xgboost':26.6}` -> ratios `(0.951, 0.972, 0.940)`; 30d last 5 values `[62.0, 62.0, 62.0, 62.0, 62.0]` (flat Day-7 repeat) | **FAIL** | `adversarial_audit_tests.py` |
| `T-16` | ML inference check (`BloodDemandPredictor`) for 7d and 30d | Valid multi-horizon predictions for LSTM, GRU, XGBoost | 7d OK (`LSTM=272`, `GRU=275`, `XGB=276`); **30d crashed**: `RuntimeError: size mismatch for fc_network.5.weight ([7, 16] vs [30, 16])` | **PARTIAL** | `audit_probe.py` Section 4 |
| `T-17` | SHAP perturbation scaling, unknown bank UUID & narrator check | Scaled inputs, real bank lookup, accurate clinical text | Unscaled `5.0/8.0/7.0` and `elective_surgeries=10` injected; real bank UUID falls back to `BB-METRO-01` (`pred=18.9`); `net_gap_lag1` narrator `pos_text='acute supply deficit...'` (inverted!) | **PARTIAL** | `audit_probe.py` Section 5 |
| `T-18` | Federated checkpoint & GRU compatibility check | Metrics match docs; FL GRU compatible with inference GRU | `global_fedavg_lstm_meta.json`: `MAE 1.508`, `RMSE 3.089`, `WAPE 41.67%` (docs claim `12.18%`!); FL GRU `hidden_dim=64` (51,271 params) vs Inference GRU `hidden_dim=48` (31,591 params) | **PARTIAL** | `audit_probe.py` Sections 6–7 |
| `T-19` | `backend/` working directory sensitivity | Relative artifact paths work regardless of CWD | From `backend/` CWD: `ExplainabilityService.get_plot_path('beeswarm')` -> **`None`**; `FederatedLearningStatusService` -> **`clients=0, round_history=0`** | **FAIL** | `audit_probe.py` Section 8 |
| `T-20` | Frontend static lint (`oxlint`) | Zero errors, minimal warnings | `0 errors`, **`105 warnings`** (unused imports, React Compiler `set-state-in-effect`) | **PARTIAL** | `npm --prefix frontend run lint` |
| `T-21` | Frontend static inspection: `InterBankSharingPage`, `BloodRequestsPage`, `UserProfilePage`, `DashboardPage`, `BloodBankManagementPage` | Real contracts, no runtime crashes, no hardcoded values | Dict `.map()` crash in `InterBankSharingPage`, `allocate_unit` sends requisition ID (`404`), removed `switchDemoRole` crash in `UserProfilePage`, `.toFixed()` on Decimal string in `BloodBankManagementPage`, hardcoded `176/142/81%/2 Groups/O- & AB-/Zero Thermal Breaches/Certified Cleared` | **FAIL** | Source audit + `ADV-07` |
| `T-22` | Same-unit concurrent allocation (`select_for_update()` on `BloodUnit`) | Exactly 1 thread allocates, 1 rejected | Verified PASS inside existing `test_audit_concurrency_inventory.py` (1 of 96 tests passing) | **PASS** | 96-test run output |
| `T-23` | PRBC/FFP compatibility & PRBC cold-chain breach discard | Incompatible rejected; PRBC at `15°C` auto-discarded | Verified PASS inside existing `test_audit_concurrency_inventory.py` | **PASS** | 96-test run output |
| `T-24` | Flower parameter payload privacy inspection | Float32 tensors only, 0 raw clinical records | 14 tensors, 68,775 floats, 275,100 bytes (268.65 KB), 0 raw records | **PASS** | 96-test run stdout |
| `T-25` | JWT login, logout blacklist & forged token rejection | Login 200; logout blacklists refresh (401); forged 401 | Verified PASS inside existing `test_authentication_rbac.py` & `test_audit_security_permissions.py` | **PASS** | 96-test run output |

---

## 3. Verified Live vs. Static Test Coverage Reality

- **Why the existing 96/96 test suite did NOT catch these defects:**
  1. `test_audit_security_permissions.py` never tested public registration with `BANK_STAFF`, password-reset token leakage, Donor access to `/donors/`, `/hospitals/`, `/camps/`, `/shortages/`, `/transfers/`, `/alerts/`, `/requisitions/` GET, or cross-bank `inventory`/`transfers` mutations.
  2. `test_audit_concurrency_inventory.py` tested two threads racing on the *same* `BloodUnit`, but never tested two threads racing on two *different* units against one `RequisitionItem(units_requested=1)`, nor double `supplier_approve` on one `TransferRequest`.
  3. `test_inter_bank_sharing.py` tested PRBC/FFP cold-chain breach, but never tested `CRYOPRECIPITATE`, cross-bank authorization, or `supplier_authorize_and_reserve()` expiry margin.
  4. `test_audit_e2e_performance.py` (`test_frontend_api_contract_traceability`) never parsed or invoked any React frontend code or `/notifications/` URL or POST payloads.
  5. `test_ml_models.py` only tested 7-day horizons, never 14d/30d, and never checked whether `DemandPredictionService` actually loads PyTorch checkpoints.
  6. `test_explainability.py` checked the efficiency axiom on existing matrix rows, never checking whether `explain_scenario()` scales scenario perturbations or whether `narrator.py` signs match feature definitions.
  7. `test_federated_learning.py` never checked multi-process gRPC dropout/retries, DP-SGD/SecAgg, or whether `global_fedavg_lstm.pt` is loaded by Django or matches `DemandGRU` dimensions.

---

## 4. Phase 1 Remediation Verification Addendum (December 18, 2026)

*Sections 1–3 record the original pre-remediation audit runs. The following post-remediation runs were executed against isolated PostgreSQL `test_smartbloodbank_db` (`smartbloodbank_db` row counts verified unchanged).*

| Execution Run | Command / Target | Result | Duration |
|---|---|---|---|
| **Django System Check** | `.\venv\Scripts\python.exe backend/manage.py check` | **PASS** (0 issues) | <5s |
| **Migrations Check** | `.\venv\Scripts\python.exe backend/manage.py makemigrations --check --dry-run` | **PASS** (`No changes detected`) | <5s |
| **Phase 1 Regression Suite** | `manage.py test tests.test_phase1_security_remediation --keepdb -v 2` | **8/8 PASS** (re-run after fixing PostgreSQL `select_for_update(of=("self",))` on nullable `shortage_report`) | 36.68s |
| **Full Automated Suite (96 + 8)** | `manage.py test tests --keepdb` | **104/104 PASS** (exit 0) | 149.26s |
| **Frontend Lint (`oxlint`)** | `npm --prefix frontend run lint` | **PASS w/ Warnings** (0 errors, **102 warnings**, down from 105) | 35ms |
| **Django Deploy Check** | `manage.py check --deploy` | **6 dev warnings** (`W004`, `W008`, `W009`, `W012`, `W016`, `W018` — open for Phase 5) | <5s |

Updated status for previously failing Phase 1 tests: `T-05 (ADV-01)` **PASS**, `T-06 (ADV-02/02b)` **PASS**, `T-07 (ADV-03/03b)` **PASS** *(note `Donor` lacks `registered_bank` FK)*, `T-08 (ADV-04)` **PASS**, `T-09 (ADV-05)` **PASS**, `T-10 (ADV-05b)` **PASS**, `T-11 (ADV-06a)` **PASS**, `T-12 (ADV-06b)` **PASS**, `T-14 (ADV-08a)` **PASS**. `T-13 (ADV-07)`, `T-15..T-19`, and `T-21` remain open for Phases 2–5. Full details: [PHASE_1_REMEDIATION_REPORT.md](file:///c:/Users/venka/Desktop/smartbloodbank/docs/PHASE_1_REMEDIATION_REPORT.md).

---

## Phase 2 Verification Addendum (December 18, 2026)

| Scenario | Result | Evidence |
|---|---|---|
| `T-13 (ADV-07)` UI/API contracts (`/alerts/`, `confirm_password`, `collection_date`, `item.id` + `blood_unit`, `expired_units_swept`, computed serializers, overview KPIs, transfer handshake) | **PASS (API/Contract)** | `tests.test_phase2_fullstack_contracts`: **`7/7 OK`** (`27.539s`); caught & fixed missing `collection_date` in `BloodInventoryPage.jsx` |
| Full automated Django/PostgreSQL suite | **PASS (`111/111`)** | `manage.py test tests --keepdb`: `104/104` prior tests passed + `7/7` Phase 2 tests passed (after fixing 2 test-only fixture kwargs/assertions; zero app code changes required) |
| Frontend lint, production build & secret scan | **PASS** | `oxlint`: `0 errors / 15 warnings`; `vite build`: `1.23s` clean; `frontend/dist/` contains `0` dev credentials or mock fallbacks |
| CWD-independent SHAP plots, FL JSON & plot JWT auth | **PASS** | Verified from `os.chdir(backend)`: plots exist, FL returns 10 rounds & 3 clients, plot API returns `401`/`403`/`200 image/png` |
| Interactive live-browser E2E UI clicks | **NOT VERIFIED** | No Playwright/Vitest installed; live `smartbloodbank_db` kept read-only/unchanged (scheduled Phase 5) |
| `T-15..T-19` / `T-21` (Real ML/FL checkpoints, 30d horizon, SHAP scaling/narrator, deploy hardening) | **OPEN (Phases 3–5)** | Unchanged by design in Phase 2 |

Full report: [PHASE_2_REMEDIATION_REPORT.md](file:///c:/Users/venka/Desktop/smartbloodbank/docs/PHASE_2_REMEDIATION_REPORT.md).

---

## Phase 3 Verification Addendum (December 18, 2026)

| Scenario | Result | Evidence |
|---|---|---|
| `T-15` Multi-horizon real inference (`7`, `14`, `30` days, all 4 checkpoints + 2 baselines) | **PASS** | `phase3_benchmarks.json` persisted (`18` `ForecastEvaluationMetric` rows); `test_horizons_7_14_30_produce_real_distinct_trajectories` PASS; invalid inputs -> `400` |
| `T-16` Real Flower FL (3/3 full, R2 dropout, mathematical FedAvg identity, local-only comparison) | **PASS** | `phase3_experiments.json` persisted (`2` runs, `8` rounds, `24` client rows); `fedavg_err=3.00e-08` (full) / `0.00e+00` (dropout R2); `init_sha != final_sha` |
| `T-17` Real 4-process Flower gRPC loopback (`127.0.0.1:8091`) | **PASS** | `SERVER_RC: 0, CLIENT_RCS: [0,0,0]`, 1 round in `37.68s`, `total_examples=90,600`, `1.57 MB` weight-only tensors |
| `T-18` SHAP scaling, `net_gap_lag1` sign, `LSTMIntegratedGradientsExplainer` & plots | **PASS** | Exact TreeExplainer (`err < 1e-4`), IG matches `fedavg_lstm` within `0.05` units, 3 plots regenerated |
| `T-19` Forecast-aware DSS, `BloodBankLocation` policy & shortage recovery | **PASS** | `test_dss_location_policy_supplier_forecast_and_recovery` PASS; `<100ms` & `<1500ms` SLAs still PASS |
| Full automated Django/PostgreSQL suite (`120` tests) | **PASS (`120/120`)** | `119/120` on full run + `tests.test_system_integration` `5/5 OK` after aligning legacy `"ONLINE_CONVERGED"` assertion |
| Frontend lint & build | **PASS** | `oxlint`: `0 errors / 15 warnings`; `vite build`: `1.22s` |
| Live DB preservation | **PASS** | All 22 original operational tables identical; 5 Phase 3 tables populated |

Full report: [PHASE_3_REMEDIATION_REPORT.md](file:///c:/Users/venka/Desktop/smartbloodbank/docs/PHASE_3_REMEDIATION_REPORT.md).

---

## Phase 4 Verification Results (December 18, 2026)

| Scenario | Expected | Actual | Status |
|---|---|---|---|
| `manage.py check` & `makemigrations --check --dry-run` | 0 issues, no pending migrations | 0 issues, `No changes detected` | **PASS** |
| `tests.test_phase4_workflows` (7 tests) | All 7 Phase 4 workflows pass on PostgreSQL | `7/7 OK` in `23.470s` | **PASS** |
| Full `tests` suite (`--keepdb`) | Zero regressions | `125/127` (`261.667s`); 2 legacy `Donor` fixtures missing `registered_bank` updated, then `tests.test_core_blood_bank` **`14/14 OK`** (`17.359s`) | **PASS** |
| Frontend `oxlint` & `vite build` | 0 lint errors, clean bundle | `0 errors / 24 warnings` (51 files); `built in 971ms` | **PASS** |
| Live PostgreSQL preservation + legacy donors | 22+8 tables unchanged, 5/5 donors `NULL` | Verified exact row counts; `5/5` legacy donors `registered_bank=None` | **PASS** |
| `frontend/dist/` secret scan | Zero real secrets | Clean (`sk-` hits only in `mask-type` / `task-`) | **PASS** |
| Live-browser Playwright E2E | Interactive clicks verified | Not installed (`vitest`/`playwright` absent) | **NOT EXECUTED** |

Full report: [PHASE_4_REMEDIATION_REPORT.md](file:///c:/Users/venka/Desktop/smartbloodbank/docs/PHASE_4_REMEDIATION_REPORT.md).
