# Federated Smart Blood Bank

[![Django](https://img.shields.io/badge/Backend-Django%205.x-092E20?logo=django)](https://www.djangoproject.com/)
[![React](https://img.shields.io/badge/Frontend-React%2019%20+%20Vite-61DAFB?logo=react)](https://react.dev/)
[![PyTorch](https://img.shields.io/badge/ML-PyTorch%202.x-EE4C2C?logo=pytorch)](https://pytorch.org/)
[![Flower](https://img.shields.io/badge/Federated%20Learning-Flower%20(FedAvg)-FF6F00)](https://flower.ai/)
[![Explainability](https://img.shields.io/badge/XAI-SHAP-brightgreen)](https://shap.readthedocs.io/)
[![Tailwind CSS](https://img.shields.io/badge/Styling-Tailwind%20CSS-38B2AC?logo=tailwind-css)](https://tailwindcss.com/)
[![License](https://img.shields.io/badge/License-Academic%20Capstone-blue.svg)]()

> **Final-Year Engineering Capstone Project**  
> An intelligent, decentralized blood bank management system that predicts blood demand using deep learning (PyTorch LSTM), facilitates privacy-preserving collaborative model training using Federated Learning (Flower / FedAvg), provides transparent prediction explanations using SHAP, and implements an inter-bank blood sharing network with clinical decision support and mandatory human verification.

---

## 1. Project Directory Structure

```
federated-smart-blood-bank/
│
├── backend/                        # Django 5.x & Django REST Framework application core
│   ├── config/                     # Project configuration (settings, routing, wsgi, asgi)
│   ├── users/                      # Authentication & Role-Based Access Control (RBAC)
│   ├── hospitals/                  # Hospital and Blood Bank facility registry & storage metadata
│   ├── donors/                     # Donor registration, eligibility checks, deferral tracking
│   ├── donations/                  # Blood donation sessions, camps, and TTI lab screening
│   ├── inventory/                  # Unit lifecycle, component separation, cold-chain storage
│   ├── blood_requests/             # Hospital blood requisitions, urgency prioritization, allocations
│   ├── blood_transfers/            # Inter-bank blood sharing DSS, TFI matching, transit tracking
│   ├── notifications/              # Shortage alerts, imminent expiry warnings, dispatch notices
│   ├── analytics/                  # Reporting, metrics aggregation, inventory audit trails
│   └── manage.py                   # Django CLI management script
│
├── frontend/                       # React 19 Single-Page Application (SPA)
│   ├── src/                        # React source code (components, hooks, pages, styles)
│   ├── public/                     # Static assets and icons
│   ├── package.json                # Frontend dependencies (React 19.3.1, Vite, Tailwind CSS)
│   ├── vite.config.js              # Vite bundler configuration with Tailwind plugin
│   └── index.html                  # HTML entry point
│
├── ml/                             # Machine Learning & Demand Forecasting Engine
│   ├── data/                       # Dataset storage, synthetic generators, consumption logs
│   ├── preprocessing/              # Leak-free train-only imputation, lags, rolling & calendar encodings
│   ├── models/                     # PyTorch DemandLSTM, DemandGRU, and XGBoost architectures
│   ├── training/                   # Local training pipelines, Huber Loss, optimizer routines
│   ├── evaluation/                 # Comparative benchmarks (MAE, RMSE, WAPE, R²)
│   └── explainability/             # SHAP TreeExplainer & 256-step Gauss-Legendre Integrated Gradients
│
├── federated/                      # Flower (flwr 1.44.0) Federated Learning Framework
│   ├── server/                     # Central Flower server coordinator & SecureAggFlowerServer (gRPC)
│   ├── clients/                    # Flower NumPyClient instances wrapping local PyTorch training
│   ├── strategy/                   # WeightedFedAvg aggregation strategy & metric/SecAgg tracking
│   ├── security/                   # Bonawitz et al. (2017) Secure Aggregation & TLS cert helpers
│   └── simulation/                 # Multi-node workstation simulation harnesses & history artifacts
│
├── docs/                           # Comprehensive architectural & clinical specifications
│   ├── PROJECT_REQUIREMENTS.md     # Functional & non-functional requirements
│   ├── SYSTEM_ARCHITECTURE.md      # Distributed system topology and data flows
│   ├── DATABASE_DESIGN.md          # PostgreSQL schemas, ERD, Enums, and index designs
│   ├── DEVELOPMENT_ROADMAP.md      # 7-phase implementation plan and risk mitigation
│   ├── ML_ARCHITECTURE.md          # Time-series formulation, models, and SHAP engine
│   ├── FEDERATED_LEARNING_DESIGN.md# Decentralized Flower/FedAvg protocol design
│   └── BLOOD_SHARING_WORKFLOW.md   # Inter-bank TFI heuristics, cold-chain, and handshake
│
├── scripts/                        # Automation scripts for database seeding and simulation
├── tests/                          # Automated unit, integration, and sanity test suite
├── .env.example                    # Environment configuration template
├── .gitignore                      # Git exclusion rules
└── README.md                       # Master project overview & quickstart guide
```

---

## 2. Directory & Subsystem Responsibilities

### `backend/` (Django & DRF)
The backbone for all transactional operations (OLTP), data persistence, authentication, and clinical state machines:
- **`config/`**: Central configuration hub loading environment variables via `python-dotenv`, configuring PostgreSQL / SQLite fallback, SimpleJWT settings, and CORS rules.
- **`users/`**: Manages user accounts and role-based permissions (`SUPER_ADMIN`, `BANK_ADMIN`, `LAB_TECH`, `HOSPITAL_USER`, `DONOR`).
- **`hospitals/`**: Maintains records of blood banks, client hospitals, geographic coordinates, cold storage facilities, and equipment capacities.
- **`donors/`**: Manages donor profiles, pre-donation medical screening vitals, and dynamic deferral validation rules (e.g. 56-day gap rule).
- **`donations/`**: Phlebotomy logs, collection camp metadata, and mandatory Transfusion-Transmissible Infection (TTI) laboratory screening (HIV, HBV, HCV, Syphilis, Malaria).
- **`inventory/`**: Core inventory engine tracking blood units from whole blood collection to component separation (PRBC, FFP, Platelets, Cryo), expiry calculation, and quarantine state enforcement.
- **`blood_requests/`**: Handles clinical blood requisitions from hospitals, triage prioritization (`EMERGENCY_CODE_RED`, `URGENT`, `ROUTINE`), and atomic unit allocations.
- **`blood_transfers/`**: Inter-bank surplus-deficit matching, algorithmic Transfer Feasibility Index (TFI) calculation, two-party medical officer digital handshake, and cold-chain transport tracking.
- **`notifications/`**: Background alert generation for imminent expirations, critical inventory shortages, and transfer updates.
- **`analytics/`**: Summarizes real-time inventory balances, wastage prevention ratios, and audit logs.

### `frontend/` (React + Vite + Tailwind CSS)
High-performance single-page application providing specialized interfaces tailored to user personas:
- Real-time stock status monitoring.
- Interactive multi-step inter-bank transfer approvals.
- Recharts visualizations for demand forecast curves and SHAP feature importance waterfall charts.

### `ml/` (PyTorch & SHAP)
Independent, self-contained machine learning subsystem:
- **`models/`**: PyTorch sequential models (`DemandLSTM`, `DemandGRU`) alongside gradient-boosted decision trees (`XGBoostRegressor`).
- **`preprocessing/`**: Transforms raw daily demand logs into normalized lag features and cyclical calendar encodings without lookahead bias.
- **`training/`**: Executes training loops using Huber Loss (Smooth L1) for outlier robustness.
- **`explainability/`**: Generates game-theoretic SHAP attributions explaining why specific demand surges are predicted.

### `federated/` (Flower / WeightedFedAvg + Bonawitz SecAgg)
Privacy-preserving federated learning orchestration across three blood-bank client processes (`BB-METRO-01`, `BB-HERITAGE-02`, `BB-APEX-03`) communicating with a central Flower `1.44.0` gRPC server:
- **`server/`**: Coordinates federated rounds using `WeightedFedAvg`, checkpoint versioning/promotion gating, and optional `SecureAggFlowerServer` (`--secure-agg --secagg-threshold 2`).
- **`clients/`**: Independent client processes (`client_runner.py`, `blood_bank_client.py`) that train local PyTorch models on isolated client CSV partitions. No raw donor or clinical requisition rows leave the local node.
- **`strategy/`**: `WeightedFedAvg` sample-weighted aggregation, poisoned-update rejection, quorum enforcement, and SecAgg round telemetry tracking. *(Only `WeightedFedAvg` is implemented; `FedProx` is not implemented.)*
- **`security/`**: Bonawitz et al. (2017) Secure Aggregation (`secure_agg.py`) using ephemeral X25519 ECDH key agreement, HKDF-SHA256 domain separation, AES-256-GCM share envelopes, Shamir `(t, n)` threshold secret sharing over $\mathbb{F}_{2^{127}-1}$, and OpenSSL ChaCha20 fixed-point masking in $\mathbb{Z}_{2^{64}}$ (`Q = 2^24`), with round-ID validation and duplicate-submission rejection. Supports 1-of-3 mid-round client dropout recovery.
- **`simulation/`**: Local workstation simulation harnesses and recorded history JSON artifacts (`grpc_lstm_history.json`, `federated_lstm_history.json`).

#### Running the 4-Process Flower gRPC Demo (with Optional Secure Aggregation)
Open four PowerShell terminals from the repository root:
```powershell
# Terminal 1 — Flower server (add --secure-agg --secagg-threshold 2 for Bonawitz SecAgg)
.\venv\Scripts\python.exe -u federated\server\server.py --address 127.0.0.1:8080 --rounds 2 --model lstm --clients 2 --min-available-clients 3 --secure-agg --secagg-threshold 2

# Terminal 2..4 — Three independent blood-bank client processes
.\venv\Scripts\python.exe -u federated\clients\client_runner.py --bank-id BB-METRO-01 --server 127.0.0.1:8080 --model lstm --secure-agg
.\venv\Scripts\python.exe -u federated\clients\client_runner.py --bank-id BB-HERITAGE-02 --server 127.0.0.1:8080 --model lstm --secure-agg
.\venv\Scripts\python.exe -u federated\clients\client_runner.py --bank-id BB-APEX-03 --server 127.0.0.1:8080 --model lstm --secure-agg
```

#### Verified Experimental Benchmarks (`v20261227_leakfree`, Synthetic Test Split `n = 5,400`)

| Model | Horizon | MAE | RMSE | WAPE (%) | R² | SHA-256 Prefix |
|---|---:|---:|---:|---:|---:|---|
| `fedavg_lstm` (r10, best r6) | 7-day direct | `1.487` | `2.936` | `41.10%` | `0.8466` | `6de77829` |
| `lstm` (centralized) | 7-day direct | `1.498` | `2.566` | `41.40%` | `0.8828` | `00151f65` |
| `gru` (centralized) | 7-day direct | `1.287` | `2.482` | `35.56%` | `0.8904` | `c17be579` |
| `xgboost` (MultiOutput) | 7-day direct | `1.294` | `2.520` | `35.77%` | `0.8870` | `47022ffa` |
| `ma7` (baseline) | 7-day | `1.842` | `3.819` | `50.89%` | `0.7404` | — |
| `naive_lag1` (baseline) | 7-day | `2.389` | `5.192` | `66.02%` | `0.5203` | — |

**Plain FedAvg vs. Bonawitz SecAgg (4-process loopback, 2 rounds, 2 mini-batches/round, seed `42`):**
- Wall clock: `15.87 s` vs `16.28 s` (`+0.41 s` / `+2.6%`)
- Total wire transfer: `3.15 MB` vs `4.72 MB` (`+50.0%`, `uint64` masked vs `float32` upload)
- Numerical parity: `max |SecAgg - FedAvg| = 1.490e-08`; identical `dW_L2 = [0.4038, 0.39686]` and `test_mae = 4.653`
- Per-round SecAgg crypto overhead (68,775-param LSTM, 3 clients): `37.74 ms` (`advertise 0.93 ms`, `share 1.97 ms`, `mask 26.70 ms`, `unmask 8.13 ms`)

---

## 3. Environment Setup & Quickstart

### 3.1 Prerequisites
- **Python 3.11+** (Tested on Python 3.13)
- **Node.js 18+** (Tested on Node.js 24)
- **PostgreSQL 14+** (SQLite fallback supported for offline development)
- **Git**

### 3.2 Python Virtual Environment Setup

#### Windows (PowerShell):
```powershell
# Create virtual environment
python -m venv venv

# Activate virtual environment
.\venv\Scripts\Activate.ps1

# Install core dependencies
pip install -r requirements.txt
```

#### Linux / macOS:
```bash
# Create virtual environment
python3 -m venv venv

# Activate virtual environment
source venv/bin/activate

# Install core dependencies
pip install -r requirements.txt
```

### 3.3 Environment Configuration
Copy the configuration template and customize local settings:
```bash
cp .env.example .env
```

Key variables in `.env`:
- `USE_SQLITE_FALLBACK=True`: Allows immediate local development without a running PostgreSQL instance. Set to `False` to use PostgreSQL.
- `DB_NAME`, `DB_USER`, `DB_PASSWORD`, `DB_HOST`, `DB_PORT`: PostgreSQL connection details.
- `CORS_ALLOWED_ORIGINS`: Origins permitted to connect to the API (e.g. `http://localhost:5173`).

### 3.4 Initializing & Running the Django Backend
```bash
# Apply initial migrations
cd backend
python manage.py migrate

# Run system check
python manage.py check

# Start development server
python manage.py runserver
```
The API will be available at `http://127.0.0.1:8000/`.  
Health check endpoint: `http://127.0.0.1:8000/api/v1/health/`

### 3.5 Initializing & Running the React Frontend
```bash
# Navigate to frontend directory
cd frontend

# Install dependencies (already initialized)
npm install

# Start Vite development server
npm run dev
```
The frontend portal will be accessible at `http://localhost:5173/`.

### 3.6 Running Tests & Static Checks
From the project root:
```powershell
# Full Django backend regression suite (includes live 4-process gRPC FedAvg & SecAgg tests)
.\venv\Scripts\python.exe backend\manage.py test --verbosity=1

# Focused Bonawitz Secure Aggregation tests
.\venv\Scripts\python.exe backend\manage.py test tests.test_secure_aggregation --verbosity=2

# Frontend unit tests, linter, and production build
cd frontend
npm run test
npx oxlint src
npm run build
```

---

## 4. Architectural Safety Guardrails, Threat Model & Limitations
- **Clinical Decision Support Only:** Machine learning forecasts and transfer candidate rankings are advisory. No blood unit is ever released or transfused without authenticated human review and fail-closed 5-marker TTI panel clearance.
- **Vein-to-Vein Traceability:** Every blood unit undergoes immutable audit logging across its lifecycle: `COLLECTED` $\rightarrow$ `QUARANTINE` $\rightarrow$ `TESTED_SAFE` $\rightarrow$ `AVAILABLE` $\rightarrow$ `RESERVED` $\rightarrow$ `TRANSFERRED` / `ISSUED` / `DISCARDED`.
- **Zero Raw Data Transmission:** Federated learning clients transmit only model parameter updates (or $\mathbb{Z}_{2^{64}}$-masked `uint64` arrays when `--secure-agg` is enabled) and integer sample counts ($n_k$).
- **Secure Aggregation Threat Model (Honest-but-Curious Server):** Bonawitz et al. (2017) SecAgg hides individual client updates from a passive server and recovers from dropped clients as long as quorum $t$ survives. Round IDs and duplicate masked submissions are strictly validated.
- **Current Verified Limitations (Not Production-Ready):**
  - **No PKI identity binding** on ephemeral X25519 keys (does not defend against an actively malicious MITM server).
  - **No Feldman VSS commitments** on Shamir shares (corrupted shares from malicious clients are not cryptographically detected prior to reconstruction).
  - **No integrated Differential Privacy (DP-SGD):** `Opacus` exists only as a standalone experiment (`federated/simulation/phase5_privacy_experiments.py`) with collapsed utility (`MAE = 3.922`, `R² = 0.0064`).
  - **Localhost / loopback FL only:** Verified on `127.0.0.1` using deprecated `fl.server.start_server()` / `fl.client.start_client()` APIs (no WAN deployment, `SuperLink`/`SuperNode`, or native gRPC mTLS enforcement).
  - **No trained Bi-LSTM or ML expiry predictor:** Active RNNs are unidirectional (`bidirectional=False`); expiry monitoring is rule-based SQL.
  - **Synthetic benchmark data only:** No real hospital EHR data is present; no field-level DB encryption for donor PII; dev `settings.py` omits DRF throttling.

---

## 5. Development Phases & Roadmap

Implementation proceeds in 7 structured phases as detailed in [docs/DEVELOPMENT_ROADMAP.md](docs/DEVELOPMENT_ROADMAP.md):
1. **Phase 1:** Core Foundation, Domain Entities & RBAC Authentication
2. **Phase 2:** Donor Management, Phlebotomy & Inventory Lifecycle State Machine
3. **Phase 3:** Hospital Requisitions, Triage Allocation & Alerting Subsystem
4. **Phase 4:** ML Demand Forecasting (LSTM/GRU/XGBoost) & SHAP Explainability Engine
5. **Phase 5:** Flower Federated Learning Mesh Integration
6. **Phase 6:** Inter-Bank Blood Sharing Decision Support & Cold-Chain Tracking
7. **Phase 7:** React Frontend Portals, Verification & Capstone Evaluation
