import React, { useState, useEffect } from "react";
import { Link, useNavigate } from "react-router-dom";
import {
  Share2,
  AlertTriangle,
  ArrowRight,
  ShieldCheck,
  CheckCircle2,
  MapPin,
  Clock,
  Sparkles,
  Truck,
  Plus,
  Scale
} from "lucide-react";
import {
  getShortages,
  reportShortage,
  getTransferRecommendations,
  initiateTransfer,
  getSurplusInventory
} from "../api/transfers";
import { SearchFilterBar } from "../components/common/SearchFilterBar";
import { Modal } from "../components/common/Modal";
import { LoadingSpinner } from "../components/common/LoadingSpinner";
import { EmptyState } from "../components/common/EmptyState";
import { ErrorAlert } from "../components/common/ErrorAlert";
import { Badge } from "../components/common/Badge";
import { BLOOD_GROUPS } from "../utils/constants";
import { formatDateTime } from "../utils/formatters";

export const InterBankSharingPage = () => {
  const [activeTab, setActiveTab] = useState("shortages"); // "shortages" or "surplus"
  const [shortages, setShortages] = useState([]);
  const [surplus, setSurplus] = useState([]);
  const [recommendations, setRecommendations] = useState([]);
  const [loading, setLoading] = useState(true);
  const [selectedShortage, setSelectedShortage] = useState(null);
  const [isReportModalOpen, setIsReportModalOpen] = useState(false);
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState(null);
  const [transferSuccess, setTransferSuccess] = useState(null);

  const navigate = useNavigate();

  const [formData, setFormData] = useState({
    blood_bank: "bb-001",
    blood_group: "O_NEGATIVE",
    component: "comp-prbc",
    quantity_needed: 4,
    priority: "EMERGENCY_CODE_RED",
    reason: "Trauma ICU surge depleted O- buffer below minimum 5 units"
  });

  const loadData = async () => {
    setLoading(true);
    try {
      const [shortagesData, surplusData] = await Promise.all([
        getShortages(),
        getSurplusInventory()
      ]);
      setShortages(shortagesData);
      setSurplus(surplusData);

      if (shortagesData.length > 0) {
        setSelectedShortage(shortagesData[0]);
        const recs = await getTransferRecommendations(shortagesData[0].id);
        setRecommendations(recs);
      }
    } catch (err) {
      console.error(err);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    loadData();
  }, []);

  const handleSelectShortage = async (shortage) => {
    setSelectedShortage(shortage);
    try {
      const recs = await getTransferRecommendations(shortage.id);
      setRecommendations(recs);
    } catch (err) {
      console.error(err);
    }
  };

  const handleReportShortage = async (e) => {
    e.preventDefault();
    setSubmitting(true);
    setError(null);
    try {
      const newShortage = await reportShortage(formData);
      setShortages([newShortage, ...shortages]);
      setSelectedShortage(newShortage);
      const recs = await getTransferRecommendations(newShortage.id);
      setRecommendations(recs);
      setIsReportModalOpen(false);
    } catch (err) {
      setError(err.message || "Failed to submit shortage report");
    } finally {
      setSubmitting(false);
    }
  };

  const handleInitiateTransfer = async (rec) => {
    if (!selectedShortage) return;
    setSubmitting(true);
    setError(null);
    try {
      const transfer = await initiateTransfer({
        shortage_id: selectedShortage.id,
        supplying_bank_id: rec.supplying_bank_id,
        quantity: selectedShortage.quantity_needed,
        recommendation_id: rec.id
      });
      setTransferSuccess(
        `Transfer order ${transfer.transfer_number} initiated successfully! Redirecting to tracking...`
      );
      setTimeout(() => {
        navigate("/transfers");
      }, 1500);
    } catch (err) {
      setError(err.message || "Failed to initiate transfer");
      setSubmitting(false);
    }
  };

  return (
    <div className="space-y-6">
      {/* Header */}
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-black tracking-tight text-slate-900">
            Inter-Bank Blood Sharing DSS
          </h1>
          <p className="text-sm text-slate-500 mt-1">
            Decision Support System (DSS) calculating Transfer Feasibility Index (TFI), transit constraints, and cold-chain compatibility.
          </p>
        </div>

        <button
          onClick={() => setIsReportModalOpen(true)}
          className="inline-flex items-center gap-2 px-4 py-2 bg-rose-600 hover:bg-rose-700 text-white text-sm font-semibold rounded-lg shadow-xs transition"
        >
          <Plus className="w-4 h-4" />
          Report Regional Shortage
        </button>
      </div>

      {transferSuccess && (
        <div className="p-4 bg-emerald-50 border border-emerald-200 text-emerald-800 rounded-xl text-sm font-bold flex items-center gap-2">
          <CheckCircle2 className="w-5 h-5 text-emerald-600" />
          {transferSuccess}
        </div>
      )}

      {/* Tabs */}
      <div className="flex border-b border-slate-200 gap-6 text-sm font-bold">
        <button
          onClick={() => setActiveTab("shortages")}
          className={`pb-3 border-b-2 transition ${
            activeTab === "shortages"
              ? "border-rose-600 text-rose-600"
              : "border-transparent text-slate-500 hover:text-slate-800"
          }`}
        >
          Active Shortages & DSS Feasibility ({shortages.length})
        </button>
        <button
          onClick={() => setActiveTab("surplus")}
          className={`pb-3 border-b-2 transition ${
            activeTab === "surplus"
              ? "border-rose-600 text-rose-600"
              : "border-transparent text-slate-500 hover:text-slate-800"
          }`}
        >
          Regional Surplus Inventory Directory ({surplus.length})
        </button>
      </div>

      {loading ? (
        <LoadingSpinner message="Evaluating regional transfer feasibility and distance matrix..." />
      ) : activeTab === "shortages" ? (
        <div className="grid grid-cols-1 lg:grid-cols-12 gap-6">
          {/* Left Column: Shortages List */}
          <div className="lg:col-span-5 space-y-3">
            <h3 className="text-sm font-bold uppercase text-slate-500 tracking-wider">
              Reported Shortages
            </h3>

            {shortages.map((s) => (
              <div
                key={s.id}
                onClick={() => handleSelectShortage(s)}
                className={`p-4 rounded-2xl border cursor-pointer transition ${
                  selectedShortage?.id === s.id
                    ? "bg-rose-50/70 border-rose-300 ring-2 ring-rose-500/20"
                    : "bg-white border-slate-200 hover:border-slate-300"
                }`}
              >
                <div className="flex items-center justify-between mb-2">
                  <span className="font-mono text-xs font-bold text-slate-700">
                    {s.report_number}
                  </span>
                  <Badge urgency={s.priority}>{s.priority_display || s.priority}</Badge>
                </div>

                <div className="flex items-center gap-2 mb-1">
                  <span className="inline-flex items-center justify-center w-7 h-7 rounded-md bg-rose-600 text-white font-bold text-xs">
                    {s.blood_group_display || s.blood_group}
                  </span>
                  <span className="text-sm font-bold text-slate-900">
                    {s.component_name}
                  </span>
                </div>

                <p className="text-xs text-slate-600 font-medium">
                  {s.blood_bank_name} &bull; Deficit: <span className="font-bold text-rose-700">{s.quantity_needed} Units</span>
                </p>

                <p className="text-[11px] text-slate-500 mt-2 line-clamp-2 italic">
                  "{s.reason}"
                </p>
              </div>
            ))}
          </div>

          {/* Right Column: DSS Recommendations Engine */}
          <div className="lg:col-span-7 space-y-4">
            <div className="bg-white p-5 rounded-2xl border border-slate-200 shadow-xs">
              <div className="flex items-center justify-between mb-3">
                <div className="flex items-center gap-2">
                  <div className="p-2 rounded-lg bg-indigo-50 text-indigo-600">
                    <Sparkles className="w-5 h-5" />
                  </div>
                  <div>
                    <h3 className="text-base font-bold text-slate-900">
                      Transfer Feasibility Index (TFI) DSS
                    </h3>
                    <p className="text-xs text-slate-500">
                      Multi-criteria decision support scoring for {selectedShortage?.blood_group_display} deficit
                    </p>
                  </div>
                </div>

                <span className="text-xs font-semibold px-2.5 py-1 bg-indigo-50 text-indigo-700 rounded-full border border-indigo-200">
                  Human Clearance Mandatory
                </span>
              </div>

              {recommendations.length === 0 ? (
                <EmptyState
                  title="No candidate supplier banks found"
                  description="No participating blood banks currently hold surplus matching this blood group and component within allowable distance."
                />
              ) : (
                <div className="space-y-4 mt-4">
                  {recommendations.map((rec) => (
                    <div
                      key={rec.id}
                      className="p-4 rounded-xl border border-slate-200 bg-slate-50/50 hover:bg-slate-50 transition space-y-3"
                    >
                      <div className="flex items-start justify-between">
                        <div>
                          <h4 className="text-sm font-bold text-slate-900">
                            {rec.supplying_bank_name}
                          </h4>
                          <p className="text-xs text-slate-500">
                            Location: {rec.supplying_bank_city || "Regional Network"}
                          </p>
                        </div>

                        {/* Composite TFI Score */}
                        <div className="text-right">
                          <div className="text-xs text-slate-500 font-medium">TFI Feasibility Score</div>
                          <div className="text-xl font-black text-indigo-600">
                            {(rec.composite_tfi_score * 100).toFixed(0)}%
                          </div>
                        </div>
                      </div>

                      {/* Criteria Breakdown Grid */}
                      <div className="grid grid-cols-2 sm:grid-cols-4 gap-2 text-xs">
                        <div className="p-2 rounded-lg bg-white border border-slate-200">
                          <span className="text-slate-400 block text-[10px] uppercase font-bold">Distance</span>
                          <span className="font-bold text-slate-800">{rec.distance_km} km</span>
                        </div>
                        <div className="p-2 rounded-lg bg-white border border-slate-200">
                          <span className="text-slate-400 block text-[10px] uppercase font-bold">Transit Time</span>
                          <span className="font-bold text-slate-800">{rec.estimated_transit_hours} hrs</span>
                        </div>
                        <div className="p-2 rounded-lg bg-white border border-slate-200">
                          <span className="text-slate-400 block text-[10px] uppercase font-bold">ABO Match</span>
                          <span className="font-bold text-emerald-600">100% Compatible</span>
                        </div>
                        <div className="p-2 rounded-lg bg-white border border-slate-200">
                          <span className="text-slate-400 block text-[10px] uppercase font-bold">Surplus Stock</span>
                          <span className="font-bold text-slate-800">{rec.available_surplus_units || 4} Units</span>
                        </div>
                      </div>

                      <div className="flex items-center justify-between pt-2 border-t border-slate-200">
                        <div className="text-[11px] text-slate-500 italic">
                          Cold-chain requirements: 2°C to 6°C verified container
                        </div>

                        <button
                          onClick={() => handleInitiateTransfer(rec)}
                          disabled={submitting}
                          className="inline-flex items-center gap-1.5 px-4 py-2 bg-rose-600 hover:bg-rose-700 text-white text-xs font-bold rounded-lg shadow-xs transition disabled:opacity-50"
                        >
                          <Truck className="w-3.5 h-3.5" />
                          Authorize Transfer Dispatch
                        </button>
                      </div>
                    </div>
                  ))}
                </div>
              )}
            </div>
          </div>
        </div>
      ) : (
        /* Surplus Directory Table */
        <div className="bg-white rounded-2xl border border-slate-200 overflow-hidden shadow-xs">
          <div className="p-4 border-b border-slate-100 flex items-center justify-between">
            <h3 className="text-sm font-bold text-slate-800">
              Validated Surplus Inventory Across Regional Grid
            </h3>
            <span className="text-xs text-slate-500">
              Only certified, non-expired, allocatable units are shown.
            </span>
          </div>

          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs text-slate-600">
              <thead className="bg-slate-50 border-b border-slate-200 text-slate-700 font-semibold uppercase">
                <tr>
                  <th className="px-5 py-3.5">Supplying Blood Bank</th>
                  <th className="px-4 py-3.5">Blood Group</th>
                  <th className="px-4 py-3.5">Component</th>
                  <th className="px-4 py-3.5">Eligible Surplus Units</th>
                  <th className="px-4 py-3.5">Storage Cold Chain</th>
                  <th className="px-4 py-3.5 text-right">Sharing Status</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {surplus.map((item, idx) => (
                  <tr key={idx} className="hover:bg-slate-50/80 transition">
                    <td className="px-5 py-4 font-bold text-slate-900">
                      {item.blood_bank_name}
                    </td>
                    <td className="px-4 py-4">
                      <span className="inline-flex items-center justify-center w-7 h-7 rounded-md bg-rose-100 text-rose-700 font-bold">
                        {item.blood_group_display || item.blood_group}
                      </span>
                    </td>
                    <td className="px-4 py-4 font-semibold text-slate-800">
                      {item.component_name}
                    </td>
                    <td className="px-4 py-4 font-bold text-emerald-700">
                      {item.surplus_quantity} Units Available
                    </td>
                    <td className="px-4 py-4 text-slate-600">
                      {item.storage_spec || "Monitored 2-6°C"}
                    </td>
                    <td className="px-4 py-4 text-right">
                      <span className="inline-flex items-center gap-1 text-xs font-semibold text-emerald-700 bg-emerald-50 px-2.5 py-1 rounded-full border border-emerald-200">
                        <CheckCircle2 className="w-3.5 h-3.5" />
                        Available to Share
                      </span>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      )}

      {/* Modal: Report Shortage */}
      <Modal
        isOpen={isReportModalOpen}
        onClose={() => setIsReportModalOpen(false)}
        title="Report Regional Blood Shortage"
      >
        <ErrorAlert message={error} onDismiss={() => setError(null)} />
        <form onSubmit={handleReportShortage} className="space-y-4">
          <div className="grid grid-cols-2 gap-3">
            <div>
              <label className="block text-xs font-semibold text-slate-700 uppercase mb-1">
                Deficit Blood Group
              </label>
              <select
                value={formData.blood_group}
                onChange={(e) =>
                  setFormData({ ...formData, blood_group: e.target.value })
                }
                className="w-full px-3 py-2 text-sm bg-slate-50 border border-slate-200 rounded-lg text-slate-700 focus:outline-hidden focus:ring-2 focus:ring-rose-500 focus:bg-white"
              >
                {Object.entries(BLOOD_GROUPS).map(([k, v]) => (
                  <option key={k} value={k}>
                    {v.display}
                  </option>
                ))}
              </select>
            </div>
            <div>
              <label className="block text-xs font-semibold text-slate-700 uppercase mb-1">
                Units Deficit
              </label>
              <input
                type="number"
                min="1"
                max="20"
                required
                value={formData.quantity_needed}
                onChange={(e) =>
                  setFormData({
                    ...formData,
                    quantity_needed: parseInt(e.target.value)
                  })
                }
                className="w-full px-3 py-2 text-sm bg-slate-50 border border-slate-200 rounded-lg focus:outline-hidden focus:ring-2 focus:ring-rose-500 focus:bg-white"
              />
            </div>
          </div>

          <div className="grid grid-cols-2 gap-3">
            <div>
              <label className="block text-xs font-semibold text-slate-700 uppercase mb-1">
                Component Needed
              </label>
              <select
                value={formData.component}
                onChange={(e) =>
                  setFormData({ ...formData, component: e.target.value })
                }
                className="w-full px-3 py-2 text-sm bg-slate-50 border border-slate-200 rounded-lg text-slate-700 focus:outline-hidden focus:ring-2 focus:ring-rose-500 focus:bg-white"
              >
                <option value="comp-prbc">Packed Red Blood Cells (PRBC)</option>
                <option value="comp-ffp">Fresh Frozen Plasma (FFP)</option>
                <option value="comp-plt">Platelet Concentrate</option>
              </select>
            </div>
            <div>
              <label className="block text-xs font-semibold text-slate-700 uppercase mb-1">
                Priority Level
              </label>
              <select
                value={formData.priority}
                onChange={(e) =>
                  setFormData({ ...formData, priority: e.target.value })
                }
                className="w-full px-3 py-2 text-sm bg-slate-50 border border-slate-200 rounded-lg text-slate-700 focus:outline-hidden focus:ring-2 focus:ring-rose-500 focus:bg-white"
              >
                <option value="EMERGENCY_CODE_RED">Emergency Code Red (Immediate)</option>
                <option value="URGENT">Urgent Need (&lt;4 Hours)</option>
                <option value="ROUTINE">Anticipated Shortage</option>
              </select>
            </div>
          </div>

          <div>
            <label className="block text-xs font-semibold text-slate-700 uppercase mb-1">
              Shortage Justification & Clinical Need
            </label>
            <textarea
              required
              rows={3}
              value={formData.reason}
              onChange={(e) =>
                setFormData({ ...formData, reason: e.target.value })
              }
              className="w-full px-3 py-2 text-sm bg-slate-50 border border-slate-200 rounded-lg focus:outline-hidden focus:ring-2 focus:ring-rose-500 focus:bg-white"
              placeholder="e.g. Mass casualty trauma protocol activated; regional reserve depleted"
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
              disabled={submitting}
              className="px-4 py-2 text-xs font-bold text-white bg-rose-600 hover:bg-rose-700 rounded-lg shadow-xs transition disabled:opacity-50"
            >
              {submitting ? "Computing DSS..." : "Compute DSS Recommendations"}
            </button>
          </div>
        </form>
      </Modal>
    </div>
  );
};
