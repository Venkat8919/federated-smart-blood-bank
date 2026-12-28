import React, { useState, useEffect, useCallback } from "react";
import { Plus, AlertTriangle } from "lucide-react";
import { useAuth } from "../context/AuthContext";
import {
  getRequisitions,
  createRequisition,
  addItem,
  allocateRequisitionUnit,
  approveRequisition,
  rejectRequisition,
  dispatchRequisition,
  completeRequisition,
  cancelRequisition,
  getRequisitionShortageRecommendations
} from "../api/requisitions";
import { getInventoryUnits, getComponents } from "../api/inventory";
import { getBloodBanks, getHospitals } from "../api/hospitals";
import { SearchFilterBar } from "../components/common/SearchFilterBar";
import { Modal } from "../components/common/Modal";
import { LoadingSpinner } from "../components/common/LoadingSpinner";
import { EmptyState } from "../components/common/EmptyState";
import { ErrorAlert } from "../components/common/ErrorAlert";
import { Badge } from "../components/common/Badge";
import { CopyButton } from "../components/common/CopyButton";
import { BLOOD_GROUPS } from "../utils/constants";
import { formatDateTime, getBloodGroupDisplay } from "../utils/formatters";

const defaultRequiredBy = () => {
  const dt = new Date(Date.now() + 6 * 3600 * 1000);
  const pad = (n) => String(n).padStart(2, "0");
  // Local wall-clock format for <input type="datetime-local"> (avoids UTC offset shift)
  return `${dt.getFullYear()}-${pad(dt.getMonth() + 1)}-${pad(dt.getDate())}T${pad(dt.getHours())}:${pad(dt.getMinutes())}`;
};

