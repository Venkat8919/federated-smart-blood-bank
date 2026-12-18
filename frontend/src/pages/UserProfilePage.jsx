import React, { useState } from "react";
import { CheckCircle2, Key, ShieldCheck } from "lucide-react";
import { useAuth } from "../context/AuthContext";
import { changePassword } from "../api/auth";
import { extractApiError } from "../api/client";
import { ErrorAlert } from "../components/common/ErrorAlert";
import { Badge } from "../components/common/Badge";

export const UserProfilePage = () => {
  const { user } = useAuth();
  const [currentPassword, setCurrentPassword] = useState("");
  const [newPassword, setNewPassword] = useState("");
  const [confirmPassword, setConfirmPassword] = useState("");
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState(null);
  const [success, setSuccess] = useState(null);

  const handlePasswordSubmit = async (e) => {
    e.preventDefault();
    if (newPassword !== confirmPassword) {
      setError("New passwords do not match.");
      return;
    }
    setLoading(true);
    setError(null);
    setSuccess(null);
    try {
      await changePassword({
        current_password: currentPassword,
        new_password: newPassword,
        confirm_password: confirmPassword
      });
      setSuccess(
        "Password updated successfully. All previously issued refresh tokens have been revoked."
      );
      setCurrentPassword("");
      setNewPassword("");
      setConfirmPassword("");
    } catch (err) {
      setError(extractApiError(err, "Failed to update password."));
    } finally {
      setLoading(false);
    }
  };

  const displayName =
    [user?.first_name, user?.last_name].filter(Boolean).join(" ") ||
    user?.username ||
    "Authenticated User";

  return (
    <div className="space-y-6 max-w-4xl">
      <div>
        <h1 className="text-2xl font-black tracking-tight text-slate-900">
          User Profile & Security Credentials
        </h1>
        <p className="text-sm text-slate-500 mt-1">
          Verified account details, authoritative backend role assignment, and facility affiliation.
        </p>
      </div>

      {success && (
        <div className="p-4 bg-emerald-50 border border-emerald-200 text-emerald-800 rounded-xl text-sm font-bold flex items-center gap-2">
          <CheckCircle2 className="w-5 h-5 text-emerald-600 shrink-0" />
          {success}
        </div>
      )}

      <div className="bg-white rounded-2xl border border-slate-200 p-6 shadow-xs flex flex-col md:flex-row items-start md:items-center justify-between gap-6">
        <div className="flex items-center gap-4">
          <div className="w-16 h-16 rounded-2xl bg-gradient-to-tr from-rose-600 to-rose-500 text-white flex items-center justify-center font-black text-2xl shadow-md shadow-rose-900/20">
            {displayName[0].toUpperCase()}
          </div>
          <div>
            <h2 className="text-xl font-bold text-slate-900">{displayName}</h2>
            <p className="text-xs text-slate-500 font-mono mt-0.5">
              @{user?.username} &bull; ID: {user?.id}
            </p>
            <div className="mt-2 flex flex-wrap items-center gap-2">
              <Badge variant="purple">{user?.role_display || user?.role}</Badge>
              <span className="text-xs text-slate-600 font-medium">
                {user?.blood_bank_name ||
                  user?.hospital_name ||
                  (user?.role === "SYSTEM_ADMIN"
                    ? "System-Wide Grid Authority"
                    : "No Facility Assigned")}
              </span>
            </div>
          </div>
        </div>

        <div className="p-3 bg-emerald-50 rounded-xl border border-emerald-200 text-xs text-emerald-900 flex items-center gap-2">
          <ShieldCheck className="w-4 h-4 text-emerald-600 shrink-0" />
          <span>Role changes require System/Bank Administrator approval.</span>
        </div>
      </div>

      <div className="grid grid-cols-1 md:grid-cols-2 gap-6">
        <div className="bg-white rounded-2xl border border-slate-200 p-6 shadow-xs space-y-4">
          <h3 className="text-base font-bold text-slate-900 border-b border-slate-100 pb-3">
            Institutional Assignment
          </h3>

          <div className="space-y-3 text-sm">
            <div>
              <span className="text-xs text-slate-400 block font-bold uppercase">Official Email</span>
              <span className="font-semibold text-slate-800">{user?.email || "Not provided"}</span>
            </div>
            <div>
              <span className="text-xs text-slate-400 block font-bold uppercase">Direct Phone</span>
              <span className="font-semibold text-slate-800">{user?.phone_number || "Not provided"}</span>
            </div>
            <div>
              <span className="text-xs text-slate-400 block font-bold uppercase">Facility Affiliation</span>
              <span className="font-semibold text-slate-800">
                {user?.blood_bank_name || user?.hospital_name || "Unassigned"}
              </span>
            </div>
            <div>
              <span className="text-xs text-slate-400 block font-bold uppercase">Verification Status</span>
              <span className="font-semibold text-slate-800">
                {user?.is_verified ? "Verified Credentials" : "Standard Active Account"}
              </span>
            </div>
          </div>
        </div>

        <div className="bg-white rounded-2xl border border-slate-200 p-6 shadow-xs">
          <h3 className="text-base font-bold text-slate-900 border-b border-slate-100 pb-3 flex items-center gap-2">
            <Key className="w-4 h-4 text-slate-600" />
            Update Security Password
          </h3>

          <div className="mt-3">
            <ErrorAlert message={error} onDismiss={() => setError(null)} />
          </div>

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
                placeholder="Enter current password"
              />
            </div>

            <div>
              <label className="block text-xs font-semibold text-slate-700 uppercase mb-1">
                New Password
              </label>
              <input
                type="password"
                required
                minLength={8}
                value={newPassword}
                onChange={(e) => setNewPassword(e.target.value)}
                className="w-full px-3 py-2 text-sm bg-slate-50 border border-slate-200 rounded-lg focus:outline-hidden focus:ring-2 focus:ring-rose-500 focus:bg-white"
                placeholder="Minimum 8 characters"
              />
            </div>

            <div>
              <label className="block text-xs font-semibold text-slate-700 uppercase mb-1">
                Confirm New Password
              </label>
              <input
                type="password"
                required
                minLength={8}
                value={confirmPassword}
                onChange={(e) => setConfirmPassword(e.target.value)}
                className="w-full px-3 py-2 text-sm bg-slate-50 border border-slate-200 rounded-lg focus:outline-hidden focus:ring-2 focus:ring-rose-500 focus:bg-white"
                placeholder="Re-enter new password"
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
