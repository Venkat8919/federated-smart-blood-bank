# Database Design Specification: Federated Smart Blood Bank

**Project Name:** Federated Smart Blood Bank  
**Document Version:** 1.0.0  
**Database Engine:** PostgreSQL 16  
**Author:** Senior Software Architect & Technical Lead  

---

## 1. Entity Relationship Diagram (ERD)

```mermaid
erDiagram
    CustomUser ||--o{ UserRoleAudit : "audits"
    BloodBank ||--o{ CustomUser : "employs"
    Hospital ||--o{ CustomUser : "employs"
    BloodBank ||--o{ StorageUnit : "contains"
    
    Donor ||--o{ HealthScreening : "undergoes"
    Donor ||--o{ DonationRecord : "donates"
    BloodBank ||--o{ DonationRecord : "collects"
    DonationCamp ||--o{ DonationRecord : "hosts"
    
    DonationRecord ||--o{ BloodUnit : "yields"
    BloodComponentType ||--o{ BloodUnit : "classifies"
    StorageUnit ||--o{ BloodUnit : "stores"
    BloodUnit ||--o{ InfectiousTestRecord : "tested_by"
    BloodUnit ||--o{ InventoryAuditLog : "tracks"
    BloodUnit ||--o{ DiscardLog : "discards"
    
    Hospital ||--o{ BloodRequisition : "issues"
    BloodRequisition ||--o{ RequisitionItem : "contains"
    BloodComponentType ||--o{ RequisitionItem : "specifies"
    RequisitionItem ||--o{ FulfillmentLog : "allocates"
    BloodUnit ||--o{ FulfillmentLog : "fulfills"
    BloodUnit ||--o{ CrossMatchLog : "evaluates"
    
    BloodBank ||--o{ DemandForecast : "forecasts"
    DemandForecast ||--o{ SHAPExplanation : "explains"
    
    FLSession ||--o{ FLTrainingRound : "executes"
    FLTrainingRound ||--o{ FLClientParticipation : "involves"
    BloodBank ||--o{ FLClientParticipation : "participates"
    FLSession ||--o{ FLGlobalWeightRegistry : "generates"
    
    BloodBank ||--o{ SurplusListing : "declares"
    BloodBank ||--o{ TransferRequest : "initiates_as_requester"
    BloodBank ||--o{ TransferRequest : "receives_as_supplier"
    TransferRequest ||--o{ TransferRecommendation : "guided_by"
    TransferRequest ||--o{ TransferDispatch : "dispatches"
    TransferDispatch ||--o{ ColdChainLog : "monitors"
    BloodUnit ||--o{ TransferDispatch : "transfers"

    BloodBank ||--o{ SystemAlert : "receives"
```

---

## 2. Enumerated Types (Enums)

To enforce domain integrity at the database level, the following custom PostgreSQL ENUM types are defined:

```sql
-- Blood Group Systems (ABO and Rh factor)
CREATE TYPE blood_group_enum AS ENUM (
    'A_POSITIVE', 'A_NEGATIVE',
    'B_POSITIVE', 'B_NEGATIVE',
    'AB_POSITIVE', 'AB_NEGATIVE',
    'O_POSITIVE', 'O_NEGATIVE'
);

-- Blood Components separated from Whole Blood
CREATE TYPE component_type_enum AS ENUM (
    'WHOLE_BLOOD',
    'PACKED_RED_BLOOD_CELLS',
    'FRESH_FROZEN_PLASMA',
    'PLATELET_CONCENTRATE',
    'CRYOPRECIPITATE'
);

-- Blood Unit Inventory Lifecycle States
CREATE TYPE unit_status_enum AS ENUM (
    'COLLECTED',
    'QUARANTINE',
    'TESTED_SAFE',
    'AVAILABLE',
    'RESERVED',
    'IN_TRANSIT',
    'TRANSFERRED',
    'ISSUED_PATIENT',
    'EXPIRED',
    'DISCARDED_BIOHAZARD'
);

-- TTI Screening Test Status
CREATE TYPE test_result_enum AS ENUM (
    'PENDING',
    'NON_REACTIVE',
    'REACTIVE',
    'CONFIRMED_POSITIVE',
    'INDETERMINATE'
);

-- Requisition Clinical Urgency
CREATE TYPE urgency_level_enum AS ENUM (
    'ROUTINE',
    'URGENT',
    'EMERGENCY_CODE_RED'
);

-- Requisition Lifecycle
CREATE TYPE requisition_status_enum AS ENUM (
    'PENDING',
    'PARTIALLY_ALLOCATED',
    'ALLOCATED',
    'DISPATCHED',
    'COMPLETED',
    'CANCELLED'
);

-- Inter-Bank Transfer Lifecycle
CREATE TYPE transfer_status_enum AS ENUM (
    'PROPOSED',
    'REQUESTED',
    'SUPPLIER_APPROVED',
    'SUPPLIER_REJECTED',
    'REQUESTER_CONFIRMED',
    'PACKAGED',
    'IN_TRANSIT',
    'DELIVERED_VERIFIED',
    'REJECTED_ON_ARRIVAL',
    'CANCELLED'
);

-- System User Roles
CREATE TYPE user_role_enum AS ENUM (
    'SUPER_ADMIN',
    'BANK_ADMIN',
    'LAB_TECH',
    'HOSPITAL_USER',
    'DONOR'
);

-- Alert Severity Levels
CREATE TYPE alert_severity_enum AS ENUM (
    'INFO',
    'WARNING',
    'CRITICAL'
);
```

