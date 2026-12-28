# End-to-End Test Results
## Project: Federated Smart Blood Bank (`FedBlood.AI`)

---

## Scenario Results

| Scenario | Workflow Tested | Execution Method | Result | Evidence |
| --- | --- | --- | --- | --- |
| **Scenario 1** | Donor to Blood Inventory (*Register → Appointment → Screening → Donation → TTI → Unit → Aggregate*) | `test_core_blood_bank`, `test_phase4_workflows`, live DB TTI check | **PASS** | `0` unsafe `AVAILABLE` units; `31/31` aggregates match physical counts (`0` mismatches) |
| **Scenario 2** | Hospital Blood Request (*Login → Check Aggregate Stock → Create Requisition → Bank Approval → Allocate → Dispatch → Complete*) | `test_core_blood_bank`, `test_phase4_workflows`, live API role check | **PASS** | `nurse_priya` sees `12` own-hospital requisitions (`200`), `403` on transfers/unit inventory |
| **Scenario 3** | Inter-Bank Blood Sharing (*Shortage → DSS Recommendation → Transfer Request → Approval → Reservation → Dispatch → Cold-Chain → Arrival → Inventory Update*) | `test_inter_bank_sharing`, live DB check | **PASS** | `24` live transfers across all lifecycle stages, `6` dispatches, `18` cold-chain logs |
| **Scenario 4** | Expired Blood Management (*Detect Expired → `sweep_expired` → Inventory Sync*) | `test_phase4_workflows`, live DB expiry probe | **PASS (Seed Caveat)** | Sweep logic passes in tests; live seeded DB currently contains `38` overdue `AVAILABLE` units (`BUG-001`) |
| **Scenario 5** | Federated Learning (*Flower gRPC Server + 3 Independent Client OS Subprocesses → Local Training → FedAvg / SecAgg Aggregation → Eval*) | `test_flower_fl_audit` (`9/9`), `test_secure_aggregation` (`8/8`, 1 skipped) | **PASS** | FedAvg: `r0_mae=4.73 → r2_mae=4.653`, `bytes=3,301,200`; SecAgg dropout recovery: `U1=3 → U3=2`, `status=AGGREGATED` |
| **Scenario 6** | Role-Based Access (*All 5 roles attempting permitted and restricted APIs*) | Live `APIRequestFactory` probe against PostgreSQL | **PASS** | All 5 logins `200`; `HOSPITAL_STAFF` & `DONOR` properly receive `403` on restricted endpoints |

---

## Automated Suite Breakdown

| Suite | Passed | Failed | Skipped | Duration |
| --- | ---: | ---: | ---: | ---: |
| `frontend` Vitest (`npm test`) | 24 | 0 | 0 | 5.66s |
| `test_core_blood_bank` + `test_inter_bank_sharing` + `test_authentication_rbac` | 32 | 0 | 0 | 63.90s |
| `test_phase2_fullstack_contracts` + `test_phase3_ml_fl_shap_dss` + `test_phase4_workflows` + `test_phase7_fl_lifecycle` | 27 | 0 | 0 | 101.03s |
| `test_system_integration` | 5 | 0 | 0 | 8.29s |
| `test_explainability` + `test_ml_models` | 12 | 0 | 0 | 6.67s |
| `test_flower_fl_audit` (4-process gRPC) | 9 | 0 | 0 | 70.74s |
| `test_secure_aggregation` (4-process SecAgg) | 8 | 0 | 1 | 38.75s |
| **Total** | **117** | **0** | **1** | — |
