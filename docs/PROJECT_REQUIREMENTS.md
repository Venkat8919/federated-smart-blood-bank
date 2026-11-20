# Project Requirements Specification: Federated Smart Blood Bank

**Project Name:** Federated Smart Blood Bank  
**Document Version:** 1.0.0  
**Status:** Approved for Architecture Review  
**Role:** Senior Software Architect & Technical Lead  

---

## 1. Executive Summary & Problem Statement

Blood is a perishable, life-critical medical resource with strictly finite shelf lives (e.g., platelets expire in 5–7 days; packed red blood cells in 35–42 days; fresh frozen plasma in up to 1 year when frozen). Traditional blood bank management systems suffer from three critical systemic failures:

1. **Information Silos and Local Wastage:** Blood banks operate in isolation. While one hospital or regional blood bank experiences a critical shortage of a specific blood group (e.g., O-negative during trauma emergencies), a neighboring institution may have surplus units approaching expiry. Without a secure, coordinated inter-bank sharing network, blood is unnecessarily discarded in one facility while patients die from lack of transfusions in another.
2. **Reactive Rather Than Predictive Demand Planning:** Procurement, donor drives, and component separation are predominantly reactive. Lack of localized demand forecasting leads to alternating cycles of severe stockouts and mass expiries.
3. **Data Privacy Barriers to Centralized AI:** Machine learning models for demand forecasting require substantial multi-institutional training data to generalize across demographic, epidemiological, and seasonal fluctuations. However, healthcare institutions cannot legally or ethically aggregate patient requisition records and hospital consumption data into a single centralized database due to strict privacy regulations, institutional data sovereignty, and patient confidentiality laws.

The **Federated Smart Blood Bank** solves these challenges by combining:
- **Localized Demand Forecasting** using deep learning (PyTorch LSTM, benchmarked against GRU and XGBoost).
- **Privacy-Preserving Federated Learning (Flower FedAvg)**, enabling decentralized multi-bank collaborative model training without transmitting sensitive raw inventory or patient records.
- **Explainable AI (SHAP)**, providing clinical administrators with transparent reasoning behind predicted demand surges.
- **Clinical Decision-Support Inter-Bank Sharing Network**, factoring in blood compatibility, shelf life, cold-chain logistics, and transport duration, backed by mandatory human verification.

---

## 2. Project Scope & Boundary Conditions

### 2.1 In-Scope
- Role-based access control for super administrators, blood bank officers, laboratory technicians, hospital requisition teams, and donors.
- Complete life cycle tracking of blood units: donor screening, phlebotomy, component processing, infectious disease testing, quarantine, inventory storage, reservation, dispatch, and transfusion/discard logging.
- Multi-variate time-series demand forecasting per blood group (A+, A-, B+, B-, AB+, AB-, O+, O-) and blood component (Whole Blood, PRBC, Platelets, FFP, Cryoprecipitate).
- Federated model training orchestration using Flower (FedAvg), aggregating model weight differentials across simulated/distinct blood bank nodes.
- Local and global feature importance attribution using SHAP for model transparency.
- Heuristic-driven inter-bank surplus-deficit matching, logistics estimation, cold-chain compliance verification, and dual-authorization digital handshakes.
- Real-time inventory alerting (safety stock thresholds, imminent expiry warnings).
- Interactive, responsive web dashboards for clinical managers, technicians, and system administrators.

### 2.2 Out-of-Scope (Strict Boundaries)
- **Direct clinical transfusion administration and automated cross-matching sign-off:** The platform acts strictly as an operational **Decision Support System (DSS)**. It does *not* replace physical lab testing (e.g., major/minor cross-match, antibody screening) or clinical medical officer verification.
- Autonomous dispatch without human authorization: No transfer of blood units between banks or issuance to patients can occur without authenticated, two-party human approval.
- Direct integration with medical IoT hardware firmware: Cold-chain sensors and GPS hardware inputs are simulated/ingested via standardized REST payloads.

---

## 3. Stakeholder & Persona Definitions

