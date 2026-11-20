# Engineering Roadmap & Phased Implementation Plan

**Project Name:** Federated Smart Blood Bank  
**Document Version:** 1.0.0  
**Target Architecture:** Distributed Django + React + PyTorch + Flower  
**Author:** Senior Software Architect & Technical Lead  

---

## 1. Roadmap Overview & Execution Strategy

The implementation plan is structured into seven sequential, logically gated phases. Each phase establishes a rigorous milestone that must pass automated unit/integration tests and clinical safety verifications before proceeding to subsequent dependent subsystems.

```mermaid
flowchart LR
    P1["Phase 1:\nCore Foundation & RBAC"] --> P2["Phase 2:\nInventory & Screening"]
    P2 --> P3["Phase 3:\nRequisitions & Alerts"]
    P3 --> P4["Phase 4:\nML Demand & SHAP"]
    P4 --> P5["Phase 5:\nFederated Learning"]
    P5 --> P6["Phase 6:\nInter-Bank Sharing DSS"]
    P6 --> P7["Phase 7:\nFrontend & Capstone Polish"]
```

---

## 2. Phased Breakdown

### Phase 1: Core Foundation, Multi-Tenant Domain & Authentication
- **Primary Goal:** Initialize backend project structure, PostgreSQL database, JWT authentication, and strict Role-Based Access Control (RBAC).
- **Key Tasks:**
  1. Initialize Django 5.x project with decoupled app modularity (`accounts`, `facilities`).
  2. Implement `CustomUser` extending `AbstractUser` with role enums (`SUPER_ADMIN`, `BANK_ADMIN`, `LAB_TECH`, `HOSPITAL_USER`, `DONOR`).
  3. Configure Django REST Framework with `djangorestframework-simplejwt` (access + refresh tokens).
  4. Create `facilities` models (`BloodBank`, `StorageUnit`, `Hospital`).
  5. Implement granular DRF permission classes (`IsBankStaff`, `IsBankAdmin`, `IsHospitalUser`).
  6. Configure Docker development environment (PostgreSQL 16, Redis 7).
- **Deliverables:**
  - Migrated PostgreSQL schema for accounts and facilities.
  - Functional JWT authentication endpoints (`/api/v1/auth/login/`, `/token/refresh/`, `/me/`).
  - Unit tests for RBAC permission boundary isolation.
- **Exit Gate:** 100% passing tests for authentication and role restrictions across tenant boundaries.

---

### Phase 2: Donor Management, Phlebotomy & Inventory Lifecycle
- **Primary Goal:** Build vein-to-fridge tracking: donor screening, phlebotomy records, infectious disease quarantine, and strict inventory state transitions.
- **Key Tasks:**
  1. Implement `donors` app (`Donor`, `HealthScreening`, `DonationRecord`).
  2. Build donor eligibility validator (56-day gap rule, hemoglobin $\ge 12.0$ g/dL, deferral checks).
  3. Implement `inventory` app (`BloodComponentType`, `BloodUnit`, `InfectiousTestRecord`, `DiscardLog`).
  4. Implement blood unit state machine (`COLLECTED` $\rightarrow$ `QUARANTINE` $\rightarrow$ `TESTED_SAFE` $\rightarrow$ `AVAILABLE` $\rightarrow$ `RESERVED` $\rightarrow$ `DISCARDED`).
  5. Auto-quarantine trigger: Any unit collected remains locked in `QUARANTINE` until all 5 TTI tests (HIV, HBV, HCV, Syphilis, Malaria) are certified `NON_REACTIVE`.
  6. Implement atomic discard protocol with tamper-evident audit logging.
- **Deliverables:**
  - Complete REST APIs for donor intake, screening, phlebotomy, and lab testing results.
  - Concurrency-safe unit state transition services using `select_for_update()`.
- **Exit Gate:** Automated test verifying that any reactive TTI test immediately marks the unit as `DISCARDED_BIOHAZARD` and prevents entry into `AVAILABLE` stock.

---

