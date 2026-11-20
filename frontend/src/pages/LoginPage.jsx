import React, { useState } from "react";
import { Link, useNavigate, useLocation } from "react-router-dom";
import { Droplet, Lock, User, ArrowRight, ShieldCheck } from "lucide-react";
import { useAuth } from "../context/AuthContext";
import { ErrorAlert } from "../components/common/ErrorAlert";

export const LoginPage = () => {
  const [username, setUsername] = useState("bank_admin");
  const [password, setPassword] = useState("Admin@12345");
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState(null);

  const { login, switchDemoRole } = useAuth();
  const navigate = useNavigate();
  const location = useLocation();
  const from = location.state?.from?.pathname || "/";

  const handleSubmit = async (e) => {
    e.preventDefault();
    setLoading(true);
    setError(null);
    try {
      await login({ username, password });
      navigate(from, { replace: true });
    } catch (err) {
      setError(err.message || "Failed to log in. Please check your credentials.");
    } finally {
      setLoading(false);
    }
  };

  const handleQuickLogin = (roleKey) => {
    switchDemoRole(roleKey);
    navigate(from, { replace: true });
  };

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
              Sign in using your institutional credentials or demo presets.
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
                  value={username}
                  onChange={(e) => setUsername(e.target.value)}
                  className="w-full pl-9 pr-3 py-2 text-sm bg-slate-50 border border-slate-200 rounded-lg focus:outline-hidden focus:ring-2 focus:ring-rose-500 focus:bg-white"
                  placeholder="e.g. bank_admin"
                />
              </div>
            </div>

            <div>
              <label className="block text-xs font-semibold text-slate-700 uppercase tracking-wider mb-1">
                Password
              </label>
              <div className="relative">
                <Lock className="w-4 h-4 text-slate-400 absolute left-3 top-1/2 -translate-y-1/2" />
                <input
                  type="password"
                  required
                  value={password}
                  onChange={(e) => setPassword(e.target.value)}
                  className="w-full pl-9 pr-3 py-2 text-sm bg-slate-50 border border-slate-200 rounded-lg focus:outline-hidden focus:ring-2 focus:ring-rose-500 focus:bg-white"
                  placeholder="••••••••"
                />
              </div>
            </div>

            <button
              type="submit"
              disabled={loading}
              className="w-full mt-2 flex items-center justify-center gap-2 py-2.5 px-4 rounded-lg text-sm font-semibold text-white bg-rose-600 hover:bg-rose-700 active:bg-rose-800 transition shadow-md shadow-rose-600/20 disabled:opacity-50"
            >
              {loading ? "Authenticating..." : "Authorize Access"}
              <ArrowRight className="w-4 h-4" />
            </button>
          </form>

          {/* Quick Preset Accounts for Evaluators */}
          <div className="mt-6 pt-6 border-t border-slate-100">
            <div className="flex items-center gap-1.5 text-xs font-semibold text-slate-500 mb-3 uppercase tracking-wider">
              <ShieldCheck className="w-4 h-4 text-emerald-600" />
              <span>Instant Evaluator Bypass</span>
            </div>

            <div className="grid grid-cols-2 gap-2 text-xs">
              <button
                type="button"
                onClick={() => handleQuickLogin("bank_admin")}
                className="p-2 text-left bg-slate-50 hover:bg-rose-50 hover:text-rose-700 rounded-lg border border-slate-200 transition"
              >
                <div className="font-semibold text-slate-800">Metro Central Hub</div>
                <div className="text-[10px] text-slate-500">Bank Administrator</div>
              </button>

              <button
                type="button"
                onClick={() => handleQuickLogin("hospital_staff")}
                className="p-2 text-left bg-slate-50 hover:bg-rose-50 hover:text-rose-700 rounded-lg border border-slate-200 transition"
              >
                <div className="font-semibold text-slate-800">Victoria Hospital</div>
                <div className="text-[10px] text-slate-500">Trauma Officer</div>
              </button>

              <button
                type="button"
                onClick={() => handleQuickLogin("bank_staff")}
                className="p-2 text-left bg-slate-50 hover:bg-rose-50 hover:text-rose-700 rounded-lg border border-slate-200 transition"
              >
                <div className="font-semibold text-slate-800">Phlebotomy Lab</div>
                <div className="text-[10px] text-slate-500">Staff Technician</div>
              </button>

              <button
                type="button"
                onClick={() => handleQuickLogin("system_admin")}
                className="p-2 text-left bg-slate-50 hover:bg-rose-50 hover:text-rose-700 rounded-lg border border-slate-200 transition"
              >
                <div className="font-semibold text-slate-800">Federated Grid</div>
                <div className="text-[10px] text-slate-500">System Admin</div>
              </button>
            </div>
          </div>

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
