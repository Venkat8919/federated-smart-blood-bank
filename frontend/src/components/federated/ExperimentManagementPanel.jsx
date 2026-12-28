import React, { useState, useEffect, useCallback } from "react";
import {
  Play,
  Square,
  RotateCcw,
  Plus,
  Trash2,
  Terminal,
  Activity,
  GitCompare,
  RefreshCw,
} from "lucide-react";
import {
  listFlConfigs,
  createFlConfig,
  deleteFlConfig,
  startFlExperiment,
  stopFlExperiment,
  resumeFlExperiment,
  getFlExperimentLive,
  getFlExperimentLogs,
  compareFlExperiments,
} from "../../api/ai";
import { unwrapList } from "../../api/client";
import { Modal } from "../common/Modal";
import { ConfirmDialog } from "../common/ConfirmDialog";
import { ErrorAlert } from "../common/ErrorAlert";
import { CopyButton } from "../common/CopyButton";
import { useToast } from "../../context/ToastContext";

const SUPPORTED_BANKS = [
  { id: "BB-METRO-01", label: "Metro Central Blood Bank (BB-METRO-01)" },
  { id: "BB-HERITAGE-02", label: "Heritage Regional Blood Bank (BB-HERITAGE-02)" },
  { id: "BB-APEX-03", label: "Apex Regional Transfusion Center (BB-APEX-03)" },
];

const ACTIVE_STATES = new Set(["STARTING", "RUNNING", "STOPPING"]);

const statusBadgeClass = (status) => {
  const s = String(status || "").toUpperCase();
  if (s === "COMPLETED" || s === "CONNECTED") return "bg-emerald-50 text-emerald-700 border-emerald-200";
  if (s === "RUNNING" || s === "STARTING" || s === "TRAINING") return "bg-sky-50 text-sky-700 border-sky-200";
  if (s === "STOPPED" || s === "STOPPING" || s === "INTERRUPTED" || s === "DISCONNECTED") {
    return "bg-amber-50 text-amber-800 border-amber-200";
  }
  if (s === "FAILED") return "bg-rose-50 text-rose-700 border-rose-200";
  return "bg-slate-100 text-slate-600 border-slate-200";
};

