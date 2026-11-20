import React, { useState, useEffect } from "react";
import {
  Cpu,
  ShieldCheck,
  Activity,
  CheckCircle2,
  RefreshCw,
  Server,
  Layers,
  Lock,
  ArrowRight
} from "lucide-react";
import { getFederatedRounds } from "../api/ai";
import { LoadingSpinner } from "../components/common/LoadingSpinner";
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

  useEffect(() => {
    const fetchData = async () => {
      setLoading(true);
      try {
        const res = await getFederatedRounds();
        setData(res);
      } catch (err) {
        console.error(err);
      } finally {
        setLoading(false);
      }
    };
    fetchData();
  }, []);

  if (loading) {
    return <LoadingSpinner fullHeight message="Synchronizing federated Flower server state..." />;
  }

  const {
    current_round,
    max_rounds,
    aggregation_strategy,
    server_status,
    convergence_rate,
    clients,
    round_history
  } = data || {};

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
            Decentralized model training across hospitals and blood banks without raw clinical data transmission.
          </p>
        </div>

        <div className="flex items-center gap-2">
          <span className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-full text-xs font-bold bg-emerald-50 text-emerald-700 border border-emerald-200">
            <span className="w-2 h-2 rounded-full bg-emerald-500 animate-pulse" />
            Flower Server Online
          </span>
        </div>
      </div>

      {/* KPI Cards */}
      <div className="grid grid-cols-1 md:grid-cols-4 gap-4">
        <div className="bg-white p-5 rounded-2xl border border-slate-200 shadow-xs">
          <span className="text-xs font-bold uppercase tracking-wider text-slate-500">
            Current FL Round
          </span>
          <div className="mt-2 text-2xl font-black text-slate-900">
            Round {current_round} <span className="text-sm font-normal text-slate-400">/ {max_rounds}</span>
          </div>
          <p className="mt-1 text-xs text-slate-500">
            Global aggregation complete
          </p>
        </div>

        <div className="bg-white p-5 rounded-2xl border border-slate-200 shadow-xs">
          <span className="text-xs font-bold uppercase tracking-wider text-slate-500">
            Aggregation Strategy
          </span>
          <div className="mt-2 text-lg font-bold text-slate-900 truncate">
            FedAvg (Volume-Weighted)
          </div>
          <p className="mt-1 text-xs text-slate-500">
            Flower FedAvg with local SGD
          </p>
        </div>

        <div className="bg-white p-5 rounded-2xl border border-slate-200 shadow-xs">
          <span className="text-xs font-bold uppercase tracking-wider text-slate-500">
            Model Convergence
          </span>
          <div className="mt-2 text-2xl font-black text-emerald-600">
            {convergence_rate}
          </div>
          <p className="mt-1 text-xs text-slate-500">
            Loss delta &lt; 0.005 threshold
          </p>
        </div>

        <div className="bg-white p-5 rounded-2xl border border-slate-200 shadow-xs">
          <span className="text-xs font-bold uppercase tracking-wider text-slate-500">
            Data Privacy Shield
          </span>
          <div className="mt-2 text-lg font-bold text-indigo-600 flex items-center gap-1.5">
            <Lock className="w-4 h-4" />
            Zero Raw Sharing
          </div>
          <p className="mt-1 text-xs text-slate-500">
            Only weight gradients exchanged
          </p>
        </div>
      </div>

      {/* Round History Loss Chart */}
      <div className="bg-white p-6 rounded-2xl border border-slate-200 shadow-xs">
        <div className="flex items-center justify-between mb-4">
          <div>
            <h3 className="text-base font-bold text-slate-900">
              Convergence Loss Across Communication Rounds
            </h3>
            <p className="text-xs text-slate-500">
              Global model loss vs local participant loss per Flower round
            </p>
          </div>
          <span className="text-xs font-semibold px-2.5 py-1 rounded-full bg-slate-100 text-slate-700">
            MSE Loss
          </span>
        </div>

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
                name="Metro Central Node Loss"
                stroke="#3b82f6"
                strokeWidth={2}
                strokeDasharray="4 4"
              />
              <Line
                type="monotone"
                dataKey="local_loss_mys"
                name="Heritage Regional Node Loss"
                stroke="#10b981"
                strokeWidth={2}
                strokeDasharray="4 4"
              />
            </LineChart>
          </ResponsiveContainer>
        </div>
      </div>

      {/* Decentralized Participating Nodes Table */}
      <div className="bg-white rounded-2xl border border-slate-200 overflow-hidden shadow-xs">
        <div className="p-4 border-b border-slate-100 flex items-center justify-between">
          <h3 className="text-sm font-bold text-slate-800">
            Connected Decentralized FL Client Nodes
          </h3>
          <span className="text-xs text-slate-500">
            All nodes participate in synchronous round aggregation.
          </span>
        </div>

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
              {clients?.map((node) => (
                <tr key={node.id} className="hover:bg-slate-50/80 transition">
                  <td className="px-5 py-4 font-bold text-slate-900 flex items-center gap-2">
                    <Server className="w-4 h-4 text-slate-400" />
                    {node.name}
                  </td>
                  <td className="px-4 py-4 font-semibold text-slate-800">
                    {node.samples.toLocaleString()} Records
                  </td>
                  <td className="px-4 py-4 font-mono font-bold text-indigo-600">
                    {(node.weight * 100).toFixed(0)}% Weight
                  </td>
                  <td className="px-4 py-4 font-mono font-bold text-slate-700">
                    {node.round_loss}
                  </td>
                  <td className="px-4 py-4 text-right">
                    <span className="inline-flex items-center gap-1.5 px-2.5 py-1 rounded-full text-xs font-semibold bg-emerald-50 text-emerald-700 border border-emerald-200">
                      <CheckCircle2 className="w-3.5 h-3.5" />
                      {node.status}
                    </span>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  );
};
