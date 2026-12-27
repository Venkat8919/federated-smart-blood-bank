# Sprint 1 Test & Verification Results

**Project:** Federated Smart Blood Bank  
**Date:** 2026-12-19  
**Python / Node / DB:** Python 3.11.9 (`.\venv\Scripts\python.exe`), Node v24.18.1, npm 11.17.0, PostgreSQL 18.6 (`test_smartbloodbank_db` for tests; `smartbloodbank_db` untouched)

---

## 1. Summary Matrix

| Check | Command | Exit Code | Result |
|---|---|---:|---|
| Django system check | `.\venv\Scripts\python.exe backend/manage.py check` | `0` | `System check identified no issues (0 silenced).` |
| Migration consistency check | `.\venv\Scripts\python.exe backend/manage.py makemigrations --check --dry-run` | `0` | `No changes detected` (0 new migrations) |
| Targeted Groups B+C tests | `manage.py test test_inter_bank_sharing test_audit_concurrency_inventory test_core_blood_bank test_phase1_security_remediation test_phase2_fullstack_contracts test_phase4_workflows --keepdb` | `0` | `Ran 49 tests in 376.166s — OK` |
| Targeted Groups D+E tests | `manage.py test test_authentication_rbac test_audit_security_permissions test_explainability test_system_integration test_phase3_ml_fl_shap_dss test_phase5_hardening_tasks --keepdb` | `0` | `Ran 39 tests in 197.027s — OK` |
| Sprint 1 regression suite (run 1) | `manage.py test tests.test_sprint1_critical_remediation --keepdb --verbosity=2` | `1` | `9/12 passed` — caught 3 test-fixture bugs (`UrgencyLevel.EMERGENCY`, OneToOne collision on `bank_b`, `BANK_ADMIN` self-PATCH `403`) |
| Sprint 1 regression suite (run 2) | `manage.py test tests.test_sprint1_critical_remediation --keepdb --verbosity=2` | `1` | `10/12 passed` — caught 2 test-assertion strings (`TTI_REACTIVE_LOOKBACK_RECALL` vs sibling `TTI_REACTIVE_SIBLING_RECALL`, `/log_temperature/` vs `/log-temperature/`) |
| Full backend test suite | `.\venv\Scripts\python.exe backend/manage.py test tests --keepdb --verbosity=1` | `0` | **`Ran 142 tests in 796.963s — OK`** (0 failures, 0 errors, 0 skipped; 130 pre-existing + 12 new) |
| Frontend lint | `npm --prefix frontend run lint` (`oxlint`) | `0` | `Found 24 warnings and 0 errors.` (`219ms` on 51 files) |
| Frontend production build | `.\frontend\node_modules\.bin\vite.cmd build frontend --outDir <scratch>/vite_sprint1 --emptyOutDir` | `0` | `2637 modules transformed`, built in `2.56s` (`index-BOTG-1hz.js` `1,108.78 kB`, gzip `296.37 kB`; pre-existing >500 kB chunk warning) |
| Frontend bundle secret scan | Regex scan (`SECRET_KEY\|POSTGRES_PASSWORD\|DATABASE_URL\|SMTP_PASSWORD\|JWT_SECRET\|\bsk-[A-Za-z0-9]{16,}`) | `0` | `0` matches |
| Live PostgreSQL preservation | Read-only `db_readonly_probe.py` diff vs `pg_baseline_before_sprint1.txt` | `0` | `EXACT MATCH: 0 differences in live PostgreSQL snapshot.` |
| Unused SQLite integrity | `Get-FileHash -Algorithm SHA256 backend\db.sqlite3` | `0` | `2E1D90E9B93F5F75CBC6006CB256E4DB2F4D731F59D9DE5296B86DCCB8DB419F` (unchanged) |

---

## 2. Sprint 1 Regression Test Coverage (`tests/test_sprint1_critical_remediation.py`)

All 12 tests executed against PostgreSQL (`TransactionTestCase`) and passed inside the full 142-test run:

1. `test_transfer_strict_sequence_and_in_transit_sync` — verifies `package_transfer` rejects `SUPPLIER_APPROVED`, `dispatch_transfer` rejects `REQUESTER_CONFIRMED`, dispatch transitions `BloodUnit` to `IN_TRANSIT` with `TRANSFER_DISPATCHED` audit log, `NaN`/`Inf` and non-`IN_TRANSIT` cold-chain telemetry are rejected, and delivery with `target_storage_unit=None` clears old bank's `storage_unit` FK.
2. `test_cancel_transfer_expires_overdue_reserved_unit` — verifies cancelling a transfer with an overdue `RESERVED` unit marks it `EXPIRED` rather than `AVAILABLE`.
3. `test_supplier_approve_strict_boolean_crossmatch_parsing` — verifies omitted, `"false"`, `False`, and `"maybe"` return `400`, while `True` returns `200`.
4. `test_identify_surplus_component_code_and_alias_isolation` — verifies `FFP` 7-day forecast does not reduce `PRBC` shareable surplus while short alias `"PRBC"` forecast applies to `PACKED_RED_BLOOD_CELLS`.
5. `test_reactive_tti_lookback_on_issued_and_transferred_siblings` — verifies reactive TTI discards index `QUARANTINE` unit with `DiscardLog`, preserves `ISSUED_PATIENT` and `TRANSFERRED` sibling statuses, permanently defers donor, emits `CRITICAL` `SystemAlert`s on both banks, writes `TTI_REACTIVE_SIBLING_RECALL` audit logs, notifies hospital & counterpart bank staff, and blocks downgrading reactive TTI records to `NON_REACTIVE`.
6. `test_indeterminate_tti_quarantines_unit_and_blocks_allocation_and_transfer` — verifies `INDETERMINATE` TTI transitions `AVAILABLE` → `QUARANTINE`, and even if forced back to `AVAILABLE` in DB, both `allocate_unit_to_item` and `supplier_authorize_and_reserve` reject it.
7. `test_user_serializer_and_viewset_hardening` — verifies `BANK_ADMIN` self-`PATCH` returns `403`, `SYSTEM_ADMIN` `PATCH` ignores read-only `is_active` and `is_superuser`, `is_superuser` is serialized read-only, and direct `POST`/`DELETE` on `/api/v1/users/` return `403`.
8. `test_trusted_client_ip_blocks_spoofed_xff` — verifies `X-Forwarded-For` is ignored when `TRUST_X_FORWARDED_FOR=false`, rightmost hop is selected when `true`, and invalid IPs return `None`.
9. `test_idor_and_tenant_scoping_controls` — verifies 12 cross-tenant/IDOR/validation controls:
   - `DONOR` blocked from `GET /api/v1/bank-locations/` (`403`)
   - Bank A blocked from reassigning `BloodBankLocation` to another bank (`403`)
   - Bank B blocked from editing Bank A's registered donor (`403`/`404`)
   - Bank B blocked from creating `HealthScreening` for Bank A's donor (`403`)
   - Bank A blocked from assigning Bank B's `storage_unit` to Bank A's `BloodUnit` (`403`)
   - Bank A blocked from mutating `DonationRecord.volume_ml` or deleting records (`403`)
   - `DONOR` blocked from reassigning `DonationAppointment.blood_bank` (`403`)
   - Bank A blocked from reassigning or deleting `SystemAlert` (`403`)
   - Hospital user blocked from editing `COMPLETED` `BloodRequisition` (`403`)
   - `POST /api/v1/storage-units/{id}/log-temperature/` rejects `"NaN"` (`400`)
   - `SHAPExplanationLogViewSet` excludes Bank A logs for Bank B callers (`0` rows)
   - `IndividualExplainabilityView` blocks cross-bank `blood_bank_id` UUID (`403`)
10. `test_csv_formula_injection_sanitization_and_expired_report_filter` — verifies `=`, `+`, `-`, `@`, `\t`, `\r` prefixing, numeric preservation (`"-12.5"`, `42`, `3.14`, `None`), RFC-4180 CSV response escaping, and exclusion of `ISSUED_PATIENT`/`TRANSFERRED`/`DISCARDED_BIOHAZARD` from `"expired"` report.
11. `test_shap_dengue_epidemic_index_clamped_to_training_domain` — spies on `BloodDemandShapExplainer._scale_raw_vec` during `dengue_surge=True` for `PLATELETS` and asserts `0.0 <= dengue_epidemic_index <= 1.0`.
12. `test_demand_prediction_live_supply_counts_prbc_only` — creates 1 `PRBC`, 1 `FFP`, and 1 `PLATELET_CONCENTRATE` `O+` unit and asserts `DemandPredictionService.get_predictions()` reports `supply == 1`.

---

## 3. Notable Non-Blocking Warnings Observed

- **DRF `UserWarning`:** `min_value should be an integer or Decimal instance.` in `rest_framework/fields.py:1015` (pre-existing serializer definition).
- **Expected negative-path logs:** `400`/`401`/`403`/`404` `django.request` warnings reflect intentional security/validation test assertions.
- **`oxlint`:** `24` pre-existing warnings (`react(set-state-in-effect)` and `react(purity)` in `DonorPortalPage.jsx:59`), `0` errors.
- **Vite bundle size warning:** `index-BOTG-1hz.js` is `1,108.78 kB` (`296.37 kB` gzipped); code-splitting deferred outside Sprint 1.
- **Legacy `db.sqlite3`:** Unused file verified untouched (SHA-256 unchanged).

---

## 4. Not Verified in Sprint 1

- **Interactive browser verification (Playwright / Vitest):** Updated React pages in Group A were verified via `oxlint` and `vite build`, not by interactive browser sessions.
- **Direct unit test for `TTI_REACTIVE_LOOKBACK_RECALL` action on an index `ISSUED_PATIENT` unit:** Sibling lookback (`TTI_REACTIVE_SIBLING_RECALL`) on both `ISSUED_PATIENT` and `TRANSFERRED` units was tested directly; the shared `_emit_lookback_recall()` helper also handles index units, though a dedicated index-unit test case can be added in Sprint 2.
- **Live PostgreSQL `PRBC` duplicate (`id=60`):** Verified unchanged (not mutated per Sprint 1 rules).
- **Docker / Compose / Nginx / Redis / Celery multi-container startup:** Explicitly out of scope for Sprint 1.