| Persona | Role Code | Description & Core Responsibilities |
| :--- | :--- | :--- |
| **Super Administrator** | `ROLE_SUPER_ADMIN` | System regulator and platform administrator. Oversees bank registrations, system audit logs, global FL server configurations, and platform health. |
| **Blood Bank Medical Officer / Manager** | `ROLE_BANK_ADMIN` | Licensed medical officer running a specific blood bank. Approves inter-bank transfer agreements, oversees stock policies, reviews FL training participation, and verifies demand forecasts. |
| **Laboratory Technician / Staff** | `ROLE_LAB_TECH` | Operates within a blood bank. Enters donor screening results, records blood unit testing (HIV, Hepatitis, etc.), component separation, cold-storage allocations, and packaging verification. |
| **Hospital Requisition Officer** | `ROLE_HOSPITAL_USER` | Medical personnel at client hospitals. Issues routine and emergency blood requisitions, tracks request fulfillment, and logs cross-matching outcomes. |
| **Blood Donor** | `ROLE_DONOR` | Registered donor. Views donation history, eligibility status, scheduled donation camps, and notifications for emergency blood drives. |

---

## 4. Functional Requirements (FR-01 to FR-12)

### FR-01: Authentication, Authorization & Role-Based Access Control (RBAC)
- **FR-01.1:** System shall authenticate users via JSON Web Tokens (JWT) with standard access and refresh token life cycles.
- **FR-01.2:** System shall enforce granular permission classes across all API endpoints based on the caller's assigned role (`SuperAdmin`, `BankAdmin`, `LabTech`, `HospitalUser`, `Donor`).
- **FR-01.3:** Multi-tenancy isolation: Users belonging to Bank A shall never access or modify operational inventory or donor PII of Bank B via standard endpoints.
- **FR-01.4:** Passwords must be hashed using industry-standard algorithms (PBKDF2 with SHA256 / Argon2).
- **FR-01.5:** All privileged administrative actions (status overrides, discarding blood units, approving transfers) must generate immutable audit log records with user ID, timestamp, IP address, and previous/new state values.

### FR-02: Hospital and Blood Bank Management
- **FR-02.1:** Maintain comprehensive organizational profiles for blood banks and hospitals including legal license number, operational contact details, geographical coordinates (latitude/longitude), and active operational status.
- **FR-02.2:** Maintain storage facility metadata for each bank: active cold-room specifications, temperature capabilities (e.g., -80°C deep freezers, 2°C–6°C walk-in coolers, 22°C platelet agitators), and storage capacity quotas.
- **FR-02.3:** Maintain hospital profiles with priority tiering (e.g., Level 1 Trauma Center, Regional Maternity Hospital, Elective Surgery Clinic) for triage matching.

### FR-03: Donor Management
- **FR-03.1:** Maintain unique donor profiles including demographic data, contact information, blood group, Rh factor, and unique national/system donor identification.
- **FR-03.2:** Maintain donor medical screening history: weight, hemoglobin levels, blood pressure, pulse, recent travel, and medication disclosures.
- **FR-03.3:** Enforce eligibility deferral rules:
  - Minimum 56 days between whole blood donations (or 112 days for automated double red blood cell donations).
  - Temporary deferral flags (e.g., low hemoglobin, recent tattoo, travel to endemic malaria zones).
  - Permanent deferral flags (e.g., confirmed infectious marker positives).
- **FR-03.4:** Automatic eligibility computation: System shall compute `is_eligible_to_donate` dynamically based on historical donation dates and active deferrals.

### FR-04: Blood Donation Records & Screening Tests
- **FR-04.1:** Record every donation event linking a validated donor, donation camp (or static center), collection phlebotomist, collection date/time, and volume drawn (e.g., 350 mL or 450 mL).
- **FR-04.2:** Mandatory Infectious Disease Screening Pipeline: Every collected unit must undergo and record results for mandated Transfusion-Transmissible Infections (TTIs):
  - HIV 1 & 2 antibodies/RNA
  - Hepatitis B Surface Antigen (HBsAg)
  - Hepatitis C Virus antibody (anti-HCV)
  - Syphilis (VDRL/TPHA)
  - Malaria
- **FR-04.3:** Quarantine Enforcement: Units collected remain in `QUARANTINE` status until all screening tests return `NEGATIVE`. If any test returns `CONFIRMED_POSITIVE`, the unit and all derived components are automatically flagged `BIOHAZARD_DISCARD` with immutable discard logging.

