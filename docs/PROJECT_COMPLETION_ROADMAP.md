# Prioritized Project Completion Roadmap: Federated Smart Blood Bank

**Objective:** Move the **Federated Smart Blood Bank** from its independently audited state (**39.88% weighted overall completion**, **13/82 strictly fully implemented**) to a **secure, fully integrated, verified, capstone-ready & IEEE-publication-worthy** system.

---

## Target Readiness Milestones

```mermaid
flowchart LR
    NOW["Current Audited State\nOverall: 39.88% | Full: 13/82"] --> P0["Milestone 1: Security & Safety\n(Week 1–2) -> ~55%"]
    P0 --> P1["Milestone 2: Live Full-Stack Integration\n(Week 3–4) -> ~74%"]
    P1 --> P2["Milestone 3: Real ML / FL / SHAP Pipeline\n(Week 5–6) -> ~86%"]
    P2 --> P3["Milestone 4: Missing Workflows & Async\n(Week 7–8) -> ~94%"]
    P3 --> P4["Milestone 5: Testing, Deployment & IEEE\n(Week 9–10) -> ~100%"]
```

---

## Phase 1 — Security, Multi-Tenancy & Clinical Safety Blockers (Priority: P0, Weeks 1–2)

**Exit Criteria:** All 8 `CRITICAL` gaps (`GAP-C01`..`GAP-C08`) closed and verified by automated adversarial regression tests.

1. **Lock down Authentication (`GAP-C01`, `GAP-C02`, `GAP-H04`):**
   - Restrict `UserRegistrationSerializer` public signups strictly to `DONOR` (strip/reject `blood_bank` & `hospital` for non-admins).
   - Remove `uidb64`/`token` from `PasswordResetRequestView` HTTP response; wire email backend + uniform message.
   - Invoke `validate_password()` in registration, password change, and password reset serializers; blacklist existing refresh tokens on password change/reset.
   - Fix `client.js` refresh-token rotation (`localStorage.setItem('refresh_token', res.data.refresh)`).
   - Remove hardcoded `Password@123!` autofill from production builds (gate behind `import.meta.env.DEV` if needed).
2. **Enforce RBAC & Cross-Bank Multi-Tenancy (`GAP-C03`):**
   - Change `DEFAULT_PERMISSION_CLASSES` to `IsAuthenticated`.
   - Add `TenantScopedQuerysetMixin` across `hospitals`, `donors`, `donations`, `inventory`, `blood_requests`, `blood_transfers`, `notifications`, and `analytics` ViewSets.
   - Restrict `DonorViewSet`, `DonationCampViewSet`, `HospitalViewSet`, `ShortageReportViewSet`, `SurplusListingViewSet`, `BloodTransferViewSet`, `SystemAlertViewSet` writes to authorized roles (zero `DONOR` clinical mutation or PII leakage).
   - Enforce bank ownership on every transfer handshake action (`supplying_bank` for approve/reject/package/dispatch; `requesting_bank` for confirm/verify_arrival; either party for cancel).
   - Add centralized DRF exception handler (`ProtectedError` -> 409/400, invalid UUID/float -> 400).
3. **Harden Inventory, TTI & Requisition State Machines (`GAP-C04`, `GAP-C07`):**
   - Route `BloodUnitViewSet.perform_create` through `InventoryService.create_blood_unit()` (forcing `QUARANTINE`).
   - Add explicit `ALLOWED_TRANSITIONS` state machine + block exiting terminal states without dual-verified override.
   - Fix `RequisitionService.allocate_unit_to_item()` to lock **both** `RequisitionItem` and `BloodUnit`, verify matching `blood_bank_id`, and commit expired status cleanly without rollback.
   - Enhance `record_tti_panel()` to validate enums, handle duplicate reactive calls idempotently, auto-discard sibling components from the same `donation_record`, and permanently defer donors on confirmed-positive results.
4. **Harden Inter-Bank Blood Sharing & Cold-Chain (`GAP-C05`, `GAP-C06`):**
   - Lock `TransferRequest` with `select_for_update()` and enforce strict state transitions on every handshake method.
   - Route `POST /api/v1/transfers/` through `initiate_transfer()` and reject self-transfers + writable workflow fields.
   - Extract shared `is_temp_in_range(component_code, temp)` covering **all 5 components** including `CRYOPRECIPITATE` (`<= -18°C`) at dispatch, telemetry, and arrival.
   - Enforce transit + safety-buffer expiry margin and exact-match-first ABO preference inside `supplier_authorize_and_reserve()`.
