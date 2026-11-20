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
  Sparkles
} from "lucide-react";
import { getShapExplanation } from "../api/ai";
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

export const ShapExplainabilityPage = () => {
  const [data, setData] = useState(null);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    const fetchData = async () => {
      setLoading(true);
      try {
        const res = await getShapExplanation();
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
    return <LoadingSpinner fullHeight message="Computing Shapley Additive Explanations (SHAP)..." />;
  }

  const { base_value, predicted_value, top_features, waterfall_chart } = data || {};

  return (
    <div className="space-y-6">
      {/* Header */}
      <div>
        <div className="flex items-center gap-2 mb-1">
          <span className="p-1 rounded-md bg-rose-100 text-rose-700">
            <Sparkles className="w-4 h-4" />
          </span>
          <span className="text-xs font-bold text-rose-700 uppercase tracking-wider">
            Explainable AI (XAI)
          </span>
        </div>
        <h1 className="text-2xl font-black tracking-tight text-slate-900">
          SHAP Prediction Explanations
        </h1>
        <p className="text-sm text-slate-500 mt-0.5">
          Local and global feature attribution explaining demand forecasts through game-theoretic Shapley values.
        </p>
      </div>

      {/* Model Output vs Base Value Banner */}
      <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
        <div className="bg-white p-5 rounded-2xl border border-slate-200 shadow-xs">
          <span className="text-xs font-bold uppercase tracking-wider text-slate-500">
            Base Value E[f(x)]
          </span>
          <div className="mt-2 text-3xl font-black text-slate-700">
            {base_value} <span className="text-sm font-normal text-slate-400">Units/Day</span>
          </div>
          <p className="mt-1 text-xs text-slate-500">
            Regional baseline historical mean
          </p>
        </div>

        <div className="bg-gradient-to-br from-rose-600 to-rose-700 p-5 rounded-2xl text-white shadow-md">
          <span className="text-xs font-bold uppercase tracking-wider text-rose-200">
            Predicted Model Output f(x)
          </span>
          <div className="mt-2 text-3xl font-black">
            {predicted_value} <span className="text-sm font-normal text-rose-200">Units/Day</span>
          </div>
          <p className="mt-1 text-xs text-rose-100">
            Net positive surge (+12.7 units over baseline)
          </p>
        </div>

        <div className="bg-white p-5 rounded-2xl border border-slate-200 shadow-xs">
          <span className="text-xs font-bold uppercase tracking-wider text-slate-500">
            Top Driving Factor
          </span>
          <div className="mt-2 text-lg font-bold text-slate-900 truncate">
            {top_features?.[0]?.name}
          </div>
          <p className="mt-1 text-xs text-emerald-600 font-semibold">
            {top_features?.[0]?.impact} contribution
          </p>
        </div>
      </div>

      {/* SHAP Feature Contribution Waterfall Visualization */}
      <div className="bg-white p-6 rounded-2xl border border-slate-200 shadow-xs">
        <div className="flex items-center justify-between mb-4">
          <div>
            <h3 className="text-base font-bold text-slate-900">
              SHAP Waterfall: Step-by-Step Feature Attribution
            </h3>
            <p className="text-xs text-slate-500">
              Positive values (rose) elevate predicted demand; negative values (emerald) mitigate demand.
            </p>
          </div>
          <div className="flex items-center gap-3 text-xs font-semibold">
            <span className="flex items-center gap-1.5 text-rose-600">
              <span className="w-3 h-3 rounded-xs bg-rose-500" /> Positive Push
            </span>
            <span className="flex items-center gap-1.5 text-emerald-600">
              <span className="w-3 h-3 rounded-xs bg-emerald-500" /> Negative Push
            </span>
          </div>
        </div>

        <div className="h-72">
          <ResponsiveContainer width="100%" height="100%">
            <BarChart
              data={waterfall_chart}
              margin={{ top: 10, right: 10, left: -10, bottom: 0 }}
            >
              <CartesianGrid strokeDasharray="3 3" stroke="#f1f5f9" />
              <XAxis dataKey="feature" tick={{ fontSize: 11, fill: "#64748b" }} />
              <YAxis tick={{ fontSize: 11, fill: "#64748b" }} />
              <Tooltip
                contentStyle={{
                  backgroundColor: "#0f172a",
                  borderRadius: "8px",
                  color: "#fff",
                  border: "none",
                  fontSize: "12px"
                }}
                formatter={(val) => [`${val > 0 ? `+${val}` : val} Units`, "Impact"]}
              />
              <Bar dataKey="delta" radius={[4, 4, 0, 0]}>
                {waterfall_chart?.map((entry, index) => (
                  <Cell
                    key={`cell-${index}`}
                    fill={entry.delta >= 0 ? "#e11d48" : "#10b981"}
                  />
                ))}
              </Bar>
            </BarChart>
          </ResponsiveContainer>
        </div>
      </div>

      {/* Feature Ranking Table */}
      <div className="bg-white rounded-2xl border border-slate-200 overflow-hidden shadow-xs">
        <div className="p-4 border-b border-slate-100 flex items-center justify-between">
          <h3 className="text-sm font-bold text-slate-800">
            Global Feature Importance & Clinical Interpretation
          </h3>
          <span className="text-xs text-slate-500">
            Derived from TreeExplainer / DeepExplainer kernels
          </span>
        </div>

        <div className="overflow-x-auto">
          <table className="w-full text-left text-xs text-slate-600">
            <thead className="bg-slate-50 border-b border-slate-200 text-slate-700 font-semibold uppercase">
              <tr>
                <th className="px-5 py-3.5">Feature Factor</th>
                <th className="px-4 py-3.5">Relative Importance Weight</th>
                <th className="px-4 py-3.5">Directional Impact</th>
                <th className="px-4 py-3.5 text-right">Clinical Rationale</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {top_features?.map((f, idx) => (
                <tr key={idx} className="hover:bg-slate-50/80 transition">
                  <td className="px-5 py-4 font-bold text-slate-900">
                    {f.name}
                  </td>
                  <td className="px-4 py-4">
                    <div className="flex items-center gap-2">
                      <div className="w-24 bg-slate-100 rounded-full h-2">
                        <div
                          className="bg-indigo-600 h-2 rounded-full"
                          style={{ width: `${f.importance * 100 * 2}%` }}
                        />
                      </div>
                      <span className="font-mono font-bold text-slate-700">
                        {(f.importance * 100).toFixed(0)}%
                      </span>
                    </div>
                  </td>
                  <td className="px-4 py-4">
                    <span
                      className={`inline-flex items-center gap-1 font-bold ${
                        f.type === "positive"
                          ? "text-rose-600"
                          : "text-emerald-600"
                      }`}
                    >
                      {f.type === "positive" ? (
                        <TrendingUp className="w-3.5 h-3.5" />
                      ) : (
                        <TrendingDown className="w-3.5 h-3.5" />
                      )}
                      {f.impact}
                    </span>
                  </td>
                  <td className="px-4 py-4 text-right text-slate-500">
                    {f.type === "positive"
                      ? "Increases demand requirement"
                      : "Mitigates net shortage deficit"}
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
