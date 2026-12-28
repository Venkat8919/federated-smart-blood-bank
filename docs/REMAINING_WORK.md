# Remaining Work & Known Limitations
## Project: Federated Smart Blood Bank (`FedBlood.AI`)

This document lists **only genuinely incomplete items, environment gaps, or limitations** discovered during functional testing.

---

### 1. Live PostgreSQL Reference & Demonstration Data Not Seeded
- **What is missing:** The live PostgreSQL database (`smartbloodbank_db`) currently has `0` rows for `BloodType`, `BloodComponentType`, `StorageUnit`, `BloodBankLocation`, `Donor`, `DonationRecord`, `BloodUnit`, `BloodInventory`, `BloodRequisition`, `BloodTransfer`, and only `1` `BloodBank` (`BB-APEX-03`).
- **Why it is incomplete:** Existing live accounts were preserved and `seed_demo_data` has not been executed against PostgreSQL.
- **What needs to be done:** Run the existing non-destructive seeding command:
  ```powershell
  .\venv\Scripts\python.exe backend\manage.py seed_demo_data
  ```
  (Verified via `--dry-run` — adds 2 blood banks, 3 hospitals, 9 storage units, 10 donors, 10 donations, 27 TTI-safe units, requisitions, shortages, surplus listings, transfers, and alerts without deleting or overwriting existing accounts.)
- **Demo importance:** **HIGH** — required to demonstrate live inventory, blood requests, and multi-bank sharing with populated data.

---

### 2. Frontend / Backend Visibility Mismatch for `BANK_STAFF` on Federated Learning
- **What is missing:** `BANK_STAFF` users have read-only backend access to FL endpoints (`IsBankStaff`), but `/federated-learning` is hidden from `BANK_STAFF` in `Sidebar.jsx` and `App.jsx`. Conversely, `BANK_ADMIN` sees the page in the UI even though all FL control actions require `SYSTEM_ADMIN` (`403 Forbidden`).
- **Why it is incomplete:** UI route policies (`GRID_ADMINISTRATORS`) do not exactly mirror backend permission decorators (`IsBankStaff` for reads, `IsSystemAdmin` for writes).
- **What needs to be done:** Either allow `BANK_STAFF` read-only access to `/federated-learning` in the UI (matching the backend), or tighten the read-only backend endpoints if staff should not view FL status. Also clearly disable/hide admin-only FL controls for `BANK_ADMIN`.
- **Demo importance:** **MEDIUM** — avoids confusion during role-switching demonstrations.

---

### 3. External Notification Channels (SMTP / SMS / Push)
- **What is missing:** Password reset emails use Django's console backend (`django.core.mail.backends.console.EmailBackend`). No SMS or push notification provider is integrated.
- **Why it is incomplete:** External credentials/services are not configured in the local development environment.
- **What needs to be done:** Configure SMTP environment variables (and optionally an SMS/push gateway) for real external message delivery.
- **Demo importance:** **LOW–MEDIUM** — in-app notifications (`UserNotification` & `SystemAlert`) work fully; password reset links print to the backend console during local demos.

---

### 4. Reference Bank Code Substring Mapping in Federated Learning
- **What is missing:** `_caller_reference_bank_code()` in `backend/analytics/fl_views.py` maps a logged-in bank user to a Flower reference client (`BB-METRO-01`, `BB-HERITAGE-02`, `BB-APEX-03`) by checking substrings in `license_number` and `name`.
- **Why it is incomplete:** Custom-named blood banks outside those three patterns return empty client-scoped personalized model and identity lists.
- **What needs to be done:** Add an explicit `federated_bank_id` foreign key or field linking `BloodBank` to `FederatedBankIdentity`.
- **Demo importance:** **LOW** — works for all 3 standard participating blood banks (`BB-METRO-01`, `BB-HERITAGE-02`, `BB-APEX-03`).

---

### 5. Live Browser-Driven E2E Test Pass (Playwright)
- **What is missing:** Automated tests in this session verified the frontend via Vitest/React Testing Library (24/24) and backend via Django/DRF + real 4-process Flower tests, but `tests/e2e_playwright_runner.py` was not executed against live servers.
- **Why it is incomplete:** Live Django + Vite dev servers were not launched together for a Playwright browser run in this session.
- **What needs to be done:** Start both servers (after seeding demo data) and run `tests/e2e_playwright_runner.py` or perform a quick manual browser walkthrough across all 5 roles.
- **Demo importance:** **MEDIUM** — great final confidence check before the presentation.

---

### 6. Non-Blocking `oxlint` Warnings (28 warnings, 0 errors)
- **What is missing:** 28 `react(set-state-in-effect)` warnings in `oxlint` (calling async `loadData()` helpers directly inside `useEffect`).
- **Why it is incomplete:** Code style / React Compiler optimization warning, not a functional crash.
- **What needs to be done:** Optional refactor to satisfy React Compiler lint rules.
- **Demo importance:** **LOW** — does not affect builds or runtime behavior.
