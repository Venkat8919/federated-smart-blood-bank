# Priority-Based Project Gap Analysis: Federated Smart Blood Bank

**Audit Date:** December 18, 2026  
**Source of Findings:** Direct source audit + 96-test suite + `audit_probe.py` + `ADV-01..ADV-08` adversarial verification

All gaps are grouped into **CRITICAL**, **HIGH**, **MEDIUM**, and **LOW** priority tiers with exact impacted files and dependencies.

---

## CRITICAL Gaps (Must Fix Immediately — Security, Clinical Safety, Broken Core Logic)

### GAP-C01: Public Self-Registration Privilege Escalation
- **Affected Module:** A. Auth & Users (`AUTH-02`)
- **Problem:** `UserRegistrationSerializer` blocks only `SYSTEM_ADMIN`/`SUPER_ADMIN`/`BANK_ADMIN`, allowing unauthenticated callers to register as `BANK_STAFF`, `LAB_TECH`, or `HOSPITAL_STAFF` bound to any `blood_bank`/`hospital` UUID (`ADV-01`: HTTP 201).
- **Why It Matters:** Complete authentication boundary bypass; any external attacker gains clinical staff access to any blood bank.
- **Recommended Solution:** Force public self-registration role to `UserRole.DONOR` only, ignore/reject `blood_bank` & `hospital` for non-admin callers, and require `SYSTEM_ADMIN`/`BANK_ADMIN` invite endpoints for staff accounts.
- **Files:** `backend/users/serializers.py`, `backend/users/views.py`, `frontend/src/pages/RegisterPage.jsx`.
- **Dependencies:** None (immediate blocker).

### GAP-C02: Unauthenticated Password Reset Token Leak (Full Account Takeover)
- **Affected Module:** A. Auth & Users (`AUTH-05`)
- **Problem:** `PasswordResetRequestView` unconditionally returns live `uidb64` and `token` in the HTTP 200 JSON body without sending email or checking `DEBUG` (`ADV-02`: `SYSTEM_ADMIN` account hijacked with `"password"`). Also enumerates valid emails.
- **Why It Matters:** Immediate full takeover of every account including `SYSTEM_ADMIN`.
- **Recommended Solution:** Deliver reset links strictly via Django email backend, never return tokens in API responses, return a uniform generic 200 message regardless of email existence, and rate-limit the endpoint.
- **Files:** `backend/users/views.py`, `backend/users/serializers.py`, `backend/config/settings.py` (email backend).
- **Dependencies:** Email backend configuration (console backend in dev, SMTP in staging/prod).

### GAP-C03: Missing Role Guards & Cross-Bank Multi-Tenant Isolation Across ViewSets
- **Affected Module:** A/C/D/E/I/J/L (`AUTH-09`, `DON-01`, `FAC-02`, `REQ-01`, `SHR-01`, `SHR-07`, `SEC-01`)
- **Problem:** Only `UserViewSet` scopes records by facility. `DonorViewSet`, `HospitalViewSet`, `DonationCampViewSet`, `ShortageReportViewSet`, `SurplusListingViewSet`, `BloodBankLocationViewSet`, `BloodTransferViewSet`, `SystemAlertViewSet` use bare `IsAuthenticated`. `ADV-03b` proved a `DONOR` can read all donors & `patient_token`s, patch/delete donors, create hospitals, camps, shortages, alerts, and transfers (`status="DELIVERED_VERIFIED"`). `ADV-04`/`05` proved Bank A can approve Bank B's transfers and transition Bank B's blood units.
- **Why It Matters:** Violates HIPAA/GDPR/multi-tenant data isolation (FR-01.3) and clinical authority.
- **Recommended Solution:** Create a `TenantScopedQuerysetMixin` and strict per-ViewSet role permission classes; restrict `BloodTransferViewSet` actions to the owning bank (`supplying_bank` for approve/reject/package/dispatch; `requesting_bank` for confirm/verify_arrival; either party for cancel); restrict `DonorViewSet` to `IsBankStaff` (+ dedicated donor self-endpoint); change DRF global default to `IsAuthenticated`.
- **Files:** `backend/common/permissions.py`, `backend/hospitals/views.py`, `backend/donors/views.py`, `backend/donations/views.py`, `backend/inventory/views.py`, `backend/blood_requests/views.py`, `backend/blood_transfers/views.py`, `backend/notifications/views.py`, `backend/analytics/views.py`, `backend/config/settings.py`.
- **Dependencies:** None (core security architecture).

