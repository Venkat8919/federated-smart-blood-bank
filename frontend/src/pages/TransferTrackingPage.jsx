import React, { useState, useEffect, useCallback } from "react";
import {
  Truck,
  Thermometer,
  ShieldCheck,
  AlertTriangle,
  Clock,
  CheckCircle2,
  Package,
  Activity,
  XCircle,
  Check,
  Send
} from "lucide-react";
import { useAuth } from "../context/AuthContext";
import {
  getTransfers,
  supplierApproveTransfer,
  supplierRejectTransfer,
  requesterConfirmTransfer,
  packageTransfer,
  dispatchTransfer,
  addTelemetryReading,
  completeTransfer,
  cancelTransfer
} from "../api/transfers";
import { getStorageUnits } from "../api/hospitals";
import { SearchFilterBar } from "../components/common/SearchFilterBar";
import { Modal } from "../components/common/Modal";
import { LoadingSpinner } from "../components/common/LoadingSpinner";
import { EmptyState } from "../components/common/EmptyState";
import { ErrorAlert } from "../components/common/ErrorAlert";
import { Badge } from "../components/common/Badge";
import { CopyButton } from "../components/common/CopyButton";
import { TransferStatuses } from "../utils/constants";
import { formatDateTime } from "../utils/formatters";
import {
  LineChart,
  Line,
  XAxis,
  YAxis,
  CartesianGrid,
  Tooltip,
  ResponsiveContainer
} from "recharts";

