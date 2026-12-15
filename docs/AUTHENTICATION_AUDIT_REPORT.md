# Federated Smart Blood Bank - Authentication & RBAC Security Audit Report

**Date:** November 22, 2026  
**Auditor:** Senior Full-Stack Django + React Authentication Engineer  
**System Version:** v1.0.0 Production Hardened  
**Backend:** Django 5.1 / PostgreSQL 18.6 / Django REST Framework / SimpleJWT  
**Frontend:** React 19 / Vite / Tailwind CSS / React Router v7  

---

## 1. Executive Summary & Root Cause Analysis

### Problem Statement
When a user opened `http://localhost:5173/`, the application automatically bypassed authentication and presented an authenticated session as `mockUsers.bank_admin` without prompting for institutional credentials.

### Root Causes Identified

1. **Frontend Auto-Login Fallback (`frontend/src/context/AuthContext.jsx`):**
   - In `initializeAuth()`: When no `tokens.access` token was present in `localStorage`, the code executed:
     ```javascript
     setUser(mockUsers.bank_admin);
     ```
   - Furthermore, if an access token was present but expired or rejected by the backend, the catch block also fell back to:
     ```javascript
     setUser(mockUsers.bank_admin);
     ```
   - Because `isAuthenticated: !!user` was evaluated, any unauthenticated visitor was instantly granted full administrative access.
   - A client-side `switchDemoRole` function allowed arbitrary privilege switching in memory without backend validation.

2. **Mock Authentication in API Client (`frontend/src/api/auth.js`):**
   - In `loginUser`: When network latency or an unhandled exception occurred, the function returned fake JWT tokens (`mock-jwt-access-token`) and fallback user objects.
   - In `getCurrentUserProfile`: The call was wrapped in `safeApiCall(..., mockCurrentUser)`. Any 401 response from Django returned the full mock administrator profile rather than rejecting the session.

3. **Pre-Filled Credentials & Bypass UI (`frontend/src/pages/LoginPage.jsx` & `Topbar.jsx`):**
   - `LoginPage.jsx` initialized state with hardcoded credentials: `username = "bank_admin"`, `password = "Admin@12345"`.
   - `LoginPage.jsx` contained an "Instant Evaluator Bypass" section that called `handleQuickLogin()`, changing the React auth state without issuing any HTTP requests.
   - `Topbar.jsx` rendered an interactive `<select>` role switcher that allowed client-side elevation to `system_admin`, `bank_admin`, `bank_staff`, or `hospital_staff`.

4. **Permissive Route & Navigation Guards (`frontend/src/App.jsx` & `Sidebar.jsx`):**
   - `App.jsx` wrapped all 16 clinical routes in a generic `<ProtectedRoute allowedRoles={[]}>`, leaving individual modules (inventory, requisitions, inter-bank transfers, ML forecasting, and federated learning) without role restrictions.
   - `Sidebar.jsx` exposed all navigation links to all users regardless of institutional role.

5. **Backend Permissive DRF Analytics Endpoints (`backend/analytics/views.py`):**
   - Six analytics and ML endpoints (`GlobalExplainabilityView`, `IndividualExplainabilityView`, `ExplainabilityPlotView`, `DemandPredictionView`, `FederatedLearningStatusView`, `InventoryMonitorStatusView`) had explicit `permission_classes = [permissions.AllowAny]`. Unauthenticated network clients could inspect sensitive forecasting models, SHAP attributions, and inventory health metrics.

---

## 2. Remediations Implemented

### Frontend Architecture Fixes

1. **`frontend/src/context/AuthContext.jsx`:**
   - Removed all imports and references to `mockUsers` and `fixtures.js`.
   - In `initializeAuth()`: If `tokens.access` is null or missing, `user` strictly remains `null` and `loading` is set to `false`.
   - Stored token validation: When `tokens.access` exists, `getCurrentUserProfile()` is queried. If the token is expired or invalid, `clearStoredTokens()` is invoked and `user` is set to `null`.
   - Subscribed to `auth:logout` window event: Clears tokens and sets `user = null` immediately when the Axios response interceptor fails to refresh an expired token.
   - Removed `switchDemoRole`. All role states are derived from the cryptographically verified JWT payload and backend `/auth/profile/` response.