### GAP-C04: Blood Unit Quarantine & Lifecycle State-Machine Bypass
- **Affected Module:** C. Inventory (`INV-01`, `INV-02`)
- **Problem:** `BloodUnitViewSet.perform_create()` skips `InventoryService.create_blood_unit()`, letting callers create `AVAILABLE` units with no TTI test (`ADV-05b`: HTTP 201). `InventoryService.transition_status()` allows `DISCARDED_BIOHAZARD -> AVAILABLE` (`ADV-05`: HTTP 200).
- **Why It Matters:** Untested or biohazard-discarded blood could enter allocatable inventory and reach a patient.
- **Recommended Solution:** Route unit creation through `InventoryService.create_blood_unit()` (forcing `QUARANTINE` and read-only `status` on create serializer); enforce an explicit `ALLOWED_TRANSITIONS` dict in `transition_status()`; forbid exiting terminal states (`EXPIRED`, `DISCARDED_BIOHAZARD`, `ISSUED_PATIENT`, `TRANSFERRED`) without dual-authorized override logs (NFR-02.2).
- **Files:** `backend/inventory/services.py`, `backend/inventory/views.py`, `backend/inventory/serializers.py`.
- **Dependencies:** `GAP-C03` (cross-bank isolation).

### GAP-C05: Transfer Handshake State Machine & Double-Reservation Bugs
- **Affected Module:** J. Inter-Bank Sharing (`SHR-06`, `SHR-07`, `SHR-09`, `SHR-10`)
- **Problem:** `TransferRequest` is never locked with `select_for_update()` and actions lack precondition status checks. Calling `supplier_approve` twice reserves 2x units (`ADV-04`); `verify_and_complete_transfer` and `dispatch_transfer` and `cancel_transfer` are re-callable; `perform_create` bypasses `initiate_transfer()` and allows self-transfer & writable `status`/`units_approved`.
- **Why It Matters:** Duplicate unit reservation, corrupted inventory counts, self-transfer loops, re-admittance of rejected biohazard units.
- **Recommended Solution:** Lock `TransferRequest` with `select_for_update()` inside `@transaction.atomic` on every state transition; enforce strict preconditions (`REQUESTED -> SUPPLIER_APPROVED/REJECTED -> REQUESTER_CONFIRMED -> PACKAGED -> IN_TRANSIT -> DELIVERED_VERIFIED/REJECTED_ON_ARRIVAL`); block self-transfers; make workflow fields read-only in `BloodTransferSerializer`; route `POST` through `initiate_transfer()`.
- **Files:** `backend/blood_transfers/services.py`, `backend/blood_transfers/views.py`, `backend/blood_transfers/serializers.py`.
- **Dependencies:** `GAP-C03`.

### GAP-C06: Cold-Chain Validation Failure for Cryoprecipitate & Dispatch Temps
- **Affected Module:** J. Inter-Bank Sharing (`SHR-08`)
- **Problem:** `verify_and_complete_transfer()` (`services.py:752-759`) omits `ComponentType.CRYOPRECIPITATE`, falling into the PRBC `2–10°C` range (`ADV-08`: thawed Cryo at `+5.0°C` accepted as `DELIVERED_VERIFIED`). `dispatch_transfer()` accepts `-40°C..+40°C` for all components. `log_cold_chain_reading()` also omits Cryo. `TransferTrackingPage.jsx:221` hardcodes `"Zero Thermal Breaches Detected"`.
- **Why It Matters:** Direct patient safety hazard — thawed frozen products admitted as safe.
- **Recommended Solution:** Extract one shared `is_temp_in_range(component_code, temp)` helper covering PRBC/WB (`2–10°C`), Platelets (`20–24°C`), and FFP/Cryo (`<= -18°C`), enforce it at dispatch, telemetry, and arrival; display actual `is_cold_chain_breached` alerts in UI.
- **Files:** `backend/blood_transfers/services.py`, `frontend/src/pages/TransferTrackingPage.jsx`.
- **Dependencies:** None.

### GAP-C07: Concurrent Requisition Over-Allocation & Expired-Unit Rollback Bug
- **Affected Module:** C/E (`INV-03`, `INV-06`, `REQ-02`)
- **Problem:** `RequisitionService.allocate_unit_to_item()` (`services.py:80-145`) locks `BloodUnit` but **not** `RequisitionItem` (`ADV-06`: two threads concurrently allocated 2 units to a `units_requested=1` item with `units_allocated=1`). Also raises `ValidationError` inside `@transaction.atomic` after marking an expired unit `EXPIRED`, rolling back the expiry flag. Missing `locked_unit.blood_bank_id == item.requisition.target_blood_bank_id` check.
- **Why It Matters:** Over-allocation drains emergency stock and corrupts counts; expired units stay `AVAILABLE`.
- **Recommended Solution:** `select_for_update()` both `RequisitionItem` and `BloodUnit` in deterministic lock order; use `F("units_allocated") + 1` or locked save; mark expired units outside the failing atomic block (or return error result / commit expiry separately); validate matching `blood_bank_id`.
- **Files:** `backend/blood_requests/services.py`.
- **Dependencies:** None.