### FR-05: Blood Inventory & Component Management
- **FR-05.1:** Support component separation tracking from a single whole blood unit into:
  - Packed Red Blood Cells (PRBC) — 42-day lifespan at 2°C to 6°C
  - Fresh Frozen Plasma (FFP) — 365-day lifespan at $\le -18$°C
  - Platelet Concentrate / Platelet Rich Plasma (PRP) — 5-day lifespan at 20°C to 24°C with constant agitation
  - Cryoprecipitate — 365-day lifespan at $\le -18$°C
- **FR-05.2:** Unique barcoding / DIN (Donation Identification Number) generated for every derived unit adhering to standard identification conventions.
- **FR-05.3:** State Machine Enforcement: Units transition strictly through permissible states:
  $$\text{COLLECTED} \rightarrow \text{QUARANTINE} \rightarrow \text{TESTED\_SAFE} \rightarrow \text{AVAILABLE} \rightarrow \text{RESERVED} \rightarrow \text{TRANSFERRED} \text{ or } \text{ISSUED} \text{ or } \text{EXPIRED} \text{ or } \text{DISCARDED}$$
- **FR-05.4:** Automated discard logging: When units pass expiration or fail quality standards, staff must record discard reason (e.g., `EXPIRED`, `HEMOLYZED`, `COLD_CHAIN_BREACH`, `CONTAMINATED`).

### FR-06: Blood Requests & Requisition Tracking
- **FR-06.1:** Hospitals can submit digital requisitions specifying: requesting physician, patient identifier (tokenized/anonymized), blood group, component type, unit count, required-by timestamp, and clinical urgency level (`ROUTINE`, `URGENT`, `EMERGENCY_CODE_RED`).
- **FR-06.2:** System evaluates local inventory availability:
  - If available: Allows technician to allocate matching units into `RESERVED` status for cross-matching.
  - If insufficient: Triggers requisition shortfall alert and presents options for inter-bank transfer sourcing.
- **FR-06.3:** Requisition status tracking: `SUBMITTED`, `ALLOCATED`, `CROSS_MATCHING`, `APPROVED_FOR_DISPATCH`, `DISPATCHED`, `COMPLETED`, `CANCELLED`.

### FR-07: Blood Demand Prediction Engine
- **FR-07.1:** Ingest daily historical consumption logs aggregated per blood group, component type, and institution.
- **FR-07.2:** Generate forecasts across three distinct horizons:
  - Short-term: 7-day lookahead (tactical daily allocation)
  - Medium-term: 14-day lookahead (donor camp scheduling)
  - Long-term: 30-day lookahead (strategic supply chain planning)
- **FR-07.3:** Model Multiplicity: Train and support inference using PyTorch LSTM (primary sequential model), alongside PyTorch GRU and XGBoost (comparative models) to evaluate MAE, RMSE, and MAPE metrics.
- **FR-07.4:** The prediction pipeline must persist historical forecast snapshots to compare predicted demand against actual subsequent consumption for drift detection.

### FR-08: Federated Learning Across Multiple Blood Banks
- **FR-08.1:** Decentralized Architecture: Training data remains strictly on the client blood bank node (local PostgreSQL instance). Raw donation or consumption data is never transmitted to the central server.
- **FR-08.2:** Orchestrate rounds using the Flower (FedAvg) framework.
- **FR-08.3:** Local Model Training: Each participating client trains a local PyTorch model on its local demand time-series using standardized hyperparameters (learning rate, batch size, local epochs).
- **FR-08.4:** Parameter Aggregation: Central coordinator collects model parameter updates (weights and biases), validates parameter integrity, applies Federated Averaging weighted by local sample size $n_k / N$, and distributes updated global weights $W_{t+1}$.
- **FR-08.5:** Model Registry & Versioning: Track global model iterations, round convergence metrics, and client participation logs.

### FR-09: SHAP-Based Prediction Explanations
- **FR-09.1:** Compute SHapley Additive exPlanations (SHAP) for every demand prediction generated.
- **FR-09.2:** Quantify feature contributions across temporal factors (day of week, month, seasonality, holiday indicators), historical trends (7-day rolling mean, 14-day lag), and regional event spikes (e.g., local holidays, scheduled surgery buffers, seasonal epidemics).
- **FR-09.3:** API endpoint to serve SHAP values in structured JSON for frontend rendering as interactive waterfall plots, force plots, and global feature importance bar charts.

