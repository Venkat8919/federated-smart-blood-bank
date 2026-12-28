import React, { useState, useEffect, useCallback } from "react";
import { Plus, ShieldCheck, AlertTriangle, Clock, Thermometer, RefreshCw } from "lucide-react";
import { useAuth } from "../context/AuthContext";
import { useToast } from "../context/ToastContext";
import {
  getInventoryUnits,
  getAggregates,
  getComponents,
  createBloodUnit,
  sweepExpiredUnits,
  discardUnit
} from "../api/inventory";
import { getBloodBanks, getStorageUnits } from "../api/hospitals";
import { getDonations } from "../api/donors";
import { SearchFilterBar } from "../components/common/SearchFilterBar";
import { Modal } from "../components/common/Modal";
import { LoadingSpinner } from "../components/common/LoadingSpinner";
import { EmptyState } from "../components/common/EmptyState";
import { ErrorAlert } from "../components/common/ErrorAlert";
import { Badge } from "../components/common/Badge";
import { CopyButton } from "../components/common/CopyButton";
import { BLOOD_GROUPS, BLOOD_UNIT_STATUSES } from "../utils/constants";
import { formatTimeRemaining } from "../utils/formatters";

export const BloodInventoryPage = () => {
  const { user, isSystemAdmin, isBankAdmin, isBankStaff } = useAuth();
  const toast = useToast();
  const canMutate = isSystemAdmin || isBankAdmin || isBankStaff;
  const canSweep = isSystemAdmin || isBankAdmin;

  const [units, setUnits] = useState([]);
  const [aggregates, setAggregates] = useState([]);
  const [components, setComponents] = useState([]);
  const [bloodBanks, setBloodBanks] = useState([]);
  const [storageUnits, setStorageUnits] = useState([]);
  const [donations, setDonations] = useState([]);
  const [loading, setLoading] = useState(true);
  const [searchQuery, setSearchQuery] = useState("");
  const [bloodGroupFilter, setBloodGroupFilter] = useState("ALL");
  const [componentFilter, setComponentFilter] = useState("ALL");
  const [statusFilter, setStatusFilter] = useState("ALL");
  const [isModalOpen, setIsModalOpen] = useState(false);
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState(null);
  const [sweepMessage, setSweepMessage] = useState(null);

  const getLocalNowInput = () => {
    const d = new Date();
    const pad = (n) => String(n).padStart(2, "0");
    return `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}T${pad(d.getHours())}:${pad(d.getMinutes())}`;
  };

  const [formData, setFormData] = useState({
    unit_barcode: "",
    donation_record: "",
    blood_bank: user?.blood_bank || "",
    blood_group: "O_POSITIVE",
    component_type: "",
    volume_ml: 300,
    storage_unit: "",
    collection_date: getLocalNowInput()
  });

  const loadInventory = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const compsData = await getComponents();
      setComponents(compsData);

      if (canMutate) {
        const [unitsData, banksData, storageData, donationsData] = await Promise.all([
          getInventoryUnits(),
          getBloodBanks(),
          getStorageUnits(),
          getDonations()
        ]);
        setUnits(unitsData);
        setAggregates([]);
        setBloodBanks(banksData);
        setStorageUnits(storageData);
        setDonations(donationsData);
        setFormData((prev) => ({
          ...prev,
          blood_bank: user?.blood_bank || prev.blood_bank || banksData[0]?.id || "",
          component_type: prev.component_type || (compsData[0]?.id ? String(compsData[0].id) : ""),
          donation_record: prev.donation_record || donationsData[0]?.id || "",
          storage_unit: prev.storage_unit || storageData[0]?.id || ""
        }));
      } else {
        const aggData = await getAggregates();
        setUnits([]);
        setAggregates(aggData);
      }
    } catch (err) {
      setError(err.message || "Failed to load inventory.");
    } finally {
      setLoading(false);
    }
  }, [canMutate, user?.blood_bank]);

  useEffect(() => {
    loadInventory();
  }, [loadInventory]);

  const handleSweepExpired = async () => {
    setError(null);
    setSweepMessage(null);
    try {
      const result = await sweepExpiredUnits(user?.blood_bank || undefined);
      const msg = `Automated sweep completed: ${result.expired_units_swept ?? 0} unit(s) transitioned to EXPIRED.`;
      setSweepMessage(msg);
      toast.success(msg);
      await loadInventory();
    } catch (err) {
      setError(err.message || "Failed to run automated expiry sweep.");
    }
  };

  const handleCreateUnit = async (e) => {
    e.preventDefault();
    setSubmitting(true);
    setError(null);
    try {
      const payload = {
        unit_barcode: formData.unit_barcode.trim(),
        donation_record: formData.donation_record,
        blood_bank: formData.blood_bank,
        blood_group: formData.blood_group,
        component_type: parseInt(formData.component_type, 10),
        volume_ml: parseInt(formData.volume_ml, 10),
        collection_date: formData.collection_date
          ? new Date(formData.collection_date).toISOString()
          : new Date().toISOString(),
        status: "QUARANTINE"
      };
      if (formData.storage_unit) payload.storage_unit = formData.storage_unit;
      await createBloodUnit(payload);
      setIsModalOpen(false);
      setFormData((prev) => ({ ...prev, unit_barcode: "" }));
      await loadInventory();
    } catch (err) {
      setError(err.message || "Failed to catalog blood unit.");
    } finally {
      setSubmitting(false);
    }
  };

  const matchingStorageUnits = storageUnits.filter(
    (su) => !formData.blood_bank || String(su.blood_bank) === String(formData.blood_bank)
  );
  const matchingDonations = donations.filter(
    (dn) => !formData.blood_bank || String(dn.blood_bank) === String(formData.blood_bank)
  );

  const filteredUnits = units.filter((u) => {
    const q = searchQuery.toLowerCase();
    const matchesSearch =
      u.unit_barcode?.toLowerCase().includes(q) ||
      u.blood_group_display?.toLowerCase().includes(q) ||
      u.component_name?.toLowerCase().includes(q);
    const matchesGroup =
      bloodGroupFilter === "ALL" || u.blood_group === bloodGroupFilter;
    const matchesComp =
      componentFilter === "ALL" || String(u.component_type) === componentFilter;
    const matchesStatus =
      statusFilter === "ALL" || u.status === statusFilter;
    return matchesSearch && matchesGroup && matchesComp && matchesStatus;
  });

  const filteredAggregates = aggregates.filter((a) => {
    const q = searchQuery.toLowerCase();
    const matchesSearch =
      a.blood_bank_name?.toLowerCase().includes(q) ||
      a.blood_group_display?.toLowerCase().includes(q) ||
      a.component_name?.toLowerCase().includes(q);
    const matchesGroup =
      bloodGroupFilter === "ALL" || a.blood_group === bloodGroupFilter;
    const matchesComp =
      componentFilter === "ALL" || String(a.component_type) === componentFilter;
    return matchesSearch && matchesGroup && matchesComp;
  });

  return (
    <div className="space-y-6">
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-black tracking-tight text-slate-900">
            Blood Unit Inventory
          </h1>
          <p className="text-sm text-slate-500 mt-1">
            Live physical bag tracking, mandatory quarantine intake, shelf-life monitoring & verified TTI verdicts.
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2.5">
          <button
            type="button"
            onClick={loadInventory}
            disabled={loading}
            className="inline-flex items-center gap-1.5 px-3 py-2 bg-white hover:bg-slate-50 text-slate-700 text-xs font-semibold rounded-lg border border-slate-300 transition disabled:opacity-50 cursor-pointer"
          >
            <RefreshCw className={`w-3.5 h-3.5 ${loading ? "animate-spin" : ""}`} />
            Refresh
          </button>
          {canSweep && (
            <button
              onClick={handleSweepExpired}
              className="inline-flex items-center gap-1.5 px-3 py-2 bg-slate-100 hover:bg-slate-200 text-slate-700 text-xs font-semibold rounded-lg border border-slate-300 transition cursor-pointer"
            >
              <Clock className="w-3.5 h-3.5 text-amber-600" />
              Sweep Expired Units
            </button>
          )}
          {canMutate && (
            <button
              onClick={() => setIsModalOpen(true)}
              className="inline-flex items-center gap-2 px-4 py-2 bg-rose-600 hover:bg-rose-700 text-white text-sm font-semibold rounded-lg shadow-xs transition cursor-pointer"
            >
              <Plus className="w-4 h-4" />
              Catalog New Unit
            </button>
          )}
        </div>
      </div>

      {/* Interactive Status Summary Strip */}
      {!loading && (canMutate ? (
        <div className="grid grid-cols-2 lg:grid-cols-4 gap-3">
          {[
            { label: "Available Units", key: "AVAILABLE", count: units.filter((u) => u.status === "AVAILABLE").length, activeClass: "border-emerald-400 bg-emerald-50 ring-1 ring-emerald-200", numClass: "text-emerald-700" },
            { label: "Quarantine (TTI)", key: "QUARANTINE", count: units.filter((u) => u.status === "QUARANTINE").length, activeClass: "border-amber-400 bg-amber-50 ring-1 ring-amber-200", numClass: "text-amber-700" },
            { label: "Reserved", key: "RESERVED", count: units.filter((u) => u.status === "RESERVED").length, activeClass: "border-indigo-400 bg-indigo-50 ring-1 ring-indigo-200", numClass: "text-indigo-700" },
            { label: "Expired", key: "EXPIRED", count: units.filter((u) => u.status === "EXPIRED").length, activeClass: "border-rose-400 bg-rose-50 ring-1 ring-rose-200", numClass: "text-rose-700" },
          ].map((card) => {
            const isSelected = statusFilter === card.key;
            return (
              <button
                key={card.key}
                type="button"
                onClick={() => setStatusFilter(isSelected ? "ALL" : card.key)}
                className={`p-3.5 rounded-xl border text-left transition cursor-pointer ${
                  isSelected ? card.activeClass : "bg-white border-slate-200 hover:border-slate-300"
                }`}
              >
                <div className="text-[11px] font-semibold uppercase tracking-wider text-slate-500">
                  {card.label}
                </div>
                <div className={`text-2xl font-black mt-1 tabular-nums ${card.numClass}`}>
                  {card.count}
                </div>
              </button>
            );
          })}
        </div>
      ) : (
        <div className="grid grid-cols-1 sm:grid-cols-3 gap-3">
          <div className="p-3.5 rounded-xl border bg-white border-slate-200">
            <div className="text-[11px] font-semibold uppercase tracking-wider text-slate-500">Total Available Units</div>
            <div className="text-2xl font-black mt-1 tabular-nums text-emerald-700">
              {aggregates.reduce((sum, a) => sum + (a.available_units || 0), 0)}
            </div>
          </div>
          <div className="p-3.5 rounded-xl border bg-white border-slate-200">
            <div className="text-[11px] font-semibold uppercase tracking-wider text-slate-500">Partner Blood Banks</div>
            <div className="text-2xl font-black mt-1 tabular-nums text-slate-900">
              {new Set(aggregates.map((a) => a.blood_bank).filter(Boolean)).size}
            </div>
          </div>
          <div className="p-3.5 rounded-xl border bg-white border-slate-200">
            <div className="text-[11px] font-semibold uppercase tracking-wider text-slate-500">Stock Lines Displayed</div>
            <div className="text-2xl font-black mt-1 tabular-nums text-sky-700">
              {filteredAggregates.length}
            </div>
          </div>
        </div>
      ))}

      <ErrorAlert message={error} onDismiss={() => setError(null)} />

      {sweepMessage && (
        <div className="p-3 bg-emerald-50 text-emerald-800 border border-emerald-200 rounded-xl text-xs font-semibold flex items-center gap-2">
          <ShieldCheck className="w-4 h-4 text-emerald-600" />
          {sweepMessage}
        </div>
      )}

      <SearchFilterBar
        searchQuery={searchQuery}
        onSearchChange={setSearchQuery}
        searchPlaceholder={
          canMutate
            ? "Search by barcode, blood group, or component..."
            : "Search by blood bank, blood group, or component..."
        }
        filters={[
          {
            value: bloodGroupFilter,
            onChange: setBloodGroupFilter,
            options: [
              { label: "All Groups", value: "ALL" },
              ...Object.entries(BLOOD_GROUPS).map(([k, v]) => ({ label: v.display, value: k }))
            ]
          },
          {
            value: componentFilter,
            onChange: setComponentFilter,
            options: [
              { label: "All Components", value: "ALL" },
              ...components.map((c) => ({ label: c.name, value: String(c.id) }))
            ]
          },
          ...(canMutate
            ? [
                {
                  value: statusFilter,
                  onChange: setStatusFilter,
                  options: [
                    { label: "All Statuses", value: "ALL" },
                    ...Object.entries(BLOOD_UNIT_STATUSES).map(([k, v]) => ({ label: v.label, value: k }))
                  ]
                }
              ]
            : [])
        ]}
        onReset={() => {
          setSearchQuery("");
          setBloodGroupFilter("ALL");
          setComponentFilter("ALL");
          setStatusFilter("ALL");
        }}
      />

      {loading ? (
        <LoadingSpinner message="Loading live blood inventory..." />
      ) : !canMutate ? (
        filteredAggregates.length === 0 ? (
          <EmptyState
            title="No inventory stock records found"
            description="Try adjusting your blood group or component filters."
          />
        ) : (
          <div className="bg-white rounded-2xl border border-slate-200 overflow-hidden shadow-xs">
            <div className="px-5 py-3 bg-sky-50 border-b border-sky-200 text-xs text-sky-900 font-medium">
              Read-only hospital stock view: showing aggregated availability across blood banks without unit-level barcodes or donor identifiers.
            </div>
            <div className="overflow-x-auto">
              <table className="w-full text-left text-xs text-slate-600">
                <thead className="bg-slate-50 border-b border-slate-200 text-slate-700 font-semibold uppercase tracking-wider">
                  <tr>
                    <th className="px-5 py-3.5">Blood Bank</th>
                    <th className="px-4 py-3.5">Blood Group</th>
                    <th className="px-4 py-3.5">Component</th>
                    <th className="px-4 py-3.5 text-right">Available</th>
                    <th className="px-4 py-3.5 text-right">Reserved</th>
                    <th className="px-4 py-3.5 text-right">Quarantine</th>
                    <th className="px-4 py-3.5 text-right">Expired</th>
                    <th className="px-4 py-3.5 text-right">Total</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100">
                  {filteredAggregates.map((row) => (
                    <tr key={row.id} className="hover:bg-slate-50/80 transition">
                      <td className="px-5 py-4 font-semibold text-slate-800">{row.blood_bank_name}</td>
                      <td className="px-4 py-4">
                        <span className="inline-flex items-center justify-center w-8 h-8 rounded-lg bg-rose-100 text-rose-700 font-black text-xs border border-rose-200">
                          {row.blood_group_display || row.blood_group}
                        </span>
                      </td>
                      <td className="px-4 py-4 font-medium text-slate-700">{row.component_name}</td>
                      <td className="px-4 py-4 text-right font-bold text-emerald-700">{row.available_units}</td>
                      <td className="px-4 py-4 text-right">{row.reserved_units}</td>
                      <td className="px-4 py-4 text-right">{row.quarantine_units}</td>
                      <td className="px-4 py-4 text-right">{row.expired_units}</td>
                      <td className="px-4 py-4 text-right font-semibold text-slate-900">{row.total_units}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>
        )
      ) : filteredUnits.length === 0 ? (
        <EmptyState
          title="No blood units found"
          description="Try adjusting your filters or catalog a newly derived blood unit in quarantine."
          actionLabel={canMutate ? "Catalog Blood Unit" : undefined}
          onAction={canMutate ? () => setIsModalOpen(true) : undefined}
        />
      ) : (
        <div className="bg-white rounded-2xl border border-slate-200 overflow-hidden shadow-xs">
          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs text-slate-600">
              <thead className="bg-slate-50 border-b border-slate-200 text-slate-700 font-semibold uppercase tracking-wider">
                <tr>
                  <th className="px-5 py-3.5">Unit Barcode</th>
                  <th className="px-4 py-3.5">Blood Group</th>
                  <th className="px-4 py-3.5">Component</th>
                  <th className="px-4 py-3.5">Storage Location</th>
                  <th className="px-4 py-3.5">Remaining Shelf Life</th>
                  <th className="px-4 py-3.5">TTI Panel</th>
                  <th className="px-4 py-3.5 text-right">Status</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {filteredUnits.map((unit) => {
                  const shelfLife = formatTimeRemaining(unit.expiry_date);
                  const ttiSafe = unit.tti_test?.overall_safe === true;
                  const ttiRecorded = Boolean(unit.tti_test);
                  return (
                    <tr key={unit.id} className="hover:bg-slate-50/80 transition">
                      <td className="px-5 py-4">
                        <div className="flex items-center gap-1">
                          <span className="font-mono font-bold text-slate-900 text-sm">{unit.unit_barcode}</span>
                          <CopyButton value={unit.unit_barcode} label="Copy unit barcode" />
                        </div>
                        <div className="text-[11px] text-slate-400">Vol: {unit.volume_ml} mL</div>
                      </td>
                      <td className="px-4 py-4">
                        <span className="inline-flex items-center justify-center w-8 h-8 rounded-lg bg-rose-100 text-rose-700 font-black text-xs border border-rose-200">
                          {unit.blood_group_display || unit.blood_group}
                        </span>
                      </td>
                      <td className="px-4 py-4 font-semibold text-slate-800">{unit.component_name}</td>
                      <td className="px-4 py-4">
                        <div className="flex items-center gap-1.5 font-medium text-slate-700">
                          <Thermometer className="w-3.5 h-3.5 text-rose-500" />
                          <span>{unit.storage_unit_name || "Unassigned"}</span>
                        </div>
                        <div className="text-[10px] text-slate-400">{unit.blood_bank_name}</div>
                      </td>
                      <td className="px-4 py-4">
                        <span
                          className={`font-semibold text-xs px-2.5 py-1 rounded-md border ${
                            unit.is_expired
                              ? "bg-rose-50 text-rose-800 border-rose-200"
                              : shelfLife.isExpiringSoon
                              ? "bg-amber-50 text-amber-800 border-amber-200"
                              : "bg-slate-100 text-slate-700 border-slate-200"
                          }`}
                        >
                          {unit.is_expired ? "Expired" : shelfLife.text}
                        </span>
                      </td>
                      <td className="px-4 py-4">
                        {ttiSafe ? (
                          <span className="inline-flex items-center gap-1 text-[11px] font-semibold text-emerald-700">
                            <ShieldCheck className="w-3.5 h-3.5" />
                            Non-Reactive (Safe)
                          </span>
                        ) : ttiRecorded ? (
                          <span className="inline-flex items-center gap-1 text-[11px] font-semibold text-rose-700">
                            <AlertTriangle className="w-3.5 h-3.5" />
                            Reactive / Unsafe
                          </span>
                        ) : (
                          <span className="inline-flex items-center gap-1 text-[11px] font-semibold text-amber-700">
                            <Clock className="w-3.5 h-3.5" />
                            Pending Screening
                          </span>
                        )}
                      </td>
                      <td className="px-4 py-4 text-right space-y-1">
                        <div>
                          <Badge status={unit.status}>{unit.status_display}</Badge>
                        </div>
                        {canMutate && !["ISSUED_PATIENT", "TRANSFERRED", "EXPIRED", "DISCARDED_BIOHAZARD"].includes(unit.status) && (
                          <button
                            type="button"
                            onClick={async () => {
                              const reason = window.prompt(`Discard reason for unit ${unit.unit_barcode}:`);
                              if (!reason || !reason.trim()) return;
                              setError(null);
                              try {
                                await discardUnit(unit.id, reason.trim());
                                setSweepMessage(`Unit ${unit.unit_barcode} discarded and logged.`);
                                await loadInventory();
                              } catch (err) {
                                setError(err.message || "Failed to discard blood unit.");
                              }
                            }}
                            className="text-[10px] font-semibold text-rose-600 hover:underline"
                          >
                            Discard
                          </button>
                        )}
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        </div>
      )}

      <Modal
        isOpen={isModalOpen}
        onClose={() => setIsModalOpen(false)}
        title="Catalog Blood Unit (Enters QUARANTINE)"
      >
        <ErrorAlert message={error} onDismiss={() => setError(null)} />
        <p className="text-xs text-amber-800 bg-amber-50 border border-amber-200 rounded-lg p-2.5 mb-3">
          Clinical safety policy: all newly cataloged units enter inventory in <strong>QUARANTINE</strong> status until a 5-marker TTI panel clears them.
        </p>
        <form onSubmit={handleCreateUnit} className="space-y-4">
          <div className="grid grid-cols-2 gap-3">
            <div>
              <label className="block text-xs font-semibold text-slate-700 uppercase mb-1">Unit Barcode</label>
              <input
                type="text"
                required
                value={formData.unit_barcode}
                onChange={(e) => setFormData({ ...formData, unit_barcode: e.target.value })}
                className="w-full px-3 py-2 text-sm bg-slate-50 border border-slate-200 rounded-lg font-mono"
                placeholder="ISBT-2026-0001"
              />
            </div>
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
          </div>

          <div>
            <label className="block text-xs font-semibold text-slate-700 uppercase mb-1">Blood Bank</label>
            <select
              required
              disabled={!isSystemAdmin && Boolean(user?.blood_bank)}
              value={formData.blood_bank}
              onChange={(e) => setFormData({ ...formData, blood_bank: e.target.value, storage_unit: "", donation_record: "" })}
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

          <div>
            <label className="block text-xs font-semibold text-slate-700 uppercase mb-1">Source Donation Record (DIN)</label>
            <select
              required
              value={formData.donation_record}
              onChange={(e) => setFormData({ ...formData, donation_record: e.target.value })}
              className="w-full px-3 py-2 text-sm bg-slate-50 border border-slate-200 rounded-lg"
            >
              <option value="">-- Select Donation Record --</option>
              {matchingDonations.map((dn) => (
                <option key={dn.id} value={dn.id}>
                  {dn.donation_number} &mdash; {dn.donor_name}
                </option>
              ))}
            </select>
          </div>

          <div className="grid grid-cols-2 gap-3">
            <div>
              <label className="block text-xs font-semibold text-slate-700 uppercase mb-1">Component Type</label>
              <select
                required
                value={formData.component_type}
                onChange={(e) => setFormData({ ...formData, component_type: e.target.value })}
                className="w-full px-3 py-2 text-sm bg-slate-50 border border-slate-200 rounded-lg"
              >
                <option value="">-- Select Component --</option>
                {components.map((c) => (
                  <option key={c.id} value={String(c.id)}>
                    {c.name} ({c.shelf_life_days}d)
                  </option>
                ))}
              </select>
            </div>
            <div>
              <label className="block text-xs font-semibold text-slate-700 uppercase mb-1">Volume (mL)</label>
              <input
                type="number"
                min={50}
                max={600}
                required
                value={formData.volume_ml}
                onChange={(e) => setFormData({ ...formData, volume_ml: e.target.value })}
                className="w-full px-3 py-2 text-sm bg-slate-50 border border-slate-200 rounded-lg"
              />
            </div>
          </div>

          <div className="grid grid-cols-2 gap-3">
            <div>
              <label className="block text-xs font-semibold text-slate-700 uppercase mb-1">Collection Date &amp; Time</label>
              <input
                type="datetime-local"
                required
                value={formData.collection_date}
                onChange={(e) => setFormData({ ...formData, collection_date: e.target.value })}
                className="w-full px-3 py-2 text-sm bg-slate-50 border border-slate-200 rounded-lg"
              />
            </div>
            <div>
              <label className="block text-xs font-semibold text-slate-700 uppercase mb-1">Storage Unit (Optional)</label>
              <select
                value={formData.storage_unit}
                onChange={(e) => setFormData({ ...formData, storage_unit: e.target.value })}
                className="w-full px-3 py-2 text-sm bg-slate-50 border border-slate-200 rounded-lg"
              >
                <option value="">-- Unassigned --</option>
                {matchingStorageUnits.map((su) => (
                  <option key={su.id} value={su.id}>
                    {su.unit_name} ({su.target_temp_min}°C to {su.target_temp_max}°C)
                  </option>
                ))}
              </select>
            </div>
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
              disabled={submitting || !formData.donation_record || !formData.component_type || !formData.blood_bank}
              className="px-4 py-2 text-xs font-bold text-white bg-rose-600 hover:bg-rose-700 rounded-lg transition disabled:opacity-50"
            >
              {submitting ? "Cataloging..." : "Catalog Unit in Quarantine"}
            </button>
          </div>
        </form>
      </Modal>
    </div>
  );
};
