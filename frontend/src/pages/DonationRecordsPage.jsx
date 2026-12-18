import React, { useState, useEffect, useCallback } from "react";
import { Plus, ShieldCheck, AlertTriangle, Clock } from "lucide-react";
import { useAuth } from "../context/AuthContext";
import { getDonations, createDonation, getDonors, getCamps } from "../api/donors";
import { getBloodBanks } from "../api/hospitals";
import { SearchFilterBar } from "../components/common/SearchFilterBar";
import { Modal } from "../components/common/Modal";
import { LoadingSpinner } from "../components/common/LoadingSpinner";
import { EmptyState } from "../components/common/EmptyState";
import { ErrorAlert } from "../components/common/ErrorAlert";
import { formatDateTime } from "../utils/formatters";

const TTI_BADGE_MAP = {
  CLEARED_SAFE: { label: "TTI Cleared (Safe)", cls: "bg-emerald-50 text-emerald-700 border-emerald-200", icon: ShieldCheck },
  REACTIVE_DISCARDED: { label: "Reactive / Discarded", cls: "bg-rose-50 text-rose-700 border-rose-200", icon: AlertTriangle },
  REACTIVE_OR_UNSAFE: { label: "Unsafe / Pending Review", cls: "bg-rose-50 text-rose-700 border-rose-200", icon: AlertTriangle },
  QUARANTINE_PENDING: { label: "Quarantine (Pending TTI)", cls: "bg-amber-50 text-amber-700 border-amber-200", icon: Clock },
  PENDING_COMPONENT: { label: "Awaiting Component Intake", cls: "bg-slate-100 text-slate-700 border-slate-200", icon: Clock }
};