### FR-09.4:** Explanations must be phrased in clinical/operational terminology (e.g., *"Demand for Platelets (B+) is predicted to increase by 24% over the next 5 days, primarily driven by seasonal Dengue surge factors and historical weekend trauma peaks"*).

### FR-10: Shortage and Expiry Alerts
- **FR-10.1:** Continuous safety stock monitoring: Calculate dynamic minimum safety thresholds based on 7-day predicted demand and current available stock.
- **FR-10.2:** Alert Severity Levels:
  - `CRITICAL_SHORTAGE`: Current stock covers $< 24$ hours of forecasted demand.
  - `WARNING_SHORTAGE`: Current stock covers $< 72$ hours of forecasted demand.
  - `IMMINENT_EXPIRY`: Platelets expiring within 48 hours; PRBC expiring within 7 days.
- **FR-10.3:** Alert Distribution: Push alerts to bank dashboard badges, dispatch webhooks/SMS/email notifications to designated bank officers.

### FR-11: Inter-Bank Blood Sharing & Transfer Management
- **FR-11.1:** Surplus Detection: Banks with available stock exceeding their 14-day local predicted demand plus safety buffer are flagged as having surplus units available for regional transfer.
- **FR-11.2:** Deficit Matching & Recommendation Engine: When a bank experiences a verified shortage, the system evaluates potential donor banks and ranks candidate matches based on a multi-factor Transfer Feasibility Score:
  - ABO / Rh compatibility rules (component-specific).
  - Geographic distance and estimated transit time (via Haversine or routing matrix).
  - Remaining shelf life relative to transit time (ensuring unit does not arrive near expiry).
  - Cold-chain compliance ratings and packaging capacity.
  - Request priority (Emergency Code Red vs Routine Restock).
- **FR-11.3:** Non-Autonomous Human Decision Support Handshake:
  1. System suggests transfer options.
  2. Requesting Bank Medical Officer reviews suggestion and formally sends digital requisition.
  3. Supplying Bank Medical Officer reviews surplus units, validates physical stock, and formally approves transfer.
  4. Both officers' digital signatures/credentials are logged.
- **FR-11.4:** Transit & Cold-Chain Tracking:
  - Dispatch log records carrier name, thermal shipping container ID, initial dispatch temperature, and departure time.
  - Receiving bank must record arrival timestamp, container integrity check, and measured arrival temperature before admitting units into `AVAILABLE` inventory.
  - If cold-chain violation occurs during transit (e.g. PRBC exceeds 10°C during transport), unit is flagged for medical officer inspection or discarded.

### FR-12: Analytics & Executive Dashboards
- **FR-12.1:** Real-time summary metrics: Total units in stock (by group and component), units in quarantine, units reserved, units nearing expiry.
- **FR-12.2:** Predictive analytics view: Historical consumption vs LSTM predicted demand vs actual demand with 95% confidence intervals.
- **FR-12.3:** SHAP explanation viewer: Interactive breakdown of why demand is surging or dropping.
- **FR-12.4:** Federated learning monitor: Training round progress, participating client banks, training loss curves, and model improvement across rounds.
- **FR-12.5:** Inter-bank sharing reports: Net units sent/received, average transit duration, wastage prevented through timely inter-bank transfers.

---

## 5. Non-Functional Requirements (NFR-01 to NFR-08)

### NFR-01: Security & Data Privacy
- **NFR-01.1:** Data in transit must be encrypted using TLS 1.3.
- **NFR-01.2:** Data at rest in PostgreSQL must be encrypted (e.g., pgcrypto for sensitive fields or volume-level encryption).
- **NFR-01.3:** Zero PII Transmission in Federated Learning: Client nodes must only transmit numeric weight tensors ($\mathbb{R}^{d}$) and sample counts ($N$). Under no circumstances shall patient records, donor names, or raw transaction logs leave the local perimeter.
- **NFR-01.4:** Secure token-based API authentication with automated token expiration and revocation capabilities.

### NFR-02: Safety, Regulatory Compliance & Clinical Integrity
- **NFR-02.1:** Compliance with Blood Banking Standards (e.g., WHO, DGHS/FDA, AABB principles): Software shall enforce strict segregation of untested vs tested units.
- **NFR-02.2:** Dual Verification Rule: Any action that overrides an infectious disease flag or releases quarantined blood must require two distinct authenticated authorizations.
- **NFR-02.3:** Prominent UI Disclaimers: The application must display explicit disclaimers that machine learning predictions and transfer recommendations are operational advisory aids and do not constitute automated clinical lab cross-matching.

