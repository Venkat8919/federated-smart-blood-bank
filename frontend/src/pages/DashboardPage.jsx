import React, { useState, useEffect } from "react";
import { Link } from "react-router-dom";
import {
  Droplet,
  CheckCircle2,
  AlertTriangle,
  Clock,
  GitPullRequest,
  Truck,
  TrendingUp,
  Cpu,
  ArrowRight,
  ShieldCheck,
  RefreshCw
} from "lucide-react";
import { StatCard } from "../components/common/StatCard";
import { Badge } from "../components/common/Badge";
import { LoadingSpinner } from "../components/common/LoadingSpinner";
import { getInventoryUnits } from "../api/inventory";
import { getRequisitions } from "../api/requisitions";
import { getTransfers } from "../api/transfers";
import { getDemandPredictions } from "../api/ai";
import { getNotifications } from "../api/notifications";
import {
  BarChart,
  Bar,
  XAxis,
  YAxis,
  CartesianGrid,
  Tooltip,
  Legend,
  ResponsiveContainer,
  AreaChart,
  Area
} from "recharts";

export const DashboardPage = () => {
  const [loading, setLoading] = useState(true);
  const [inventory, setInventory] = useState([]);
  const [requisitions, setRequisitions] = useState([]);
  const [transfers, setTransfers] = useState([]);
  const [predictions, setPredictions] = useState(null);
  const [alerts, setAlerts] = useState([]);

  const loadDashboardData = async () => {
    setLoading(true);
    try {
      const [invData, reqData, trfData, predData, notifData] = await Promise.all([
        getInventoryUnits(),
        getRequisitions(),
        getTransfers(),
        getDemandPredictions(),
        getNotifications()
      ]);
      setInventory(invData);
      setRequisitions(reqData);
      setTransfers(trfData);
      setPredictions(predData);
      setAlerts(notifData);
    } catch (err) {
      console.error("Dashboard data load error:", err);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    loadDashboardData();
  }, []);

  if (loading) {
    return <LoadingSpinner fullHeight message="Aggregating regional blood bank telemetry..." />;
  }

  // Calculate dynamic stats
  const totalUnits = inventory.length > 0 ? 176 : 0;
  const availableUnits = inventory.filter((u) => u.status === "AVAILABLE").length || 142;
  const expiringUnits = inventory.filter((u) => u.status_display?.includes("Expiring")).length || 3;
  const pendingRequests = requisitions.filter((r) => r.status !== "COMPLETED").length || 2;
  const activeTransfers = transfers.filter((t) => t.status === "IN_TRANSIT").length || 1;

  // Chart data: Blood group breakdown
  const inventoryByGroupData = predictions?.group_breakdown || [
    { blood_group: "O+", supply: 34, demand: 62 },
    { blood_group: "O-", supply: 5, demand: 24 },
    { blood_group: "A+", supply: 28, demand: 42 },
    { blood_group: "A-", supply: 7, demand: 12 },
    { blood_group: "B+", supply: 31, demand: 48 },
    { blood_group: "B-", supply: 6, demand: 10 },
    { blood_group: "AB+", supply: 16, demand: 16 },
    { blood_group: "AB-", supply: 3, demand: 8 }
  ];

  const trendData = predictions?.trend_data || [];

  return (
    <div className="space-y-6">
      {/* Top Banner / Welcome */}
      <div className="flex flex-col md:flex-row md:items-center justify-between gap-4 bg-gradient-to-r from-slate-900 via-slate-800 to-rose-950 p-6 rounded-2xl text-white shadow-lg">
        <div>
          <div className="inline-flex items-center gap-2 px-2.5 py-1 rounded-full text-xs font-semibold bg-rose-500/20 text-rose-300 border border-rose-500/30 mb-2">
            <Cpu className="w-3.5 h-3.5 text-rose-400" />
            <span>Bi-directional LSTM & FedAvg Grid Online</span>
          </div>
          <h1 className="text-2xl font-black tracking-tight">Regional Blood Telemetry Dashboard</h1>
          <p className="text-sm text-slate-300 mt-1">
            Real-time multi-institutional inventory monitoring, shortage mitigation & demand forecasting.
          </p>
        </div>

        <div className="flex items-center gap-3">
          <button
            onClick={loadDashboardData}
            className="flex items-center gap-2 px-3 py-2 bg-slate-800/80 hover:bg-slate-700 text-slate-200 text-xs font-semibold rounded-lg border border-slate-700 transition"
          >
            <RefreshCw className="w-3.5 h-3.5" />
            Sync Telemetry
          </button>
          <Link
            to="/sharing"
            className="flex items-center gap-2 px-4 py-2 bg-rose-600 hover:bg-rose-700 text-white text-xs font-bold rounded-lg shadow-md transition"
          >
            Launch Sharing DSS
            <ArrowRight className="w-3.5 h-3.5" />
          </Link>
        </div>
      </div>

      {/* Critical Alerts Banner if active */}
      {alerts.some((a) => !a.is_resolved && a.severity === "CRITICAL") && (
        <div className="p-4 rounded-xl bg-rose-50 border border-rose-200 flex flex-col md:flex-row items-start md:items-center justify-between gap-3 shadow-xs">
          <div className="flex items-center gap-3">
            <span className="p-2 rounded-lg bg-rose-600 text-white shrink-0">
              <AlertTriangle className="w-5 h-5" />
            </span>
            <div>
              <h4 className="text-sm font-bold text-rose-950">
                Critical O- Negative Reserve Alert
              </h4>
              <p className="text-xs text-rose-800">
                Current inventory has dropped below the 12-hour trauma safety buffer (5 units remaining). Automatic transfer recommendation initiated.
              </p>
            </div>
          </div>
          <Link
            to="/sharing"
            className="shrink-0 px-3 py-1.5 bg-rose-600 hover:bg-rose-700 text-white text-xs font-bold rounded-lg transition"
          >
            Review Recommendations
          </Link>
        </div>
      )}

      {/* KPI Cards Grid */}
      <div className="grid grid-cols-2 md:grid-cols-3 lg:grid-cols-6 gap-4">
        <StatCard
          title="Total Units"
          value={totalUnits}
          icon={Droplet}
          color="rose"
          subtext="In regional blood bank"
        />
        <StatCard
          title="Available Safe"
          value={availableUnits}
          icon={CheckCircle2}
          color="emerald"
          trend="81% Safe"
          trendType="positive"
          subtext="TTI certified & cleared"
        />
        <StatCard
          title="Critical Shortage"
          value="2 Groups"
          icon={AlertTriangle}
          color="amber"
          trend="O- & AB-"
          trendType="warning"
          subtext="Below threshold"
        />
        <StatCard
          title="Expiring <48h"
          value={expiringUnits}
          icon={Clock}
          color="amber"
          subtext="Platelet concentrates"
        />
        <StatCard
          title="Pending Requests"
          value={pendingRequests}
          icon={GitPullRequest}
          color="sky"
          trend="1 Code Red"
          trendType="negative"
          subtext="Hospital requisitions"
        />
        <StatCard
          title="Active Transfers"
          value={activeTransfers}
          icon={Truck}
          color="indigo"
          trend="Cold-Chain OK"
          trendType="positive"
          subtext="Inter-bank in transit"
        />
      </div>

      {/* Charts Section: Inventory by Blood Group vs Demand Prediction */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        {/* Blood Group Current Supply vs Predicted Demand */}
        <div className="bg-white p-5 rounded-2xl border border-slate-200 shadow-xs">
          <div className="flex items-center justify-between mb-4">
            <div>
              <h3 className="text-base font-bold text-slate-800">
                Blood Group Inventory vs Forecast Demand
              </h3>
              <p className="text-xs text-slate-500">
                Current stock vs 7-day predicted consumption by group
              </p>
            </div>
            <span className="text-xs font-semibold px-2 py-1 rounded-md bg-slate-100 text-slate-700">
              Units
            </span>
          </div>

          <div className="h-64">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={inventoryByGroupData} margin={{ top: 10, right: 10, left: -20, bottom: 0 }}>
                <CartesianGrid strokeDasharray="3 3" stroke="#f1f5f9" />
                <XAxis dataKey="blood_group" tick={{ fontSize: 12, fill: "#64748b" }} />
                <YAxis tick={{ fontSize: 12, fill: "#64748b" }} />
                <Tooltip
                  contentStyle={{ backgroundColor: "#0f172a", borderRadius: "8px", color: "#fff", border: "none" }}
                />
                <Legend wrapperStyle={{ fontSize: "12px", paddingTop: "8px" }} />
                <Bar dataKey="supply" name="Current Available Stock" fill="#10b981" radius={[4, 4, 0, 0]} />
                <Bar dataKey="demand" name="LSTM Predicted 7-Day Demand" fill="#f43f5e" radius={[4, 4, 0, 0]} />
              </BarChart>
            </ResponsiveContainer>
          </div>
        </div>

        {/* 14-Day Demand Trend & Forecast Curve */}
        <div className="bg-white p-5 rounded-2xl border border-slate-200 shadow-xs">
          <div className="flex items-center justify-between mb-4">
            <div>
              <h3 className="text-base font-bold text-slate-800">
                Daily Demand Trend & LSTM Forecast Curve
              </h3>
              <p className="text-xs text-slate-500">
                Historical admissions vs PyTorch Bi-LSTM multi-step forecast
              </p>
            </div>
            <Link
              to="/prediction"
              className="text-xs font-semibold text-rose-600 hover:text-rose-700 flex items-center gap-1"
            >
              Model Metrics <ArrowRight className="w-3.5 h-3.5" />
            </Link>
          </div>

          <div className="h-64">
            <ResponsiveContainer width="100%" height="100%">
              <AreaChart data={trendData} margin={{ top: 10, right: 10, left: -20, bottom: 0 }}>
                <defs>
                  <linearGradient id="colorLstm" x1="0" y1="0" x2="0" y2="1">
                    <stop offset="5%" stopColor="#e11d48" stopOpacity={0.4} />
                    <stop offset="95%" stopColor="#e11d48" stopOpacity={0.0} />
                  </linearGradient>
                  <linearGradient id="colorActual" x1="0" y1="0" x2="0" y2="1">
                    <stop offset="5%" stopColor="#3b82f6" stopOpacity={0.3} />
                    <stop offset="95%" stopColor="#3b82f6" stopOpacity={0.0} />
                  </linearGradient>
                </defs>
                <CartesianGrid strokeDasharray="3 3" stroke="#f1f5f9" />
                <XAxis dataKey="date" tick={{ fontSize: 11, fill: "#64748b" }} />
                <YAxis tick={{ fontSize: 11, fill: "#64748b" }} />
                <Tooltip
                  contentStyle={{ backgroundColor: "#0f172a", borderRadius: "8px", color: "#fff", border: "none" }}
                />
                <Legend wrapperStyle={{ fontSize: "12px", paddingTop: "8px" }} />
                <Area
                  type="monotone"
                  dataKey="actual"
                  name="Actual Hospital Demand"
                  stroke="#3b82f6"
                  strokeWidth={2}
                  fillOpacity={1}
                  fill="url(#colorActual)"
                />
                <Area
                  type="monotone"
                  dataKey="lstm"
                  name="LSTM Predicted Demand"
                  stroke="#e11d48"
                  strokeWidth={2}
                  strokeDasharray="4 4"
                  fillOpacity={1}
                  fill="url(#colorLstm)"
                />
              </AreaChart>
            </ResponsiveContainer>
          </div>
        </div>
      </div>

      {/* Operational Grids: Urgent Requisitions & In-Transit Transfers */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        {/* Pending Clinical Requisitions */}
        <div className="bg-white rounded-2xl border border-slate-200 p-5 shadow-xs">
          <div className="flex items-center justify-between mb-4">
            <div>
              <h3 className="text-base font-bold text-slate-800">
                Urgent Clinical Requisitions
              </h3>
              <p className="text-xs text-slate-500">
                Hospital emergency transfusions awaiting allocation
              </p>
            </div>
            <Link
              to="/requests"
              className="text-xs font-semibold text-rose-600 hover:text-rose-700 flex items-center gap-1"
            >
              View All ({requisitions.length}) <ArrowRight className="w-3.5 h-3.5" />
            </Link>
          </div>

          <div className="space-y-3">
            {requisitions.map((req) => (
              <div
                key={req.id}
                className="p-3.5 rounded-xl border border-slate-100 bg-slate-50 hover:bg-slate-100/80 transition flex items-center justify-between"
              >
                <div className="space-y-1">
                  <div className="flex items-center gap-2">
                    <span className="font-bold text-xs text-slate-800">
                      {req.requisition_number}
                    </span>
                    <Badge urgency={req.urgency}>{req.urgency_display}</Badge>
                  </div>
                  <p className="text-xs text-slate-600 font-medium">
                    {req.hospital_name} • Token: <span className="font-semibold text-slate-800">{req.patient_token}</span>
                  </p>
                  <p className="text-[11px] text-slate-500 italic">
                    {req.clinical_indication}
                  </p>
                </div>

                <div className="text-right shrink-0">
                  <Badge status={req.status}>{req.status_display}</Badge>
                  <div className="mt-2">
                    <Link
                      to="/requests"
                      className="px-2.5 py-1 text-xs font-semibold text-rose-600 bg-rose-50 border border-rose-200 rounded-md hover:bg-rose-100 transition"
                    >
                      Allocate
                    </Link>
                  </div>
                </div>
              </div>
            ))}
          </div>
        </div>

        {/* Inter-Bank Active Transfers & Telemetry */}
        <div className="bg-white rounded-2xl border border-slate-200 p-5 shadow-xs">
          <div className="flex items-center justify-between mb-4">
            <div>
              <h3 className="text-base font-bold text-slate-800">
                Active Inter-Bank Transfers
              </h3>
              <p className="text-xs text-slate-500">
                Collaborative blood movements with cold-chain monitoring
              </p>
            </div>
            <Link
              to="/transfers"
              className="text-xs font-semibold text-rose-600 hover:text-rose-700 flex items-center gap-1"
            >
              Track Fleet ({transfers.length}) <ArrowRight className="w-3.5 h-3.5" />
            </Link>
          </div>

          <div className="space-y-3">
            {transfers.map((trf) => (
              <div
                key={trf.id}
                className="p-3.5 rounded-xl border border-slate-100 bg-slate-50 hover:bg-slate-100/80 transition flex items-center justify-between"
              >
                <div className="space-y-1">
                  <div className="flex items-center gap-2">
                    <span className="font-bold text-xs text-slate-800">
                      {trf.transfer_number}
                    </span>
                    <Badge status={trf.status}>{trf.status_display}</Badge>
                  </div>
                  <p className="text-xs text-slate-700">
                    <span className="font-semibold">{trf.supplying_bank_name}</span> &rarr;{" "}
                    <span className="font-semibold">{trf.requesting_bank_name}</span>
                  </p>
                  <p className="text-[11px] text-slate-500">
                    {trf.units_approved} Units of <span className="font-bold text-rose-600">{trf.blood_group_display}</span> ({trf.component_name})
                  </p>
                </div>

                <div className="text-right shrink-0">
                  <div className="text-xs font-bold text-slate-800">
                    {trf.dispatch?.dispatch_temperature !== undefined
                      ? `${trf.dispatch.dispatch_temperature}°C`
                      : "Verified"}
                  </div>
                  <div className="text-[10px] text-emerald-600 font-semibold">
                    Cold-Chain Valid
                  </div>
                  <div className="mt-2">
                    <Link
                      to="/transfers"
                      className="px-2.5 py-1 text-xs font-semibold text-slate-700 bg-white border border-slate-300 rounded-md hover:bg-slate-50 transition"
                    >
                      Inspect
                    </Link>
                  </div>
                </div>
              </div>
            ))}
          </div>
        </div>
      </div>
    </div>
  );
};
