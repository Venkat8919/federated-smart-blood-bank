import React, { useState } from "react";
import {
  User,
  ShieldCheck,
  Building,
  Mail,
  Phone,
  Lock,
  CheckCircle2,
  Key,
  ShieldAlert
} from "lucide-react";
import { useAuth } from "../context/AuthContext";
import { changePassword } from "../api/auth";
import { ErrorAlert } from "../components/common/ErrorAlert";
import { Badge } from "../components/common/Badge";

export const UserProfilePage = () => {
  const { user, switchDemoRole } = useAuth();
  const [currentPassword, setCurrentPassword] = useState("");
  const [newPassword, setNewPassword] = useState("");
  const [confirmPassword, setConfirmPassword] = useState("");
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState(null);
  const [success, setSuccess] = useState(null);

  const handlePasswordSubmit = async (e) => {
    e.preventDefault();
    if (newPassword !== confirmPassword) {
      setError("New passwords do not match");
      return;
    }
    setLoading(true);
    setError(null);
    setSuccess(null);
    try {
      await changePassword({
        current_password: currentPassword,
        new_password: newPassword
      });
      setSuccess("Institutional security password updated successfully.");
      setCurrentPassword("");
      setNewPassword("");
      setConfirmPassword("");
    } catch (err) {
      setError(err.message || "Failed to update password");
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="space-y-6 max-w-4xl">
      {/* Header */}
      <div>
        <h1 className="text-2xl font-black tracking-tight text-slate-900">
          User Profile & Security Clearance
        </h1>
        <p className="text-sm text-slate-500 mt-1">
          Identity credentials, clinical role permissions & institutional node affiliations.
        </p>
      </div>

      {success && (
        <div className="p-4 bg-emerald-50 border border-emerald-200 text-emerald-800 rounded-xl text-sm font-bold flex items-center gap-2">
          <CheckCircle2 className="w-5 h-5 text-emerald-600" />
          {success}
        </div>
      )}

      {/* Profile Overview Card */}
      <div className="bg-white rounded-2xl border border-slate-200 p-6 shadow-xs flex flex-col md:flex-row items-start md:items-center justify-between gap-6">
        <div className="flex items-center gap-4">
          <div className="w-16 h-16 rounded-2xl bg-gradient-to-tr from-rose-600 to-rose-500 text-white flex items-center justify-center font-black text-2xl shadow-md shadow-rose-900/20">
            {user?.first_name ? user.first_name[0] : "U"}
          </div>
          <div>
            <h2 className="text-xl font-bold text-slate-900">
              {user?.first_name} {user?.last_name}
            </h2>
            <p className="text-xs text-slate-500 font-mono mt-0.5">
              @{user?.username} &bull; ID: {user?.id}
            </p>
            <div className="mt-2 flex items-center gap-2">
              <Badge variant="purple">{user?.role_display || user?.role}</Badge>
              <span className="text-xs text-slate-600 font-medium">
                {user?.blood_bank_name || user?.hospital_name || "Regional Network"}
              </span>
            </div>
          </div>
        </div>

        {/* Demo Role Switcher Panel */}
        <div className="p-3 bg-slate-50 rounded-xl border border-slate-200 text-xs space-y-2 w-full md:w-auto">
          <div className="font-bold text-slate-700 flex items-center gap-1.5">
            <ShieldCheck className="w-4 h-4 text-emerald-600" />
            Instant Role Switcher
          </div>
          <div className="flex flex-wrap gap-1.5">
            <button
              onClick={() => switchDemoRole("bank_admin")}
              className="px-2 py-1 bg-white hover:bg-rose-50 hover:text-rose-700 rounded-md border border-slate-200 font-medium transition"
            >
              Bank Admin
            </button>
            <button
              onClick={() => switchDemoRole("hospital_staff")}
              className="px-2 py-1 bg-white hover:bg-rose-50 hover:text-rose-700 rounded-md border border-slate-200 font-medium transition"
            >
              Hospital Staff
            </button>
            <button
              onClick={() => switchDemoRole("bank_staff")}
              className="px-2 py-1 bg-white hover:bg-rose-50 hover:text-rose-700 rounded-md border border-slate-200 font-medium transition"
            >
              Phlebotomist
            </button>
            <button
              onClick={() => switchDemoRole("system_admin")}
              className="px-2 py-1 bg-white hover:bg-rose-50 hover:text-rose-700 rounded-md border border-slate-200 font-medium transition"
            >
              System Admin
            </button>
          </div>
        </div>
      </div>

      <div className="grid grid-cols-1 md:grid-cols-2 gap-6">
        {/* User Details */}
        <div className="bg-white rounded-2xl border border-slate-200 p-6 shadow-xs space-y-4">
          <h3 className="text-base font-bold text-slate-900 border-b border-slate-100 pb-3">
            Institutional Assignment
          </h3>

          <div className="space-y-3 text-sm">
            <div>
              <span className="text-xs text-slate-400 block font-bold uppercase">Official Email</span>
              <span className="font-semibold text-slate-800">{user?.email || "staff@metrocentral.org"}</span>
            </div>
            <div>
              <span className="text-xs text-slate-400 block font-bold uppercase">Direct Phone</span>
              <span className="font-semibold text-slate-800">{user?.phone_number || "+91-9876543210"}</span>
            </div>
            <div>
              <span className="text-xs text-slate-400 block font-bold uppercase">Facility Affiliation</span>
              <span className="font-semibold text-slate-800">{user?.blood_bank_name || user?.hospital_name || "Metro Central Blood Bank"}</span>
            </div>
            <div>
              <span className="text-xs text-slate-400 block font-bold uppercase">Assigned Security Clearance</span>
              <span className="font-semibold text-rose-700">Level 4 - Autonomous Blood Inventory & Sharing Dispatch Authorization</span>
            </div>
          </div>
        </div>

        {/* Change Password Form */}
        <div className="bg-white rounded-2xl border border-slate-200 p-6 shadow-xs">
          <h3 className="text-base font-bold text-slate-900 border-b border-slate-100 pb-3 flex items-center gap-2">
            <Key className="w-4 h-4 text-slate-600" />
            Update Security Credentials
          </h3>

          <ErrorAlert message={error} onDismiss={() => setError(null)} />

          <form onSubmit={handlePasswordSubmit} className="mt-4 space-y-3">
            <div>
              <label className="block text-xs font-semibold text-slate-700 uppercase mb-1">
                Current Password
              </label>
              <input
                type="password"
                required
                value={currentPassword}
                onChange={(e) => setCurrentPassword(e.target.value)}
                className="w-full px-3 py-2 text-sm bg-slate-50 border border-slate-200 rounded-lg focus:outline-hidden focus:ring-2 focus:ring-rose-500 focus:bg-white"
                placeholder="••••••••"
              />
            </div>

            <div>
              <label className="block text-xs font-semibold text-slate-700 uppercase mb-1">
                New Security Password
              </label>
              <input
                type="password"
                required
                value={newPassword}
                onChange={(e) => setNewPassword(e.target.value)}
                className="w-full px-3 py-2 text-sm bg-slate-50 border border-slate-200 rounded-lg focus:outline-hidden focus:ring-2 focus:ring-rose-500 focus:bg-white"
                placeholder="••••••••"
              />
            </div>

            <div>
              <label className="block text-xs font-semibold text-slate-700 uppercase mb-1">
                Confirm New Password
              </label>
              <input
                type="password"
                required
                value={confirmPassword}
                onChange={(e) => setConfirmPassword(e.target.value)}
                className="w-full px-3 py-2 text-sm bg-slate-50 border border-slate-200 rounded-lg focus:outline-hidden focus:ring-2 focus:ring-rose-500 focus:bg-white"
                placeholder="••••••••"
              />
            </div>

            <button
              type="submit"
              disabled={loading}
              className="w-full mt-2 py-2 px-4 bg-slate-900 hover:bg-slate-800 text-white text-xs font-bold rounded-lg shadow-xs transition disabled:opacity-50"
            >
              {loading ? "Updating..." : "Update Security Password"}
            </button>
          </form>
        </div>
      </div>
    </div>
  );
};