export const DonationRecordsPage = () => {
  const { user, isSystemAdmin } = useAuth();
  const [donations, setDonations] = useState([]);
  const [donors, setDonors] = useState([]);
  const [bloodBanks, setBloodBanks] = useState([]);
  const [camps, setCamps] = useState([]);
  const [loading, setLoading] = useState(true);
  const [searchQuery, setSearchQuery] = useState("");
  const [isModalOpen, setIsModalOpen] = useState(false);
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState(null);

  const [formData, setFormData] = useState({
    donation_number: "",
    donor: "",
    blood_bank: user?.blood_bank || "",
    camp: "",
    volume_ml: 450,
    donation_type: "VOLUNTARY"
  });

  const loadData = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const [donationsData, donorsData, banksData, campsData] = await Promise.all([
        getDonations(),
        getDonors(),
        getBloodBanks(),
        getCamps()
      ]);
      setDonations(donationsData);
      setDonors(donorsData);
      setBloodBanks(banksData);
      setCamps(campsData);

      const eligibleDonors = donorsData.filter((d) => d.is_eligible);
      setFormData((prev) => ({
        ...prev,
        donor: prev.donor || eligibleDonors[0]?.id || "",
        blood_bank: user?.blood_bank || prev.blood_bank || banksData[0]?.id || ""
      }));
    } catch (err) {
      setError(err.message || "Failed to load donation records.");
    } finally {
      setLoading(false);
    }
  }, [user?.blood_bank]);

  useEffect(() => {
    loadData();
  }, [loadData]);

  const handleCreateDonation = async (e) => {
    e.preventDefault();
    setSubmitting(true);
    setError(null);
    try {
      const payload = {
        donation_number: formData.donation_number.trim(),
        donor: formData.donor,
        blood_bank: formData.blood_bank,
        volume_ml: parseInt(formData.volume_ml, 10),
        donation_type: formData.donation_type
      };
      if (formData.camp) payload.camp = formData.camp;
      await createDonation(payload);
      setIsModalOpen(false);
      setFormData((prev) => ({ ...prev, donation_number: "" }));
      await loadData();
    } catch (err) {
      setError(err.message || "Failed to record phlebotomy session.");
    } finally {
      setSubmitting(false);
    }
  };

  const eligibleDonors = donors.filter((d) => d.is_eligible);

  const filteredDonations = donations.filter((d) => {
    const q = searchQuery.toLowerCase();
    return (
      d.donation_number?.toLowerCase().includes(q) ||
      d.donor_name?.toLowerCase().includes(q) ||
      d.blood_group_display?.toLowerCase().includes(q) ||
      d.blood_bank_name?.toLowerCase().includes(q)
    );
  });

  return (
    <div className="space-y-6">
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-black tracking-tight text-slate-900">
            Phlebotomy & Donation Intake Logs
          </h1>
          <p className="text-sm text-slate-500 mt-1">
            Validated donation records enforcing donor eligibility and displaying real derived-unit TTI status.
          </p>
        </div>

        <button
          onClick={() => setIsModalOpen(true)}
          className="inline-flex items-center gap-2 px-4 py-2 bg-rose-600 hover:bg-rose-700 text-white text-sm font-semibold rounded-lg shadow-xs transition"
        >
          <Plus className="w-4 h-4" />
          Record Phlebotomy Session
        </button>
      </div>

      <ErrorAlert message={error} onDismiss={() => setError(null)} />

      <SearchFilterBar
        searchQuery={searchQuery}
        onSearchChange={setSearchQuery}
        searchPlaceholder="Search by DIN barcode, donor name, blood group, or bank..."
        onReset={() => setSearchQuery("")}
      />

      {loading ? (
        <LoadingSpinner message="Loading donation records..." />
      ) : filteredDonations.length === 0 ? (
        <EmptyState
          title="No phlebotomy records found"
          description="Record a voluntary blood collection or search with another term."
          actionLabel="Record Session"
          onAction={() => setIsModalOpen(true)}
        />
      ) : (
        <div className="bg-white rounded-2xl border border-slate-200 overflow-hidden shadow-xs">
          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs text-slate-600">
              <thead className="bg-slate-50 border-b border-slate-200 text-slate-700 font-semibold uppercase tracking-wider">
                <tr>
                  <th className="px-5 py-3.5">DIN Barcode</th>
                  <th className="px-4 py-3.5">Donor</th>
                  <th className="px-4 py-3.5">Blood Group</th>
                  <th className="px-4 py-3.5">Blood Bank</th>
                  <th className="px-4 py-3.5">Type & Volume</th>
                  <th className="px-4 py-3.5">Collected</th>
                  <th className="px-4 py-3.5 text-right">Derived Unit TTI Status</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {filteredDonations.map((item) => {
                  const badge = TTI_BADGE_MAP[item.tti_status] || TTI_BADGE_MAP.PENDING_COMPONENT;
                  const BadgeIcon = badge.icon;
                  return (
                    <tr key={item.id} className="hover:bg-slate-50/80 transition">
                      <td className="px-5 py-4 font-mono font-bold text-slate-900">
                        {item.donation_number}
                      </td>
                      <td className="px-4 py-4 font-semibold text-slate-800">{item.donor_name}</td>
                      <td className="px-4 py-4">
                        <span className="inline-flex items-center justify-center px-2 py-1 rounded-md bg-rose-100 text-rose-700 font-bold text-xs border border-rose-200">
                          {item.blood_group_display || item.blood_group || "N/A"}
                        </span>
                      </td>
                      <td className="px-4 py-4 text-slate-700">{item.blood_bank_name}</td>
                      <td className="px-4 py-4">
                        <div className="font-semibold text-slate-800">{item.volume_ml} mL</div>
                        <div className="text-[11px] text-slate-400">
                          {item.donation_type_display || item.donation_type}
                        </div>
                      </td>
                      <td className="px-4 py-4 text-slate-700">
                        {formatDateTime(item.collection_date || item.created_at)}
                      </td>
                      <td className="px-4 py-4 text-right">
                        <span className={`inline-flex items-center gap-1.5 px-2.5 py-1 rounded-full text-xs font-semibold border ${badge.cls}`}>
                          <BadgeIcon className="w-3.5 h-3.5" />
                          {badge.label}
                        </span>
                        <div className="text-[10px] text-slate-400 mt-1">
                          {item.derived_units_count ?? 0} derived unit(s)
                        </div>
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
        title="Record Clinical Phlebotomy Session"
      >
        <ErrorAlert message={error} onDismiss={() => setError(null)} />
        <form onSubmit={handleCreateDonation} className="space-y-4">
          <div>
            <label className="block text-xs font-semibold text-slate-700 uppercase mb-1">
              Donation Identification Number (DIN)
            </label>
            <input
              type="text"
              required
              value={formData.donation_number}
              onChange={(e) => setFormData({ ...formData, donation_number: e.target.value })}
              className="w-full px-3 py-2 text-sm bg-slate-50 border border-slate-200 rounded-lg font-mono"
              placeholder="DIN-2026-0001"
            />
          </div>

          <div>
            <label className="block text-xs font-semibold text-slate-700 uppercase mb-1">
              Select Eligible Donor
            </label>
            <select
              required
              value={formData.donor}
              onChange={(e) => setFormData({ ...formData, donor: e.target.value })}
              className="w-full px-3 py-2 text-sm bg-slate-50 border border-slate-200 rounded-lg"
            >
              <option value="">-- Select Eligible Donor --</option>
              {eligibleDonors.map((d) => (
                <option key={d.id} value={d.id}>
                  {d.first_name} {d.last_name} ({d.blood_group_display || d.blood_group}) - {d.national_id}
                </option>
              ))}
            </select>
            {eligibleDonors.length === 0 && (
              <p className="text-xs text-rose-600 mt-1">
                No eligible donors found. Register an eligible donor or wait for deferral periods to clear.
              </p>
            )}
          </div>

          <div>
            <label className="block text-xs font-semibold text-slate-700 uppercase mb-1">
              Collecting Blood Bank
            </label>
            <select
              required
              disabled={!isSystemAdmin && Boolean(user?.blood_bank)}
              value={formData.blood_bank}
              onChange={(e) => setFormData({ ...formData, blood_bank: e.target.value })}
              className="w-full px-3 py-2 text-sm bg-slate-50 border border-slate-200 rounded-lg disabled:opacity-70"
            >
              <option value="">-- Select Blood Bank --</option>
              {bloodBanks.map((b) => (
                <option key={b.id} value={b.id}>
                  {b.name} ({b.city})
                </option>
              ))}
            </select>
          </div>

          <div className="grid grid-cols-2 gap-3">
            <div>
              <label className="block text-xs font-semibold text-slate-700 uppercase mb-1">
                Donation Type
              </label>
              <select
                value={formData.donation_type}
                onChange={(e) => setFormData({ ...formData, donation_type: e.target.value })}
                className="w-full px-3 py-2 text-sm bg-slate-50 border border-slate-200 rounded-lg"
              >
                <option value="VOLUNTARY">Voluntary</option>
                <option value="REPLACEMENT">Replacement</option>
                <option value="AUTOLOGOUS">Autologous</option>
              </select>
            </div>
            <div>
              <label className="block text-xs font-semibold text-slate-700 uppercase mb-1">
                Collection Volume (mL)
              </label>
              <select
                value={formData.volume_ml}
                onChange={(e) => setFormData({ ...formData, volume_ml: Number(e.target.value) })}
                className="w-full px-3 py-2 text-sm bg-slate-50 border border-slate-200 rounded-lg"
              >
                <option value={450}>450 mL</option>
                <option value={350}>350 mL</option>
              </select>
            </div>
          </div>

          <div>
            <label className="block text-xs font-semibold text-slate-700 uppercase mb-1">
              Donation Camp (Optional)
            </label>
            <select
              value={formData.camp}
              onChange={(e) => setFormData({ ...formData, camp: e.target.value })}
              className="w-full px-3 py-2 text-sm bg-slate-50 border border-slate-200 rounded-lg"
            >
              <option value="">Walk-in / Center Collection</option>
              {camps.map((c) => (
                <option key={c.id} value={c.id}>
                  {c.camp_name} ({c.start_date})
                </option>
              ))}
            </select>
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
              disabled={submitting || !formData.donor || !formData.blood_bank}
              className="px-4 py-2 text-xs font-bold text-white bg-rose-600 hover:bg-rose-700 rounded-lg transition disabled:opacity-50"
            >
              {submitting ? "Recording..." : "Record Donation"}
            </button>
          </div>
        </form>
      </Modal>
    </div>
  );
};