### GAP-C08: Silent Fake-Success Mock Fallbacks in Production API Wrappers
- **Affected Module:** K. Dashboards & All Frontend APIs (`DASH-04`)
- **Problem:** All 7 API wrappers (`ai.js`, `donors.js`, `hospitals.js`, `inventory.js`, `notifications.js`, `requisitions.js`, `transfers.js`) use `safeApiCall(..., fakeSuccessObj)` returning fabricated data / `{ success: true }` on network outages or HTTP >= 500.
- **Why It Matters:** In healthcare software, pretending a blood transfer, TTI test, or requisition succeeded when the server crashed is a severe patient safety defect and hides broken integrations during evaluation.
- **Recommended Solution:** Remove `safeApiCall` mock fallbacks from all writes (and reads in production); surface explicit `ErrorAlert` / retry / offline banner. Move fixtures strictly to tests/Storybook.
- **Files:** `frontend/src/api/client.js`, `ai.js`, `donors.js`, `hospitals.js`, `inventory.js`, `notifications.js`, `requisitions.js`, `transfers.js`.
- **Dependencies:** Fix live backend contract mismatches (`GAP-H01..H03`) first so pages render real data cleanly.

---

## HIGH Gaps (Missing Essential Features or Broken Integrations)

### GAP-H01: Broken Frontend-Backend URL & Schema Contracts (12 of 16 Pages)
- **Affected Modules:** A, B, C, D, E, I, J, K (`AUTH-04`, `FAC-01/02`, `INV-01/06`, `DON-04/05`, `REQ-01/02`, `DSS-04`, `SHR-01/02/05/06/11`, `DASH-01`)
- **Problem:** Verified live contract mismatches: `/notifications/` -> 404 (breaks Dashboard & Notifications); `password-change` sends `new_password_confirm` -> 400; `InterBankSharingPage` crashes on dict `.map()` & sends wrong shortage/transfer keys; `BloodRequestsPage` passes requisition ID instead of item ID -> 404 & wrong create payload; `BloodInventoryPage` sends wrong create keys & reads `expired_quarantined`/`tti_status`; `DonorManagementPage` expects missing `is_eligible`/`total_donations`; `DonationRecordsPage` sends `VOLUNTARY_CAMP` -> 400; `BloodBankManagementPage` sends `address` & crashes on `.toFixed()` string Decimal; `HospitalManagementPage` sends `trauma_level="LEVEL_1"` -> 400; `DashboardPage` hardcodes `176`/`142`/`81%`/`O- & AB-`.
- **Why It Matters:** The live React app cannot perform almost any real end-to-end CRUD or sharing workflow against PostgreSQL.
- **Recommended Solution:** Align every API wrapper and page with actual DRF serializers (or add matching serializer fields like `is_eligible`, `total_donations`, `expired_units_swept`, `tti_summary`), use real UUID dropdowns loaded from backend, and remove all hardcoded fallback values.
- **Files:** All 12 affected pages + `frontend/src/api/*.js` + `backend/donors/serializers.py`.
- **Dependencies:** `GAP-C08`.

### GAP-H02: Real ML/FL Checkpoints Not Connected to Django + Fabricated Forecast Curves
- **Affected Modules:** F, G, H, I (`ML-04/05/06/07`, `FL-03/08`, `DSS-01`, `XAI-04`)
- **Problem:** `DemandPredictionService` never loads LSTM, GRU, or `global_fedavg_lstm.pt`; serves XGBoost Day-1 multiplied by `1.5/0.95/0.97/0.94` (`ADV-08`); hardcodes MAE/RMSE/surge risk; repeats Day-7 for 30d; `BloodDemandPredictor` crashes on 30d (`[7,16]` vs `[30,16]`); `InventoryMonitoringService:149` references non-existent `bank.code` (mapping every bank to `BB-METRO-01`); relative paths fail from `backend/` CWD.
- **Why It Matters:** Undermines the core AI & Federated Learning research contribution of the project.
- **Recommended Solution:** Wire `BloodDemandPredictor` to load `global_fedavg_lstm.pt`, `gru_model.pt`, and `xgboost_model.pkl` via `settings.BASE_DIR.parent` absolute paths; train/add 14d & 30d horizons (or recursive rollout); compute real `model_comparison.json` metrics dynamically; add `BloodBank.code` mapping; fix GRU `hidden_dim` consistency (`48` vs `64`).
- **Files:** `backend/analytics/services.py`, `backend/inventory/monitoring.py`, `backend/hospitals/models.py`, `ml/models/inference.py`, `federated/clients/blood_bank_client.py`, `federated/server/server.py`.
- **Dependencies:** Align `DemandGRU` dimensions & retrain/verify checkpoints.