export const BloodRequestsPage = () => {
  const { user, isSystemAdmin, isBankAdmin, isBankStaff, isHospitalStaff } = useAuth();
  const canAllocate = isSystemAdmin || isBankAdmin || isBankStaff;

  const [requisitions, setRequisitions] = useState([]);
  const [availableUnits, setAvailableUnits] = useState([]);
  const [hospitals, setHospitals] = useState([]);
  const [bloodBanks, setBloodBanks] = useState([]);
  const [components, setComponents] = useState([]);
  const [loading, setLoading] = useState(true);
  const [searchQuery, setSearchQuery] = useState("");
  const [urgencyFilter, setUrgencyFilter] = useState("ALL");
  const [statusFilter, setStatusFilter] = useState("ALL");
  const [isCreateModalOpen, setIsCreateModalOpen] = useState(false);
  const [isAllocateModalOpen, setIsAllocateModalOpen] = useState(false);
  const [selectedReq, setSelectedReq] = useState(null);
  const [selectedItem, setSelectedItem] = useState(null);
  const [selectedUnitId, setSelectedUnitId] = useState("");
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState(null);
  const [statusNotice, setStatusNotice] = useState(null);
  const [dssModalData, setDssModalData] = useState(null);

  const [formData, setFormData] = useState({
    requisition_number: "",
    hospital: user?.hospital || "",
    target_blood_bank: user?.blood_bank || "",
    patient_token: "",
    urgency: "EMERGENCY_CODE_RED",
    required_by: defaultRequiredBy(),
    blood_group: "O_NEGATIVE",
    component_type: "",
    units_requested: 1
  });

  const loadData = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const promises = [
        getRequisitions(),
        getHospitals(),
        getBloodBanks(),
        getComponents()
      ];
      if (canAllocate) {
        promises.push(getInventoryUnits({ is_available: true }));
      }
      const results = await Promise.all(promises);
      const [reqData, hospData, bankData, compData, invData] = results;

      setRequisitions(reqData);
      setHospitals(hospData);
      setBloodBanks(bankData);
      setComponents(compData);
      setAvailableUnits(invData ? invData.filter((u) => u.is_allocatable) : []);

      setFormData((prev) => ({
        ...prev,
        hospital: user?.hospital || prev.hospital || hospData[0]?.id || "",
        target_blood_bank: user?.blood_bank || prev.target_blood_bank || bankData[0]?.id || "",
        component_type: prev.component_type || (compData[0]?.id ? String(compData[0].id) : "")
      }));
    } catch (err) {
      setError(err.message || "Failed to load requisitions.");
    } finally {
      setLoading(false);
    }
  }, [canAllocate, user?.hospital, user?.blood_bank]);

  useEffect(() => {
    loadData();
  }, [loadData]);

  const handleCreateRequisition = async (e) => {
    e.preventDefault();
    setSubmitting(true);
    setError(null);
    try {
      const reqPayload = {
        requisition_number:
          formData.requisition_number.trim() ||
          `REQ-${Date.now().toString().slice(-8)}`,
        hospital: formData.hospital,
        target_blood_bank: formData.target_blood_bank,
        patient_token: formData.patient_token.trim(),
        urgency: formData.urgency,
        required_by: new Date(formData.required_by).toISOString()
      };
      const createdReq = await createRequisition(reqPayload);
      try {
        await addItem({
          requisition: createdReq.id,
          blood_group: formData.blood_group,
          component_type: parseInt(formData.component_type, 10),
          units_requested: parseInt(formData.units_requested, 10)
        });
      } catch (itemErr) {
        // Compensate so an orphan requisition without line items is never left active
        try {
          await cancelRequisition(
            createdReq.id,
            "Auto-cancelled: initial line item creation failed."
          );
        } catch {
          throw new Error(
            `Requisition ${createdReq.requisition_number} was created, adding the line item failed (${itemErr.message}), and auto-cancellation also failed. Cancel it manually.`
          );
        }
        throw new Error(
          `Requisition creation aborted and ${createdReq.requisition_number} cancelled because adding the line item failed: ${itemErr.message}`
        );
      }
      setIsCreateModalOpen(false);
      setFormData((prev) => ({
        ...prev,
        requisition_number: "",
        patient_token: "",
        required_by: defaultRequiredBy()
      }));
      await loadData();
    } catch (err) {
      setError(err.message || "Failed to create requisition.");
    } finally {
      setSubmitting(false);
    }
  };

  const handleOpenAllocate = (req, item) => {
    setSelectedReq(req);
    setSelectedItem(item);
    setError(null);
    const matching = availableUnits.filter(
      (u) =>
        String(u.blood_bank) === String(req.target_blood_bank) &&
        String(u.component_type) === String(item.component_type)
    );
    setSelectedUnitId(matching[0]?.id || "");
    setIsAllocateModalOpen(true);
  };

  const handleConfirmAllocation = async (e) => {
    e.preventDefault();
    if (!selectedItem || !selectedUnitId) return;
    setSubmitting(true);
    setError(null);
    try {
      // STRICTLY pass RequisitionItem UUID (selectedItem.id), never BloodRequisition UUID!
      await allocateRequisitionUnit(selectedItem.id, selectedUnitId);
      setIsAllocateModalOpen(false);
      await loadData();
    } catch (err) {
      setError(err.message || "Allocation failed.");
    } finally {
      setSubmitting(false);
    }
  };

  const allocatableForSelected = selectedReq && selectedItem
    ? availableUnits.filter(
        (u) =>
          String(u.blood_bank) === String(selectedReq.target_blood_bank) &&
          String(u.component_type) === String(selectedItem.component_type)
      )
    : [];

  const filteredRequisitions = requisitions.filter((r) => {
    const q = searchQuery.toLowerCase();
    const matchesSearch =
      r.requisition_number?.toLowerCase().includes(q) ||
      r.patient_token?.toLowerCase().includes(q) ||
      r.hospital_name?.toLowerCase().includes(q) ||
      r.target_blood_bank_name?.toLowerCase().includes(q);
    const matchesUrgency = urgencyFilter === "ALL" || r.urgency === urgencyFilter;
    const matchesStatus = statusFilter === "ALL" || r.status === statusFilter;
    return matchesSearch && matchesUrgency && matchesStatus;
  });

  return (
    <div className="space-y-6">
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-black tracking-tight text-slate-900">
            Clinical Blood Requisitions
          </h1>
          <p className="text-sm text-slate-500 mt-1">
            Hospital transfusion requests, line-item quota enforcement, and atomic unit reservation.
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

      <ErrorAlert message={error} onDismiss={() => setError(null)} />
      {statusNotice && (
        <div className="p-3 bg-emerald-50 border border-emerald-200 rounded-xl text-xs font-semibold text-emerald-800">
          {statusNotice}
        </div>
      )}

      <SearchFilterBar
        searchQuery={searchQuery}
        onSearchChange={setSearchQuery}
        searchPlaceholder="Search requisition ID, patient token, hospital, or blood bank..."
        filters={[
          {
            value: urgencyFilter,
            onChange: setUrgencyFilter,
            options: [
              { label: "All Urgencies", value: "ALL" },
              { label: "Emergency Code Red", value: "EMERGENCY_CODE_RED" },
              { label: "Urgent", value: "URGENT" },
              { label: "Routine", value: "ROUTINE" }
            ]
          },
          {
            value: statusFilter,
            onChange: setStatusFilter,
            options: [
              { label: "All Statuses", value: "ALL" },
              { label: "Pending", value: "PENDING" },
              { label: "Approved", value: "APPROVED" },
              { label: "Partially Allocated", value: "PARTIALLY_ALLOCATED" },
              { label: "Allocated", value: "ALLOCATED" },
              { label: "Dispatched", value: "DISPATCHED" },
              { label: "In Transit", value: "IN_TRANSIT" },
              { label: "Completed", value: "COMPLETED" },
              { label: "Rejected", value: "REJECTED" },
              { label: "Cancelled", value: "CANCELLED" }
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
        <LoadingSpinner message="Loading clinical requisitions..." />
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
              <div className="flex flex-col lg:flex-row lg:items-start justify-between gap-4">
                <div className="space-y-1.5 flex-1">
                  <div className="flex flex-wrap items-center gap-2">
                    <span className="font-mono font-bold text-base text-slate-900">
                      {req.requisition_number}
                    </span>
                    <CopyButton value={req.requisition_number} label="Copy requisition number" />
                    <Badge urgency={req.urgency}>{req.urgency_display}</Badge>
                    <Badge status={req.status}>{req.status_display}</Badge>
                  </div>

                  <p className="text-sm font-semibold text-slate-800">
                    {req.hospital_name} &rarr; Target: {req.target_blood_bank_name}
                  </p>

                  <div className="flex flex-wrap items-center gap-4 text-xs text-slate-500">
                    <span>
                      Patient Token: <span className="font-mono font-bold text-slate-800">{req.patient_token}</span>
                    </span>
                    <span>
                      Required By: <span className="font-semibold text-slate-700">{formatDateTime(req.required_by)}</span>
                    </span>
                  </div>

                  {/* Phase 4 Lifecycle Action Bar */}
                  <div className="flex flex-wrap items-center gap-2 pt-2">
                    {canAllocate && req.status === "PENDING" && (
                      <button
                        type="button"
                        onClick={async () => {
                          setError(null); setStatusNotice(null);
                          try {
                            await approveRequisition(req.id);
                            setStatusNotice(`Requisition ${req.requisition_number} approved.`);
                            await loadData();
                          } catch (err) { setError(err.message); }
                        }}
                        className="px-2.5 py-1 text-[11px] font-semibold bg-sky-600 hover:bg-sky-700 text-white rounded-md"
                      >
                        Approve
                      </button>
                    )}
                    {canAllocate && ["PENDING", "APPROVED", "PARTIALLY_ALLOCATED"].includes(req.status) && (
                      <button
                        type="button"
                        onClick={async () => {
                          const reason = window.prompt(`Rejection reason for ${req.requisition_number}:`);
                          if (!reason || !reason.trim()) return;
                          setError(null); setStatusNotice(null);
                          try {
                            await rejectRequisition(req.id, reason.trim());
                            setStatusNotice(`Requisition ${req.requisition_number} rejected and reserved units released.`);
                            await loadData();
                          } catch (err) { setError(err.message); }
                        }}
                        className="px-2.5 py-1 text-[11px] font-semibold bg-rose-100 hover:bg-rose-200 text-rose-800 rounded-md"
                      >
                        Reject
                      </button>
                    )}
                    {canAllocate && ["ALLOCATED", "PARTIALLY_ALLOCATED"].includes(req.status) && (
                      <button
                        type="button"
                        onClick={async () => {
                          setError(null); setStatusNotice(null);
                          try {
                            await dispatchRequisition(req.id);
                            setStatusNotice(`Requisition ${req.requisition_number} dispatched (units IN_TRANSIT).`);
                            await loadData();
                          } catch (err) { setError(err.message); }
                        }}
                        className="px-2.5 py-1 text-[11px] font-semibold bg-indigo-600 hover:bg-indigo-700 text-white rounded-md"
                      >
                        Dispatch
                      </button>
                    )}
                    {["IN_TRANSIT", "DISPATCHED", "ALLOCATED"].includes(req.status) && (
                      <button
                        type="button"
                        onClick={async () => {
                          setError(null); setStatusNotice(null);
                          try {
                            await completeRequisition(req.id);
                            setStatusNotice(`Requisition ${req.requisition_number} completed (units ISSUED_PATIENT).`);
                            await loadData();
                          } catch (err) { setError(err.message); }
                        }}
                        className="px-2.5 py-1 text-[11px] font-semibold bg-emerald-600 hover:bg-emerald-700 text-white rounded-md"
                      >
                        Confirm Delivery
                      </button>
                    )}
                    {["PENDING", "APPROVED", "PARTIALLY_ALLOCATED", "ALLOCATED"].includes(req.status) && (
                      <button
                        type="button"
                        onClick={async () => {
                          const reason = window.prompt(`Cancellation reason for ${req.requisition_number}:`);
                          if (reason === null) return;
                          const trimmedReason = reason.trim();
                          if (!trimmedReason) return;
                          setError(null); setStatusNotice(null);
                          try {
                            await cancelRequisition(req.id, trimmedReason);
                            setStatusNotice(`Requisition ${req.requisition_number} cancelled.`);
                            await loadData();
                          } catch (err) { setError(err.message); }
                        }}
                        className="px-2.5 py-1 text-[11px] font-semibold border border-slate-300 text-slate-700 hover:bg-slate-50 rounded-md"
                      >
                        Cancel
                      </button>
                    )}
                    {canAllocate && ["PENDING", "APPROVED", "PARTIALLY_ALLOCATED"].includes(req.status) && (
                      <button
                        type="button"
                        onClick={async () => {
                          setError(null);
                          try {
                            const recs = await getRequisitionShortageRecommendations(req.id);
                            setDssModalData(recs);
                          } catch (err) { setError(err.message); }
                        }}
                        className="px-2.5 py-1 text-[11px] font-semibold bg-amber-100 hover:bg-amber-200 text-amber-900 rounded-md"
                      >
                        DSS Sharing Suggestions
                      </button>
                    )}
                  </div>
                  {dssModalData?.requisition_number === req.requisition_number && (
                    <div className="mt-2 p-2.5 rounded-lg bg-amber-50 border border-amber-200 text-[11px] text-amber-900">
                      <div className="font-bold flex justify-between">
                        <span>DSS Inter-Bank Suggestions</span>
                        <button type="button" onClick={() => setDssModalData(null)} className="underline">Close</button>
                      </div>
                      {dssModalData.items.length === 0 ? (
                        <p className="mt-1">All line items are already fulfilled.</p>
                      ) : (
                        dssModalData.items.map((it) => (
                          <div key={it.requisition_item_id} className="mt-1">
                            Shortfall: {it.shortfall_units}x {getBloodGroupDisplay(it.blood_group)} {it.component_name} — {it.dss_candidates.length} candidate supplier bank(s)
                          </div>
                        ))
                      )}
                    </div>
                  )}
                  {req.audit_events && req.audit_events.length > 0 && (
                    <p className="text-[10px] text-slate-400 pt-1">
                      Last audit: {req.audit_events[0].action} ({req.audit_events[0].to_status}) by {req.audit_events[0].actor_name || "system"}
                    </p>
                  )}
                </div>

                <div className="space-y-2 border-t lg:border-t-0 lg:border-l border-slate-100 pt-4 lg:pt-0 lg:pl-6 min-w-[280px]">
                  {req.items && req.items.length > 0 ? (
                    req.items.map((item) => {
                      const fulfilled = item.units_allocated >= item.units_requested;
                      return (
                        <div key={item.id} className="flex items-center justify-between gap-3 text-xs p-2 rounded-lg bg-slate-50 border border-slate-100">
                          <div className="flex items-center gap-2.5">
                            <span className="inline-flex items-center justify-center w-8 h-8 rounded-lg bg-rose-100 text-rose-700 font-bold border border-rose-200">
                              {item.blood_group_display || item.blood_group}
                            </span>
                            <div>
                              <div className="font-bold text-slate-800">{item.component_name}</div>
                              <div className="text-slate-500">
                                Allocated: <span className="font-bold text-slate-800">{item.units_allocated}</span> / {item.units_requested}
                              </div>
                            </div>
                          </div>

                          {canAllocate &&
                            !fulfilled &&
                            ["PENDING", "APPROVED", "PARTIALLY_ALLOCATED", "ALLOCATED"].includes(req.status) && (
                            <button
                              onClick={() => handleOpenAllocate(req, item)}
                              className="px-3 py-1.5 text-xs font-bold text-white bg-rose-600 hover:bg-rose-700 rounded-lg transition shrink-0"
                            >
                              Allocate Unit
                            </button>
                          )}
                        </div>
                      );
                    })
                  ) : (
                    <p className="text-xs text-slate-400 italic">No line items attached to this requisition.</p>
                  )}
                </div>
              </div>
            </div>
          ))}
        </div>
      )}

      <Modal
        isOpen={isCreateModalOpen}
        onClose={() => setIsCreateModalOpen(false)}
        title="Submit Clinical Blood Requisition"
      >
        <ErrorAlert message={error} onDismiss={() => setError(null)} />
        <form onSubmit={handleCreateRequisition} className="space-y-4">
          <div className="grid grid-cols-2 gap-3">
            <div>
              <label className="block text-xs font-semibold text-slate-700 uppercase mb-1">Requisition Number</label>
              <input
                type="text"
                value={formData.requisition_number}
                onChange={(e) => setFormData({ ...formData, requisition_number: e.target.value })}
                className="w-full px-3 py-2 text-sm bg-slate-50 border border-slate-200 rounded-lg font-mono"
                placeholder="Auto-generated if empty"
              />
            </div>
            <div>
              <label className="block text-xs font-semibold text-slate-700 uppercase mb-1">Patient Token</label>
              <input
                type="text"
                required
                value={formData.patient_token}
                onChange={(e) => setFormData({ ...formData, patient_token: e.target.value })}
                className="w-full px-3 py-2 text-sm bg-slate-50 border border-slate-200 rounded-lg"
                placeholder="PT-ER-901"
              />
            </div>
          </div>

          <div className="grid grid-cols-2 gap-3">
            <div>
              <label className="block text-xs font-semibold text-slate-700 uppercase mb-1">Requesting Hospital</label>
              <select
                required
                disabled={isHospitalStaff && Boolean(user?.hospital)}
                value={formData.hospital}
                onChange={(e) => setFormData({ ...formData, hospital: e.target.value })}
                className="w-full px-3 py-2 text-sm bg-slate-50 border border-slate-200 rounded-lg disabled:opacity-70"
              >
                <option value="">-- Select Hospital --</option>
                {hospitals.map((h) => (
                  <option key={h.id} value={h.id}>
                    {h.name}
                  </option>
                ))}
              </select>
            </div>
            <div>
              <label className="block text-xs font-semibold text-slate-700 uppercase mb-1">Target Blood Bank</label>
              <select
                required
                disabled={!isSystemAdmin && !isHospitalStaff && Boolean(user?.blood_bank)}
                value={formData.target_blood_bank}
                onChange={(e) => setFormData({ ...formData, target_blood_bank: e.target.value })}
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
          </div>

          <div className="grid grid-cols-2 gap-3">
            <div>
              <label className="block text-xs font-semibold text-slate-700 uppercase mb-1">Triage Urgency</label>
              <select
                value={formData.urgency}
                onChange={(e) => setFormData({ ...formData, urgency: e.target.value })}
                className="w-full px-3 py-2 text-sm bg-slate-50 border border-slate-200 rounded-lg"
              >
                <option value="EMERGENCY_CODE_RED">Emergency Code Red</option>
                <option value="URGENT">Urgent Clinical Need</option>
                <option value="ROUTINE">Routine Restock</option>
              </select>
            </div>
            <div>
              <label className="block text-xs font-semibold text-slate-700 uppercase mb-1">Required By</label>
              <input
                type="datetime-local"
                required
                value={formData.required_by}
                onChange={(e) => setFormData({ ...formData, required_by: e.target.value })}
                className="w-full px-3 py-2 text-sm bg-slate-50 border border-slate-200 rounded-lg"
              />
            </div>
          </div>

          <div className="grid grid-cols-3 gap-3">
            <div>
              <label className="block text-xs font-semibold text-slate-700 uppercase mb-1">Blood Group</label>
              <select
                value={formData.blood_group}
                onChange={(e) => setFormData({ ...formData, blood_group: e.target.value })}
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
                value={formData.component_type}
                onChange={(e) => setFormData({ ...formData, component_type: e.target.value })}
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
                max={20}
                required
                value={formData.units_requested}
                onChange={(e) => setFormData({ ...formData, units_requested: e.target.value })}
                className="w-full px-3 py-2 text-sm bg-slate-50 border border-slate-200 rounded-lg"
              />
            </div>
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
              disabled={submitting || !formData.hospital || !formData.target_blood_bank || !formData.component_type}
              className="px-4 py-2 text-xs font-bold text-white bg-rose-600 hover:bg-rose-700 rounded-lg transition disabled:opacity-50"
            >
              {submitting ? "Submitting..." : "Submit Requisition"}
            </button>
          </div>
        </form>
      </Modal>

      <Modal
        isOpen={isAllocateModalOpen}
        onClose={() => setIsAllocateModalOpen(false)}
        title="Allocate Compatible Blood Unit"
      >
        <ErrorAlert message={error} onDismiss={() => setError(null)} />
        <form onSubmit={handleConfirmAllocation} className="space-y-4">
          <div className="p-3 bg-slate-50 rounded-xl border border-slate-200 text-xs space-y-1">
            <div className="font-bold text-slate-800">
              {selectedReq?.requisition_number} &bull; Line Item {selectedItem?.blood_group_display} {selectedItem?.component_name}
            </div>
            <div className="text-slate-600">
              Hospital: {selectedReq?.hospital_name} | Patient Token: {selectedReq?.patient_token}
            </div>
            <div className="text-slate-600">
              Allocated: {selectedItem?.units_allocated} / {selectedItem?.units_requested} units
            </div>
          </div>

          <div className="p-3 bg-amber-50 rounded-xl border border-amber-200 text-xs text-amber-900 flex items-start gap-2">
            <AlertTriangle className="w-4 h-4 text-amber-600 shrink-0 mt-0.5" />
            <span>
              Backend validates bank ownership, expiry, TTI availability, biological compatibility, and locked item quota. Physical crossmatching remains mandatory.
            </span>
          </div>

          <div>
            <label className="block text-xs font-semibold text-slate-700 uppercase mb-1">
              Select Available Unit ({selectedReq?.target_blood_bank_name})
            </label>
            <select
              required
              value={selectedUnitId}
              onChange={(e) => setSelectedUnitId(e.target.value)}
              className="w-full px-3 py-2 text-sm bg-slate-50 border border-slate-200 rounded-lg"
            >
              <option value="">-- Select Available Unit --</option>
              {allocatableForSelected.map((u) => (
                <option key={u.id} value={u.id}>
                  {u.unit_barcode} &mdash; {u.blood_group_display} {u.component_name}
                </option>
              ))}
            </select>
            {allocatableForSelected.length === 0 && (
              <p className="text-xs text-rose-600 mt-1">
                No matching allocatable units in stock for this component at the target blood bank. Consider requesting an inter-bank transfer.
              </p>
            )}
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
              className="px-4 py-2 text-xs font-bold text-white bg-rose-600 hover:bg-rose-700 rounded-lg transition disabled:opacity-50"
            >
              {submitting ? "Allocating..." : "Authorize & Reserve Unit"}
            </button>
          </div>
        </form>
      </Modal>
    </div>
  );
};
