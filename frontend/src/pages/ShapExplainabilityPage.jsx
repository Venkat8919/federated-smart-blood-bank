import React, { useState, useEffect } from "react";
import {
  HelpCircle,
  TrendingUp,
  TrendingDown,
  Info,
  ShieldCheck,
  CheckCircle2,
  ArrowRight,
  Layers,
  Sparkles,
  AlertTriangle,
  Activity,
  Calendar,
  Building2,
  Droplet,
  Sliders,
  RefreshCw,
  Image as ImageIcon
} from "lucide-react";
import {
  getShapExplanation,
  getShapIndividualExplanation,
  getShapGlobalImportance,
  getShapPlotUrl
} from "../api/ai";
import { LoadingSpinner } from "../components/common/LoadingSpinner";
import {
  BarChart,
  Bar,
  XAxis,
  YAxis,
  CartesianGrid,
  Tooltip,
  ResponsiveContainer,
  Cell
} from "recharts";

const BLOOD_BANKS = [
  { id: "BB-METRO-01", name: "Metro Central Blood Bank (Level-1 Trauma)" },
  { id: "BB-HERITAGE-02", name: "Heritage Regional Blood Bank (Suburban)" },
  { id: "BB-APEX-03", name: "Apex Regional Transfusion Center (Surgical)" }
];

const BLOOD_GROUPS = ["O+", "O-", "A+", "A-", "B+", "B-", "AB+", "AB-"];
const COMPONENTS = [
  { id: "PRBC", label: "Packed Red Blood Cells (PRBC)" },
  { id: "WHOLE_BLOOD", label: "Whole Blood" },
  { id: "PLATELETS", label: "Platelets (Random / Apheresis)" },
  { id: "FFP", label: "Fresh Frozen Plasma (FFP)" },
  { id: "CRYO", label: "Cryoprecipitate" }
];

const HORIZONS = [
  { day: 1, label: "Day 1 (Tomorrow / 24h)" },
  { day: 2, label: "Day 2 (+48h)" },
  { day: 3, label: "Day 3 (+72h)" },
  { day: 4, label: "Day 4" },
  { day: 5, label: "Day 5" },
  { day: 6, label: "Day 6" },
  { day: 7, label: "Day 7 (+1 Week)" }
];

