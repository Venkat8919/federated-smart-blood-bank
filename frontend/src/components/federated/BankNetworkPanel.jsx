import React, { useState, useEffect, useCallback } from "react";
import { Shield, Plus, RefreshCw, KeyRound, Ban, CheckCircle2, PauseCircle } from "lucide-react";
import {
  listFederatedBanks,
  registerFederatedBank,
  runFederatedBankAction,
} from "../../api/ai";
import { Modal } from "../common/Modal";
import { ErrorAlert } from "../common/ErrorAlert";

const credBadge = (status) => {
  const s = String(status || "").toUpperCase();
  if (s === "ACTIVE") return "bg-emerald-50 text-emerald-700 border-emerald-200";
  if (s === "PENDING") return "bg-sky-50 text-sky-700 border-sky-200";
  if (s === "SUSPENDED" || s === "EXPIRED") return "bg-amber-50 text-amber-800 border-amber-200";
  if (s === "REVOKED") return "bg-rose-50 text-rose-700 border-rose-200";
  return "bg-slate-100 text-slate-600 border-slate-200";
};

export const BankNetworkPanel = ({ isSystemAdmin }) => {
  const [banks, setBanks] = useState([]);
  const [showRegister, setShowRegister] = useState(false);
  const [form, setForm] = useState({
    federated_bank_id: "",
    bank_name: "",
    institution_info: "",
    validity_days: 365,
  });
  const [busyId, setBusyId] = useState(null);
  const [error, setError] = useState(null);
  const [notice, setNotice] = useState(null);

  const loadBanks = useCallback(async () => {
    try {
      const res =
        typeof listFederatedBanks === "function"
          ? await listFederatedBanks().catch(() => null)
          : null;
      setBanks(res?.banks || []);
    } catch {
      // Non-fatal
    }
  }, []);

  useEffect(() => {
    loadBanks();
  }, [loadBanks]);

  const handleRegister = async (e) => {
    e.preventDefault();
    setError(null);
    setNotice(null);
    try {
      const res = await registerFederatedBank({
        ...form,
        validity_days: Number(form.validity_days),
      });
      setShowRegister(false);
      setForm({ federated_bank_id: "", bank_name: "", institution_info: "", validity_days: 365 });
      setNotice(
        `Registered '${res.federated_bank_id}' (Ed25519 fingerprint: ${String(res.key_fingerprint || "").slice(0, 12)}...). Private key saved only on local disk.`
      );
      await loadBanks();
    } catch (err) {
      setError(err.message || "Bank registration failed.");
    }
  };

  const handleAction = async (bank, action) => {
    if (action === "revoke") {
      if (!window.confirm(`Permanently revoke identity '${bank.federated_bank_id}'?`)) return;
    }
    setBusyId(bank.id);
    setError(null);
    setNotice(null);
    try {
      await runFederatedBankAction(bank.id, { action });
      setNotice(`Applied '${action}' to ${bank.federated_bank_id}. Public registry synchronized.`);
      await loadBanks();
    } catch (err) {
      setError(err.message || `Action '${action}' failed.`);
    } finally {
      setBusyId(null);
    }
  };

  return (
    <div className="bg-white rounded-2xl border border-slate-200 overflow-hidden shadow-xs">
      <div className="p-4 border-b border-slate-100 flex items-center justify-between flex-wrap gap-2">
        <div className="flex items-center gap-2">
          <Shield className="w-4 h-4 text-emerald-600" />
          <div>
            <h3 className="text-sm font-bold text-slate-800">
              Federated Bank Network &amp; Ed25519 Identity Management
            </h3>
            <p className="text-[11px] text-slate-500">
              Authenticated bank identities bound to Bonawitz SecAgg advertisements. Private keys never leave local node storage or enter PostgreSQL.
            </p>
          </div>
        </div>
        <div className="flex items-center gap-2">
          <button
            type="button"
            onClick={loadBanks}
            className="inline-flex items-center gap-1 px-2.5 py-1.5 rounded-xl border border-slate-200 text-xs font-bold text-slate-700 hover:bg-slate-50"
          >
            <RefreshCw className="w-3.5 h-3.5" /> Refresh
          </button>
          {isSystemAdmin && (
            <button
              type="button"
              onClick={() => setShowRegister(true)}
              className="inline-flex items-center gap-1 px-3 py-1.5 rounded-xl bg-emerald-600 text-white text-xs font-bold hover:bg-emerald-700"
            >
              <Plus className="w-3.5 h-3.5" /> Register Bank
            </button>
          )}
        </div>
      </div>

      <div className="px-4 pt-3 space-y-2">
        <ErrorAlert message={error} onDismiss={() => setError(null)} />
        {notice && (
          <div className="p-2.5 rounded-xl bg-emerald-50 border border-emerald-200 text-xs font-semibold text-emerald-800">
            {notice}
          </div>
        )}
      </div>

      {banks.length > 0 ? (
        <div className="overflow-x-auto mt-2">
          <table className="w-full text-left text-xs text-slate-600">
            <thead className="bg-slate-50 border-y border-slate-200 text-slate-700 font-semibold uppercase">
              <tr>
                <th className="px-4 py-2.5">Bank ID / Name</th>
                <th className="px-3 py-2.5">Status</th>
                <th className="px-3 py-2.5">Key Fingerprint (Ed25519)</th>
                <th className="px-3 py-2.5">Expires</th>
                <th className="px-4 py-2.5 text-right">Controls</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {banks.map((b) => (
                <tr key={b.id} className="hover:bg-slate-50/70">
                  <td className="px-4 py-2.5">
                    <div className="font-bold text-slate-900">{b.federated_bank_id}</div>
                    <div className="text-[11px] text-slate-500">{b.bank_name}</div>
                  </td>
                  <td className="px-3 py-2.5">
                    <span className={`inline-flex px-2 py-0.5 rounded-full text-[10px] font-bold border ${credBadge(b.credential_status)}`}>
                      {b.credential_status}
                    </span>
                  </td>
                  <td className="px-3 py-2.5 font-mono text-[11px] text-slate-500">
                    {b.key_fingerprint ? `${b.key_fingerprint.slice(0, 16)}…` : "—"}
                  </td>
                  <td className="px-3 py-2.5 font-mono text-[11px]">
                    {b.expires_at ? b.expires_at.slice(0, 10) : "—"}
                  </td>
                  <td className="px-4 py-2.5 text-right whitespace-nowrap space-x-1">
                    {isSystemAdmin && !b.is_revoked && (
                      <>
                        {!b.is_approved && (
                          <button
                            type="button"
                            disabled={busyId === b.id}
                            onClick={() => handleAction(b, "approve")}
                            className="inline-flex items-center gap-1 px-2 py-1 rounded-lg bg-emerald-600 text-white text-[11px] font-bold hover:bg-emerald-700"
                          >
                            <CheckCircle2 className="w-3 h-3" /> Approve
                          </button>
                        )}
                        {b.is_approved && !b.is_active && (
                          <button
                            type="button"
                            disabled={busyId === b.id}
                            onClick={() => handleAction(b, "activate")}
                            className="inline-flex items-center gap-1 px-2 py-1 rounded-lg bg-sky-600 text-white text-[11px] font-bold"
                          >
                            Activate
                          </button>
                        )}
                        {b.is_active && (
                          <button
                            type="button"
                            disabled={busyId === b.id}
                            onClick={() => handleAction(b, "suspend")}
                            className="inline-flex items-center gap-1 px-2 py-1 rounded-lg border border-amber-200 text-amber-800 text-[11px] font-bold hover:bg-amber-50"
                          >
                            <PauseCircle className="w-3 h-3" /> Suspend
                          </button>
                        )}
                        <button
                          type="button"
                          disabled={busyId === b.id}
                          onClick={() => handleAction(b, "renew")}
                          className="inline-flex items-center gap-1 px-2 py-1 rounded-lg border border-slate-200 text-slate-700 text-[11px] font-bold hover:bg-slate-50"
                        >
                          Renew
                        </button>
                        <button
                          type="button"
                          disabled={busyId === b.id}
                          onClick={() => handleAction(b, "rotate_key")}
                          className="inline-flex items-center gap-1 px-2 py-1 rounded-lg border border-indigo-200 text-indigo-700 text-[11px] font-bold hover:bg-indigo-50"
                        >
                          <KeyRound className="w-3 h-3" /> Rotate Key
                        </button>
                        <button
                          type="button"
                          disabled={busyId === b.id}
                          onClick={() => handleAction(b, "revoke")}
                          className="inline-flex items-center gap-1 px-2 py-1 rounded-lg border border-rose-200 text-rose-700 text-[11px] font-bold hover:bg-rose-50"
                        >
                          <Ban className="w-3 h-3" /> Revoke
                        </button>
                      </>
                    )}
                    {b.is_revoked && (
                      <span className="text-[11px] text-rose-600 font-semibold">Revoked</span>
                    )}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      ) : (
        <div className="p-4 text-xs text-slate-500">
          No federated bank identities registered yet.
          {isSystemAdmin ? " Click 'Register Bank' to issue an Ed25519 identity keypair and publish its public key to the server registry." : ""}
        </div>
      )}

      <Modal isOpen={showRegister} onClose={() => setShowRegister(false)} title="Register Federated Blood Bank Identity">
        <form onSubmit={handleRegister} className="space-y-3 text-xs">
          <div>
            <label className="block font-bold text-slate-700 mb-1">Federated Bank ID</label>
            <input
              required
              value={form.federated_bank_id}
              onChange={(e) => setForm({ ...form, federated_bank_id: e.target.value })}
              placeholder="e.g. BB-METRO-01"
              className="w-full px-3 py-2 rounded-lg border border-slate-300 font-mono"
            />
          </div>
          <div>
            <label className="block font-bold text-slate-700 mb-1">Bank Name</label>
            <input
              required
              value={form.bank_name}
              onChange={(e) => setForm({ ...form, bank_name: e.target.value })}
              placeholder="Metro Central Blood Bank"
              className="w-full px-3 py-2 rounded-lg border border-slate-300"
            />
          </div>
          <div>
            <label className="block font-bold text-slate-700 mb-1">Institution Info</label>
            <input
              value={form.institution_info}
              onChange={(e) => setForm({ ...form, institution_info: e.target.value })}
              placeholder="Optional license / region details"
              className="w-full px-3 py-2 rounded-lg border border-slate-300"
            />
          </div>
          <div>
            <label className="block font-bold text-slate-700 mb-1">Credential Validity (Days)</label>
            <input
              type="number"
              min={1}
              max={1825}
              value={form.validity_days}
              onChange={(e) => setForm({ ...form, validity_days: e.target.value })}
              className="w-full px-3 py-2 rounded-lg border border-slate-300"
            />
          </div>
          <div className="flex justify-end gap-2 pt-2">
            <button type="button" onClick={() => setShowRegister(false)} className="px-3 py-2 rounded-lg border border-slate-200 font-bold text-slate-600">
              Cancel
            </button>
            <button type="submit" className="px-4 py-2 rounded-lg bg-emerald-600 text-white font-bold hover:bg-emerald-700">
              Generate Ed25519 Identity
            </button>
          </div>
        </form>
      </Modal>
    </div>
  );
};
