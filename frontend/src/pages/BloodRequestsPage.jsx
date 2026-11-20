import React, { useState, useEffect } from "react";
import {
  GitPullRequest,
  Plus,
  AlertTriangle,
  Clock,
  CheckCircle2,
  ShieldCheck,
  User,
  Building,
  Check
} from "lucide-react";
import {
  getRequisitions,
  createRequisition,
  allocateRequisitionUnit
} from "../api/requisitions";
import { getInventoryUnits } from "../api/inventory";
import { SearchFilterBar } from "../components/common/SearchFilterBar";
import { Modal } from "../components/common/Modal";
import { LoadingSpinner } from "../components/common/LoadingSpinner";
import { EmptyState } from "../components/common/EmptyState";
import { ErrorAlert } from "../components/common/ErrorAlert";
import { Badge } from "../components/common/Badge";
import { REQUISITION_URGENCY, BLOOD_GROUPS } from "../utils/constants";
import { formatDateTime } from "../utils/formatters";

export const BloodRequestsPage = () => {
  const [requisitions, setRequisitions] = useState([]);
  const [availableUnits, setAvailableUnits] = useState([]);
  const [loading, setLoading] = useState(true);
  const [searchQuery, setSearchQuery] = useState("");
  const [urgencyFilter, setUrgencyFilter] = useState("ALL");
  const [statusFilter, setStatusFilter] = useState("ALL");
  const [isCreateModalOpen, setIsCreateModalOpen] = useState(false);
  const [isAllocateModalOpen, setIsAllocateModalOpen] = useState(false);
  const [selectedReq, setSelectedReq] = useState(null);
  const [selectedUnitId, setSelectedUnitId] = useState("");
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState(null);

  const [formData, setFormData] = useState({
    hospital: "hosp-001",
    target_blood_bank: "bb-001",
    patient_token: "",
    urgency: "EMERGENCY_CODE_RED",
    clinical_indication: "",
    blood_group: "O_NEGATIVE",
    component: "comp-prbc",
    quantity: 2
  });

  const loadData = async () => {
    setLoading(true);
    try {
      const [reqData, invData] = await Promise.all([
        getRequisitions(),
        getInventoryUnits()
      ]);
      setRequisitions(reqData);
      setAvailableUnits(invData.filter((u) => u.is_allocatable));
    } catch (err) {
      console.error(err);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    loadData();
  }, []);

  const handleCreateRequisition = async (e) => {
    e.preventDefault();
    setSubmitting(true);
    setError(null);
    try {
      const newReq = await createRequisition(formData);
      setRequisitions([newReq, ...requisitions]);
      setIsCreateModalOpen(false);
      setFormData({
        hospital: "hosp-001",
        target_blood_bank: "bb-001",
        patient_token: "",
        urgency: "EMERGENCY_CODE_RED",
        clinical_indication: "",
        blood_group: "O_NEGATIVE",
        component: "comp-prbc",
        quantity: 2
      });
    } catch (err) {
      setError(err.message || "Failed to create requisition");
    } finally {
      setSubmitting(false);
    }
  };

  const handleOpenAllocate = (req) => {
    setSelectedReq(req);
    setIsAllocateModalOpen(true);
    // Find compatible unit
    const reqGroup = req.items?.[0]?.blood_group;
    const compatible = availableUnits.filter(
      (u) => !reqGroup || u.blood_group === reqGroup || u.blood_group === "O_NEGATIVE"
    );
    if (compatible.length > 0) {
      setSelectedUnitId(compatible[0].id);
    }
  };

  const handleConfirmAllocation = async (e) => {
    e.preventDefault();
    if (!selectedReq || !selectedUnitId) return;
    setSubmitting(true);
    setError(null);
    try {
      await allocateRequisitionUnit(selectedReq.id, selectedUnitId);
      setIsAllocateModalOpen(false);
      loadData();
    } catch (err) {
      setError(err.message || "Allocation failed");
    } finally {
      setSubmitting(false);
    }
  };

  const filteredRequisitions = requisitions.filter((r) => {
    const q = searchQuery.toLowerCase();
    const matchesSearch =
      r.requisition_number?.toLowerCase().includes(q) ||
      r.patient_token?.toLowerCase().includes(q) ||
      r.hospital_name?.toLowerCase().includes(q) ||
      r.clinical_indication?.toLowerCase().includes(q);
    const matchesUrgency =
      urgencyFilter === "ALL" || r.urgency === urgencyFilter;
    const matchesStatus =
      statusFilter === "ALL" || r.status === statusFilter;

    return matchesSearch && matchesUrgency && matchesStatus;
  });

  return (
    <div className="space-y-6">
      {/* Header */}
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-black tracking-tight text-slate-900">
            Clinical Blood Requisitions
          </h1>
          <p className="text-sm text-slate-500 mt-1">
            Emergency patient transfusions, urgency triage, ABO crossmatching & atomic unit reservation.
          </p>
        </div>

        <button
          onClick={() => setIsCreateModalOpen(true)}
          className="inline-flex items-center gap-2 px-4 py-2 bg-rose-600 hover:bg-rose-700 text-white text-sm font-semibold rounded-lg shadow-xs transition"
        >
          <Plus className="w-4 h-4" />
          Create Blood Request
        </button>
      </div>

      {/* Filter and Search */}
      <SearchFilterBar
        searchQuery={searchQuery}
        onSearchChange={setSearchQuery}
        searchPlaceholder="Search requisition ID, patient token, clinical indication..."
        filters={[
          {
            value: urgencyFilter,
            onChange: setUrgencyFilter,
            options: [
              { label: "All Urgencies", value: "ALL" },
              { label: "Emergency Code Red", value: "EMERGENCY_CODE_RED" },
              { label: "Urgent", value: "URGENT" },
              { label: "Routine Surgery", value: "ROUTINE" }
            ]
          },
          {
            value: statusFilter,
            onChange: setStatusFilter,
            options: [
              { label: "All Statuses", value: "ALL" },
              { label: "Pending", value: "PENDING" },
              { label: "Partially Allocated", value: "PARTIALLY_ALLOCATED" },
              { label: "Allocated", value: "ALLOCATED" }
            ]
          }
        ]}
        onReset={() => {
          setSearchQuery("");
          setUrgencyFilter("ALL");
          setStatusFilter("ALL");
        }}
      />

      {loading ? (
        <LoadingSpinner message="Loading clinical requisitions and crossmatch statuses..." />
      ) : filteredRequisitions.length === 0 ? (
        <EmptyState
          title="No requisitions found"
          description="Submit a new clinical requisition or reset search filters."
          actionLabel="New Blood Requisition"
          onAction={() => setIsCreateModalOpen(true)}
        />
      ) : (
        <div className="space-y-4">
          {filteredRequisitions.map((req) => (
            <div
              key={req.id}
              className={`bg-white rounded-2xl border p-5 shadow-xs transition ${
                req.urgency === "EMERGENCY_CODE_RED"
                  ? "border-rose-300 ring-1 ring-rose-200"
                  : "border-slate-200"
              }`}
            >
              <div className="flex flex-col lg:flex-row lg:items-center justify-between gap-4">
                <div className="space-y-1.5 flex-1">
                  <div className="flex flex-wrap items-center gap-2">
                    <span className="font-mono font-bold text-base text-slate-900">
                      {req.requisition_number}
                    </span>
                    <Badge urgency={req.urgency}>{req.urgency_display}</Badge>
                    <Badge status={req.status}>{req.status_display}</Badge>
                  </div>

                  <p className="text-sm font-semibold text-slate-800">
                    {req.hospital_name} &bull; Target: {req.target_blood_bank_name}
                  </p>

                  <div className="flex items-center gap-4 text-xs text-slate-500">
                    <span>
                      Patient Token: <span className="font-mono font-bold text-slate-800">{req.patient_token}</span>
                    </span>
                    <span>Required By: <span className="font-semibold text-slate-700">{formatDateTime(req.required_by)}</span></span>
                  </div>

                  <p className="text-xs text-slate-600 italic bg-slate-50 p-2.5 rounded-lg border border-slate-100">
                    Clinical Note: {req.clinical_indication}
                  </p>
                </div>

                {/* Items & Allocation Summary */}
                <div className="flex flex-col sm:flex-row items-start sm:items-center gap-4 border-t lg:border-t-0 lg:border-l border-slate-100 pt-4 lg:pt-0 lg:pl-6">
                  <div className="space-y-2">
                    {req.items?.map((item, idx) => (
                      <div key={idx} className="flex items-center gap-3 text-xs">
                        <span className="inline-flex items-center justify-center w-8 h-8 rounded-lg bg-rose-100 text-rose-700 font-bold border border-rose-200">
                          {item.blood_group_display || item.blood_group}
                        </span>
                        <div>
                          <div className="font-bold text-slate-800">
                            {item.component_name}
                          </div>
                          <div className="text-slate-500">
                            Allocated: <span className="font-bold text-slate-800">{item.units_allocated}</span> / {item.units_requested} Units
                          </div>
                        </div>
                      </div>
                    ))}
                  </div>

                  <div className="shrink-0">
                    <button
                      onClick={() => handleOpenAllocate(req)}
                      className="px-4 py-2 text-xs font-bold text-white bg-rose-600 hover:bg-rose-700 rounded-lg shadow-xs transition"
                    >
                      Allocate Unit
                    </button>
                  </div>
                </div>
              </div>
            </div>
          ))}
        </div>
      )}

      {/* Modal: Create Requisition */}
      <Modal
        isOpen={isCreateModalOpen}
        onClose={() => setIsCreateModalOpen(false)}
        title="Submit Emergency Clinical Requisition"
      >
        <ErrorAlert message={error} onDismiss={() => setError(null)} />
        <form onSubmit={handleCreateRequisition} className="space-y-4">
          <div className="grid grid-cols-2 gap-3">
            <div>
              <label className="block text-xs font-semibold text-slate-700 uppercase mb-1">
                Patient Token / Bed Number
              </label>
              <input
                type="text"
                required
                value={formData.patient_token}
                onChange={(e) =>
                  setFormData({ ...formData, patient_token: e.target.value })
                }
                className="w-full px-3 py-2 text-sm bg-slate-50 border border-slate-200 rounded-lg focus:outline-hidden focus:ring-2 focus:ring-rose-500 focus:bg-white"
                placeholder="PT-ER-901"
              />
            </div>
            <div>
              <label className="block text-xs font-semibold text-slate-700 uppercase mb-1">
                Triage Urgency
              </label>
              <select
                value={formData.urgency}
                onChange={(e) =>
                  setFormData({ ...formData, urgency: e.target.value })
                }
                className="w-full px-3 py-2 text-sm bg-slate-50 border border-slate-200 rounded-lg text-slate-700 focus:outline-hidden focus:ring-2 focus:ring-rose-500 focus:bg-white"
              >
                <option value="EMERGENCY_CODE_RED">Emergency Code Red (Immediate)</option>
                <option value="URGENT">Urgent Need (&lt;4 Hours)</option>
                <option value="ROUTINE">Routine Elective (&lt;24 Hours)</option>
              </select>
            </div>
          </div>

          <div className="grid grid-cols-2 gap-3">
            <div>
              <label className="block text-xs font-semibold text-slate-700 uppercase mb-1">
                Required Blood Group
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
                Units Requested
              </label>
              <input
                type="number"
                min="1"
                max="10"
                required
                value={formData.quantity}
                onChange={(e) =>
                  setFormData({ ...formData, quantity: parseInt(e.target.value) })
                }
                className="w-full px-3 py-2 text-sm bg-slate-50 border border-slate-200 rounded-lg focus:outline-hidden focus:ring-2 focus:ring-rose-500 focus:bg-white"
              />
            </div>
          </div>

          <div>
            <label className="block text-xs font-semibold text-slate-700 uppercase mb-1">
              Clinical Indication & Diagnosis
            </label>
            <textarea
              required
              rows={3}
              value={formData.clinical_indication}
              onChange={(e) =>
                setFormData({ ...formData, clinical_indication: e.target.value })
              }
              className="w-full px-3 py-2 text-sm bg-slate-50 border border-slate-200 rounded-lg focus:outline-hidden focus:ring-2 focus:ring-rose-500 focus:bg-white"
              placeholder="e.g. Acute hemorrhagic shock post motor vehicle collision (Hb 6.4 g/dL)"
            />
          </div>

          <div className="flex items-center justify-end gap-3 pt-3 border-t border-slate-100">
            <button
              type="button"
              onClick={() => setIsCreateModalOpen(false)}
              className="px-4 py-2 text-xs font-semibold text-slate-600 hover:bg-slate-100 rounded-lg transition"
            >
              Cancel
            </button>
            <button
              type="submit"
              disabled={submitting}
              className="px-4 py-2 text-xs font-bold text-white bg-rose-600 hover:bg-rose-700 rounded-lg shadow-xs transition disabled:opacity-50"
            >
              {submitting ? "Submitting..." : "Submit Requisition"}
            </button>
          </div>
        </form>
      </Modal>

      {/* Modal: Allocate Unit */}
      <Modal
        isOpen={isAllocateModalOpen}
        onClose={() => setIsAllocateModalOpen(false)}
        title="Clinical Unit Allocation & Crossmatch"
      >
        <ErrorAlert message={error} onDismiss={() => setError(null)} />
        <form onSubmit={handleConfirmAllocation} className="space-y-4">
          <div className="p-3 bg-slate-50 rounded-xl border border-slate-200 text-xs space-y-1">
            <div className="font-bold text-slate-800">
              Requisition: {selectedReq?.requisition_number}
            </div>
            <div className="text-slate-600">
              Hospital: {selectedReq?.hospital_name} | Patient: {selectedReq?.patient_token}
            </div>
            <div className="text-slate-600">
              Requirement: {selectedReq?.items?.[0]?.blood_group_display} ({selectedReq?.items?.[0]?.component_name})
            </div>
          </div>

          <div className="p-3 bg-amber-50 rounded-xl border border-amber-200 text-xs text-amber-900 flex items-start gap-2">
            <AlertTriangle className="w-4 h-4 text-amber-600 shrink-0 mt-0.5" />
            <div>
              <span className="font-bold">Clinical Safety Protocol:</span> System ABO compatibility is a decision support recommendation. Authorized laboratory crossmatch verification is required prior to infusion.
            </div>
          </div>

          <div>
            <label className="block text-xs font-semibold text-slate-700 uppercase mb-1">
              Select Certified In-Stock Unit to Allocate
            </label>
            <select
              value={selectedUnitId}
              onChange={(e) => setSelectedUnitId(e.target.value)}
              className="w-full px-3 py-2 text-sm bg-slate-50 border border-slate-200 rounded-lg text-slate-700 focus:outline-hidden focus:ring-2 focus:ring-rose-500 focus:bg-white"
            >
              {availableUnits.map((u) => (
                <option key={u.id} value={u.id}>
                  {u.unit_barcode} - {u.blood_group_display} {u.component_name} ({u.storage_unit_name})
                </option>
              ))}
            </select>
          </div>

          <div className="flex items-center justify-end gap-3 pt-3 border-t border-slate-100">
            <button
              type="button"
              onClick={() => setIsAllocateModalOpen(false)}
              className="px-4 py-2 text-xs font-semibold text-slate-600 hover:bg-slate-100 rounded-lg transition"
            >
              Cancel
            </button>
            <button
              type="submit"
              disabled={submitting || !selectedUnitId}
              className="px-4 py-2 text-xs font-bold text-white bg-rose-600 hover:bg-rose-700 rounded-lg shadow-xs transition disabled:opacity-50"
            >
              {submitting ? "Allocating..." : "Authorize & Reserve Unit"}
            </button>
          </div>
        </form>
      </Modal>
    </div>
  );
};
