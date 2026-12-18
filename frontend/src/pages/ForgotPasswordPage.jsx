import React, { useState } from "react";
import { Link } from "react-router-dom";
import { Droplet, Mail, ArrowLeft, CheckCircle2 } from "lucide-react";
import { requestPasswordReset } from "../api/auth";
import { extractApiError } from "../api/client";
import { ErrorAlert } from "../components/common/ErrorAlert";

export const ForgotPasswordPage = () => {
  const [email, setEmail] = useState("");
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState(null);
  const [submittedMsg, setSubmittedMsg] = useState(null);

  const handleSubmit = async (e) => {
    e.preventDefault();
    setLoading(true);
    setError(null);
    setSubmittedMsg(null);
    try {
      const res = await requestPasswordReset(email.trim());
      setSubmittedMsg(
        res?.message ||
          "If an active account matches that email address, reset instructions have been sent."
      );
    } catch (err) {
      setError(extractApiError(err, "Failed to request password reset."));
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="min-h-screen bg-gradient-to-br from-slate-900 via-slate-800 to-rose-950 flex flex-col justify-center py-12 sm:px-6 lg:px-8">
      <div className="sm:mx-auto sm:w-full sm:max-w-md text-center">
        <div className="inline-flex items-center justify-center w-14 h-14 rounded-2xl bg-rose-600 text-white shadow-lg shadow-rose-600/30 mb-4">
          <Droplet className="w-8 h-8 fill-white" />
        </div>
        <h2 className="text-2xl font-extrabold text-white tracking-tight">
          Password Recovery
        </h2>
        <p className="mt-2 text-sm text-slate-300">
          Reset instructions are sent securely out-of-band via email.
        </p>
      </div>

      <div className="mt-8 sm:mx-auto sm:w-full sm:max-w-md px-4">
        <div className="bg-white py-8 px-6 shadow-2xl rounded-2xl sm:px-10 border border-slate-100">
          <ErrorAlert message={error} onDismiss={() => setError(null)} />

          {submittedMsg ? (
            <div className="p-4 rounded-xl bg-emerald-50 border border-emerald-200 text-emerald-800 text-sm flex items-start gap-2">
              <CheckCircle2 className="w-5 h-5 shrink-0 mt-0.5 text-emerald-600" />
              <div>
                <p className="font-semibold">Request Processed</p>
                <p className="text-xs mt-1">{submittedMsg}</p>
              </div>
            </div>
          ) : (
            <form className="space-y-4" onSubmit={handleSubmit}>
              <div>
                <label className="block text-xs font-semibold text-slate-700 uppercase tracking-wider mb-1">
                  Registered Email Address
                </label>
                <div className="relative">
                  <Mail className="w-4 h-4 text-slate-400 absolute left-3 top-1/2 -translate-y-1/2" />
                  <input
                    type="email"
                    required
                    value={email}
                    onChange={(e) => setEmail(e.target.value)}
                    placeholder="name@hospital.org"
                    className="w-full pl-9 pr-3 py-2 text-sm bg-slate-50 border border-slate-200 rounded-lg focus:outline-hidden focus:ring-2 focus:ring-rose-500 focus:bg-white"
                  />
                </div>
              </div>
              <button
                type="submit"
                disabled={loading}
                className="w-full py-2.5 px-4 rounded-lg text-sm font-semibold text-white bg-rose-600 hover:bg-rose-700 transition disabled:opacity-50"
              >
                {loading ? "Submitting..." : "Send Reset Instructions"}
              </button>
            </form>
          )}

          <div className="mt-6 text-center text-xs">
            <Link
              to="/login"
              className="inline-flex items-center gap-1 font-semibold text-slate-600 hover:text-rose-600"
            >
              <ArrowLeft className="w-3.5 h-3.5" />
              Back to Login
            </Link>
          </div>
        </div>
      </div>
    </div>
  );
};
