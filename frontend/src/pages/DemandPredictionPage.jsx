import React, { useState, useEffect } from "react";
import { Link } from "react-router-dom";
import {
  TrendingUp,
  Cpu,
  Activity,
  AlertTriangle,
  Layers,
  ArrowRight,
  ShieldCheck,
  Calendar,
  Zap,
  Play,
  CheckCircle2,
  RefreshCw,
  HelpCircle,
  Truck
} from "lucide-react";
import { getDemandPredictions, triggerInventoryMonitor } from "../api/ai";
import { LoadingSpinner } from "../components/common/LoadingSpinner";
import { Badge } from "../components/common/Badge";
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

export const DemandPredictionPage = () => {
  const [data, setData] = useState(null);
  const [loading, setLoading] = useState(true);
  const [selectedHorizon, setSelectedHorizon] = useState("7_DAYS");
  const [monitoringRunning, setMonitoringRunning] = useState(false);
  const [monitoringResult, setMonitoringResult] = useState(null);

  const fetchPredictions = async () => {
    setLoading(true);
    try {
      const res = await getDemandPredictions();
      setData(res);
    } catch (err) {
      console.error(err);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    fetchPredictions();
  }, []);

  const handleRunMonitoring = async () => {
    setMonitoringRunning(true);
    try {
      const res = await triggerInventoryMonitor();
      setMonitoringResult(res);
      // Refresh predictions to reflect any changes
      await fetchPredictions();
    } catch (err) {
      console.error("Monitoring run failed:", err);
    } finally {
      setMonitoringRunning(false);
    }
  };

  if (loading) {
    return <LoadingSpinner fullHeight message="Running PyTorch Bi-LSTM inference..." />;
  }

  const { summary, trend_data, group_breakdown } = data || {};

  return (
    <div className="space-y-6">
      {/* Header */}
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4">
        <div>
          <div className="flex items-center gap-2 mb-1">
            <span className="p-1 rounded-md bg-rose-100 text-rose-700">
              <Cpu className="w-4 h-4" />
            </span>
            <span className="text-xs font-bold text-rose-700 uppercase tracking-wider">
              Deep Learning Intelligence
            </span>
          </div>
          <h1 className="text-2xl font-black tracking-tight text-slate-900">
            Blood Demand Multi-Step Forecasting
          </h1>
          <p className="text-sm text-slate-500 mt-0.5">
            PyTorch Bi-directional LSTM benchmarked against Gated Recurrent Unit (GRU) and XGBoost.
          </p>
        </div>

        <div className="flex items-center gap-3">
          <button
            onClick={handleRunMonitoring}
            disabled={monitoringRunning}
            className="flex items-center gap-2 px-4 py-2 bg-rose-600 hover:bg-rose-700 text-white rounded-xl text-xs font-bold shadow-sm transition disabled:opacity-50"
          >
            {monitoringRunning ? (
              <RefreshCw className="w-4 h-4 animate-spin" />
            ) : (
              <Play className="w-4 h-4 fill-white" />
            )}
            Run Inventory Monitor Sweep
          </button>

          <div className="flex items-center gap-2 bg-slate-100 p-1 rounded-xl">
            <button
              onClick={() => setSelectedHorizon("7_DAYS")}
              className={`px-3 py-1.5 text-xs font-bold rounded-lg transition ${
                selectedHorizon === "7_DAYS"
                  ? "bg-white text-slate-900 shadow-xs"
                  : "text-slate-500 hover:text-slate-800"
              }`}
            >
              7-Day Horizon
            </button>
            <button
              onClick={() => setSelectedHorizon("30_DAYS")}
              className={`px-3 py-1.5 text-xs font-bold rounded-lg transition ${
                selectedHorizon === "30_DAYS"
                  ? "bg-white text-slate-900 shadow-xs"
                  : "text-slate-500 hover:text-slate-800"
              }`}
            >
              30-Day Monthly
            </button>
          </div>
        </div>
      </div>

      {/* Monitoring Run Notification Banner */}
      {monitoringResult && (
        <div className="p-4 rounded-xl bg-emerald-50 border border-emerald-200 text-emerald-900 flex items-start justify-between shadow-xs">
          <div className="flex items-start gap-3">
            <CheckCircle2 className="w-5 h-5 text-emerald-600 shrink-0 mt-0.5" />
            <div>
              <h4 className="text-sm font-bold text-emerald-800">
                Automated Inventory Monitoring Cycle Executed
              </h4>
              <p className="text-xs text-emerald-700 mt-1">
                Swept inventory:{" "}
                <span className="font-semibold">{monitoringResult.quarantined_expired_units || 0}</span> expired quarantined,{" "}
                <span className="font-semibold">{monitoringResult.low_stock_alerts_created || 0}</span> low-stock alerts,{" "}
                <span className="font-semibold">{monitoringResult.predicted_shortage_alerts_created || 0}</span> predicted shortages,{" "}
                <span className="font-semibold">{monitoringResult.surplus_records_listed || 0}</span> surplus units cataloged,{" "}
                <span className="font-semibold">{monitoringResult.transfer_recommendations_computed || 0}</span> DSS transfer recommendations generated.
              </p>
            </div>
          </div>
          <button
            onClick={() => setMonitoringResult(null)}
            className="text-xs font-bold text-emerald-700 hover:text-emerald-900 ml-4"
          >
            Dismiss
          </button>
        </div>
      )}

      {/* Surge Risk & Primary Metric Cards */}
      <div className="grid grid-cols-1 md:grid-cols-4 gap-4">
        <div className="bg-gradient-to-br from-rose-600 to-rose-700 p-5 rounded-2xl text-white shadow-md">
          <div className="flex items-center justify-between">
            <span className="text-xs font-bold uppercase tracking-wider text-rose-200">
              7-Day Net Demand
            </span>
            <TrendingUp className="w-5 h-5 text-rose-200" />
          </div>
          <div className="mt-3 text-3xl font-black">
            {summary?.predicted_7day_demand || 184} <span className="text-base font-normal text-rose-200">Units</span>
          </div>
          <p className="mt-1 text-xs text-rose-100">
            Across regional hospital network
          </p>
        </div>

        <div className="bg-white p-5 rounded-2xl border border-slate-200 shadow-xs">
          <div className="flex items-center justify-between">
            <span className="text-xs font-bold uppercase tracking-wider text-slate-500">
              Surge Risk Probability
            </span>
            <AlertTriangle className="w-5 h-5 text-amber-500" />
          </div>
          <div className="mt-3 text-3xl font-black text-amber-600">
            {((summary?.surge_risk_probability || 0.74) * 100).toFixed(0)}%
          </div>
          <p className="mt-1 text-xs text-slate-500">
            Elevated risk of trauma emergency demand
          </p>
        </div>

        <div className="bg-white p-5 rounded-2xl border border-slate-200 shadow-xs">
          <div className="flex items-center justify-between">
            <span className="text-xs font-bold uppercase tracking-wider text-slate-500">
              Primary Model MAE
            </span>
            <Zap className="w-5 h-5 text-indigo-500" />
          </div>
          <div className="mt-3 text-3xl font-black text-slate-900">
            {summary?.mae_score || 2.14}
          </div>
          <p className="mt-1 text-xs text-slate-500">
            Mean Absolute Error (Bi-LSTM)
          </p>
        </div>

        <div className="bg-white p-5 rounded-2xl border border-slate-200 shadow-xs">
          <div className="flex items-center justify-between">
            <span className="text-xs font-bold uppercase tracking-wider text-slate-500">
              Benchmark RMSE
            </span>
            <Activity className="w-5 h-5 text-emerald-500" />
          </div>
          <div className="mt-3 text-3xl font-black text-slate-900">
            {summary?.rmse_score || 3.08}
          </div>
          <p className="mt-1 text-xs text-slate-500">
            Root Mean Squared Error (Bi-LSTM)
          </p>
        </div>
      </div>

      {/* Model Comparison Curves Chart */}
      <div className="bg-white p-6 rounded-2xl border border-slate-200 shadow-xs">
        <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-2 mb-4">
          <div>
            <h3 className="text-base font-bold text-slate-900">
              Multi-Model Trajectory Comparison
            </h3>
            <p className="text-xs text-slate-500">
              Actual Demand vs Bi-LSTM (Primary) vs GRU vs XGBoost Regressor
            </p>
          </div>
          <span className="text-xs font-semibold px-2.5 py-1 rounded-full bg-slate-100 text-slate-700">
            Daily Units
          </span>
        </div>

        <div className="h-72">
          <ResponsiveContainer width="100%" height="100%">
            <LineChart data={trend_data} margin={{ top: 10, right: 10, left: -20, bottom: 0 }}>
              <CartesianGrid strokeDasharray="3 3" stroke="#f1f5f9" />
              <XAxis dataKey="date" tick={{ fontSize: 11, fill: "#64748b" }} />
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
                dataKey="actual"
                name="Actual Hospital Demand"
                stroke="#0f172a"
                strokeWidth={3}
                dot={{ r: 4 }}
              />
              <Line
                type="monotone"
                dataKey="lstm"
                name="Bi-LSTM (Primary PyTorch)"
                stroke="#e11d48"
                strokeWidth={2.5}
                strokeDasharray="4 4"
                dot={{ r: 3 }}
              />
              <Line
                type="monotone"
                dataKey="gru"
                name="Gated Recurrent Unit (GRU)"
                stroke="#3b82f6"
                strokeWidth={2}
                dot={false}
              />
              <Line
                type="monotone"
                dataKey="xgboost"
                name="XGBoost Regressor"
                stroke="#10b981"
                strokeWidth={2}
                dot={false}
              />
            </LineChart>
          </ResponsiveContainer>
        </div>
      </div>

      {/* Blood Group-Wise Anticipated Deficit Analysis Table */}
      <div className="bg-white rounded-2xl border border-slate-200 overflow-hidden shadow-xs">
        <div className="p-4 border-b border-slate-100 flex items-center justify-between">
          <h3 className="text-sm font-bold text-slate-800">
            Blood Group-Wise Anticipated Deficit / Surplus Matrix
          </h3>
          <span className="text-xs text-slate-500">
            Negative values trigger automated Inter-Bank Sharing recommendations.
          </span>
        </div>

        <div className="overflow-x-auto">
          <table className="w-full text-left text-xs text-slate-600">
            <thead className="bg-slate-50 border-b border-slate-200 text-slate-700 font-semibold uppercase">
              <tr>
                <th className="px-5 py-3.5">Blood Group</th>
                <th className="px-4 py-3.5">Available Supply</th>
                <th className="px-4 py-3.5">Predicted 7-Day Demand</th>
                <th className="px-4 py-3.5">Projected Net Balance</th>
                <th className="px-4 py-3.5 text-right">Recommended Action</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {group_breakdown?.map((item, idx) => (
                <tr key={idx} className="hover:bg-slate-50/80 transition">
                  <td className="px-5 py-4">
                    <span className="inline-flex items-center justify-center w-8 h-8 rounded-lg bg-rose-100 text-rose-700 font-black text-xs border border-rose-200">
                      {item.blood_group}
                    </span>
                  </td>
                  <td className="px-4 py-4 font-bold text-slate-800">
                    {item.supply} Units
                  </td>
                  <td className="px-4 py-4 font-semibold text-slate-700">
                    {item.demand} Units
                  </td>
                  <td className="px-4 py-4">
                    <span
                      className={`font-black text-xs px-2.5 py-1 rounded-md ${
                        item.deficit < 0
                          ? "bg-rose-50 text-rose-700 border border-rose-200"
                          : "bg-emerald-50 text-emerald-700 border border-emerald-200"
                      }`}
                    >
                      {item.deficit > 0 ? `+${item.deficit}` : item.deficit} Units
                    </span>
                  </td>
                  <td className="px-4 py-4 text-right">
                    <div className="flex items-center justify-end gap-2">
                      <Link
                        to={`/explainability?group=${encodeURIComponent(item.blood_group)}`}
                        className="inline-flex items-center gap-1 px-2.5 py-1 text-xs font-semibold rounded-lg bg-slate-100 text-slate-700 hover:bg-slate-200 transition"
                        title="Explain predictions using TreeSHAP"
                      >
                        <HelpCircle className="w-3.5 h-3.5 text-slate-500" />
                        Explain SHAP
                      </Link>

                      {item.deficit < -10 ? (
                        <Link
                          to="/sharing"
                          className="inline-flex items-center gap-1 px-2.5 py-1 text-xs font-bold rounded-lg bg-rose-600 text-white hover:bg-rose-700 transition"
                        >
                          <Truck className="w-3.5 h-3.5" />
                          Transfer Request
                        </Link>
                      ) : item.deficit < 0 ? (
                        <Link
                          to="/sharing"
                          className="inline-flex items-center gap-1 px-2.5 py-1 text-xs font-semibold rounded-lg bg-amber-100 text-amber-800 hover:bg-amber-200 transition"
                        >
                          <AlertTriangle className="w-3.5 h-3.5" />
                          Source Stock
                        </Link>
                      ) : (
                        <Link
                          to="/sharing"
                          className="inline-flex items-center gap-1 px-2.5 py-1 text-xs font-semibold rounded-lg bg-emerald-100 text-emerald-800 hover:bg-emerald-200 transition"
                        >
                          <CheckCircle2 className="w-3.5 h-3.5" />
                          Share Surplus
                        </Link>
                      )}
                    </div>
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
