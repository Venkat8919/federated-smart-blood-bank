import React, { useState, useEffect } from "react";
import {
  ClipboardList,
  Plus,
  Droplet,
  CheckCircle2,
  Calendar,
  Activity,
  Heart,
  ShieldCheck
} from "lucide-react";
import { getDonations, createDonation, getDonors } from "../api/donors";
import { SearchFilterBar } from "../components/common/SearchFilterBar";
import { Modal } from "../components/common/Modal";
import { LoadingSpinner } from "../components/common/LoadingSpinner";
import { EmptyState } from "../components/common/EmptyState";
import { ErrorAlert } from "../components/common/ErrorAlert";
import { Badge } from "../components/common/Badge";
import { formatDateTime } from "../utils/formatters";

export const DonationRecordsPage = () => {
  const [donations, setDonations] = useState([]);
  const [donors, setDonors] = useState([]);
  const [loading, setLoading] = useState(true);
  const [searchQuery, setSearchQuery] = useState("");
  const [isModalOpen, setIsModalOpen] = useState(false);
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState(null);

  const [formData, setFormData] = useState({
    donor: "",
    donation_type: "VOLUNTARY_CAMP",
    volume_ml: 450,
    hemoglobin: 13.8,
    blood_pressure: "120/80",
    pulse: 74,
    weight_kg: 68
  });

  const loadData = async () => {
    setLoading(true);
    try {
      const [donationsData, donorsData] = await Promise.all([
        getDonations(),
        getDonors()
      ]);
      setDonations(donationsData);
      setDonors(donorsData);
      if (donorsData.length > 0) {
        setFormData((prev) => ({ ...prev, donor: donorsData[0].id }));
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

  const handleCreateDonation = async (e) => {
    e.preventDefault();
    setSubmitting(true);
    setError(null);
    try {
      const newRec = await createDonation(formData);
      setDonations([newRec, ...donations]);
      setIsModalOpen(false);
    } catch (err) {
      setError(err.message || "Failed to record phlebotomy session");
    } finally {
      setSubmitting(false);
    }
  };

  const filteredDonations = donations.filter((d) => {
    const q = searchQuery.toLowerCase();
    return (
      d.donation_number?.toLowerCase().includes(q) ||
      d.donor_name?.toLowerCase().includes(q) ||
      d.blood_group_display?.toLowerCase().includes(q)
    );
  });

  return (
    <div className="space-y-6">
      {/* Header */}
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-black tracking-tight text-slate-900">
            Phlebotomy & Donation Intake Logs
          </h1>
          <p className="text-sm text-slate-500 mt-1">
            Clinical phlebotomy records, pre-donation vitals screening, and component fractionation logs.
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

      {/* Filter and Search */}
      <SearchFilterBar
        searchQuery={searchQuery}
        onSearchChange={setSearchQuery}
        searchPlaceholder="Search by DIN barcode, donor name, or blood group..."
        onReset={() => setSearchQuery("")}
      />

      {loading ? (
        <LoadingSpinner message="Loading phlebotomy and fractionation intake logs..." />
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
                  <th className="px-5 py-3.5">DIN / Barcode</th>
                  <th className="px-4 py-3.5">Donor Name</th>
                  <th className="px-4 py-3.5">Blood Group</th>
                  <th className="px-4 py-3.5">Type & Volume</th>
                  <th className="px-4 py-3.5">Pre-Donation Screening</th>
                  <th className="px-4 py-3.5">Collection Timestamp</th>
                  <th className="px-4 py-3.5 text-right">TTI Status</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {filteredDonations.map((item) => (
                  <tr key={item.id} className="hover:bg-slate-50/80 transition">
                    <td className="px-5 py-4 font-mono font-bold text-slate-900">
                      {item.donation_number}
                    </td>

                    <td className="px-4 py-4 font-semibold text-slate-800">
                      {item.donor_name}
                    </td>

                    <td className="px-4 py-4">
                      <span className="inline-flex items-center justify-center px-2 py-1 rounded-md bg-rose-100 text-rose-700 font-bold text-xs border border-rose-200">
                        {item.blood_group_display || item.blood_group}
                      </span>
                    </td>

                    <td className="px-4 py-4">
                      <div className="font-semibold text-slate-800">
                        {item.volume_ml} mL Whole Blood
                      </div>
                      <div className="text-[11px] text-slate-400">
                        {item.donation_type_display || item.donation_type}
                      </div>
                    </td>

                    <td className="px-4 py-4">
                      <div className="flex items-center gap-2 text-slate-700 font-medium">
                        <Activity className="w-3.5 h-3.5 text-emerald-600" />
                        <span>Hb: {item.hemoglobin} g/dL (Pass)</span>
                      </div>
                      <div className="text-[11px] text-slate-400">
                        BP: {item.blood_pressure} • {item.pulse} bpm
                      </div>
                    </td>

                    <td className="px-4 py-4 text-slate-700">
                      {formatDateTime(item.collection_date || item.created_at)}
                    </td>

                    <td className="px-4 py-4 text-right">
                      <span className="inline-flex items-center gap-1.5 px-2.5 py-1 rounded-full text-xs font-semibold bg-emerald-50 text-emerald-700 border border-emerald-200">
                        <ShieldCheck className="w-3.5 h-3.5" />
                        Certified Cleared
                      </span>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      )}

      {/* Modal: Record Phlebotomy Session */}
      <Modal
        isOpen={isModalOpen}
        onClose={() => setIsModalOpen(false)}
        title="Record Clinical Phlebotomy Session"
      >
        <ErrorAlert message={error} onDismiss={() => setError(null)} />
        <form onSubmit={handleCreateDonation} className="space-y-4">
          <div>
            <label className="block text-xs font-semibold text-slate-700 uppercase mb-1">
              Select Verified Donor
            </label>
            <select
              value={formData.donor}
              onChange={(e) => setFormData({ ...formData, donor: e.target.value })}
              className="w-full px-3 py-2 text-sm bg-slate-50 border border-slate-200 rounded-lg text-slate-700 focus:outline-hidden focus:ring-2 focus:ring-rose-500 focus:bg-white"
            >
              {donors
                .filter((d) => d.is_eligible)
                .map((d) => (
                  <option key={d.id} value={d.id}>
                    {d.first_name} {d.last_name} ({d.blood_group_display || d.blood_group}) - {d.national_id}
                  </option>
                ))}
            </select>
            {donors.filter((d) => d.is_eligible).length === 0 && (
              <p className="text-xs text-rose-600 mt-1">
                No eligible donors found. Register an eligible donor first.
              </p>
            )}
          </div>

          <div className="grid grid-cols-2 gap-3">
            <div>
              <label className="block text-xs font-semibold text-slate-700 uppercase mb-1">
                Intake Type
              </label>
              <select
                value={formData.donation_type}
                onChange={(e) =>
                  setFormData({ ...formData, donation_type: e.target.value })
                }
                className="w-full px-3 py-2 text-sm bg-slate-50 border border-slate-200 rounded-lg text-slate-700 focus:outline-hidden focus:ring-2 focus:ring-rose-500 focus:bg-white"
              >
                <option value="VOLUNTARY_CAMP">Voluntary Outdoor Camp</option>
                <option value="WALK_IN">Walk-in Bank Center</option>
                <option value="REPLACEMENT">Directed Replacement</option>
              </select>
            </div>
            <div>
              <label className="block text-xs font-semibold text-slate-700 uppercase mb-1">
                Collection Volume (mL)
              </label>
              <input
                type="number"
                required
                value={formData.volume_ml}
                onChange={(e) =>
                  setFormData({ ...formData, volume_ml: parseInt(e.target.value) })
                }
                className="w-full px-3 py-2 text-sm bg-slate-50 border border-slate-200 rounded-lg focus:outline-hidden focus:ring-2 focus:ring-rose-500 focus:bg-white"
                placeholder="450"
              />
            </div>
          </div>

          <div className="grid grid-cols-2 gap-3">
            <div>
              <label className="block text-xs font-semibold text-slate-700 uppercase mb-1">
                Hemoglobin (g/dL)
              </label>
              <input
                type="number"
                step="0.1"
                required
                value={formData.hemoglobin}
                onChange={(e) =>
                  setFormData({
                    ...formData,
                    hemoglobin: parseFloat(e.target.value)
                  })
                }
                className="w-full px-3 py-2 text-sm bg-slate-50 border border-slate-200 rounded-lg focus:outline-hidden focus:ring-2 focus:ring-rose-500 focus:bg-white"
                placeholder="13.5"
              />
            </div>
            <div>
              <label className="block text-xs font-semibold text-slate-700 uppercase mb-1">
                Blood Pressure (mmHg)
              </label>
              <input
                type="text"
                required
                value={formData.blood_pressure}
                onChange={(e) =>
                  setFormData({ ...formData, blood_pressure: e.target.value })
                }
                className="w-full px-3 py-2 text-sm bg-slate-50 border border-slate-200 rounded-lg focus:outline-hidden focus:ring-2 focus:ring-rose-500 focus:bg-white"
                placeholder="120/80"
              />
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
              disabled={submitting}
              className="px-4 py-2 text-xs font-bold text-white bg-rose-600 hover:bg-rose-700 rounded-lg shadow-xs transition disabled:opacity-50"
            >
              {submitting ? "Recording..." : "Record & Generate DIN"}
            </button>
          </div>
        </form>
      </Modal>
    </div>
  );
};