---

## 3. Schema Definitions & Table Specifications

### 3.1 Authentication & Organizational Entities

#### `accounts_customuser`
Extends Django's `AbstractUser` with domain-specific multi-tenant associations.

| Column | Data Type | Constraints | Description |
| :--- | :--- | :--- | :--- |
| `id` | `UUID` | PRIMARY KEY, DEFAULT `gen_random_uuid()` | Unique user identifier. |
| `username` | `VARCHAR(150)` | UNIQUE, NOT NULL | Login username. |
| `email` | `VARCHAR(254)` | UNIQUE, NOT NULL | Contact/login email. |
| `password` | `VARCHAR(128)` | NOT NULL | PBKDF2/Argon2 password hash. |
| `role` | `user_role_enum` | NOT NULL | User's operational role. |
| `blood_bank_id` | `UUID` | NULLABLE, FK `facilities_bloodbank.id` ON DELETE SET NULL | Associated blood bank (if staff). |
| `hospital_id` | `UUID` | NULLABLE, FK `facilities_hospital.id` ON DELETE SET NULL | Associated hospital (if hospital user). |
| `phone_number` | `VARCHAR(20)` | NULLABLE | Contact telephone. |
| `is_active` | `BOOLEAN` | NOT NULL, DEFAULT `TRUE` | Account active status. |
| `date_joined` | `TIMESTAMPTZ` | NOT NULL, DEFAULT `NOW()` | Timestamp created. |

#### `facilities_bloodbank`
Profiles licensed blood bank establishments.

| Column | Data Type | Constraints | Description |
| :--- | :--- | :--- | :--- |
| `id` | `UUID` | PRIMARY KEY, DEFAULT `gen_random_uuid()` | Blood bank ID. |
| `name` | `VARCHAR(255)` | NOT NULL | Official name of blood center. |
| `license_number` | `VARCHAR(100)` | UNIQUE, NOT NULL | Regulatory license/registration. |
| `contact_email` | `VARCHAR(254)` | NOT NULL | Official email. |
| `contact_phone` | `VARCHAR(20)` | NOT NULL | Official 24/7 hotline. |
| `address_line` | `TEXT` | NOT NULL | Physical address. |
| `city` | `VARCHAR(100)` | NOT NULL | City name. |
| `state` | `VARCHAR(100)` | NOT NULL | State / Province. |
| `postal_code` | `VARCHAR(20)` | NOT NULL | Postal code. |
| `latitude` | `DECIMAL(9,6)` | NOT NULL | Geolocation latitude. |
| `longitude` | `DECIMAL(9,6)` | NOT NULL | Geolocation longitude. |
| `is_active` | `BOOLEAN` | NOT NULL, DEFAULT `TRUE` | Operating flag. |
| `created_at` | `TIMESTAMPTZ` | NOT NULL, DEFAULT `NOW()` | Creation timestamp. |

#### `facilities_storageunit`
Physical cold storage equipment inside a blood bank.

| Column | Data Type | Constraints | Description |
| :--- | :--- | :--- | :--- |
| `id` | `UUID` | PRIMARY KEY, DEFAULT `gen_random_uuid()` | Storage unit ID. |
| `blood_bank_id` | `UUID` | NOT NULL, FK `facilities_bloodbank.id` ON DELETE CASCADE | Parent blood bank. |
| `unit_name` | `VARCHAR(100)` | NOT NULL | E.g., "Walk-in Cooler 01", "Platelet Agitator A". |
| `target_temp_min` | `DECIMAL(4,2)` | NOT NULL | Min permissible temp (°C). |
| `target_temp_max` | `DECIMAL(4,2)` | NOT NULL | Max permissible temp (°C). |
| `capacity_units` | `INTEGER` | NOT NULL, CHECK (`capacity_units > 0`) | Max unit capacity. |
| `is_operational` | `BOOLEAN` | NOT NULL, DEFAULT `TRUE` | Maintenance flag. |

