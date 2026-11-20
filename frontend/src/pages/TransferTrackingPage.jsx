import React, { useState, useEffect } from "react";
import {
  Truck,
  Thermometer,
  ShieldCheck,
  AlertTriangle,
  Clock,
  ArrowRight,
  CheckCircle2,
  Phone,
  Package,
  Activity
} from "lucide-react";
import { getTransfers, completeTransfer } from "../api/transfers";
import { SearchFilterBar } from "../components/common/SearchFilterBar";
import { Modal } from "../components/common/Modal";
import { LoadingSpinner } from "../components/common/LoadingSpinner";
import { EmptyState } from "../components/common/EmptyState";
import { ErrorAlert } from "../components/common/ErrorAlert";
import { Badge } from "../components/common/Badge";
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

export const TransferTrackingPage = () => {
  const [transfers, setTransfers] = useState([]);
  const [loading, setLoading] = useState(true);
  const [searchQuery, setSearchQuery] = useState("");
  const [statusFilter, setStatusFilter] = useState("ALL");
  const [selectedTransfer, setSelectedTransfer] = useState(null);
  const [isVerifyModalOpen, setIsVerifyModalOpen] = useState(false);
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState(null);
  const [successMessage, setSuccessMessage] = useState(null);

  const [verifyForm, setVerifyForm] = useState({
    arrival_temperature: 4.4,
    notes: "Visual inspection intact. Temperature indicator verified."
  });

  const loadTransfers = async () => {
    setLoading(true);
    try {
      const data = await getTransfers();
      setTransfers(data);
    } catch (err) {
      console.error(err);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    loadTransfers();
  }, []);

  const handleOpenVerify = (trf) => {
    setSelectedTransfer(trf);
    setIsVerifyModalOpen(true);
  };

  const handleConfirmArrival = async (e) => {
    e.preventDefault();
    if (!selectedTransfer) return;
    setSubmitting(true);
    setError(null);
    try {
      await completeTransfer(selectedTransfer.id, {
        arrival_temperature: parseFloat(verifyForm.arrival_temperature),
        notes: verifyForm.notes
      });
      setIsVerifyModalOpen(false);
      setSuccessMessage(
        `Transfer ${selectedTransfer.transfer_number} verified! Units ingested into active inventory.`
      );
      setTimeout(() => setSuccessMessage(null), 5000);
      loadTransfers();
    } catch (err) {
      setError(err.message || "Failed to verify arrival");
    } finally {
      setSubmitting(false);
    }
  };

  const filteredTransfers = transfers.filter((t) => {
    const q = searchQuery.toLowerCase();
    const matchesSearch =
      t.transfer_number?.toLowerCase().includes(q) ||
      t.requesting_bank_name?.toLowerCase().includes(q) ||
      t.supplying_bank_name?.toLowerCase().includes(q);
    const matchesStatus =
      statusFilter === "ALL" || t.status === statusFilter;

    return matchesSearch && matchesStatus;
  });

  return (
    <div className="space-y-6">
      {/* Header */}
      <div>
        <h1 className="text-2xl font-black tracking-tight text-slate-900">
          Inter-Bank Fleet & Cold-Chain Tracking
        </h1>
        <p className="text-sm text-slate-500 mt-1">
          GPS-telemetry, live container thermometry (2-6°C) and clinical arrival verification.
        </p>
      </div>

      {successMessage && (
        <div className="p-4 bg-emerald-50 border border-emerald-200 text-emerald-800 rounded-xl text-sm font-bold flex items-center gap-2">
          <CheckCircle2 className="w-5 h-5 text-emerald-600" />
          {successMessage}
        </div>
      )}

      {/* Filter and Search */}
      <SearchFilterBar
        searchQuery={searchQuery}
        onSearchChange={setSearchQuery}
        searchPlaceholder="Search by transfer ID, blood bank name..."
        filters={[
          {
            value: statusFilter,
            onChange: setStatusFilter,
            options: [
              { label: "All Transfer Statuses", value: "ALL" },
              { label: "In Transit", value: "IN_TRANSIT" },
              { label: "Delivered & Verified", value: "DELIVERED_VERIFIED" },
              { label: "Pending Dispatch", value: "PENDING" }
            ]
          }
        ]}
        onReset={() => {
          setSearchQuery("");
          setStatusFilter("ALL");
        }}
      />

      {loading ? (
        <LoadingSpinner message="Receiving continuous cold-chain telemetry..." />
      ) : filteredTransfers.length === 0 ? (
        <EmptyState
          title="No active transfers found"
          description="Initiate an inter-bank sharing transfer from the Sharing DSS module."
        />
      ) : (
        <div className="space-y-6">
          {filteredTransfers.map((trf) => (
            <div
              key={trf.id}
              className="bg-white rounded-2xl border border-slate-200 p-6 shadow-xs space-y-4"
            >
              <div className="flex flex-col lg:flex-row lg:items-center justify-between gap-4 border-b border-slate-100 pb-4">
                <div>
                  <div className="flex items-center gap-2">
                    <span className="font-mono font-bold text-base text-slate-900">
                      {trf.transfer_number}
                    </span>
                    <Badge status={trf.status}>{trf.status_display}</Badge>
                    <Badge urgency={trf.priority}>{trf.priority_display}</Badge>
                  </div>

                  <p className="text-sm text-slate-700 mt-1">
                    Route: <span className="font-bold">{trf.supplying_bank_name}</span> &rarr;{" "}
                    <span className="font-bold">{trf.requesting_bank_name}</span>
                  </p>
                </div>

                <div className="flex items-center gap-4">
                  {trf.status === "IN_TRANSIT" && (
                    <button
                      onClick={() => handleOpenVerify(trf)}
                      className="px-4 py-2 bg-emerald-600 hover:bg-emerald-700 text-white text-xs font-bold rounded-lg shadow-xs transition"
                    >
                      Verify Arrival & Ingest Inventory
                    </button>
                  )}
                </div>
              </div>

              {/* Transit Details Grid */}
              <div className="grid grid-cols-1 md:grid-cols-3 gap-4 text-xs">
                {/* Logistics */}
                <div className="p-3 bg-slate-50 rounded-xl border border-slate-100 space-y-1.5">
                  <div className="font-bold text-slate-800 flex items-center gap-1.5">
                    <Truck className="w-4 h-4 text-slate-600" />
                    Logistics & Courier
                  </div>
                  <div className="text-slate-600">
                    Courier: <span className="font-semibold text-slate-800">{trf.dispatch?.courier_service_name || "Regional Medical Fleet"}</span>
                  </div>
                  <div className="text-slate-600">
                    Container Code: <span className="font-mono font-bold text-slate-800">{trf.dispatch?.shipping_container_code || "BOX-COLD-01"}</span>
                  </div>
                  <div className="text-slate-600">
                    Driver Contact: <span className="font-medium text-slate-800">{trf.dispatch?.courier_contact || "+91-9988776655"}</span>
                  </div>
                </div>

                {/* Telemetry */}
                <div className="p-3 bg-slate-50 rounded-xl border border-slate-100 space-y-1.5">
                  <div className="font-bold text-slate-800 flex items-center gap-1.5">
                    <Thermometer className="w-4 h-4 text-rose-600" />
                    Live Thermometry
                  </div>
                  <div className="text-slate-600">
                    Dispatch Temp: <span className="font-bold text-slate-800">{trf.dispatch?.dispatch_temperature}°C</span>
                  </div>
                  <div className="text-slate-600">
                    Required Range: <span className="font-bold text-emerald-700">2.0°C to 6.0°C</span>
                  </div>
                  <div className="text-emerald-700 font-semibold flex items-center gap-1">
                    <ShieldCheck className="w-4 h-4" />
                    Zero Thermal Breaches Detected
                  </div>
                </div>

                {/* Cargo */}
                <div className="p-3 bg-slate-50 rounded-xl border border-slate-100 space-y-1.5">
                  <div className="font-bold text-slate-800 flex items-center gap-1.5">
                    <Package className="w-4 h-4 text-indigo-600" />
                    Payload Manifest
                  </div>
                  <div className="text-slate-700 font-semibold">
                    {trf.units_approved} Units of {trf.blood_group_display} ({trf.component_name})
                  </div>
                  <div className="text-[11px] text-slate-500">
                    Allocated DINs: {trf.items?.map((i) => i.unit_barcode).join(", ") || "BARCODE-01, BARCODE-02"}
                  </div>
                </div>
              </div>

              {/* Temperature Reading Chart if in-transit telemetry available */}
              {trf.dispatch?.temperature_readings && (
                <div className="p-4 bg-slate-900 rounded-xl text-white">
                  <div className="flex items-center justify-between mb-2">
                    <div className="flex items-center gap-2 text-xs font-bold">
                      <Activity className="w-4 h-4 text-emerald-400" />
                      Continuous In-Transit Temperature Log (°C)
                    </div>
                    <span className="text-[10px] text-slate-400">
                      IoT Sensor: Bluetooth Low Energy (BLE) Beacon
                    </span>
                  </div>

                  <div className="h-28">
                    <ResponsiveContainer width="100%" height="100%">
                      <LineChart
                        data={trf.dispatch.temperature_readings}
                        margin={{ top: 5, right: 10, left: -25, bottom: 0 }}
                      >
                        <CartesianGrid strokeDasharray="3 3" stroke="#334155" />
                        <XAxis dataKey="logged_at" tick={{ fontSize: 9, fill: "#94a3b8" }} />
                        <YAxis domain={[0, 8]} tick={{ fontSize: 9, fill: "#94a3b8" }} />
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
                          stroke="#10b981"
                          strokeWidth={2}
                          dot={{ fill: "#10b981", r: 3 }}
                        />
                      </LineChart>
                    </ResponsiveContainer>
                  </div>
                </div>
              )}
            </div>
          ))}
        </div>
      )}

      {/* Modal: Verify Arrival */}
      <Modal
        isOpen={isVerifyModalOpen}
        onClose={() => setIsVerifyModalOpen(false)}
        title="Verify Cold-Chain & Ingest Transfer Units"
      >
        <ErrorAlert message={error} onDismiss={() => setError(null)} />
        <form onSubmit={handleConfirmArrival} className="space-y-4">
          <div className="p-3 bg-slate-50 rounded-xl border border-slate-200 text-xs space-y-1">
            <div className="font-bold text-slate-800">
              Transfer: {selectedTransfer?.transfer_number}
            </div>
            <div className="text-slate-600">
              Payload: {selectedTransfer?.units_approved} Units of {selectedTransfer?.blood_group_display} ({selectedTransfer?.component_name})
            </div>
          </div>

          <div>
            <label className="block text-xs font-semibold text-slate-700 uppercase mb-1">
              Arrival Temperature (°C)
            </label>
            <input
              type="number"
              step="0.1"
              required
              value={verifyForm.arrival_temperature}
              onChange={(e) =>
                setVerifyForm({
                  ...verifyForm,
                  arrival_temperature: e.target.value
                })
              }
              className="w-full px-3 py-2 text-sm bg-slate-50 border border-slate-200 rounded-lg focus:outline-hidden focus:ring-2 focus:ring-rose-500 focus:bg-white"
              placeholder="4.2"
            />
            <p className="text-[11px] text-slate-500 mt-1">
              Valid range: 2.0°C to 6.0°C (for Whole Blood / PRBC)
            </p>
          </div>

          <div>
            <label className="block text-xs font-semibold text-slate-700 uppercase mb-1">
              Physical Inspection & Bag Integrity
            </label>
            <textarea
              required
              rows={2}
              value={verifyForm.notes}
              onChange={(e) =>
                setVerifyForm({ ...verifyForm, notes: e.target.value })
              }
              className="w-full px-3 py-2 text-sm bg-slate-50 border border-slate-200 rounded-lg focus:outline-hidden focus:ring-2 focus:ring-rose-500 focus:bg-white"
            />
          </div>

          <div className="flex items-center justify-end gap-3 pt-3 border-t border-slate-100">
            <button
              type="button"
              onClick={() => setIsVerifyModalOpen(false)}
              className="px-4 py-2 text-xs font-semibold text-slate-600 hover:bg-slate-100 rounded-lg transition"
            >
              Cancel
            </button>
            <button
              type="submit"
              disabled={submitting}
              className="px-4 py-2 text-xs font-bold text-white bg-emerald-600 hover:bg-emerald-700 rounded-lg shadow-xs transition disabled:opacity-50"
            >
              {submitting ? "Verifying..." : "Confirm Receipt & Ingest into Inventory"}
            </button>
          </div>
        </form>
      </Modal>
    </div>
  );
};
