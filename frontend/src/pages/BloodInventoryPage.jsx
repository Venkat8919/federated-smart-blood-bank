import React, { useState, useEffect } from "react";
import {
  Droplet,
  Plus,
  ShieldCheck,
  AlertTriangle,
  Clock,
  Thermometer,
  Layers,
  RefreshCw,
  Search,
  Filter
} from "lucide-react";
import {
  getInventoryUnits,
  createBloodUnit,
  sweepExpiredUnits
} from "../api/inventory";
import { SearchFilterBar } from "../components/common/SearchFilterBar";
import { Modal } from "../components/common/Modal";
import { LoadingSpinner } from "../components/common/LoadingSpinner";
import { EmptyState } from "../components/common/EmptyState";
import { ErrorAlert } from "../components/common/ErrorAlert";
import { Badge } from "../components/common/Badge";
import {
  BLOOD_GROUPS,
  BLOOD_COMPONENTS,
  BLOOD_UNIT_STATUSES
} from "../utils/constants";
import { formatTimeRemaining, formatDateTime } from "../utils/formatters";

export const BloodInventoryPage = () => {
  const [units, setUnits] = useState([]);
  const [loading, setLoading] = useState(true);
  const [searchQuery, setSearchQuery] = useState("");
  const [bloodGroupFilter, setBloodGroupFilter] = useState("ALL");
  const [componentFilter, setComponentFilter] = useState("ALL");
  const [statusFilter, setStatusFilter] = useState("ALL");
  const [isModalOpen, setIsModalOpen] = useState(false);
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState(null);
  const [sweepMessage, setSweepMessage] = useState(null);

  const [formData, setFormData] = useState({
    unit_barcode: "",
    blood_group: "O_NEGATIVE",
    component: "comp-prbc",
    volume_ml: 300,
    storage_unit_name: "Main Red Cell Refrigerator (2-6°C)",
    tti_status: "Certified Safe"
  });

  const loadInventory = async () => {
    setLoading(true);
    try {
      const data = await getInventoryUnits();
      setUnits(data);
    } catch (err) {
      console.error(err);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    loadInventory();
  }, []);

  const handleSweepExpired = async () => {
    try {
      const result = await sweepExpiredUnits();
      setSweepMessage(
        `Automated sweep completed: ${result.expired_quarantined || 0} unit(s) quarantined.`
      );
      setTimeout(() => setSweepMessage(null), 5000);
      loadInventory();
    } catch (err) {
      setError("Failed to run automated expiry sweep");
    }
  };

  const handleCreateUnit = async (e) => {
    e.preventDefault();
    setSubmitting(true);
    setError(null);
    try {
      const newUnit = await createBloodUnit({
        ...formData,
        unit_barcode:
          formData.unit_barcode ||
          `BAG-${formData.blood_group.slice(0, 3)}-${Date.now().toString().slice(-4)}`
      });
      setUnits([newUnit, ...units]);
      setIsModalOpen(false);
    } catch (err) {
      setError(err.message || "Failed to catalog blood unit");
    } finally {
      setSubmitting(false);
    }
  };

  const filteredUnits = units.filter((u) => {
    const q = searchQuery.toLowerCase();
    const matchesSearch =
      u.unit_barcode?.toLowerCase().includes(q) ||
      u.blood_group_display?.toLowerCase().includes(q) ||
      u.component_name?.toLowerCase().includes(q);
    const matchesGroup =
      bloodGroupFilter === "ALL" || u.blood_group === bloodGroupFilter;
    const matchesComp =
      componentFilter === "ALL" ||
      u.component_name?.toLowerCase().includes(componentFilter.toLowerCase());
    const matchesStatus =
      statusFilter === "ALL" || u.status === statusFilter;

    return matchesSearch && matchesGroup && matchesComp && matchesStatus;
  });

  return (
    <div className="space-y-6">
      {/* Header */}
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-black tracking-tight text-slate-900">
            Certified Blood Unit Inventory
          </h1>
          <p className="text-sm text-slate-500 mt-1">
            Independent barcode tracking, shelf-life chronometry, cold-chain storage allocation & TTI safety certification.
          </p>
        </div>

        <div className="flex items-center gap-3">
          <button
            onClick={handleSweepExpired}
            className="inline-flex items-center gap-1.5 px-3 py-2 bg-slate-100 hover:bg-slate-200 text-slate-700 text-xs font-semibold rounded-lg border border-slate-300 transition"
          >
            <Clock className="w-3.5 h-3.5 text-amber-600" />
            Sweep Expired Units
          </button>
          <button
            onClick={() => setIsModalOpen(true)}
            className="inline-flex items-center gap-2 px-4 py-2 bg-rose-600 hover:bg-rose-700 text-white text-sm font-semibold rounded-lg shadow-xs transition"
          >
            <Plus className="w-4 h-4" />
            Catalog New Unit
          </button>
        </div>
      </div>

      {sweepMessage && (
        <div className="p-3 bg-emerald-50 text-emerald-800 border border-emerald-200 rounded-xl text-xs font-semibold flex items-center gap-2">
          <ShieldCheck className="w-4 h-4 text-emerald-600" />
          {sweepMessage}
        </div>
      )}

      {/* Filter and Search */}
      <SearchFilterBar
        searchQuery={searchQuery}
        onSearchChange={setSearchQuery}
        searchPlaceholder="Scan barcode or search by ID, blood group, component..."
        filters={[
          {
            value: bloodGroupFilter,
            onChange: setBloodGroupFilter,
            options: [
              { label: "All Groups", value: "ALL" },
              ...Object.entries(BLOOD_GROUPS).map(([k, v]) => ({
                label: v.display,
                value: k
              }))
            ]
          },
          {
            value: componentFilter,
            onChange: setComponentFilter,
            options: [
              { label: "All Components", value: "ALL" },
              { label: "PRBC", value: "PRBC" },
              { label: "Platelets", value: "Platelet" },
              { label: "FFP", value: "Plasma" }
            ]
          },
          {
            value: statusFilter,
            onChange: setStatusFilter,
            options: [
              { label: "All Statuses", value: "ALL" },
              { label: "Available Only", value: "AVAILABLE" },
              { label: "Reserved", value: "RESERVED" },
              { label: "Quarantine", value: "QUARANTINE" }
            ]
          }
        ]}
        onReset={() => {
          setSearchQuery("");
          setBloodGroupFilter("ALL");
          setComponentFilter("ALL");
          setStatusFilter("ALL");
        }}
      />

      {loading ? (
        <LoadingSpinner message="Auditing physical inventory and cold units..." />
      ) : filteredUnits.length === 0 ? (
        <EmptyState
          title="No blood units found"
          description="Try adjusting your filters or catalog a freshly fractionated blood unit."
          actionLabel="Catalog Blood Unit"
          onAction={() => setIsModalOpen(true)}
        />
      ) : (
        <div className="bg-white rounded-2xl border border-slate-200 overflow-hidden shadow-xs">
          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs text-slate-600">
              <thead className="bg-slate-50 border-b border-slate-200 text-slate-700 font-semibold uppercase tracking-wider">
                <tr>
                  <th className="px-5 py-3.5">Unit Barcode / DIN</th>
                  <th className="px-4 py-3.5">Blood Group</th>
                  <th className="px-4 py-3.5">Fractionated Component</th>
                  <th className="px-4 py-3.5">Storage Location</th>
                  <th className="px-4 py-3.5">Remaining Shelf Life</th>
                  <th className="px-4 py-3.5">TTI Certification</th>
                  <th className="px-4 py-3.5 text-right">Status</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {filteredUnits.map((unit) => {
                  const shelfLife = formatTimeRemaining(unit.expiry_date);
                  return (
                    <tr key={unit.id} className="hover:bg-slate-50/80 transition">
                      <td className="px-5 py-4">
                        <div className="font-mono font-bold text-slate-900 text-sm">
                          {unit.unit_barcode}
                        </div>
                        <div className="text-[11px] text-slate-400">
                          Vol: {unit.volume_ml} mL
                        </div>
                      </td>

                      <td className="px-4 py-4">
                        <span className="inline-flex items-center justify-center w-8 h-8 rounded-lg bg-rose-100 text-rose-700 font-black text-xs border border-rose-200">
                          {unit.blood_group_display || unit.blood_group}
                        </span>
                      </td>

                      <td className="px-4 py-4 font-semibold text-slate-800">
                        {unit.component_name}
                      </td>

                      <td className="px-4 py-4">
                        <div className="flex items-center gap-1.5 font-medium text-slate-700">
                          <Thermometer className="w-3.5 h-3.5 text-rose-500" />
                          <span>{unit.storage_unit_name}</span>
                        </div>
                        <div className="text-[10px] text-slate-400">
                          {unit.blood_bank_name}
                        </div>
                      </td>

                      <td className="px-4 py-4">
                        <span
                          className={`font-semibold text-xs px-2.5 py-1 rounded-md border ${
                            shelfLife.isExpiringSoon
                              ? "bg-amber-50 text-amber-800 border-amber-200"
                              : "bg-slate-100 text-slate-700 border-slate-200"
                          }`}
                        >
                          {shelfLife.text}
                        </span>
                      </td>

                      <td className="px-4 py-4">
                        <span
                          className={`inline-flex items-center gap-1 text-[11px] font-semibold ${
                            unit.tti_status?.includes("Safe")
                              ? "text-emerald-700"
                              : "text-amber-700"
                          }`}
                        >
                          <ShieldCheck className="w-3.5 h-3.5" />
                          {unit.tti_status}
                        </span>
                      </td>

                      <td className="px-4 py-4 text-right">
                        <Badge status={unit.status}>{unit.status_display}</Badge>
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        </div>
      )}

      {/* Modal: Catalog New Unit */}
      <Modal
        isOpen={isModalOpen}
        onClose={() => setIsModalOpen(false)}
        title="Catalog Fractionated Blood Unit"
      >
        <ErrorAlert message={error} onDismiss={() => setError(null)} />
        <form onSubmit={handleCreateUnit} className="space-y-4">
          <div className="grid grid-cols-2 gap-3">
            <div>
              <label className="block text-xs font-semibold text-slate-700 uppercase mb-1">
                Unit Barcode / DIN
              </label>
              <input
                type="text"
                value={formData.unit_barcode}
                onChange={(e) =>
                  setFormData({ ...formData, unit_barcode: e.target.value })
                }
                className="w-full px-3 py-2 text-sm bg-slate-50 border border-slate-200 rounded-lg focus:outline-hidden focus:ring-2 focus:ring-rose-500 focus:bg-white font-mono"
                placeholder="Auto-generated if empty"
              />
            </div>
            <div>
              <label className="block text-xs font-semibold text-slate-700 uppercase mb-1">
                Blood Group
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
          </div>

          <div className="grid grid-cols-2 gap-3">
            <div>
              <label className="block text-xs font-semibold text-slate-700 uppercase mb-1">
                Component Type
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
                Volume (mL)
              </label>
              <input
                type="number"
                required
                value={formData.volume_ml}
                onChange={(e) =>
                  setFormData({ ...formData, volume_ml: parseInt(e.target.value) })
                }
                className="w-full px-3 py-2 text-sm bg-slate-50 border border-slate-200 rounded-lg focus:outline-hidden focus:ring-2 focus:ring-rose-500 focus:bg-white"
              />
            </div>
          </div>

          <div>
            <label className="block text-xs font-semibold text-slate-700 uppercase mb-1">
              Storage Refrigerator / Chamber
            </label>
            <input
              type="text"
              required
              value={formData.storage_unit_name}
              onChange={(e) =>
                setFormData({ ...formData, storage_unit_name: e.target.value })
              }
              className="w-full px-3 py-2 text-sm bg-slate-50 border border-slate-200 rounded-lg focus:outline-hidden focus:ring-2 focus:ring-rose-500 focus:bg-white"
            />
          </div>

          <div className="flex items-center justify-end gap-3 pt-3 border-t border-slate-100">
            <button
              type="button"
              onClick={() => setIsModalOpen(false)}
              className="px-4 py-2 text-xs font-semibold text-slate-600 hover:bg-slate-100 rounded-lg transition"
            >
              Cancel
            </button>
            <button
              type="submit"
              disabled={submitting}
              className="px-4 py-2 text-xs font-bold text-white bg-rose-600 hover:bg-rose-700 rounded-lg shadow-xs transition disabled:opacity-50"
            >
              {submitting ? "Cataloging..." : "Catalog Unit"}
            </button>
          </div>
        </form>
      </Modal>
    </div>
  );
};