#### `facilities_hospital`
Client hospitals that requisition blood.

| Column | Data Type | Constraints | Description |
| :--- | :--- | :--- | :--- |
| `id` | `UUID` | PRIMARY KEY, DEFAULT `gen_random_uuid()` | Hospital ID. |
| `name` | `VARCHAR(255)` | NOT NULL | Hospital facility name. |
| `license_number` | `VARCHAR(100)` | UNIQUE, NOT NULL | Hospital accreditation ID. |
| `trauma_level` | `INTEGER` | CHECK (`trauma_level BETWEEN 1 AND 4`) | Trauma center tier (1 highest). |
| `latitude` | `DECIMAL(9,6)` | NOT NULL | Geolocation latitude. |
| `longitude` | `DECIMAL(9,6)` | NOT NULL | Geolocation longitude. |
| `contact_phone` | `VARCHAR(20)` | NOT NULL | Emergency desk phone. |
| `is_active` | `BOOLEAN` | NOT NULL, DEFAULT `TRUE` | Active status. |

---

### 3.2 Donor & Phlebotomy Entities

#### `donors_donor`
Registered voluntary/replacement blood donors.

| Column | Data Type | Constraints | Description |
| :--- | :--- | :--- | :--- |
| `id` | `UUID` | PRIMARY KEY, DEFAULT `gen_random_uuid()` | Unique donor ID. |
| `user_id` | `UUID` | UNIQUE, NULLABLE, FK `accounts_customuser.id` | Associated portal user. |
| `first_name` | `VARCHAR(100)` | NOT NULL | Donor first name. |
| `last_name` | `VARCHAR(100)` | NOT NULL | Donor last name. |
| `national_id` | `VARCHAR(50)` | UNIQUE, NOT NULL | National ID (SSN/Aadhaar/Passport). |
| `date_of_birth` | `DATE` | NOT NULL | Date of birth (age $\ge 18$). |
| `gender` | `VARCHAR(20)` | NOT NULL | Gender identifier. |
| `blood_group` | `blood_group_enum` | NOT NULL | Confirmed blood group. |
| `last_donation_date` | `DATE` | NULLABLE | Most recent donation. |
| `is_permanently_deferred` | `BOOLEAN` | NOT NULL, DEFAULT `FALSE` | Deferral flag. |
| `deferral_reason` | `TEXT` | NULLABLE | Clinical reason if deferred. |
| `created_at` | `TIMESTAMPTZ` | NOT NULL, DEFAULT `NOW()` | Registration timestamp. |

#### `donors_healthscreening`
Pre-donation vitals and eligibility questionnaire.

| Column | Data Type | Constraints | Description |
| :--- | :--- | :--- | :--- |
| `id` | `UUID` | PRIMARY KEY, DEFAULT `gen_random_uuid()` | Screening ID. |
| `donor_id` | `UUID` | NOT NULL, FK `donors_donor.id` ON DELETE CASCADE | Screened donor. |
| `screened_by_id` | `UUID` | NOT NULL, FK `accounts_customuser.id` | Screener staff member. |
| `screening_date` | `TIMESTAMPTZ` | NOT NULL, DEFAULT `NOW()` | Timestamp of vitals check. |
| `weight_kg` | `DECIMAL(5,2)` | NOT NULL, CHECK (`weight_kg >= 45.0`) | Weight (min 45/50 kg). |
| `hemoglobin_g_dl` | `DECIMAL(4,2)` | NOT NULL, CHECK (`hemoglobin_g_dl >= 12.0`) | Hemoglobin level. |
| `systolic_bp` | `INTEGER` | NOT NULL | Systolic BP (mmHg). |
| `diastolic_bp` | `INTEGER` | NOT NULL | Diastolic BP (mmHg). |
| `pulse_rate` | `INTEGER` | NOT NULL | Pulse rate (bpm). |
| `is_eligible` | `BOOLEAN` | NOT NULL | Decision flag. |
| `notes` | `TEXT` | NULLABLE | Screener observations. |

#### `donors_donationrecord`
Phlebotomy record linking donor to collected blood unit.

