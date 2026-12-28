import React, { useState, useEffect, useCallback } from "react";
import { Link } from "react-router-dom";
import {
  TrendingUp,
  Cpu,
  Activity,
  AlertTriangle,
  Zap,
  Play,
  CheckCircle2,
  RefreshCw,
  HelpCircle,
  Truck,
  ShieldAlert
} from "lucide-react";
import { getDemandPredictions, triggerInventoryMonitor } from "../api/ai";
import { LoadingSpinner } from "../components/common/LoadingSpinner";
import { ErrorAlert } from "../components/common/ErrorAlert";
import { EmptyState } from "../components/common/EmptyState";
import { getBloodGroupDisplay } from "../utils/formatters";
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

const fmtNum = (v, digits = 2) =>
  v !== null && v !== undefined && !Number.isNaN(Number(v))
    ? Number(v).toFixed(digits)
    : "N/A";

const FORECAST_MODE_LABELS = {
  DIRECT_7D: "Direct 7-Day Forecast",
  ITERATIVE_AUTOREGRESSIVE_ROLLOUT: "Iterative Autoregressive Rollout",
};

const DATA_SOURCE_LABELS = {
  SYNTHETIC_BENCHMARK_SERIES: "Synthetic Benchmark Series",
  POSTGRESQL_LIVE: "Live PostgreSQL Data",
  UNKNOWN: "Unknown Source",
};

const formatEnumLabel = (value, mapping, fallback = "N/A") => {
  if (!value) return fallback;
  if (mapping[value]) return mapping[value];
  return String(value)
    .toLowerCase()
    .replace(/_/g, " ")
    .replace(/\b\w/g, (ch) => ch.toUpperCase());
};

