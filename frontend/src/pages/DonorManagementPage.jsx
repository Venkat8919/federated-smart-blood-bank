import React, { useState, useEffect, useCallback } from "react";
import { Plus, CheckCircle2, AlertTriangle, Heart, ShieldOff } from "lucide-react";
import { getDonors, createDonor, assignDonorBank } from "../api/donors";
import { useAuth } from "../context/AuthContext";
import { SearchFilterBar } from "../components/common/SearchFilterBar";
import { Modal } from "../components/common/Modal";
import { LoadingSpinner } from "../components/common/LoadingSpinner";
import { EmptyState } from "../components/common/EmptyState";
import { ErrorAlert } from "../components/common/ErrorAlert";
import { BLOOD_GROUPS } from "../utils/constants";
import { formatDate } from "../utils/formatters";

const initialDonorForm = {
  first_name: "",
  last_name: "",
  national_id: "",
  date_of_birth: "1995-05-15",
  gender: "MALE",
  blood_group: "O_POSITIVE"
};

export const DonorManagementPage = () => {
  const { user, isSystemAdmin, isBankAdmin } = useAuth();
  const canAssignBank = (isSystemAdmin || isBankAdmin) && Boolean(user?.blood_bank);
  const [donors, setDonors] = useState([]);
  const [loading, setLoading] = useState(true);
  const [searchQuery, setSearchQuery] = useState("");
  const [bloodGroupFilter, setBloodGroupFilter] = useState("ALL");
  const [eligibilityFilter, setEligibilityFilter] = useState("ALL");
  const [isModalOpen, setIsModalOpen] = useState(false);
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState(null);
  const [formData, setFormData] = useState(initialDonorForm);

  const loadDonors = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const data = await getDonors();
      setDonors(data);
    } catch (err) {
      setError(err.message || "Failed to load donor registry.");
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    loadDonors();
  }, [loadDonors]);

  const handleAssignMyBank = async (donorId) => {
    setError(null);
    try {
      const updated = await assignDonorBank(donorId, user.blood_bank);
      setDonors((prev) => prev.map((d) => (d.id === donorId ? updated : d)));
    } catch (err) {
      setError(err.message || "Failed to assign donor to blood bank.");
    }
  };

  const handleCreateDonor = async (e) => {
    e.preventDefault();
    setSubmitting(true);
    setError(null);
    try {
      const newDonor = await createDonor(formData);
      setDonors((prev) => [newDonor, ...prev]);
      setIsModalOpen(false);
      setFormData(initialDonorForm);
    } catch (err) {
      setError(err.message || "Failed to register donor.");
    } finally {
      setSubmitting(false);
    }
  };

  const filteredDonors = donors.filter((d) => {
    const fullName = `${d.first_name || ""} ${d.last_name || ""}`.toLowerCase();
    const q = searchQuery.toLowerCase();
    const matchesSearch =
      fullName.includes(q) || d.national_id?.toLowerCase().includes(q);
    const matchesGroup =
      bloodGroupFilter === "ALL" || d.blood_group === bloodGroupFilter;
    const matchesEligible =
      eligibilityFilter === "ALL"
        ? true
        : eligibilityFilter === "ELIGIBLE"
        ? Boolean(d.is_eligible)
        : !d.is_eligible;
    return matchesSearch && matchesGroup && matchesEligible;
  });

  return (
    <div className="space-y-6">
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-black tracking-tight text-slate-900">
            Voluntary Donor Registry
          </h1>
          <p className="text-sm text-slate-500 mt-1">
            Registered blood donors, server-verified eligibility (56-day rule & permanent deferrals), and lifetime donations.
          </p>
        </div>

        <button
          onClick={() => setIsModalOpen(true)}
          className="inline-flex items-center gap-2 px-4 py-2 bg-rose-600 hover:bg-rose-700 text-white text-sm font-semibold rounded-lg shadow-xs transition"
        >
          <Plus className="w-4 h-4" />
          Register Voluntary Donor
        </button>
      </div>

      <ErrorAlert message={error} onDismiss={() => setError(null)} />

      <SearchFilterBar
        searchQuery={searchQuery}
        onSearchChange={setSearchQuery}
        searchPlaceholder="Search by donor name or national ID..."
        filters={[
          {
            value: bloodGroupFilter,
            onChange: setBloodGroupFilter,
            options: [
              { label: "All Blood Groups", value: "ALL" },
              ...Object.entries(BLOOD_GROUPS).map(([k, v]) => ({
                label: v.display,
                value: k
              }))
            ]
          },
          {
            value: eligibilityFilter,
            onChange: setEligibilityFilter,
            options: [
              { label: "All Eligibility Statuses", value: "ALL" },
              { label: "Eligible for Phlebotomy", value: "ELIGIBLE" },
              { label: "Deferred / Cooldown", value: "DEFERRED" }
            ]
          }
        ]}
        onReset={() => {
          setSearchQuery("");
          setBloodGroupFilter("ALL");
          setEligibilityFilter("ALL");
        }}
      />

      {loading ? (
        <LoadingSpinner message="Querying donor registry..." />
      ) : filteredDonors.length === 0 ? (
        <EmptyState
          title="No donors found"
          description="Try modifying search keywords or register a voluntary donor."
          actionLabel="Register Donor"
          onAction={() => setIsModalOpen(true)}
        />
      ) : (
        <div className="bg-white rounded-2xl border border-slate-200 overflow-hidden shadow-xs">
          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs text-slate-600">
              <thead className="bg-slate-50 border-b border-slate-200 text-slate-700 font-semibold uppercase tracking-wider">
                <tr>
                  <th className="px-5 py-3.5">Donor Name & National ID</th>
                  <th className="px-4 py-3.5">Blood Group</th>
                  <th className="px-4 py-3.5">Gender / DOB</th>
                  <th className="px-4 py-3.5">Last Donation</th>
                  <th className="px-4 py-3.5">Registered Bank</th>
                  <th className="px-4 py-3.5">Eligibility Status</th>
                  <th className="px-4 py-3.5 text-right">Lifetime Total</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {filteredDonors.map((donor) => (
                  <tr key={donor.id} className="hover:bg-slate-50/80 transition">
                    <td className="px-5 py-4">
                      <div className="font-bold text-sm text-slate-900">
                        {donor.first_name} {donor.last_name}
                      </div>
                      <div className="text-slate-400 font-mono text-[11px] mt-0.5">
                        {donor.national_id}
                      </div>
                    </td>

                    <td className="px-4 py-4">
                      <span className="inline-flex items-center justify-center w-9 h-9 rounded-xl bg-rose-100 text-rose-700 font-black text-sm border border-rose-200">
                        {donor.blood_group_display || donor.blood_group}
                      </span>
                    </td>

                    <td className="px-4 py-4">
                      <div className="font-medium text-slate-800 capitalize">
                        {donor.gender?.toLowerCase()}
                      </div>
                      <div className="text-[11px] text-slate-400">
                        DOB: {formatDate(donor.date_of_birth)}
                      </div>
                    </td>

                    <td className="px-4 py-4 font-medium text-slate-700">
                      {donor.last_donation_date
                        ? formatDate(donor.last_donation_date)
                        : "Never Donated"}
                    </td>

                    <td className="px-4 py-4">
                      {donor.registered_bank_name ? (
                        <span className="text-slate-700 font-medium">{donor.registered_bank_name}</span>
                      ) : (
                        <div className="flex flex-col gap-1 items-start">
                          <span className="text-[11px] font-semibold text-amber-700 bg-amber-50 border border-amber-200 px-2 py-0.5 rounded">
                            Unassigned
                          </span>
                          {canAssignBank && (
                            <button
                              type="button"
                              onClick={() => handleAssignMyBank(donor.id)}
                              className="text-[10px] font-semibold text-rose-600 hover:underline"
                            >
                              Assign to My Bank
                            </button>
                          )}
                        </div>
                      )}
                    </td>

                    <td className="px-4 py-4">
                      {donor.is_permanently_deferred ? (
                        <div className="space-y-0.5">
                          <span className="inline-flex items-center gap-1.5 px-2.5 py-1 rounded-full text-xs font-semibold bg-rose-50 text-rose-700 border border-rose-200">
                            <ShieldOff className="w-3.5 h-3.5" />
                            Permanently Deferred
                          </span>
                          {(donor.deferral_reason || donor.eligibility_reason) && (
                            <p className="text-[10px] text-rose-800 max-w-[240px]">
                              {donor.deferral_reason || donor.eligibility_reason}
                            </p>
                          )}
                        </div>
                      ) : donor.is_eligible ? (
                        <span className="inline-flex items-center gap-1.5 px-2.5 py-1 rounded-full text-xs font-semibold bg-emerald-50 text-emerald-700 border border-emerald-200">
                          <CheckCircle2 className="w-3.5 h-3.5" />
                          Eligible to Donate
                        </span>
                      ) : (
                        <div className="space-y-0.5">
                          <span className="inline-flex items-center gap-1.5 px-2.5 py-1 rounded-full text-xs font-semibold bg-amber-50 text-amber-700 border border-amber-200">
                            <AlertTriangle className="w-3.5 h-3.5" />
                            Waiting Period Active
                          </span>
                          {donor.eligibility_reason && (
                            <p className="text-[10px] text-amber-800 max-w-[240px]">
                              {donor.eligibility_reason}
                            </p>
                          )}
                        </div>
                      )}
                    </td>

                    <td className="px-4 py-4 text-right">
                      <span className="inline-flex items-center gap-1 font-bold text-slate-900 bg-slate-100 px-2.5 py-1 rounded-md">
                        <Heart className="w-3.5 h-3.5 text-rose-500 fill-rose-500" />
                        {donor.total_donations ?? 0}
                      </span>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      )}

      <Modal
        isOpen={isModalOpen}
        onClose={() => setIsModalOpen(false)}
        title="Register Voluntary Blood Donor"
      >
        <ErrorAlert message={error} onDismiss={() => setError(null)} />
        <form onSubmit={handleCreateDonor} className="space-y-4">
          <div className="grid grid-cols-2 gap-3">
            <div>
              <label className="block text-xs font-semibold text-slate-700 uppercase mb-1">First Name</label>
              <input
                type="text"
                required
                value={formData.first_name}
                onChange={(e) => setFormData({ ...formData, first_name: e.target.value })}
                className="w-full px-3 py-2 text-sm bg-slate-50 border border-slate-200 rounded-lg"
              />
            </div>
            <div>
              <label className="block text-xs font-semibold text-slate-700 uppercase mb-1">Last Name</label>
              <input
                type="text"
                required
                value={formData.last_name}
                onChange={(e) => setFormData({ ...formData, last_name: e.target.value })}
                className="w-full px-3 py-2 text-sm bg-slate-50 border border-slate-200 rounded-lg"
              />
            </div>
          </div>

          <div className="grid grid-cols-2 gap-3">
            <div>
              <label className="block text-xs font-semibold text-slate-700 uppercase mb-1">National ID</label>
              <input
                type="text"
                required
                value={formData.national_id}
                onChange={(e) => setFormData({ ...formData, national_id: e.target.value })}
                className="w-full px-3 py-2 text-sm bg-slate-50 border border-slate-200 rounded-lg"
                placeholder="NID-2026-001"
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

          <div className="grid grid-cols-2 gap-3">
            <div>
              <label className="block text-xs font-semibold text-slate-700 uppercase mb-1">Date of Birth</label>
              <input
                type="date"
                required
                value={formData.date_of_birth}
                onChange={(e) => setFormData({ ...formData, date_of_birth: e.target.value })}
                className="w-full px-3 py-2 text-sm bg-slate-50 border border-slate-200 rounded-lg"
              />
            </div>
            <div>
              <label className="block text-xs font-semibold text-slate-700 uppercase mb-1">Gender</label>
              <select
                value={formData.gender}
                onChange={(e) => setFormData({ ...formData, gender: e.target.value })}
                className="w-full px-3 py-2 text-sm bg-slate-50 border border-slate-200 rounded-lg"
              >
                <option value="MALE">Male</option>
                <option value="FEMALE">Female</option>
                <option value="OTHER">Other</option>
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
              disabled={submitting}
              className="px-4 py-2 text-xs font-bold text-white bg-rose-600 hover:bg-rose-700 rounded-lg transition disabled:opacity-50"
            >
              {submitting ? "Registering..." : "Complete Registration"}
            </button>
          </div>
        </form>
      </Modal>
    </div>
  );
};