| Column | Data Type | Constraints | Description |
| :--- | :--- | :--- | :--- |
| `id` | `UUID` | PRIMARY KEY, DEFAULT `gen_random_uuid()` | Donation event ID. |
| `donation_number` | `VARCHAR(50)` | UNIQUE, NOT NULL | Barcode / DIN. |
| `donor_id` | `UUID` | NOT NULL, FK `donors_donor.id` | Donor. |
| `blood_bank_id` | `UUID` | NOT NULL, FK `facilities_bloodbank.id` | Collecting bank. |
| `phlebotomist_id` | `UUID` | NOT NULL, FK `accounts_customuser.id` | Technician drawing blood. |
| `collection_date` | `TIMESTAMPTZ` | NOT NULL, DEFAULT `NOW()` | Timestamp collected. |
| `volume_ml` | `INTEGER` | NOT NULL, CHECK (`volume_ml IN (350, 450)`) | Volume drawn. |
| `donation_type` | `VARCHAR(30)` | NOT NULL, DEFAULT `'VOLUNTARY'` | Voluntary, Replacement, Autologous. |

---

### 3.3 Inventory & Laboratory Entities

#### `inventory_bloodcomponenttype`
Reference table for blood component specifications and shelf life rules.

| Column | Data Type | Constraints | Description |
| :--- | :--- | :--- | :--- |
| `id` | `SERIAL` | PRIMARY KEY | Component ID. |
| `code` | `component_type_enum` | UNIQUE, NOT NULL | Component enum code. |
| `name` | `VARCHAR(100)` | NOT NULL | Human-readable name. |
| `shelf_life_days` | `INTEGER` | NOT NULL | Shelf life in days (e.g. 5 for platelets, 42 for PRBC). |
| `storage_temp_min` | `DECIMAL(4,2)` | NOT NULL | Min storage temp (°C). |
| `storage_temp_max` | `DECIMAL(4,2)` | NOT NULL | Max storage temp (°C). |
| `requires_agitation`| `BOOLEAN` | NOT NULL, DEFAULT `FALSE` | True for platelets. |

#### `inventory_bloodunit`
Core unit entity representing an individual physical blood product bag.

| Column | Data Type | Constraints | Description |
| :--- | :--- | :--- | :--- |
| `id` | `UUID` | PRIMARY KEY, DEFAULT `gen_random_uuid()` | Unique unit UUID. |
| `unit_barcode` | `VARCHAR(64)` | UNIQUE, NOT NULL | Unique ISBT 128 / barcode ID. |
| `donation_record_id`| `UUID` | NOT NULL, FK `donors_donationrecord.id` | Source donation. |
| `blood_bank_id` | `UUID` | NOT NULL, FK `facilities_bloodbank.id` | Current owning blood bank. |
| `component_type_id` | `INTEGER` | NOT NULL, FK `inventory_bloodcomponenttype.id` | Component classification. |
| `blood_group` | `blood_group_enum` | NOT NULL | ABO and Rh group. |
| `volume_ml` | `INTEGER` | NOT NULL, CHECK (`volume_ml > 0`) | Measured component volume. |
| `storage_unit_id` | `UUID` | NULLABLE, FK `facilities_storageunit.id` | Physical storage rack/unit. |
| `status` | `unit_status_enum` | NOT NULL, DEFAULT `'COLLECTED'` | Lifecycle state. |
| `collection_date` | `TIMESTAMPTZ` | NOT NULL | Extraction timestamp. |
| `expiry_date` | `TIMESTAMPTZ` | NOT NULL | Calculated expiry timestamp. |
| `created_at` | `TIMESTAMPTZ` | NOT NULL, DEFAULT `NOW()` | Record created. |
| `updated_at` | `TIMESTAMPTZ` | NOT NULL, DEFAULT `NOW()` | Record updated. |

*Indexes:*
- `CREATE INDEX idx_bloodunit_bank_status ON inventory_bloodunit(blood_bank_id, status);`
- `CREATE INDEX idx_bloodunit_group_component ON inventory_bloodunit(blood_group, component_type_id);`
- `CREATE INDEX idx_bloodunit_expiry ON inventory_bloodunit(expiry_date);`

#### `inventory_infectioustestrecord`
Transfusion-Transmissible Infection (TTI) lab results for a blood unit.

