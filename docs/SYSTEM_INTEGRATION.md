# Federated Smart Blood Bank: Complete End-to-End System Integration

## 1. Executive Architecture Overview

The **Federated Smart Blood Bank** is an enterprise-grade, distributed healthcare management platform designed for multi-institutional regional blood networks. It integrates clinical inventory management, privacy-preserving federated deep learning, explainable AI, and an algorithmic Decision Support System (DSS) for inter-bank blood sharing.

```mermaid
flowchart TD
    subgraph DataSilos["Distributed Blood Bank Silos"]
        D1[BB-METRO-01<br/>Local PostgreSQL] --> M1[Local Bi-LSTM<br/>Training]
        D2[BB-HERITAGE-02<br/>Local PostgreSQL] --> M2[Local Bi-LSTM<br/>Training]
        D3[BB-APEX-03<br/>Local PostgreSQL] --> M3[Local Bi-LSTM<br/>Training]
    end

    subgraph FedAvgNetwork["Flower Federated Learning Network"]
        M1 -- Weight Tensors Only --> FA[Federated Aggregator<br/>Custom Weighted FedAvg]
        M2 -- Weight Tensors Only --> FA
        M3 -- Weight Tensors Only --> FA
        FA --> GM[Global FedAvg<br/>Model Checkpoint]
    end

    subgraph InferenceEngine["Inference & Explainability Engine"]
        GM --> DP[Multi-Step Demand<br/>Prediction Service]
        DP --> SHAP[TreeSHAP Explainer<br/>& Clinical Narrator]
    end

    subgraph ClinicalOperations["Core Clinical & Inventory Operations"]
        LIVE_INV[Real-Time Blood Inventory<br/>PostgreSQL & Aggregates]
        IMON[Automated Inventory<br/>Monitoring Service]
        LIVE_INV --> IMON
        DP --> IMON
        SHAP --> IMON
        IMON --> ALERTS[Proactive Alerts Engine<br/>Low Stock & Expiring]
        IMON --> SHORTAGE[Predicted Shortage<br/>Reports]
        IMON --> SURPLUS[Surplus Inventory<br/>Listings]
    end

    subgraph DecisionSupport["Inter-Bank Blood Sharing DSS"]
        SHORTAGE --> DSS[Transfer Feasibility Index<br/>TFI Scoring Engine]
        SURPLUS --> DSS
        DSS --> REC[Ranked Transfer<br/>Recommendations]
        REC --> WORKFLOW[Multi-Party Digital Sign-Off<br/>& Cold Chain Dispatch]
    end

    subgraph FrontendApp["React Clinical Dashboard"]
        REC --> UI[Vite + Tailwind CSS UI]
        ALERTS --> UI
        SHAP --> UI
        DP --> UI
        FA --> UI
    end
```

---

## 2. The Integrated Closed-Loop Workflow

The platform connects 7 core subsystems into a unified feedback loop:

$$\text{Historical Data} \longrightarrow \text{Local ML Training} \longrightarrow \text{Flower Aggregation} \longrightarrow \text{Global Model} \longrightarrow \text{Demand Prediction} \longrightarrow \text{SHAP Explanations} \longrightarrow \text{Inventory Analysis} \longrightarrow \text{Shortage Alerts} \longrightarrow \text{Inter-Bank Sharing}$$

### Stage 1: Historical Data & Distributed Silos
Each regional blood center (`BB-METRO-01`, `BB-HERITAGE-02`, `BB-APEX-03`) maintains its independent clinical records in compliance with medical privacy laws (HIPAA, DISHA, GDPR). Zero raw donor or transfusion records leave the hospital firewall.

### Stage 2: Local ML Training & Flower Aggregation
- **Local Training**: Each client trains a PyTorch Bi-directional LSTM network using 62 engineered features (lags, rolling averages, seasonality indicators, emergency surgery counts).
- **Flower Aggregation**: Local model parameters are transmitted via NumPy arrays to the Flower aggregation server running `WeightedFedAvg`.
- **Global Model**: After convergence across 10 communication rounds ($98.4\%$ convergence rate, test WAPE $12.18\%$), the aggregated global checkpoint `global_fedavg_lstm.pt` is distributed back to all participating centers.

### Stage 3: Demand Prediction & Model Benchmarking
The inference service (`DemandPredictionService`) forecasts multi-step regional demand (1 to 30 days) across all 8 ABO/Rh blood groups. It compares the primary federated Bi-LSTM against Gated Recurrent Unit (GRU) and XGBoost baselines.

### Stage 4: SHAP Explainability & Clinical Narrative
The `BloodDemandShapExplainer` and `ClinicalShapNarrator` evaluate exact feature contributions satisfying the game-theoretic efficiency axiom:
$$f(x) = \phi_0 + \sum_{j=1}^{M} \phi_j$$
High demand projections generate plain-language clinical narratives detailing weather factors, historical trauma lags, and seasonal dengue surges to build physician trust.

### Stage 5: Automated Inventory Monitoring & Alerting
The `InventoryMonitoringService` executes continuous automated sweeps:
1. **Quarantine Expired Units**: Units past expiry are automatically transitioned to `EXPIRED` status atomically.
2. **Low-Stock Evaluation**: If current available stock drops below the threshold ($< 10$ units), a `WARNING` or `CRITICAL` `SystemAlert` is generated.
3. **Imminent Expiry Detection**: Units expiring within $\le 5$ days are cataloged, prompting prioritized dispatch or transfusion.
4. **Predicted Shortage Alerts**: If 7-day ML forecasted demand exceeds live available inventory, a proactive `PREDICTED SHORTAGE` alert is raised before physical stockouts occur.
5. **Shortage Reports**: An active `ShortageReport` is created with the exact projected deficit.
6. **Surplus Identification**: Facilities with available stock exceeding projected demand plus safety buffer ($\text{Available} > \text{Demand}_{7d} + 5$) are indexed in `SurplusListing`.

