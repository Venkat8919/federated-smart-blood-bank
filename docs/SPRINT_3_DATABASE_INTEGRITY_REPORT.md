# Sprint 3 Database Integrity Audit & Migration Plan

**Project:** Federated Smart Blood Bank  
**Date:** 2026-12-20  
**Target Operational DB:** PostgreSQL 18.6 (`smartbloodbank_db`) — **ZERO mutations applied during Sprint 3**  
**Verified Pre-Audit Backup:** `C:\Users\venka\.gemini\antigravity\brain\63d72c24-7037-44f0-baf4-9bc38fb70154\scratch\smartbloodbank_db_backup_sprint3.dump`  
- Size: **`271,715` bytes**  
- SHA-256: `31a6fa4e9746229cdce1793c87ddc50e68f10f19e309b3f3519b4d11d8d5fe5b`  
- `pg_restore --list`: **exit `0`**, **`509` TOC entries** verified

---

## 1. Executive Summary

| # | Integrity Item | Verified Live Finding | Risk / Impact | Sprint 3 Action | Approval Required? |
|---|---|---|---|---|---|
| 1 | Duplicate `PRBC` record (`id=60`) | Exact metadata duplicate of `id=56` (`PACKED_RED_BLOOD_CELLS`); **`0` FK references** across all 6 referencing tables | Duplicate dropdowns / confusion during cataloging | Documented reversible removal plan; **not deleted** on live DB | **YES (explicit approval)** |
| 2 | `CustomUser.email` uniqueness | `7` live users, **`7` distinct lowercase emails**, `0` empty emails | Duplicate account emails could bypass reset/lookup expectations | Created reversible migration `users/0004_sprint3_integrity_and_recall.py` (`uniq_customuser_email_ci`); verified forward + rollback on isolated DB | **YES before applying to live DB** |
| 3 | Audit-log FK deletion protection | `UserRoleAudit.user`, `InventoryAuditLog.blood_unit`, `DiscardLog.blood_unit`, and `RequisitionAuditEvent.requisition` used `CASCADE` in models | Accidental parent deletion could wipe clinical/RBAC audit trails | Changed to `on_delete=models.PROTECT` in migrations `users/0004`, `inventory/0004`, `blood_requests/0004`; verified forward + rollback on isolated DB | **YES before applying to live DB** |
| 4 | `NotificationCategory.RECALL` | Live `notifications_usernotification` has `0` rows; Sprint 1 reused `ADMIN` for lookback recalls | Recall alerts mixed with general administrative alerts | Added `RECALL = "RECALL", "Lookback Recall"` + migration `notifications/0003` + updated `inventory/services.py` | **YES before applying to live DB** |
| 5 | Unused `backend/db.sqlite3` | `131,072` bytes; SHA-256 unchanged (`2e1d90e9...`); contains only `11` bare Django bootstrap tables (`0` users, `0` clinical records) | Confusion vs live PostgreSQL (`USE_SQLITE_FALLBACK` trap) | Inspected read-only; **not deleted** | **YES (archive/remove)** |
| 6 | Existing constraints & aggregates | All expected `UNIQUE`/`CHECK` constraints present except `users_customuser.email`; `inventory_bloodinventory` `total_units` counts active non-expired stock | Documented accurately for operators | Audited & verified; no unexpected orphans | No |

---

## 2. Detailed Findings

### 2.1 Duplicate `PRBC` Component Record (`id=60`)
`inventory_bloodcomponenttype` in live `smartbloodbank_db`:

| `id` | `code` | `name` | `shelf_life_days` | Storage Temp (°C) | Live References |
|---:|---|---|---:|---|---|
| `55` | `WHOLE_BLOOD` | Whole Blood | 35 | `2.00` to `6.00` | 0 |
| **`56`** | **`PACKED_RED_BLOOD_CELLS`** | **Packed Red Blood Cells (PRBC)** | **42** | **`2.00` to `6.00`** | **6 `BloodUnit`, 4 `BloodInventory`, 1 `RequisitionItem`** |
| `57` | `FRESH_FROZEN_PLASMA` | Fresh Frozen Plasma (FFP) | 365 | `-40.00` to `-18.00` | 1 `BloodUnit`, 1 `BloodInventory` |
| `58` | `PLATELET_CONCENTRATE` | Platelet Concentrate | 5 | `20.00` to `24.00` | 1 `BloodUnit`, 1 `BloodInventory` |
| `59` | `CRYOPRECIPITATE` | Cryoprecipitate | 365 | `-40.00` to `-18.00` | 0 |
| **`60`** | **`PRBC`** | **Packed Red Blood Cells (PRBC)** | **42** | **`2.00` to `6.00`** | **`0` across all 6 FK tables** |

Foreign-key reference scan for `id=60`:
- `blood_requests_requisitionitem.component_type_id`: `total=1`, `ref_id_60=0`
- `blood_transfers_shortagereport.component_type_id`: `total=0`, `ref_id_60=0`
- `blood_transfers_surpluslisting.component_type_id`: `total=0`, `ref_id_60=0`
- `blood_transfers_transferrequest.component_type_id`: `total=0`, `ref_id_60=0`
- `inventory_bloodinventory.component_type_id`: `total=6`, `ref_id_60=0`
- `inventory_bloodunit.component_type_id`: `total=8`, `ref_id_60=0`

