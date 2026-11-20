import React, { useState, useEffect } from "react";
import {
  Users,
  Plus,
  Phone,
  Mail,
  Calendar,
  CheckCircle2,
  XCircle,
  AlertTriangle,
  Heart,
  Droplet
} from "lucide-react";
import { getDonors, createDonor } from "../api/donors";
import { SearchFilterBar } from "../components/common/SearchFilterBar";
import { Modal } from "../components/common/Modal";
import { LoadingSpinner } from "../components/common/LoadingSpinner";
import { EmptyState } from "../components/common/EmptyState";
import { ErrorAlert } from "../components/common/ErrorAlert";
import { Badge } from "../components/common/Badge";
import { BLOOD_GROUPS } from "../utils/constants";
import { formatDate } from "../utils/formatters";

export const DonorManagementPage = () => {
  const [donors, setDonors] = useState([]);
  const [loading, setLoading] = useState(true);
  const [searchQuery, setSearchQuery] = useState("");
  const [bloodGroupFilter, setBloodGroupFilter] = useState("ALL");
  const [eligibilityFilter, setEligibilityFilter] = useState("ALL");
  const [isModalOpen, setIsModalOpen] = useState(false);
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState(null);

  const [formData, setFormData] = useState({
    first_name: "",
    last_name: "",
    national_id: "",
    date_of_birth: "1995-05-15",
    gender: "MALE",
    blood_group: "O_POSITIVE",
    phone_number: "",
    email: "",
    city: "Bengaluru"
  });

  const loadDonors = async () => {
    setLoading(true);
    try {
      const data = await getDonors();
      setDonors(data);
    } catch (err) {
      console.error(err);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    loadDonors();
  }, []);

  const handleCreateDonor = async (e) => {
    e.preventDefault();
    setSubmitting(true);
    setError(null);
    try {
      const newDonor = await createDonor(formData);
      setDonors([newDonor, ...donors]);
      setIsModalOpen(false);
      setFormData({
        first_name: "",
        last_name: "",
        national_id: "",
        date_of_birth: "1995-05-15",
        gender: "MALE",
        blood_group: "O_POSITIVE",
        phone_number: "",
        email: "",
        city: "Bengaluru"
      });
    } catch (err) {
      setError(err.message || "Failed to register donor");
    } finally {
      setSubmitting(false);
    }
  };

  const filteredDonors = donors.filter((d) => {
    const fullName = `${d.first_name} ${d.last_name || ""}`.toLowerCase();
    const matchesSearch =
      fullName.includes(searchQuery.toLowerCase()) ||
      d.national_id?.toLowerCase().includes(searchQuery.toLowerCase()) ||
      d.phone_number?.includes(searchQuery);
    const matchesGroup =
      bloodGroupFilter === "ALL" || d.blood_group === bloodGroupFilter;
    const matchesEligible =
      eligibilityFilter === "ALL"
        ? true
        : eligibilityFilter === "ELIGIBLE"
        ? d.is_eligible
        : !d.is_eligible;

    return matchesSearch && matchesGroup && matchesEligible;
  });

  return (
    <div className="space-y-6">
      {/* Header */}
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-black tracking-tight text-slate-900">
            Voluntary Donor Registry
          </h1>
          <p className="text-sm text-slate-500 mt-1">
            Registered blood donors, phlebotomy eligibility tracking, and statutory 56-day deferral monitoring.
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

      {/* Filter and Search */}
      <SearchFilterBar
        searchQuery={searchQuery}
        onSearchChange={setSearchQuery}
        searchPlaceholder="Search by donor name, ID, or phone number..."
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
              { label: "Deferred / Under 56-Day Rule", value: "DEFERRED" }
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
        <LoadingSpinner message="Querying donor registry and deferral locks..." />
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
                  <th className="px-4 py-3.5">Gender / Age</th>
                  <th className="px-4 py-3.5">Contact Details</th>
                  <th className="px-4 py-3.5">Last Donation</th>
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

                    <td className="px-4 py-4">
                      <div className="font-medium text-slate-800">
                        {donor.phone_number}
                      </div>
                      <div className="text-[11px] text-slate-400 truncate max-w-[160px]">
                        {donor.email}
                      </div>
                    </td>

                    <td className="px-4 py-4 font-medium text-slate-700">
                      {donor.last_donation_date
                        ? formatDate(donor.last_donation_date)
                        : "Never Donated"}
                    </td>

                    <td className="px-4 py-4">
                      {donor.is_eligible ? (
                        <span className="inline-flex items-center gap-1.5 px-2.5 py-1 rounded-full text-xs font-semibold bg-emerald-50 text-emerald-700 border border-emerald-200">
                          <CheckCircle2 className="w-3.5 h-3.5" />
                          Eligible to Donate
                        </span>
                      ) : (
                        <div className="space-y-0.5">
                          <span className="inline-flex items-center gap-1.5 px-2.5 py-1 rounded-full text-xs font-semibold bg-amber-50 text-amber-700 border border-amber-200">
                            <AlertTriangle className="w-3.5 h-3.5" />
                            Deferred (56-Day Rule)
                          </span>
                          {donor.deferral_reason && (
                            <p className="text-[10px] text-amber-800 max-w-[200px]">
                              {donor.deferral_reason}
                            </p>
                          )}
                        </div>
                      )}
                    </td>

                    <td className="px-4 py-4 text-right">
                      <span className="inline-flex items-center gap-1 font-bold text-slate-900 bg-slate-100 px-2.5 py-1 rounded-md">
                        <Heart className="w-3.5 h-3.5 text-rose-500 fill-rose-500" />
                        {donor.total_donations || 0}
                      </span>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      )}

      {/* Modal: Register Donor */}
      <Modal
        isOpen={isModalOpen}
        onClose={() => setIsModalOpen(false)}
        title="Register Voluntary Blood Donor"
      >
        <ErrorAlert message={error} onDismiss={() => setError(null)} />
        <form onSubmit={handleCreateDonor} className="space-y-4">
          <div className="grid grid-cols-2 gap-3">
            <div>
              <label className="block text-xs font-semibold text-slate-700 uppercase mb-1">
                First Name
              </label>
              <input
                type="text"
                required
                value={formData.first_name}
                onChange={(e) =>
                  setFormData({ ...formData, first_name: e.target.value })
                }
                className="w-full px-3 py-2 text-sm bg-slate-50 border border-slate-200 rounded-lg focus:outline-hidden focus:ring-2 focus:ring-rose-500 focus:bg-white"
                placeholder="Deepak"
              />
            </div>
            <div>
              <label className="block text-xs font-semibold text-slate-700 uppercase mb-1">
                Last Name
              </label>
              <input
                type="text"
                required
                value={formData.last_name}
                onChange={(e) =>
                  setFormData({ ...formData, last_name: e.target.value })
                }
                className="w-full px-3 py-2 text-sm bg-slate-50 border border-slate-200 rounded-lg focus:outline-hidden focus:ring-2 focus:ring-rose-500 focus:bg-white"
                placeholder="Kumar"
              />
            </div>
          </div>

          <div className="grid grid-cols-2 gap-3">
            <div>
              <label className="block text-xs font-semibold text-slate-700 uppercase mb-1">
                National ID / Aadhaar
              </label>
              <input
                type="text"
                required
                value={formData.national_id}
                onChange={(e) =>
                  setFormData({ ...formData, national_id: e.target.value })
                }
                className="w-full px-3 py-2 text-sm bg-slate-50 border border-slate-200 rounded-lg focus:outline-hidden focus:ring-2 focus:ring-rose-500 focus:bg-white"
                placeholder="IND-DONOR-882"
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
                Date of Birth
              </label>
              <input
                type="date"
                required
                value={formData.date_of_birth}
                onChange={(e) =>
                  setFormData({ ...formData, date_of_birth: e.target.value })
                }
                className="w-full px-3 py-2 text-sm bg-slate-50 border border-slate-200 rounded-lg focus:outline-hidden focus:ring-2 focus:ring-rose-500 focus:bg-white"
              />
            </div>
            <div>
              <label className="block text-xs font-semibold text-slate-700 uppercase mb-1">
                Gender
              </label>
              <select
                value={formData.gender}
                onChange={(e) =>
                  setFormData({ ...formData, gender: e.target.value })
                }
                className="w-full px-3 py-2 text-sm bg-slate-50 border border-slate-200 rounded-lg text-slate-700 focus:outline-hidden focus:ring-2 focus:ring-rose-500 focus:bg-white"
              >
                <option value="MALE">Male</option>
                <option value="FEMALE">Female</option>
                <option value="OTHER">Other</option>
              </select>
            </div>
          </div>

          <div className="grid grid-cols-2 gap-3">
            <div>
              <label className="block text-xs font-semibold text-slate-700 uppercase mb-1">
                Phone Number
              </label>
              <input
                type="text"
                required
                value={formData.phone_number}
                onChange={(e) =>
                  setFormData({ ...formData, phone_number: e.target.value })
                }
                className="w-full px-3 py-2 text-sm bg-slate-50 border border-slate-200 rounded-lg focus:outline-hidden focus:ring-2 focus:ring-rose-500 focus:bg-white"
                placeholder="+91-9876543210"
              />
            </div>
            <div>
              <label className="block text-xs font-semibold text-slate-700 uppercase mb-1">
                Email
              </label>
              <input
                type="email"
                required
                value={formData.email}
                onChange={(e) =>
                  setFormData({ ...formData, email: e.target.value })
                }
                className="w-full px-3 py-2 text-sm bg-slate-50 border border-slate-200 rounded-lg focus:outline-hidden focus:ring-2 focus:ring-rose-500 focus:bg-white"
                placeholder="deepak@example.com"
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
              {submitting ? "Registering..." : "Complete Registration"}
            </button>
          </div>
        </form>
      </Modal>
    </div>
  );
};
