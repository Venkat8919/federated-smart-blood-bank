import React, { Suspense, lazy } from "react";
import { BrowserRouter, Routes, Route, Navigate } from "react-router-dom";
import { AuthProvider } from "./context/AuthContext";
import { ToastProvider } from "./context/ToastContext";
import { ScrollToTop } from "./components/layout/ScrollToTop";
import { ProtectedRoute } from "./components/layout/ProtectedRoute";
import { AppLayout } from "./components/layout/AppLayout";
import { LoadingSpinner } from "./components/common/LoadingSpinner";
import { USER_ROLES } from "./utils/constants";

// Route-level code splitting (preserves named page exports)
const lazyPage = (importer, exportName) =>
  lazy(() => importer().then((mod) => ({ default: mod[exportName] })));

// Application Pages (lazy loaded per route)
const LoginPage = lazyPage(() => import("./pages/LoginPage"), "LoginPage");
const RegisterPage = lazyPage(() => import("./pages/RegisterPage"), "RegisterPage");
const ForgotPasswordPage = lazyPage(() => import("./pages/ForgotPasswordPage"), "ForgotPasswordPage");
const ResetPasswordPage = lazyPage(() => import("./pages/ResetPasswordPage"), "ResetPasswordPage");
const DashboardPage = lazyPage(() => import("./pages/DashboardPage"), "DashboardPage");
const HospitalManagementPage = lazyPage(() => import("./pages/HospitalManagementPage"), "HospitalManagementPage");
const BloodBankManagementPage = lazyPage(() => import("./pages/BloodBankManagementPage"), "BloodBankManagementPage");
const DonorManagementPage = lazyPage(() => import("./pages/DonorManagementPage"), "DonorManagementPage");
const DonorPortalPage = lazyPage(() => import("./pages/DonorPortalPage"), "DonorPortalPage");
const ClinicalScreeningPage = lazyPage(() => import("./pages/ClinicalScreeningPage"), "ClinicalScreeningPage");
const StorageManagementPage = lazyPage(() => import("./pages/StorageManagementPage"), "StorageManagementPage");
const AdminManagementPage = lazyPage(() => import("./pages/AdminManagementPage"), "AdminManagementPage");
const ReportsPage = lazyPage(() => import("./pages/ReportsPage"), "ReportsPage");
const DonationRecordsPage = lazyPage(() => import("./pages/DonationRecordsPage"), "DonationRecordsPage");
const BloodInventoryPage = lazyPage(() => import("./pages/BloodInventoryPage"), "BloodInventoryPage");
const BloodRequestsPage = lazyPage(() => import("./pages/BloodRequestsPage"), "BloodRequestsPage");
const InterBankSharingPage = lazyPage(() => import("./pages/InterBankSharingPage"), "InterBankSharingPage");
const TransferTrackingPage = lazyPage(() => import("./pages/TransferTrackingPage"), "TransferTrackingPage");
const DemandPredictionPage = lazyPage(() => import("./pages/DemandPredictionPage"), "DemandPredictionPage");
const FederatedLearningPage = lazyPage(() => import("./pages/FederatedLearningPage"), "FederatedLearningPage");
const ShapExplainabilityPage = lazyPage(() => import("./pages/ShapExplainabilityPage"), "ShapExplainabilityPage");
const NotificationsPage = lazyPage(() => import("./pages/NotificationsPage"), "NotificationsPage");
const UserProfilePage = lazyPage(() => import("./pages/UserProfilePage"), "UserProfilePage");

// Role groups for concise route policies
const CLINICAL_STAFF = [
  USER_ROLES.SYSTEM_ADMIN,
  USER_ROLES.BANK_ADMIN,
  USER_ROLES.BANK_STAFF,
  USER_ROLES.HOSPITAL_STAFF,
  "SUPER_ADMIN",
  "LAB_TECH",
  "HOSPITAL_USER"
];

const BANK_OPERATORS = [
  USER_ROLES.SYSTEM_ADMIN,
  USER_ROLES.BANK_ADMIN,
  USER_ROLES.BANK_STAFF,
  "SUPER_ADMIN",
  "LAB_TECH"
];

const GRID_ADMINISTRATORS = [
  USER_ROLES.SYSTEM_ADMIN,
  USER_ROLES.BANK_ADMIN,
  "SUPER_ADMIN"
];