const getTempRangeLabel = (componentCode) => {
  switch (componentCode) {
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

const CANCELLABLE_STATUSES = [
  "PROPOSED",
  "REQUESTED",
  "SUPPLIER_APPROVED",
  "REQUESTER_CONFIRMED",
  "PACKAGED"
];

const LIFECYCLE_STEPS = [
  { key: "REQUESTED", label: "Requested" },
  { key: "SUPPLIER_APPROVED", label: "Approved" },
  { key: "REQUESTER_CONFIRMED", label: "Confirmed" },
  { key: "PACKAGED", label: "Packaged" },
  { key: "IN_TRANSIT", label: "In Transit" },
  { key: "DELIVERED_VERIFIED", label: "Verified" },
];

const getLifecycleStepIndex = (status) => {
  if (status === "PROPOSED") return 0;
  return LIFECYCLE_STEPS.findIndex((step) => step.key === status);
};

export const TransferTrackingPage = () => {
  const { user, isSystemAdmin } = useAuth();
  const userBankId = user?.blood_bank ? String(user.blood_bank) : null;

  const [transfers, setTransfers] = useState([]);
  const [storageUnits, setStorageUnits] = useState([]);
  const [loading, setLoading] = useState(true);
  const [directionTab, setDirectionTab] = useState("ALL"); // ALL | INCOMING | OUTGOING
  const [searchQuery, setSearchQuery] = useState("");
  const [statusFilter, setStatusFilter] = useState("ALL");
  const [error, setError] = useState(null);
  const [successMessage, setSuccessMessage] = useState(null);
  const [submitting, setSubmitting] = useState(false);

  // Active modal state: null | { type, transfer }
  const [activeModal, setActiveModal] = useState(null);
  const [modalError, setModalError] = useState(null);

  const [approveForm, setApproveForm] = useState({
    units_approved: 1,
    clinical_verification_notes: "",
    crossmatch_acknowledged: false
  });
  const [rejectReason, setRejectReason] = useState("");
  const [confirmComments, setConfirmComments] = useState("");
  const [dispatchForm, setDispatchForm] = useState({
    shipping_container_code: "",
    courier_service_name: "",
    courier_contact: "",
    dispatch_temperature: ""
  });
  const [telemetryTemp, setTelemetryTemp] = useState("");
  const [verifyForm, setVerifyForm] = useState({
    arrival_temperature: "",
    target_storage_unit: "",
    inspection_notes: ""
  });
  const [cancelReason, setCancelReason] = useState("");

  const loadData = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const [trfData, suData] = await Promise.all([
        getTransfers(),
        getStorageUnits()
      ]);
      setTransfers(trfData);
      setStorageUnits(suData);
    } catch (err) {
      setError(err.message || "Failed to load transfers.");
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    loadData();
  }, [loadData]);

  const notifySuccess = (msg) => {
    setSuccessMessage(msg);
    setTimeout(() => setSuccessMessage(null), 6000);
  };

  const openModal = (type, trf) => {
    setModalError(null);
    if (type === "APPROVE") {
      setApproveForm({
        units_approved: trf.units_requested || 1,
        clinical_verification_notes: "",
        crossmatch_acknowledged: false
      });
    } else if (type === "REJECT") {
      setRejectReason("");
    } else if (type === "CONFIRM") {
      setConfirmComments("");
    } else if (type === "DISPATCH") {
      setDispatchForm({
        shipping_container_code: "",
        courier_service_name: "",
        courier_contact: "",
        dispatch_temperature: ""
      });
    } else if (type === "TELEMETRY") {
      setTelemetryTemp("");
    } else if (type === "VERIFY") {
      const reqUnits = storageUnits.filter(
        (su) => String(su.blood_bank) === String(trf.requesting_bank)
      );
      setVerifyForm({
        arrival_temperature: "",
        target_storage_unit: reqUnits[0]?.id || "",
        inspection_notes: ""
      });
    } else if (type === "CANCEL") {
      setCancelReason("");
    }
    setActiveModal({ type, transfer: trf });
  };

  const runAction = async (fn, successMsg, onResult) => {
    setSubmitting(true);
    setModalError(null);
    setError(null);
    try {
      const result = await fn();
      setActiveModal(null);
      const handled = onResult ? onResult(result) : null;
      if (handled === "error") {
        // Error alert already set by onResult
      } else if (typeof handled === "string") {
        notifySuccess(handled);
      } else {
        notifySuccess(successMsg);
      }
      await loadData();
    } catch (err) {
      const msg = err.message || "Transfer action failed.";
      if (activeModal) setModalError(msg);
      else setError(msg);
    } finally {
      setSubmitting(false);
    }
  };

  const handlePackage = (trf) => {
    runAction(
      () => packageTransfer(trf.id, "Units packaged into insulated cold-chain shipper."),
      `Transfer ${trf.transfer_number} marked as PACKAGED.`
    );
  };

  const filteredTransfers = transfers.filter((t) => {
    if (directionTab === "INCOMING" && userBankId && String(t.supplying_bank) !== userBankId) {
      return false;
    }
    if (directionTab === "OUTGOING" && userBankId && String(t.requesting_bank) !== userBankId) {
      return false;
    }
    const q = searchQuery.toLowerCase();
    const matchesSearch =
      t.transfer_number?.toLowerCase().includes(q) ||
      t.requesting_bank_name?.toLowerCase().includes(q) ||
      t.supplying_bank_name?.toLowerCase().includes(q) ||
      t.component_name?.toLowerCase().includes(q);
    const matchesStatus = statusFilter === "ALL" || t.status === statusFilter;
    return matchesSearch && matchesStatus;
  });

  const modalTransfer = activeModal?.transfer;
  const matchingDestStorage = modalTransfer
    ? storageUnits.filter((su) => String(su.blood_bank) === String(modalTransfer.requesting_bank))
    : [];

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-black tracking-tight text-slate-900">
          Inter-Bank Transfer Lifecycle & Cold-Chain Tracking
        </h1>
        <p className="text-sm text-slate-500 mt-1">
          Dual-party approval handshake, packaging, dispatch, live telemetry, arrival inspection, and audit signatures.
        </p>
      </div>

      <ErrorAlert message={error} onDismiss={() => setError(null)} />

      {successMessage && (
        <div className="p-4 bg-emerald-50 border border-emerald-200 text-emerald-800 rounded-xl text-sm font-bold flex items-center gap-2">
          <CheckCircle2 className="w-5 h-5 text-emerald-600 shrink-0" />
          {successMessage}
        </div>
      )}

      {/* Direction tabs */}
      <div className="flex border-b border-slate-200 gap-6 text-sm font-bold">
        {[
          { key: "ALL", label: `All Transfers (${transfers.length})` },
          {
            key: "INCOMING",
            label: `Incoming Requests / Supplying (${
              userBankId ? transfers.filter((t) => String(t.supplying_bank) === userBankId).length : transfers.length
            })`
          },
          {
            key: "OUTGOING",
            label: `Outgoing Requests / Receiving (${
              userBankId ? transfers.filter((t) => String(t.requesting_bank) === userBankId).length : transfers.length
            })`
          }
        ].map((tab) => (
          <button
            key={tab.key}
            onClick={() => setDirectionTab(tab.key)}
            className={`pb-3 border-b-2 transition ${
              directionTab === tab.key
                ? "border-rose-600 text-rose-600"
                : "border-transparent text-slate-500 hover:text-slate-800"
            }`}
          >
            {tab.label}
          </button>
        ))}
      </div>

      <SearchFilterBar
        searchQuery={searchQuery}
        onSearchChange={setSearchQuery}
        searchPlaceholder="Search by transfer ID, blood bank, or component..."
        filters={[
          {
            value: statusFilter,
            onChange: setStatusFilter,
            options: [
              { label: "All Transfer Statuses", value: "ALL" },
              ...Object.entries(TransferStatuses).map(([k, v]) => ({ label: v.label, value: k }))
            ]
          }
        ]}
        onReset={() => {
          setSearchQuery("");
          setStatusFilter("ALL");
          setDirectionTab("ALL");
        }}
      />

      {loading ? (
        <LoadingSpinner message="Loading live transfer orders and cold-chain telemetry..." />
      ) : filteredTransfers.length === 0 ? (
        <EmptyState
          title="No transfers found"
          description="Initiate an inter-bank transfer request from the Inter-Bank Sharing DSS page."
        />
      ) : (
        <div className="space-y-6">
          {filteredTransfers.map((trf) => {
            const isSupplier = Boolean(userBankId && String(trf.supplying_bank) === userBankId);
            const isRequester = Boolean(userBankId && String(trf.requesting_bank) === userBankId);
            const canCancel =
              CANCELLABLE_STATUSES.includes(trf.status) &&
              (isSupplier || isRequester || isSystemAdmin);
            const canLogTelemetry =
              trf.status === "IN_TRANSIT" &&
              Boolean(trf.dispatch?.id) &&
              (isSupplier || isRequester || isSystemAdmin);

            return (
              <div
                key={trf.id}
                className="bg-white rounded-2xl border border-slate-200 p-6 shadow-xs space-y-4"
              >
                <div className="flex flex-col lg:flex-row lg:items-center justify-between gap-4 border-b border-slate-100 pb-4">
                  <div>
                    <div className="flex flex-wrap items-center gap-2">
                      <span className="font-mono font-bold text-base text-slate-900">
                        {trf.transfer_number}
                      </span>
                      <CopyButton value={trf.transfer_number} label="Copy transfer number" />
                      <Badge status={trf.status}>{trf.status_display}</Badge>
                      <Badge urgency={trf.priority}>{trf.priority_display}</Badge>
                    </div>
                    <p className="text-sm text-slate-700 mt-1">
                      Route: <span className="font-bold">{trf.supplying_bank_name}</span> &rarr;{" "}
                      <span className="font-bold">{trf.requesting_bank_name}</span>
                    </p>
                    <p className="text-xs text-slate-400 mt-0.5">
                      Created: {formatDateTime(trf.created_at)}
                    </p>
                  </div>

                  {/* Role- & Bank-Ownership-Aware Lifecycle Actions (Backend Authoritative) */}
                  <div className="flex flex-wrap items-center gap-2">
                    {isSupplier && ["REQUESTED", "PROPOSED"].includes(trf.status) && (
                      <>
                        <button
                          onClick={() => openModal("APPROVE", trf)}
                          className="inline-flex items-center gap-1 px-3 py-1.5 bg-emerald-600 hover:bg-emerald-700 text-white text-xs font-bold rounded-lg transition"
                        >
                          <Check className="w-3.5 h-3.5" /> Approve & Reserve
                        </button>
                        <button
                          onClick={() => openModal("REJECT", trf)}
                          className="inline-flex items-center gap-1 px-3 py-1.5 bg-rose-50 hover:bg-rose-100 text-rose-700 border border-rose-200 text-xs font-bold rounded-lg transition"
                        >
                          <XCircle className="w-3.5 h-3.5" /> Reject
                        </button>
                      </>
                    )}

                    {isRequester && trf.status === "SUPPLIER_APPROVED" && (
                      <button
                        onClick={() => openModal("CONFIRM", trf)}
                        className="inline-flex items-center gap-1 px-3 py-1.5 bg-indigo-600 hover:bg-indigo-700 text-white text-xs font-bold rounded-lg transition"
                      >
                        <CheckCircle2 className="w-3.5 h-3.5" /> Confirm Terms
                      </button>
                    )}

                    {isSupplier && trf.status === "REQUESTER_CONFIRMED" && (
                      <button
                        onClick={() => handlePackage(trf)}
                        disabled={submitting}
                        className="inline-flex items-center gap-1 px-3 py-1.5 bg-cyan-600 hover:bg-cyan-700 text-white text-xs font-bold rounded-lg transition disabled:opacity-50"
                      >
                        <Package className="w-3.5 h-3.5" /> Package Units
                      </button>
                    )}

                    {isSupplier && trf.status === "PACKAGED" && (
                      <button
                        onClick={() => openModal("DISPATCH", trf)}
                        className="inline-flex items-center gap-1 px-3 py-1.5 bg-amber-600 hover:bg-amber-700 text-white text-xs font-bold rounded-lg transition"
                      >
                        <Send className="w-3.5 h-3.5" /> Dispatch Shipment
                      </button>
                    )}

                    {canLogTelemetry && (
                      <button
                        onClick={() => openModal("TELEMETRY", trf)}
                        className="inline-flex items-center gap-1 px-3 py-1.5 bg-slate-800 hover:bg-slate-900 text-white text-xs font-bold rounded-lg transition"
                      >
                        <Thermometer className="w-3.5 h-3.5" /> Log Telemetry
                      </button>
                    )}

                    {isRequester && trf.status === "IN_TRANSIT" && (
                      <button
                        onClick={() => openModal("VERIFY", trf)}
                        className="inline-flex items-center gap-1 px-3 py-1.5 bg-emerald-600 hover:bg-emerald-700 text-white text-xs font-bold rounded-lg transition"
                      >
                        <ShieldCheck className="w-3.5 h-3.5" /> Verify Arrival
                      </button>
                    )}

                    {canCancel && (
                      <button
                        onClick={() => openModal("CANCEL", trf)}
                        className="inline-flex items-center gap-1 px-3 py-1.5 bg-white hover:bg-slate-100 text-slate-700 border border-slate-300 text-xs font-semibold rounded-lg transition"
                      >
                        Cancel
                      </button>
                    )}
                  </div>
                </div>

                {/* 6-Step Dual-Party Transfer Lifecycle Timeline */}
                {(() => {
                  const isTerminalFail = ["SUPPLIER_REJECTED", "REJECTED_ON_ARRIVAL", "CANCELLED"].includes(trf.status);
                  const currentStepIdx = getLifecycleStepIndex(trf.status);
                  if (isTerminalFail) {
                    return (
                      <div className="px-3.5 py-2 rounded-xl bg-rose-50 border border-rose-200 text-xs font-semibold text-rose-800 flex items-center gap-2">
                        <XCircle className="w-4 h-4 text-rose-600 shrink-0" />
                        Transfer halted: {trf.status_display || trf.status}
                      </div>
                    );
                  }
                  return (
                    <div className="grid grid-cols-3 sm:grid-cols-6 gap-2 py-1" aria-label="Transfer lifecycle timeline">
                      {LIFECYCLE_STEPS.map((step, idx) => {
                        const isCompleted = currentStepIdx > idx || trf.status === "DELIVERED_VERIFIED";
                        const isCurrent = currentStepIdx === idx && trf.status !== "DELIVERED_VERIFIED";
                        return (
                          <div key={step.key} className="flex flex-col items-center text-center gap-1">
                            <div
                              className={`w-full h-1.5 rounded-full transition-colors ${
                                isCompleted
                                  ? "bg-emerald-500"
                                  : isCurrent
                                  ? "bg-rose-500"
                                  : "bg-slate-200"
                              }`}
                            />
                            <span
                              className={`text-[10px] font-semibold tracking-wide ${
                                isCompleted
                                  ? "text-emerald-700"
                                  : isCurrent
                                  ? "text-rose-700"
                                  : "text-slate-400"
                              }`}
                            >
                              {step.label}
                            </span>
                          </div>
                        );
                      })}
                    </div>
                  );
                })()}

                {/* Details Grid */}
                <div className="grid grid-cols-1 md:grid-cols-3 gap-4 text-xs">
                  <div className="p-3 bg-slate-50 rounded-xl border border-slate-100 space-y-1.5">
                    <div className="font-bold text-slate-800 flex items-center gap-1.5">
                      <Truck className="w-4 h-4 text-slate-600" />
                      Logistics & Courier
                    </div>
                    <div className="text-slate-600">
                      Courier:{" "}
                      <span className="font-semibold text-slate-800">
                        {trf.dispatch?.courier_service_name || "Not dispatched"}
                      </span>
                    </div>
                    <div className="text-slate-600">
                      Container Code:{" "}
                      <span className="font-mono font-bold text-slate-800">
                        {trf.dispatch?.shipping_container_code || "Pending"}
                      </span>
                    </div>
                    <div className="text-slate-600">
                      Driver Contact:{" "}
                      <span className="font-medium text-slate-800">
                        {trf.dispatch?.courier_contact || "N/A"}
                      </span>
                    </div>
                  </div>

                  <div className="p-3 bg-slate-50 rounded-xl border border-slate-100 space-y-1.5">
                    <div className="font-bold text-slate-800 flex items-center gap-1.5">
                      <Thermometer className="w-4 h-4 text-rose-600" />
                      Cold-Chain Thermometry
                    </div>
                    <div className="text-slate-600">
                      Dispatch Temp:{" "}
                      <span className="font-bold text-slate-800">
                        {trf.dispatch?.dispatch_temperature !== undefined
                          ? `${trf.dispatch.dispatch_temperature}°C`
                          : "N/A"}
                      </span>
                    </div>
                    <div className="text-slate-600">
                      Arrival Temp:{" "}
                      <span className="font-bold text-slate-800">
                        {trf.dispatch?.arrival_temperature !== null &&
                        trf.dispatch?.arrival_temperature !== undefined
                          ? `${trf.dispatch.arrival_temperature}°C`
                          : "Pending"}
                      </span>
                    </div>
                    <div className="text-slate-600">
                      Required Range:{" "}
                      <span className="font-bold text-emerald-700">
                        {getTempRangeLabel(trf.component_code)}
                      </span>
                    </div>
                    {trf.dispatch?.is_cold_chain_breached ? (
                      <div className="text-rose-700 font-semibold flex items-center gap-1">
                        <AlertTriangle className="w-4 h-4" />
                        Cold-Chain Thermal Breach Detected
                      </div>
                    ) : trf.dispatch ? (
                      <div className="text-emerald-700 font-semibold flex items-center gap-1">
                        <ShieldCheck className="w-4 h-4" />
                        Cold-Chain Integrity Maintained
                      </div>
                    ) : (
                      <div className="text-slate-500 font-semibold flex items-center gap-1">
                        <Clock className="w-4 h-4" />
                        Awaiting Dispatch Telemetry
                      </div>
                    )}
                  </div>

                  <div className="p-3 bg-slate-50 rounded-xl border border-slate-100 space-y-1.5">
                    <div className="font-bold text-slate-800 flex items-center gap-1.5">
                      <Package className="w-4 h-4 text-indigo-600" />
                      Payload Manifest
                    </div>
                    <div className="text-slate-700 font-semibold">
                      {trf.units_approved || 0} Approved / {trf.units_requested} Requested &bull;{" "}
                      {trf.blood_group_display} ({trf.component_name})
                    </div>
                    <div className="text-[11px] text-slate-500">
                      Reserved DINs:{" "}
                      {trf.items && trf.items.length > 0
                        ? trf.items.map((i) => i.unit_barcode).join(", ")
                        : "None reserved yet"}
                    </div>
                    {(trf.rejection_reason || trf.cancellation_reason) && (
                      <div className="text-[11px] text-rose-700 font-medium">
                        Reason: {trf.rejection_reason || trf.cancellation_reason}
                      </div>
                    )}
                  </div>
                </div>

                {/* Telemetry Chart */}
                {trf.dispatch?.temperature_readings?.length > 0 && (
                  <div className="p-4 bg-slate-900 rounded-xl text-white">
                    <div className="flex items-center justify-between mb-2">
                      <div className="flex items-center gap-2 text-xs font-bold">
                        <Activity className="w-4 h-4 text-emerald-400" />
                        In-Transit Temperature Telemetry (°C)
                      </div>
                      <span className="text-[10px] text-slate-400">
                        {trf.dispatch.temperature_readings.length} reading(s) logged
                      </span>
                    </div>
                    <div className="h-28">
                      <ResponsiveContainer width="100%" height="100%">
                        <LineChart
                          data={trf.dispatch.temperature_readings}
                          margin={{ top: 5, right: 10, left: -20, bottom: 0 }}
                        >
                          <CartesianGrid strokeDasharray="3 3" stroke="#334155" />
                          <XAxis dataKey="logged_at" tick={{ fontSize: 9, fill: "#94a3b8" }} />
                          <YAxis domain={["auto", "auto"]} tick={{ fontSize: 9, fill: "#94a3b8" }} />
                          <Tooltip
                            contentStyle={{
                              backgroundColor: "#0f172a",
                              borderRadius: "6px",
                              fontSize: "11px",
                              border: "none"
                            }}
                          />
                          <Line
                            type="monotone"
                            dataKey="temperature_celsius"
                            stroke={trf.dispatch.is_cold_chain_breached ? "#f43f5e" : "#10b981"}
                            strokeWidth={2}
                            dot={{ r: 3 }}
                          />
                        </LineChart>
                      </ResponsiveContainer>
                    </div>
                  </div>
                )}

                {/* Approval & Audit Signature History */}
                {trf.approvals && trf.approvals.length > 0 && (
                  <div className="border-t border-slate-100 pt-3">
                    <div className="text-[11px] font-bold uppercase text-slate-400 mb-2">
                      Authorization Audit Chain ({trf.approvals.length})
                    </div>
                    <div className="grid grid-cols-1 md:grid-cols-2 gap-2">
                      {trf.approvals.map((app) => (
                        <div
                          key={app.id}
                          className="p-2.5 rounded-lg bg-slate-50 border border-slate-100 text-[11px] flex items-start justify-between gap-2"
                        >
                          <div>
                            <div className="font-bold text-slate-800">
                              {app.stage_display || app.stage} &mdash;{" "}
                              <span
                                className={
                                  app.decision === "REJECTED" || app.decision === "CANCELLED"
                                    ? "text-rose-700"
                                    : "text-emerald-700"
                                }
                              >
                                {app.decision_display || app.decision}
                              </span>
                            </div>
                            <div className="text-slate-600">
                              By {app.approver_name || "system"} &bull; {formatDateTime(app.approved_at)}
                            </div>
                            {app.comments && (
                              <div className="text-slate-500 italic mt-0.5">{app.comments}</div>
                            )}
                          </div>
                          {app.digital_signature_hash && (
                            <span
                              title={app.digital_signature_hash}
                              className="font-mono text-[10px] text-slate-400 shrink-0"
                            >
                              #{app.digital_signature_hash.slice(0, 8)}
                            </span>
                          )}
                        </div>
                      ))}
                    </div>
                  </div>
                )}
              </div>
            );
          })}
        </div>
      )}

      {/* Modals for every lifecycle transition */}
      <Modal
        isOpen={activeModal?.type === "APPROVE"}
        onClose={() => setActiveModal(null)}
        title={`Approve & Reserve Units — ${modalTransfer?.transfer_number || ""}`}
      >
        <ErrorAlert message={modalError} onDismiss={() => setModalError(null)} />
        <form
          onSubmit={(e) => {
            e.preventDefault();
            runAction(
              () =>
                supplierApproveTransfer(modalTransfer.id, {
                  units_approved: parseInt(approveForm.units_approved, 10),
                  clinical_verification_notes: approveForm.clinical_verification_notes,
                  crossmatch_acknowledged: approveForm.crossmatch_acknowledged
                }),
              `Transfer ${modalTransfer.transfer_number} approved and units atomically reserved.`
            );
          }}
          className="space-y-4"
        >
          <div>
            <label className="block text-xs font-semibold text-slate-700 uppercase mb-1">
              Units Approved (max {modalTransfer?.units_requested})
            </label>
            <input
              type="number"
              min={1}
              max={modalTransfer?.units_requested || 1}
              required
              value={approveForm.units_approved}
              onChange={(e) => setApproveForm({ ...approveForm, units_approved: e.target.value })}
              className="w-full px-3 py-2 text-sm bg-slate-50 border border-slate-200 rounded-lg"
            />
          </div>
          <div>
            <label className="block text-xs font-semibold text-slate-700 uppercase mb-1">
              Clinical Verification Notes
            </label>
            <textarea
              rows={2}
              value={approveForm.clinical_verification_notes}
              onChange={(e) =>
                setApproveForm({ ...approveForm, clinical_verification_notes: e.target.value })
              }
              className="w-full px-3 py-2 text-sm bg-slate-50 border border-slate-200 rounded-lg"
            />
          </div>
          <label className="flex items-start gap-2 text-xs text-slate-700">
            <input
              type="checkbox"
              required
              checked={approveForm.crossmatch_acknowledged}
              onChange={(e) =>
                setApproveForm({ ...approveForm, crossmatch_acknowledged: e.target.checked })
              }
              className="mt-0.5"
            />
            <span>
              I acknowledge that physical laboratory crossmatching remains mandatory prior to transfusion.
            </span>
          </label>
          <div className="flex justify-end gap-2 pt-2 border-t border-slate-100">
            <button type="button" onClick={() => setActiveModal(null)} className="px-4 py-2 text-xs font-semibold text-slate-600 rounded-lg">
              Cancel
            </button>
            <button type="submit" disabled={submitting || !approveForm.crossmatch_acknowledged} className="px-4 py-2 text-xs font-bold text-white bg-emerald-600 hover:bg-emerald-700 rounded-lg disabled:opacity-50">
              {submitting ? "Approving..." : "Authorize & Reserve"}
            </button>
          </div>
        </form>
      </Modal>

      <Modal
        isOpen={activeModal?.type === "REJECT"}
        onClose={() => setActiveModal(null)}
        title={`Reject Transfer — ${modalTransfer?.transfer_number || ""}`}
      >
        <ErrorAlert message={modalError} onDismiss={() => setModalError(null)} />
        <form
          onSubmit={(e) => {
            e.preventDefault();
            runAction(
              () => supplierRejectTransfer(modalTransfer.id, rejectReason.trim()),
              `Transfer ${modalTransfer.transfer_number} rejected.`
            );
          }}
          className="space-y-4"
        >
          <div>
            <label className="block text-xs font-semibold text-slate-700 uppercase mb-1">
              Mandatory Rejection Reason
            </label>
            <textarea
              required
              rows={3}
              value={rejectReason}
              onChange={(e) => setRejectReason(e.target.value)}
              className="w-full px-3 py-2 text-sm bg-slate-50 border border-slate-200 rounded-lg"
            />
          </div>
          <div className="flex justify-end gap-2 pt-2 border-t border-slate-100">
            <button type="button" onClick={() => setActiveModal(null)} className="px-4 py-2 text-xs font-semibold text-slate-600 rounded-lg">Cancel</button>
            <button type="submit" disabled={submitting} className="px-4 py-2 text-xs font-bold text-white bg-rose-600 hover:bg-rose-700 rounded-lg disabled:opacity-50">
              {submitting ? "Rejecting..." : "Confirm Rejection"}
            </button>
          </div>
        </form>
      </Modal>

      <Modal
        isOpen={activeModal?.type === "CONFIRM"}
        onClose={() => setActiveModal(null)}
        title={`Confirm Approved Transfer — ${modalTransfer?.transfer_number || ""}`}
      >
        <ErrorAlert message={modalError} onDismiss={() => setModalError(null)} />
        <form
          onSubmit={(e) => {
            e.preventDefault();
            runAction(
              () => requesterConfirmTransfer(modalTransfer.id, confirmComments.trim()),
              `Transfer ${modalTransfer.transfer_number} confirmed. Ready for packaging & dispatch.`
            );
          }}
          className="space-y-4"
        >
          <div>
            <label className="block text-xs font-semibold text-slate-700 uppercase mb-1">
              Confirmation Comments (Optional)
            </label>
            <textarea
              rows={2}
              value={confirmComments}
              onChange={(e) => setConfirmComments(e.target.value)}
              className="w-full px-3 py-2 text-sm bg-slate-50 border border-slate-200 rounded-lg"
            />
          </div>
          <div className="flex justify-end gap-2 pt-2 border-t border-slate-100">
            <button type="button" onClick={() => setActiveModal(null)} className="px-4 py-2 text-xs font-semibold text-slate-600 rounded-lg">Cancel</button>
            <button type="submit" disabled={submitting} className="px-4 py-2 text-xs font-bold text-white bg-indigo-600 hover:bg-indigo-700 rounded-lg disabled:opacity-50">
              {submitting ? "Confirming..." : "Confirm Transfer Terms"}
            </button>
          </div>
        </form>
      </Modal>

      <Modal
        isOpen={activeModal?.type === "DISPATCH"}
        onClose={() => setActiveModal(null)}
        title={`Dispatch Shipment — ${modalTransfer?.transfer_number || ""}`}
      >
        <ErrorAlert message={modalError} onDismiss={() => setModalError(null)} />
        <form
          onSubmit={(e) => {
            e.preventDefault();
            runAction(
              () =>
                dispatchTransfer(modalTransfer.id, {
                  shipping_container_code: dispatchForm.shipping_container_code.trim(),
                  courier_service_name: dispatchForm.courier_service_name.trim(),
                  courier_contact: dispatchForm.courier_contact.trim(),
                  dispatch_temperature: parseFloat(dispatchForm.dispatch_temperature)
                }),
              `Transfer ${modalTransfer.transfer_number} dispatched (IN_TRANSIT).`
            );
          }}
          className="space-y-4"
        >
          <div className="grid grid-cols-2 gap-3">
            <div>
              <label className="block text-xs font-semibold text-slate-700 uppercase mb-1">Container Code</label>
              <input
                type="text"
                required
                value={dispatchForm.shipping_container_code}
                onChange={(e) => setDispatchForm({ ...dispatchForm, shipping_container_code: e.target.value })}
                className="w-full px-3 py-2 text-sm bg-slate-50 border border-slate-200 rounded-lg font-mono"
                placeholder="COOLBOX-01"
              />
            </div>
            <div>
              <label className="block text-xs font-semibold text-slate-700 uppercase mb-1">Courier Service</label>
              <input
                type="text"
                required
                value={dispatchForm.courier_service_name}
                onChange={(e) => setDispatchForm({ ...dispatchForm, courier_service_name: e.target.value })}
                className="w-full px-3 py-2 text-sm bg-slate-50 border border-slate-200 rounded-lg"
                placeholder="MedEx Rapid"
              />
            </div>
          </div>
          <div className="grid grid-cols-2 gap-3">
            <div>
              <label className="block text-xs font-semibold text-slate-700 uppercase mb-1">Courier Contact</label>
              <input
                type="text"
                value={dispatchForm.courier_contact}
                onChange={(e) => setDispatchForm({ ...dispatchForm, courier_contact: e.target.value })}
                className="w-full px-3 py-2 text-sm bg-slate-50 border border-slate-200 rounded-lg"
              />
            </div>
            <div>
              <label className="block text-xs font-semibold text-slate-700 uppercase mb-1">Departure Temp (°C)</label>
              <input
                type="number"
                step="0.1"
                required
                placeholder="Enter measured °C"
                value={dispatchForm.dispatch_temperature}
                onChange={(e) => setDispatchForm({ ...dispatchForm, dispatch_temperature: e.target.value })}
                className="w-full px-3 py-2 text-sm bg-slate-50 border border-slate-200 rounded-lg"
              />
            </div>
          </div>
          <p className="text-[11px] text-slate-500">
            Required departure range for {modalTransfer?.component_name}:{" "}
            <strong>{getTempRangeLabel(modalTransfer?.component_code)}</strong>
          </p>
          <div className="flex justify-end gap-2 pt-2 border-t border-slate-100">
            <button type="button" onClick={() => setActiveModal(null)} className="px-4 py-2 text-xs font-semibold text-slate-600 rounded-lg">Cancel</button>
            <button type="submit" disabled={submitting} className="px-4 py-2 text-xs font-bold text-white bg-amber-600 hover:bg-amber-700 rounded-lg disabled:opacity-50">
              {submitting ? "Dispatching..." : "Dispatch Shipment"}
            </button>
          </div>
        </form>
      </Modal>

      <Modal
        isOpen={activeModal?.type === "TELEMETRY"}
        onClose={() => setActiveModal(null)}
        title={`Log Cold-Chain Reading — ${modalTransfer?.transfer_number || ""}`}
      >
        <ErrorAlert message={modalError} onDismiss={() => setModalError(null)} />
        <form
          onSubmit={(e) => {
            e.preventDefault();
            runAction(
              () => addTelemetryReading(modalTransfer.dispatch.id, parseFloat(telemetryTemp)),
              `Telemetry reading (${telemetryTemp}°C) recorded for ${modalTransfer.transfer_number}.`
            );
          }}
          className="space-y-4"
        >
          <div>
            <label className="block text-xs font-semibold text-slate-700 uppercase mb-1">
              Container Temperature (°C)
            </label>
            <input
              type="number"
              step="0.1"
              required
              placeholder="Enter measured °C"
              value={telemetryTemp}
              onChange={(e) => setTelemetryTemp(e.target.value)}
              className="w-full px-3 py-2 text-sm bg-slate-50 border border-slate-200 rounded-lg"
            />
            <p className="text-[11px] text-slate-500 mt-1">
              Safe transit range: {getTempRangeLabel(modalTransfer?.component_code)}. Readings outside this range trigger a critical breach alert.
            </p>
          </div>
          <div className="flex justify-end gap-2 pt-2 border-t border-slate-100">
            <button type="button" onClick={() => setActiveModal(null)} className="px-4 py-2 text-xs font-semibold text-slate-600 rounded-lg">Cancel</button>
            <button type="submit" disabled={submitting} className="px-4 py-2 text-xs font-bold text-white bg-slate-900 hover:bg-slate-800 rounded-lg disabled:opacity-50">
              {submitting ? "Logging..." : "Record Reading"}
            </button>
          </div>
        </form>
      </Modal>

      <Modal
        isOpen={activeModal?.type === "VERIFY"}
        onClose={() => setActiveModal(null)}
        title={`Verify Arrival & Complete Delivery — ${modalTransfer?.transfer_number || ""}`}
      >
        <ErrorAlert message={modalError} onDismiss={() => setModalError(null)} />
        <form
          onSubmit={(e) => {
            e.preventDefault();
            const payload = {
              arrival_temperature: parseFloat(verifyForm.arrival_temperature),
              inspection_notes: verifyForm.inspection_notes.trim()
            };
            if (verifyForm.target_storage_unit) {
              payload.target_storage_unit = verifyForm.target_storage_unit;
            }
            runAction(
              () => completeTransfer(modalTransfer.id, payload),
              `Arrival verification completed for ${modalTransfer.transfer_number}.`,
              (res) => {
                if (res?.status === "REJECTED_ON_ARRIVAL") {
                  setError(
                    `Arrival rejected for ${modalTransfer.transfer_number}: cold-chain breach detected; units quarantined/discarded as biohazard.`
                  );
                  return "error";
                }
                return `Transfer ${modalTransfer.transfer_number} verified and delivered to destination inventory.`;
              }
            );
          }}
          className="space-y-4"
        >
          <div>
            <label className="block text-xs font-semibold text-slate-700 uppercase mb-1">
              Arrival Temperature (°C)
            </label>
            <input
              type="number"
              step="0.1"
              required
              placeholder="Enter measured °C"
              value={verifyForm.arrival_temperature}
              onChange={(e) => setVerifyForm({ ...verifyForm, arrival_temperature: e.target.value })}
              className="w-full px-3 py-2 text-sm bg-slate-50 border border-slate-200 rounded-lg"
            />
            <p className="text-[11px] text-slate-500 mt-1">
              Valid range: <strong>{getTempRangeLabel(modalTransfer?.component_code)}</strong>. Breached arrivals are automatically rejected and discarded as biohazard.
            </p>
          </div>
          <div>
            <label className="block text-xs font-semibold text-slate-700 uppercase mb-1">
              Target Storage Unit (Optional)
            </label>
            <select
              value={verifyForm.target_storage_unit}
              onChange={(e) => setVerifyForm({ ...verifyForm, target_storage_unit: e.target.value })}
              className="w-full px-3 py-2 text-sm bg-slate-50 border border-slate-200 rounded-lg"
            >
              <option value="">-- Unassigned --</option>
              {matchingDestStorage.map((su) => (
                <option key={su.id} value={su.id}>
                  {su.unit_name} ({su.target_temp_min}°C to {su.target_temp_max}°C)
                </option>
              ))}
            </select>
          </div>
          <div>
            <label className="block text-xs font-semibold text-slate-700 uppercase mb-1">
              Physical Inspection Notes
            </label>
            <textarea
              required
              rows={2}
              value={verifyForm.inspection_notes}
              onChange={(e) => setVerifyForm({ ...verifyForm, inspection_notes: e.target.value })}
              className="w-full px-3 py-2 text-sm bg-slate-50 border border-slate-200 rounded-lg"
              placeholder="Seal integrity, visual hemolysis check, logger verification..."
            />
          </div>
          <div className="flex justify-end gap-2 pt-2 border-t border-slate-100">
            <button type="button" onClick={() => setActiveModal(null)} className="px-4 py-2 text-xs font-semibold text-slate-600 rounded-lg">Cancel</button>
            <button type="submit" disabled={submitting} className="px-4 py-2 text-xs font-bold text-white bg-emerald-600 hover:bg-emerald-700 rounded-lg disabled:opacity-50">
              {submitting ? "Verifying..." : "Verify Arrival & Complete"}
            </button>
          </div>
        </form>
      </Modal>

      <Modal
        isOpen={activeModal?.type === "CANCEL"}
        onClose={() => setActiveModal(null)}
        title={`Cancel Transfer — ${modalTransfer?.transfer_number || ""}`}
      >
        <ErrorAlert message={modalError} onDismiss={() => setModalError(null)} />
        <form
          onSubmit={(e) => {
            e.preventDefault();
            runAction(
              () => cancelTransfer(modalTransfer.id, cancelReason.trim()),
              `Transfer ${modalTransfer.transfer_number} cancelled and any reserved units released.`
            );
          }}
          className="space-y-4"
        >
          <div>
            <label className="block text-xs font-semibold text-slate-700 uppercase mb-1">
              Cancellation Reason
            </label>
            <textarea
              required
              rows={3}
              value={cancelReason}
              onChange={(e) => setCancelReason(e.target.value)}
              className="w-full px-3 py-2 text-sm bg-slate-50 border border-slate-200 rounded-lg"
            />
          </div>
          <div className="flex justify-end gap-2 pt-2 border-t border-slate-100">
            <button type="button" onClick={() => setActiveModal(null)} className="px-4 py-2 text-xs font-semibold text-slate-600 rounded-lg">Back</button>
            <button type="submit" disabled={submitting} className="px-4 py-2 text-xs font-bold text-white bg-rose-600 hover:bg-rose-700 rounded-lg disabled:opacity-50">
              {submitting ? "Cancelling..." : "Confirm Cancellation"}
            </button>
          </div>
        </form>
      </Modal>
    </div>
  );
};
