import React, { useState, useEffect, useCallback } from "react";
import { useNavigate } from "react-router-dom";
import {
  Sparkles,
  Truck,
  Plus,
  CheckCircle2,
  ArrowRight
} from "lucide-react";
import { useAuth } from "../context/AuthContext";
import {
  getShortages,
  reportShortage,
  getTransferRecommendations,
  initiateTransfer,
  getSurplusInventory
} from "../api/transfers";
import { getBloodBanks } from "../api/hospitals";
import { getComponents } from "../api/inventory";
import { Modal } from "../components/common/Modal";
import { LoadingSpinner } from "../components/common/LoadingSpinner";
import { EmptyState } from "../components/common/EmptyState";
import { ErrorAlert } from "../components/common/ErrorAlert";
import { Badge } from "../components/common/Badge";
import { BLOOD_GROUPS } from "../utils/constants";
import { formatDateTime } from "../utils/formatters";

const getRangeLabelByCode = (code) => {
  switch (code) {
    case "PLATELET_CONCENTRATE":
      return "20.0°C to 24.0°C";
    case "FRESH_FROZEN_PLASMA":
    case "CRYOPRECIPITATE":
      return "≤ -18.0°C";
    case "PACKED_RED_BLOOD_CELLS":
    case "WHOLE_BLOOD":
    default:
      return "2.0°C to 10.0°C (transit)";
  }
};

