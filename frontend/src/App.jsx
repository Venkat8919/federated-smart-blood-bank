import React from "react";
import { BrowserRouter, Routes, Route, Navigate } from "react-router-dom";
import { AuthProvider } from "./context/AuthContext";
import { ProtectedRoute } from "./components/layout/ProtectedRoute";
import { AppLayout } from "./components/layout/AppLayout";
import { USER_ROLES } from "./utils/constants";

// Application Pages
import { LoginPage } from "./pages/LoginPage";
import { RegisterPage } from "./pages/RegisterPage";
import { ForgotPasswordPage } from "./pages/ForgotPasswordPage";
import { ResetPasswordPage } from "./pages/ResetPasswordPage";
import { DashboardPage } from "./pages/DashboardPage";
import { HospitalManagementPage } from "./pages/HospitalManagementPage";
import { BloodBankManagementPage } from "./pages/BloodBankManagementPage";
import { DonorManagementPage } from "./pages/DonorManagementPage";
import { DonorPortalPage } from "./pages/DonorPortalPage";
import { ClinicalScreeningPage } from "./pages/ClinicalScreeningPage";
import { StorageManagementPage } from "./pages/StorageManagementPage";
import { AdminManagementPage } from "./pages/AdminManagementPage";
import { ReportsPage } from "./pages/ReportsPage";
import { DonationRecordsPage } from "./pages/DonationRecordsPage";
import { BloodInventoryPage } from "./pages/BloodInventoryPage";
import { BloodRequestsPage } from "./pages/BloodRequestsPage";
import { InterBankSharingPage } from "./pages/InterBankSharingPage";
import { TransferTrackingPage } from "./pages/TransferTrackingPage";
import { DemandPredictionPage } from "./pages/DemandPredictionPage";
import { FederatedLearningPage } from "./pages/FederatedLearningPage";
import { ShapExplainabilityPage } from "./pages/ShapExplainabilityPage";
import { NotificationsPage } from "./pages/NotificationsPage";
import { UserProfilePage } from "./pages/UserProfilePage";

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
      <AuthProvider>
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
      </AuthProvider>
    </BrowserRouter>
  );
}