| Column | Data Type | Constraints | Description |
| :--- | :--- | :--- | :--- |
| `id` | `UUID` | PRIMARY KEY, DEFAULT `gen_random_uuid()` | Test record ID. |
| `blood_unit_id` | `UUID` | NOT NULL, FK `inventory_bloodunit.id` ON DELETE CASCADE | Tested blood unit. |
| `tested_by_id` | `UUID` | NOT NULL, FK `accounts_customuser.id` | Laboratory technician. |
| `hiv_test` | `test_result_enum` | NOT NULL, DEFAULT `'PENDING'` | HIV 1/2 screening. |
| `hbsag_test` | `test_result_enum` | NOT NULL, DEFAULT `'PENDING'` | Hepatitis B screening. |
| `hcv_test` | `test_result_enum` | NOT NULL, DEFAULT `'PENDING'` | Hepatitis C screening. |
| `syphilis_test` | `test_result_enum` | NOT NULL, DEFAULT `'PENDING'` | Syphilis VDRL/TPHA. |
| `malaria_test` | `test_result_enum` | NOT NULL, DEFAULT `'PENDING'` | Malaria antigen/smear. |
| `overall_safe` | `BOOLEAN` | NOT NULL, DEFAULT `FALSE` | Set true ONLY if all 5 are NON_REACTIVE. |
| `tested_at` | `TIMESTAMPTZ` | NOT NULL, DEFAULT `NOW()` | Completion timestamp. |

#### `inventory_discardlog`
Immutable audit log for discarded biohazard or expired units.

| Column | Data Type | Constraints | Description |
| :--- | :--- | :--- | :--- |
| `id` | `UUID` | PRIMARY KEY, DEFAULT `gen_random_uuid()` | Discard entry ID. |
| `blood_unit_id` | `UUID` | NOT NULL, FK `inventory_bloodunit.id` | Discarded unit. |
| `discarded_by_id` | `UUID` | NOT NULL, FK `accounts_customuser.id` | Authorizing staff member. |
| `reason` | `VARCHAR(100)` | NOT NULL | Reason (`EXPIRED`, `TTI_POSITIVE`, `COLD_CHAIN_FAIL`, `HEMOLYSIS`). |
| `disposal_method` | `VARCHAR(100)` | NOT NULL | E.g., `AUTOCLAVE_INCINERATION`. |
| `discard_timestamp`| `TIMESTAMPTZ` | NOT NULL, DEFAULT `NOW()` | Discard timestamp. |

---

### 3.4 Requisition & Clinical Fulfillment Entities

#### `requisitions_bloodrequisition`
Digital requisitions submitted by hospitals.

| Column | Data Type | Constraints | Description |
| :--- | :--- | :--- | :--- |
| `id` | `UUID` | PRIMARY KEY, DEFAULT `gen_random_uuid()` | Requisition ID. |
| `requisition_number`| `VARCHAR(50)` | UNIQUE, NOT NULL | Requisition tracking code. |
| `hospital_id` | `UUID` | NOT NULL, FK `facilities_hospital.id` | Requesting hospital. |
| `target_blood_bank_id`| `UUID` | NOT NULL, FK `facilities_bloodbank.id` | Target blood bank. |
| `requested_by_id` | `UUID` | NOT NULL, FK `accounts_customuser.id` | Requesting hospital staff. |
| `patient_token` | `VARCHAR(64)` | NOT NULL | Anonymized patient identifier. |
| `urgency` | `urgency_level_enum` | NOT NULL, DEFAULT `'ROUTINE'` | Clinical urgency level. |
| `status` | `requisition_status_enum`| NOT NULL, DEFAULT `'PENDING'` | Workflow status. |
| `required_by` | `TIMESTAMPTZ` | NOT NULL | Clinical deadline for delivery. |
| `created_at` | `TIMESTAMPTZ` | NOT NULL, DEFAULT `NOW()` | Request created. |

#### `requisitions_requisitionitem`
Specific blood component and group requirements inside a requisition.

| Column | Data Type | Constraints | Description |
| :--- | :--- | :--- | :--- |
| `id` | `UUID` | PRIMARY KEY, DEFAULT `gen_random_uuid()` | Item ID. |
| `requisition_id` | `UUID` | NOT NULL, FK `requisitions_bloodrequisition.id` ON DELETE CASCADE | Parent requisition. |
| `blood_group` | `blood_group_enum` | NOT NULL | Requested blood group. |
| `component_type_id` | `INTEGER` | NOT NULL, FK `inventory_bloodcomponenttype.id` | Requested component. |
| `units_requested` | `INTEGER` | NOT NULL, CHECK (`units_requested > 0`) | Count requested. |
| `units_allocated` | `INTEGER` | NOT NULL, DEFAULT `0`, CHECK (`units_allocated <= units_requested`) | Count currently allocated. |

#### `requisitions_fulfillmentlog`
M-to-M link between individual blood units and requisition items.