export const DemandPredictionPage = () => {
  const [data, setData] = useState(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState(null);
  const [selectedHorizon, setSelectedHorizon] = useState(7);
  const [selectedModel, setSelectedModel] = useState("fedavg_lstm");
  const [monitoringRunning, setMonitoringRunning] = useState(false);
  const [monitoringResult, setMonitoringResult] = useState(null);

  const fetchPredictions = useCallback(async (horizon = selectedHorizon, modelType = selectedModel) => {
    setLoading(true);
    setError(null);
    try {
      const res = await getDemandPredictions({ horizon_days: horizon, model_type: modelType });
      setData(res);
    } catch (err) {
      setData(null);
      setError(err.message || "Failed to load blood demand predictions.");
    } finally {
      setLoading(false);
    }
  }, [selectedHorizon, selectedModel]);

  useEffect(() => {
    fetchPredictions(selectedHorizon, selectedModel);
  }, [selectedHorizon, selectedModel, fetchPredictions]);

  const handleRunMonitoring = async () => {
    setMonitoringRunning(true);
    setError(null);
    try {
      const res = await triggerInventoryMonitor();
      setMonitoringResult(res);
      await fetchPredictions(selectedHorizon, selectedModel);
    } catch (err) {
      setError(err.message || "Inventory monitoring sweep failed.");
    } finally {
      setMonitoringRunning(false);
    }
  };

  if (loading && !data) {
    return <LoadingSpinner fullHeight message="Loading demand forecast & live stock reconciliation..." />;
  }

  const { summary, trend_data = [], group_breakdown = [], blood_bank_name } = data || {};
  const horizonDays = data?.horizon_days || selectedHorizon;
  const surgeProb = summary?.surge_risk_probability;
  const predictedTotal = summary?.predicted_total_demand ?? summary?.predicted_7day_demand;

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
              Demand Forecasting Intelligence
            </span>
          </div>
          <h1 className="text-2xl font-black tracking-tight text-slate-900">
            Blood Demand Multi-Step Forecasting
          </h1>
          <p className="text-sm text-slate-500 mt-0.5">
            {summary?.primary_model || "Demand Forecast Endpoint"}
            {blood_bank_name ? ` — scoped to ${blood_bank_name}` : ""}
          </p>
        </div>

        <div className="flex items-center gap-3 flex-wrap">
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

          <select
            value={selectedModel}
            onChange={(e) => setSelectedModel(e.target.value)}
            className="px-3 py-2 bg-white border border-slate-200 rounded-xl text-xs font-bold text-slate-800"
          >
            <option value="fedavg_lstm">FedAvg Global LSTM</option>
            <option value="lstm">Centralized LSTM</option>
            <option value="gru">Centralized GRU</option>
            <option value="xgboost">XGBoost Multi-Output</option>
          </select>

          <div className="flex items-center gap-1 bg-slate-100 p-1 rounded-xl">
            {[7, 14, 30].map((h) => (
              <button
                key={h}
                onClick={() => setSelectedHorizon(h)}
                className={`px-3 py-1.5 text-xs font-bold rounded-lg transition ${
                  selectedHorizon === h
                    ? "bg-white text-slate-900 shadow-xs"
                    : "text-slate-500 hover:text-slate-800"
                }`}
              >
                {h}-Day
              </button>
            ))}
          </div>
        </div>
      </div>

      {/* Non-autonomous DSS disclaimer + honest data provenance */}
      <div className="p-3.5 rounded-xl bg-amber-50 border border-amber-200 text-amber-900 flex flex-col sm:flex-row sm:items-center justify-between gap-2.5 text-xs">
        <div className="flex items-start gap-2.5">
          <ShieldAlert className="w-4 h-4 text-amber-600 shrink-0 mt-0.5" />
          <span>
            <strong>Decision-Support Notice:</strong> Forecasts come directly from loaded trained checkpoints ({summary?.model_version_tag || selectedModel}, mode: <strong>{formatEnumLabel(summary?.forecast_mode, FORECAST_MODE_LABELS, "N/A")}</strong>). Data source: <strong>{formatEnumLabel(data?.data_source, DATA_SOURCE_LABELS, "Unknown Source")}</strong> ({data?.live_db_days_available ?? 0} live PostgreSQL days available). {data?.bank_mapping_note || ""}
          </span>
        </div>
        <button
          type="button"
          onClick={() => fetchPredictions(selectedHorizon, selectedModel)}
          disabled={loading}
          className="inline-flex items-center gap-1.5 px-3 py-1.5 bg-white hover:bg-amber-100/60 text-amber-900 border border-amber-300 rounded-lg font-semibold shrink-0 transition cursor-pointer disabled:opacity-50"
        >
          <RefreshCw className={`w-3.5 h-3.5 ${loading ? "animate-spin" : ""}`} />
          Refresh
        </button>
      </div>

      <ErrorAlert message={error} onDismiss={() => setError(null)} />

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
                <span className="font-semibold">{monitoringResult.expired_units_swept ?? 0}</span> expired swept,{" "}
                <span className="font-semibold">{monitoringResult.low_stock_alerts_generated ?? 0}</span> low-stock alerts,{" "}
                <span className="font-semibold">{monitoringResult.expiry_alerts_generated ?? 0}</span> expiry alerts,{" "}
                <span className="font-semibold">{monitoringResult.predicted_shortage_alerts_generated ?? 0}</span> predicted shortages,{" "}
                <span className="font-semibold">{monitoringResult.surplus_listings_updated ?? 0}</span> surplus listings updated,{" "}
                <span className="font-semibold">{monitoringResult.recommendations_generated ?? 0}</span> DSS recommendations generated.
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
              {horizonDays}-Day Net Demand
            </span>
            <TrendingUp className="w-5 h-5 text-rose-200" />
          </div>
          <div className="mt-3 text-3xl font-black">
            {predictedTotal !== null && predictedTotal !== undefined ? predictedTotal : "N/A"}{" "}
            {predictedTotal !== null && predictedTotal !== undefined && (
              <span className="text-base font-normal text-rose-200">Units</span>
            )}
          </div>
          <p className="mt-1 text-xs text-rose-100">
            Sum across 8 blood groups ({horizonDays}d)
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
            {surgeProb !== null && surgeProb !== undefined
              ? `${(Number(surgeProb) * 100).toFixed(0)}%`
              : "N/A"}
          </div>
          <p className="mt-1 text-xs text-slate-500">
            Reported by forecast endpoint
          </p>
        </div>

        <div className="bg-white p-5 rounded-2xl border border-slate-200 shadow-xs">
          <div className="flex items-center justify-between">
            <span className="text-xs font-bold uppercase tracking-wider text-slate-500">
              Reported MAE
            </span>
            <Zap className="w-5 h-5 text-indigo-500" />
          </div>
          <div className="mt-3 text-3xl font-black text-slate-900">
            {fmtNum(summary?.mae_score, 2)}
          </div>
          <p className="mt-1 text-xs text-slate-500">
            Mean Absolute Error
          </p>
        </div>

        <div className="bg-white p-5 rounded-2xl border border-slate-200 shadow-xs">
          <div className="flex items-center justify-between">
            <span className="text-xs font-bold uppercase tracking-wider text-slate-500">
              Reported RMSE
            </span>
            <Activity className="w-5 h-5 text-emerald-500" />
          </div>
          <div className="mt-3 text-3xl font-black text-slate-900">
            {fmtNum(summary?.rmse_score, 2)}
          </div>
          <p className="mt-1 text-xs text-slate-500">
            Root Mean Squared Error
          </p>
        </div>
      </div>

      {/* Model Comparison Curves Chart */}
      <div className="bg-white p-6 rounded-2xl border border-slate-200 shadow-xs">
        <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-2 mb-4">
          <div>
            <h3 className="text-base font-bold text-slate-900">
              Multi-Model Trajectory ({horizonDays}-Day Horizon)
            </h3>
            <p className="text-xs text-slate-500">
              Series returned by backend forecast service (FedAvg LSTM, Centralized LSTM, GRU, and XGBoost)
            </p>
          </div>
          <span className="text-xs font-semibold px-2.5 py-1 rounded-full bg-slate-100 text-slate-700">
            Daily Units
          </span>
        </div>

        {trend_data.length > 0 ? (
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
                  dataKey="fedavg_lstm"
                  name="FedAvg Global LSTM (FL)"
                  stroke="#7c3aed"
                  strokeWidth={3}
                  dot={{ r: 3 }}
                />
                <Line
                  type="monotone"
                  dataKey="lstm"
                  name="Centralized LSTM"
                  stroke="#e11d48"
                  strokeWidth={2}
                  strokeDasharray="4 4"
                  dot={false}
                />
                <Line
                  type="monotone"
                  dataKey="gru"
                  name="Centralized GRU"
                  stroke="#3b82f6"
                  strokeWidth={2}
                  dot={false}
                />
                <Line
                  type="monotone"
                  dataKey="xgboost"
                  name="XGBoost Multi-Output"
                  stroke="#10b981"
                  strokeWidth={2}
                  dot={false}
                />
              </LineChart>
            </ResponsiveContainer>
          </div>
        ) : (
          <EmptyState
            title="No Forecast Trajectory Data"
            description="The forecast endpoint returned no daily trend points for the selected horizon."
          />
        )}
      </div>

      {/* Blood Group-Wise Anticipated Deficit Analysis Table */}
      <div className="bg-white rounded-2xl border border-slate-200 overflow-hidden shadow-xs">
        <div className="p-4 border-b border-slate-100 flex items-center justify-between flex-wrap gap-2">
          <h3 className="text-sm font-bold text-slate-800">
            Blood Group-Wise Anticipated Deficit / Surplus Matrix
          </h3>
          <span className="text-xs text-slate-500">
            Negative values indicate projected shortfall vs live PostgreSQL stock.
          </span>
        </div>

        {group_breakdown.length > 0 ? (
          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs text-slate-600">
              <thead className="bg-slate-50 border-b border-slate-200 text-slate-700 font-semibold uppercase">
                <tr>
                  <th className="px-5 py-3.5">Blood Group</th>
                  <th className="px-4 py-3.5">Live Available Supply</th>
                  <th className="px-4 py-3.5">Predicted {horizonDays}-Day Demand</th>
                  <th className="px-4 py-3.5">Projected Net Balance</th>
                  <th className="px-4 py-3.5 text-right">Recommended Action</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {group_breakdown.map((item, idx) => (
                  <tr key={item.blood_group || idx} className="hover:bg-slate-50/80 transition">
                    <td className="px-5 py-4">
                      <span className="inline-flex items-center justify-center w-8 h-8 rounded-lg bg-rose-100 text-rose-700 font-black text-xs border border-rose-200">
                        {item.blood_group_display || getBloodGroupDisplay(item.blood_group)}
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
        ) : (
          <EmptyState
            title="No Group-Wise Breakdown Available"
            description="No forecast breakdown entries were returned for your blood bank scope."
          />
        )}
      </div>
    </div>
  );
};