export const InterBankSharingPage = () => {
  const { user, isSystemAdmin } = useAuth();
  const navigate = useNavigate();

  const [activeTab, setActiveTab] = useState("shortages");
  const [shortages, setShortages] = useState([]);
  const [surplus, setSurplus] = useState([]);
  const [bloodBanks, setBloodBanks] = useState([]);
  const [components, setComponents] = useState([]);
  const [recommendations, setRecommendations] = useState([]);
  const [selectedShortage, setSelectedShortage] = useState(null);
  const [loading, setLoading] = useState(true);
  const [recsLoading, setRecsLoading] = useState(false);
  const [isReportModalOpen, setIsReportModalOpen] = useState(false);
  const [isDirectTransferOpen, setIsDirectTransferOpen] = useState(false);
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState(null);
  const [transferSuccess, setTransferSuccess] = useState(null);

  const [shortageForm, setShortageForm] = useState({
    blood_bank: user?.blood_bank || "",
    blood_group: "O_NEGATIVE",
    component_type: "",
    units_needed: 1,
    urgency: "EMERGENCY_CODE_RED",
    clinical_reason: ""
  });

  const [transferForm, setTransferForm] = useState({
    requesting_bank: user?.blood_bank || "",
    supplying_bank: "",
    blood_group: "O_NEGATIVE",
    component_type: "",
    units_requested: 1,
    priority: "URGENT",
    clinical_justification: ""
  });

  const fetchRecommendations = useCallback(async (shortage) => {
    if (!shortage) {
      setRecommendations([]);
      return;
    }
    setRecsLoading(true);
    try {
      const recs = await getTransferRecommendations(shortage.id);
      setRecommendations(Array.isArray(recs) ? recs : []);
    } catch (err) {
      setRecommendations([]);
      // Non-owning banks receive 403 on another bank's shortage recommendations
      setError(err.message || "Unable to compute recommendations for this shortage.");
    } finally {
      setRecsLoading(false);
    }
  }, []);

  const loadData = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const [shortagesData, surplusData, banksData, compsData] = await Promise.all([
        getShortages(),
        getSurplusInventory(),
        getBloodBanks(),
        getComponents()
      ]);
      setShortages(shortagesData);
      setSurplus(surplusData);
      setBloodBanks(banksData);
      setComponents(compsData);

      const defaultReqBank = user?.blood_bank || banksData[0]?.id || "";
      const otherBank = banksData.find((b) => String(b.id) !== String(defaultReqBank));
      const defaultCompId = compsData[0]?.id ? String(compsData[0].id) : "";

      setShortageForm((prev) => ({
        ...prev,
        blood_bank: defaultReqBank,
        component_type: prev.component_type || defaultCompId
      }));
      setTransferForm((prev) => ({
        ...prev,
        requesting_bank: defaultReqBank,
        supplying_bank: prev.supplying_bank || otherBank?.id || "",
        component_type: prev.component_type || defaultCompId
      }));

      // Auto-select caller's own active shortage if present
      const ownShortage = shortagesData.find(
        (s) => s.is_active && (isSystemAdmin || String(s.blood_bank) === String(user?.blood_bank))
      );
      if (ownShortage) {
        setSelectedShortage(ownShortage);
        await fetchRecommendations(ownShortage);
      } else {
        setSelectedShortage(shortagesData[0] || null);
        setRecommendations([]);
      }
    } catch (err) {
      setError(err.message || "Failed to load inter-bank sharing data.");
    } finally {
      setLoading(false);
    }
  }, [user?.blood_bank, isSystemAdmin, fetchRecommendations]);

  useEffect(() => {
    loadData();
  }, [loadData]);

  const handleSelectShortage = async (shortage) => {
    setSelectedShortage(shortage);
    setError(null);
    if (isSystemAdmin || String(shortage.blood_bank) === String(user?.blood_bank)) {
      await fetchRecommendations(shortage);
    } else {
      setRecommendations([]);
    }
  };

  const handleReportShortage = async (e) => {
    e.preventDefault();
    setSubmitting(true);
    setError(null);
    try {
      const created = await reportShortage({
        blood_bank: shortageForm.blood_bank,
        blood_group: shortageForm.blood_group,
        component_type: parseInt(shortageForm.component_type, 10),
        units_needed: parseInt(shortageForm.units_needed, 10),
        urgency: shortageForm.urgency,
        clinical_reason: shortageForm.clinical_reason.trim()
      });
      setIsReportModalOpen(false);
      setShortageForm((prev) => ({ ...prev, clinical_reason: "" }));
      await loadData();
      setSelectedShortage(created);
      await fetchRecommendations(created);
    } catch (err) {
      setError(err.message || "Failed to submit shortage report.");
    } finally {
      setSubmitting(false);
    }
  };

  const handleInitiateFromRecommendation = async (rec) => {
    if (!selectedShortage) return;
    setSubmitting(true);
    setError(null);
    try {
      const transfer = await initiateTransfer({
        requesting_bank: selectedShortage.blood_bank,
        supplying_bank: rec.supplying_bank_id,
        blood_group: selectedShortage.blood_group,
        component_type: selectedShortage.component_type,
        units_requested: selectedShortage.units_needed,
        priority: selectedShortage.urgency,
        clinical_justification:
          selectedShortage.clinical_reason ||
          `Transfer request linked to shortage ${selectedShortage.report_number}.`,
        shortage_report: selectedShortage.id
      });
      setTransferSuccess(
        `Transfer request ${transfer.transfer_number} created (status: ${transfer.status}). Redirecting to Transfer Tracking...`
      );
      setTimeout(() => navigate("/transfers"), 1200);
    } catch (err) {
      setError(err.message || "Failed to initiate transfer request.");
    } finally {
      setSubmitting(false);
    }
  };

  const handleCreateDirectTransfer = async (e) => {
    e.preventDefault();
    setSubmitting(true);
    setError(null);
    try {
      const transfer = await initiateTransfer({
        requesting_bank: transferForm.requesting_bank,
        supplying_bank: transferForm.supplying_bank,
        blood_group: transferForm.blood_group,
        component_type: parseInt(transferForm.component_type, 10),
        units_requested: parseInt(transferForm.units_requested, 10),
        priority: transferForm.priority,
        clinical_justification: transferForm.clinical_justification.trim()
      });
      setIsDirectTransferOpen(false);
      setTransferSuccess(
        `Transfer request ${transfer.transfer_number} created (status: ${transfer.status}).`
      );
      setTimeout(() => navigate("/transfers"), 1200);
    } catch (err) {
      setError(err.message || "Failed to initiate transfer request.");
    } finally {
      setSubmitting(false);
    }
  };

  const selectedCompObj = components.find(
    (c) => String(c.id) === String(selectedShortage?.component_type)
  );
  const canQuerySelectedRecs =
    selectedShortage &&
    (isSystemAdmin || String(selectedShortage.blood_bank) === String(user?.blood_bank));

  return (
    <div className="space-y-6">
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-black tracking-tight text-slate-900">
            Inter-Bank Blood Sharing DSS
          </h1>
          <p className="text-sm text-slate-500 mt-1">
            Report shortages, review Transfer Feasibility Index (TFI) candidates, and initiate dual-party transfer requests.
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <button
            onClick={() => setIsDirectTransferOpen(true)}
            className="inline-flex items-center gap-2 px-3.5 py-2 bg-slate-900 hover:bg-slate-800 text-white text-xs font-semibold rounded-lg transition"
          >
            <Truck className="w-4 h-4" />
            New Transfer Request
          </button>
          <button
            onClick={() => setIsReportModalOpen(true)}
            className="inline-flex items-center gap-2 px-4 py-2 bg-rose-600 hover:bg-rose-700 text-white text-xs font-semibold rounded-lg shadow-xs transition"
          >
            <Plus className="w-4 h-4" />
            Report Shortage
          </button>
        </div>
      </div>

      <ErrorAlert message={error} onDismiss={() => setError(null)} />

      {transferSuccess && (
        <div className="p-4 bg-emerald-50 border border-emerald-200 text-emerald-800 rounded-xl text-sm font-bold flex items-center justify-between gap-3">
          <span className="flex items-center gap-2">
            <CheckCircle2 className="w-5 h-5 text-emerald-600 shrink-0" />
            {transferSuccess}
          </span>
          <button
            onClick={() => navigate("/transfers")}
            className="inline-flex items-center gap-1 text-xs font-bold underline"
          >
            Open Tracking <ArrowRight className="w-3.5 h-3.5" />
          </button>
        </div>
      )}

      <div className="flex border-b border-slate-200 gap-6 text-sm font-bold">
        <button
          onClick={() => setActiveTab("shortages")}
          className={`pb-3 border-b-2 transition ${
            activeTab === "shortages"
              ? "border-rose-600 text-rose-600"
              : "border-transparent text-slate-500 hover:text-slate-800"
          }`}
        >
          Shortages & DSS Feasibility ({shortages.length})
        </button>
        <button
          onClick={() => setActiveTab("surplus")}
          className={`pb-3 border-b-2 transition ${
            activeTab === "surplus"
              ? "border-rose-600 text-rose-600"
              : "border-transparent text-slate-500 hover:text-slate-800"
          }`}
        >
          Regional Surplus Directory ({surplus.length})
        </button>
      </div>

      {loading ? (
        <LoadingSpinner message="Loading live shortages, surplus stock, and bank directory..." />
      ) : activeTab === "shortages" ? (
        <div className="grid grid-cols-1 lg:grid-cols-12 gap-6">
          <div className="lg:col-span-5 space-y-3">
            <h3 className="text-sm font-bold uppercase text-slate-500 tracking-wider">
              Shortage Reports
            </h3>
            {shortages.length === 0 ? (
              <EmptyState
                title="No shortage reports"
                description="Report a blood shortage to generate ranked inter-bank transfer recommendations."
                actionLabel="Report Shortage"
                onAction={() => setIsReportModalOpen(true)}
              />
            ) : (
              shortages.map((s) => (
                <div
                  key={s.id}
                  onClick={() => handleSelectShortage(s)}
                  className={`p-4 rounded-2xl border cursor-pointer transition ${
                    selectedShortage?.id === s.id
                      ? "bg-rose-50/70 border-rose-300 ring-2 ring-rose-500/20"
                      : "bg-white border-slate-200 hover:border-slate-300"
                  }`}
                >
                  <div className="flex items-center justify-between gap-2 mb-2">
                    <span className="font-mono text-xs font-bold text-slate-700">{s.report_number}</span>
                    <div className="flex items-center gap-1.5">
                      <Badge urgency={s.urgency}>{s.urgency_display || s.urgency}</Badge>
                      {!s.is_active && <Badge variant="success">Resolved</Badge>}
                    </div>
                  </div>
                  <div className="flex items-center gap-2 mb-1">
                    <span className="inline-flex items-center justify-center w-7 h-7 rounded-md bg-rose-600 text-white font-bold text-xs">
                      {s.blood_group_display || s.blood_group}
                    </span>
                    <span className="text-sm font-bold text-slate-900">{s.component_name}</span>
                  </div>
                  <p className="text-xs text-slate-600 font-medium">
                    {s.blood_bank_name} &bull; Needed: <span className="font-bold text-rose-700">{s.units_needed} Units</span>
                  </p>
                  {s.clinical_reason && (
                    <p className="text-[11px] text-slate-500 mt-2 line-clamp-2 italic">"{s.clinical_reason}"</p>
                  )}
                </div>
              ))
            )}
          </div>

          <div className="lg:col-span-7 space-y-4">
            <div className="bg-white p-5 rounded-2xl border border-slate-200 shadow-xs">
              <div className="flex items-center justify-between gap-2 mb-3">
                <div className="flex items-center gap-2">
                  <div className="p-2 rounded-lg bg-indigo-50 text-indigo-600">
                    <Sparkles className="w-5 h-5" />
                  </div>
                  <div>
                    <h3 className="text-base font-bold text-slate-900">
                      Transfer Feasibility Index (TFI) Recommendations
                    </h3>
                    <p className="text-xs text-slate-500">
                      {selectedShortage
                        ? `${selectedShortage.blood_group_display} ${selectedShortage.component_name} for ${selectedShortage.blood_bank_name}`
                        : "Select a shortage report to query candidate suppliers."}
                    </p>
                  </div>
                </div>
                <span className="text-xs font-semibold px-2.5 py-1 bg-indigo-50 text-indigo-700 rounded-full border border-indigo-200">
                  Dual-Party Sign-Off Required
                </span>
              </div>

              {!selectedShortage ? (
                <EmptyState title="No shortage selected" description="Select or report a shortage on the left." />
              ) : !canQuerySelectedRecs ? (
                <EmptyState
                  title="Scoped to requesting bank"
                  description="TFI recommendations for another bank's shortage are restricted to that requesting bank or System Administrators."
                />
              ) : recsLoading ? (
                <LoadingSpinner message="Computing TFI recommendations from live inventory..." />
              ) : recommendations.length === 0 ? (
                <EmptyState
                  title="No eligible supplier banks found"
                  description="No active partner bank currently holds compatible, non-expired stock with transit + 12h safety margin within range."
                />
              ) : (
                <div className="space-y-4 mt-4">
                  {recommendations.map((rec) => {
                    const tfi = Number(rec.scores?.composite_tfi ?? 0);
                    return (
                      <div
                        key={rec.supplying_bank_id}
                        className="p-4 rounded-xl border border-slate-200 bg-slate-50/50 space-y-3"
                      >
                        <div className="flex items-start justify-between gap-2">
                          <div>
                            <h4 className="text-sm font-bold text-slate-900">{rec.supplying_bank_name}</h4>
                            <p className="text-xs text-slate-500">{rec.city}</p>
                          </div>
                          <div className="text-right">
                            <div className="text-xs text-slate-500 font-medium">Composite TFI</div>
                            <div className="text-xl font-black text-indigo-600">
                              {(tfi * 100).toFixed(0)}%
                            </div>
                          </div>
                        </div>

                        <div className="grid grid-cols-2 sm:grid-cols-4 gap-2 text-xs">
                          <div className="p-2 rounded-lg bg-white border border-slate-200">
                            <span className="text-slate-400 block text-[10px] uppercase font-bold">Distance</span>
                            <span className="font-bold text-slate-800">{rec.distance_km} km</span>
                          </div>
                          <div className="p-2 rounded-lg bg-white border border-slate-200">
                            <span className="text-slate-400 block text-[10px] uppercase font-bold">Est. Transit</span>
                            <span className="font-bold text-slate-800">{rec.estimated_transit_hours} hrs</span>
                          </div>
                          <div className="p-2 rounded-lg bg-white border border-slate-200">
                            <span className="text-slate-400 block text-[10px] uppercase font-bold">Match Type</span>
                            <span className="font-bold text-emerald-700">{rec.compatibility_type}</span>
                          </div>
                          <div className="p-2 rounded-lg bg-white border border-slate-200">
                            <span className="text-slate-400 block text-[10px] uppercase font-bold">Eligible Units</span>
                            <span className="font-bold text-slate-800">{rec.eligible_units_available} Units</span>
                          </div>
                        </div>

                        <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-2 pt-2 border-t border-slate-200">
                          <div className="text-[11px] text-slate-500">
                            Required transit range:{" "}
                            <span className="font-semibold text-slate-700">
                              {getRangeLabelByCode(selectedCompObj?.code)}
                            </span>
                          </div>
                          <button
                            onClick={() => handleInitiateFromRecommendation(rec)}
                            disabled={submitting || !selectedShortage.is_active}
                            className="inline-flex items-center gap-1.5 px-4 py-2 bg-rose-600 hover:bg-rose-700 text-white text-xs font-bold rounded-lg transition disabled:opacity-50"
                          >
                            <Truck className="w-3.5 h-3.5" />
                            Request Transfer
                          </button>
                        </div>
                      </div>
                    );
                  })}
                </div>
              )}
            </div>
          </div>
        </div>
      ) : (
        <div className="bg-white rounded-2xl border border-slate-200 overflow-hidden shadow-xs">
          <div className="p-4 border-b border-slate-100 flex items-center justify-between">
            <h3 className="text-sm font-bold text-slate-800">Regional Available Surplus Inventory</h3>
            <span className="text-xs text-slate-500">Live non-expired AVAILABLE counts across partner banks</span>
          </div>

          {surplus.length === 0 ? (
            <div className="p-6">
              <EmptyState
                title="No eligible regional surplus"
                description="No partner blood bank currently holds available units with > 2 days remaining shelf life."
              />
            </div>
          ) : (
            <div className="overflow-x-auto">
              <table className="w-full text-left text-xs text-slate-600">
                <thead className="bg-slate-50 border-b border-slate-200 text-slate-700 font-semibold uppercase">
                  <tr>
                    <th className="px-5 py-3.5">Supplying Blood Bank</th>
                    <th className="px-4 py-3.5">Blood Group</th>
                    <th className="px-4 py-3.5">Component</th>
                    <th className="px-4 py-3.5">Available Units</th>
                    <th className="px-4 py-3.5">Earliest Expiry</th>
                    <th className="px-4 py-3.5 text-right">Action</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100">
                  {surplus.map((item, idx) => {
                    const isOwnBank = String(item.blood_bank_id) === String(user?.blood_bank);
                    return (
                      <tr key={idx} className="hover:bg-slate-50/80 transition">
                        <td className="px-5 py-4 font-bold text-slate-900">{item.blood_bank_name}</td>
                        <td className="px-4 py-4">
                          <span className="inline-flex items-center justify-center w-7 h-7 rounded-md bg-rose-100 text-rose-700 font-bold">
                            {item.blood_group_display || item.blood_group}
                          </span>
                        </td>
                        <td className="px-4 py-4 font-semibold text-slate-800">{item.component_name}</td>
                        <td className="px-4 py-4 font-bold text-emerald-700">{item.available_quantity} Units</td>
                        <td className="px-4 py-4 text-slate-600">{formatDateTime(item.earliest_expiry)}</td>
                        <td className="px-4 py-4 text-right">
                          {!isOwnBank ? (
                            <button
                              onClick={() => {
                                setTransferForm((prev) => ({
                                  ...prev,
                                  requesting_bank: user?.blood_bank || prev.requesting_bank,
                                  supplying_bank: item.blood_bank_id,
                                  blood_group: item.blood_group,
                                  component_type: String(item.component_type_id),
                                  units_requested: 1
                                }));
                                setIsDirectTransferOpen(true);
                              }}
                              className="px-3 py-1.5 bg-rose-600 hover:bg-rose-700 text-white rounded-lg font-bold transition"
                            >
                              Request
                            </button>
                          ) : (
                            <span className="text-slate-400 italic">Own Bank</span>
                          )}
                        </td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>
          )}
        </div>
      )}

      {/* Modal: Report Shortage */}
      <Modal
        isOpen={isReportModalOpen}
        onClose={() => setIsReportModalOpen(false)}
        title="Report Blood Shortage"
      >
        <ErrorAlert message={error} onDismiss={() => setError(null)} />
        <form onSubmit={handleReportShortage} className="space-y-4">
          <div>
            <label className="block text-xs font-semibold text-slate-700 uppercase mb-1">Reporting Blood Bank</label>
            <select
              required
              disabled={!isSystemAdmin && Boolean(user?.blood_bank)}
              value={shortageForm.blood_bank}
              onChange={(e) => setShortageForm({ ...shortageForm, blood_bank: e.target.value })}
              className="w-full px-3 py-2 text-sm bg-slate-50 border border-slate-200 rounded-lg disabled:opacity-70"
            >
              <option value="">-- Select Blood Bank --</option>
              {bloodBanks.map((b) => (
                <option key={b.id} value={b.id}>
                  {b.name}
                </option>
              ))}
            </select>
          </div>

          <div className="grid grid-cols-2 gap-3">
            <div>
              <label className="block text-xs font-semibold text-slate-700 uppercase mb-1">Blood Group</label>
              <select
                value={shortageForm.blood_group}
                onChange={(e) => setShortageForm({ ...shortageForm, blood_group: e.target.value })}
                className="w-full px-3 py-2 text-sm bg-slate-50 border border-slate-200 rounded-lg"
              >
                {Object.entries(BLOOD_GROUPS).map(([k, v]) => (
                  <option key={k} value={k}>
                    {v.display}
                  </option>
                ))}
              </select>
            </div>
            <div>
              <label className="block text-xs font-semibold text-slate-700 uppercase mb-1">Units Needed</label>
              <input
                type="number"
                min={1}
                max={100}
                required
                value={shortageForm.units_needed}
                onChange={(e) => setShortageForm({ ...shortageForm, units_needed: e.target.value })}
                className="w-full px-3 py-2 text-sm bg-slate-50 border border-slate-200 rounded-lg"
              />
            </div>
          </div>

          <div className="grid grid-cols-2 gap-3">
            <div>
              <label className="block text-xs font-semibold text-slate-700 uppercase mb-1">Component Type</label>
              <select
                required
                value={shortageForm.component_type}
                onChange={(e) => setShortageForm({ ...shortageForm, component_type: e.target.value })}
                className="w-full px-3 py-2 text-sm bg-slate-50 border border-slate-200 rounded-lg"
              >
                <option value="">-- Select Component --</option>
                {components.map((c) => (
                  <option key={c.id} value={String(c.id)}>
                    {c.name}
                  </option>
                ))}
              </select>
            </div>
            <div>
              <label className="block text-xs font-semibold text-slate-700 uppercase mb-1">Urgency</label>
              <select
                value={shortageForm.urgency}
                onChange={(e) => setShortageForm({ ...shortageForm, urgency: e.target.value })}
                className="w-full px-3 py-2 text-sm bg-slate-50 border border-slate-200 rounded-lg"
              >
                <option value="EMERGENCY_CODE_RED">Emergency Code Red</option>
                <option value="URGENT">Urgent Clinical Need</option>
                <option value="ROUTINE">Routine Restock</option>
              </select>
            </div>
          </div>

          <div>
            <label className="block text-xs font-semibold text-slate-700 uppercase mb-1">Clinical Reason</label>
            <textarea
              required
              rows={3}
              value={shortageForm.clinical_reason}
              onChange={(e) => setShortageForm({ ...shortageForm, clinical_reason: e.target.value })}
              className="w-full px-3 py-2 text-sm bg-slate-50 border border-slate-200 rounded-lg"
              placeholder="Explain clinical demand or reserve depletion..."
            />
          </div>

          <div className="flex items-center justify-end gap-3 pt-3 border-t border-slate-100">
            <button
              type="button"
              onClick={() => setIsReportModalOpen(false)}
              className="px-4 py-2 text-xs font-semibold text-slate-600 hover:bg-slate-100 rounded-lg transition"
            >
              Cancel
            </button>
            <button
              type="submit"
              disabled={submitting || !shortageForm.blood_bank || !shortageForm.component_type}
              className="px-4 py-2 text-xs font-bold text-white bg-rose-600 hover:bg-rose-700 rounded-lg transition disabled:opacity-50"
            >
              {submitting ? "Submitting..." : "Submit Shortage & Compute DSS"}
            </button>
          </div>
        </form>
      </Modal>

      {/* Modal: Direct Transfer Request */}
      <Modal
        isOpen={isDirectTransferOpen}
        onClose={() => setIsDirectTransferOpen(false)}
        title="Initiate Inter-Bank Transfer Request"
      >
        <ErrorAlert message={error} onDismiss={() => setError(null)} />
        <form onSubmit={handleCreateDirectTransfer} className="space-y-4">
          <div className="grid grid-cols-2 gap-3">
            <div>
              <label className="block text-xs font-semibold text-slate-700 uppercase mb-1">Requesting Bank</label>
              <select
                required
                disabled={!isSystemAdmin && Boolean(user?.blood_bank)}
                value={transferForm.requesting_bank}
                onChange={(e) => setTransferForm({ ...transferForm, requesting_bank: e.target.value })}
                className="w-full px-3 py-2 text-sm bg-slate-50 border border-slate-200 rounded-lg disabled:opacity-70"
              >
                <option value="">-- Select --</option>
                {bloodBanks.map((b) => (
                  <option key={b.id} value={b.id}>
                    {b.name}
                  </option>
                ))}
              </select>
            </div>
            <div>
              <label className="block text-xs font-semibold text-slate-700 uppercase mb-1">Supplying Bank</label>
              <select
                required
                value={transferForm.supplying_bank}
                onChange={(e) => setTransferForm({ ...transferForm, supplying_bank: e.target.value })}
                className="w-full px-3 py-2 text-sm bg-slate-50 border border-slate-200 rounded-lg"
              >
                <option value="">-- Select Partner --</option>
                {bloodBanks
                  .filter((b) => String(b.id) !== String(transferForm.requesting_bank))
                  .map((b) => (
                    <option key={b.id} value={b.id}>
                      {b.name}
                    </option>
                  ))}
              </select>
            </div>
          </div>

          <div className="grid grid-cols-3 gap-3">
            <div>
              <label className="block text-xs font-semibold text-slate-700 uppercase mb-1">Blood Group</label>
              <select
                value={transferForm.blood_group}
                onChange={(e) => setTransferForm({ ...transferForm, blood_group: e.target.value })}
                className="w-full px-3 py-2 text-sm bg-slate-50 border border-slate-200 rounded-lg"
              >
                {Object.entries(BLOOD_GROUPS).map(([k, v]) => (
                  <option key={k} value={k}>
                    {v.display}
                  </option>
                ))}
              </select>
            </div>
            <div>
              <label className="block text-xs font-semibold text-slate-700 uppercase mb-1">Component</label>
              <select
                required
                value={transferForm.component_type}
                onChange={(e) => setTransferForm({ ...transferForm, component_type: e.target.value })}
                className="w-full px-3 py-2 text-sm bg-slate-50 border border-slate-200 rounded-lg"
              >
                <option value="">-- Select --</option>
                {components.map((c) => (
                  <option key={c.id} value={String(c.id)}>
                    {c.name}
                  </option>
                ))}
              </select>
            </div>
            <div>
              <label className="block text-xs font-semibold text-slate-700 uppercase mb-1">Units</label>
              <input
                type="number"
                min={1}
                max={50}
                required
                value={transferForm.units_requested}
                onChange={(e) => setTransferForm({ ...transferForm, units_requested: e.target.value })}
                className="w-full px-3 py-2 text-sm bg-slate-50 border border-slate-200 rounded-lg"
              />
            </div>
          </div>

          <div>
            <label className="block text-xs font-semibold text-slate-700 uppercase mb-1">Priority</label>
            <select
              value={transferForm.priority}
              onChange={(e) => setTransferForm({ ...transferForm, priority: e.target.value })}
              className="w-full px-3 py-2 text-sm bg-slate-50 border border-slate-200 rounded-lg"
            >
              <option value="EMERGENCY_CODE_RED">Emergency Code Red</option>
              <option value="URGENT">Urgent Clinical Need</option>
              <option value="ROUTINE">Routine Restock</option>
            </select>
          </div>

          <div>
            <label className="block text-xs font-semibold text-slate-700 uppercase mb-1">Clinical Justification</label>
            <textarea
              required
              rows={2}
              value={transferForm.clinical_justification}
              onChange={(e) => setTransferForm({ ...transferForm, clinical_justification: e.target.value })}
              className="w-full px-3 py-2 text-sm bg-slate-50 border border-slate-200 rounded-lg"
              placeholder="Clinical need for inter-bank unit transfer..."
            />
          </div>

          <div className="flex items-center justify-end gap-3 pt-3 border-t border-slate-100">
            <button
              type="button"
              onClick={() => setIsDirectTransferOpen(false)}
              className="px-4 py-2 text-xs font-semibold text-slate-600 hover:bg-slate-100 rounded-lg transition"
            >
              Cancel
            </button>
            <button
              type="submit"
              disabled={submitting || !transferForm.requesting_bank || !transferForm.supplying_bank || !transferForm.component_type}
              className="px-4 py-2 text-xs font-bold text-white bg-rose-600 hover:bg-rose-700 rounded-lg transition disabled:opacity-50"
            >
              {submitting ? "Initiating..." : "Submit Transfer Request"}
            </button>
          </div>
        </form>
      </Modal>
    </div>
  );
};