5. **Convert `ADV-01..ADV-08` into permanent tests** inside `tests/test_audit_security_permissions.py`, `tests/test_audit_concurrency_inventory.py`, and `tests/test_inter_bank_sharing.py`.

---

## Phase 2 — Full-Stack Contract Repair & Mock Removal (Priority: P1, Weeks 3–4)

**Exit Criteria:** Every single one of the 16 React pages executes real CRUD against PostgreSQL with zero 404/400/401/crash and zero silent mock fallbacks.

1. **Remove `safeApiCall` fake-success mock fallbacks (`GAP-C08`)** from all 7 API wrappers; display explicit `ErrorAlert` / retry UI.
2. **Fix Auth & Profile Pages (`GAP-H01`, `GAP-H04`):**
   - Fix `changePassword` payload (`confirm_password`) and `UserProfilePage.jsx` (remove `switchDemoRole` crash & hardcoded org details).
   - Update `RegisterPage.jsx` to default to `DONOR` (remove fake `"bb-001"` / `BANK_ADMIN` self-select).
   - Add Forgot Password / Reset Password pages.
3. **Fix Core Operations Pages (`GAP-H01`):**
   - `NotificationsPage` & `DashboardPage`: switch `/notifications/` -> `/alerts/`, wire `/analytics/overview/` & `/blood-inventory/`, delete all hardcoded numbers (`176`, `142`, `81%`, `O- & AB-`, etc.).
   - `BloodBankManagementPage`: align `address_line`/`state`/`postal_code`, `parseFloat` coordinates, remove hardcoded FL badges/weights.
   - `HospitalManagementPage`: align integer `trauma_level` (1–4) and `address_line`, fix filter values.
   - `DonorManagementPage`: expose `is_eligible` & `total_donations` on `DonorSerializer`; align contact fields.
   - `DonationRecordsPage`: add `allowedRoles`, wire `DonationService.process_phlebotomy_intake()`, fix `donation_type` choices, load DIN/bank fields, display real TTI status (never hardcode `"Certified Cleared"`).
   - `BloodInventoryPage`: dynamic component/bank/donation selects, fix sweep toast (`expired_units_swept`), render real `tti_test` verdict.
   - `BloodRequestsPage`: create requisition + line items properly, pass `RequisitionItem.id` (not `BloodRequisition.id`) to `allocate_unit`.
4. **Complete Inter-Bank Sharing UI (`GAP-H05`):**
   - Fix `InterBankSharingPage` (unwrap `response.recommendations`, fix `scores.composite_tfi` / `eligible_units_available` / `available_quantity` / `urgency` / `units_needed` / `clinical_reason` / UUID dropdowns).
   - Build full role-aware lifecycle controls in `TransferTrackingPage`: Supplier Approve/Reject, Requester Confirm, Package, Dispatch, Cancel, Cold-Chain Telemetry logging, Verify Arrival (`inspection_notes`), real thermal-breach alert badges, valid status filter options.
5. **Fix SHAP Plot Auth & Deep Link (`GAP-H03`):**
   - Fetch plot PNGs via authenticated Axios `blob` URL (fixes `401` on `<img>`).
   - Wire `useSearchParams()` for `?group=...` deep links and bind efficiency badge to `efficiency_axiom_verified`.

---

## Phase 3 — Real ML, Federated Learning & SHAP Integrity (Priority: P1, Weeks 5–6)

**Exit Criteria:** Backend serves real checkpoints across all horizons with zero fabricated curves, reproducible FL runs, and scientifically accurate SHAP attributions.

1. **Unify Paths & Model Architectures (`GAP-H02`):**
   - Resolve all ML/FL/SHAP file paths relative to `settings.BASE_DIR.parent` (eliminate CWD dependency).
   - Align `DemandGRU` `hidden_dim` between `federated/` and `ml/models/inference.py` (standardize on `48` or `64` and retrain).
   - Either implement real bidirectional LSTM (`bidirectional=True`) or rename all UI/doc references to unidirectional **2-layer LSTM**.