### NFR-03: Performance & Response Latencies
- **NFR-03.1:** OLTP API Endpoints: Standard CRUD endpoints (inventory queries, donor lookups, requisition submissions) must return within 200 ms under a concurrent load of 100 requests/second.
- **NFR-03.2:** ML Inference: Pre-computed or on-demand demand predictions must complete within 1.0 second.
- **NFR-03.3:** SHAP Computation: Pre-computed SHAP values for time-series models must be served in $< 300\text{ ms}$; on-demand SHAP calculations must run asynchronously via background workers (Celery) to prevent blocking the HTTP request thread.

### NFR-04: Reliability, Availability & ACID Guarantees
- **NFR-04.1:** All inventory state mutations (allocations, reservations, transfer dispatches) must be executed inside atomic PostgreSQL database transactions (`atomic()` with row-level locks `select_for_update()`) to prevent race conditions or double-allocation of the same blood unit.
- **NFR-04.2:** Target system uptime: 99.9% availability for core inventory and requisition APIs.
- **NFR-04.3:** Automated daily database backups with Point-In-Time Recovery (PITR) capability.

### NFR-05: Modularity & Scalability
- **NFR-05.1:** Clean separation of concerns between Django core business logic, Celery asynchronous workers, Flower FL runtime, and React frontend.
- **NFR-05.2:** Stateless API design allowing horizontal scaling of Django application containers behind an Nginx reverse proxy / load balancer.

### NFR-06: Usability & Human Factors
- **NFR-06.1:** User interface built with React, Vite, and Tailwind CSS, adhering to accessibility standards (WCAG 2.1 Level AA).
- **NFR-06.2:** High-contrast clinical alert indicators (e.g., standard emergency color palettes: Green = Safe, Amber = Warning/Restock, Red = Critical/Emergency/Biohazard).
- **NFR-06.3:** Clear visual explanation widgets for SHAP attributions so non-technical medical directors can immediately understand why a forecast was generated.

### NFR-07: Auditability & Traceability
- **NFR-07.1:** Every blood unit must possess a tamper-evident audit history from collection to final disposition (vein-to-vein traceability).
- **NFR-07.2:** Audit logs must be append-only and immutable.

### NFR-08: Maintainability & Testability
- **NFR-08.1:** Codebase must adhere to PEP 8 standards for Python and ESLint/Prettier for React.
- **NFR-08.2:** Minimum 85% test coverage for critical business logic (inventory state transitions, compatibility rules, transfer scoring algorithm).

---

## 6. Regulatory & Clinical Safety Matrix

```
+---------------------------------------------------------------------------------------------------+
| CLINICAL SAFETY RULE ENFORCEMENT                                                                  |
+------------------------------------+--------------------------------+-----------------------------+
| Feature Area                       | Automated System Capability    | Mandatory Human Checkpoint  |
+------------------------------------+--------------------------------+-----------------------------+
| TTI Screening                      | Auto-flags unit BIOHAZARD on   | Lab Tech verifies physical  |
|                                    | positive test entry            | lab report before signing   |
+------------------------------------+--------------------------------+-----------------------------+
| Blood Expiry Tracking              | Auto-transitions unit state    | Tech confirms physical      |
|                                    | to EXPIRED at 23:59 on expiry  | discard and disposal method |
+------------------------------------+--------------------------------+-----------------------------+
| Inter-Bank Transfer Matching       | Ranks candidate banks using    | Supplying & Requesting      |
|                                    | compatibility, distance, expiry| Medical Officers must both  |
|                                    |                                | digitally authorize transfer|
+------------------------------------+--------------------------------+-----------------------------+
| Cold-Chain Verification            | Calculates transit feasibility | Receiving staff measures    |
|                                    | based on container & duration  | temperature on arrival      |
+------------------------------------+--------------------------------+-----------------------------+
| Clinical Transfusion Compatibility | Suggests ABO/Rh donor rules    | Hospital lab MUST perform   |
|                                    | (Decision Support only)        | physical cross-match test   |
+------------------------------------+--------------------------------+-----------------------------+
```
