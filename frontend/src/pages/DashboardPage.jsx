import React, { useState, useEffect, useCallback } from "react";
import { Link, useNavigate } from "react-router-dom";
import {
  Droplet,
  CheckCircle2,
  AlertTriangle,
  Clock,
  GitPullRequest,
  Truck,
  Cpu,
  ArrowRight,
  RefreshCw,
  Calendar,
  HeartHandshake
} from "lucide-react";
import { useAuth } from "../context/AuthContext";
import { StatCard } from "../components/common/StatCard";
import { Badge } from "../components/common/Badge";
import { LoadingSpinner } from "../components/common/LoadingSpinner";
import { EmptyState } from "../components/common/EmptyState";
import { ErrorAlert } from "../components/common/ErrorAlert";
import { getAggregates } from "../api/inventory";
import { getRequisitions } from "../api/requisitions";
import { getTransfers } from "../api/transfers";
import { getAnalyticsOverview, getDemandPredictions, getFederatedRounds } from "../api/ai";
import { getNotifications } from "../api/notifications";
import { getCamps, getMyDonorProfile } from "../api/donors";
import { formatDate } from "../utils/formatters";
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
  const { user, isSystemAdmin, isBankAdmin, isBankStaff, isHospitalStaff, isDonor } = useAuth();
  const navigate = useNavigate();
  const isBankOperator = isSystemAdmin || isBankAdmin || isBankStaff;

  const [loading, setLoading] = useState(true);
  const [errors, setErrors] = useState([]);
  const [overview, setOverview] = useState(null);
  const [requisitions, setRequisitions] = useState([]);
  const [transfers, setTransfers] = useState([]);
  const [predictions, setPredictions] = useState(null);
  const [flStatus, setFlStatus] = useState(null);
  const [alerts, setAlerts] = useState([]);
  const [aggregates, setAggregates] = useState([]);
  const [donorProfile, setDonorProfile] = useState(null);
  const [camps, setCamps] = useState([]);

  const loadDashboardData = useCallback(async () => {
    setLoading(true);
    const loadErrors = [];

    if (isDonor) {
      const [meRes, campsRes] = await Promise.allSettled([
        getMyDonorProfile(),
        getCamps()
      ]);
      if (meRes.status === "fulfilled") {
        setDonorProfile(meRes.value);
      } else if (meRes.reason?.status !== 404) {
        loadErrors.push(meRes.reason?.message || "Failed to load donor profile.");
      }
      if (campsRes.status === "fulfilled") setCamps(campsRes.value);
      else loadErrors.push(campsRes.reason?.message || "Failed to load donation camps.");
      setErrors(loadErrors);
      setLoading(false);
      return;
    }

    if (isHospitalStaff) {
      const [reqRes, aggRes] = await Promise.allSettled([
        getRequisitions(),
        getAggregates()
      ]);
      if (reqRes.status === "fulfilled") setRequisitions(reqRes.value);
      else loadErrors.push(reqRes.reason?.message || "Failed to load requisitions.");
      if (aggRes.status === "fulfilled") setAggregates(aggRes.value);
      else loadErrors.push(aggRes.reason?.message || "Failed to load regional stock.");
      setErrors(loadErrors);
      setLoading(false);
      return;
    }

    // Bank operators & System Admins
    const [ovRes, reqRes, trfRes, predRes, notifRes, flRes] = await Promise.allSettled([
      getAnalyticsOverview(),
      getRequisitions(),
      getTransfers(),
      getDemandPredictions({ horizon_days: 7 }),
      getNotifications(),
      getFederatedRounds()
    ]);

    if (ovRes.status === "fulfilled") setOverview(ovRes.value);
    else loadErrors.push(ovRes.reason?.message || "Failed to load analytics overview.");
    if (reqRes.status === "fulfilled") setRequisitions(reqRes.value);
    else loadErrors.push(reqRes.reason?.message || "Failed to load requisitions.");
    if (trfRes.status === "fulfilled") setTransfers(trfRes.value);
    else loadErrors.push(trfRes.reason?.message || "Failed to load inter-bank transfers.");
    if (predRes.status === "fulfilled") setPredictions(predRes.value);
    else loadErrors.push(predRes.reason?.message || "Failed to load demand forecast.");
    if (notifRes.status === "fulfilled") setAlerts(notifRes.value);
    else loadErrors.push(notifRes.reason?.message || "Failed to load alerts.");
    if (flRes.status === "fulfilled") setFlStatus(flRes.value);
    else loadErrors.push(flRes.reason?.message || "Failed to load federated learning status.");

    setErrors(loadErrors);
    setLoading(false);
  }, [isDonor, isHospitalStaff]);

  useEffect(() => {
    loadDashboardData();
  }, [loadDashboardData]);

  if (loading) {
    return <LoadingSpinner fullHeight message="Loading live database telemetry..." />;
  }

  // Donor Portal View
  if (isDonor) {
    return (
      <div className="space-y-6">
        <div className="bg-gradient-to-r from-slate-900 via-slate-800 to-rose-950 p-6 rounded-2xl text-white shadow-lg flex flex-col sm:flex-row sm:items-center justify-between gap-4">
          <div>
            <h1 className="text-2xl font-black tracking-tight">
              Welcome, {user?.first_name || user?.username}
            </h1>
            <p className="text-sm text-slate-300 mt-1">
              Registered Blood Donor Portal &mdash; Live donation eligibility and upcoming community camps.
            </p>
          </div>
          <Link
            to="/donor-portal"
            className="inline-flex items-center gap-2 px-4 py-2 bg-rose-600 hover:bg-rose-700 text-white text-xs font-bold rounded-lg transition shrink-0"
          >
            Open Donor Portal
            <ArrowRight className="w-3.5 h-3.5" />
          </Link>
        </div>

        {errors.length > 0 && (
          <ErrorAlert message={errors.join(" | ")} onDismiss={() => setErrors([])} />
        )}

        <div className="bg-white rounded-2xl border border-slate-200 p-6 shadow-xs">
          <h3 className="text-base font-bold text-slate-900 flex items-center gap-2 mb-3">
            <HeartHandshake className="w-5 h-5 text-rose-600" />
            My Donor Record
          </h3>
          {donorProfile ? (
            <div className="grid grid-cols-2 md:grid-cols-4 gap-4 text-sm">
              <div>
                <span className="text-xs text-slate-400 uppercase font-bold block">Blood Group</span>
                <span className="font-black text-rose-700">
                  {donorProfile.blood_group_display || donorProfile.blood_group}
                </span>
              </div>
              <div>
                <span className="text-xs text-slate-400 uppercase font-bold block">Eligibility</span>
                <Badge variant={donorProfile.is_eligible ? "success" : "warning"}>
                  {donorProfile.is_eligible ? "Eligible to Donate" : "Deferred"}
                </Badge>
              </div>
              <div>
                <span className="text-xs text-slate-400 uppercase font-bold block">Last Donation</span>
                <span className="font-semibold text-slate-800">
                  {donorProfile.last_donation_date ? formatDate(donorProfile.last_donation_date) : "None yet"}
                </span>
              </div>
              <div>
                <span className="text-xs text-slate-400 uppercase font-bold block">Lifetime Donations</span>
                <span className="font-bold text-slate-900">{donorProfile.total_donations ?? 0}</span>
              </div>
            </div>
          ) : (
            <EmptyState
              title="No donor profile linked yet"
              description="Create your donor profile in the Donor Portal to track eligibility, view donation history, and request appointments."
              actionLabel="Create Donor Profile"
              onAction={() => navigate("/donor-portal")}
            />
          )}
        </div>

        <div className="bg-white rounded-2xl border border-slate-200 p-6 shadow-xs">
          <h3 className="text-base font-bold text-slate-900 flex items-center gap-2 mb-3">
            <Calendar className="w-5 h-5 text-indigo-600" />
            Upcoming Donation Camps ({camps.length})
          </h3>
          {camps.length === 0 ? (
            <EmptyState
              title="No donation camps scheduled"
              description="Check back later for community blood drives."
            />
          ) : (
            <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
              {camps.map((camp) => (
                <div key={camp.id} className="p-4 rounded-xl border border-slate-200 bg-slate-50">
                  <div className="font-bold text-sm text-slate-900">{camp.camp_name}</div>
                  <div className="text-xs text-slate-600 mt-1">{camp.location_address}</div>
                  <div className="text-xs text-slate-500 mt-1">
                    {camp.blood_bank_name} &bull; {camp.start_date} to {camp.end_date}
                  </div>
                </div>
              ))}
            </div>
          )}
        </div>
      </div>
    );
  }

  // Hospital Staff View
  if (isHospitalStaff) {
    const activeReqs = requisitions.filter(
      (r) => r.status !== "COMPLETED" && r.status !== "CANCELLED"
    );
    const codeRedCount = activeReqs.filter((r) => r.urgency === "EMERGENCY_CODE_RED").length;
    const totalRegionalAvailable = aggregates.reduce((sum, a) => sum + (a.available_units || 0), 0);

    return (
      <div className="space-y-6">
        <div className="bg-gradient-to-r from-slate-900 via-slate-800 to-rose-950 p-6 rounded-2xl text-white shadow-lg flex flex-col md:flex-row md:items-center justify-between gap-4">
          <div>
            <h1 className="text-2xl font-black tracking-tight">Hospital Clinical Dashboard</h1>
            <p className="text-sm text-slate-300 mt-1">
              {user?.hospital_name || "Hospital Account"} &mdash; Live requisitions and available stock summary.
            </p>
          </div>
          <div className="flex flex-wrap items-center gap-2">
            <Link
              to="/inventory"
              className="inline-flex items-center gap-2 px-4 py-2 bg-white/10 hover:bg-white/20 text-white text-xs font-bold rounded-lg border border-white/20 transition"
            >
              Check Availability
            </Link>
            <Link
              to="/requests"
              className="inline-flex items-center gap-2 px-4 py-2 bg-rose-600 hover:bg-rose-700 text-white text-xs font-bold rounded-lg transition"
            >
              Submit / Manage Requisitions
              <ArrowRight className="w-3.5 h-3.5" />
            </Link>
          </div>
        </div>

        {errors.length > 0 && (
          <ErrorAlert message={errors.join(" | ")} onDismiss={() => setErrors([])} />
        )}

        <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
          <StatCard
            title="Active Requisitions"
            value={activeReqs.length}
            icon={GitPullRequest}
            color="sky"
            subtext="Pending or allocated"
          />
          <StatCard
            title="Code Red Requests"
            value={codeRedCount}
            icon={AlertTriangle}
            color="rose"
            subtext="Emergency priority"
          />
          <StatCard
            title="Available Stock Units"
            value={totalRegionalAvailable}
            icon={Droplet}
            color="emerald"
            subtext="From live inventory aggregates"
          />
        </div>

        <div className="bg-white rounded-2xl border border-slate-200 p-5 shadow-xs">
          <h3 className="text-base font-bold text-slate-800 mb-3">
            Hospital Requisitions ({requisitions.length})
          </h3>
          {requisitions.length === 0 ? (
            <EmptyState
              title="No requisitions submitted yet"
              description="Submit a blood request from the Blood Requests page."
            />
          ) : (
            <div className="space-y-2.5">
              {requisitions.slice(0, 8).map((req) => (
                <div key={req.id} className="p-3 rounded-xl border border-slate-100 bg-slate-50 flex items-center justify-between text-xs">
                  <div>
                    <div className="font-bold text-slate-900">{req.requisition_number}</div>
                    <div className="text-slate-600">
                      Patient Token: {req.patient_token} &bull; Target: {req.target_blood_bank_name}
                    </div>
                  </div>
                  <div className="flex items-center gap-2">
                    <Badge urgency={req.urgency}>{req.urgency_display}</Badge>
                    <Badge status={req.status}>{req.status_display}</Badge>
                  </div>
                </div>
              ))}
            </div>
          )}
        </div>
      </div>
    );
  }

  // Bank Staff / Bank Admin / System Admin Telemetry Dashboard (100% live DB counts!)
  const totalUnits = overview?.total_units ?? 0;
  const availableUnits = overview?.total_available_units ?? 0;
  const safePct = totalUnits > 0 ? Math.round((availableUnits / totalUnits) * 100) : 0;
  const expiringUnits = overview?.units_expiring_48h ?? 0;
  const pendingRequests = overview?.pending_requisitions ?? 0;
  const codeRedRequests = overview?.code_red_requisitions ?? 0;
  const activeTransfers = overview?.active_transfers_in_transit ?? 0;
  const activeShortages = overview?.active_shortages ?? 0;
  const criticalAlerts = alerts.filter((a) => !a.is_resolved && a.severity === "CRITICAL");
  const breachedTransfers = transfers.filter((t) => t.dispatch?.is_cold_chain_breached).length;

  const inventoryByGroupData =
    predictions?.group_breakdown && predictions.group_breakdown.length > 0
      ? predictions.group_breakdown
      : (overview?.inventory_by_group || []).map((g) => ({
          blood_group: g.blood_group_display,
          supply: g.available_units,
          demand: 0
        }));

  const trendData = predictions?.trend_data || [];

  return (
    <div className="space-y-6">
      <div className="flex flex-col md:flex-row md:items-center justify-between gap-4 bg-gradient-to-r from-slate-900 via-slate-800 to-rose-950 p-6 rounded-2xl text-white shadow-lg">
        <div>
          <div className="inline-flex items-center gap-2 px-2.5 py-1 rounded-full text-xs font-semibold bg-rose-500/20 text-rose-300 border border-rose-500/30 mb-2">
            <Cpu className="w-3.5 h-3.5 text-rose-400" />
            <span>
              {flStatus
                ? `FL Grid: ${flStatus.current_round}/${flStatus.max_rounds} Rounds (${flStatus.server_status})`
                : "Federated Status Unavailable"}
            </span>
          </div>
          <h1 className="text-2xl font-black tracking-tight">Regional Blood Telemetry Dashboard</h1>
          <p className="text-sm text-slate-300 mt-1">
            Live database-backed inventory, requisitions, donations, shortages & inter-bank transfers.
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
          {isBankOperator && (
            <Link
              to="/sharing"
              className="flex items-center gap-2 px-4 py-2 bg-rose-600 hover:bg-rose-700 text-white text-xs font-bold rounded-lg shadow-md transition"
            >
              Launch Sharing DSS
              <ArrowRight className="w-3.5 h-3.5" />
            </Link>
          )}
        </div>
      </div>

      {errors.length > 0 && (
        <ErrorAlert
          title="One or more telemetry endpoints failed"
          message={errors.join(" | ")}
          onDismiss={() => setErrors([])}
        />
      )}

      {criticalAlerts.length > 0 && (
        <div className="p-4 rounded-xl bg-rose-50 border border-rose-200 flex flex-col md:flex-row items-start md:items-center justify-between gap-3 shadow-xs">
          <div className="flex items-center gap-3">
            <span className="p-2 rounded-lg bg-rose-600 text-white shrink-0">
              <AlertTriangle className="w-5 h-5" />
            </span>
            <div>
              <h4 className="text-sm font-bold text-rose-950">
                {criticalAlerts[0].title}
                {criticalAlerts.length > 1 ? ` (+${criticalAlerts.length - 1} more)` : ""}
              </h4>
              <p className="text-xs text-rose-800">{criticalAlerts[0].message}</p>
            </div>
          </div>
          <Link
            to="/notifications"
            className="shrink-0 px-3 py-1.5 bg-rose-600 hover:bg-rose-700 text-white text-xs font-bold rounded-lg transition"
          >
            Review Alerts
          </Link>
        </div>
      )}

      {/* KPI Cards — 100% real database counts */}
      <div className="grid grid-cols-2 md:grid-cols-3 lg:grid-cols-6 gap-4">
        <StatCard
          title="Active Units"
          value={totalUnits}
          icon={Droplet}
          color="rose"
          subtext={`${overview?.total_donations ?? 0} total donations`}
        />
        <StatCard
          title="Available Safe"
          value={availableUnits}
          icon={CheckCircle2}
          color="emerald"
          trend={totalUnits > 0 ? `${safePct}% Available` : "No stock"}
          trendType={availableUnits > 0 ? "positive" : "warning"}
          subtext={`${overview?.units_in_quarantine ?? 0} in quarantine`}
        />
        <StatCard
          title="Active Shortages"
          value={activeShortages}
          icon={AlertTriangle}
          color="amber"
          trend={`${overview?.critical_alerts ?? 0} Critical Alerts`}
          trendType={activeShortages > 0 ? "warning" : "positive"}
          subtext="Open shortage reports"
        />
        <StatCard
          title="Expiring <48h"
          value={expiringUnits}
          icon={Clock}
          color="amber"
          subtext={`${overview?.units_expired ?? 0} expired total`}
        />
        <StatCard
          title="Pending Requests"
          value={pendingRequests}
          icon={GitPullRequest}
          color="sky"
          trend={`${codeRedRequests} Code Red`}
          trendType={codeRedRequests > 0 ? "negative" : "positive"}
          subtext="Open requisitions"
        />
        <StatCard
          title="In-Transit Transfers"
          value={activeTransfers}
          icon={Truck}
          color="indigo"
          trend={breachedTransfers > 0 ? `${breachedTransfers} Breached` : "No breaches"}
          trendType={breachedTransfers > 0 ? "negative" : "positive"}
          subtext={`${overview?.pending_transfer_requests ?? 0} awaiting approval`}
        />
      </div>

      {/* Charts */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        <div className="bg-white p-5 rounded-2xl border border-slate-200 shadow-xs">
          <div className="flex items-center justify-between mb-4">
            <div>
              <h3 className="text-base font-bold text-slate-800">
                Blood Group Stock vs Forecast Demand
              </h3>
              <p className="text-xs text-slate-500">
                Live PostgreSQL available units vs 7-day forecast endpoint output
              </p>
            </div>
            <span className="text-xs font-semibold px-2 py-1 rounded-md bg-slate-100 text-slate-700">
              Units
            </span>
          </div>

          {inventoryByGroupData.length === 0 ? (
            <EmptyState
              title="No inventory breakdown available"
              description="Catalog blood units to populate stock comparisons."
            />
          ) : (
            <div className="h-64">
              <ResponsiveContainer width="100%" height="100%">
                <BarChart data={inventoryByGroupData} margin={{ top: 10, right: 10, left: -20, bottom: 0 }}>
                  <CartesianGrid strokeDasharray="3 3" stroke="#f1f5f9" />
                  <XAxis dataKey="blood_group" tick={{ fontSize: 11, fill: "#64748b" }} />
                  <YAxis tick={{ fontSize: 12, fill: "#64748b" }} />
                  <Tooltip
                    contentStyle={{ backgroundColor: "#0f172a", borderRadius: "8px", color: "#fff", border: "none" }}
                  />
                  <Legend wrapperStyle={{ fontSize: "12px", paddingTop: "8px" }} />
                  <Bar dataKey="supply" name="Available Stock" fill="#10b981" radius={[4, 4, 0, 0]} />
                  <Bar dataKey="demand" name="Predicted 7-Day Demand" fill="#f43f5e" radius={[4, 4, 0, 0]} />
                </BarChart>
              </ResponsiveContainer>
            </div>
          )}
        </div>

        <div className="bg-white p-5 rounded-2xl border border-slate-200 shadow-xs">
          <div className="flex items-center justify-between mb-4">
            <div>
              <h3 className="text-base font-bold text-slate-800">
                Demand Forecast Curve
              </h3>
              <p className="text-xs text-slate-500">
                {predictions?.summary?.primary_model || "Configured demand prediction endpoint"}
              </p>
            </div>
            <Link
              to="/prediction"
              className="text-xs font-semibold text-rose-600 hover:text-rose-700 flex items-center gap-1"
            >
              View Forecasts <ArrowRight className="w-3.5 h-3.5" />
            </Link>
          </div>

          {trendData.length === 0 ? (
            <EmptyState
              title="Forecast data unavailable"
              description="Demand predictions could not be loaded from the backend."
            />
          ) : (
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
                  <Area type="monotone" dataKey="fedavg_lstm" name="FedAvg LSTM" stroke="#e11d48" strokeWidth={2} fillOpacity={1} fill="url(#colorLstm)" />
                  <Area type="monotone" dataKey="xgboost" name="XGBoost" stroke="#3b82f6" strokeWidth={2} strokeDasharray="4 4" fillOpacity={1} fill="url(#colorActual)" />
                </AreaChart>
              </ResponsiveContainer>
            </div>
          )}
        </div>
      </div>

      {/* Operational Grids */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        <div className="bg-white rounded-2xl border border-slate-200 p-5 shadow-xs">
          <div className="flex items-center justify-between mb-4">
            <div>
              <h3 className="text-base font-bold text-slate-800">Clinical Requisitions</h3>
              <p className="text-xs text-slate-500">Live hospital transfusion requests</p>
            </div>
            <Link
              to="/requests"
              className="text-xs font-semibold text-rose-600 hover:text-rose-700 flex items-center gap-1"
            >
              View All ({requisitions.length}) <ArrowRight className="w-3.5 h-3.5" />
            </Link>
          </div>

          {requisitions.length === 0 ? (
            <EmptyState title="No requisitions" description="No hospital requisitions found in your scope." />
          ) : (
            <div className="space-y-3">
              {requisitions.slice(0, 5).map((req) => (
                <div
                  key={req.id}
                  className="p-3.5 rounded-xl border border-slate-100 bg-slate-50 hover:bg-slate-100/80 transition flex items-center justify-between gap-3"
                >
                  <div className="space-y-1">
                    <div className="flex items-center gap-2">
                      <span className="font-bold text-xs text-slate-800">{req.requisition_number}</span>
                      <Badge urgency={req.urgency}>{req.urgency_display}</Badge>
                    </div>
                    <p className="text-xs text-slate-600 font-medium">
                      {req.hospital_name} &bull; Token: <span className="font-semibold text-slate-800">{req.patient_token}</span>
                    </p>
                  </div>

                  <div className="text-right shrink-0">
                    <Badge status={req.status}>{req.status_display}</Badge>
                    <div className="mt-2">
                      <Link
                        to="/requests"
                        className="px-2.5 py-1 text-xs font-semibold text-rose-600 bg-rose-50 border border-rose-200 rounded-md hover:bg-rose-100 transition"
                      >
                        Manage
                      </Link>
                    </div>
                  </div>
                </div>
              ))}
            </div>
          )}
        </div>

        <div className="bg-white rounded-2xl border border-slate-200 p-5 shadow-xs">
          <div className="flex items-center justify-between mb-4">
            <div>
              <h3 className="text-base font-bold text-slate-800">Inter-Bank Transfers</h3>
              <p className="text-xs text-slate-500">Live transfer orders & cold-chain status</p>
            </div>
            <Link
              to="/transfers"
              className="text-xs font-semibold text-rose-600 hover:text-rose-700 flex items-center gap-1"
            >
              Track Fleet ({transfers.length}) <ArrowRight className="w-3.5 h-3.5" />
            </Link>
          </div>

          {transfers.length === 0 ? (
            <EmptyState title="No inter-bank transfers" description="Initiate a transfer from Inter-Bank Sharing." />
          ) : (
            <div className="space-y-3">
              {transfers.slice(0, 5).map((trf) => {
                const isBreached = Boolean(trf.dispatch?.is_cold_chain_breached);
                return (
                  <div
                    key={trf.id}
                    className="p-3.5 rounded-xl border border-slate-100 bg-slate-50 hover:bg-slate-100/80 transition flex items-center justify-between gap-3"
                  >
                    <div className="space-y-1">
                      <div className="flex items-center gap-2">
                        <span className="font-bold text-xs text-slate-800">{trf.transfer_number}</span>
                        <Badge status={trf.status}>{trf.status_display}</Badge>
                      </div>
                      <p className="text-xs text-slate-700">
                        <span className="font-semibold">{trf.supplying_bank_name}</span> &rarr;{" "}
                        <span className="font-semibold">{trf.requesting_bank_name}</span>
                      </p>
                      <p className="text-[11px] text-slate-500">
                        {trf.units_approved || trf.units_requested} Units of{" "}
                        <span className="font-bold text-rose-600">{trf.blood_group_display}</span> ({trf.component_name})
                      </p>
                    </div>

                    <div className="text-right shrink-0">
                      <div className="text-xs font-bold text-slate-800">
                        {trf.dispatch?.dispatch_temperature !== undefined
                          ? `${trf.dispatch.dispatch_temperature}°C`
                          : "Pending"}
                      </div>
                      <div className={`text-[10px] font-semibold ${isBreached ? "text-rose-600" : trf.dispatch ? "text-emerald-600" : "text-slate-500"}`}>
                        {isBreached ? "Thermal Breach" : trf.dispatch ? "Cold-Chain OK" : "Not Dispatched"}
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
                );
              })}
            </div>
          )}
        </div>
      </div>

      <div className="p-3 rounded-xl bg-amber-50 border border-amber-200 text-xs text-amber-900">
        <span className="font-bold">Clinical Decision Support Notice:</span> Forecast curves and inter-bank
        recommendations are non-autonomous decision support outputs. Authorized human verification and physical
        laboratory crossmatching remain mandatory before any patient transfusion.
      </div>
    </div>
  );
};