### GAP-H03: SHAP Scaling Bug, Wrong Model & 401 Plot Serving
- **Affected Module:** H. SHAP XAI (`XAI-02/03/04/05`)
- **Problem:** `explain_scenario()` assigns unscaled raw values (`5.0/8.0/7.0`, `elective_surgeries=10`) into StandardScaler-normalized columns; `narrator.py:221-227` inverts `net_gap_lag1` sign; plot `<img>` requests fail with 401; relative path fails from `backend/` CWD; explains XGBoost only, not LSTM/FL; ignores `?group=`.
- **Why It Matters:** Produces scientifically incorrect feature attributions and broken diagnostic images.
- **Recommended Solution:** Transform raw scenario overrides through `feature_scaler.pkl`; swap `pos_text`/`neg_text` for `net_gap_lag1`; fetch plot PNGs via authenticated Axios `blob` URL; resolve paths via `Path(__file__)`; either add PyTorch `GradientExplainer` for LSTM/FL or explicitly label TreeSHAP as XGBoost explainer.
- **Files:** `ml/explainability/shap_explainer.py`, `ml/explainability/narrator.py`, `backend/analytics/services.py`, `frontend/src/pages/ShapExplainabilityPage.jsx`, `frontend/src/api/ai.js`.
- **Dependencies:** `GAP-H02`.

### GAP-H04: Password Validation Bypass, Token Rotation Bug & Crash in `UserProfilePage`
- **Affected Module:** A. Auth & Users (`AUTH-03`, `AUTH-04`, `AUTH-06`, `AUTH-07`)
- **Problem:** `validate_password()` never called; `client.js` drops rotated refresh tokens; `UserProfilePage.jsx` renders dead `switchDemoRole` buttons that throw `TypeError`.
- **Why It Matters:** Weak passwords allowed, silent session loss after 1st refresh, broken profile page.
- **Recommended Solution:** Call `validate_password()` in registration/change/reset serializers; persist `res.data.refresh` in `client.js`; delete `switchDemoRole` block & hardcoded profile fallbacks; revoke refresh tokens on password change/reset.
- **Files:** `backend/users/serializers.py`, `backend/users/services.py`, `frontend/src/api/client.js`, `frontend/src/pages/UserProfilePage.jsx`.
- **Dependencies:** None.

### GAP-H05: Inter-Bank Sharing Missing Full UI Lifecycle, Demand-Adjusted Surplus & Exact-Match Priority
- **Affected Module:** J. Inter-Bank Sharing (`SHR-02/03/04/05/07/08/11`)
- **Problem:** `TransferTrackingPage` has no buttons for Supplier Approve, Reject, Requester Confirm, Package, Dispatch, Cancel, or Add Cold-Chain Telemetry; `supplier_authorize_and_reserve` skips transit-time expiry margin & exact-match ABO preference; `generate_transfer_recommendations` & `identify_surplus` ignore supplier 14-day demand/buffer and `BloodBankLocation` radius/max_transit/enabled; `calculate_tfi` uses dummy constants.
- **Why It Matters:** Key novelty feature cannot be demonstrated end-to-end or claim wastage prevention safely.
- **Recommended Solution:** Build full role-aware action buttons & telemetry form in `TransferTrackingPage`; unify 5-factor TFI (adding `S_cold`); subtract supplier 14d forecast + safety buffer before listing surplus; enforce transit+12h margin & exact-match-first ordering in reservation; honor `BloodBankLocation` flags.
- **Files:** `backend/blood_transfers/services.py`, `frontend/src/api/transfers.js`, `frontend/src/pages/TransferTrackingPage.jsx`, `frontend/src/pages/InterBankSharingPage.jsx`.
- **Dependencies:** `GAP-C05`, `GAP-C06`, `GAP-H02`.

