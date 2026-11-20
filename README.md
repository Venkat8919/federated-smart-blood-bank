# Federated Smart Blood Bank

[![Django](https://img.shields.io/badge/Backend-Django%205.x-092E20?logo=django)](https://www.djangoproject.com/)
[![React](https://img.shields.io/badge/Frontend-React%2018%20+%20Vite-61DAFB?logo=react)](https://react.dev/)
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
├── frontend/                       # React 18 Single-Page Application (SPA)
│   ├── src/                        # React source code (components, hooks, pages, styles)
│   ├── public/                     # Static assets and icons
│   ├── package.json                # Frontend dependencies (React, Vite, Tailwind CSS)
│   ├── vite.config.js              # Vite bundler configuration with Tailwind plugin
│   └── index.html                  # HTML entry point
│
├── ml/                             # Machine Learning & Demand Forecasting Engine
│   ├── data/                       # Dataset storage, synthetic generators, consumption logs
│   ├── preprocessing/              # Lag generation, rolling aggregations, calendar encodings
│   ├── models/                     # PyTorch DemandLSTM, DemandGRU, and XGBoost architectures
│   ├── training/                   # Local training pipelines, Huber Loss, optimizer routines
│   ├── evaluation/                 # Comparative benchmarks (MAE, RMSE, MAPE)
│   └── explainability/             # SHAP explainers (waterfall attributions & narrative generation)
│
├── federated/                      # Flower (flwr) Federated Learning Framework
│   ├── server/                     # Central Flower server coordinator & gRPC listener
│   ├── clients/                    # Flower NumPyClient instances wrapping local PyTorch training
│   ├── strategy/                   # Aggregation strategies (FedAvg, FedProx) & metric aggregation
│   └── simulation/                 # Multi-node workstation simulation harnesses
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

### `federated/` (Flower / FedAvg)
Privacy-preserving federated learning orchestration:
- **`server/`**: Coordinates federated rounds, samples participating bank nodes, and aggregates parameter weights using Federated Averaging (`FedAvg`).
- **`clients/`**: Edge client nodes that train local PyTorch models on private local blood bank databases. No raw patient or donor records ever leave the local node.
- **`strategy/`**: Custom Flower aggregation strategy classes with metric evaluation and convergence tracking.
- **`simulation/`**: Local workstation multi-client simulation harness for testing collaborative rounds.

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

### 3.6 Running Initialization Sanity Tests
From the project root:
```powershell
.\venv\Scripts\python.exe -m unittest tests/test_initialization.py
```

---

## 4. Architectural Safety Guardrails
- **Clinical Decision Support Only:** Machine learning forecasts and transfer candidate rankings are advisory. No blood unit is ever released or transfused without authenticated human review.
- **vein-to-Vein Traceability:** Every blood unit undergoes immutable audit logging across its complete lifecycle: `COLLECTED` $\rightarrow$ `QUARANTINE` $\rightarrow$ `TESTED_SAFE` $\rightarrow$ `AVAILABLE` $\rightarrow$ `RESERVED` $\rightarrow$ `TRANSFERRED` / `ISSUED` / `DISCARDED`.
- **Zero Raw Data Transmission:** The federated learning module strictly transmits model weight differentials ($\mathbb{R}^d$) and integer sample counts ($n_k$). Raw donor identities or hospital clinical requisitions never leave their originating node.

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