**Conclusion:** `id=60` does **not** represent separate physical stock — it is an unreferenced duplicate alias row.

**Proposed Reversible Remediation SQL (DO NOT RUN WITHOUT EXPLICIT APPROVAL):**
```sql
BEGIN;
-- Safety assertion: abort if any row now references id=60
DO $$
BEGIN
  IF EXISTS (SELECT 1 FROM inventory_bloodunit WHERE component_type_id = 60)
     OR EXISTS (SELECT 1 FROM inventory_bloodinventory WHERE component_type_id = 60)
     OR EXISTS (SELECT 1 FROM blood_requests_requisitionitem WHERE component_type_id = 60)
     OR EXISTS (SELECT 1 FROM blood_transfers_shortagereport WHERE component_type_id = 60)
     OR EXISTS (SELECT 1 FROM blood_transfers_surpluslisting WHERE component_type_id = 60)
     OR EXISTS (SELECT 1 FROM blood_transfers_transferrequest WHERE component_type_id = 60)
  THEN
    RAISE EXCEPTION 'Component id=60 is referenced; aborting deletion.';
  END IF;
END $$;
DELETE FROM inventory_bloodcomponenttype WHERE id = 60 AND code = 'PRBC';
COMMIT;

-- Rollback (if ever needed):
-- INSERT INTO inventory_bloodcomponenttype (id, code, name, shelf_life_days, storage_temp_min, storage_temp_max, requires_agitation, created_at, updated_at)
-- VALUES (60, 'PRBC', 'Packed Red Blood Cells (PRBC)', 42, 2.00, 6.00, false, NOW(), NOW());
```
*(Also keep `COMPONENT_FORECAST_ALIASES` in `blood_transfers/services.py` and `analytics/services.py` until any legacy `"PRBC"` `DemandForecastRecord.component_code` rows are confirmed migrated or retained intentionally.)*

### 2.2 Unused `backend/db.sqlite3`
- Size: `131,072` bytes; SHA-256: `2e1d90e9b93f5f75cbc6006cb256e4db2f4d731f59d9de5296b86dccb8db419f`.
- Read-only SQLite table inspection confirmed **11 bare Django bootstrap tables only**: `auth_group`, `auth_group_permissions`, `auth_permission` (`24`), `auth_user`, `auth_user_groups`, `auth_user_user_permissions`, `django_admin_log`, `django_content_type` (`6`), `django_migrations` (`18`), `django_session`, `sqlite_sequence`.
- Contains **zero** `users_customuser`, donors, blood banks, inventory, requisitions, transfers, or analytics tables.
- **Recommendation (Requires explicit approval):** Move outside the repo (or delete) so developers never accidentally boot against SQLite via `USE_SQLITE_FALLBACK=True`.

### 2.3 Sprint 3 Reversible Schema Migrations (Generated & Isolated-DB Verified Only)

| Migration File | Change | Reversible? | Isolated PG Test |
|---|---|---|---|
| `backend/users/migrations/0004_sprint3_integrity_and_recall.py` | `UserRoleAudit.user` → `on_delete=models.PROTECT`; adds `UniqueConstraint(Lower("email"), condition=~Q(email=""), name="uniq_customuser_email_ci")` | Yes (rolled back to `0003` & re-applied) | **PASS** (rejected duplicate `Dup@Test.Local`/`dup@test.local` and blocked `u1.delete()` with `ProtectedError`) |
| `backend/inventory/migrations/0004_sprint3_integrity_and_recall.py` | `InventoryAuditLog.blood_unit` & `DiscardLog.blood_unit` → `on_delete=models.PROTECT` | Yes (rolled back to `0003` & re-applied) | **PASS** |
| `backend/blood_requests/migrations/0004_sprint3_integrity_and_recall.py` | `RequisitionAuditEvent.requisition` → `on_delete=models.PROTECT` | Yes (rolled back to `0003` & re-applied) | **PASS** |
| `backend/notifications/migrations/0003_sprint3_integrity_and_recall.py` | Adds `RECALL = "RECALL", "Lookback Recall"` to `NotificationCategory` | Yes (rolled back to `0002` & re-applied) | **PASS** |

*PostgreSQL note:* Django models use `on_delete=models.PROTECT` at the ORM/application deletion layer while preserving PostgreSQL FK `NO ACTION` semantics (matching existing `donations_donationrecord` and `inventory_bloodunit` FKs).

### 2.4 Inventory Aggregate Observation
Live `inventory_bloodinventory` row for `A_POSITIVE` (`component_type_id=56`) reports `available_units=1`, `expired_units=1`, `total_units=1` because live stock has `BAG-PRBC-A-POS-03` (`AVAILABLE`) and `BAG-EXP-A-POS-08` (`EXPIRED`) — confirming `total_units` tracks active non-expired units, while `expired_units` is tracked separately.

---

## 3. Live Database Apply Checklist (Requires Explicit User Approval)
1. Confirm backup `smartbloodbank_db_backup_sprint3.dump` is stored safely off-scratch.
2. Run `python backend/manage.py migrate --plan` to review exact SQL operations.
3. Run `python backend/manage.py migrate` on `smartbloodbank_db`.
4. Optionally execute the guarded `DELETE` for orphan `PRBC id=60` and archive `backend/db.sqlite3`.
5. Run `db_readonly_probe.py` to confirm all existing row counts remain intact.
