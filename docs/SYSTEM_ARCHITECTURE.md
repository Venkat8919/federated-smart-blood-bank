# System Architecture Specification: Federated Smart Blood Bank

**Project Name:** Federated Smart Blood Bank  
**Document Version:** 1.0.0  
**Status:** Architecture Blueprint  
**Author:** Senior Software Architect & Technical Lead  

---

## 1. High-Level Architecture Overview

The **Federated Smart Blood Bank** is engineered as a hybrid distributed system. It separates high-throughput clinical operational transactions (OLTP) running locally on institutional blood bank nodes from a privacy-preserving federated machine learning orchestration mesh.

The architecture comprises seven primary tiers:
1. **Presentation Tier:** React SPA powered by Vite, Tailwind CSS, and Recharts.
2. **API Gateway & Routing Tier:** Nginx reverse proxy managing SSL termination, rate limiting, and static asset distribution.
3. **Application Core Tier:** Python 3.11+, Django 5.x, and Django REST Framework (DRF) delivering domain services, authentication, RBAC, and business logic.
4. **Asynchronous Processing Tier:** Celery distributed task queue backed by Redis, handling heavy batch jobs, alert evaluation, asynchronous ML predictions, and background SHAP attributions.
5. **Persistence Tier:** PostgreSQL 16 providing ACID-compliant transactional guarantees for inventory tracking, donor records, and operational event logs.
6. **Inference & Explainability Engine:** PyTorch runtime for deep time-series forecasting (LSTM, GRU) alongside XGBoost, coupled with SHAP (DeepExplainer / TreeExplainer) for operational transparency.
7. **Federated Learning Mesh:** Flower (`flwr`) framework using gRPC channels to conduct iterative federated rounds (FedAvg) across decentralized blood bank client nodes without exposing patient or donor data.

---

## 2. System Topology Diagram

```mermaid
flowchart TD
    subgraph Client_Tier ["Client Presentation Layer (React + Vite + Tailwind CSS)"]
        UI_Admin["Super Admin Portal"]
        UI_Bank["Blood Bank Operations Portal"]
        UI_Hosp["Hospital Requisition Portal"]
        UI_Donor["Donor Self-Service Portal"]
    end

    subgraph Gateway_Tier ["API Gateway & Security Layer"]
        Nginx["Nginx Reverse Proxy / SSL Termination / Rate Limiter"]
    end

    subgraph Backend_Tier ["Django Application Core (DRF)"]
        Auth_Service["Auth & RBAC Service (JWT)"]
        Inventory_Service["Inventory & Cold-Chain Engine"]
        Donation_Service["Donor & Screening Service"]
        Requisition_Service["Requisition & Allocation Service"]
        Sharing_Service["Inter-Bank Transfer & DSS Engine"]
        Alert_Service["Alert & Notification Engine"]
        ML_Interface["ML Inference & SHAP API Bridge"]
    end

    subgraph Async_Tier ["Asynchronous Worker Layer"]
        Redis_Broker[("Redis Message Broker & Cache")]
        Celery_Worker["Celery Worker Pool (Prediction / Alert Tasks)"]
        Celery_Beat["Celery Beat Scheduler (Periodic Cron Tasks)"]
    end

    subgraph Persistence_Tier ["Data Layer"]
        Postgres_DB[("PostgreSQL 16 Database\n(ACID Inventory, Donors, Logs)")]
    end

    subgraph ML_Inference_Tier ["ML & Explainability Runtime"]
        PyTorch_Runtime["PyTorch Model Registry (LSTM / GRU)"]
        XGBoost_Runtime["XGBoost Tabular Predictor"]
        SHAP_Engine["SHAP Explanation Generator"]
    end

    subgraph FL_Mesh_Tier ["Federated Learning Mesh (Flower / gRPC)"]
        FL_Server["Flower Central Server\n(FedAvg Aggregator)"]
        FL_Client_A["Flower Client (Bank Node A)"]
        FL_Client_B["Flower Client (Bank Node B)"]
        FL_Client_N["Flower Client (Bank Node N)"]
    end

    %% Client to Gateway
    UI_Admin & UI_Bank & UI_Hosp & UI_Donor -->|HTTPS / REST API| Nginx
    Nginx -->|WSGI / HTTP| Backend_Tier

    %% Backend to Persistence
    Backend_Tier -->|psycopg2 / SQL| Postgres_DB

    %% Backend to Async
    Backend_Tier -->|Dispatch Task| Redis_Broker
    Redis_Broker --> Celery_Worker
    Celery_Beat -->|Enqueue Periodic Jobs| Redis_Broker
    Celery_Worker -->|Query / Mutate| Postgres_DB

    %% Celery to ML Inference
    Celery_Worker -->|Trigger Forecast & SHAP| ML_Inference_Tier
    ML_Interface -->|Direct Cache Read| Redis_Broker

    %% Federated Learning Flow
    FL_Server <-->|gRPC Weight Tensors| FL_Client_A
    FL_Server <-->|gRPC Weight Tensors| FL_Client_B
    FL_Server <-->|gRPC Weight Tensors| FL_Client_N
    
    FL_Client_A -.->|Extract Local Aggregated Data| Postgres_DB
    FL_Client_A -->|Save Updated Global Weights| PyTorch_Runtime
```