### Phase 3: Hospital Requisitions, Fulfillment & Safety Stock Alerting
- **Primary Goal:** Enable hospitals to submit digital requisitions and automate real-time inventory alerting.
- **Key Tasks:**
  1. Implement `requisitions` app (`BloodRequisition`, `RequisitionItem`, `FulfillmentLog`).
  2. Build allocation engine: Technician allocates available units to requisition items inside atomic transactions.
  3. Urgency prioritization: Sort requests by clinical urgency (`EMERGENCY_CODE_RED` > `URGENT` > `ROUTINE`).
  4. Implement `alerts` app (`SystemAlert`) with Celery Beat periodic tasks.
  5. Configure periodic task (every 4 hours) scanning inventory for imminent expirations (Platelets $< 48$h, PRBC $< 7$d) and critical stock shortages ($< 24$h buffer).
- **Deliverables:**
  - Hospital requisition submission and status tracking endpoints.
  - Celery Beat background scheduler and automated alert generation.
- **Exit Gate:** Verified Celery task generating `IMMINENT_EXPIRY` alerts without human prompting when units approach threshold dates.

---

### Phase 4: Machine Learning Demand Forecasting & SHAP Explainability
- **Primary Goal:** Implement deep learning time-series models (LSTM, GRU, XGBoost) and integrate the SHAP explanation engine.
- **Key Tasks:**
  1. Construct synthetic historical consumption dataset (simulating 3 years of daily consumption per blood group/component across 5 distinct blood banks).
  2. Build feature engineering pipeline (lag features, rolling statistics, calendar encodings, holiday flags).
  3. Implement PyTorch `DemandLSTM` architecture and train primary model.
  4. Implement PyTorch `DemandGRU` and `XGBoostRegressor` benchmark models.
  5. Evaluate comparative performance: calculate MAE, RMSE, and MAPE across models.
  6. Integrate SHAP: Implement `shap.DeepExplainer` / `shap.KernelExplainer` to produce feature attribution weights.
  7. Implement DRF forecasting endpoints (`/api/v1/forecasting/predict/`, `/api/v1/forecasting/explain/`).
- **Deliverables:**
  - PyTorch model artifacts (`.pt` files) and XGBoost model weights.
  - Standalone evaluation script outputting performance comparison table.
  - REST endpoints returning predicted demand alongside structured SHAP JSON payloads.
- **Exit Gate:** Forecast inference latency $< 1.0$s; SHAP breakdown returns valid additive attributions matching predictions.

---

### Phase 5: Federated Learning Mesh (Flower / FedAvg)
- **Primary Goal:** Enable decentralized multi-bank collaborative model training using Flower without centralizing raw institutional data.
- **Key Tasks:**
  1. Set up Flower (`flwr`) central aggregation server using the `FedAvg` strategy.
  2. Implement Flower client class (`flwr.client.NumPyClient`) wrapping local PyTorch training.
  3. Create Django management command `python manage.py run_fl_client --bank-id=<id>` connecting local bank data to the FL server.
  4. Implement client-side dataset loader querying local aggregated PostgreSQL logs (zero PII exposure).
  5. Implement federated round tracking in Django models (`FLSession`, `FLTrainingRound`, `FLClientParticipation`).
  6. Execute 10-round simulated federated training run across 3–5 distinct bank nodes.
  7. Benchmark federated model convergence against a centralized model baseline.
- **Deliverables:**
  - Flower server and client scripts integrated with Django environment.
  - Automated round execution log showing training loss reduction over rounds.
  - Global model weight distribution and hot-reloading mechanism for inference.
- **Exit Gate:** Verified federated training convergence without raw clinical data leaving client processes.

---

### Phase 6: Inter-Bank Blood Sharing Decision Support System
- **Primary Goal:** Build the intelligent surplus-deficit matching, routing heuristics, and two-party verification handshake.
- **Key Tasks:**
  1. Implement `sharing` app (`SurplusListing`, `TransferRequest`, `TransferRecommendation`, `TransferDispatch`, `ColdChainLog`).
  2. Automated surplus identifier: Banks with stock $> 14\text{-day forecast} + \text{safety buffer}$ can publish surplus listings.
  3. Implement **Transfer Feasibility Index (TFI)** algorithm factoring in:
     - Component ABO/Rh compatibility.
     - Road distance and travel duration between coordinates.
     - Remaining shelf life minus transit duration.
     - Cold-chain compliance ratings.
     - Urgency priority tier.
  4. Multi-step authorization handshake:
     - Requester Officer submits request $\rightarrow$ Supplier Officer approves reservation $\rightarrow$ Requester Officer confirms $\rightarrow$ Dispatch.
  5. Cold-chain tracking: Dispatch temperature logging, in-transit telemetry simulation, and arrival temperature verification.