### GAP-H06: Missing Clinical Workflows & UI Modules (TTI, Screening, Camps, Admin RBAC, Donor Portal, Requisition Lifecycle)
- **Affected Modules:** A, B, C, D, E, K (`FAC-03`, `INV-07/09`, `DON-02/03/06`, `REQ-03/04`, `DASH-02`)
- **Problem:** Zero UI for TTI screening, unit transitions/discards, audit logs, health screenings, donation camps, storage units, bank locations, user/role management, password reset, donor self-service portal, or analytics/reports export. Backend lacks requisition `CROSS_MATCHING`/dispatch/complete/cancel endpoints, `CrossMatchLog`, sibling component biohazard discard, and confirmed-positive donor permanent deferral.
- **Why It Matters:** Major functional requirements from `PROJECT_REQUIREMENTS.md` (FR-03..FR-06, FR-12) remain incomplete.
- **Recommended Solution:** Implement missing backend endpoints/rules (`DonationService` eligibility enforcement, sibling discard, donor deferral, `CrossMatchLog` + issue/dispatch/cancel), then add focused React pages/tabs guarded by RBAC.
- **Files:** `backend/donors/*`, `backend/donations/*`, `backend/inventory/*`, `backend/blood_requests/*`, `backend/analytics/*`, new React pages under `frontend/src/pages/`.
- **Dependencies:** `GAP-C03`, `GAP-C04`, `GAP-C07`.

### GAP-H07: Missing Production Security Hardening, Dependencies & Deployment Stack
- **Affected Module:** L. Security & QA (`SEC-02`, `SEC-03`, `SEC-08`)
- **Problem:** `requirements.txt` comments out `psycopg2-binary`, `torch`, `xgboost`, `shap`, `flwr`, `celery`, `redis`; zero Dockerfile, Compose, Nginx TLS 1.3, Celery Beat, CI workflow, or backup configs; `check --deploy` emits 6 warnings; no rate limiting; plaintext seed password in `LoginPage.jsx`.
- **Why It Matters:** Not reproducible cleanly from `pip install -r requirements.txt` and unsafe for staging/public deployment.
- **Recommended Solution:** Pin reproducible `requirements.txt` (or split `base`/`ml`/`fl`); add `settings_prod.py` resolving all 6 deploy warnings; add DRF throttling; add Docker Compose (Django, Postgres, Redis, Celery worker/beat, Flower, Nginx TLS) + GitHub Actions CI.
- **Files:** `requirements.txt`, `backend/config/settings.py`, `LoginPage.jsx`, new `docker-compose.yml`, `Dockerfile`, `.github/workflows/ci.yml`.
- **Dependencies:** None.

### GAP-H08: Research-Grade FL Hardening & Real-DB Integration (IEEE Publication Readiness)
- **Affected Module:** F/G (`ML-08`, `FL-03/04/05/07/08`)
- **Problem:** FL runs in-process on globally scaled synthetic CSVs with `failures=[]`, no `DemandForecast`/`FLSession`/`FLTrainingRound`/`FLModelVersion` DB models, no real PostgreSQL extraction, no multi-process gRPC fault tolerance test, no `FedProx`, no `DP-SGD` (`opacus`), no `SecAgg+`, no `mTLS`. Documentation falsely reports `12.18%` WAPE instead of actual `41.67%`.
- **Why It Matters:** IEEE reviewers will reject claims of privacy-preserving real-world federated learning without accurate metrics, non-IID/dropout experiments, local scaling, and explicit DP/SecAgg implementation (or honest scoping).
- **Recommended Solution:** (1) Fix global-scaler leakage by fitting per-client scalers; (2) test real multi-process gRPC FL with simulated client dropouts; (3) implement `FedProx` comparison & optional `Opacus` DP-SGD privacy-utility curve; (4) add DB models for `DemandForecast` & FL runs; (5) correct every number in the IEEE paper.
- **Files:** `federated/*`, `ml/preprocessing/*`, `backend/analytics/models.py`, IEEE `.docx` paper & docs.
- **Dependencies:** `GAP-H02`.

---

## MEDIUM Gaps

