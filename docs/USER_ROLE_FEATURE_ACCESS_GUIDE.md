# Federated Smart Blood Bank (FedBlood.AI)
## Complete User Role & Feature Access Documentation

> **Document Scope:** This guide describes every feature, permission, workflow, dashboard, and restriction in the **Federated Smart Blood Bank (`FedBlood.AI`)** application, derived directly from the active Django REST backend and React frontend implementation.
>
> **Who should read this:** Project evaluators, developers, blood bank administrators, hospital staff, donors, and demonstration presenters.

---

## Table of Contents

1. [Project Overview](#1-project-overview)
2. [User Roles & Legacy Aliases](#2-user-roles--legacy-aliases)
3. [Detailed Feature Breakdown by Role](#3-detailed-feature-breakdown-by-role)
   - [A. System Administrator (`SYSTEM_ADMIN`)](#a-system-administrator-system_admin)
   - [B. Blood Bank Administrator (`BANK_ADMIN`)](#b-blood-bank-administrator-bank_admin)
   - [C. Blood Bank Staff (`BANK_STAFF`)](#c-blood-bank-staff-bank_staff)
   - [D. Hospital Staff (`HOSPITAL_STAFF`)](#d-hospital-staff-hospital_staff)
   - [E. Donor (`DONOR`)](#e-donor-donor)
4. [Complete Role-Based Feature Access Matrix](#4-complete-role-based-feature-access-matrix)
5. [Module-Wise Detailed Explanation](#5-module-wise-detailed-explanation)
6. [Role-Specific User Workflows](#6-role-specific-user-workflows)
7. [Navigation, Dashboard & Facility-Association Differences](#7-navigation-dashboard--facility-association-differences)
8. [Permission Restrictions & Frontend/Backend Discrepancies](#8-permission-restrictions--frontendbackend-discrepancies)
9. [Partially Implemented, Limited, or Unavailable Features](#9-partially-implemented-limited-or-unavailable-features)
10. [Glossary of Technical Terms](#10-glossary-of-technical-terms)

---

## 1. Project Overview

**Federated Smart Blood Bank (`FedBlood.AI`)** is a multi-tenant blood bank management and collaborative supply network built with:

- **Backend:** Django REST Framework (DRF) with PostgreSQL and JWT authentication (`djangorestframework-simplejwt` with refresh-token rotation and blacklisting).
- **Frontend:** React + Vite single-page application with role-aware navigation and route guards.
- **Machine Learning & Privacy:** Multi-step blood demand forecasting (LSTM / GRU / XGBoost), Flower-based Federated Learning (`WeightedFedAvg`), Bonawitz et al. (2017) Secure Aggregation, and SHAP / Integrated Gradients explainability.

The platform protects sensitive clinical and donor records using **two layers of backend authorization**:

1. **Role-Based Access Control (RBAC):** Every API endpoint checks the authenticated user's role (`IsSystemAdmin`, `IsBankAdmin`, `IsBankStaff`, `IsClinicalStaff`, `CanManageUser`, etc.).
2. **Tenant / Organizational Isolation:** Non-admin users are scoped to the specific **Blood Bank** (`blood_bank_id`) or **Hospital** (`hospital_id`) linked to their user account. Donors are isolated strictly to their own linked donor record (`user == request.user`).

> **Important Security Principle:** Hiding a button or sidebar link in the React frontend is **not** security. All authoritative access decisions are enforced by Django REST Framework permission classes and queryset filters on the backend.

---

## 2. User Roles & Legacy Aliases

The custom user model (`users.CustomUser`) defines **five primary operational roles** (plus three backward-compatibility aliases retained in `common.models.UserRole`):

| Primary Role Code | Display Name | Scope / Affiliation | Legacy Alias Treated Equally |
| --- | --- | --- | --- |
| `SYSTEM_ADMIN` | System Administrator | Global (all blood banks, hospitals, users, FL grid) | `SUPER_ADMIN` (or Django `is_superuser=True`) |
| `BANK_ADMIN` | Blood Bank Administrator | Single assigned `BloodBank` (`blood_bank_id`) | — |
| `BANK_STAFF` | Blood Bank Staff | Single assigned `BloodBank` (`blood_bank_id`) | `LAB_TECH` |
| `HOSPITAL_STAFF` | Hospital Staff | Single assigned `Hospital` (`hospital_id`) | `HOSPITAL_USER` |
| `DONOR` | Registered Blood Donor | Personal donor record only (`user_id`) | — |

### Public Registration Rule
- Public self-registration (`POST /api/v1/auth/register/` and `/register`) can **only** create unaffiliated `DONOR` accounts.
- Any attempt to self-assign `SYSTEM_ADMIN`, `BANK_ADMIN`, `BANK_STAFF`, `HOSPITAL_STAFF`, `blood_bank`, or `hospital` during public registration is **rejected with `400 Bad Request`**.
- Privileged staff and administrator accounts must be created or promoted by a `SYSTEM_ADMIN` (or via development-only provisioning in `DEBUG=True`).

---

## 3. Detailed Feature Breakdown by Role

### A. System Administrator (`SYSTEM_ADMIN`)

The System Administrator acts as the **Federated Grid Authority** with full cross-facility visibility and exclusive control over system configuration, facility registries, user governance, and Federated Learning lifecycle operations.

- **System Dashboard (`/`)**:
  - Views system-wide analytics overview, requisitions, inter-bank transfers, 7-day demand predictions, unresolved alerts, and federated learning status across all blood banks.
- **Blood Bank Management (`/blood-banks`)**:
  - **Full Access:** Create, view, edit, and delete any blood bank record.
  - Inspect storage capacity (`GET /api/v1/blood-banks/{id}/capacity/`) for any blood bank.
- **Hospital Management (`/hospitals`)**:
  - **Full Access:** Create, view, edit, and delete registered client hospitals.
- **User, Role & Audit Management (`/admin`)**:
  - View all user accounts across the entire network.
  - Assign any role (including `SYSTEM_ADMIN`, `BANK_ADMIN`, `BANK_STAFF`, `HOSPITAL_STAFF`, `DONOR`).
  - Associate or detach users from any blood bank or hospital.
  - Activate or deactivate any user account (deactivation immediately revokes all refresh tokens; self-deactivation is blocked).
  - Read immutable role-change audit logs (`/api/v1/user-role-audits/`).
- **Donor & Donation Oversight (`/donors`, `/donations`, `/clinical-screening`)**:
  - Full access across all blood banks, including filtering donors by `blood_bank` or `unassigned`, assigning/reassigning donors to any blood bank (`/assign-bank/`), deleting donors, managing donation camps, recording donations/health screenings, and deleting clinical audit records (donation records, blood units, TTI records).
- **Storage & Cold-Chain Management (`/storage`, `/blood-banks`)**:
  - Full CRUD across all blood banks' storage units, temperature logging, and occupancy/status inspection.
- **System-Wide Inventory & Expiry Management (`/inventory`)**:
  - View aggregated stock (`blood-inventory/`) and individual physical `BloodUnit` records (`inventory/`) across all blood banks.
  - Create units (must start in `QUARANTINE`), transition statuses, record TTI panels, discard units, delete records, and run expired-unit sweeps (`POST /api/v1/inventory/sweep_expired/`) for any blood bank or all banks.
- **Blood Request Monitoring (`/requests`)**:
  - View, create, update, approve, reject, allocate units, dispatch, complete, cancel, and inspect audit events across all hospitals and blood banks.
- **Inter-Bank Sharing & Transfer Oversight (`/sharing`, `/transfers`)**:
  - Full visibility into all shortage reports, surplus listings, bank locations, DSS recommendations, transfers, and dispatch telemetry logs across the grid.
  - Can initiate transfers and run workflow actions across any blood bank (subject to dual-party service validations on handshake endpoints).
- **Federated Learning Administration (`/federated-learning`)**:
  - **Exclusive backend control:** Create, edit, delete, start, stop, and resume managed Flower FL experiments (`/api/v1/analytics/fl-configs/...`).
  - View live round progress, server logs, and any client bank's logs.
  - Activate or roll back verified global model checkpoints (`/fl-models/activate/`, `/fl-models/rollback/`).
  - Generate Non-IID data partitions (`/fl-heterogeneity/partition/`).
  - Train personalized per-bank fine-tuned models (`/fl-personalized/train/`).
  - Register federated bank identities (Ed25519 keypairs; private keys are never stored in PostgreSQL or returned in API responses) and approve, activate, suspend, revoke, renew, rotate keys, or configure allowed experiments (`/fl-network/banks/...`).
- **Demand Forecasting & SHAP Explainability (`/prediction`, `/explainability`)**:
  - Access forecasts, model versions, evaluation metrics, SHAP global/individual explanations, and static plots for any blood bank.
- **Reports & Exports (`/reports`)**:
  - Access and export CSV for **all 9 reports** across all banks (or scoped to a selected bank).
- **System Alerts & Notifications (`/notifications`, `/profile`)**:
  - View, create, edit, resolve, and delete `SystemAlert` records for any bank; manage personal notifications and profile.

---

### B. Blood Bank Administrator (`BANK_ADMIN`)

The Blood Bank Administrator manages daily operations, staff accounts, donors, inventory, requests, and inter-bank sharing **strictly within their assigned blood bank**.

- **Blood Bank Dashboard (`/`)**:
  - Sees bank-scoped analytics overview, requisitions targeting their bank, transfers involving their bank, 7-day demand predictions, unresolved alerts, and FL round summaries.
- **Blood Bank Profile & Capacity (`/blood-banks`)**:
  - Can view all blood banks in the network directory.
  - Can **edit only their own** blood bank's record and inspect **only their own** bank's storage capacity (`/capacity/`).
  - **Cannot** create new blood banks or delete blood banks.
- **Hospital Directory (`/hospitals`)**:
  - **View Only:** Can view the list of registered hospitals; cannot create, edit, or delete hospitals.
- **Staff Management (`/admin`)**:
  - Can view non-admin and same-bank user accounts strictly within their own blood bank.
  - Can assign **only** `BANK_STAFF` or `LAB_TECH` roles to non-admin staff inside their own blood bank.
  - Cannot modify their own role, cannot modify `SYSTEM_ADMIN`/`SUPER_ADMIN`/`BANK_ADMIN` accounts, and cannot manage users from other blood banks.
  - Can activate or deactivate non-admin staff inside their own blood bank (cannot deactivate themselves).
  - Cannot detach staff from their own blood bank or associate staff with a hospital.
  - **Cannot** view global role-change audit logs (`/api/v1/user-role-audits/` requires `SYSTEM_ADMIN`).
- **Donor & Donation Management (`/donors`, `/donations`, `/clinical-screening`)**:
  - Full operational access scoped to their own blood bank (donors registered to, donating at, or booking appointments at their bank).
  - **Admin-only within the bank:** Can **claim/assign unassigned donors** to their own blood bank (`POST /donors/{id}/assign-bank/`) and **delete donor records** (`DELETE /donors/{id}/`).
  - Cannot claim donors already registered with another blood bank.
- **Inventory & Expiry Management (`/inventory`)**:
  - View aggregated inventory and individual `BloodUnit` records for their own bank only.
  - Register units (mandatory `QUARANTINE`), run status transitions, record immutable TTI panels, discard units, and view audit/discard logs for their own bank.
  - **Admin-only within the bank:** Can run the **expired-unit sweep** (`POST /api/v1/inventory/sweep_expired/`) for their own blood bank.
  - Cannot delete physical blood unit records, donation records, or TTI test records.
- **Blood Requests (`/requests`)**:
  - View and process requisitions targeting their own blood bank (approve, reject, allocate own-bank units, dispatch, complete, cancel, inspect shortage recommendations and audit events).
- **Inter-Bank Sharing & Transfers (`/sharing`, `/transfers`)**:
  - Configure location/service radius metadata (`bank-locations/`) for their own blood bank (edit own bank only).
  - Manage shortage reports and surplus listings for their own blood bank.
  - Initiate transfers on behalf of their bank and participate in dual-party handshake actions (`supplier_approve`, `supplier_reject`, `package`, `dispatch` when supplying; `requester_confirm`, `verify_arrival` when requesting; `cancel` or `add_telemetry` when participating).
- **Demand Forecasting, SHAP & Analytics (`/prediction`, `/explainability`, `/reports`)**:
  - Run demand predictions, automated inventory monitoring sweeps, and SHAP explanations scoped to their own bank.
  - Access and export CSV for **all 9 reports**, scoped to their own blood bank.
- **Federated Learning (`/federated-learning`)**:
  - Sees the Federated Learning page in the sidebar and UI.
  - **Backend reality — View Only:** Can view FL status, model lifecycle overview, evaluation summaries, experiment configs, live snapshots, their own bank's client logs (if linked to a reference bank code: `BB-METRO-01`, `BB-HERITAGE-02`, `BB-APEX-03`), experiment comparisons, heterogeneity stats, their own bank's personalized models, and their own bank's federated identity.
  - **Cannot** create/start/stop/resume experiments, roll back/activate checkpoints, generate partitions, train personalized models, or register/revoke federated bank identities (`403 Forbidden`, `IsSystemAdmin`).
- **Alerts & Notifications (`/notifications`, `/profile`)**:
  - Create, update, and resolve `SystemAlert` records for their own bank (cannot delete alerts). Manage personal inbox and profile.

---

### C. Blood Bank Staff (`BANK_STAFF`, alias `LAB_TECH`)

Blood Bank Staff perform day-to-day clinical, phlebotomy, laboratory, inventory, and inter-bank logistics work **within their assigned blood bank**, without administrative governance rights.

- **Key Differences vs. Blood Bank Administrator (`BANK_ADMIN`)**:
  - **No access** to the Admin Console (`/admin`) — cannot manage users, assign roles, or activate/deactivate accounts.
  - **Cannot** edit their blood bank's profile or inspect `/blood-banks/{id}/capacity/`.
  - **Cannot** edit their bank's location/radius metadata (`bank-locations/` write endpoints require `BANK_ADMIN` or `SYSTEM_ADMIN`).
  - **Cannot** delete donor records (`DELETE /donors/{id}/`) or assign unassigned donors to a bank (`POST /donors/{id}/assign-bank/`).
  - **Cannot** run the batch expired-unit sweep (`POST /inventory/sweep_expired/`).
  - **Sidebar hides** `/federated-learning` and `/admin` (though read-only FL backend endpoints allow `IsBankStaff` — see Section 8).
- **Operational Capabilities (All Scoped to Assigned Blood Bank)**:
  - **Dashboard (`/`)**: Same bank-scoped operational dashboard as `BANK_ADMIN`.
  - **Blood Banks & Hospitals (`/blood-banks`, `/hospitals`)**: View-only access to both directories.
  - **Donors & Appointments (`/donors`)**: Register new donors under their bank, update own-bank donors, check eligibility, and confirm/reject/complete/cancel own-bank appointments.
  - **Donations & Screening (`/donations`, `/clinical-screening`)**: Manage own-bank donation camps, record phlebotomy donations, log health screenings, and record immutable TTI panels.
  - **Storage & Cold-Chain (`/storage`)**: Create/update storage units for their bank, view occupancy status, and log temperature readings (excursions automatically generate alerts).
  - **Blood Inventory (`/inventory`)**: View own-bank aggregated stock and physical units, register units in `QUARANTINE`, transition unit statuses, manually discard units, and view audit/discard logs.
  - **Blood Requests (`/requests`)**: View requisitions targeting their bank, approve/reject/allocate own-bank units/dispatch/complete/cancel, and check shortage DSS recommendations.
  - **Inter-Bank Sharing & Transfers (`/sharing`, `/transfers`)**: View network surplus/shortages, manage own-bank shortage reports and surplus listings, initiate transfers, and execute dual-party handshake/dispatch/telemetry/arrival actions when their bank is the designated party.
  - **Demand Forecasting & SHAP (`/prediction`, `/explainability`)**: Run demand forecasts, inventory monitoring sweeps, and SHAP explanations scoped to their own bank.
  - **Reports & Exports (`/reports`)**: Access and export CSV for all 9 reports, scoped to their own blood bank.
  - **Alerts & Profile (`/notifications`, `/profile`)**: Create/update/resolve own-bank `SystemAlert` records (cannot delete), read personal inbox, and update own profile/password.

---

### D. Hospital Staff (`HOSPITAL_STAFF`, alias `HOSPITAL_USER`)

Hospital Staff represent clinical personnel at a registered hospital who check regional blood availability and submit/track blood requisitions for their own hospital.

- **Hospital Dashboard (`/`)**:
  - Displays a simplified hospital view: **own hospital's requisitions** and **regional blood stock aggregates**.
- **Blood Availability Viewing (`/inventory`)**:
  - **View Only (Aggregates):** Can read `GET /api/v1/blood-inventory/` across blood banks (filterable by `blood_bank`, `blood_group`, `component_type`) to find available stock.
  - **No Access to Individual Units:** Cannot access individual physical `BloodUnit` records (`/inventory/`), TTI lab records, audit logs, or discard logs (`403 Forbidden`, `IsBankStaff`).
- **Blood Requests (`/requests`)**:
  - Create requisitions **strictly for their own hospital** (`hospital_id`).
  - Add, update, or remove unallocated line items on their own hospital's requisitions.
  - Track status, fulfillment history, and audit events for their own hospital's requisitions.
  - Mark own-hospital requisitions as **completed** (`POST /complete/`) or **cancel** them (`POST /cancel/`).
  - **Cannot** approve, reject, allocate units, dispatch, or inspect shortage recommendations (`403 Forbidden`, `IsBankStaff`).
- **Blood Bank & Hospital Directories (`/blood-banks`, `/hospitals`)**:
  - **View Only:** Can view registered blood banks and hospitals to identify partner facilities.
- **Reports & Exports (`/reports`)**:
  - **Restricted Access:** Can view and export CSV **only for the `requisitions` report**, scoped to their own hospital. Requesting any of the other 8 reports returns `403 Forbidden`.
- **Notifications & Profile (`/notifications`, `/profile`)**:
  - View and mark read personal notifications (`UserNotification` inbox) and manage own profile/password.
  - **No Access** to `SystemAlert` records (bank-staff only).
- **Donor Portal (`/donor-portal`)**:
  - Technically accessible to any authenticated user; displays only the logged-in user's own donor profile/history if one exists.
- **Explicitly Blocked Modules (`403 Forbidden` & Hidden in Sidebar)**:
  - Donor Management, Donation Records, Clinical & TTI Lab, Storage & Locations, Inter-Bank Sharing, Transfer Tracking, Demand Prediction, Federated Learning, SHAP Explainability, and Admin Console.

---

### E. Donor (`DONOR`)

Donors have a strictly isolated self-service portal for managing their personal donor record, checking eligibility, viewing donation history, and requesting appointments.

- **Donor Dashboard (`/`)**:
  - Displays a personal donor dashboard with their own donor profile summary (if linked) and upcoming public donation camps (`GET /api/v1/camps/`).
- **Personal Donor Portal (`/donor-portal`)**:
  - **Create own donor profile** (`POST /api/v1/donors/register-profile/`) if not yet linked.
  - **View and update safe fields** on their own donor profile (`GET/PATCH /api/v1/donors/me/`), including blood group information.
  - **View donation history** (`GET /api/v1/donors/my-history/`): shows donation number, collection date, volume, donation type, blood bank, camp, derived unit count, and sanitized safety status (`PROCESSING`, `SCREENING_IN_PROGRESS`, `CLEARED`, or `FOLLOW_UP_REQUIRED`).
  - **View vital-sign screening summaries** (`GET /api/v1/donors/my-screenings/`): shows date, weight, hemoglobin, blood pressure, pulse, and eligibility flag **without** internal staff notes.
  - **Check donation eligibility** (`GET /api/v1/donors/my-eligibility/`).
  - **Appointment booking & management** (`/api/v1/appointments/`):
    - Create appointment requests (only when a donor profile exists **and** eligibility checks pass; camp must belong to the chosen blood bank).
    - View, edit (while in `REQUESTED` status), delete (while `REQUESTED`/`REJECTED`/`CANCELLED`), or cancel (`POST /cancel/`) **only their own appointments**.
    - Cannot confirm, reject, or mark appointments completed (bank staff only).
- **Blood Banks Directory (`/blood-banks`)**:
  - **View Only:** Can view participating blood banks and their metadata (useful when selecting a bank for appointments). Cannot access `/capacity/`.
- **Donation Camps & Reference Data**:
  - **View Only:** Can view public donation camps (`/camps/`), blood group reference data (`/blood-types/`), and component types (`/components/`).
- **Notifications & Profile (`/notifications`, `/profile`)**:
  - View and mark read **only their own** `UserNotification` messages (`/user-notifications/` or `/donors/my-notifications/`).
  - Update personal account fields (`first_name`, `last_name`, `phone_number`, `email`) and change password.
- **Explicitly Blocked Modules (`403 Forbidden` & Hidden in Sidebar)**:
  - Hospitals, Donor Management (other donors), Donation Records (bank view), Clinical & TTI Lab, Storage & Locations, Blood Inventory (both aggregated and unit-level), Blood Requests, Inter-Bank Sharing, Transfer Tracking, Demand Prediction, Federated Learning, SHAP Explainability, Reports & Exports, Admin Console, and `SystemAlert` records.

---

## 4. Complete Role-Based Feature Access Matrix

Legend:
- **Full Access:** Can view, create, update, and perform all workflow actions (and delete where audit rules permit).
- **Restricted Access:** Can perform actions strictly scoped to own facility/record, or limited to a subset of operations/reports.
- **View Only:** Read-only access (no create/update/delete or state-changing actions).
- **No Access:** Denied by backend (`403 Forbidden`) and/or hidden in frontend.
- **Not Implemented:** Capability does not exist in the codebase.

| Feature / Module | System Admin | Bank Admin | Bank Staff | Hospital Staff | Donor |
| --- | --- | --- | --- | --- | --- |
| **Authentication (Login, Logout, JWT Refresh)** | Full Access | Full Access | Full Access | Full Access | Full Access |
| **Public Self-Registration (`/register`)** | Not Applicable* | Not Applicable* | Not Applicable* | Not Applicable* | Full Access (creates `DONOR` only) |
| **Own Profile & Password Change** | Full Access | Full Access | Full Access | Full Access | Full Access |
| **Personal Notifications (`UserNotification`)** | Full Access | Full Access | Full Access | Full Access | Full Access |
| **Role-Tailored Dashboard (`/`)** | Full Access (Grid) | Restricted Access (Own Bank) | Restricted Access (Own Bank) | Restricted Access (Own Hospital) | Restricted Access (Own Profile + Camps) |
| **Blood Banks Directory (`GET /blood-banks/`)** | Full Access | Restricted Access (Edit own only; no create/delete) | View Only | View Only | View Only |
| **Blood Bank Capacity (`GET .../capacity/`)** | Full Access | Restricted Access (Own bank only) | Restricted Access (Own bank only)† | No Access | No Access |
| **Hospital Registry (`/hospitals`)** | Full Access | View Only | View Only | View Only | No Access |
| **Admin Console — Users & Roles (`/admin`)** | Full Access | Restricted Access (Own bank non-admin staff; `BANK_STAFF`/`LAB_TECH` roles only) | No Access | No Access | No Access |
| **Role Change Audit Logs (`/user-role-audits/`)** | View Only (All) | No Access | No Access | No Access | No Access |
| **Donor Management (`/donors`)** | Full Access | Restricted Access (Own bank; can assign unassigned & delete) | Restricted Access (Own bank; no assign/delete) | No Access | No Access |
| **Donor Self-Service Portal (`/donor-portal`)** | Restricted Access (Own user only) | Restricted Access (Own user only) | Restricted Access (Own user only) | Restricted Access (Own user only) | Full Access (Own donor profile) |
| **Donation Appointments (`/appointments`)** | Full Access | Restricted Access (Own bank) | Restricted Access (Own bank) | Restricted Access (Own user only) | Restricted Access (Create if eligible; manage own) |
| **Donation Camps (`/camps`)** | Full Access | Restricted Access (Own bank CRUD; read all) | Restricted Access (Own bank CRUD; read all) | View Only | View Only |
| **Donation Records (`/donations`)** | Full Access | Restricted Access (Own bank; no delete) | Restricted Access (Own bank; no delete) | No Access | No Access (Own sanitized history via portal) |
| **Health Screenings (`/screenings`)** | Full Access | Restricted Access (Own bank) | Restricted Access (Own bank) | No Access | No Access (Own vital summary via portal) |
| **Storage Units & Temp Logs (`/storage`)** | Full Access | Restricted Access (Own bank) | Restricted Access (Own bank) | No Access | No Access |
| **Bank Locations & Radii (`/bank-locations/`)** | Full Access | Restricted Access (Edit own bank; read all) | View Only | No Access | No Access |
| **Aggregated Blood Inventory (`/blood-inventory/`)** | View Only (All) | View Only (Own bank) | View Only (Own bank) | View Only (All banks) | No Access |
| **Physical Blood Units (`/inventory/`)** | Full Access | Restricted Access (Own bank; no delete) | Restricted Access (Own bank; no delete) | No Access | No Access |
| **Expired Unit Sweep (`POST .../sweep_expired/`)** | Full Access | Restricted Access (Own bank) | No Access | No Access | No Access |
| **TTI Infectious Test Records (`/tti-tests/`)** | Full Access (Immutable update; can delete) | Restricted Access (Own bank POST/read; no update/delete) | Restricted Access (Own bank POST/read; no update/delete) | No Access | No Access |
| **Inventory Audit & Discard Logs** | View Only (All) | View Only (Own bank) | View Only (Own bank) | No Access | No Access |
| **Blood Requisitions (`/requests`)** | Full Access | Restricted Access (Own bank processing) | Restricted Access (Own bank processing) | Restricted Access (Own hospital create/track/complete/cancel) | No Access |
| **Requisition Shortage DSS Recommendations** | View Only (All) | View Only (Own bank) | View Only (Own bank) | No Access | No Access |
| **Shortage Reports & Surplus Listings (`/sharing`)** | Full Access | Restricted Access (Own bank writes; read network) | Restricted Access (Own bank writes; read network) | No Access | No Access |
| **Inter-Bank Transfers (`/transfers`)** | Full Access | Restricted Access (Own bank dual-party workflow) | Restricted Access (Own bank dual-party workflow) | No Access | No Access |
| **Transfer Dispatch & Cold-Chain Telemetry** | Full Access | Restricted Access (Participating bank) | Restricted Access (Participating bank) | No Access | No Access |
| **System Alerts (`SystemAlert`)** | Full Access | Restricted Access (Own bank; no delete) | Restricted Access (Own bank; no delete) | No Access | No Access |
| **Demand Prediction (`/prediction`)** | Full Access (All banks) | Restricted Access (Own bank) | Restricted Access (Own bank) | No Access | No Access |
| **Inventory Monitoring Sweep (`/inventory-monitor/`)** | Full Access | Restricted Access (Own bank) | Restricted Access (Own bank) | No Access | No Access |
| **SHAP Explainability (`/explainability`)** | Full Access (All banks) | Restricted Access (Own bank) | Restricted Access (Own bank) | No Access | No Access |
| **FL Monitoring & Read-Only Metrics** | View Only (All + Server Logs) | View Only (Own bank logs) | View Only (Backend allowed; hidden in UI)‡ | No Access | No Access |
| **FL Experiment Controls (Create/Start/Stop/Resume)** | Full Access | No Access | No Access | No Access | No Access |
| **FL Checkpoint Activate / Rollback** | Full Access | No Access | No Access | No Access | No Access |
| **FL Non-IID Partition Generation** | Full Access | No Access | No Access | No Access | No Access |
| **FL Personalized Model Training** | Full Access | No Access | No Access | No Access | No Access |
| **FL Bank Identity Management (Ed25519)** | Full Access | View Only (Own ref bank) | View Only (Backend allowed; hidden in UI)‡ | No Access | No Access |
| **Operational Reports & CSV Export (`/reports`)** | Full Access (All 9 reports) | Restricted Access (All 9, own bank) | Restricted Access (All 9, own bank) | Restricted Access (`requisitions` report only, own hospital) | No Access |
| **SMS / Push / External Email Alerts** | Not Implemented§ | Not Implemented§ | Not Implemented§ | Not Implemented§ | Not Implemented§ |

*\*Public registration always creates `DONOR` accounts; privileged roles are provisioned by `SYSTEM_ADMIN`.*
*†`GET /api/v1/blood-banks/{id}/capacity/` checks `IsBankAdminOwnerOrSystemAdmin` (`SAFE_METHODS` allowed), then scopes to `caller_bank == blood_bank.id`.*
*‡See Section 8 for the exact frontend/backend discrepancy on Federated Learning.*
*§Default email backend is Django's console backend (`django.core.mail.backends.console.EmailBackend`); external delivery channels depend on production environment configuration.*

---

## 5. Module-Wise Detailed Explanation

### 5.1 Authentication, Account & RBAC Governance
- **What it does:** Handles registration, login (by username or email), JWT access/refresh token issuance and rotation, logout token blacklisting, profile editing, password change, and email-based password reset.
- **Why it exists:** Ensures every clinical action is authenticated, traceable, and isolated to the correct facility or donor.
- **Interactions:** Provides identity, `role`, `blood_bank_id`, and `hospital_id` claims used by every backend permission class and queryset filter. Role changes are recorded in `UserRoleAudit` and immediately revoke active refresh tokens.

### 5.2 Blood Bank, Hospital & Storage Management
- **What it does:** Maintains registries of participating blood banks, client hospitals, cold-storage assets (coolers, freezers, agitators), and storage temperature logs.
- **Why it exists:** Provides the physical and geographic foundation for inventory tracking, cold-chain safety, and inter-bank routing.
- **Key restriction:** Only `SYSTEM_ADMIN` can register/delete blood banks or hospitals. When a temperature reading falls outside `[target_temp_min, target_temp_max]`, the backend automatically creates a `CRITICAL` `SystemAlert` and notifies bank staff.

### 5.3 Donor, Screening, Appointment & Donation Management
- **What it does:** Tracks donor demographics, blood groups, pre-donation vital-sign screenings, eligibility rules, appointment booking/review, donation camps, and phlebotomy collection records.
- **Why it exists:** Separates public donor self-service from clinical phlebotomy records while enforcing eligibility before booking or collection.
- **Interactions:** Recording a donation calls `DonationService.process_phlebotomy_intake(...)`, linking the donor, camp, phlebotomist, and blood bank. Pre-donation screenings and appointment decisions trigger `UserNotification` messages to the donor's account.

### 5.4 Blood Inventory, TTI Quarantine & Expiry Management
- **What it does:** Tracks both **real-time aggregate counts** (`BloodInventory`) and **individual barcoded units** (`BloodUnit`) through a controlled state machine (`QUARANTINE` → `TESTED_SAFE` → `AVAILABLE` → `RESERVED` → `IN_TRANSIT` / `ISSUED_PATIENT` / `EXPIRED` / `DISCARDED_BIOHAZARD`).
- **Why it exists:** Prevents unsafe or expired blood from being issued. Every new unit is forced into `QUARANTINE` pending mandatory TTI (HIV, HBsAg, HCV, Syphilis, Malaria) screening.
- **Interactions:** Certified TTI records are immutable. Status transitions and discards write tamper-evident `InventoryAuditLog` and `DiscardLog` entries. `BANK_ADMIN` and `SYSTEM_ADMIN` can run `sweep_expired` to transition overdue units.

### 5.5 Hospital Blood Requisitions
- **What it does:** Allows hospitals to submit urgent or routine blood requests with component/blood-group line items and track them through approval, unit allocation, dispatch, completion, or cancellation.
- **Why it exists:** Digitizes hospital-to-blood-bank fulfillment with a full audit trail (`RequisitionAuditEvent` and `FulfillmentLog`).
- **Interactions:** If a requisition has unfilled shortfall, bank staff can call `shortage-recommendations/` to hand the deficit directly to the inter-bank transfer Decision Support System (DSS).

### 5.6 Inter-Bank Blood Sharing, Shortage Management & Cold-Chain Transfers
- **What it does:** Connects depleted blood banks with nearby surplus stock using active `ShortageReport` entries, `SurplusListing` advertisements, and a ranked DSS recommender. Manages transfers through a **dual-party handshake**:
  1. Requesting bank initiates transfer.
  2. Supplying bank approves & atomically reserves units (or rejects with a reason).
  3. Requesting bank confirms acceptance.
  4. Supplying bank packages and dispatches with container code, courier, and dispatch temperature.
  5. Cold-chain telemetry readings can be logged during transit.
  6. Requesting bank verifies arrival temperature and target storage unit (ingesting safe units or discarding breached ones).
- **Why it exists:** Reduces blood shortages and prevents wastage of near-expiry units while maintaining cold-chain safety.
- **Key restriction:** Dual-party ownership is strictly enforced—only the supplying bank can approve/reject/package/dispatch, and only the requesting bank can confirm/verify arrival.

### 5.7 Blood Demand Forecasting
- **What it does:** Generates multi-day (1–30 day) blood demand forecasts and compares predicted demand against current stock using `fedavg_lstm` (default), LSTM, GRU, or XGBoost models.
- **Why it exists:** Helps blood banks proactively spot upcoming deficits before emergency shortages happen.
- **Interactions:** Persists forecast records (`DemandForecastRecord`) used in reports and the automated inventory monitoring sweep (`/inventory-monitor/run/`).

### 5.8 Federated Learning (Simple Explanation for Demonstrations)
- **What it does:** Enables multiple blood banks (such as `BB-METRO-01`, `BB-HERITAGE-02`, and `BB-APEX-03`) to collaboratively train a **shared global demand-forecasting model** using the **Flower framework** and sample-weighted **FedAvg (`WeightedFedAvg`)**.
- **Why it exists:** Blood banks cannot freely share raw patient or donor records because of privacy and regulatory restrictions. In Federated Learning, each bank trains locally on its own data and shares **only model weight updates** with the central server.
- **What the application supports:**
  - Managed Flower experiment configurations with live progress, logs, and run comparison.
  - Checkpoint versioning, activation, and rollback to verified models.
  - Non-IID data heterogeneity inspection and research partitioning.
  - Personalized fine-tuning per blood bank (especially helpful for rare blood groups).
  - Federated bank identity management using Ed25519 public keys (private keys are never stored in PostgreSQL or returned over HTTP).

### 5.9 Secure Aggregation (Simple Explanation for Demonstrations)
- **What it does:** Implements the **Bonawitz et al. (2017) Secure Aggregation protocol** (`BONAWITZ_2017_X25519_AES256GCM_SHAMIR_Z2P64`) over Flower rounds.
- **Why it exists:** Even without raw data, sharing individual model updates could theoretically leak sensitive information to a curious central server. Secure Aggregation hides each individual bank's update using cryptographic masks:
  1. **Advertise:** Banks generate temporary X25519 keypairs for the round.
  2. **Share:** Banks split secret mask seeds with Shamir `(t, n)` threshold sharing and encrypt shares with AES-256-GCM so the server only routes unreadable ciphertexts.
  3. **Mask:** Each bank adds random self-masks and pairwise masks to its update modulo `2^64`.
  4. **Unmask:** Surviving banks help cancel out the masks so the server recovers **only the combined average**, never any individual bank's update.
- **Security boundary:** Protects against an honest-but-curious server and safely aborts (`QUORUM_NOT_MET`) if active clients drop below the threshold `t`. (Byzantine gradient filtering against actively malicious clients is noted in code as outside this protocol's scope.)

### 5.10 SHAP Explainability
- **What it does:** Provides global feature importance and individual prediction explanations (using Shapley values for XGBoost and Integrated Gradients for neural models like LSTM/GRU) plus natural-language clinical narratives and static plots (`beeswarm`, `bar`, `waterfall`).
- **Why it exists:** Clinical staff should not rely blindly on "black-box" AI numbers. Explainability shows *why* a spike or dip in blood demand is predicted (e.g., elective surgeries, dengue surge, or baseline trends).
- **Access:** Bank staff, bank admins, and system admins only (scoped to own bank for non-admins when passing a bank UUID).

### 5.11 Notifications, Alerts & Operational Reports
- **What it does:** Separates **facility-wide operational alerts** (`SystemAlert` — low stock, expiry, cold-chain excursions, shortages) from **personal user inbox messages** (`UserNotification` — appointment confirmations, screening results, account activations, requisition updates). Operational Reports support JSON preview and RFC-4180 CSV export across 9 report types: `inventory`, `donations`, `donors`, `requisitions`, `transfers`, `wastage`, `expired`, `forecasts`, and `federated`.

---

## 6. Role-Specific User Workflows

### System Administrator (`SYSTEM_ADMIN`)
1. Log in at `/login` → opens **System Dashboard** (`/`).
2. Review system-wide alerts, inventory levels, and pending requisitions.
3. Manage participating facilities in **Blood Banks** (`/blood-banks`) and **Hospitals** (`/hospitals`).
4. Manage accounts, roles, facility links, and audit trails in **Admin Console** (`/admin`).
5. Configure, start, monitor, stop, or resume Flower training runs in **Federated Learning** (`/federated-learning`), activate/roll back checkpoints, and approve federated bank identities.
6. Export network-wide operational CSV reports from **Reports & Exports** (`/reports`).

### Blood Bank Administrator (`BANK_ADMIN`)
1. Log in at `/login` → opens **Blood Bank Dashboard** (`/`).
2. Review own-bank stock, expiring units, alerts, and incoming requisitions.
3. Manage same-bank non-admin staff roles (`BANK_STAFF` / `LAB_TECH`) and active status in **Admin Console** (`/admin`).
4. Claim unassigned donors if needed, manage donations and TTI quarantine in **Donors** (`/donors`), **Donations** (`/donations`), and **Clinical & TTI Lab** (`/clinical-screening`).
5. Run expired-unit sweeps and maintain **Blood Inventory** (`/inventory`) and **Storage & Locations** (`/storage`).
6. Process hospital requisitions in **Blood Requests** (`/requests`) and coordinate surplus/shortage sharing in **Inter-Bank Sharing** (`/sharing`) and **Transfer Tracking** (`/transfers`).
7. Review own-bank forecasts, SHAP explanations, FL read-only metrics, and export bank-scoped CSV reports (`/reports`).

### Blood Bank Staff (`BANK_STAFF`)
1. Log in at `/login` → opens **Blood Bank Staff Dashboard** (`/`).
2. Register donors and review pending appointments in **Donor Management** (`/donors`).
3. Record pre-donation screenings, camps, and phlebotomy donations in **Donation Records** (`/donations`) and **Clinical & TTI Lab** (`/clinical-screening`).
4. Register collected units (entering `QUARANTINE`), record TTI results, update unit statuses, and log cooler temperatures in **Blood Inventory** (`/inventory`) and **Storage & Locations** (`/storage`).
5. Allocate units, approve/reject, and dispatch hospital requisitions in **Blood Requests** (`/requests`).
6. Post shortage/surplus updates and execute dual-party transfer steps and cold-chain logs in **Inter-Bank Sharing** (`/sharing`) and **Transfer Tracking** (`/transfers`).
7. Check **Demand Prediction** (`/prediction`), **SHAP Explainability** (`/explainability`), and export bank-scoped CSV reports (`/reports`).

### Hospital Staff (`HOSPITAL_STAFF`)
1. Log in at `/login` → opens **Hospital Dashboard** (`/`).
2. Check available blood stocks across partner banks in **Blood Inventory** (`/inventory` — aggregate view only).
3. Submit a new request for their own hospital in **Blood Requests** (`/requests`) and add blood group/component line items.
4. Track request status from `PENDING` through `APPROVED`, `ALLOCATED`, and `DISPATCHED`.
5. Confirm receipt (`COMPLETED`) or cancel (`CANCELLED`) when needed.
6. Check personal updates in **Notifications** (`/notifications`) and export own-hospital requisition reports in **Reports & Exports** (`/reports`).

### Donor (`DONOR`)
1. Register a public account at `/register` (automatically assigned `DONOR` role).
2. Log in at `/login` → opens **Donor Dashboard** (`/`), showing personal profile status and upcoming donation camps.
3. Open **Donor Portal** (`/donor-portal`) to create or update their donor profile and blood group details.
4. Check donation eligibility and view past donation history and vital-sign screening summaries.
5. Book a donation appointment (if eligible) at a participating blood bank or camp, and cancel if plans change.
6. Check appointment/screening notifications in **Notifications** (`/notifications`) and manage account details in **User Profile** (`/profile`).

---

## 7. Navigation, Dashboard & Facility-Association Differences

### Sidebar Menu Visibility by Role

| Sidebar Item | Route | System Admin | Bank Admin | Bank Staff | Hospital Staff | Donor |
| --- | --- | :---: | :---: | :---: | :---: | :---: |
| Dashboard | `/` | Yes | Yes | Yes | Yes | Yes |
| Donor Portal | `/donor-portal` | Yes | Yes | Yes | Yes | Yes |
| Blood Banks | `/blood-banks` | Yes | Yes | Yes | Yes | Yes |
| Hospitals | `/hospitals` | Yes | Yes | Yes | Yes | No |
| Donor Management | `/donors` | Yes | Yes | Yes | No | No |
| Donation Records | `/donations` | Yes | Yes | Yes | No | No |
| Clinical & TTI Lab | `/clinical-screening` | Yes | Yes | Yes | No | No |
| Storage & Locations | `/storage` | Yes | Yes | Yes | No | No |
| Blood Inventory | `/inventory` | Yes | Yes | Yes | Yes | No |
| Blood Requests | `/requests` | Yes | Yes | Yes | Yes | No |
| Inter-Bank Sharing | `/sharing` | Yes | Yes | Yes | No | No |
| Transfer Tracking | `/transfers` | Yes | Yes | Yes | No | No |
| Demand Prediction | `/prediction` | Yes | Yes | Yes | No | No |
| Federated Learning | `/federated-learning` | Yes | Yes | **No (UI hidden)** | No | No |
| SHAP Explainability | `/explainability` | Yes | Yes | Yes | No | No |
| Reports & Exports | `/reports` | Yes | Yes | Yes | Yes | No |
| Admin Console | `/admin` | Yes | Yes | No | No | No |
| Notifications | `/notifications` | Yes | Yes | Yes | Yes | Yes |
| User Profile | `/profile` | Yes | Yes | Yes | Yes | Yes |

### Dashboard Opened After Login
- All roles navigate to `/` (`DashboardPage.jsx`), which dynamically adapts its data loading and layout based on role:
  - **`SYSTEM_ADMIN`:** Network-wide operational overview, forecasts, transfers, requisitions, alerts, and FL status.
  - **`BANK_ADMIN` & `BANK_STAFF`:** Bank-scoped operational overview, forecasts, transfers, requisitions, alerts, and FL status.
  - **`HOSPITAL_STAFF`:** Own-hospital requisitions and regional stock aggregates.
  - **`DONOR`:** Personal donor profile summary and upcoming donation camps.

### How Users Are Associated with Facilities
- `CustomUser` stores two nullable foreign keys: `blood_bank` (`hospitals.BloodBank`) and `hospital` (`hospitals.Hospital`).
- If a `BANK_ADMIN` or `BANK_STAFF` user has **no `blood_bank` assigned**, bank-scoped querysets return **empty results** (or `403` on writes).
- If a `HOSPITAL_STAFF` user has **no `hospital` assigned**, hospital-scoped requisition querysets return **empty results** (or `403` on creation).
- If a `DONOR` user has **no linked `Donor` record** yet, they can self-create one in `/donor-portal` (`register-profile`).
- The sidebar footer displays the user's `blood_bank_name`, `hospital_name`, `"Federated Grid Authority"` (for `SYSTEM_ADMIN`), or `"Registered User"`.

---

## 8. Permission Restrictions & Frontend/Backend Discrepancies

The table below documents every confirmed discrepancy between frontend visibility and backend enforcement so evaluators and developers rely on the **actual enforced backend permission**:

| Area | Frontend Behavior | Actual Backend Enforcement | Notes |
| --- | --- | --- | --- |
| **Federated Learning Page (`/federated-learning`)** | Hidden from `BANK_STAFF` (`GRID_ADMINISTRATORS` only in `Sidebar.jsx` and `App.jsx`). | Read-only FL endpoints use `IsBankStaff` (allow `BANK_STAFF`, `BANK_ADMIN`, `SYSTEM_ADMIN`). All FL write/control endpoints use `IsSystemAdmin`. | `BANK_STAFF` has backend read-only access even though the UI hides the route. Conversely, `BANK_ADMIN` sees the page in the UI, but any admin control action returns `403 Forbidden`. |
| **Blood Inventory (`/inventory`)** | Shown to `HOSPITAL_STAFF`. | `blood-inventory/` (aggregates) allows `IsClinicalStaff` (including hospitals). `inventory/` (individual units) requires `IsBankStaff`. | Hospital staff can check aggregate stock only; unit-level barcodes and TTI details are blocked. |
| **Reports & Exports (`/reports`)** | Shown to `HOSPITAL_STAFF`. | `OperationalReportView` allows `HOSPITAL_STAFF` **only** for `report_type=requisitions`. | Attempting to access the other 8 reports returns `403 Forbidden`. |
| **Blood Bank Capacity (`GET /blood-banks/{id}/capacity/`)** | Directory `/blood-banks` is shown to all authenticated roles. | Enforces `IsBankAdminOwnerOrSystemAdmin` (`SAFE_METHODS`) + checks `caller_bank == blood_bank.id`. | Donors and hospital staff can see basic bank directory info but cannot inspect internal storage capacity. |
| **Donor Portal (`/donor-portal`)** | Visible to all authenticated users in `Sidebar.jsx`. | Endpoints require `IsAuthenticated` and isolate data strictly to `user=request.user`. | Non-donors only see empty/unlinked state unless they have a donor profile linked to their own account. |

### Key Hard Security Restrictions
- **No self-escalation:** Public registration cannot assign staff/admin roles or facility links.
- **No self-lockout:** Users cannot deactivate their own account, and `BANK_ADMIN` cannot change their own role.
- **Immutable audit records:**
  - `UserRoleAudit` is read-only (`SYSTEM_ADMIN` only).
  - `InfectiousTestRecord` (TTI panels) cannot be updated via `PATCH`/`PUT`.
  - `BloodTransfer` cannot be directly edited or deleted; all transitions must go through workflow actions.
  - `BloodUnit` status cannot be changed via `PATCH`/`PUT` — must use `/transition/` or `/discard/`.
  - `DonationRecord` and `BloodUnit` cannot be deleted by bank staff.
  - `CustomUser` accounts cannot be deleted via `/users/` — deactivation (`/set-active/`) must be used instead.

---

## 9. Partially Implemented, Limited, or Unavailable Features

1. **Federated Bank Code Mapping (`_caller_reference_bank_code`)**:
   - In `analytics/fl_views.py`, linking a logged-in bank user to a Flower reference client (`BB-METRO-01`, `BB-HERITAGE-02`, `BB-APEX-03`) matches substrings of the blood bank's `license_number` and `name`. Banks with custom names outside those three patterns will see empty client-scoped personalized model and identity lists until mapped.
2. **External Notification Channels**:
   - By default, Django uses `django.core.mail.backends.console.EmailBackend` for password reset emails (safe local dev behavior). Production SMTP/SMS/push gateways are not active unless configured via environment variables.
3. **Byzantine / Malicious-Server Attestation**:
   - Secure Aggregation protects against an honest-but-curious server and enforces quorum `t`. Full malicious-server PKI attestation and Byzantine gradient filtering (e.g., Krum) are explicitly outside its current implementation scope.
4. **Role-Specific Login Redirects**:
   - All roles currently redirect to `/` after login rather than separate URLs like `/donor-portal` or `/admin`; `/` dynamically renders role-appropriate dashboard content.
5. **Delete User Account / Reset Database**:
   - Deliberately not available via the API to preserve clinical and regulatory audit trails.

---

## 10. Glossary of Technical Terms

| Term | Plain-Language Meaning |
| --- | --- |
| **RBAC (Role-Based Access Control)** | A security model that decides what a user can view or do based on their assigned role (e.g., `BANK_STAFF` vs. `SYSTEM_ADMIN`). |
| **Tenant Isolation** | Keeping each blood bank's or hospital's private operational records separated so one facility cannot access another's internal data. |
| **JWT (JSON Web Token)** | A signed digital pass sent after login (`access` + `refresh` tokens). Used in the `Authorization: Bearer <token>` header to prove identity on every API request. |
| **Token Rotation & Blacklisting** | Issuing a new refresh token on each refresh and invalidating old or logged-out tokens so stolen tokens cannot be reused. |
| **TTI (Transfusion-Transmissible Infection)** | Mandatory lab screening for HIV, Hepatitis B (HBsAg), Hepatitis C (HCV), Syphilis, and Malaria before a blood unit can leave `QUARANTINE`. |
| **PRBC / FFP / Platelets** | Common blood components: Packed Red Blood Cells, Fresh Frozen Plasma, and Platelet Concentrate, each with different shelf lives and storage temperatures. |
| **Cold-Chain Telemetry** | Temperature tracking during storage or transit to verify blood stays within safe clinical temperature limits. |
| **DSS (Decision Support System)** | An automated recommendation helper that ranks nearby blood banks with safe surplus stock to resolve shortages quickly. |
| **Federated Learning (FL)** | A privacy-preserving way for multiple blood banks to jointly train one AI forecasting model **without sharing raw patient or donor data**. |
| **FedAvg (Federated Averaging)** | The method of combining locally trained model updates from participating blood banks, weighted by how much data each bank has. |
| **Non-IID Data** | Real-world data where different blood banks have different demand patterns and blood group distributions (not identical or evenly distributed). |
| **Secure Aggregation (SecAgg)** | Cryptographic masking (Bonawitz et al., 2017) that ensures the central server only sees the *combined average* of bank updates, never an individual bank's update. |
| **SHAP / Integrated Gradients** | Explainable AI methods that show which factors (e.g., surgeries, seasonal surges) pushed a blood demand forecast higher or lower. |