| Column | Data Type | Constraints | Description |
| :--- | :--- | :--- | :--- |
| `id` | `UUID` | PRIMARY KEY, DEFAULT `gen_random_uuid()` | Fulfillment ID. |
| `requisition_item_id`| `UUID` | NOT NULL, FK `requisitions_requisitionitem.id` | Requisition line item. |
| `blood_unit_id` | `UUID` | NOT NULL, FK `inventory_bloodunit.id` | Reserved/Issued unit. |
| `allocated_by_id` | `UUID` | NOT NULL, FK `accounts_customuser.id` | Staff member who reserved unit. |
| `allocated_at` | `TIMESTAMPTZ` | NOT NULL, DEFAULT `NOW()` | Reservation timestamp. |

---

### 3.5 Machine Learning & Explainability Entities

#### `forecasting_demandforecast`
Stores time-series prediction snapshots per bank, group, and component.

| Column | Data Type | Constraints | Description |
| :--- | :--- | :--- | :--- |
| `id` | `UUID` | PRIMARY KEY, DEFAULT `gen_random_uuid()` | Forecast ID. |
| `blood_bank_id` | `UUID` | NOT NULL, FK `facilities_bloodbank.id` | Blood bank. |
| `blood_group` | `blood_group_enum` | NOT NULL | Predicted blood group. |
| `component_type_id` | `INTEGER` | NOT NULL, FK `inventory_bloodcomponenttype.id` | Predicted component. |
| `model_type` | `VARCHAR(30)` | NOT NULL | Model used (`LSTM_PRIMARY`, `GRU`, `XGBOOST`). |
| `model_version` | `VARCHAR(50)` | NOT NULL | Active model weights version. |
| `forecast_horizon_days`| `INTEGER` | NOT NULL, CHECK (`forecast_horizon_days IN (7, 14, 30)`) | Lookahead horizon. |
| `predicted_demand_units`| `DECIMAL(6,2)` | NOT NULL | Continuous forecast estimate. |
| `confidence_interval_lower`| `DECIMAL(6,2)`| NULLABLE | Lower 95% bound. |
| `confidence_interval_upper`| `DECIMAL(6,2)`| NULLABLE | Upper 95% bound. |
| `forecast_date` | `DATE` | NOT NULL | Target prediction date. |
| `created_at` | `TIMESTAMPTZ` | NOT NULL, DEFAULT `NOW()` | Snapshot timestamp. |

#### `forecasting_shapexplanation`
Feature attribution scores explaining individual demand forecasts.

| Column | Data Type | Constraints | Description |
| :--- | :--- | :--- | :--- |
| `id` | `UUID` | PRIMARY KEY, DEFAULT `gen_random_uuid()` | Explanation ID. |
| `forecast_id` | `UUID` | NOT NULL, FK `forecasting_demandforecast.id` ON DELETE CASCADE | Associated forecast record. |
| `base_value` | `DECIMAL(6,4)` | NOT NULL | Expected model base output. |
| `feature_contributions` | `JSONB` | NOT NULL | Key-value pairs: `{ "lag_7d": +1.8, "day_of_week": +0.5, "dengue_index": +2.1 }`. |
| `summary_narrative` | `TEXT` | NOT NULL | Human-readable explanation text. |
| `created_at` | `TIMESTAMPTZ` | NOT NULL, DEFAULT `NOW()` | Creation timestamp. |

---

### 3.6 Federated Learning Mesh Entities

#### `federated_flsession`
Tracks federated learning orchestration experiments.

| Column | Data Type | Constraints | Description |
| :--- | :--- | :--- | :--- |
| `id` | `UUID` | PRIMARY KEY, DEFAULT `gen_random_uuid()` | Session ID. |
| `session_name` | `VARCHAR(100)` | NOT NULL | E.g., `FL_EXP_2026_Q4_LSTM`. |
| `strategy_name` | `VARCHAR(50)` | NOT NULL, DEFAULT `'FedAvg'` | FL Strategy (FedAvg, FedProx). |
| `target_rounds` | `INTEGER` | NOT NULL, DEFAULT `10` | Total rounds planned. |
| `completed_rounds` | `INTEGER` | NOT NULL, DEFAULT `0` | Rounds executed. |
| `status` | `VARCHAR(30)` | NOT NULL, DEFAULT `'INITIALIZING'` | Status (`RUNNING`, `CONVERGED`, `FAILED`). |
| `created_at` | `TIMESTAMPTZ` | NOT NULL, DEFAULT `NOW()` | Session start. |

#### `federated_fltraininground`
Individual round metrics within an FL session.

