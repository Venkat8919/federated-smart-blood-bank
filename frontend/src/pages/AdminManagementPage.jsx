import React, { useState, useEffect, useCallback } from "react";
import { Shield, Users, History, RefreshCw } from "lucide-react";
import {
  getUsers,
  assignUserRole,
  associateUserFacility,
  setUserActive,
  getUserRoleAudits,
} from "../api/admin";
import { getBloodBanks, getHospitals } from "../api/hospitals";
import { useAuth } from "../context/AuthContext";
import { LoadingSpinner } from "../components/common/LoadingSpinner";
import { ErrorAlert } from "../components/common/ErrorAlert";
import { Badge } from "../components/common/Badge";
import { formatDateTime } from "../utils/formatters";

const ROLE_OPTIONS = [
  "SYSTEM_ADMIN",
  "BANK_ADMIN",
  "BANK_STAFF",
  "LAB_TECH",
  "HOSPITAL_STAFF",
  "DONOR",
];

export const AdminManagementPage = () => {
  const { user: currentUser } = useAuth();
  const [tab, setTab] = useState("users");
  const [users, setUsers] = useState([]);
  const [banks, setBanks] = useState([]);
  const [hospitals, setHospitals] = useState([]);
  const [audits, setAudits] = useState([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState(null);
  const [msg, setMsg] = useState(null);

  const [roleEdits, setRoleEdits] = useState({});
  const [facilityEdits, setFacilityEdits] = useState({});

  const isSysAdmin = ["SYSTEM_ADMIN", "SUPER_ADMIN"].includes(currentUser?.role);

  const loadData = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const [u, b] = await Promise.all([
        getUsers(),
        getBloodBanks(),
      ]);
      setUsers(u);
      setBanks(b);

      const failures = [];
      const [hRes, aRes] = await Promise.allSettled([
        getHospitals(),
        isSysAdmin ? getUserRoleAudits() : Promise.resolve([]),
      ]);
      if (hRes.status === "fulfilled") {
        setHospitals(hRes.value);
      } else {
        setHospitals([]);
        failures.push(`hospitals (${hRes.reason?.message || "request failed"})`);
      }
      if (isSysAdmin) {
        if (aRes.status === "fulfilled") {
          setAudits(aRes.value);
        } else {
          setAudits([]);
          failures.push(`role audits (${aRes.reason?.message || "request failed"})`);
        }
      }
      if (failures.length > 0) {
        setError(`Some admin data failed to load: ${failures.join("; ")}.`);
      }
    } catch (err) {
      setError(err.message || "Failed to load admin management console.");
    } finally {
      setLoading(false);
    }
  }, [isSysAdmin]);

  useEffect(() => {
    loadData();
  }, [loadData]);

  const handleAssignRole = async (u) => {
    setError(null);
    setMsg(null);
    const newRole = roleEdits[u.id] || u.role;
    try {
      await assignUserRole(u.id, newRole, `Updated via Admin Console by ${currentUser?.username}`);
      setMsg(`Role updated for ${u.username} -> ${newRole}.`);
      loadData();
    } catch (err) {
      setError(err.message || "Failed to update role.");
    }
  };

  const handleAssociate = async (u) => {
    setError(null);
    setMsg(null);
    const edit = facilityEdits[u.id] || {};
    try {
      await associateUserFacility(u.id, {
        blood_bank: edit.blood_bank !== undefined ? edit.blood_bank || null : u.blood_bank || null,
        hospital: edit.hospital !== undefined ? edit.hospital || null : u.hospital || null,
      });
      setMsg(`Facility updated for ${u.username}.`);
      loadData();
    } catch (err) {
      setError(err.message || "Failed to associate facility.");
    }
  };

  const handleToggleActive = async (u) => {
    setError(null);
    setMsg(null);
    try {
      await setUserActive(u.id, !u.is_active, "Toggled via Admin Console");
      setMsg(`${u.username} is now ${!u.is_active ? "ACTIVE" : "DEACTIVATED"}.`);
      loadData();
    } catch (err) {
      setError(err.message || "Failed to toggle user status.");
    }
  };

  if (loading) return <LoadingSpinner message="Loading Administrator Console..." />;

  return (
    <div className="space-y-6">
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-black text-slate-900 flex items-center gap-2">
            <Shield className="w-6 h-6 text-rose-600" /> Administrator Console
          </h1>
          <p className="text-sm text-slate-500 mt-1">
            Role assignment, facility association, account activation & immutable RBAC audit log.
          </p>
        </div>
        <button onClick={loadData} className="inline-flex items-center gap-2 px-3 py-2 bg-white border border-slate-300 text-xs font-semibold rounded-lg hover:bg-slate-50">
          <RefreshCw className="w-3.5 h-3.5" /> Refresh
        </button>
      </div>

      <ErrorAlert message={error} onDismiss={() => setError(null)} />
      {msg && <div className="p-3 rounded-xl bg-emerald-50 border border-emerald-200 text-emerald-800 text-sm">{msg}</div>}

      <div className="flex gap-2 border-b border-slate-200 pb-2">
        <button onClick={() => setTab("users")} className={`inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg text-xs font-semibold ${tab === "users" ? "bg-rose-600 text-white" : "bg-white border border-slate-200"}`}>
          <Users className="w-3.5 h-3.5" /> Users & Staff ({users.length})
        </button>
        {isSysAdmin && (
          <button onClick={() => setTab("audits")} className={`inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg text-xs font-semibold ${tab === "audits" ? "bg-rose-600 text-white" : "bg-white border border-slate-200"}`}>
            <History className="w-3.5 h-3.5" /> Role Audit Trail ({audits.length})
          </button>
        )}
      </div>

      {tab === "users" && (
        <div className="bg-white rounded-2xl border border-slate-200 overflow-x-auto">
          <table className="w-full text-xs text-left">
            <thead className="bg-slate-50 text-slate-500 uppercase border-b border-slate-200">
              <tr>
                <th className="p-3">User</th>
                <th className="p-3">Status</th>
                <th className="p-3">Role Assignment</th>
                <th className="p-3">Facility</th>
                <th className="p-3">Actions</th>
              </tr>
            </thead>
            <tbody>
              {users.map((u) => {
                const edit = facilityEdits[u.id] || {};
                return (
                  <tr key={u.id} className="border-b border-slate-100">
                    <td className="p-3">
                      <div className="font-bold text-slate-900">{u.username}</div>
                      <div className="text-slate-500">{u.email}</div>
                    </td>
                    <td className="p-3">
                      <Badge variant={u.is_active ? "success" : "danger"}>{u.is_active ? "ACTIVE" : "INACTIVE"}</Badge>
                    </td>
                    <td className="p-3">
                      <div className="flex items-center gap-1.5">
                        <select
                          value={roleEdits[u.id] || u.role}
                          onChange={(e) => setRoleEdits({ ...roleEdits, [u.id]: e.target.value })}
                          className="px-2 py-1 border border-slate-300 rounded-md"
                        >
                          {ROLE_OPTIONS.map((r) => <option key={r} value={r}>{r}</option>)}
                        </select>
                        <button onClick={() => handleAssignRole(u)} className="px-2 py-1 bg-slate-900 text-white rounded-md">Save</button>
                      </div>
                    </td>
                    <td className="p-3">
                      <div className="flex flex-col gap-1">
                        <select
                          value={edit.blood_bank !== undefined ? edit.blood_bank : u.blood_bank || ""}
                          onChange={(e) => setFacilityEdits({ ...facilityEdits, [u.id]: { ...edit, blood_bank: e.target.value } })}
                          className="px-2 py-1 border border-slate-300 rounded-md"
                        >
                          <option value="">No Blood Bank</option>
                          {banks.map((b) => <option key={b.id} value={b.id}>{b.name}</option>)}
                        </select>
                        {isSysAdmin && (
                          <select
                            value={edit.hospital !== undefined ? edit.hospital : u.hospital || ""}
                            onChange={(e) => setFacilityEdits({ ...facilityEdits, [u.id]: { ...edit, hospital: e.target.value } })}
                            className="px-2 py-1 border border-slate-300 rounded-md"
                          >
                            <option value="">No Hospital</option>
                            {hospitals.map((h) => <option key={h.id} value={h.id}>{h.name}</option>)}
                          </select>
                        )}
                      </div>
                    </td>
                    <td className="p-3">
                      <div className="flex flex-col gap-1">
                        <button onClick={() => handleAssociate(u)} className="px-2.5 py-1 bg-indigo-600 text-white rounded-md">Update Facility</button>
                        <button
                          disabled={u.id === currentUser?.id}
                          onClick={() => handleToggleActive(u)}
                          className={`px-2.5 py-1 rounded-md text-white disabled:opacity-40 ${u.is_active ? "bg-rose-600" : "bg-emerald-600"}`}
                        >
                          {u.is_active ? "Deactivate" : "Activate"}
                        </button>
                      </div>
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      )}

      {tab === "audits" && (
        <div className="bg-white rounded-2xl border border-slate-200 overflow-x-auto">
          <table className="w-full text-xs text-left">
            <thead className="bg-slate-50 text-slate-500 uppercase border-b border-slate-200">
              <tr>
                <th className="p-3">User</th>
                <th className="p-3">Previous</th>
                <th className="p-3">New Role</th>
                <th className="p-3">Assigned By</th>
                <th className="p-3">Reason</th>
                <th className="p-3">Time</th>
              </tr>
            </thead>
            <tbody>
              {audits.map((a) => (
                <tr key={a.id} className="border-b border-slate-100">
                  <td className="p-3 font-semibold">{a.user_username || a.user}</td>
                  <td className="p-3">{a.previous_role}</td>
                  <td className="p-3"><Badge variant="info">{a.new_role}</Badge></td>
                  <td className="p-3">{a.assigned_by_username || a.assigned_by || "-"}</td>
                  <td className="p-3">{a.reason || "-"}</td>
                  <td className="p-3">{formatDateTime(a.created_at)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </div>
  );
};