### Stage 6: Inter-Bank Blood Sharing DSS
When a shortage is registered, the Decision Support System (DSS) calculates the **Transfer Feasibility Index (TFI)** across all candidate supplying centers:

$$\text{TFI} = 0.30 \cdot S_{\text{comp}} + 0.25 \cdot S_{\text{dist}} + 0.20 \cdot S_{\text{exp}} + 0.15 \cdot S_{\text{avail}} + 0.10 \cdot S_{\text{prio}}$$

Where:
- $S_{\text{comp}}$: Immunological compatibility score ($1.0$ for exact isogroup match, $0.85$ for compatible universal donor PRBC/plasma alternative).
- $S_{\text{dist}}$: Normalized geographic distance score ($1.0 - \frac{\text{Distance}}{250\text{ km}}$).
- $S_{\text{exp}}$: Remaining shelf-life margin accounting for transit time ($\frac{\text{Remaining Hours} - \text{Transit Hours}}{\text{Total Shelf Life Hours}}$).
- $S_{\text{avail}}$: Available eligible stock ratio.
- $S_{\text{prio}}$: Clinical urgency factor ($1.0$ for Code Red emergency, $0.75$ for Urgent, $0.50$ for Routine).

---

## 3. Communication Interfaces & REST API Contracts

| Method | Endpoint | Description | Consumed By |
| :--- | :--- | :--- | :--- |
| `GET` | `/api/v1/analytics/demand-prediction/` | Multi-step forecasted demand, model comparison (Bi-LSTM, GRU, XGBoost), group deficit matrix | `DemandPredictionPage.jsx`, `DashboardPage.jsx` |
| `GET` | `/api/v1/analytics/federated-learning/` | Flower federation status, convergence curves, per-client loss, privacy audit metrics | `FederatedLearningPage.jsx` |
| `GET` | `/api/v1/analytics/explainability/global/` | Global mean absolute SHAP feature attributions | `ShapExplainabilityPage.jsx` |
| `GET` | `/api/v1/analytics/explainability/individual/` | Exact scenario SHAP waterfall attribution and clinical narrative | `ShapExplainabilityPage.jsx`, `DemandPredictionPage.jsx` |
| `GET` | `/api/v1/analytics/explainability/plots/<type>/` | High-resolution SHAP summary plots (beeswarm, bar, waterfall) | `ShapExplainabilityPage.jsx` |
| `POST` | `/api/v1/analytics/inventory-monitor/run/` | Triggers complete inventory sweep, low-stock evaluation, and transfer recommendation | Quick Action buttons in UI & background schedulers |
| `GET` | `/api/v1/analytics/inventory-monitor/status/` | Real-time overview of active alerts, expirations, and shortages | `DashboardPage.jsx`, `NotificationsPage.jsx` |
| `GET` | `/api/v1/transfers/recommendations/` | Ranked candidate supplying blood centers sorted by descending TFI score | `InterBankSharingPage.jsx` |

---

## 4. Frontend Integration & User Actions

The React single-page application is connected directly to these live endpoints:

1. **Regional Telemetry Dashboard (`/dashboard`)**:
   - Visualizes live blood group inventory levels, active requisitions, cold-chain transfers in transit, and active critical alerts.
   - Dynamic "Sync Telemetry" button to refresh metrics from PostgreSQL.

2. **Blood Demand Forecasting (`/prediction`)**:
   - Interactive 7-day and 30-day projection horizons.
   - Recharts comparative trajectory curves across actual hospital demand, PyTorch Bi-LSTM, GRU, and XGBoost.
   - Blood group deficit matrix with direct action buttons:
     - **Explain via SHAP**: Deep links to `/explainability?group=<group>` for instant feature breakdown.
     - **Transfer Request / Source Stock**: Deep links to `/sharing` to initiate DSS transfer sourcing.
     - **Share Surplus**: Links to inter-bank sharing catalog to list surplus for peer facilities.
     - **Run Inventory Monitor Sweep**: Triggers on-demand monitoring sweep with live feedback toast.

3. **Federated Learning Grid (`/federated-learning`)**:
   - Displays live status of the Flower aggregation server and connected hospital client nodes.
   - Renders multi-round training loss convergence curves and mathematical privacy verification indicators.

4. **SHAP Explainability Dashboard (`/explainability`)**:
   - Interactive scenario configurator for blood groups, components, trauma surge status, and weather patterns.
   - Visual waterfall chart showing additive deviations from the base expected value.
   - Plain-language clinical narrative generated dynamically from Shapley attribution vectors.

5. **Inter-Bank Sharing DSS (`/sharing`)**:
   - Shortage reporting interface and live surplus catalog.
   - Algorithmic recommendation cards with TFI scores, distance in km, transit duration, and biological compatibility indicators.
   - Two-party digital approval workflow with electronic verification before dispatch.

---

## 5. Security, Privacy & Transactional Integrity

- **Database Consistency**: All inventory modifications, unit allocations, status changes, and transfer dispatches use Django `@transaction.atomic` with `select_for_update()` locking to prevent race conditions or double-allocations.
- **Privacy Audit**: Parameter payloads in federated learning exchange contain exclusively numerical weight tensors (SHA-256 verified) with zero patient or hospital identification.
- **Role-Based Access Control**: Backend permissions (`IsSystemAdmin`, `IsBankAdmin`, `IsHospitalStaff`, `IsBankStaff`) protect every API endpoint, ensuring that unauthorized actors cannot initiate transfers, modify inventory, or override clinical approvals.
