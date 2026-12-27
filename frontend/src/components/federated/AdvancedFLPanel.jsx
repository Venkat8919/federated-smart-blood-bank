import React, { useState, useEffect, useCallback } from "react";
import { Layers, Sparkles, AlertTriangle, RefreshCw } from "lucide-react";
import {
  getFlHeterogeneity,
  generateFlPartition,
  listPersonalizedModels,
  trainPersonalizedModel,
} from "../../api/ai";
import { ErrorAlert } from "../common/ErrorAlert";

const PARTITION_MODES = [
  "NATURAL_NON_IID",
  "IID",
  "LABEL_SKEW",
  "QUANTITY_SKEW",
  "TEMPORAL_SKEW",
];

const BANK_IDS = ["BB-METRO-01", "BB-HERITAGE-02", "BB-APEX-03"];

export const AdvancedFLPanel = ({ isSystemAdmin }) => {
  const [heterogeneity, setHeterogeneity] = useState(null);
  const [personalized, setPersonalized] = useState([]);
  const [mode, setMode] = useState("NATURAL_NON_IID");
  const [alpha, setAlpha] = useState(0.5);
  const [persForm, setPersForm] = useState({
    bank_id: "BB-METRO-01",
    model_type: "lstm",
    local_epochs: 1,
    rare_group_weight: 2.0,
    proximal_mu: 0.01,
  });
  const [busy, setBusy] = useState(null);
  const [error, setError] = useState(null);
  const [notice, setNotice] = useState(null);

  const loadAll = useCallback(async () => {
    try {
      const [het, pm] = await Promise.all([
        typeof getFlHeterogeneity === "function" ? getFlHeterogeneity().catch(() => null) : Promise.resolve(null),
        typeof listPersonalizedModels === "function" ? listPersonalizedModels().catch(() => null) : Promise.resolve(null),
      ]);
      setHeterogeneity(het);
      setPersonalized(pm?.models || []);
    } catch {
      // Non-fatal
    }
  }, []);

  useEffect(() => {
    loadAll();
  }, [loadAll]);

  const handlePartition = async () => {
    setBusy("partition");
    setError(null);
    setNotice(null);
    try {
      const res = await generateFlPartition({ mode, alpha: Number(alpha), seed: 42 });
      setHeterogeneity(res.stats || null);
      setNotice(`Generated isolated '${mode}' research partitions under ${res.output_dir}.`);
    } catch (err) {
      setError(err.message || "Partition generation failed.");
    } finally {
      setBusy(null);
    }
  };

  const handlePersonalize = async (e) => {
    e.preventDefault();
    setBusy("personalize");
    setError(null);
    setNotice(null);
    try {
      const res = await trainPersonalizedModel({
        ...persForm,
        local_epochs: Number(persForm.local_epochs),
        rare_group_weight: Number(persForm.rare_group_weight),
        proximal_mu: Number(persForm.proximal_mu),
      });
      setNotice(
        `Personalized ${res.model_type.toUpperCase()} saved for ${res.bank_id} (ΔMAE: ${res.mae_improvement ?? "N/A"}).`
      );
      await loadAll();
    } catch (err) {
      setError(err.message || "Personalization failed.");
    } finally {
      setBusy(null);
    }
  };

  if (!heterogeneity && personalized.length === 0 && !isSystemAdmin) {
    return null;
  }

  return (
    <div className="space-y-4">
      <ErrorAlert message={error} onDismiss={() => setError(null)} />
      {notice && (
        <div className="p-2.5 rounded-xl bg-emerald-50 border border-emerald-200 text-xs font-semibold text-emerald-800">
          {notice}
        </div>
      )}

      {/* Non-IID Data Heterogeneity */}
      <div className="bg-white rounded-2xl border border-slate-200 overflow-hidden shadow-xs">
        <div className="p-4 border-b border-slate-100 flex items-center justify-between flex-wrap gap-2">
          <div className="flex items-center gap-2">
            <Layers className="w-4 h-4 text-indigo-600" />
            <div>
              <h3 className="text-sm font-bold text-slate-800">
                Data Heterogeneity &amp; Non-IID Partitioning
              </h3>
              <p className="text-[11px] text-slate-500">
                Real per-bank isolated training distributions (TV skew, quantity imbalance, zero-demand &amp; rare Rh-negative share).
              </p>
            </div>
          </div>
          <div className="flex items-center gap-2 flex-wrap">
            {isSystemAdmin && (
              <>
                <select
                  value={mode}
                  onChange={(e) => setMode(e.target.value)}
                  className="px-2 py-1 rounded-lg border border-slate-200 text-xs font-semibold"
                >
                  {PARTITION_MODES.map((m) => (
                    <option key={m} value={m}>{m}</option>
                  ))}
                </select>
                {mode === "LABEL_SKEW" && (
                  <input
                    type="number"
                    step="0.1"
                    min="0.1"
                    max="5"
                    value={alpha}
                    onChange={(e) => setAlpha(e.target.value)}
                    title="Dirichlet alpha"
                    className="w-16 px-2 py-1 rounded-lg border border-slate-200 text-xs font-mono"
                  />
                )}
                <button
                  type="button"
                  disabled={busy === "partition"}
                  onClick={handlePartition}
                  className="px-2.5 py-1 rounded-lg bg-indigo-600 text-white text-xs font-bold hover:bg-indigo-700 disabled:opacity-50"
                >
                  {busy === "partition" ? "Generating..." : "Build Partitions"}
                </button>
              </>
            )}
            <button
              type="button"
              onClick={loadAll}
              className="inline-flex items-center gap-1 px-2 py-1 rounded-lg border border-slate-200 text-xs font-bold text-slate-600 hover:bg-slate-50"
            >
              <RefreshCw className="w-3 h-3" /> Refresh
            </button>
          </div>
        </div>

        {heterogeneity?.clients?.length > 0 && (
          <>
            <div className="p-3 bg-slate-50/70 border-b border-slate-100 grid grid-cols-2 md:grid-cols-4 gap-3 text-xs">
              <div>
                <span className="text-[10px] font-bold uppercase text-slate-500">Total Train Rows</span>
                <div className="text-base font-black text-slate-900">
                  {Number(heterogeneity.summary?.total_train_rows || 0).toLocaleString()}
                </div>
              </div>
              <div>
                <span className="text-[10px] font-bold uppercase text-slate-500">Label Skew (TV Dist)</span>
                <div className="text-base font-black text-indigo-600">
                  {heterogeneity.summary?.label_skew_tv_distance ?? 0}
                </div>
              </div>
              <div>
                <span className="text-[10px] font-bold uppercase text-slate-500">Quantity Imbalance</span>
                <div className="text-base font-black text-amber-700">
                  {heterogeneity.summary?.quantity_imbalance_ratio ?? 1}×
                </div>
              </div>
              <div>
                <span className="text-[10px] font-bold uppercase text-slate-500">Demand Mean Spread</span>
                <div className="text-base font-black text-rose-600">
                  {heterogeneity.summary?.demand_heterogeneity_spread ?? 0} u/d
                </div>
              </div>
            </div>
            <div className="overflow-x-auto">
              <table className="w-full text-left text-xs text-slate-600">
                <thead className="bg-slate-50 border-b border-slate-200 text-slate-700 font-semibold uppercase">
                  <tr>
                    <th className="px-4 py-2">Blood Bank</th>
                    <th className="px-3 py-2 text-right">Rows</th>
                    <th className="px-3 py-2 text-right">Mean Demand</th>
                    <th className="px-3 py-2 text-right">Mean Supply</th>
                    <th className="px-3 py-2 text-right">Zero-Day %</th>
                    <th className="px-3 py-2 text-right">Rare Rh− %</th>
                    <th className="px-4 py-2">Date Window</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100">
                  {heterogeneity.clients.map((c) => (
                    <tr key={c.bank_id}>
                      <td className="px-4 py-2 font-bold text-slate-900">{c.bank_id}</td>
                      <td className="px-3 py-2 text-right font-mono">{Number(c.train_rows).toLocaleString()}</td>
                      <td className="px-3 py-2 text-right font-mono">{c.mean_daily_demand}</td>
                      <td className="px-3 py-2 text-right font-mono">{c.mean_daily_supply}</td>
                      <td className="px-3 py-2 text-right font-mono">{(c.zero_demand_fraction * 100).toFixed(1)}%</td>
                      <td className="px-3 py-2 text-right font-mono">{(c.rare_group_fraction * 100).toFixed(1)}%</td>
                      <td className="px-4 py-2 font-mono text-[11px] text-slate-500">
                        {c.date_start} → {c.date_end}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </>
        )}
      </div>

      {/* Personalized Models & Rare-Group Warnings */}
      <div className="bg-white rounded-2xl border border-slate-200 overflow-hidden shadow-xs">
        <div className="p-4 border-b border-slate-100 flex items-center justify-between flex-wrap gap-2">
          <div className="flex items-center gap-2">
            <Sparkles className="w-4 h-4 text-emerald-600" />
            <div>
              <h3 className="text-sm font-bold text-slate-800">
                Personalized Federated Models &amp; Rare Blood-Group Confidence
              </h3>
              <p className="text-[11px] text-slate-500">
                Local FedProx fine-tuning on each bank&apos;s private dataset with rare Rh− (A−, B−, AB−, O−) loss boosting and low-data warnings.
              </p>
            </div>
          </div>
        </div>

        {isSystemAdmin && (
          <form onSubmit={handlePersonalize} className="p-3 bg-slate-50/70 border-b border-slate-100 flex flex-wrap items-end gap-2 text-xs">
            <div>
              <label className="block text-[10px] font-bold uppercase text-slate-500 mb-0.5">Bank</label>
              <select
                value={persForm.bank_id}
                onChange={(e) => setPersForm({ ...persForm, bank_id: e.target.value })}
                className="px-2 py-1 rounded-lg border border-slate-300 bg-white"
              >
                {BANK_IDS.map((b) => <option key={b} value={b}>{b}</option>)}
              </select>
            </div>
            <div>
              <label className="block text-[10px] font-bold uppercase text-slate-500 mb-0.5">Epochs</label>
              <input type="number" min={1} max={10} value={persForm.local_epochs} onChange={(e) => setPersForm({ ...persForm, local_epochs: e.target.value })} className="w-16 px-2 py-1 rounded-lg border border-slate-300 bg-white" />
            </div>
            <div>
              <label className="block text-[10px] font-bold uppercase text-slate-500 mb-0.5">Rare Boost</label>
              <input type="number" step="0.5" min={1} max={10} value={persForm.rare_group_weight} onChange={(e) => setPersForm({ ...persForm, rare_group_weight: e.target.value })} className="w-16 px-2 py-1 rounded-lg border border-slate-300 bg-white" />
            </div>
            <div>
              <label className="block text-[10px] font-bold uppercase text-slate-500 mb-0.5">FedProx μ</label>
              <input type="number" step="0.005" min={0} max={1} value={persForm.proximal_mu} onChange={(e) => setPersForm({ ...persForm, proximal_mu: e.target.value })} className="w-20 px-2 py-1 rounded-lg border border-slate-300 bg-white" />
            </div>
            <button
              type="submit"
              disabled={busy === "personalize"}
              className="px-3 py-1.5 rounded-lg bg-emerald-600 text-white font-bold hover:bg-emerald-700 disabled:opacity-50"
            >
              {busy === "personalize" ? "Fine-tuning..." : "Adapt Local Model"}
            </button>
          </form>
        )}

        {personalized.length > 0 ? (
          <div className="divide-y divide-slate-100">
            {personalized.map((pm) => {
              const lowGroups = (pm.personalized_eval?.per_group || []).filter((g) => g.low_data_warning);
              return (
                <div key={pm.id} className="p-4 text-xs space-y-2">
                  <div className="flex items-center justify-between flex-wrap gap-2">
                    <div className="font-bold text-slate-900">
                      {pm.bank_id} · <span className="uppercase">{pm.model_type}</span>
                      <span className="ml-2 font-mono text-[11px] text-slate-500">
                        μ={pm.proximal_mu} · rare×{pm.rare_group_weight}
                      </span>
                    </div>
                    <div className="flex items-center gap-3 font-mono text-[11px]">
                      <span>Global MAE: <strong>{pm.global_eval?.overall?.mae ?? "N/A"}</strong></span>
                      <span>Personalized MAE: <strong>{pm.personalized_eval?.overall?.mae ?? "N/A"}</strong></span>
                      <span className={pm.mae_improvement > 0 ? "text-emerald-700 font-bold" : "text-slate-600"}>
                        ΔMAE: {pm.mae_improvement ?? "N/A"}
                      </span>
                    </div>
                  </div>
                  {lowGroups.length > 0 && (
                    <div className="flex items-center gap-1.5 text-[11px] text-amber-800 bg-amber-50 border border-amber-200 rounded-lg px-2.5 py-1.5">
                      <AlertTriangle className="w-3.5 h-3.5 shrink-0" />
                      <span>
                        Low-data / rare-group warnings ({lowGroups.map((g) => g.blood_group).join(", ")}): interpret with wider safety buffers.
                      </span>
                    </div>
                  )}
                </div>
              );
            })}
          </div>
        ) : (
          <div className="p-4 text-xs text-slate-500">
            No bank-specific personalized models trained yet.
            {isSystemAdmin ? " Use 'Adapt Local Model' above to fine-tune the global federated checkpoint for a specific blood bank." : ""}
          </div>
        )}
      </div>
    </div>
  );
};