2. **Real Backend Inference Serving (`GAP-H02`, `ML-04/05/06/08`):**
   - Wire `DemandPredictionService` to `BloodDemandPredictor` loading `global_fedavg_lstm.pt`, `gru_model.pt`, and `xgboost_model.pkl` (no fabricated `0.95/0.97/0.94` multipliers or hardcoded MAE/RMSE!).
   - Train 14-day & 30-day multi-step checkpoints (or implement true iterative rollout) and wire `selectedHorizon` query parameter in `DemandPredictionPage`.
   - Fix `InventoryMonitoringService` (`bank.code` mapping, FR-10.2 time-based coverage thresholds, deactivate resolved shortages/surpluses, move ML calls outside `@transaction.atomic`).
   - Add `DemandForecast` & `SHAPExplanation` PostgreSQL models + daily consumption aggregation command (plus < 30-day cold-start demographic heuristic).
3. **Fix SHAP Scientific Accuracy (`GAP-H03`):**
   - Scale scenario perturbation overrides via `feature_scaler.pkl` before calling `TreeExplainer`.
   - Fix inverted `net_gap_lag1` text in `narrator.py:221-227`.
   - Add `GradientExplainer` / `DeepExplainer` for PyTorch LSTM / FedAvg global model (or clearly distinguish XGBoost TreeSHAP vs LSTM forecasts).
4. **Upgrade Federated Learning & DSS Coupling (`GAP-H05`, `GAP-H08`):**
   - Fit scalers **locally per client** (remove global pre-partition scaling leakage) and fix pre-split imputation in `pipeline.py`.
   - Add `FLSession`, `FLTrainingRound`, `FLClientParticipation`, `FLModelVersion` DB models; expose real status, all 3 client curves (`BB-APEX-03` included), Huber loss label, communication MB, and SHA-256 hash in `FederatedLearningPage`.
   - Subtract supplier's **14-day predicted demand + safety buffer** in `identify_surplus` and `generate_transfer_recommendations`; honor `BloodBankLocation` flags (`service_radius_km`, `max_transit_time_hours`, `is_interbank_sharing_enabled`); implement `S_cold` rating and remove dummy `calculate_tfi()` constants.
   - Run **real multi-process Flower gRPC** rounds (with simulated client dropout/stragglers) and evaluate **FedProx** vs **FedAvg** + optional **Opacus DP-SGD** privacy-utility trade-off curve for the IEEE paper.

---

## Phase 4 — Remaining Clinical Workflows, Async Jobs & Analytics (Priority: P2, Weeks 7–8)

1. **Missing Backend & UI Workflows (`GAP-H06`):**
   - TTI Lab Screening tab/form (`/tti-tests/`), unit status transitions, manual discard dialog, Audit/Discard log viewer.
   - Donor Health Screening & Donation Camp management UI; Donor edit/deferral UI + temporary deferral/age/112d eligibility rules.
   - **Donor Self-Service Portal** (own eligibility, donation history, upcoming camps).
   - Admin User/Role Management Console + `UserRoleAudit` viewer (with IP + append-only guards).
   - Storage Units & `BloodBankLocation` management UI.
   - Requisition `CrossMatchLog`, dispatch, issue-to-patient, completion & cancellation endpoints/UI + automatic shortage-to-transfer link.
2. **Async Scheduler & Alerting (`GAP-H07`, `GAP-M05`):**
   - Add `celery` + `redis` + Celery Beat jobs for periodic expiry sweeps, monitoring cycles, daily `InventoryAuditSummary` & `TransferMetric` rollups, and email/webhook alert dispatch.
3. **Analytics & Reports (`GAP-L03`):**
   - Populate `TransferMetric` (average transit time, cold-chain breaches, wastage prevented) and build downloadable CSV/PDF executive report views.

---

## Phase 5 — Verification, Production Hardening & IEEE Publication Readiness (Priority: P2/P3, Weeks 9–10)

1. **Reproducible Dependencies & Deployment (`GAP-H07`):**
   - Pin all Python dependencies (`psycopg2-binary`, `torch`, `xgboost`, `shap`, `flwr`, `celery`, `redis`, `opacus`, `coverage`) in `requirements.txt`.
   - Create `settings_prod.py` fixing all 6 `check --deploy` warnings, plus DRF throttling, `Dockerfile`, `docker-compose.yml` (with Nginx TLS 1.3 + pgcrypto/volume encryption notes + backup scripts), and GitHub Actions CI.
