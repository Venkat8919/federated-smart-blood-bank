import React, { useState, useEffect, useCallback } from "react";
import { useSearchParams } from "react-router-dom";
import {
  TrendingUp,
  TrendingDown,
  ShieldCheck,
  ShieldAlert,
  Sparkles,
  AlertTriangle,
  Sliders,
  RefreshCw,
  Image as ImageIcon
} from "lucide-react";
import {
  getShapIndividualExplanation,
  getShapGlobalImportance,
  fetchShapPlotBlobUrl
} from "../api/ai";
import { LoadingSpinner } from "../components/common/LoadingSpinner";
import { ErrorAlert } from "../components/common/ErrorAlert";
import { EmptyState } from "../components/common/EmptyState";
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

const normalizeBloodGroup = (raw) => {
  if (!raw) return "O+";
  const mapped = {
    O_POSITIVE: "O+",
    O_NEGATIVE: "O-",
    A_POSITIVE: "A+",
    A_NEGATIVE: "A-",
    B_POSITIVE: "B+",
    B_NEGATIVE: "B-",
    AB_POSITIVE: "AB+",
    AB_NEGATIVE: "AB-"
  };
  const upper = raw.trim().toUpperCase();
  if (mapped[upper]) return mapped[upper];
  return BLOOD_GROUPS.includes(raw.trim()) ? raw.trim() : "O+";
};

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
  const [searchParams] = useSearchParams();
  const initialGroup = normalizeBloodGroup(searchParams.get("group"));

  // Scenario Selector State
  const [selectedBank, setSelectedBank] = useState("BB-METRO-01");
  const [selectedGroup, setSelectedGroup] = useState(initialGroup);
  const [selectedComponent, setSelectedComponent] = useState("PRBC");
  const [selectedHorizon, setSelectedHorizon] = useState(1);
  const [selectedModel, setSelectedModel] = useState("xgboost");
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
  const [error, setError] = useState(null);

  // Protected JWT Plot State (never uses public image URLs)
  const [activePlotTab, setActivePlotTab] = useState("beeswarm");
  const [plotBlobUrl, setPlotBlobUrl] = useState(null);
  const [plotLoading, setPlotLoading] = useState(false);
  const [plotError, setPlotError] = useState(null);

  const fetchExplanation = useCallback(async (isInitial = false, overrideGroup = null) => {
    if (isInitial) setLoading(true);
    else setExplaining(true);
    setError(null);

    try {
      const payload = {
        blood_bank_id: selectedBank,
        blood_group: overrideGroup || selectedGroup,
        blood_component: selectedComponent,
        horizon_day: selectedHorizon,
        model_type: selectedModel,
        surge_active: surgeActive,
        dengue_surge: dengueSurge,
        elective_surgeries: electiveSurgeries
      };

      const [localRes, globalRes] = await Promise.all([
        getShapIndividualExplanation(payload),
        getShapGlobalImportance({
          horizon_day: selectedHorizon,
          model_type: selectedModel
        })
      ]);

      setLocalData(localRes);
      setGlobalData(globalRes);
    } catch (err) {
      setError(err.message || "Failed to fetch SHAP explanations.");
    } finally {
      setLoading(false);
      setExplaining(false);
    }
  }, [
    selectedBank,
    selectedGroup,
    selectedComponent,
    selectedHorizon,
    selectedModel,
    surgeActive,
    dengueSurge,
    electiveSurgeries
  ]);

  useEffect(() => {
    fetchExplanation(true, initialGroup);
    // Run once on initial mount with query-param blood group
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  // Load authenticated diagnostic PNG via Bearer JWT blob URL whenever plots tab is active
  useEffect(() => {
    if (activeTab !== "plots") return undefined;

    let cancelled = false;
    let currentUrl = null;
    setPlotLoading(true);
    setPlotError(null);

    fetchShapPlotBlobUrl(activePlotTab)
      .then((blobUrl) => {
        if (cancelled) {
          URL.revokeObjectURL(blobUrl);
          return;
        }
        currentUrl = blobUrl;
        setPlotBlobUrl((prev) => {
          if (prev) URL.revokeObjectURL(prev);
          return blobUrl;
        });
      })
      .catch((err) => {
        if (!cancelled) {
          setPlotBlobUrl((prev) => {
            if (prev) URL.revokeObjectURL(prev);
            return null;
          });
          setPlotError(err.message || "Failed to load protected SHAP plot.");
        }
      })
      .finally(() => {
        if (!cancelled) setPlotLoading(false);
      });

    return () => {
      cancelled = true;
      if (currentUrl) URL.revokeObjectURL(currentUrl);
    };
  }, [activeTab, activePlotTab]);

  if (loading) {
    return (
      <LoadingSpinner
        fullHeight
        message="Computing Shapley Additive Explanations (SHAP)..."
      />
    );
  }

  const baseValue = localData?.base_value;
  const predictedValue = localData?.predicted_value;
  const netDeviation = localData?.net_deviation;
  const efficiencyVerified = localData?.efficiency_axiom_verified;
  const efficiencyError = localData?.efficiency_error;
  const relativeEfficiencyError = localData?.relative_efficiency_error;
  const integrationSteps = localData?.integration_steps;
  const quadratureMethod = localData?.quadrature_method;
  const isIG = localData?.explainer_type === "INTEGRATED_GRADIENTS";
  const topFeatures = localData?.top_features || [];
  const waterfallSteps = localData?.waterfall_steps || [];
  const clinicalNarrative = localData?.clinical_narrative || {};
  const {
    headline = "No Explanation Loaded",
    severity = "STEADY",
    summary = "",
    top_upward_drivers = [],
    top_downward_dampeners = [],
    clinical_recommendation = ""
  } = clinicalNarrative;

  const fmtVal = (val, digits = 2) =>
    val !== null && val !== undefined && !Number.isNaN(Number(val))
      ? Number(val).toFixed(digits)
      : "N/A";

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
              {localData?.explainer_type || (selectedModel === "xgboost" ? "TREE_EXPLAINER" : "INTEGRATED_GRADIENTS")}
            </span>
          </div>
          <h1 className="text-2xl font-black tracking-tight text-slate-900">
            SHAP Prediction Explanations
          </h1>
          <p className="text-sm text-slate-500 mt-0.5">
            Feature attribution insights returned by the authenticated SHAP explainability endpoints.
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

      {/* Non-autonomous DSS disclaimer */}
      <div className="p-3.5 rounded-xl bg-amber-50 border border-amber-200 text-amber-900 flex items-start gap-2.5 text-xs">
        <ShieldAlert className="w-4 h-4 text-amber-600 shrink-0 mt-0.5" />
        <span>
          <strong>Decision-Support Notice:</strong> SHAP attributions explain model behavior to support human clinical review. Diagnostic plots are fetched strictly through JWT-authenticated API requests and never exposed publicly.
        </span>
      </div>

      <ErrorAlert message={error} onDismiss={() => setError(null)} />

      {/* Interactive Scenario Controls */}
      <div className="bg-white p-5 rounded-2xl border border-slate-200 shadow-xs space-y-4">
        <div className="flex items-center justify-between border-b border-slate-100 pb-3 flex-wrap gap-2">
          <div className="flex items-center gap-2 text-sm font-bold text-slate-800">
            <Sliders className="w-4 h-4 text-rose-600" />
            <span>Forecast Scenario Controls</span>
          </div>
          <span className="text-xs text-slate-400">
            Adjust scenario parameters and click &ldquo;Recalculate Attribution&rdquo;
          </span>
        </div>

        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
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
            <span className="font-semibold text-slate-700">Explained Model:</span>
            <select
              value={selectedModel}
              onChange={(e) => setSelectedModel(e.target.value)}
              className="font-bold text-slate-800 bg-white border border-slate-300 rounded px-2 py-0.5"
            >
              <option value="xgboost">XGBoost (SHAP TreeExplainer)</option>
              <option value="fedavg_lstm">FedAvg Global LSTM (Integrated Gradients)</option>
              <option value="lstm">Centralized LSTM (Integrated Gradients)</option>
            </select>
          </div>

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
        <div className="bg-white p-5 rounded-2xl border border-slate-200 shadow-xs">
          <span className="text-xs font-bold uppercase tracking-wider text-slate-500">
            {isIG ? "Baseline f(x₀)" : "Base Value E[f(x)]"}
          </span>
          <div className="mt-2 text-3xl font-black text-slate-700">
            {fmtVal(baseValue)}{" "}
            {baseValue !== null && baseValue !== undefined && (
              <span className="text-sm font-normal text-slate-400">Units/Day</span>
            )}
          </div>
          <p className="mt-1 text-xs text-slate-500">
            {isIG
              ? "Training-mean continuous baseline before path integration"
              : "Expected historical mean before feature attributions"}
          </p>
        </div>

        <div className="bg-gradient-to-br from-rose-600 to-rose-700 p-5 rounded-2xl text-white shadow-md">
          <span className="text-xs font-bold uppercase tracking-wider text-rose-200">
            Predicted Demand f(x)
          </span>
          <div className="mt-2 text-3xl font-black">
            {fmtVal(predictedValue)}{" "}
            {predictedValue !== null && predictedValue !== undefined && (
              <span className="text-sm font-normal text-rose-200">Units/Day</span>
            )}
          </div>
          <p className="mt-1 text-xs text-rose-100 flex items-center gap-1">
            {netDeviation !== null && netDeviation !== undefined ? (
              <>
                {netDeviation >= 0 ? (
                  <TrendingUp className="w-3.5 h-3.5" />
                ) : (
                  <TrendingDown className="w-3.5 h-3.5" />
                )}
                Net change: {netDeviation >= 0 ? `+${fmtVal(netDeviation)}` : fmtVal(netDeviation)} units
              </>
            ) : (
              "Net deviation: N/A"
            )}
          </p>
        </div>

        <div className="bg-white p-5 rounded-2xl border border-slate-200 shadow-xs">
          <span className="text-xs font-bold uppercase tracking-wider text-slate-500">
            Leading Upward Driver
          </span>
          <div className="mt-2 text-base font-bold text-slate-900 truncate">
            {top_upward_drivers?.[0]?.factor || topFeatures?.[0]?.display_name || "N/A"}
          </div>
          <p className="mt-1 text-xs text-rose-600 font-bold flex items-center gap-1">
            <TrendingUp className="w-3.5 h-3.5" />
            {top_upward_drivers?.[0]?.shap_impact !== undefined
              ? `+${top_upward_drivers[0].shap_impact} units added`
              : topFeatures?.[0]?.shap_value !== undefined
              ? `${topFeatures[0].shap_value >= 0 ? "+" : ""}${topFeatures[0].shap_value} units`
              : "No driver data"}
          </p>
        </div>

        <div className="bg-white p-5 rounded-2xl border border-slate-200 shadow-xs">
          <span className="text-xs font-bold uppercase tracking-wider text-slate-500">
            {isIG ? "IG Completeness Axiom" : "Shapley Efficiency Axiom"}
          </span>
          <div
            className={`mt-2 flex items-center gap-1.5 text-base font-bold ${
              efficiencyVerified === true ? "text-emerald-600" : "text-amber-600"
            }`}
          >
            {efficiencyVerified === true ? (
              <>
                <ShieldCheck className="w-5 h-5" />
                <span>Verified Match</span>
              </>
            ) : (
              <>
                <AlertTriangle className="w-5 h-5" />
                <span>Not Verified</span>
              </>
            )}
          </div>
          <p className="mt-1 text-xs text-slate-500 font-mono">
            {efficiencyError !== undefined && efficiencyError !== null
              ? `err=${Number(efficiencyError) < 1e-3 ? Number(efficiencyError).toExponential(2) : Number(efficiencyError).toFixed(4)} units`
              : isIG
              ? "ΣIG = f(x) − f(x₀)"
              : "E[f(x)] + Σφᵢ = f(x)"}
            {relativeEfficiencyError !== undefined && relativeEfficiencyError !== null && isIG
              ? ` (${(Number(relativeEfficiencyError) * 100).toFixed(2)}%)`
              : ""}
          </p>
          {isIG && integrationSteps && (
            <p className="mt-0.5 text-[10px] text-slate-400 font-mono">
              {quadratureMethod || "gauss_legendre"} · {integrationSteps} steps
            </p>
          )}
        </div>
      </div>

      {/* Understandable Clinical Narrative Banner */}
      {localData && (
        <div
          className={`p-6 rounded-2xl border shadow-xs ${
            severity === "SURGE"
              ? "bg-rose-50/70 border-rose-200 text-rose-950"
              : severity === "DECLINE"
              ? "bg-emerald-50/70 border-emerald-200 text-emerald-950"
              : "bg-slate-50 border-slate-200 text-slate-900"
          }`}
        >
          <div className="space-y-2">
            <div className="flex items-center gap-2 flex-wrap">
              <span
                className={`px-2.5 py-0.5 rounded-full text-xs font-black uppercase tracking-wider ${
                  severity === "SURGE"
                    ? "bg-rose-200 text-rose-800"
                    : severity === "DECLINE"
                    ? "bg-emerald-200 text-emerald-800"
                    : "bg-slate-200 text-slate-700"
                }`}
              >
                {severity} Alert
              </span>
              <h2 className="text-lg font-black tracking-tight">{headline}</h2>
            </div>
            {summary && <p className="text-sm font-medium leading-relaxed opacity-90">{summary}</p>}
            {clinical_recommendation && (
              <div className="mt-3 p-3.5 bg-white/80 rounded-xl border border-slate-200/60 text-xs font-medium flex items-start gap-2">
                <AlertTriangle className="w-4 h-4 text-amber-600 shrink-0 mt-0.5" />
                <span>{clinical_recommendation}</span>
              </div>
            )}
          </div>
        </div>
      )}

      {/* Key Factors Comparison Grid */}
      <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
        <div className="bg-white p-5 rounded-2xl border border-slate-200 shadow-xs space-y-3">
          <div className="flex items-center gap-2 border-b border-slate-100 pb-2.5">
            <TrendingUp className="w-4 h-4 text-rose-600" />
            <h3 className="text-sm font-bold text-slate-900">
              Factors Increasing Demand (Positive Push)
            </h3>
          </div>
          <div className="space-y-2.5">
            {top_upward_drivers.length > 0 ? (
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
              <p className="text-xs text-slate-400 italic">No significant positive push reported.</p>
            )}
          </div>
        </div>

        <div className="bg-white p-5 rounded-2xl border border-slate-200 shadow-xs space-y-3">
          <div className="flex items-center gap-2 border-b border-slate-100 pb-2.5">
            <TrendingDown className="w-4 h-4 text-emerald-600" />
            <h3 className="text-sm font-bold text-slate-900">
              Factors Dampening Demand (Negative Pull)
            </h3>
          </div>
          <div className="space-y-2.5">
            {top_downward_dampeners.length > 0 ? (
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
              <p className="text-xs text-slate-400 italic">No significant negative dampening reported.</p>
            )}
          </div>
        </div>
      </div>

      {/* Tabs Navigation */}
      <div className="flex items-center gap-2 border-b border-slate-200 pb-1 text-sm font-bold flex-wrap">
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
          <div className="flex items-center justify-between flex-wrap gap-2">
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

          {waterfallSteps.length > 0 ? (
            <div className="h-80">
              <ResponsiveContainer width="100%" height="100%">
                <BarChart
                  data={waterfallSteps}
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
                    {waterfallSteps.map((entry, index) => {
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
          ) : (
            <EmptyState
              title="No Waterfall Attribution Steps"
              description="Run or recalculate an explanation to view per-feature contributions."
            />
          )}

          <div className="mt-6 border-t border-slate-100 pt-4">
            <h4 className="text-xs font-bold text-slate-700 uppercase tracking-wider mb-2">
              Detailed Feature-by-Feature Contribution Matrix
            </h4>
            {topFeatures.length > 0 ? (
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
                    {topFeatures.map((feat, i) => (
                      <tr key={i} className="hover:bg-slate-50/60">
                        <td className="px-4 py-2 font-medium text-slate-900">
                          {feat.display_name}
                        </td>
                        <td className="px-3 py-2 text-slate-500">{feat.category}</td>
                        <td className="px-3 py-2 text-right font-mono">{feat.input_value}</td>
                        <td
                          className={`px-3 py-2 text-right font-mono font-bold ${
                            feat.shap_value >= 0 ? "text-rose-600" : "text-emerald-600"
                          }`}
                        >
                          {feat.shap_value >= 0 ? `+${feat.shap_value}` : feat.shap_value} Units
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            ) : (
              <p className="text-xs text-slate-400 italic">No feature attributions returned.</p>
            )}
          </div>
        </div>
      )}

      {/* TAB 2: Global Feature Importance */}
      {activeTab === "global" && (
        <div className="bg-white p-6 rounded-2xl border border-slate-200 shadow-xs space-y-4">
          <div>
            <h3 className="text-base font-bold text-slate-900">
              Global Feature Importance Ranking{" "}
              {globalData?.model_type && (
                <span className="ml-1.5 px-2 py-0.5 rounded-full text-[10px] font-bold bg-indigo-50 text-indigo-700 border border-indigo-200 align-middle">
                  {globalData.model_type} · {globalData.explainer_type}
                </span>
              )}
            </h3>
            <p className="text-xs text-slate-500">
              Mean |{globalData?.explainer_type === "INTEGRATED_GRADIENTS" ? "IG" : "SHAP"}| impact ranking returned for horizon day {selectedHorizon}
              {globalData?.sample_size_evaluated ? ` (${globalData.sample_size_evaluated} samples)` : ""}.
            </p>
          </div>

          {globalData?.top_features?.length > 0 ? (
            <div className="h-80">
              <ResponsiveContainer width="100%" height="100%">
                <BarChart
                  data={globalData.top_features}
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
          ) : (
            <EmptyState
              title="No Global Feature Importance Data"
              description="No global SHAP rankings were returned for the selected horizon."
            />
          )}
        </div>
      )}

      {/* TAB 3: Authenticated SHAP Diagnostic Plots */}
      {activeTab === "plots" && (
        <div className="bg-white p-6 rounded-2xl border border-slate-200 shadow-xs space-y-4">
          <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-2 border-b border-slate-100 pb-3">
            <div>
              <h3 className="text-base font-bold text-slate-900">
                Protected SHAP Summary &amp; Beeswarm Visualizations
              </h3>
              <p className="text-xs text-slate-500">
                Fetched via JWT-authenticated Axios request as an in-memory PNG blob URL.
              </p>
            </div>
            <div className="flex items-center gap-2">
              {["beeswarm", "bar", "waterfall"].map((tabKey) => (
                <button
                  key={tabKey}
                  onClick={() => setActivePlotTab(tabKey)}
                  className={`px-3 py-1.5 text-xs font-bold rounded-lg transition ${
                    activePlotTab === tabKey
                      ? "bg-rose-600 text-white"
                      : "bg-slate-100 text-slate-700 hover:bg-slate-200"
                  }`}
                >
                  {tabKey === "beeswarm"
                    ? "Beeswarm Plot"
                    : tabKey === "bar"
                    ? "Importance Bar"
                    : "Diagnostic Waterfall"}
                </button>
              ))}
            </div>
          </div>

          <ErrorAlert message={plotError} onDismiss={() => setPlotError(null)} />

          <div className="flex justify-center items-center min-h-[260px] bg-slate-50 p-4 rounded-xl border border-slate-200/80">
            {plotLoading ? (
              <LoadingSpinner message={`Loading protected SHAP ${activePlotTab} plot...`} />
            ) : plotBlobUrl ? (
              <img
                src={plotBlobUrl}
                alt={`SHAP ${activePlotTab} Plot`}
                className="max-h-[500px] w-auto rounded-lg shadow-sm object-contain"
              />
            ) : (
              <EmptyState
                title="Plot Unavailable"
                description={
                  plotError || "No authenticated SHAP diagnostic plot could be loaded."
                }
              />
            )}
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
