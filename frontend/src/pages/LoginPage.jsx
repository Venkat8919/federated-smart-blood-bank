import React, { useState, useEffect } from "react";
import { Link, useNavigate, useLocation } from "react-router-dom";
import { Droplet, User, ArrowRight, KeyRound } from "lucide-react";
import { useAuth } from "../context/AuthContext";
import { getDevAccountsStatus } from "../api/auth";
import { ErrorAlert } from "../components/common/ErrorAlert";
import { PasswordInput } from "../components/common/PasswordInput";

const DEV_PRESETS = [
  { username: "admin_apex", password: "Password@123!", label: "Bank Admin (Apex Regional)" },
  { username: "nurse_priya", password: "Password@123!", label: "Hospital Staff (Victoria)" },
  { username: "tech_vikram", password: "Password@123!", label: "Bank Staff / Phlebotomist" },
  { username: "admin_system", password: "Password@123!", label: "System Superuser" },
];

export const LoginPage = () => {
  const [username, setUsername] = useState("");
  const [password, setPassword] = useState("");
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState(null);
  const [devAccountsMap, setDevAccountsMap] = useState({});
  const [devStatusLoaded, setDevStatusLoaded] = useState(false);
  const [provisionCmd, setProvisionCmd] = useState("python backend/manage.py provision_dev_accounts");

  const { login } = useAuth();
  const navigate = useNavigate();
  const location = useLocation();
  const from = location.state?.from?.pathname || "/";

  useEffect(() => {
    if (!import.meta.env.DEV) return;
    let active = true;
    getDevAccountsStatus()
      .then((res) => {
        if (!active) return;
        const map = {};
        for (const acc of res?.accounts || []) {
          map[acc.username] = acc;
        }
        setDevAccountsMap(map);
        if (res?.provision_command) setProvisionCmd(res.provision_command);
        setDevStatusLoaded(true);
      })
      .catch(() => {
        if (active) setDevStatusLoaded(false);
      });
    return () => {
      active = false;
    };
  }, []);

  const handleSubmit = async (e) => {
    e.preventDefault();
    if (loading) return;
    if (!username.trim() || !password) {
      setError("Please enter both institutional ID / username and password.");
      return;
    }

    setLoading(true);
    setError(null);
    try {
      await login({ username: username.trim(), password });
      navigate(from, { replace: true });
    } catch (err) {
      setError(err.message || "Failed to log in. Please check your credentials.");
    } finally {
      setLoading(false);
    }
  };

  const handleAutofillPreset = (presetUsername, presetPassword) => {
    const info = devAccountsMap[presetUsername];
    if (devStatusLoaded && info && (!info.provisioned || !info.is_active)) {
      setError(
        !info.provisioned
          ? `Account '${presetUsername}' is not provisioned in the database. Run: ${provisionCmd}`
          : `Account '${presetUsername}' is disabled. Contact the administrator.`
      );
      return;
    }
    setUsername(presetUsername);
    setPassword(presetPassword);
    setError(null);
  };

  const hasMissingDevAccount =
    devStatusLoaded &&
    DEV_PRESETS.some((p) => {
      const info = devAccountsMap[p.username];
      return info && (!info.provisioned || !info.is_active);
    });

  return (
    <div className="min-h-screen bg-gradient-to-br from-slate-900 via-slate-800 to-rose-950 flex flex-col justify-center py-12 sm:px-6 lg:px-8">
      <div className="sm:mx-auto sm:w-full sm:max-w-md text-center">
        <div className="inline-flex items-center justify-center w-14 h-14 rounded-2xl bg-rose-600 text-white shadow-lg shadow-rose-600/30 mb-4">
          <Droplet className="w-8 h-8 fill-white" />
        </div>
        <h2 className="text-3xl font-extrabold text-white tracking-tight">
          FedBlood<span className="text-rose-500">.AI</span>
        </h2>
        <p className="mt-2 text-sm text-slate-300">
          Federated Smart Blood Bank & Collaborative Supply Network
        </p>
      </div>

      <div className="mt-8 sm:mx-auto sm:w-full sm:max-w-md px-4">
        <div className="bg-white py-8 px-6 shadow-2xl rounded-2xl sm:px-10 border border-slate-100">
          <div className="mb-6">
            <h3 className="text-lg font-bold text-slate-800">Clinical Portal Login</h3>
            <p className="text-xs text-slate-500 mt-1">
              Sign in with your verified institutional credentials to access protected clinical data.
            </p>
          </div>

          <ErrorAlert message={error} onDismiss={() => setError(null)} />

          <form className="space-y-4" onSubmit={handleSubmit}>
            <div>
              <label className="block text-xs font-semibold text-slate-700 uppercase tracking-wider mb-1">
                Institutional ID / Username
              </label>
              <div className="relative">
                <User className="w-4 h-4 text-slate-400 absolute left-3 top-1/2 -translate-y-1/2" />
                <input
                  type="text"
                  required
                  autoFocus
                  autoComplete="username"
                  value={username}
                  onChange={(e) => setUsername(e.target.value)}
                  className="w-full pl-9 pr-3 py-2 text-sm bg-slate-50 border border-slate-200 rounded-lg focus:outline-hidden focus:ring-2 focus:ring-rose-500 focus:bg-white"
                  placeholder="Enter username"
                />
              </div>
            </div>

            <div>
              <label className="block text-xs font-semibold text-slate-700 uppercase tracking-wider mb-1">
                Password
              </label>
              <PasswordInput
                required
                autoComplete="current-password"
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                placeholder="Enter password"
              />
              <div className="flex justify-end mt-1.5">
                <Link to="/forgot-password" className="text-[11px] font-semibold text-rose-600 hover:text-rose-700">
                  Forgot password?
                </Link>
              </div>
            </div>

            <button
              type="submit"
              disabled={loading}
              className="w-full mt-2 flex items-center justify-center gap-2 py-2.5 px-4 rounded-lg text-sm font-semibold text-white bg-rose-600 hover:bg-rose-700 active:bg-rose-800 transition shadow-md shadow-rose-600/20 disabled:opacity-50 cursor-pointer"
            >
              {loading ? "Authenticating with Server..." : "Authorize Access"}
              <ArrowRight className="w-4 h-4" />
            </button>
          </form>

          {/* Seed accounts reference gated to DEV mode only — never bundled in production builds */}
          {import.meta.env.DEV && (
            <div className="mt-6 pt-6 border-t border-slate-100">
              <div className="flex items-center gap-1.5 text-xs font-semibold text-slate-500 mb-2 uppercase tracking-wider">
                <KeyRound className="w-3.5 h-3.5 text-rose-500" />
                <span>Dev Autofill Test Accounts</span>
              </div>
              <p className="text-[11px] text-slate-400 mb-3">
                Development-only autofill helper. Click a provisioned account and submit to authenticate against Django:
              </p>

              <div className="grid grid-cols-2 gap-2 text-xs">
                {DEV_PRESETS.map((preset) => {
                  const info = devAccountsMap[preset.username];
                  const isReady = !devStatusLoaded || (info?.provisioned && info?.is_active);
                  const badgeText = !devStatusLoaded
                    ? null
                    : !info?.provisioned
                    ? "Not provisioned"
                    : !info?.is_active
                    ? "Disabled"
                    : "Ready";
                  const badgeClass =
                    badgeText === "Ready"
                      ? "bg-emerald-50 text-emerald-700 border-emerald-200"
                      : "bg-amber-50 text-amber-800 border-amber-200";
                  return (
                    <button
                      key={preset.username}
                      type="button"
                      disabled={devStatusLoaded && !isReady}
                      onClick={() => handleAutofillPreset(preset.username, preset.password)}
                      className={`p-2 text-left rounded-lg border transition ${
                        isReady
                          ? "bg-slate-50 hover:bg-rose-50 hover:border-rose-300 border-slate-200 cursor-pointer"
                          : "bg-slate-100 border-slate-200 opacity-70 cursor-not-allowed"
                      }`}
                    >
                      <div className="flex items-center justify-between gap-1">
                        <span className="font-semibold text-slate-800">{preset.username}</span>
                        {badgeText && (
                          <span className={`px-1.5 py-0.5 rounded-full text-[9px] font-bold border ${badgeClass}`}>
                            {badgeText}
                          </span>
                        )}
                      </div>
                      <div className="text-[10px] text-slate-500 mt-0.5">{preset.label}</div>
                    </button>
                  );
                })}
              </div>

              {hasMissingDevAccount && (
                <div className="mt-3 p-2.5 rounded-lg bg-amber-50 border border-amber-200 text-[11px] text-amber-900">
                  Some dev accounts are not yet provisioned in PostgreSQL. Run:{" "}
                  <code className="font-mono font-semibold">{provisionCmd}</code>
                </div>
              )}
            </div>
          )}

          <div className="mt-6 text-center text-xs text-slate-500">
            Don't have institutional clearance?{" "}
            <Link to="/register" className="font-semibold text-rose-600 hover:text-rose-700">
              Register New Facility / Donor
            </Link>
          </div>
        </div>
      </div>
    </div>
  );
};