export const ExperimentManagementPanel = ({ isSystemAdmin, checkpointOptions = [], onRunUpdated }) => {
  const toast = useToast();
  const [configs, setConfigs] = useState([]);
  const [selectedLiveId, setSelectedLiveId] = useState(null);
  const [liveSnapshot, setLiveSnapshot] = useState(null);
  const [error, setError] = useState(null);
  const [notice, setNotice] = useState(null);
  const [busyId, setBusyId] = useState(null);
  const [confirmState, setConfirmState] = useState(null); // { exp, action: "stop" | "delete" }

  const [showCreate, setShowCreate] = useState(false);
  const [form, setForm] = useState({
    name: "",
    description: "",
    model_type: "lstm",
    num_rounds: 2,
    local_epochs: 1,
    learning_rate: 0.001,
    random_seed: 42,
    selected_banks: ["BB-METRO-01", "BB-HERITAGE-02", "BB-APEX-03"],
    min_clients: 2,
    aggregation_mode: "BONAWITZ_SECAGG",
    secagg_threshold: 2,
    round_timeout: 120,
    resume_from_checkpoint: "",
    proximal_mu: 0,
    rare_group_weight: 1.0,
  });

  const [logModal, setLogModal] = useState({ open: false, expId: null, expName: "", target: "server", lines: [], loading: false });
  const [compareIds, setCompareIds] = useState([]);
  const [compareData, setCompareData] = useState(null);

  const loadConfigs = useCallback(async () => {
    try {
      const res = await listFlConfigs();
      const rows = unwrapList(res);
      setConfigs(rows);
      if (!selectedLiveId && rows.length > 0) {
        const active = rows.find((r) => ACTIVE_STATES.has(r.status));
        setSelectedLiveId((active || rows[0]).id);
      }
    } catch (err) {
      setError(err.message || "Failed to load experiment configurations.");
    }
  }, [selectedLiveId]);

  useEffect(() => {
    loadConfigs();
  }, [loadConfigs]);

  const pollLive = useCallback(async (id) => {
    if (!id) return;
    try {
      const snap = await getFlExperimentLive(id);
      setLiveSnapshot(snap);
    } catch {
      // Ignore transient poll failures
    }
  }, []);

  useEffect(() => {
    if (!selectedLiveId) return;
    pollLive(selectedLiveId);
    const activeExp = configs.find((c) => c.id === selectedLiveId);
    if (activeExp && ACTIVE_STATES.has(activeExp.status)) {
      const timer = setInterval(() => {
        pollLive(selectedLiveId);
        loadConfigs();
      }, 2500);
      return () => clearInterval(timer);
    }
  }, [selectedLiveId, configs, pollLive, loadConfigs]);

  const toggleBank = (bankId) => {
    setForm((prev) => {
      const exists = prev.selected_banks.includes(bankId);
      const next = exists
        ? prev.selected_banks.filter((b) => b !== bankId)
        : [...prev.selected_banks, bankId];
      return { ...prev, selected_banks: next };
    });
  };

  const handleCreate = async (e) => {
    e.preventDefault();
    setError(null);
    setNotice(null);
    try {
      const created = await createFlConfig({
        ...form,
        num_rounds: Number(form.num_rounds),
        local_epochs: Number(form.local_epochs),
        learning_rate: Number(form.learning_rate),
        random_seed: Number(form.random_seed),
        min_clients: Number(form.min_clients),
        secagg_threshold: Number(form.secagg_threshold),
        round_timeout: Number(form.round_timeout),
        extra_params: {
          proximal_mu: Number(form.proximal_mu || 0),
          rare_group_weight: Number(form.rare_group_weight || 1.0),
        },
      });
      setShowCreate(false);
      setSelectedLiveId(created.id);
      setNotice(`Created experiment '${created.name}'.`);
      toast.success(`Created experiment '${created.name}'.`);
      setForm((prev) => ({ ...prev, name: "", description: "" }));
      await loadConfigs();
    } catch (err) {
      const msg = err.message || "Failed to create experiment.";
      setError(msg);
      toast.error(msg);
    }
  };

  const executeAction = async (exp, action) => {
    setBusyId(exp.id);
    setError(null);
    setNotice(null);
    try {
      if (action === "start") {
        await startFlExperiment(exp.id);
        setSelectedLiveId(exp.id);
        const msg = `Started Flower server & client processes for '${exp.name}'.`;
        setNotice(msg);
        toast.success(msg);
      } else if (action === "stop") {
        await stopFlExperiment(exp.id);
        const msg = `Stop signal sent to '${exp.name}'.`;
        setNotice(msg);
        toast.info(msg);
      } else if (action === "resume") {
        await resumeFlExperiment(exp.id);
        setSelectedLiveId(exp.id);
        const msg = `Resumed '${exp.name}' from verified global checkpoint.`;
        setNotice(msg);
        toast.success(msg);
      } else if (action === "delete") {
        await deleteFlConfig(exp.id);
        if (selectedLiveId === exp.id) setSelectedLiveId(null);
        const msg = `Deleted '${exp.name}'.`;
        setNotice(msg);
        toast.success(msg);
      }
      await loadConfigs();
      if (onRunUpdated) onRunUpdated();
    } catch (err) {
      const msg = err.message || `Action '${action}' failed.`;
      setError(msg);
      toast.error(msg);
    } finally {
      setBusyId(null);
    }
  };

  const handleAction = async (exp, action) => {
    if (action === "stop" || action === "delete") {
      setConfirmState({ exp, action });
      return;
    }
    await executeAction(exp, action);
  };

  const openLogs = async (exp, target = "server") => {
    setLogModal({ open: true, expId: exp.id, expName: exp.name, target, lines: [], loading: true });
    try {
      const res = await getFlExperimentLogs(exp.id, target, 200);
      setLogModal((prev) => ({ ...prev, lines: res.lines || [], loading: false }));
    } catch (err) {
      setLogModal((prev) => ({ ...prev, lines: [err.message || "Unable to load logs."], loading: false }));
    }
  };

  const runCompare = async () => {
    try {
      const res = await compareFlExperiments(compareIds);
      setCompareData(res.experiments || []);
    } catch (err) {
      setError(err.message || "Comparison failed.");
    }
  };

  const progressPct =
    liveSnapshot && liveSnapshot.num_rounds > 0
      ? Math.min(100, Math.round((Number(liveSnapshot.current_round || 0) / Number(liveSnapshot.num_rounds)) * 100))
      : 0;

  return (
    <div className="space-y-4">
      <div className="bg-white rounded-2xl border border-slate-200 overflow-hidden shadow-xs">
        <div className="p-4 border-b border-slate-100 flex items-center justify-between flex-wrap gap-2">
          <div>
            <h3 className="text-sm font-bold text-slate-800">
              Experiment Management &amp; Flower Process Orchestration
            </h3>
            <p className="text-[11px] text-slate-500">
              Configure, launch, monitor, stop, and resume real independent Flower gRPC server &amp; blood-bank client processes.
            </p>
          </div>
          <div className="flex items-center gap-2">
            {compareIds.length >= 2 && (
              <button
                type="button"
                onClick={runCompare}
                className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-xl text-xs font-bold bg-white border border-indigo-200 text-indigo-700 hover:bg-indigo-50"
              >
                <GitCompare className="w-3.5 h-3.5" />
                Compare ({compareIds.length})
              </button>
            )}
            <button
              type="button"
              onClick={loadConfigs}
              className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-xl text-xs font-bold bg-white border border-slate-200 text-slate-700 hover:bg-slate-50"
            >
              <RefreshCw className="w-3.5 h-3.5" />
              Sync
            </button>
            {isSystemAdmin && (
              <button
                type="button"
                onClick={() => setShowCreate(true)}
                className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-xl text-xs font-bold bg-indigo-600 text-white hover:bg-indigo-700"
              >
                <Plus className="w-3.5 h-3.5" />
                New Experiment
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

        {configs.length > 0 ? (
          <div className="overflow-x-auto mt-2">
            <table className="w-full text-left text-xs text-slate-600">
              <thead className="bg-slate-50 border-y border-slate-200 text-slate-700 font-semibold uppercase">
                <tr>
                  <th className="px-3 py-2.5 w-8" />
                  <th className="px-3 py-2.5">Experiment</th>
                  <th className="px-3 py-2.5">Mode / Model</th>
                  <th className="px-3 py-2.5">Rounds</th>
                  <th className="px-3 py-2.5">Banks / Quorum</th>
                  <th className="px-3 py-2.5">Status</th>
                  <th className="px-4 py-2.5 text-right">Controls</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {configs.map((exp) => {
                  const isActive = ACTIVE_STATES.has(exp.status);
                  const isChecked = compareIds.includes(exp.id);
                  return (
                    <tr
                      key={exp.id}
                      className={`hover:bg-slate-50/70 ${selectedLiveId === exp.id ? "bg-indigo-50/40" : ""}`}
                    >
                      <td className="px-3 py-2.5">
                        <input
                          type="checkbox"
                          checked={isChecked}
                          aria-label={`Select ${exp.name} for comparison`}
                          onChange={() =>
                            setCompareIds((prev) =>
                              prev.includes(exp.id) ? prev.filter((x) => x !== exp.id) : [...prev, exp.id]
                            )
                          }
                        />
                      </td>
                      <td className="px-3 py-2.5">
                        <div className="flex items-center gap-1">
                          <button
                            type="button"
                            onClick={() => setSelectedLiveId(exp.id)}
                            className="font-bold text-slate-900 hover:text-indigo-700 text-left"
                          >
                            {exp.name}
                          </button>
                          <CopyButton value={exp.id} label="Copy experiment ID" />
                        </div>
                        {exp.description && <div className="text-[11px] text-slate-500">{exp.description}</div>}
                      </td>
                      <td className="px-3 py-2.5 font-mono text-[11px]">
                        <div>{exp.aggregation_mode === "BONAWITZ_SECAGG" ? "Bonawitz SecAgg" : "Weighted FedAvg"}</div>
                        <div className="text-slate-500 uppercase">{exp.model_type} · {exp.local_epochs} ep</div>
                      </td>
                      <td className="px-3 py-2.5 font-mono">{exp.current_round} / {exp.num_rounds}</td>
                      <td className="px-3 py-2.5 font-mono text-[11px]">
                        {(exp.selected_banks || []).length} banks · min {exp.min_clients}
                        {exp.aggregation_mode === "BONAWITZ_SECAGG" ? ` · t=${exp.secagg_threshold}` : ""}
                      </td>
                      <td className="px-3 py-2.5">
                        <span className={`inline-flex px-2 py-0.5 rounded-full text-[10px] font-bold border ${statusBadgeClass(exp.status)}`}>
                          {exp.status}
                        </span>
                      </td>
                      <td className="px-4 py-2.5 text-right whitespace-nowrap space-x-1">
                        {isSystemAdmin && !isActive && (
                          <button
                            type="button"
                            disabled={busyId === exp.id}
                            onClick={() => handleAction(exp, "start")}
                            className="inline-flex items-center gap-1 px-2 py-1 rounded-lg bg-emerald-600 text-white text-[11px] font-bold hover:bg-emerald-700 disabled:opacity-50"
                          >
                            <Play className="w-3 h-3" /> Start
                          </button>
                        )}
                        {isSystemAdmin && isActive && (
                          <button
                            type="button"
                            disabled={busyId === exp.id}
                            onClick={() => handleAction(exp, "stop")}
                            className="inline-flex items-center gap-1 px-2 py-1 rounded-lg bg-rose-600 text-white text-[11px] font-bold hover:bg-rose-700 disabled:opacity-50"
                          >
                            <Square className="w-3 h-3" /> Stop
                          </button>
                        )}
                        {isSystemAdmin && !isActive && ["STOPPED", "COMPLETED", "INTERRUPTED", "FAILED"].includes(exp.status) && (
                          <button
                            type="button"
                            disabled={busyId === exp.id}
                            onClick={() => handleAction(exp, "resume")}
                            className="inline-flex items-center gap-1 px-2 py-1 rounded-lg border border-indigo-200 text-indigo-700 text-[11px] font-bold hover:bg-indigo-50 disabled:opacity-50"
                          >
                            <RotateCcw className="w-3 h-3" /> Resume
                          </button>
                        )}
                        <button
                          type="button"
                          onClick={() => openLogs(exp, isSystemAdmin ? "server" : (exp.selected_banks || [])[0] || "server")}
                          className="inline-flex items-center gap-1 px-2 py-1 rounded-lg border border-slate-200 text-slate-700 text-[11px] font-bold hover:bg-slate-50"
                        >
                          <Terminal className="w-3 h-3" /> Logs
                        </button>
                        {isSystemAdmin && !isActive && (
                          <button
                            type="button"
                            disabled={busyId === exp.id}
                            onClick={() => handleAction(exp, "delete")}
                            className="inline-flex items-center p-1 rounded-lg border border-slate-200 text-slate-500 hover:text-rose-600 hover:border-rose-200"
                            title="Delete experiment"
                          >
                            <Trash2 className="w-3.5 h-3.5" />
                          </button>
                        )}
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        ) : (
          <div className="p-5 text-xs text-slate-500">
            No managed federated experiments created yet.
            {isSystemAdmin ? " Click 'New Experiment' to configure and launch Flower server & clients directly from the dashboard." : ""}
          </div>
        )}
      </div>

      {/* Live Monitor Card */}
      {liveSnapshot && (
        <div className="bg-white rounded-2xl border border-slate-200 p-4 shadow-xs space-y-3">
          <div className="flex items-center justify-between flex-wrap gap-2">
            <div className="flex items-center gap-2">
              <Activity className="w-4 h-4 text-sky-600" />
              <h4 className="text-sm font-bold text-slate-800">
                Live Monitor: {liveSnapshot.name}
              </h4>
            </div>
            <span className={`inline-flex px-2.5 py-0.5 rounded-full text-[11px] font-bold border ${statusBadgeClass(liveSnapshot.status)}`}>
              {liveSnapshot.status}
              {liveSnapshot.server_pid ? ` · PID ${liveSnapshot.server_pid}` : ""}
            </span>
          </div>

          <div>
            <div className="flex justify-between text-[11px] text-slate-600 mb-1">
              <span>Round progress: <strong>{liveSnapshot.current_round} / {liveSnapshot.num_rounds}</strong></span>
              <span>{liveSnapshot.live_metrics?.secagg_stage || liveSnapshot.live_metrics?.stage || "idle"}</span>
            </div>
            <div className="w-full h-2 rounded-full bg-slate-100 overflow-hidden">
              <div className="h-full bg-indigo-600 transition-all" style={{ width: `${progressPct}%` }} />
            </div>
          </div>

          {liveSnapshot.last_error && (
            <div className="p-2 rounded-lg bg-rose-50 border border-rose-200 text-xs text-rose-700">
              {liveSnapshot.last_error}
            </div>
          )}

          {liveSnapshot.clients?.length > 0 && (
            <div className="grid grid-cols-1 md:grid-cols-3 gap-2">
              {liveSnapshot.clients.map((c) => (
                <div key={c.bank_id} className="p-3 rounded-xl border border-slate-200 bg-slate-50/70 text-xs">
                  <div className="flex items-center justify-between">
                    <span className="font-bold text-slate-900">{c.bank_id}</span>
                    <span className={`px-2 py-0.5 rounded-full text-[10px] font-bold border ${statusBadgeClass(c.status)}`}>
                      {c.status}
                    </span>
                  </div>
                  <div className="text-[11px] text-slate-500 mt-1 truncate">
                    {c.restricted ? "Restricted view (other bank)" : (c.pid ? `PID ${c.pid} · ${c.last_message || "waiting"}` : c.last_message || "Pending")}
                  </div>
                </div>
              ))}
            </div>
          )}
        </div>
      )}

      {/* Side-by-Side Comparison */}
      {compareData && compareData.length > 0 && (
        <div className="bg-white rounded-2xl border border-indigo-200 overflow-hidden shadow-xs">
          <div className="p-3 bg-indigo-50/60 border-b border-indigo-100 flex items-center justify-between">
            <h4 className="text-xs font-bold uppercase text-indigo-800">Experiment Comparison</h4>
            <button type="button" onClick={() => setCompareData(null)} className="text-xs font-bold text-indigo-600">Close</button>
          </div>
          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs text-slate-600">
              <thead className="bg-slate-50 border-b border-slate-200 text-slate-700 font-semibold uppercase">
                <tr>
                  <th className="px-3 py-2">Experiment</th>
                  <th className="px-3 py-2">Protocol</th>
                  <th className="px-3 py-2">Model</th>
                  <th className="px-3 py-2 text-right">Rounds</th>
                  <th className="px-3 py-2 text-right">Comm (MB)</th>
                  <th className="px-3 py-2 text-right">Duration</th>
                  <th className="px-3 py-2 text-right">Final MAE</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {compareData.map((row) => (
                  <tr key={row.id}>
                    <td className="px-3 py-2 font-bold text-slate-900">{row.name}</td>
                    <td className="px-3 py-2">{row.aggregation_mode}</td>
                    <td className="px-3 py-2 uppercase">{row.model_type}</td>
                    <td className="px-3 py-2 text-right font-mono">{row.current_round}/{row.num_rounds}</td>
                    <td className="px-3 py-2 text-right font-mono">{row.total_communication_mb ?? "—"}</td>
                    <td className="px-3 py-2 text-right font-mono">{row.total_duration_seconds ? `${row.total_duration_seconds}s` : "—"}</td>
                    <td className="px-3 py-2 text-right font-mono">{row.final_metrics?.test_mae ?? "—"}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      )}

      {/* Create Experiment Modal */}
      <Modal isOpen={showCreate} onClose={() => setShowCreate(false)} title="Create Federated Learning Experiment">
        <form onSubmit={handleCreate} className="space-y-3 text-xs">
          <div>
            <label className="block font-bold text-slate-700 mb-1">Experiment Name</label>
            <input
              required
              value={form.name}
              onChange={(e) => setForm({ ...form, name: e.target.value })}
              placeholder="e.g. secagg-lstm-3bank-r4"
              className="w-full px-3 py-2 rounded-lg border border-slate-300"
            />
          </div>
          <div>
            <label className="block font-bold text-slate-700 mb-1">Description</label>
            <input
              value={form.description}
              onChange={(e) => setForm({ ...form, description: e.target.value })}
              placeholder="Optional experiment notes"
              className="w-full px-3 py-2 rounded-lg border border-slate-300"
            />
          </div>
          <div className="grid grid-cols-2 gap-3">
            <div>
              <label className="block font-bold text-slate-700 mb-1">Forecasting Model</label>
              <select
                value={form.model_type}
                onChange={(e) => setForm({ ...form, model_type: e.target.value })}
                className="w-full px-3 py-2 rounded-lg border border-slate-300"
              >
                <option value="lstm">DemandLSTM (2-layer)</option>
                <option value="gru">DemandGRU (2-layer)</option>
              </select>
            </div>
            <div>
              <label className="block font-bold text-slate-700 mb-1">Aggregation Protocol</label>
              <select
                value={form.aggregation_mode}
                onChange={(e) => setForm({ ...form, aggregation_mode: e.target.value })}
                className="w-full px-3 py-2 rounded-lg border border-slate-300"
              >
                <option value="BONAWITZ_SECAGG">Bonawitz Secure Aggregation</option>
                <option value="WEIGHTED_FEDAVG">Weighted FedAvg (Plaintext)</option>
              </select>
            </div>
            <div>
              <label className="block font-bold text-slate-700 mb-1">Federated Rounds</label>
              <input type="number" min={1} max={50} value={form.num_rounds} onChange={(e) => setForm({ ...form, num_rounds: e.target.value })} className="w-full px-3 py-2 rounded-lg border border-slate-300" />
            </div>
            <div>
              <label className="block font-bold text-slate-700 mb-1">Local Epochs / Round</label>
              <input type="number" min={1} max={10} value={form.local_epochs} onChange={(e) => setForm({ ...form, local_epochs: e.target.value })} className="w-full px-3 py-2 rounded-lg border border-slate-300" />
            </div>
            <div>
              <label className="block font-bold text-slate-700 mb-1">Min Participating Clients</label>
              <input type="number" min={2} max={3} value={form.min_clients} onChange={(e) => setForm({ ...form, min_clients: e.target.value })} className="w-full px-3 py-2 rounded-lg border border-slate-300" />
            </div>
            <div>
              <label className="block font-bold text-slate-700 mb-1">SecAgg Quorum (t)</label>
              <input type="number" min={2} max={3} value={form.secagg_threshold} onChange={(e) => setForm({ ...form, secagg_threshold: e.target.value })} className="w-full px-3 py-2 rounded-lg border border-slate-300" />
            </div>
            <div>
              <label className="block font-bold text-slate-700 mb-1">FedProx μ (0 = FedAvg)</label>
              <input type="number" step="0.005" min={0} max={1} value={form.proximal_mu} onChange={(e) => setForm({ ...form, proximal_mu: e.target.value })} className="w-full px-3 py-2 rounded-lg border border-slate-300" />
            </div>
            <div>
              <label className="block font-bold text-slate-700 mb-1">Rare Rh− Loss Weight</label>
              <input type="number" step="0.5" min={1} max={10} value={form.rare_group_weight} onChange={(e) => setForm({ ...form, rare_group_weight: e.target.value })} className="w-full px-3 py-2 rounded-lg border border-slate-300" />
            </div>
          </div>
          <div>
            <label className="block font-bold text-slate-700 mb-1">Participating Blood Banks</label>
            <div className="space-y-1.5">
              {SUPPORTED_BANKS.map((b) => (
                <label key={b.id} className="flex items-center gap-2 text-slate-700">
                  <input
                    type="checkbox"
                    checked={form.selected_banks.includes(b.id)}
                    onChange={() => toggleBank(b.id)}
                  />
                  <span>{b.label}</span>
                </label>
              ))}
            </div>
          </div>
          {checkpointOptions.length > 0 && (
            <div>
              <label className="block font-bold text-slate-700 mb-1">Resume from Checkpoint (Optional)</label>
              <select
                value={form.resume_from_checkpoint}
                onChange={(e) => setForm({ ...form, resume_from_checkpoint: e.target.value })}
                className="w-full px-3 py-2 rounded-lg border border-slate-300"
              >
                <option value="">Start from fresh initialized weights</option>
                {checkpointOptions.map((c) => (
                  <option key={c.path} value={c.path}>{c.label}</option>
                ))}
              </select>
            </div>
          )}
          <div className="flex justify-end gap-2 pt-2">
            <button type="button" onClick={() => setShowCreate(false)} className="px-3 py-2 rounded-lg border border-slate-200 font-bold text-slate-600">
              Cancel
            </button>
            <button type="submit" className="px-4 py-2 rounded-lg bg-indigo-600 text-white font-bold hover:bg-indigo-700">
              Save Experiment
            </button>
          </div>
        </form>
      </Modal>

      {/* Log Viewer Modal */}
      <Modal
        isOpen={logModal.open}
        onClose={() => setLogModal((prev) => ({ ...prev, open: false }))}
        title={`Logs — ${logModal.expName} (${logModal.target})`}
      >
        <div className="space-y-2">
          <div className="flex flex-wrap gap-1.5">
            {isSystemAdmin && (
              <button
                type="button"
                onClick={() => openLogs({ id: logModal.expId, name: logModal.expName }, "server")}
                className={`px-2.5 py-1 rounded-lg text-[11px] font-bold border ${logModal.target === "server" ? "bg-indigo-600 text-white border-indigo-600" : "bg-white text-slate-700 border-slate-200"}`}
              >
                Server
              </button>
            )}
            {SUPPORTED_BANKS.map((b) => (
              <button
                key={b.id}
                type="button"
                onClick={() => openLogs({ id: logModal.expId, name: logModal.expName }, b.id)}
                className={`px-2.5 py-1 rounded-lg text-[11px] font-bold border ${logModal.target === b.id ? "bg-indigo-600 text-white border-indigo-600" : "bg-white text-slate-700 border-slate-200"}`}
              >
                {b.id}
              </button>
            ))}
          </div>
          <pre className="p-3 rounded-xl bg-slate-950 text-slate-100 text-[11px] font-mono max-h-80 overflow-auto whitespace-pre-wrap">
            {logModal.loading ? "Loading logs..." : (logModal.lines.length ? logModal.lines.join("\n") : "No log output yet.")}
          </pre>
        </div>
      </Modal>

      <ConfirmDialog
        isOpen={Boolean(confirmState)}
        onClose={() => setConfirmState(null)}
        onConfirm={async () => {
          if (!confirmState) return;
          const { exp, action } = confirmState;
          setConfirmState(null);
          await executeAction(exp, action);
        }}
        title={confirmState?.action === "delete" ? "Delete Experiment Configuration" : "Stop Running Experiment"}
        description={
          confirmState?.action === "delete"
            ? `Are you sure you want to delete '${confirmState?.exp?.name}'? This action cannot be undone.`
            : `Gracefully stop running experiment '${confirmState?.exp?.name}'?`
        }
        confirmLabel={confirmState?.action === "delete" ? "Delete Experiment" : "Stop Experiment"}
        destructive={confirmState?.action === "delete"}
        loading={Boolean(confirmState && busyId === confirmState.exp?.id)}
      />
    </div>
  );
};
