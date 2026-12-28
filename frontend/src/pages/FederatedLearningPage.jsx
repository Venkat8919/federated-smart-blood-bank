import React, { useState, useEffect, useCallback } from "react";
import {
  Cpu,
  CheckCircle2,
  AlertTriangle,
  RefreshCw,
  Server,
  Lock,
  ShieldCheck,
  Clock,
  GitBranch,
  BarChart3,
  RotateCcw
} from "lucide-react";
import {
  getFederatedRounds,
  getFederatedLifecycle,
  getFederatedEvaluation,
  rollbackFederatedModel
} from "../api/ai";
import { useAuth } from "../context/AuthContext";
import { ExperimentManagementPanel } from "../components/federated/ExperimentManagementPanel";
import { AdvancedFLPanel } from "../components/federated/AdvancedFLPanel";
import { BankNetworkPanel } from "../components/federated/BankNetworkPanel";
import { LoadingSpinner } from "../components/common/LoadingSpinner";
import { ErrorAlert } from "../components/common/ErrorAlert";
import { EmptyState } from "../components/common/EmptyState";
import { CopyButton } from "../components/common/CopyButton";
import {
  LineChart,
  Line,
  BarChart,
  Bar,
  XAxis,
  YAxis,
  CartesianGrid,
  Tooltip,
  Legend,
  ResponsiveContainer
} from "recharts";

const getServerStatusMeta = (statusRaw) => {
  const code = String(statusRaw || "UNAVAILABLE").toUpperCase();
  if (code === "EXPERIMENT_COMPLETED" || code.includes("ONLINE") || code.includes("CONVERGED")) {
    return {
      label: code === "EXPERIMENT_COMPLETED" ? "Experiment Completed" : code.replace(/_/g, " "),
      badgeClass: "bg-emerald-50 text-emerald-700 border-emerald-200",
      dotClass: "bg-emerald-500",
    };
  }
  if (code === "EXPERIMENT_RUNNING" || code.includes("IN_PROGRESS")) {
    return {
      label: code.replace(/_/g, " "),
      badgeClass: "bg-sky-50 text-sky-700 border-sky-200",
      dotClass: "bg-sky-500",
    };
  }
  if (code === "OFFLINE_ARTIFACT_LOADED") {
    return {
      label: "Offline Artifact Loaded",
      badgeClass: "bg-amber-50 text-amber-800 border-amber-200",
      dotClass: "bg-amber-500",
    };
  }
  if (code === "PARTIAL_OR_DEGRADED" || code.includes("PARTIAL") || code.includes("DEGRADED")) {
    return {
      label: "Partial / Degraded",
      badgeClass: "bg-amber-50 text-amber-800 border-amber-200",
      dotClass: "bg-amber-500",
    };
  }
  if (code.includes("FAILED") || code.includes("ERROR")) {
    return {
      label: code.replace(/_/g, " "),
      badgeClass: "bg-rose-50 text-rose-700 border-rose-200",
      dotClass: "bg-rose-500",
    };
  }
  return {
    label: code === "NO_RUN_RECORDED" ? "No Run Recorded" : code.replace(/_/g, " "),
    badgeClass: "bg-slate-100 text-slate-600 border-slate-200",
    dotClass: "bg-slate-400",
  };
};

const getClientNodeBadgeMeta = (node) => {
  const statusText = String(node?.status || "Unknown");
  const lower = statusText.toLowerCase();
  if (node?.participated === false || lower.includes("drop") || lower.includes("offline") || lower.includes("fail")) {
    return {
      label: statusText,
      badgeClass: "bg-amber-50 text-amber-800 border-amber-200",
      icon: "warning",
    };
  }
  if (lower.includes("sync") || lower.includes("active") || lower.includes("complete")) {
    return {
      label: statusText,
      badgeClass: "bg-emerald-50 text-emerald-700 border-emerald-200",
      icon: "success",
    };
  }
  return {
    label: statusText,
    badgeClass: "bg-slate-100 text-slate-600 border-slate-200",
    icon: "unknown",
  };
};