2. **Comprehensive QA & Coverage (`GAP-M07`, `GAP-L02`):**
   - Install `coverage.py`; hit **>= 85% coverage** on critical business logic (inventory, compatibility, transfers, auth/RBAC).
   - Add Vitest component/API-contract tests + Playwright E2E tests running against live Django + PostgreSQL.
   - Resolve all 105 `oxlint` warnings; align `VITE_API_URL` / `VITE_API_BASE_URL`; clean up duplicate 6th `BloodComponentType` row and leftover audit users.
3. **Documentation & IEEE Paper Reconciliation (`GAP-L01`):**
   - Regenerate **all** plots and benchmark tables from one pinned, reproducible experiment script (recording exact date range, seed, parameters, centralized vs FedAvg vs FedProx, DP-SGD ablation if included, and actual `WAPE` / `MAE` / `RMSE`).
   - Update `README.md`, `docs/*.md`, `Federated_Smart_Blood_Bank_IEEE_Final.docx` / `Revised.docx` to match exact verified code and metrics — **removing all inaccurate claims** (`12.18%` WAPE, `Bi-LSTM`, `Grade A production-ready`, `"zero mock"` where inaccurate) and transparently documenting limitations (synthetic EHR data, ABO/Rh scope vs minor antigens, SaMD compliance).

---

## Roadmap Progress Checkpoint (December 18, 2026)

| Phase | Status | Completion / Exit Evidence |
|---|---|---|
| **Phase 1: Security & Clinical Safety** | **DONE** | ADV-01..08a fixed (ADV-03b partial: `Donor.registered_bank` FK deferred); `104/104` tests PASS ([PHASE_1_REMEDIATION_REPORT.md](file:///c:/Users/venka/Desktop/smartbloodbank/docs/PHASE_1_REMEDIATION_REPORT.md)) |
| **Phase 2: Full-Stack Integration** | **DONE** | Zero mock fallbacks, all 16 React pages & API contracts aligned, JWT refresh rotation, protected SHAP blob plots, full Inter-Bank Sharing UI, `111/111` tests PASS, `oxlint` `0 errors / 15 warnings`, `vite build` clean, overall **`69.07%`** ([PHASE_2_REMEDIATION_REPORT.md](file:///c:/Users/venka/Desktop/smartbloodbank/docs/PHASE_2_REMEDIATION_REPORT.md)) |
| **Phase 3: ML, Federated Learning & SHAP Wiring** | **DONE** | Real checkpoints (`fedavg_lstm`, `lstm`, `gru`, `xgboost`) + iterative 14/30d rollout + 6-model benchmark JSON, Flower 3/3 + dropout + 4-process gRPC loopback (`SERVER_RC: 0, CLIENT_RCS: [0,0,0]`), SHAP scaling/`net_gap_lag1` fix + `LSTMIntegratedGradientsExplainer`, forecast-aware DSS, 8 new DB tables, **`120/120` tests PASS**, overall **`78.87%`** ([PHASE_3_REMEDIATION_REPORT.md](file:///c:/Users/venka/Desktop/smartbloodbank/docs/PHASE_3_REMEDIATION_REPORT.md)) |
| **Phase 4: Secondary Clinical UIs & DSS Depth** | **DONE** | Donor Portal & `registered_bank` FK (5/5 legacy NULL), complete Requisition lifecycle + audit + DSS handoff, Clinical/TTI/Camp/Appointment UI, Storage/Location + temp excursion alerts, Admin Console (`set-active` + token revocation) & Password Reset UI, `UserNotification` (env-gated email/SMS, default `INTERNAL_ONLY`), 9 RBAC reports + CSV exports, forecast-adjusted surplus; `7/7` Phase 4 + `125/127` full + `14/14` core (`127/127` passing), `oxlint` `0 errors / 24 warnings`, `vite build` `971ms`, overall **`87.26%`** ([PHASE_4_REMEDIATION_REPORT.md](file:///c:/Users/venka/Desktop/smartbloodbank/docs/PHASE_4_REMEDIATION_REPORT.md)) |
| **Phase 5: Production Hardening, QA & IEEE Paper** | **NOT STARTED** | Awaiting user approval (`settings_prod.py`, Docker/Nginx/TLS/Celery/Redis, pinned `requirements.txt`, `coverage.py` >=85%, Vitest/Playwright E2E, `CrossMatchLog`, `FL-04`, DP-SGD/SecAgg/mTLS, IEEE paper reconciliation) |