| Gap ID | Module | Issue Summary | Recommended Fix | Likely Files |
|---|---|---|---|---|
| **GAP-M01** | F. ML | Minor pre-split imputation (`ffill`/`bfill`/median) in `pipeline.py:30-41`; dataset length inconsistency (`123k` disk vs `82.6k` test) | Fit imputation stats strictly on train split; parameterize & document canonical dataset build | `ml/preprocessing/pipeline.py`, `tests/test_ml_dataset.py` |
| **GAP-M02** | C. Inventory | Live DB has **6** `BloodComponentType` rows (expected 5) and leftover test accounts (`bench_admin_*`, `donor_audit`) | Audit & clean duplicate/extra seed records via migration or admin review (never blindly delete) | Live DB inspection, `seed_blood_bank_data.py` |
| **GAP-M03** | C. Inventory | `BloodType` seed plasma compatibility omits Rh-cross donors (`A+`, `AB+` for `A-`) vs `PLASMA_COMPATIBLE_DONORS` | Align `seed_blood_bank_data.py` plasma lists with Rh-independent plasma transfusion rules | `backend/inventory/management/commands/seed_blood_bank_data.py` |
| **GAP-M04** | D. Donors | `HealthScreening` uses float `MinValueValidator(45.0)`/`(12.0)` (DRF warnings + prevents logging deferred low-Hb/weight donors) | Use `Decimal` validators or allow recording failing vitals while computing `is_eligible=False` | `backend/donors/models.py`, `backend/donors/serializers.py` |
| **GAP-M05** | I. DSS | `InventoryMonitoringService` uses uniform `10/5/5d` thresholds, never deactivates resolved shortages, and holds DB tx open during ML | Use FR-10.2 coverage thresholds; run ML outside `@transaction.atomic`; deactivate recovered shortages/surpluses | `backend/inventory/monitoring.py` |
| **GAP-M06** | L. QA | Unhandled `ProtectedError`/`ValidationError`/`ValueError` return HTTP 500 on linked Donor deletes, invalid UUIDs, or non-float temps | Add centralized DRF exception handler & serializer validation on query/body params | `backend/config/settings.py`, `backend/common/exceptions.py`, views |
| **GAP-M07** | L. QA | No code coverage measurement (`coverage` missing), zero Vitest/Playwright E2E tests, empty per-app `tests.py`, no ADV regression tests | Install `coverage.py`; add regression tests for `ADV-01..08`, Vitest & Playwright E2E suite | `tests/`, `frontend/` |
| **GAP-M08** | A/C | `UserRoleAudit` & `InventoryAuditLog` lack IP address recording and model-level append-only immutability (`save`/`delete` override) | Add `ip_address` field and block update/delete in model methods | `backend/users/models.py`, `backend/inventory/models.py` |
| **GAP-M09** | G/K | `FederatedLearningPage` omits `BB-APEX-03` loss curve, mislabels Huber as `"MSE Loss"`, hardcodes `"Flower Server Online"`, no round trigger | Plot all 3 banks, fix label, display communication MB + SHA-256 + real status | `frontend/src/pages/FederatedLearningPage.jsx` |

---

## LOW Gaps

| Gap ID | Module | Issue Summary | Recommended Fix | Likely Files |
|---|---|---|---|---|
| **GAP-L01** | L. Docs | Docs contradict code (`Bi-LSTM` vs `LSTM`, `12.18%` vs `41.67%` WAPE, `Grade A`, `100% schema alignment`, `admin_apex` label `"Metro Central"`) | Synchronize README, architecture docs, audit reports, and `LoginPage` labels with ground truth | `docs/*.md`, `README.md`, `Federated_Smart_Blood_Bank_IEEE_*.docx` |
| **GAP-L02** | Frontend | 105 `oxlint` warnings (unused imports, `set-state-in-effect`), unused `VITE_API_BASE_URL` env mismatch vs `VITE_API_URL`, unused `StandardResultsSetPagination` | Clean lint warnings, align `.env` var name, apply `StandardResultsSetPagination` | `frontend/src/*`, `frontend/src/api/client.js`, `.env.example`, `backend/config/settings.py` |
| **GAP-L03** | C/E/J | Missing CSV/PDF report exports, `TransferMetric` / `InventoryAuditSummary` daily rollup command, `WCAG 2.1 AA` accessibility audit | Add management command/Celery task for rollups + export endpoints + aria/contrast pass | `backend/analytics/*`, `frontend/src/pages/*` |
| **GAP-L04** | Frontend | Missing WB & Cryo component options in dropdowns/filters across Inventory, Sharing, Requisitions; missing DSS disclaimer on Dashboard | Populate component dropdowns dynamically from `/api/v1/components/`; add disclaimer banner | `frontend/src/pages/*` |
| **GAP-L05** | Repo | Untracked `scratch/` directory containing helper scripts (`build_paper.py`, `independent_performance_benchmark.py`) | Move durable scripts to `scripts/` and keep `.gitignore` clean | `scratch/`, `.gitignore` |

---

## Phase 1 Remediation Status Addendum (December 18, 2026)