export const FederatedLearningPage = () => {
  const { isSystemAdmin } = useAuth();
  const [data, setData] = useState(null);
  const [lifecycle, setLifecycle] = useState(null);
  const [evaluation, setEvaluation] = useState(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState(null);
  const [actionNotice, setActionNotice] = useState(null);
  const [rollingBack, setRollingBack] = useState(null);

  const fetchData = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const [res, lcRes, evRes] = await Promise.all([
        getFederatedRounds(),
        typeof getFederatedLifecycle === "function" ? getFederatedLifecycle().catch(() => null) : Promise.resolve(null),
        typeof getFederatedEvaluation === "function" ? getFederatedEvaluation().catch(() => null) : Promise.resolve(null),
      ]);
      setData(res);
      setLifecycle(lcRes);
      setEvaluation(evRes);
    } catch (err) {
      setData(null);
      setError(err.message || "Failed to load federated learning status.");
    } finally {
      setLoading(false);
    }
  }, []);

  const handleRollback = async (targetName) => {
    if (!targetName) return;
    const confirmed = window.confirm(
      `Roll back active global FedAvg model to verified checkpoint '${targetName}'?`
    );
    if (!confirmed) return;
    setRollingBack(targetName);
    setError(null);
    setActionNotice(null);
    try {
      const res = await rollbackFederatedModel(targetName);
      setActionNotice(
        `Rolled back active global model to ${targetName} (SHA-256: ${String(res?.active_checkpoint_sha256 || "").slice(0, 12)}...).`
      );
      await fetchData();
    } catch (err) {
      setError(err.message || "Rollback failed.");
    } finally {
      setRollingBack(null);
    }
  };

  useEffect(() => {
    fetchData();
  }, [fetchData]);

  if (loading && !data) {
    return <LoadingSpinner fullHeight message="Loading federated Flower training status..." />;
  }

  const {
    current_round,
    max_rounds,
    aggregation_strategy,
    server_status,
    convergence_rate,
    total_communication_mb,
    privacy_guarantees,
    secure_aggregation,
    source,
    experiment_name,
    dropout_events = [],
    clients = [],
    round_history = []
  } = data || {};

  const serverStatusMeta = getServerStatusMeta(server_status);
  const secAggStatus = String(secure_aggregation?.status || "DISABLED").toUpperCase();
  const secAggRounds = secure_aggregation?.rounds || [];
  const secAggBadgeClass =
    secAggStatus === "ACTIVE"
      ? "bg-emerald-50 text-emerald-700 border-emerald-200"
      : secAggStatus === "DEGRADED"
      ? "bg-amber-50 text-amber-800 border-amber-200"
      : secAggStatus === "FAILED"
      ? "bg-rose-50 text-rose-700 border-rose-200"
      : "bg-slate-100 text-slate-600 border-slate-200";

  return (
    <div className="space-y-6">
      {/* Header */}
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4">
        <div>
          <div className="flex items-center gap-2 mb-1">
            <span className="p-1 rounded-md bg-indigo-100 text-indigo-700">
              <Cpu className="w-4 h-4" />
            </span>
            <span className="text-xs font-bold text-indigo-700 uppercase tracking-wider">
              Decentralized Edge Privacy
            </span>
          </div>
          <h1 className="text-2xl font-black tracking-tight text-slate-900">
            Federated Learning Grid (Flower / FedAvg)
          </h1>
          <p className="text-sm text-slate-500 mt-0.5">
            Training round history and participating client node metrics from the latest recorded federated learning run.
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <span
            className={`inline-flex items-center gap-1.5 px-2.5 py-1.5 rounded-full text-[11px] font-bold border ${
              isSystemAdmin
                ? "bg-purple-50 text-purple-700 border-purple-200"
                : "bg-slate-100 text-slate-700 border-slate-200"
            }`}
          >
            <ShieldCheck className="w-3.5 h-3.5" />
            {isSystemAdmin ? "Full Admin Control" : "View-Only Monitoring"}
          </span>
          <button
            onClick={fetchData}
            disabled={loading}
            className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-xl text-xs font-bold bg-white border border-slate-200 text-slate-700 hover:bg-slate-50 transition disabled:opacity-50 cursor-pointer"
          >
            <RefreshCw className={`w-3.5 h-3.5 ${loading ? "animate-spin" : ""}`} />
            Refresh
          </button>
          <span
            className={`inline-flex items-center gap-1.5 px-3 py-1.5 rounded-full text-xs font-bold border ${serverStatusMeta.badgeClass}`}
          >
            <span className={`w-2 h-2 rounded-full ${serverStatusMeta.dotClass}`} />
            {serverStatusMeta.label}
          </span>
        </div>
      </div>

      {/* Explicit Data Source Indicator: Live Run vs Simulation Artifact */}
      {source && (
        <div
          className={`flex flex-col sm:flex-row sm:items-center justify-between gap-2 px-4 py-2.5 rounded-xl border text-xs ${
            String(source).includes("SIMULATION") || String(server_status).includes("OFFLINE")
              ? "bg-amber-50 border-amber-200 text-amber-900"
              : "bg-emerald-50 border-emerald-200 text-emerald-900"
          }`}
        >
          <div className="flex items-center gap-2 font-semibold">
            {String(source).includes("SIMULATION") || String(server_status).includes("OFFLINE") ? (
              <Clock className="w-4 h-4 text-amber-600 shrink-0" />
            ) : (
              <CheckCircle2 className="w-4 h-4 text-emerald-600 shrink-0" />
            )}
            <span>
              {String(source).includes("SIMULATION") || String(server_status).includes("OFFLINE")
                ? "Displaying previously recorded simulation artifact metrics (not a live Flower training session)."
                : `Displaying live database-backed Flower training run${experiment_name ? `: ${experiment_name}` : ""}.`}
            </span>
          </div>
          {!isSystemAdmin && (
            <span className="text-[11px] font-medium text-slate-600 shrink-0">
              Starting runs, rollbacks, and identity changes require System Admin.
            </span>
          )}
        </div>
      )}

      <ErrorAlert message={error} onDismiss={() => setError(null)} />
      {actionNotice && (
        <div className="p-3 rounded-xl bg-emerald-50 border border-emerald-200 text-xs font-semibold text-emerald-800">
          {actionNotice}
        </div>
      )}

      {/* Phase 8: Experiment Management, Live Orchestration & Controls */}
      <ExperimentManagementPanel
        isSystemAdmin={isSystemAdmin}
        checkpointOptions={(lifecycle?.registry_versions || [])
          .filter((v) => v.version_path || v.path)
          .slice(0, 10)
          .map((v) => {
            const p = String(v.version_path || v.path);
            return { path: p, label: `${p.split(/[\\/]/).pop()} (r${v.round ?? "?"})` };
          })}
        onRunUpdated={fetchData}
      />

      {/* Phase 9: Non-IID Data Heterogeneity, Personalized Models & Rare-Group Confidence */}
      <AdvancedFLPanel isSystemAdmin={isSystemAdmin} />

      {/* Phase 10: Federated Bank Network & Ed25519 Identity Management */}
      <BankNetworkPanel isSystemAdmin={isSystemAdmin} />

      {/* KPI Cards */}
      <div className="grid grid-cols-1 md:grid-cols-4 gap-4">
        <div className="bg-white p-5 rounded-2xl border border-slate-200 shadow-xs">
          <span className="text-xs font-bold uppercase tracking-wider text-slate-500">
            Current FL Round
          </span>
          <div className="mt-2 text-2xl font-black text-slate-900">
            {current_round ?? "N/A"}{" "}
            {max_rounds !== undefined && max_rounds !== null && (
              <span className="text-sm font-normal text-slate-400">/ {max_rounds}</span>
            )}
          </div>
          <p className="mt-1 text-xs text-slate-500">
            Communication payload:{" "}
            <strong className="text-slate-700">
              {total_communication_mb !== undefined && total_communication_mb !== null
                ? `${Number(total_communication_mb).toFixed(2)} MB`
                : "N/A"}
            </strong>
          </p>
        </div>

        <div className="bg-white p-5 rounded-2xl border border-slate-200 shadow-xs">
          <span className="text-xs font-bold uppercase tracking-wider text-slate-500">
            Aggregation Strategy
          </span>
          <div className="mt-2 text-lg font-bold text-slate-900 truncate" title={aggregation_strategy}>
            {aggregation_strategy || "N/A"}
          </div>
          <p className="mt-1 text-xs text-slate-500">
            Reported by federated status API
          </p>
        </div>

        <div className="bg-white p-5 rounded-2xl border border-slate-200 shadow-xs">
          <span className="text-xs font-bold uppercase tracking-wider text-slate-500">
            Model Convergence
          </span>
          <div className="mt-2 text-2xl font-black text-emerald-600">
            {convergence_rate || "N/A"}
          </div>
          <p className="mt-1 text-xs text-slate-500">
            Across {clients.length} reported client node{clients.length === 1 ? "" : "s"}
          </p>
        </div>

        <div className="bg-white p-5 rounded-2xl border border-slate-200 shadow-xs">
          <span className="text-xs font-bold uppercase tracking-wider text-slate-500">
            Data Privacy Shield
          </span>
          <div className="mt-2 text-sm font-bold text-indigo-600 flex items-center gap-1.5">
            <Lock className="w-4 h-4 shrink-0" />
            <span>
              {privacy_guarantees?.raw_records_shared_zero
                ? "Zero Raw Sharing"
                : "Unverified"}
            </span>
          </div>
          <p className="mt-1 text-xs text-slate-500 flex items-center gap-1">
            <ShieldCheck className="w-3.5 h-3.5 text-emerald-600 shrink-0" />
            SHA-256:{" "}
            <strong>
              {privacy_guarantees?.sha256_verified === true ? "Yes" : "N/A"}
            </strong>
            {" · "}SecAgg:{" "}
            <strong>{privacy_guarantees?.secure_aggregation ? "Active" : "Off"}</strong>
            {" · "}DP-SGD:{" "}
            <strong>{privacy_guarantees?.formal_dp_sgd ? "Yes" : "No"}</strong>
            {" · "}mTLS:{" "}
            <strong>{privacy_guarantees?.grpc_mtls ? "Yes" : "No"}</strong>
          </p>
        </div>
      </div>

      {/* Round History Loss Chart */}
      <div className="bg-white p-6 rounded-2xl border border-slate-200 shadow-xs">
        <div className="flex items-center justify-between mb-4 flex-wrap gap-2">
          <div>
            <h3 className="text-base font-bold text-slate-900">
              Convergence Loss Across Communication Rounds
            </h3>
            <p className="text-xs text-slate-500">
              Global model loss vs {clients.length} reported blood bank client node{clients.length === 1 ? "" : "s"} per Flower round
              {experiment_name ? ` — ${experiment_name}` : ""}
              {source
                ? ` (Source: ${
                    source === "POSTGRESQL"
                      ? "PostgreSQL"
                      : source === "FLOWER_GRPC_HISTORY_JSON"
                      ? "Flower gRPC History JSON"
                      : source === "SIMULATION_ARTIFACT_JSON"
                      ? "Simulation Artifact JSON"
                      : source
                  })`
                : ""}
            </p>
          </div>
          <span className="text-xs font-semibold px-2.5 py-1 rounded-full bg-slate-100 text-slate-700">
            Huber / Train Loss
          </span>
        </div>

        {round_history.length > 0 ? (
          <div className="h-64">
            <ResponsiveContainer width="100%" height="100%">
              <LineChart data={round_history} margin={{ top: 10, right: 10, left: -20, bottom: 0 }}>
                <CartesianGrid strokeDasharray="3 3" stroke="#f1f5f9" />
                <XAxis dataKey="round" tick={{ fontSize: 11, fill: "#64748b" }} />
                <YAxis tick={{ fontSize: 11, fill: "#64748b" }} />
                <Tooltip
                  contentStyle={{
                    backgroundColor: "#0f172a",
                    borderRadius: "8px",
                    color: "#fff",
                    border: "none",
                    fontSize: "12px"
                  }}
                />
                <Legend wrapperStyle={{ fontSize: "12px", paddingTop: "8px" }} />
                <Line
                  type="monotone"
                  dataKey="global_loss"
                  name="Global FedAvg Model Loss"
                  stroke="#e11d48"
                  strokeWidth={3}
                  dot={{ r: 4 }}
                />
                <Line
                  type="monotone"
                  dataKey="local_loss_blr"
                  name="Metro Central (BB-METRO-01)"
                  stroke="#3b82f6"
                  strokeWidth={2}
                  strokeDasharray="4 4"
                />
                <Line
                  type="monotone"
                  dataKey="local_loss_mys"
                  name="Heritage Regional (BB-HERITAGE-02)"
                  stroke="#10b981"
                  strokeWidth={2}
                  strokeDasharray="4 4"
                />
                <Line
                  type="monotone"
                  dataKey="local_loss_hub"
                  name="Apex Regional (BB-APEX-03)"
                  stroke="#f59e0b"
                  strokeWidth={2}
                  strokeDasharray="4 4"
                />
              </LineChart>
            </ResponsiveContainer>
          </div>
        ) : (
          <EmptyState
            title="No Federated Round History Found"
            description="No round loss records were returned by the federated learning status API."
          />
        )}
      </div>

      {/* Secure Aggregation (Bonawitz 2017) Status Panel */}
      <div className="bg-white rounded-2xl border border-slate-200 overflow-hidden shadow-xs">
        <div className="p-4 border-b border-slate-100 flex items-center justify-between flex-wrap gap-2">
          <div className="flex items-center gap-2">
            <Lock className="w-4 h-4 text-indigo-600 shrink-0" />
            <div>
              <h3 className="text-sm font-bold text-slate-800">
                Secure Aggregation Protocol (Bonawitz 2017)
              </h3>
              <p className="text-[11px] text-slate-500">
                {secure_aggregation?.enabled
                  ? `${secure_aggregation.protocol || "X25519 + AES-256-GCM + Shamir"} — Server receives only masked aggregates; individual client updates & cryptographic secrets are never exposed.`
                  : "Secure Aggregation was disabled for this recorded run. Start Flower server and all clients with --secure-agg."}
              </p>
            </div>
          </div>
          <span className={`inline-flex items-center gap-1.5 px-2.5 py-1 rounded-full text-xs font-bold border ${secAggBadgeClass}`}>
            {secAggStatus}
          </span>
        </div>

        <div className="p-4 grid grid-cols-2 md:grid-cols-4 gap-3 bg-slate-50/60 border-b border-slate-100 text-xs">
          <div>
            <span className="text-slate-500 font-semibold uppercase text-[10px]">Quorum Threshold</span>
            <div className="mt-0.5 text-lg font-black text-slate-900">
              {secure_aggregation?.quorum_threshold ?? "N/A"}
            </div>
          </div>
          <div>
            <span className="text-slate-500 font-semibold uppercase text-[10px]">Participating Banks</span>
            <div className="mt-0.5 text-lg font-black text-indigo-600">
              {clients.filter((c) => c.participated !== false).length} / {clients.length}
            </div>
          </div>
          <div>
            <span className="text-slate-500 font-semibold uppercase text-[10px]">Successful Rounds</span>
            <div className="mt-0.5 text-lg font-black text-emerald-600">
              {secure_aggregation?.successful_rounds ?? 0}
            </div>
          </div>
          <div>
            <span className="text-slate-500 font-semibold uppercase text-[10px]">Failed Rounds</span>
            <div className="mt-0.5 text-lg font-black text-rose-600">
              {secure_aggregation?.failed_rounds ?? 0}
            </div>
          </div>
        </div>

        {secAggRounds.length > 0 && (
          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs text-slate-600">
              <thead className="bg-slate-50 border-b border-slate-200 text-slate-700 font-semibold uppercase">
                <tr>
                  <th className="px-4 py-2.5">Round</th>
                  <th className="px-3 py-2.5">Status</th>
                  <th className="px-3 py-2.5">Quorum (t)</th>
                  <th className="px-3 py-2.5">U1 / U2 / U3 / U4</th>
                  <th className="px-3 py-2.5">Dropped</th>
                  <th className="px-3 py-2.5 text-right">Rejected / Failures</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {secAggRounds.map((sr, idx) => (
                  <tr key={sr.round_id ?? idx} className="hover:bg-slate-50/70">
                    <td className="px-4 py-2.5 font-bold text-slate-900">Round {sr.round_id}</td>
                    <td className="px-3 py-2.5">
                      <span
                        className={`inline-flex px-2 py-0.5 rounded-full text-[10px] font-bold border ${
                          sr.status === "AGGREGATED"
                            ? "bg-emerald-50 text-emerald-700 border-emerald-200"
                            : "bg-rose-50 text-rose-700 border-rose-200"
                        }`}
                      >
                        {sr.status}
                      </span>
                    </td>
                    <td className="px-3 py-2.5 font-mono">{sr.threshold}</td>
                    <td className="px-3 py-2.5 font-mono">
                      {sr.u1_advertised} / {sr.u2_shared} / {sr.u3_masked} / {sr.u4_unmasked}
                    </td>
                    <td className="px-3 py-2.5">
                      {sr.dropped_clients?.length > 0 ? sr.dropped_clients.join(", ") : "None"}
                    </td>
                    <td className="px-3 py-2.5 text-right font-mono">
                      {sr.rejected_updates ?? 0} / {sr.fit_failures ?? 0}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>

      {/* Decentralized Participating Nodes Table */}
      <div className="bg-white rounded-2xl border border-slate-200 overflow-hidden shadow-xs">
        <div className="p-4 border-b border-slate-100 flex items-center justify-between flex-wrap gap-2">
          <h3 className="text-sm font-bold text-slate-800">
            Connected Decentralized FL Client Nodes
          </h3>
          <span className="text-xs text-slate-500">
            {dropout_events.length > 0
              ? `${dropout_events.length} client dropout event${dropout_events.length === 1 ? "" : "s"} recorded during training.`
              : "All reported nodes participate in synchronous round aggregation."}
          </span>
        </div>

        {clients.length > 0 ? (
          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs text-slate-600">
              <thead className="bg-slate-50 border-b border-slate-200 text-slate-700 font-semibold uppercase">
                <tr>
                  <th className="px-5 py-3.5">Node Center</th>
                  <th className="px-4 py-3.5">Local Private Samples</th>
                  <th className="px-4 py-3.5">Aggregation Weight</th>
                  <th className="px-4 py-3.5">Latest Round Loss</th>
                  <th className="px-4 py-3.5 text-right">Synchronization Status</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {clients.map((node) => (
                  <tr key={node.id} className="hover:bg-slate-50/80 transition">
                    <td className="px-5 py-4 font-bold text-slate-900 flex items-center gap-2">
                      <Server className="w-4 h-4 text-slate-400 shrink-0" />
                      <span>{node.name}</span>
                    </td>
                    <td className="px-4 py-4 font-semibold text-slate-800">
                      {node.samples !== undefined && node.samples !== null
                        ? `${Number(node.samples).toLocaleString()} Records`
                        : "N/A"}
                    </td>
                    <td className="px-4 py-4 font-mono font-bold text-indigo-600">
                      {node.weight !== undefined && node.weight !== null
                        ? `${(Number(node.weight) * 100).toFixed(1)}% Weight`
                        : "N/A"}
                    </td>
                    <td className="px-4 py-4 font-mono font-bold text-slate-700">
                      {node.round_loss ?? "N/A"}
                    </td>
                    <td className="px-4 py-4 text-right">
                      {(() => {
                        const nodeMeta = getClientNodeBadgeMeta(node);
                        return (
                          <span
                            className={`inline-flex items-center gap-1.5 px-2.5 py-1 rounded-full text-xs font-semibold border ${nodeMeta.badgeClass}`}
                          >
                            {nodeMeta.icon === "success" ? (
                              <CheckCircle2 className="w-3.5 h-3.5" />
                            ) : nodeMeta.icon === "warning" ? (
                              <AlertTriangle className="w-3.5 h-3.5" />
                            ) : (
                              <Clock className="w-3.5 h-3.5" />
                            )}
                            {nodeMeta.label}
                          </span>
                        );
                      })()}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        ) : (
          <EmptyState
            title="No Client Nodes Reported"
            description="No participating federated learning client metrics are currently loaded."
          />
        )}
      </div>

      {/* Model Performance, Local vs Global & Per-Blood-Group Evaluation */}
      {evaluation && (
        <div className="bg-white rounded-2xl border border-slate-200 overflow-hidden shadow-xs">
          <div className="p-4 border-b border-slate-100 flex items-center justify-between flex-wrap gap-2">
            <div className="flex items-center gap-2">
              <BarChart3 className="w-4 h-4 text-rose-600 shrink-0" />
              <div>
                <h3 className="text-sm font-bold text-slate-800">
                  Global vs. Local &amp; Centralized Model Evaluation (7-Day Holdout)
                </h3>
                <p className="text-[11px] text-slate-500 flex items-center gap-1 flex-wrap">
                  <span>
                    Dataset: {evaluation.dataset_label || "SYNTHETIC_BENCHMARK"}
                    {evaluation.model_version_tag ? ` · Active benchmark tag: ${evaluation.model_version_tag}` : ""}
                  </span>
                  {lifecycle?.active_checkpoint_sha256 && (
                    <span className="inline-flex items-center gap-0.5 font-mono text-[10px] text-slate-500">
                      · SHA: {String(lifecycle.active_checkpoint_sha256).slice(0, 12)}…
                      <CopyButton value={lifecycle.active_checkpoint_sha256} label="Copy active model SHA-256" />
                    </span>
                  )}
                </p>
              </div>
            </div>
          </div>

          {evaluation.local_vs_global?.length > 0 && (
            <div className="p-4 border-b border-slate-100">
              <div className="h-56">
                <ResponsiveContainer width="100%" height="100%">
                  <BarChart data={evaluation.local_vs_global} margin={{ top: 8, right: 12, left: -16, bottom: 8 }}>
                    <CartesianGrid strokeDasharray="3 3" stroke="#f1f5f9" />
                    <XAxis dataKey="label" tick={{ fontSize: 10, fill: "#475569" }} />
                    <YAxis tick={{ fontSize: 11, fill: "#64748b" }} />
                    <Tooltip />
                    <Bar dataKey="mae" name="MAE (units/day)" fill="#e11d48" radius={[6, 6, 0, 0]} />
                  </BarChart>
                </ResponsiveContainer>
              </div>
              {evaluation.local_vs_global_note && (
                <p className="mt-2 text-[11px] text-slate-500">{evaluation.local_vs_global_note}</p>
              )}
            </div>
          )}

          {evaluation.model_comparison_7d?.length > 0 && (
            <div className="overflow-x-auto border-b border-slate-100">
              <table className="w-full text-left text-xs text-slate-600">
                <thead className="bg-slate-50 border-b border-slate-200 text-slate-700 font-semibold uppercase">
                  <tr>
                    <th className="px-4 py-2.5">Model</th>
                    <th className="px-3 py-2.5 text-right">MAE</th>
                    <th className="px-3 py-2.5 text-right">RMSE</th>
                    <th className="px-3 py-2.5 text-right">WAPE</th>
                    <th className="px-3 py-2.5 text-right">R²</th>
                    <th className="px-4 py-2.5">SHA-256</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100">
                  {evaluation.model_comparison_7d.map((m) => (
                    <tr key={m.model_key} className="hover:bg-slate-50/70">
                      <td className="px-4 py-2 font-bold text-slate-900 uppercase">{m.model_key}</td>
                      <td className="px-3 py-2 text-right font-mono">{m.mae ?? "N/A"}</td>
                      <td className="px-3 py-2 text-right font-mono">{m.rmse ?? "N/A"}</td>
                      <td className="px-3 py-2 text-right font-mono">{m.wape_percent != null ? `${m.wape_percent}%` : "N/A"}</td>
                      <td className="px-3 py-2 text-right font-mono">{m.r2_score ?? "N/A"}</td>
                      <td className="px-4 py-2 font-mono text-[11px] text-slate-500">
                        {m.artifact_sha256 ? String(m.artifact_sha256).slice(0, 12) : "—"}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}

          {evaluation.per_blood_group_fedavg?.groups?.length > 0 && (
            <div className="p-4 border-b border-slate-100">
              <h4 className="text-xs font-bold uppercase tracking-wider text-slate-600 mb-2">
                Per-Blood-Group Evaluation — Global FedAvg-LSTM
              </h4>
              <div className="overflow-x-auto">
                <table className="w-full text-left text-xs text-slate-600">
                  <thead className="bg-slate-50 border-b border-slate-200 text-slate-700 font-semibold uppercase">
                    <tr>
                      <th className="px-3 py-2">Blood Group</th>
                      <th className="px-3 py-2 text-right">Windows</th>
                      <th className="px-3 py-2 text-right">MAE</th>
                      <th className="px-3 py-2 text-right">RMSE</th>
                      <th className="px-3 py-2 text-right">WAPE</th>
                      <th className="px-3 py-2 text-right">R²</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-100">
                    {evaluation.per_blood_group_fedavg.groups.map((g) => (
                      <tr key={g.blood_group}>
                        <td className="px-3 py-2 font-bold text-slate-900">{g.display_label}</td>
                        <td className="px-3 py-2 text-right font-mono">{g.sample_count}</td>
                        <td className="px-3 py-2 text-right font-mono">{g.mae}</td>
                        <td className="px-3 py-2 text-right font-mono">{g.rmse}</td>
                        <td className="px-3 py-2 text-right font-mono">{g.wape_percent}%</td>
                        <td className="px-3 py-2 text-right font-mono">{g.r2_score ?? "N/A"}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </div>
          )}

          {evaluation.metric_explanations && (
            <div className="p-4 bg-slate-50/70 grid grid-cols-1 md:grid-cols-2 gap-2 text-[11px] text-slate-600">
              {Object.entries(evaluation.metric_explanations).map(([k, desc]) => (
                <div key={k}>
                  <strong className="uppercase text-slate-800">{k.replace("_percent", "")}:</strong> {desc}
                </div>
              ))}
            </div>
          )}
        </div>
      )}

      {/* Model Lifecycle, Checkpoint Versions & Experiment History */}
      {lifecycle && (
        <div className="bg-white rounded-2xl border border-slate-200 overflow-hidden shadow-xs">
          <div className="p-4 border-b border-slate-100 flex items-center justify-between flex-wrap gap-2">
            <div className="flex items-center gap-2">
              <GitBranch className="w-4 h-4 text-indigo-600 shrink-0" />
              <div>
                <h3 className="text-sm font-bold text-slate-800">
                  Model Checkpoint Lifecycle &amp; Persisted Experiment History
                </h3>
                <p className="text-[11px] text-slate-500 font-mono">
                  Active SHA-256: {lifecycle.active_checkpoint_sha256 ? lifecycle.active_checkpoint_sha256.slice(0, 16) : "N/A"}
                </p>
              </div>
            </div>
          </div>

          {lifecycle.registry_versions?.length > 0 && (
            <div className="overflow-x-auto border-b border-slate-100">
              <table className="w-full text-left text-xs text-slate-600">
                <thead className="bg-slate-50 border-b border-slate-200 text-slate-700 font-semibold uppercase">
                  <tr>
                    <th className="px-4 py-2.5">Checkpoint</th>
                    <th className="px-3 py-2.5">Round</th>
                    <th className="px-3 py-2.5 text-right">MAE</th>
                    <th className="px-3 py-2.5">Promoted</th>
                    <th className="px-3 py-2.5">SHA-256</th>
                    <th className="px-4 py-2.5 text-right">Action</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100">
                  {lifecycle.registry_versions.slice(0, 10).map((v, idx) => {
                    const fileName = String(v.version_path || v.path || "").split(/[\\/]/).pop();
                    const sha = String(v.sha256 || v.version_sha256 || "");
                    const isCurrent = sha && lifecycle.active_checkpoint_sha256 && sha === lifecycle.active_checkpoint_sha256;
                    return (
                      <tr key={sha || idx} className="hover:bg-slate-50/70">
                        <td className="px-4 py-2 font-mono text-[11px] text-slate-900">{fileName || "snapshot"}</td>
                        <td className="px-3 py-2 font-mono">{v.round ?? "—"}</td>
                        <td className="px-3 py-2 text-right font-mono">{v.metrics?.test_mae ?? v.metrics?.mae ?? "—"}</td>
                        <td className="px-3 py-2">
                          <span className={`inline-flex px-2 py-0.5 rounded-full text-[10px] font-bold border ${isCurrent ? "bg-emerald-50 text-emerald-700 border-emerald-200" : v.promoted ? "bg-sky-50 text-sky-700 border-sky-200" : "bg-slate-100 text-slate-600 border-slate-200"}`}>
                            {isCurrent ? "ACTIVE" : v.promoted ? "PREVIOUS" : "RETAINED"}
                          </span>
                        </td>
                        <td className="px-3 py-2 font-mono text-[11px] text-slate-500">{sha ? sha.slice(0, 12) : "—"}</td>
                        <td className="px-4 py-2 text-right">
                          {isSystemAdmin && fileName && !isCurrent ? (
                            <button
                              type="button"
                              disabled={rollingBack === fileName}
                              onClick={() => handleRollback(fileName)}
                              className="inline-flex items-center gap-1 px-2 py-1 rounded-lg border border-indigo-200 text-indigo-700 hover:bg-indigo-50 text-[11px] font-bold disabled:opacity-50"
                            >
                              <RotateCcw className="w-3 h-3" />
                              {rollingBack === fileName ? "Restoring..." : "Rollback"}
                            </button>
                          ) : (
                            <span className="text-[11px] text-slate-400">{isCurrent ? "Current" : "—"}</span>
                          )}
                        </td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>
          )}

          {lifecycle.experiments?.length > 0 ? (
            <div className="overflow-x-auto">
              <table className="w-full text-left text-xs text-slate-600">
                <thead className="bg-slate-50 border-b border-slate-200 text-slate-700 font-semibold uppercase">
                  <tr>
                    <th className="px-4 py-2.5">Experiment</th>
                    <th className="px-3 py-2.5">Status</th>
                    <th className="px-3 py-2.5">Rounds</th>
                    <th className="px-3 py-2.5 text-right">Duration</th>
                    <th className="px-3 py-2.5 text-right">Comm (MB)</th>
                    <th className="px-4 py-2.5 text-right">Final MAE</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100">
                  {lifecycle.experiments.map((ex) => (
                    <tr key={ex.id} className="hover:bg-slate-50/70">
                      <td className="px-4 py-2 font-bold text-slate-900">{ex.experiment_name}</td>
                      <td className="px-3 py-2 font-mono">{ex.status}</td>
                      <td className="px-3 py-2 font-mono">{ex.completed_rounds} / {ex.num_rounds}</td>
                      <td className="px-3 py-2 text-right font-mono">{Number(ex.total_duration_seconds || 0).toFixed(1)}s</td>
                      <td className="px-3 py-2 text-right font-mono">{Number(ex.total_communication_mb || 0).toFixed(2)}</td>
                      <td className="px-4 py-2 text-right font-mono">{ex.final_metrics?.test_mae ?? "N/A"}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          ) : (
            <div className="p-4 text-xs text-slate-500">
              No PostgreSQL experiment runs persisted yet. Run Flower server with <code className="font-mono">--persist-db</code> or run <code className="font-mono">manage.py ingest_fl_history</code>.
            </div>
          )}
        </div>
      )}
    </div>
  );
};