---

## 3. Subsystem Breakdown & Component Architecture

### 3.1 Presentation Layer (Frontend SPA)
- **Framework:** React 18 with Vite for modern, fast build tooling.
- **Styling & UI Kit:** Tailwind CSS with custom clinical design tokens, headless UI elements, and Lucide React icons.
- **State Management:** TanStack Query (React Query) for server-state caching, optimistic updates, and background synchronization; Context API for user authentication and session state.
- **Data Visualization:** Recharts for historical consumption trends, multi-horizon demand forecasting curves, and SHAP feature importance bar/waterfall visualizations.
- **Route Guards:** Role-based route guards redirecting unauthorized actors and maintaining distinct dashboard views per persona.

### 3.2 API Gateway & Security
- **Nginx:** Handles HTTP/HTTPS routing, SSL/TLS certificate termination, gzip/brotli compression, and rate limiting (preventing brute-force attacks on authentication routes).
- **CORS & CSRF:** Strict CORS headers allowing only designated front-end origins; CSRF protection where applicable.
- **Security Headers:** HSTS, X-Content-Type-Options, X-Frame-Options, Content-Security-Policy (CSP).

### 3.3 Core Application Backend (Django & DRF)
The Django application is structured into decoupled domain apps:
- `apps.accounts`: Custom user model, JWT token authentication, role assignments (`SuperAdmin`, `BankAdmin`, `LabTech`, `HospitalUser`, `Donor`), and permission evaluators.
- `apps.facilities`: Blood bank profiles, hospital facility registries, storage rooms, cold-storage asset capabilities, and geo-locations.
- `apps.donors`: Donor personal profiles, deferral histories, medical screening questionnaires, and phlebotomy logs.
- `apps.inventory`: Blood unit life cycles, component separation, infectious marker testing outcomes, quarantine state machine, and discard logs.
- `apps.requisitions`: Hospital blood requests, urgency classifications, matching allocations, and cross-matching audit logs.
- `apps.sharing`: Inter-bank transfer proposals, Transfer Feasibility Index (TFI) calculation, mutual medical officer handshake workflow, dispatch, and cold-chain reception logs.
- `apps.forecasting`: Demand prediction endpoints, forecast execution logs, model metadata, and cached SHAP attributions.
- `apps.federated`: Federated round metadata, client participation records, global model versioning, and evaluation tracking.
- `apps.alerts`: Inventory thresholds, imminent expiration triggers, and notification records.

### 3.4 Asynchronous Worker Subsystem (Celery + Redis)
Certain operations must never block the synchronous HTTP request-response cycle:
1. **Periodic Demand Forecasting (`celery-beat`):** Scheduled daily at midnight to generate 7/14/30-day ahead forecasts for each active blood bank.
2. **Imminent Expiry & Shortage Scanning (`celery-beat`):** Evaluates all inventory batches every 4 hours, firing alert notifications for units nearing expiration or groups dropping below safety stock.
3. **SHAP Tree & Deep Explainer Calculations:** Deep neural network SHAP calculations are computationally intensive and execute inside dedicated background worker threads, persisting results back to PostgreSQL.
4. **Federated Round Triggering:** Initiating client-side local training rounds without timing out HTTP sessions.

### 3.5 Persistence & Database Tier (PostgreSQL)
- **Engine:** PostgreSQL 16.
- **ACID Guarantees:** Strict transactional integrity for all unit state changes. Allocation of a blood unit requires `select_for_update()` to prevent race conditions during simultaneous requisitions.
- **Spatial Calculations:** Leverages PostgreSQL math/geography functions (Haversine formula or PostGIS `ST_Distance`) for real-time inter-bank distance calculations.
- **Auditing:** Relational tables include created/modified timestamps, active status flags, and soft-delete capabilities where regulatory retention is required.

---

## 4. Machine Learning & Federated Learning Integration Architecture

### 4.1 Local Inference Pipeline
```
[Historical Daily Consumption] 
       │
       ▼
[Feature Extraction & Scaling] (Lags, Rolling Means, Calendar/Holiday/Epidemic Encodings)
       │
       ▼
[PyTorch LSTM Runtime] ──► [Predicted Demand Tensor (7, 14, 30 Days)]
       │
       ├─────────────────────────────────┐
       ▼                                 ▼
[Postgres: ForecastPredictionRecord]   [SHAP Explainer Engine]
                                         │
                                         ▼
                               [Postgres: SHAPExplanationRecord]
```

### 4.2 Federated Learning Mesh Integration with Django
Federated Learning in this system is designed to simulate a multi-institution consortium. Each blood bank functions as an independent node holding its private PostgreSQL data.