| Column | Data Type | Constraints | Description |
| :--- | :--- | :--- | :--- |
| `id` | `UUID` | PRIMARY KEY, DEFAULT `gen_random_uuid()` | Round ID. |
| `session_id` | `UUID` | NOT NULL, FK `federated_flsession.id` ON DELETE CASCADE | Parent FL session. |
| `round_number` | `INTEGER` | NOT NULL | Round index (1, 2, ...). |
| `participating_clients_count`| `INTEGER` | NOT NULL | Number of client nodes reporting. |
| `aggregated_loss` | `DECIMAL(8,4)` | NOT NULL | Global validation loss. |
| `aggregated_mae` | `DECIMAL(8,4)` | NOT NULL | Mean Absolute Error. |
| `round_started_at` | `TIMESTAMPTZ` | NOT NULL | Start time. |
| `round_completed_at`| `TIMESTAMPTZ` | NULLABLE | End time. |

#### `federated_flclientparticipation`
Audit log of specific blood bank participation in an FL round.

| Column | Data Type | Constraints | Description |
| :--- | :--- | :--- | :--- |
| `id` | `UUID` | PRIMARY KEY, DEFAULT `gen_random_uuid()` | Participation record ID. |
| `round_id` | `UUID` | NOT NULL, FK `federated_fltraininground.id` ON DELETE CASCADE | Training round. |
| `blood_bank_id` | `UUID` | NOT NULL, FK `facilities_bloodbank.id` | Participating bank. |
| `samples_trained` | `INTEGER` | NOT NULL, CHECK (`samples_trained > 0`) | Local sample count $n_k$. |
| `local_train_loss` | `DECIMAL(8,4)` | NOT NULL | Local training loss. |
| `update_accepted` | `BOOLEAN` | NOT NULL, DEFAULT `TRUE` | Passed sanity checks. |

---

### 3.7 Inter-Bank Sharing & Logistics Entities

#### `sharing_surpluslisting`
Blood banks advertise surplus units available for transfer.

| Column | Data Type | Constraints | Description |
| :--- | :--- | :--- | :--- |
| `id` | `UUID` | PRIMARY KEY, DEFAULT `gen_random_uuid()` | Surplus listing ID. |
| `blood_bank_id` | `UUID` | NOT NULL, FK `facilities_bloodbank.id` | Offering blood bank. |
| `blood_group` | `blood_group_enum` | NOT NULL | Blood group. |
| `component_type_id` | `INTEGER` | NOT NULL, FK `inventory_bloodcomponenttype.id` | Component type. |
| `quantity_available` | `INTEGER` | NOT NULL, CHECK (`quantity_available > 0`) | Available unit count. |
| `earliest_expiry` | `TIMESTAMPTZ` | NOT NULL | Expiry of closest unit. |
| `listed_at` | `TIMESTAMPTZ` | NOT NULL, DEFAULT `NOW()` | Listing timestamp. |
| `is_active` | `BOOLEAN` | NOT NULL, DEFAULT `TRUE` | Active flag. |

#### `sharing_transferrequest`
Formal transfer request between two blood banks.

| Column | Data Type | Constraints | Description |
| :--- | :--- | :--- | :--- |
| `id` | `UUID` | PRIMARY KEY, DEFAULT `gen_random_uuid()` | Transfer request ID. |
| `request_number` | `VARCHAR(50)` | UNIQUE, NOT NULL | E.g. `TRF-2026-0089`. |
| `requesting_bank_id`| `UUID` | NOT NULL, FK `facilities_bloodbank.id` | Shortage bank. |
| `supplying_bank_id` | `UUID` | NOT NULL, FK `facilities_bloodbank.id` | Surplus bank. |
| `blood_group` | `blood_group_enum` | NOT NULL | Blood group requested. |
| `component_type_id` | `INTEGER` | NOT NULL, FK `inventory_bloodcomponenttype.id` | Component requested. |
| `units_requested` | `INTEGER` | NOT NULL, CHECK (`units_requested > 0`) | Requested quantity. |
| `units_approved` | `INTEGER` | NULLABLE, CHECK (`units_approved <= units_requested`) | Approved quantity. |
| `priority` | `urgency_level_enum` | NOT NULL, DEFAULT `'ROUTINE'` | Request urgency. |
| `status` | `transfer_status_enum`| NOT NULL, DEFAULT `'PROPOSED'` | Transfer lifecycle state. |
| `requester_officer_id`| `UUID` | NOT NULL, FK `accounts_customuser.id` | Requesting medical officer. |
| `supplier_officer_id` | `UUID` | NULLABLE, FK `accounts_customuser.id` | Supplying medical officer. |
| `created_at` | `TIMESTAMPTZ` | NOT NULL, DEFAULT `NOW()` | Initiation timestamp. |