export default function App() {
  return (
    <BrowserRouter>
      <ScrollToTop />
      <ToastProvider>
        <AuthProvider>
          <Suspense fallback={<LoadingSpinner fullHeight message="Loading clinical workspace..." />}>
        <Routes>
          {/* Public Authentication Routes */}
          <Route path="/login" element={<LoginPage />} />
          <Route path="/register" element={<RegisterPage />} />
          <Route path="/forgot-password" element={<ForgotPasswordPage />} />
          <Route path="/reset-password" element={<ResetPasswordPage />} />
          <Route path="/reset-password/:uid/:token" element={<ResetPasswordPage />} />

          {/* Protected Clinical App Shell (Requires Valid JWT Session) */}
          <Route
            element={
              <ProtectedRoute>
                <AppLayout />
              </ProtectedRoute>
            }
          >
            {/* 1. Main Dashboard */}
            <Route path="/" element={<DashboardPage />} />
            <Route path="/dashboard" element={<Navigate to="/" replace />} />

            {/* 2. Facilities & Network */}
            <Route path="/blood-banks" element={<BloodBankManagementPage />} />
            <Route
              path="/hospitals"
              element={
                <ProtectedRoute allowedRoles={CLINICAL_STAFF}>
                  <HospitalManagementPage />
                </ProtectedRoute>
              }
            />

            {/* 3. Donors & Donation Records */}
            <Route
              path="/donors"
              element={
                <ProtectedRoute allowedRoles={BANK_OPERATORS}>
                  <DonorManagementPage />
                </ProtectedRoute>
              }
            />
            <Route
              path="/donations"
              element={
                <ProtectedRoute allowedRoles={BANK_OPERATORS}>
                  <DonationRecordsPage />
                </ProtectedRoute>
              }
            />

            {/* 4. Inventory & Requisitions */}
            <Route
              path="/inventory"
              element={
                <ProtectedRoute allowedRoles={CLINICAL_STAFF}>
                  <BloodInventoryPage />
                </ProtectedRoute>
              }
            />
            <Route
              path="/requests"
              element={
                <ProtectedRoute allowedRoles={CLINICAL_STAFF}>
                  <BloodRequestsPage />
                </ProtectedRoute>
              }
            />

            {/* 5. Inter-Bank Sharing & Fleet Tracking */}
            <Route
              path="/sharing"
              element={
                <ProtectedRoute allowedRoles={BANK_OPERATORS}>
                  <InterBankSharingPage />
                </ProtectedRoute>
              }
            />
            <Route
              path="/transfers"
              element={
                <ProtectedRoute allowedRoles={BANK_OPERATORS}>
                  <TransferTrackingPage />
                </ProtectedRoute>
              }
            />

            {/* 6. AI, Federated Learning & SHAP Explainability */}
            <Route
              path="/prediction"
              element={
                <ProtectedRoute allowedRoles={BANK_OPERATORS}>
                  <DemandPredictionPage />
                </ProtectedRoute>
              }
            />
            <Route
              path="/federated-learning"
              element={
                <ProtectedRoute allowedRoles={GRID_ADMINISTRATORS}>
                  <FederatedLearningPage />
                </ProtectedRoute>
              }
            />
            <Route
              path="/explainability"
              element={
                <ProtectedRoute allowedRoles={BANK_OPERATORS}>
                  <ShapExplainabilityPage />
                </ProtectedRoute>
              }
            />

            {/* 7. Phase 4 Operational Workbenches, Donor Portal, Admin & Reports */}
            <Route path="/donor-portal" element={<DonorPortalPage />} />
            <Route
              path="/clinical-screening"
              element={
                <ProtectedRoute allowedRoles={BANK_OPERATORS}>
                  <ClinicalScreeningPage />
                </ProtectedRoute>
              }
            />
            <Route
              path="/storage"
              element={
                <ProtectedRoute allowedRoles={BANK_OPERATORS}>
                  <StorageManagementPage />
                </ProtectedRoute>
              }
            />
            <Route
              path="/reports"
              element={
                <ProtectedRoute allowedRoles={CLINICAL_STAFF}>
                  <ReportsPage />
                </ProtectedRoute>
              }
            />
            <Route
              path="/admin"
              element={
                <ProtectedRoute allowedRoles={GRID_ADMINISTRATORS}>
                  <AdminManagementPage />
                </ProtectedRoute>
              }
            />

            {/* 8. System & Profile */}
            <Route path="/notifications" element={<NotificationsPage />} />
            <Route path="/profile" element={<UserProfilePage />} />
          </Route>

          {/* Catch-all redirection to root */}
          <Route path="*" element={<Navigate to="/" replace />} />
          </Routes>
        </Suspense>
      </AuthProvider>
      </ToastProvider>
    </BrowserRouter>
  );
}