- **Deliverables:**
  - Transfer matching recommendation endpoint returning ranked supplier banks with TFI breakdown.
  - Dual-verification transfer workflow endpoints with immutable audit logging.
  - Cold-chain monitoring APIs and threshold breach detection.
- **Exit Gate:** Rejection of transfer proposals where estimated transit duration exceeds remaining shelf life.

---

### Phase 7: Frontend Dashboards, Integration & Final Verification
- **Primary Goal:** Deliver responsive React dashboards for all user personas, conduct end-to-end integration testing, and finalize documentation.
- **Key Tasks:**
  1. Build React SPA with Vite and Tailwind CSS.
  2. Implement role-tailored dashboard views:
     - **Admin/Regulator:** System metrics, FL round monitor, inter-bank transfer maps.
     - **Blood Bank Manager:** Inventory levels, surplus/shortage alerts, transfer approval cards, SHAP forecast charts.
     - **Lab Technician:** Donor screening forms, phlebotomy logging, TTI test entry, packaging checklists.
     - **Hospital Staff:** Requisition submission and tracking portal.
     - **Donor:** History, digital donor card, eligibility countdown.
  3. Render SHAP explanations using Recharts (waterfall feature impact visualizations).
  4. Execute end-to-end integration tests (Cypress / Playwright or comprehensive DRF test suite).
  5. Create seed scripts with realistic demo datasets for quick evaluation.
- **Deliverables:**
  - Production-ready React application connected to Django REST APIs.
  - Complete project documentation, seed data scripts, and evaluation metrics.
- **Exit Gate:** Fully functional end-to-end user journey demonstrated across all 12 modules.

---

## 3. Technical Risks, Dependencies & Mitigation Strategies

| Risk Identifier | Description & Impact | Probability / Impact | Mitigation Strategy |
| :--- | :--- | :--- | :--- |
| **TR-01: Non-IID Data Heterogeneity in FL** | Different blood banks serve varied demographics (e.g. trauma center uses mostly O- PRBC; oncology clinic uses mostly Platelets), causing client weight divergence in FedAvg. | High / High | 1. Implement `FedProx` as a fallback strategy to add a proximal term to local objective functions.<br>2. Normalize local datasets with standard scaling before batching.<br>3. Weight client updates proportionally by sample size $n_k$. |
| **TR-02: Computational Overhead of SHAP** | Deep neural network SHAP calculations (DeepExplainer / KernelExplainer) can introduce high latency during real-time user requests. | High / Medium | 1. Execute SHAP attribution runs asynchronously in Celery background workers.<br>2. Persist computed SHAP values into PostgreSQL `forecasting_shapexplanation` table for instant sub-millisecond retrieval.<br>3. Use background batch explanation computation during nightly forecast runs. |
| **TR-03: Inventory Race Conditions** | Simultaneous hospital requisitions attempting to allocate the same physical blood unit bag. | Medium / Critical | 1. Enforce atomic database transactions (`transaction.atomic()`).<br>2. Use row-level locking via `BloodUnit.objects.select_for_update()` during allocation routines.<br>3. Verify unit status is strictly `AVAILABLE` prior to changing state to `RESERVED`. |
| **TR-04: Cold-Chain Sensor Simulation Fidelity** | Real medical IoT sensors are unavailable in academic testing environments. | Medium / Low | 1. Provide an automated IoT sensor telemetry simulator via Celery task injecting realistic periodic temperature readings (e.g., 2°C–6°C with Gaussian noise).<br>2. Support manual override endpoints to simulate thermal breach conditions ($> 10^\circ\text{C}$) to test rejection workflows. |
| **TR-05: Regulatory Liability & Clinical Safety** | Risk of users misinterpreting algorithmic DSS recommendations as clinical transfusion cross-matches. | High / Critical | 1. Embed non-dismissible clinical disclaimers on every UI transfer recommendation.<br>2. System design prevents autonomous transfers: dual authenticated human signatures are hardcoded requirements in the backend state machine. |
| **TR-06: Asynchronous Network Disconnects in FL** | Edge client dropouts during active Flower training rounds causing server hang. | Medium / Medium | 1. Set server timeout limits (`min_fit_clients` and `min_available_clients` in Flower strategy).<br>2. Configure Flower server to proceed with round aggregation if a quorum fraction ($> 66\%$) of clients report. |