2. **`frontend/src/api/auth.js`:**
   - Excised all fallback mock user generation and fake token injection (`mock-jwt-access-token`).
   - `getCurrentUserProfile()` directly performs `apiClient.get('/auth/profile/')` and throws on 401.
   - `logoutUser()` notifies Django backend at `POST /auth/logout/` with the refresh token to blacklist it in PostgreSQL, followed by atomic clearing of `localStorage`.

3. **`frontend/src/pages/LoginPage.jsx`:**
   - Initialized `username` and `password` state to empty strings `""`.
   - Removed "Instant Evaluator Bypass" action buttons that previously bypassed backend authentication.
   - Added an informational test credential helper that only populates input fields for evaluation convenience; submitting the form executes genuine backend authentication against PostgreSQL.

4. **`frontend/src/components/layout/Topbar.jsx`:**
   - Removed client-side `<select>` role dropdown.
   - Replaced with a dynamic, read-only institutional role badge reflecting the verified role returned by the server.

5. **`frontend/src/App.jsx` & `ProtectedRoute.jsx`:**
   - Enforced explicit role matrix on all routes:
     - **System Administrators:** Full access to all 16 modules.
     - **Blood Bank Administrators & Staff:** Inventory, Donors, Donations, Requisitions, Inter-Bank Sharing, Fleet Transfers, Demand Forecasting, SHAP Explainability.
     - **Hospital Staff:** Hospital facility view, Blood Inventory lookup, Clinical Requisitions, Fleet Transfers, Notifications, User Profile. (Restricted from Inter-Bank Sharing administration, ML federated training status, and phlebotomy intake).
     - **Donors:** Personal profile, donation history, facility directory, notifications. (Strictly restricted from clinical inventory, requisitions, sharing, transfers, and AI/ML models).
   - Unauthenticated visitors attempting to access any protected route are redirected to `/login` with location state preserved for post-login redirection.

6. **`frontend/src/components/layout/Sidebar.jsx`:**
   - Filtered navigation sections and links dynamically based on `hasRole(allowedRoles)`. Unauthorized links are completely hidden from the sidebar DOM.

---

### Backend Security Hardening

1. **`backend/analytics/views.py`:**
   - Replaced `permission_classes = [permissions.AllowAny]` with `[permissions.IsAuthenticated]` across:
     - `GlobalExplainabilityView`
     - `IndividualExplainabilityView`
     - `ExplainabilityPlotView`
     - `DemandPredictionView`
     - `FederatedLearningStatusView`
     - `InventoryMonitorStatusView`
   - Unauthenticated requests to these endpoints now consistently return `HTTP 401 Unauthorized`.

2. **Automated Test Suite Alignment:**
   - Updated `tests/test_explainability.py`, `tests/test_system_integration.py`, and `tests/test_audit_security_permissions.py` to authenticate requests and verify 401 rejections across all hardened endpoints.

---

## 3. Verification of the 9 Required Test Scenarios

All 9 scenarios were executed against the live PostgreSQL backend (`scripts/verify_authentication_scenarios.py`) and passed:

| # | Test Scenario | Expected Result | Actual Result | Status |
|---|---|---|---|:---:|
| 1 | **Open app without login** | Unauthenticated user sees `/login`; no auto-login | `GET /api/v1/auth/profile/` returns `401 Unauthorized`. Frontend initializes with `user = null`, `ProtectedRoute` navigates to `/login`. | **PASS** |
| 2 | **Login with invalid credentials** | Error alert displayed; no tokens stored | `POST /api/v1/auth/login/` returns `400 Bad Request` with `{"non_field_errors": ["Invalid credentials..."]}`. No tokens stored. | **PASS** |
| 3 | **Login with valid credentials** | Backend validates against PostgreSQL, returns JWTs, redirects to Dashboard | `POST /api/v1/auth/login/` returns `200 OK` with valid access + refresh JWTs; user profile loaded (`role: BANK_ADMIN`). | **PASS** |
| 4 | **Refresh page after login** | User remains logged in using stored JWT session | `GET /api/v1/auth/profile/` with `Bearer <access>` returns `200 OK` and re-hydrates user profile. | **PASS** |
| 5 | **Logout** | Session cleared; refresh token blacklisted | `POST /api/v1/auth/logout/` blacklists refresh token in PostgreSQL. Subsequent refresh attempts return `401 Unauthorized`. `localStorage` wiped. | **PASS** |
| 6 | **Access dashboard without login** | Redirected to `/login` | Accessing `/`, `/inventory`, `/requisitions` without JWT returns `401 Unauthorized` / triggers redirect to `/login`. | **PASS** |
| 7 | **Expired / Malformed token** | 401 returned, token refresh attempted; on failure redirects to `/login` | Malformed/expired JWT returns `401 Unauthorized` (`Given token not valid for any token type`). Interceptor triggers `auth:logout`. | **PASS** |
| 8 | **Frontend role tampering prevention** | 403 Forbidden shown on unauthorized modules | `ProtectedRoute` displays Access Restricted (403) banner. Backend enforces DRF permissions: Donor cannot trigger monitoring or view audits (`403 Forbidden`). | **PASS** |
| 9 | **Direct API access without token** | Protected APIs return 401 | Unauthenticated calls to `/inventory/`, `/requisitions/`, `/transfers/`, `/analytics/demand-prediction/`, `/analytics/federated-learning/` all return `401 Unauthorized`. | **PASS** |

---

## 4. Verified Seed Accounts (PostgreSQL)

All test accounts use password: `Password@123!`

| Username | Role | Facility | Intended Clearance |
|---|---|---|---|
| `admin_system` | `SYSTEM_ADMIN` | Federated Grid Authority | Full system access, all 16 pages, role management |
| `admin_apex` | `BANK_ADMIN` | Metro Central Blood Bank | Bank operations, inventory, transfers, ML prediction, SHAP |
| `tech_vikram` | `BANK_STAFF` | Metro Central Blood Bank | Phlebotomy, inventory management, testing |
| `nurse_priya` | `HOSPITAL_STAFF`| Victoria Hospital | Blood requisitions, hospital inventory lookup, tracking |
| `donor_rahul` | `DONOR` | Registered Citizen | Personal donations, camps, hospital directory |

---

## 5. Summary of Modified Files

1. `frontend/src/context/AuthContext.jsx` - Removed mock default user fallback, removed `switchDemoRole`, hardened session lifecycle.
2. `frontend/src/api/auth.js` - Removed fallback fake tokens (`mock-jwt-access-token`) and fallback mock users.
3. `frontend/src/pages/LoginPage.jsx` - Initialized inputs to empty string, removed instant bypass buttons, added autofill helpers for real credential testing.
4. `frontend/src/components/layout/Topbar.jsx` - Removed demo role select dropdown, added verified role indicator badge.
5. `frontend/src/components/layout/ProtectedRoute.jsx` - Cleaned up forbidden messaging, removed mock instructions.
6. `frontend/src/App.jsx` - Configured role-based route protection across all modules.
7. `frontend/src/components/layout/Sidebar.jsx` - Filtered navigation menu items based on authenticated role.
8. `backend/analytics/views.py` - Hardened permissions from `AllowAny` to `IsAuthenticated` on 6 ML and analytics endpoints.
9. `tests/test_explainability.py` - Updated tests to authenticate client.
10. `tests/test_system_integration.py` - Updated tests to authenticate client.
11. `tests/test_audit_security_permissions.py` - Added assertions for 401 rejections on unauthenticated analytics calls.
12. `scripts/verify_authentication_scenarios.py` - Automated verification test harness for all 9 audit scenarios.
