import React from "react";
import { Navigate, useLocation } from "react-router-dom";
import { useAuth } from "../../context/AuthContext";
import { LoadingSpinner } from "../common/LoadingSpinner";
import { ShieldAlert } from "lucide-react";

export const ProtectedRoute = ({ children, allowedRoles = [] }) => {
  const { user, loading, isAuthenticated, hasRole } = useAuth();
  const location = useLocation();

  if (loading) {
    return <LoadingSpinner fullHeight message="Verifying security credentials..." />;
  }

  if (!isAuthenticated) {
    return <Navigate to="/login" state={{ from: location }} replace />;
  }

  if (allowedRoles.length > 0 && !hasRole(allowedRoles)) {
    return (
      <div className="flex flex-col items-center justify-center min-h-[60vh] text-center p-8 bg-white rounded-2xl border border-slate-200 shadow-xs max-w-xl mx-auto my-12">
        <div className="p-4 rounded-full bg-rose-50 text-rose-600 mb-4">
          <ShieldAlert className="w-10 h-10" />
        </div>
        <h2 className="text-xl font-bold text-slate-900">Access Restricted (403 Forbidden)</h2>
        <p className="mt-2 text-sm text-slate-600">
          Your current authenticated role (<span className="font-semibold text-slate-900">{user?.role_display || user?.role}</span>)
          is not authorized to access this module.
        </p>
        <p className="mt-1 text-xs text-slate-400">
          If you believe this is an error, please contact your institutional administrator.
        </p>
      </div>
    );
  }

  return children;
};