#### `sharing_transferrecommendation`
Records DSS algorithmic matching scores for the transfer.

| Column | Data Type | Constraints | Description |
| :--- | :--- | :--- | :--- |
| `id` | `UUID` | PRIMARY KEY, DEFAULT `gen_random_uuid()` | Recommendation ID. |
| `transfer_request_id`| `UUID` | NOT NULL, FK `sharing_transferrequest.id` ON DELETE CASCADE | Associated transfer request. |
| `distance_km` | `DECIMAL(6,2)` | NOT NULL | Calculated distance. |
| `estimated_transit_hours`| `DECIMAL(4,2)`| NOT NULL | Estimated road travel time. |
| `compatibility_score`| `DECIMAL(3,2)`| NOT NULL | ABO/Rh compatibility index (0.0 to 1.0). |
| `shelf_life_margin_hours`| `DECIMAL(6,2)`| NOT NULL | Remaining shelf life after transit. |
| `composite_tfi_score`| `DECIMAL(3,2)`| NOT NULL | Transfer Feasibility Index (0.0 to 1.0). |

#### `sharing_transferdispatch`
Physical transit, cold-chain containment, and custody handover.

| Column | Data Type | Constraints | Description |
| :--- | :--- | :--- | :--- |
| `id` | `UUID` | PRIMARY KEY, DEFAULT `gen_random_uuid()` | Dispatch ID. |
| `transfer_request_id`| `UUID` | NOT NULL, FK `sharing_transferrequest.id` | Parent transfer request. |
| `shipping_container_code`| `VARCHAR(64)`| NOT NULL | Insulated box / cooler ID. |
| `courier_service_name` | `VARCHAR(100)`| NOT NULL | Transport agency / driver. |
| `courier_contact` | `VARCHAR(30)` | NOT NULL | Driver phone number. |
| `dispatch_temperature` | `DECIMAL(4,2)`| NOT NULL | Measured temp at packaging (°C). |
| `dispatched_at` | `TIMESTAMPTZ` | NOT NULL | Departure timestamp. |
| `arrival_temperature` | `DECIMAL(4,2)`| NULLABLE | Measured temp on receipt (°C). |
| `delivered_at` | `TIMESTAMPTZ` | NULLABLE | Arrival timestamp. |
| `receiving_officer_id` | `UUID` | NULLABLE, FK `accounts_customuser.id` | Receiving medical officer. |
| `is_cold_chain_breached`| `BOOLEAN` | NOT NULL, DEFAULT `FALSE` | Violation flag. |

#### `sharing_coldchainlog`
Simulated or real IoT temperature sensor data during transit.

| Column | Data Type | Constraints | Description |
| :--- | :--- | :--- | :--- |
| `id` | `UUID` | PRIMARY KEY, DEFAULT `gen_random_uuid()` | Log ID. |
| `dispatch_id` | `UUID` | NOT NULL, FK `sharing_transferdispatch.id` ON DELETE CASCADE | Associated dispatch. |
| `temperature_celsius` | `DECIMAL(4,2)`| NOT NULL | Reading (°C). |
| `logged_at` | `TIMESTAMPTZ` | NOT NULL, DEFAULT `NOW()` | Timestamp recorded. |
| `is_alert` | `BOOLEAN` | NOT NULL, DEFAULT `FALSE` | Temp out of safe range. |

---

### 3.8 Alerts & Notifications Entities

#### `alerts_systemalert`
System-wide alerts for shortages, expirations, and cold-chain violations.

| Column | Data Type | Constraints | Description |
| :--- | :--- | :--- | :--- |
| `id` | `UUID` | PRIMARY KEY, DEFAULT `gen_random_uuid()` | Alert ID. |
| `blood_bank_id` | `UUID` | NOT NULL, FK `facilities_bloodbank.id` | Target blood bank. |
| `severity` | `alert_severity_enum`| NOT NULL | Alert severity. |
| `title` | `VARCHAR(200)` | NOT NULL | Alert headline. |
| `message` | `TEXT` | NOT NULL | Full detail message. |
| `is_resolved` | `BOOLEAN` | NOT NULL, DEFAULT `FALSE` | Acknowledgment status. |
| `created_at` | `TIMESTAMPTZ` | NOT NULL, DEFAULT `NOW()` | Alert raised. |
| `resolved_at` | `TIMESTAMPTZ` | NULLABLE | Alert resolved. |