| Gap ID | Phase 1 Outcome | Evidence / Notes |
|---|---|---|
| **GAP-C01** | **FIXED** | `UserRegistrationSerializer` restricts public signup to un-affiliated `DONOR` + enforces `validate_password()`; `RegisterPage.jsx` aligned (`test_adv_01` PASS). |
| **GAP-C02** | **FIXED** | `PasswordResetRequestView` sends tokens via `send_mail()`, never discloses tokens in HTTP JSON, eliminates email enumeration; refresh tokens revoked on reset/change (`test_adv_02` + `test_07` PASS). |
| **GAP-C03** | **PARTIALLY FIXED** | Global `IsAuthenticated` default + strict RBAC & bank/hospital scoping across all clinical/admin/analytics ViewSets (`test_adv_03` & `test_adv_03b` PASS). `Donor` model still lacks `registered_bank` FK (migration deferred). |
| **GAP-C04** | **FIXED** | Mandatory `QUARANTINE` intake, `ALLOWED_UNIT_TRANSITIONS`, terminal-state lock, TTI clearance gate, sibling auto-discard, donor deferral, idempotent `DiscardLog` (`test_adv_05` PASS). |
| **GAP-C05** | **FIXED** | Strict dual-party ownership, read-only serializer fields, `initiate_transfer()` routing, `select_for_update(of=("self",))`, state guards, transit+12h margin & exact-match-first (`test_adv_04` PASS). |
| **GAP-C06** | **FIXED** | Shared `COLD_CHAIN_TRANSIT_RANGES` & fail-closed `is_cold_chain_temp_valid()` covering all 5 components incl. Cryo `<= -18°C` across dispatch/telemetry/arrival/UI (`test_adv_08a` PASS). |
| **GAP-C07** | **FIXED** | Independent committed expiry update + dual `select_for_update(of=("self",))` locks (`RequisitionItem` then `BloodUnit`) + matching `blood_bank_id` check (`test_adv_06` PASS). |
| **GAP-H04** | **PARTIALLY FIXED** | `validate_password()` & token revocation + `auth.js` `confirm_password` fixed. `client.js` rotated refresh persistence & `UserProfilePage.jsx` dead `switchDemoRole` buttons remain open for Phase 2. |
| **GAP-M06** | **FIXED (core handlers)** | Added `backend/common/exceptions.py` (`ProtectedError`→409, `DjangoValidationError`→400, `DjangoPermissionDenied`→403) and UUID/int/float validation in modified views. |
| **GAP-C08, H01–H03, H05–H06, M01–M05, M07–M09, L01–L05** | **OPEN** | Scheduled for Phases 2–5. See [PHASE_1_REMEDIATION_REPORT.md](file:///c:/Users/venka/Desktop/smartbloodbank/docs/PHASE_1_REMEDIATION_REPORT.md). |

### Phase 2 Remediation Addendum (December 18, 2026)

| Gap ID | Post-Phase 2 Status | Notes |
|---|---|---|
| **GAP-C08** (Silent `safeApiCall` mock fallbacks) | **FIXED** | Removed `safeApiCall` and all mock fallback imports across `client.js` and all 7 API wrappers; verified zero references in `src/` and `dist/`. |
| **GAP-H01** (Broken React pages & API contracts) | **FIXED** | All 16 React pages repaired & verified against backend serializers/URLs (`collection_date`, `/alerts/`, `item.id` + `blood_unit`, `expired_units_swept`, computed Donor/Donation/Bank/Hospital fields, real Dashboard KPIs). |
| **GAP-H02** (Inter-Bank Sharing UI handshake) | **FIXED** | Full dual-party UI workflow added (`InterBankSharingPage` + `TransferTrackingPage`), including `REJECTED_ON_ARRIVAL` breach alert and `approvals` audit chain. |
| **GAP-H04** (Auth refresh rotation & `switchDemoRole`) | **FIXED** | Single-flight refresh rotation persists `res.data.refresh` in `client.js`; `switchDemoRole` removed from `UserProfilePage.jsx`; dev creds stripped from `dist/`. |
| **GAP-H06** (SHAP plot auth, CWD paths, `?group=` param) | **FIXED** | `REPO_ROOT` fixes `backend/` CWD lookup; frontend fetches PNG via JWT Bearer blob URL; `?group=` normalized; axiom badge bound to `efficiency_axiom_verified`. |
| **Remaining Gaps (Phases 3–5)** | **OPEN** | ML/FL/SHAP model wiring (`ML-04/06/08`, `FL-03/04/05/07`, `XAI-02/04`), DSS depth (`DSS-01/02/03`), missing admin/sub-page UIs (`AUTH-05/09`, `FAC-03`, `INV-02/07/09`, `DON-02/03/06`, `REQ-03`, `DASH-02`), `Donor.registered_bank` FK, production deploy hardening, Playwright E2E, coverage >=85%, and IEEE paper reconciliation. See [PHASE_2_REMEDIATION_REPORT.md](file:///c:/Users/venka/Desktop/smartbloodbank/docs/PHASE_2_REMEDIATION_REPORT.md). |

### Phase 3 Remediation Addendum (December 18, 2026)

| Gap Area | Post-Phase 3 Status | Notes |
|---|---|---|
| Real ML checkpoint serving & 14/30d rollout (`ML-01/04/05/06/07`) | **FIXED** | `global_fedavg_lstm.pt`, `lstm_model.pt`, `gru_model.pt`, `xgboost_model.pkl` executed independently; iterative rollout fixed 30d crash; real MAE/RMSE/masked-MAPE/WAPE/R² benchmarked vs `MA-7` & `Naive Lag-1`. |
| Flower FL alignment, dropout & gRPC (`FL-01/02/03/05/08/09`) | **FIXED** | GRU `hidden_dim=48` aligned; `.copy()` added in `get_parameters()`; Round 2 dropout & real 4-process gRPC loopback verified; DB tracking persisted. |
| SHAP scaling, `net_gap_lag1` sign & FL explainer (`XAI-02/03/04/05`) | **FIXED** | `feature_scaler.pkl` scaling enforced; `net_gap_lag1` sign & narrator fixed; `LSTMIntegratedGradientsExplainer` added; 3 plots regenerated. |
| Forecast-aware DSS (`DSS-01/02`) | **FIXED** | `bank.code` fixed; real `fedavg_lstm` wired; `BloodBankLocation` & supplier forecasted demand honored; resolved shortages deactivated; `DSSRecommendationRecord` persisted. |
| Remaining Open Gaps (Phases 4–5) | **OPEN** | Live DB longitudinal consumption accumulation (`ML-08`, `FL-04`), formal DP-SGD/SecAgg/mTLS (`FL-07`), secondary clinical/admin UIs (`AUTH-05/09`, `FAC-03`, `INV-02/07/09`, `DON-02/03/06`, `REQ-03`, `DASH-02`), `Donor.registered_bank` FK, `DSS-03` email/Celery delivery, production hardening (`SEC-02/03/08`), coverage >=85% (`SEC-06`), Playwright E2E (`SEC-07`), and IEEE manuscript reconciliation (`SEC-09`). See [PHASE_3_REMEDIATION_REPORT.md](file:///c:/Users/venka/Desktop/smartbloodbank/docs/PHASE_3_REMEDIATION_REPORT.md). |

### Phase 4 Remediation Addendum (December 18, 2026)

| Gap Area | Post-Phase 4 Status | Notes |
|---|---|---|
| `Donor.registered_bank` FK & tenant isolation (`DON-01/02`) | **FIXED** | Additive nullable FK; 5/5 legacy donors preserved `NULL`; `assign-bank` workflow + cross-bank block (`403`). Full edit/deferral modal remains minor polish. |
| Donor Self-Service Portal & Appointments (`DON-03/06`) | **FIXED** | `DonorPortalPage`, `DonationAppointment` lifecycle, `ClinicalScreeningPage` (TTI 5-marker panel, screenings, camps, appointments). |
| Requisition Lifecycle & DSS Handoff (`REQ-03/04`) | **PARTIALLY FIXED / FIXED** | `APPROVED`/`IN_TRANSIT`/`REJECTED`, `approve`/`reject`/`dispatch`/`complete`/`cancel` + `RequisitionAuditEvent` + `shortage-recommendations`. Optional `CrossMatchLog` remains Phase 5. |
| Storage, Temp Excursions, Discard & Admin UI (`FAC-03`, `INV-07/09`, `AUTH-05/09`) | **FIXED** | `StorageTemperatureLog` + excursion alerting, `StorageManagementPage`, manual `discard`, `AdminManagementPage` (`set-active` + token revocation), `ForgotPasswordPage`/`ResetPasswordPage`. IP audit field open. |
| Notifications & Operational Reports (`DSS-03/04`, `DASH-02`, `SHR-02`) | **FIXED (internal/env-gated)** | `UserNotification` inbox + env-gated SMTP/SMS webhook (`INTERNAL_ONLY` default), 9 RBAC/bank-scoped reports + CSV export, forecast-adjusted `identify_surplus()`. |
| Remaining Open Gaps (Phase 5) | **OPEN** | `SEC-02` prod hardening (`settings_prod.py`, Docker/Nginx/TLS), `SEC-03` encryption at rest, `SEC-06` `coverage.py` >=85%, `SEC-07` Playwright E2E, `SEC-08` pinned `requirements.txt` & Celery Beat/Redis, `FL-04` live DB FL data, `FL-07` DP-SGD/SecAgg/mTLS, `SEC-09` IEEE manuscript reconciliation. See [PHASE_4_REMEDIATION_REPORT.md](file:///c:/Users/venka/Desktop/smartbloodbank/docs/PHASE_4_REMEDIATION_REPORT.md). |
