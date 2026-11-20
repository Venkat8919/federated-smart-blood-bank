import React from "react";
import { BrowserRouter, Routes, Route, Navigate } from "react-router-dom";
import { AuthProvider } from "./context/AuthContext";
import { ProtectedRoute } from "./components/layout/ProtectedRoute";
import { AppLayout } from "./components/layout/AppLayout";

// 16 Application Pages
import { LoginPage } from "./pages/LoginPage";
import { RegisterPage } from "./pages/RegisterPage";
import { DashboardPage } from "./pages/DashboardPage";
import { HospitalManagementPage } from "./pages/HospitalManagementPage";
import { BloodBankManagementPage } from "./pages/BloodBankManagementPage";
import { DonorManagementPage } from "./pages/DonorManagementPage";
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

export default function App() {
  return (
    <BrowserRouter>
      <AuthProvider>
        <Routes>
          {/* Public Auth Routes */}
          <Route path="/login" element={<LoginPage />} />
          <Route path="/register" element={<RegisterPage />} />

          {/* Protected Clinical App Shell */}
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
            <Route path="/hospitals" element={<HospitalManagementPage />} />

            {/* 3. Donors & Donation Records */}
            <Route path="/donors" element={<DonorManagementPage />} />
            <Route path="/donations" element={<DonationRecordsPage />} />

            {/* 4. Inventory & Requisitions */}
            <Route path="/inventory" element={<BloodInventoryPage />} />
            <Route path="/requests" element={<BloodRequestsPage />} />

            {/* 5. Inter-Bank Sharing & Fleet Tracking */}
            <Route path="/sharing" element={<InterBankSharingPage />} />
            <Route path="/transfers" element={<TransferTrackingPage />} />

            {/* 6. AI, Federated Learning & SHAP Explainability */}
            <Route path="/prediction" element={<DemandPredictionPage />} />
            <Route path="/federated-learning" element={<FederatedLearningPage />} />
            <Route path="/explainability" element={<ShapExplainabilityPage />} />

            {/* 7. System & Profile */}
            <Route path="/notifications" element={<NotificationsPage />} />
            <Route path="/profile" element={<UserProfilePage />} />
          </Route>

          {/* Catch-all redirection */}
          <Route path="*" element={<Navigate to="/" replace />} />
        </Routes>
      </AuthProvider>
    </BrowserRouter>
  );
}