```
┌────────────────────────────────────────────────────────────────────────┐
│                   CENTRAL FL AGGREGATOR (Flower Server)               │
│                                                                        │
│  - Initializes Global Model W_0                                        │
│  - Configures FedAvg Strategy                                          │
│  - Selects Active Participating Clients                                │
│  - Aggregates Weight Updates: W_{t+1} = Sum( (n_k / N) * W_k^t )       │
│  - Evaluates Global Metric Progress                                    │
│  - Publishes Approved Global Weights to S3 / Model Registry            │
└───────────────────────────────────┬────────────────────────────────────┘
                                    │
              gRPC (TLS)            │           gRPC (TLS)
     ┌──────────────────────────────┴──────────────────────────────┐
     │                                                             │
     ▼                                                             ▼
┌───────────────────────────────┐             ┌───────────────────────────────┐
│     CLIENT NODE: BANK A       │             │     CLIENT NODE: BANK B       │
│                               │             │                               │
│ 1. Flower Client (`flwr.client`)            │ 1. Flower Client (`flwr.client`)
│ 2. Reads Local Data from      │             │ 2. Reads Local Data from      │
│    Local Django DB (No PII)   │             │    Local Django DB (No PII)   │
│ 3. Trains Local PyTorch Model │             │ 3. Trains Local PyTorch Model │
│    for E epochs               │             │    for E epochs               │
│ 4. Computes Delta W_A         │             │ 4. Computes Delta W_B         │
│ 5. Returns (Delta W_A, n_A)   │             │ 5. Returns (Delta W_B, n_B)   │
│    to Server                  │             │    to Server                  │
└───────────────────────────────┘             └───────────────────────────────┘
```

1. **Django Management Command Orchestrator:** Flower clients can be launched as long-running daemons or triggered on-demand via custom Django management commands (e.g., `python manage.py run_fl_client --bank-id=1`).
2. **Parameter Isolation:** The Flower client queries local aggregated consumption statistics via internal Django ORM queries. It formats them into PyTorch `DataLoader` objects.
3. **Weight Synchronizer:** When a federated round successfully terminates, the client saves the updated global weights tensor into the local model directory. The Django ML service immediately reloads the model into memory for operational forecasting.

---

## 5. Security & Isolation Architecture

### 5.1 Multi-Tenant Institutional Isolation
- All domain records (donors, blood units, requisitions) are foreign-keyed to a specific `BloodBank` instance.
- DRF permission classes (`IsBankStaff`, `IsBankAdmin`, `IsHospitalUser`) inspect the authenticated user's JWT claims and enforce filtering at the query set level (`get_queryset(self): return BloodUnit.objects.filter(blood_bank=self.request.user.blood_bank)`).
- Cross-bank data access is restricted to anonymized inter-bank sharing search results (which show available quantities and compatibility, without disclosing internal donor identities).

### 5.2 Zero-Knowledge Federated Learning Boundary
- **Data That Leaves the Bank:**
  - Neural network weight matrices and bias vectors ($\mathbb{R}^{d}$).
  - Integer sample counts ($n_k$) for FedAvg weighting.
  - Evaluation loss values (scalar).
- **Data That Never Leaves the Bank:**
  - Individual patient/donor records, names, contact numbers, or dates of birth.
  - Granular timestamps of clinical procedures.
  - Internal staffing and inventory purchase prices.

### 5.3 Transport & Token Security
- All inter-service and client-server communication is encrypted over HTTPS / TLS 1.3.
- Flower gRPC channels can be secured via mutual TLS (mTLS) with client certificates for production deployment.
- Authentication tokens use short-lived access tokens (15–30 minutes) and longer-lived rotating refresh tokens (7 days).

---

## 6. Technology Stack Justification Matrix

| Component | Selected Technology | Architectural Justification & Advantages |
| :--- | :--- | :--- |
| **Backend Framework** | Python 3.11+ / Django 5.x | Mature ORM, built-in security protections (SQL injection, XSS, CSRF), native integration with Python ML ecosystem. |
| **API Layer** | Django REST Framework | Granular serialization, declarative permission classes, browsable API for rapid testing and documentation. |
| **Database** | PostgreSQL 16 | ACID guarantees crucial for life-critical inventory state transitions; robust indexing and native JSONB capabilities for audit metadata. |
| **Async Task Broker** | Celery + Redis | Decouples long-running ML training and forecasting tasks from synchronous HTTP requests; low-latency caching for dashboard statistics. |
| **Frontend Framework** | React 18 + Vite | Modular component architecture, lightning-fast HMR during development, optimized production bundling. |
| **UI & Styling** | Tailwind CSS | Utility-first CSS ensuring rapid, consistent design system implementation with minimal CSS bundle footprint. |
| **Machine Learning** | PyTorch 2.x | Native support for sequential architectures (LSTM, GRU), dynamic computation graphs, seamless integration with Flower. |
| **Comparative Model** | XGBoost | High-performance gradient boosted decision trees, serving as a tabular baseline against neural models. |
| **Federated Learning** | Flower (`flwr`) | Language-agnostic, scalable federated learning framework designed for edge-device and institutional cross-silo aggregation with minimal boilerplate. |
| **Explainability** | SHAP | Mathematically grounded game-theoretic feature attributions, building clinical trust in model outputs. |