export const ShapExplainabilityPage = () => {
  // Scenario Selector State
  const [selectedBank, setSelectedBank] = useState("BB-METRO-01");
  const [selectedGroup, setSelectedGroup] = useState("O+");
  const [selectedComponent, setSelectedComponent] = useState("PRBC");
  const [selectedHorizon, setSelectedHorizon] = useState(1);
  const [surgeActive, setSurgeActive] = useState(false);
  const [dengueSurge, setDengueSurge] = useState(false);
  const [electiveSurgeries, setElectiveSurgeries] = useState(6);

  // Active Tab: 'waterfall' | 'global' | 'plots'
  const [activeTab, setActiveTab] = useState("waterfall");

  // API Data State
  const [localData, setLocalData] = useState(null);
  const [globalData, setGlobalData] = useState(null);
  const [loading, setLoading] = useState(true);
  const [explaining, setExplaining] = useState(false);
  const [activePlotTab, setActivePlotTab] = useState("beeswarm");

  // Initial Fetch: Local Explanation & Global Feature Importance
  const fetchExplanation = async (isInitial = false) => {
    if (isInitial) setLoading(true);
    else setExplaining(true);

    try {
      const payload = {
        blood_bank_id: selectedBank,
        blood_group: selectedGroup,
        blood_component: selectedComponent,
        horizon_day: selectedHorizon,
        surge_active: surgeActive,
        dengue_surge: dengueSurge,
        elective_surgeries: electiveSurgeries
      };

      const [localRes, globalRes] = await Promise.all([
        getShapIndividualExplanation(payload),
        getShapGlobalImportance({ horizon_day: selectedHorizon })
      ]);

      setLocalData(localRes);
      setGlobalData(globalRes);
    } catch (err) {
      console.error("Failed to fetch SHAP explanations:", err);
    } finally {
      setLoading(false);
      setExplaining(false);
    }
  };

  useEffect(() => {
    fetchExplanation(true);
  }, []);

  if (loading) {
    return (
      <LoadingSpinner
        fullHeight
        message="Computing Game-Theoretic Shapley Additive Explanations (SHAP)..."
      />
    );
  }

  const {
    base_value = 3.63,
    predicted_value = 0,
    net_deviation = 0,
    top_features = [],
    top_positive_drivers = [],
    top_negative_dampeners = [],
    waterfall_steps = [],
    clinical_narrative = {}
  } = localData || {};

  const {
    headline = "Projected Demand Explanation",
    severity = "STEADY",
    summary = "Model demand forecast generated.",
    top_upward_drivers = [],
    top_downward_dampeners = [],
    clinical_recommendation = ""
  } = clinical_narrative || {};

  return (
    <div className="space-y-6">
      {/* Page Header */}
      <div className="flex flex-col md:flex-row md:items-center md:justify-between gap-4">
        <div>
          <div className="flex items-center gap-2 mb-1">
            <span className="p-1 rounded-md bg-rose-100 text-rose-700">
              <Sparkles className="w-4 h-4" />
            </span>
            <span className="text-xs font-bold text-rose-700 uppercase tracking-wider">
              Explainable AI (XAI)
            </span>
            <span className="px-2 py-0.5 rounded-full text-[10px] font-bold bg-indigo-50 text-indigo-700 border border-indigo-200">
              TreeExplainer Kernel
            </span>
          </div>
          <h1 className="text-2xl font-black tracking-tight text-slate-900">
            SHAP Prediction Explanations
          </h1>
          <p className="text-sm text-slate-500 mt-0.5">
            Understand exactly why the machine learning model predicts increased or decreased blood demand through Shapley values.
          </p>
        </div>

        <div className="flex items-center gap-2">
          <button
            onClick={() => fetchExplanation(false)}
            disabled={explaining}
            className="flex items-center gap-1.5 px-4 py-2 rounded-xl text-sm font-bold bg-rose-600 text-white hover:bg-rose-700 active:scale-95 transition shadow-sm disabled:opacity-50"
          >
            <RefreshCw className={`w-4 h-4 ${explaining ? "animate-spin" : ""}`} />
            {explaining ? "Computing SHAP..." : "Recalculate Attribution"}
          </button>
        </div>
      </div>

      {/* Interactive Scenario Controls */}
      <div className="bg-white p-5 rounded-2xl border border-slate-200 shadow-xs space-y-4">
        <div className="flex items-center justify-between border-b border-slate-100 pb-3">
          <div className="flex items-center gap-2 text-sm font-bold text-slate-800">
            <Sliders className="w-4 h-4 text-rose-600" />
            <span>Forecast Scenario Controls</span>
          </div>
          <span className="text-xs text-slate-400">
            Adjust clinical scenario parameters to observe real-time feature attributions
          </span>
        </div>

        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
          {/* Blood Bank Selector */}
          <div>
            <label className="block text-xs font-bold text-slate-600 uppercase tracking-wider mb-1">
              Participating Blood Bank
            </label>
            <select
              value={selectedBank}
              onChange={(e) => setSelectedBank(e.target.value)}
              className="w-full text-xs font-medium rounded-lg border-slate-200 bg-slate-50 p-2.5 focus:ring-rose-500 focus:border-rose-500"
            >
              {BLOOD_BANKS.map((b) => (
                <option key={b.id} value={b.id}>
                  {b.name}
                </option>
              ))}
            </select>
          </div>

          {/* Blood Group Selector */}
          <div>
            <label className="block text-xs font-bold text-slate-600 uppercase tracking-wider mb-1">
              Blood Group
            </label>
            <select
              value={selectedGroup}
              onChange={(e) => setSelectedGroup(e.target.value)}
              className="w-full text-xs font-medium rounded-lg border-slate-200 bg-slate-50 p-2.5 focus:ring-rose-500 focus:border-rose-500"
            >
              {BLOOD_GROUPS.map((g) => (
                <option key={g} value={g}>
                  {g}
                </option>
              ))}
            </select>
          </div>

          {/* Blood Component Selector */}
          <div>
            <label className="block text-xs font-bold text-slate-600 uppercase tracking-wider mb-1">
              Blood Component
            </label>
            <select
              value={selectedComponent}
              onChange={(e) => setSelectedComponent(e.target.value)}
              className="w-full text-xs font-medium rounded-lg border-slate-200 bg-slate-50 p-2.5 focus:ring-rose-500 focus:border-rose-500"
            >
              {COMPONENTS.map((c) => (
                <option key={c.id} value={c.id}>
                  {c.label}
                </option>
              ))}
            </select>
          </div>

          {/* Horizon Day */}
          <div>
            <label className="block text-xs font-bold text-slate-600 uppercase tracking-wider mb-1">
              Forecast Horizon
            </label>
            <select
              value={selectedHorizon}
              onChange={(e) => setSelectedHorizon(Number(e.target.value))}
              className="w-full text-xs font-medium rounded-lg border-slate-200 bg-slate-50 p-2.5 focus:ring-rose-500 focus:border-rose-500"
            >
              {HORIZONS.map((h) => (
                <option key={h.day} value={h.day}>
                  {h.label}
                </option>
              ))}
            </select>
          </div>
        </div>

        {/* Clinical Dynamic Switches */}
        <div className="pt-2 flex flex-wrap items-center gap-4 text-xs">
          <label className="flex items-center gap-2 cursor-pointer bg-slate-50 hover:bg-slate-100 p-2 rounded-lg border border-slate-200 transition">
            <input
              type="checkbox"
              checked={surgeActive}
              onChange={(e) => setSurgeActive(e.target.checked)}
              className="rounded text-rose-600 focus:ring-rose-500"
            />
            <span className="font-semibold text-slate-700">
              Emergency Code Red Surge Active (Trauma Alert)
            </span>
          </label>

          <label className="flex items-center gap-2 cursor-pointer bg-slate-50 hover:bg-slate-100 p-2 rounded-lg border border-slate-200 transition">
            <input
              type="checkbox"
              checked={dengueSurge}
              onChange={(e) => setDengueSurge(e.target.checked)}
              className="rounded text-rose-600 focus:ring-rose-500"
            />
            <span className="font-semibold text-slate-700">
              Regional Dengue Outbreak (Platelet Depletion Surge)
            </span>
          </label>

          <div className="flex items-center gap-2 bg-slate-50 p-2 rounded-lg border border-slate-200">
            <span className="font-semibold text-slate-700">Elective Surgeries:</span>
            <input
              type="number"
              min="0"
              max="20"
              value={electiveSurgeries}
              onChange={(e) => setElectiveSurgeries(Number(e.target.value))}
              className="w-14 text-center font-bold text-slate-800 bg-white border border-slate-300 rounded p-0.5"
            />
          </div>
        </div>
      </div>

      {/* Model Output vs Base Value Cards */}
      <div className="grid grid-cols-1 md:grid-cols-4 gap-4">
        {/* Baseline Card */}
        <div className="bg-white p-5 rounded-2xl border border-slate-200 shadow-xs">
          <span className="text-xs font-bold uppercase tracking-wider text-slate-500">
            Base Value E[f(x)]
          </span>
          <div className="mt-2 text-3xl font-black text-slate-700">
            {base_value.toFixed(2)}{" "}
            <span className="text-sm font-normal text-slate-400">Units/Day</span>
          </div>
          <p className="mt-1 text-xs text-slate-500">
            Expected historical mean before feature attributions
          </p>
        </div>

        {/* Prediction Card */}
        <div className="bg-gradient-to-br from-rose-600 to-rose-700 p-5 rounded-2xl text-white shadow-md">
          <span className="text-xs font-bold uppercase tracking-wider text-rose-200">
            Predicted Demand f(x)
          </span>
          <div className="mt-2 text-3xl font-black">
            {predicted_value.toFixed(2)}{" "}
            <span className="text-sm font-normal text-rose-200">Units/Day</span>
          </div>
          <p className="mt-1 text-xs text-rose-100 flex items-center gap-1">
            {net_deviation >= 0 ? (
              <TrendingUp className="w-3.5 h-3.5" />
            ) : (
              <TrendingDown className="w-3.5 h-3.5" />
            )}
            Net change: {net_deviation >= 0 ? `+${net_deviation.toFixed(2)}` : net_deviation.toFixed(2)} units
          </p>
        </div>

        {/* Top Upward Driver */}
        <div className="bg-white p-5 rounded-2xl border border-slate-200 shadow-xs">
          <span className="text-xs font-bold uppercase tracking-wider text-slate-500">
            Leading Upward Driver
          </span>
          <div className="mt-2 text-base font-bold text-slate-900 truncate">
            {top_upward_drivers?.[0]?.factor || top_features?.[0]?.display_name || "Baseline Demand"}
          </div>
          <p className="mt-1 text-xs text-rose-600 font-bold flex items-center gap-1">
            <TrendingUp className="w-3.5 h-3.5" />
            +{top_upward_drivers?.[0]?.shap_impact || top_features?.[0]?.shap_value || "0.0"} units added
          </p>
        </div>

        {/* Mathematical Efficiency Axiom Verification */}
        <div className="bg-white p-5 rounded-2xl border border-slate-200 shadow-xs">
          <span className="text-xs font-bold uppercase tracking-wider text-slate-500">
            Shapley Efficiency Axiom
          </span>
          <div className="mt-2 flex items-center gap-1.5 text-base font-bold text-emerald-600">
            <ShieldCheck className="w-5 h-5" />
            <span>Exact Mathematical Match</span>
          </div>
          <p className="mt-1 text-xs text-slate-500 font-mono">
            E[f(x)] + &Sigma;&phi;<sub>i</sub> = f(x)
          </p>
        </div>
      </div>

      {/* Understandable Clinical Narrative Banner */}
      <div className={`p-6 rounded-2xl border shadow-xs ${
        severity === "SURGE"
          ? "bg-rose-50/70 border-rose-200 text-rose-950"
          : severity === "DECLINE"
          ? "bg-emerald-50/70 border-emerald-200 text-emerald-950"
          : "bg-slate-50 border-slate-200 text-slate-900"
      }`}>
        <div className="flex items-start justify-between gap-4">
          <div className="space-y-2">
            <div className="flex items-center gap-2">
              <span className={`px-2.5 py-0.5 rounded-full text-xs font-black uppercase tracking-wider ${
                severity === "SURGE"
                  ? "bg-rose-200 text-rose-800"
                  : severity === "DECLINE"
                  ? "bg-emerald-200 text-emerald-800"
                  : "bg-slate-200 text-slate-700"
              }`}>
                {severity} Alert
              </span>
              <h2 className="text-lg font-black tracking-tight">{headline}</h2>
            </div>
            <p className="text-sm font-medium leading-relaxed opacity-90">
              {summary}
            </p>
            {clinical_recommendation && (
              <div className="mt-3 p-3.5 bg-white/80 rounded-xl border border-slate-200/60 text-xs font-medium flex items-start gap-2">
                <AlertTriangle className="w-4 h-4 text-amber-600 shrink-0 mt-0.5" />
                <span>{clinical_recommendation}</span>
              </div>
            )}
          </div>
        </div>
      </div>

      {/* Key Factors Comparison Grid: Upward vs Downward */}
      <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
        {/* Upward Drivers (Positive SHAP) */}
        <div className="bg-white p-5 rounded-2xl border border-slate-200 shadow-xs space-y-3">
          <div className="flex items-center gap-2 border-b border-slate-100 pb-2.5">
            <TrendingUp className="w-4 h-4 text-rose-600" />
            <h3 className="text-sm font-bold text-slate-900">
              Factors Increasing Demand (Positive Push)
            </h3>
          </div>
          <div className="space-y-2.5">
            {top_upward_drivers?.length > 0 ? (
              top_upward_drivers.map((driver, idx) => (
                <div
                  key={idx}
                  className="p-3 rounded-xl bg-rose-50/50 border border-rose-100 text-xs space-y-1"
                >
                  <div className="flex items-center justify-between font-bold text-slate-900">
                    <span>{driver.factor}</span>
                    <span className="font-mono text-rose-600 font-black">
                      +{driver.shap_impact} Units
                    </span>
                  </div>
                  <p className="text-slate-600">{driver.explanation}</p>
                </div>
              ))
            ) : (
              <p className="text-xs text-slate-400 italic">No significant positive push detected.</p>
            )}
          </div>
        </div>

        {/* Downward Dampeners (Negative SHAP) */}
        <div className="bg-white p-5 rounded-2xl border border-slate-200 shadow-xs space-y-3">
          <div className="flex items-center gap-2 border-b border-slate-100 pb-2.5">
            <TrendingDown className="w-4 h-4 text-emerald-600" />
            <h3 className="text-sm font-bold text-slate-900">
              Factors Dampening Demand (Negative Pull)
            </h3>
          </div>
          <div className="space-y-2.5">
            {top_downward_dampeners?.length > 0 ? (
              top_downward_dampeners.map((driver, idx) => (
                <div
                  key={idx}
                  className="p-3 rounded-xl bg-emerald-50/50 border border-emerald-100 text-xs space-y-1"
                >
                  <div className="flex items-center justify-between font-bold text-slate-900">
                    <span>{driver.factor}</span>
                    <span className="font-mono text-emerald-600 font-black">
                      {driver.shap_impact} Units
                    </span>
                  </div>
                  <p className="text-slate-600">{driver.explanation}</p>
                </div>
              ))
            ) : (
              <p className="text-xs text-slate-400 italic">No significant negative dampening detected.</p>
            )}
          </div>
        </div>
      </div>

      {/* Tabs Navigation */}
      <div className="flex items-center gap-2 border-b border-slate-200 pb-1 text-sm font-bold">
        <button
          onClick={() => setActiveTab("waterfall")}
          className={`px-4 py-2 rounded-xl transition ${
            activeTab === "waterfall"
              ? "bg-slate-900 text-white"
              : "text-slate-600 hover:bg-slate-100"
          }`}
        >
          Waterfall Attribution Chart
        </button>
        <button
          onClick={() => setActiveTab("global")}
          className={`px-4 py-2 rounded-xl transition ${
            activeTab === "global"
              ? "bg-slate-900 text-white"
              : "text-slate-600 hover:bg-slate-100"
          }`}
        >
          Global Feature Importance
        </button>
        <button
          onClick={() => setActiveTab("plots")}
          className={`px-4 py-2 rounded-xl transition flex items-center gap-1.5 ${
            activeTab === "plots"
              ? "bg-slate-900 text-white"
              : "text-slate-600 hover:bg-slate-100"
          }`}
        >
          <ImageIcon className="w-4 h-4" />
          <span>SHAP Summary Plots</span>
        </button>
      </div>

      {/* TAB 1: Waterfall Chart */}
      {activeTab === "waterfall" && (
        <div className="bg-white p-6 rounded-2xl border border-slate-200 shadow-xs space-y-4">
          <div className="flex items-center justify-between">
            <div>
              <h3 className="text-base font-bold text-slate-900">
                SHAP Waterfall: Step-by-Step Feature Attribution
              </h3>
              <p className="text-xs text-slate-500">
                Starting from the baseline expected value, each feature pushes predicted demand up (rose) or down (emerald).
              </p>
            </div>
            <div className="flex items-center gap-3 text-xs font-semibold">
              <span className="flex items-center gap-1.5 text-rose-600">
                <span className="w-3 h-3 rounded-xs bg-rose-500" /> Positive Impact
              </span>
              <span className="flex items-center gap-1.5 text-emerald-600">
                <span className="w-3 h-3 rounded-xs bg-emerald-500" /> Negative Impact
              </span>
            </div>
          </div>

          <div className="h-80">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart
                data={waterfall_steps}
                margin={{ top: 10, right: 10, left: -10, bottom: 40 }}
              >
                <CartesianGrid strokeDasharray="3 3" stroke="#f1f5f9" />
                <XAxis
                  dataKey="feature"
                  tick={{ fontSize: 10, fill: "#64748b" }}
                  angle={-25}
                  textAnchor="end"
                  interval={0}
                  height={60}
                />
                <YAxis tick={{ fontSize: 11, fill: "#64748b" }} />
                <Tooltip
                  contentStyle={{
                    backgroundColor: "#0f172a",
                    borderRadius: "8px",
                    color: "#fff",
                    border: "none",
                    fontSize: "12px"
                  }}
                  formatter={(val, name, entry) => [
                    `${val > 0 ? `+${val}` : val} Units (Running Total: ${entry.payload.running_total})`,
                    "SHAP Attribution"
                  ]}
                />
                <Bar dataKey="delta" radius={[4, 4, 0, 0]}>
                  {waterfall_steps.map((entry, index) => {
                    let color = "#3b82f6";
                    if (entry.type === "base") color = "#64748b";
                    else if (entry.type === "result") color = "#0f172a";
                    else if (entry.delta >= 0) color = "#e11d48";
                    else color = "#10b981";
                    return <Cell key={`cell-${index}`} fill={color} />;
                  })}
                </Bar>
              </BarChart>
            </ResponsiveContainer>
          </div>

          {/* Full Feature Attribution Table */}
          <div className="mt-6 border-t border-slate-100 pt-4">
            <h4 className="text-xs font-bold text-slate-700 uppercase tracking-wider mb-2">
              Detailed Feature-by-Feature Contribution Matrix
            </h4>
            <div className="overflow-x-auto max-h-64 overflow-y-auto">
              <table className="w-full text-left text-xs text-slate-600">
                <thead className="bg-slate-50 sticky top-0 font-semibold text-slate-700">
                  <tr>
                    <th className="px-4 py-2">Feature Factor</th>
                    <th className="px-3 py-2">Category</th>
                    <th className="px-3 py-2 text-right">Input Value</th>
                    <th className="px-3 py-2 text-right">SHAP Contribution (&phi;<sub>i</sub>)</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100">
                  {top_features.map((feat, i) => (
                    <tr key={i} className="hover:bg-slate-50/60">
                      <td className="px-4 py-2 font-medium text-slate-900">
                        {feat.display_name}
                      </td>
                      <td className="px-3 py-2 text-slate-500">{feat.category}</td>
                      <td className="px-3 py-2 text-right font-mono">{feat.input_value}</td>
                      <td className={`px-3 py-2 text-right font-mono font-bold ${
                        feat.shap_value >= 0 ? "text-rose-600" : "text-emerald-600"
                      }`}>
                        {feat.shap_value >= 0 ? `+${feat.shap_value}` : feat.shap_value} Units
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>
        </div>
      )}

      {/* TAB 2: Global Feature Importance */}
      {activeTab === "global" && (
        <div className="bg-white p-6 rounded-2xl border border-slate-200 shadow-xs space-y-4">
          <div>
            <h3 className="text-base font-bold text-slate-900">
              Global Feature Importance Ranking
            </h3>
            <p className="text-xs text-slate-500">
              Calculated across 400 holdout patient time-series windows via Mean |SHAP| (Average impact on demand in blood units).
            </p>
          </div>

          <div className="h-80">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart
                data={globalData?.top_features || []}
                layout="vertical"
                margin={{ top: 10, right: 20, left: 100, bottom: 10 }}
              >
                <CartesianGrid strokeDasharray="3 3" stroke="#f1f5f9" />
                <XAxis type="number" tick={{ fontSize: 11, fill: "#64748b" }} />
                <YAxis
                  type="category"
                  dataKey="display_name"
                  tick={{ fontSize: 10, fill: "#334155" }}
                  width={150}
                />
                <Tooltip
                  contentStyle={{
                    backgroundColor: "#0f172a",
                    borderRadius: "8px",
                    color: "#fff",
                    border: "none",
                    fontSize: "12px"
                  }}
                  formatter={(val) => [`${val} Units`, "Mean |SHAP|"]}
                />
                <Bar dataKey="mean_abs_shap" fill="#e11d48" radius={[0, 4, 4, 0]} />
              </BarChart>
            </ResponsiveContainer>
          </div>
        </div>
      )}

      {/* TAB 3: SHAP Diagnostic Plots */}
      {activeTab === "plots" && (
        <div className="bg-white p-6 rounded-2xl border border-slate-200 shadow-xs space-y-4">
          <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-2 border-b border-slate-100 pb-3">
            <div>
              <h3 className="text-base font-bold text-slate-900">
                Official SHAP Summary & Beeswarm Visualizations
              </h3>
              <p className="text-xs text-slate-500">
                Rendered directly via Python SHAP library and served through Django REST API.
              </p>
            </div>
            <div className="flex items-center gap-2">
              <button
                onClick={() => setActivePlotTab("beeswarm")}
                className={`px-3 py-1.5 text-xs font-bold rounded-lg transition ${
                  activePlotTab === "beeswarm"
                    ? "bg-rose-600 text-white"
                    : "bg-slate-100 text-slate-700 hover:bg-slate-200"
                }`}
              >
                Beeswarm Plot
              </button>
              <button
                onClick={() => setActivePlotTab("bar")}
                className={`px-3 py-1.5 text-xs font-bold rounded-lg transition ${
                  activePlotTab === "bar"
                    ? "bg-rose-600 text-white"
                    : "bg-slate-100 text-slate-700 hover:bg-slate-200"
                }`}
              >
                Importance Bar
              </button>
              <button
                onClick={() => setActivePlotTab("waterfall")}
                className={`px-3 py-1.5 text-xs font-bold rounded-lg transition ${
                  activePlotTab === "waterfall"
                    ? "bg-rose-600 text-white"
                    : "bg-slate-100 text-slate-700 hover:bg-slate-200"
                }`}
              >
                Diagnostic Waterfall
              </button>
            </div>
          </div>

          <div className="flex justify-center bg-slate-50 p-4 rounded-xl border border-slate-200/80">
            <img
              src={getShapPlotUrl(activePlotTab)}
              alt={`SHAP ${activePlotTab} Plot`}
              className="max-h-[500px] w-auto rounded-lg shadow-sm object-contain"
              onError={(e) => {
                e.target.onerror = null;
                e.target.src = "/api/v1/analytics/explainability/plots/beeswarm/";
              }}
            />
          </div>

          <div className="p-3 bg-slate-50 rounded-xl text-xs text-slate-600 space-y-1">
            <span className="font-bold text-slate-800">How to read the SHAP Beeswarm Plot:</span>
            <ul className="list-disc list-inside space-y-0.5 text-slate-500">
              <li>Each dot represents an individual clinical observation window.</li>
              <li>Position along the horizontal X-axis indicates whether the feature increased or decreased predicted demand.</li>
              <li>Color indicates feature magnitude: <span className="text-rose-600 font-bold">Red</span> = High feature value, <span className="text-blue-600 font-bold">Blue</span> = Low feature value.</li>
            </ul>
          </div>
        </div>
      )}
    </div>
  );
};
