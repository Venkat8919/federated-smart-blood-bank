import React, { useState, useEffect, useCallback } from "react";
import {
  Cpu,
  CheckCircle2,
  RefreshCw,
  Server,
  Lock,
  ShieldCheck
} from "lucide-react";
import { getFederatedRounds } from "../api/ai";
import { LoadingSpinner } from "../components/common/LoadingSpinner";
import { ErrorAlert } from "../components/common/ErrorAlert";
import { EmptyState } from "../components/common/EmptyState";
import {
  LineChart,
  Line,
  XAxis,
  YAxis,
  CartesianGrid,
  Tooltip,
  Legend,
  ResponsiveContainer
} from "recharts";

export const FederatedLearningPage = () => {
  const [data, setData] = useState(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState(null);

  const fetchData = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const res = await getFederatedRounds();
      setData(res);
    } catch (err) {
      setData(null);
      setError(err.message || "Failed to load federated learning status.");
    } finally {
      setLoading(false);
    }
  }, []);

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
    clients = [],
    round_history = []
  } = data || {};

  const statusLabel = server_status || "UNAVAILABLE";
  const isConvergedOrOnline =
    statusLabel.includes("ONLINE") || statusLabel.includes("CONVERGED");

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
            Training round history and participating client node metrics from the federated simulation artifact.
          </p>
        </div>

        <div className="flex items-center gap-2">
          <button
            onClick={fetchData}
            disabled={loading}
            className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-xl text-xs font-bold bg-white border border-slate-200 text-slate-700 hover:bg-slate-50 transition disabled:opacity-50"
          >
            <RefreshCw className={`w-3.5 h-3.5 ${loading ? "animate-spin" : ""}`} />
            Refresh
          </button>
          <span
            className={`inline-flex items-center gap-1.5 px-3 py-1.5 rounded-full text-xs font-bold border ${
              isConvergedOrOnline
                ? "bg-emerald-50 text-emerald-700 border-emerald-200"
                : "bg-slate-100 text-slate-600 border-slate-200"
            }`}
          >
            <span
              className={`w-2 h-2 rounded-full ${
                isConvergedOrOnline ? "bg-emerald-500" : "bg-slate-400"
              }`}
            />
            {statusLabel.replace(/_/g, " ")}
          </span>
        </div>
      </div>

      <ErrorAlert message={error} onDismiss={() => setError(null)} />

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
              Global model loss vs all 3 participating blood bank client nodes per Flower round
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

      {/* Decentralized Participating Nodes Table */}
      <div className="bg-white rounded-2xl border border-slate-200 overflow-hidden shadow-xs">
        <div className="p-4 border-b border-slate-100 flex items-center justify-between flex-wrap gap-2">
          <h3 className="text-sm font-bold text-slate-800">
            Connected Decentralized FL Client Nodes
          </h3>
          <span className="text-xs text-slate-500">
            All reported nodes participate in synchronous round aggregation.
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
                      <span className="inline-flex items-center gap-1.5 px-2.5 py-1 rounded-full text-xs font-semibold bg-emerald-50 text-emerald-700 border border-emerald-200">
                        <CheckCircle2 className="w-3.5 h-3.5" />
                        {node.status || "Unknown"}
                      </span>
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
    </div>
  );
};
