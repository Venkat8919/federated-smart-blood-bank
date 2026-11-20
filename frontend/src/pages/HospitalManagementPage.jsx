import React, { useState, useEffect } from "react";
import {
  Building2,
  Plus,
  Phone,
  Mail,
  MapPin,
  ShieldCheck,
  Search,
  Thermometer,
  Layers
} from "lucide-react";
import { getHospitals, createHospital } from "../api/hospitals";
import { SearchFilterBar } from "../components/common/SearchFilterBar";
import { Modal } from "../components/common/Modal";
import { LoadingSpinner } from "../components/common/LoadingSpinner";
import { EmptyState } from "../components/common/EmptyState";
import { ErrorAlert } from "../components/common/ErrorAlert";
import { Badge } from "../components/common/Badge";

export const HospitalManagementPage = () => {
  const [hospitals, setHospitals] = useState([]);
  const [loading, setLoading] = useState(true);
  const [searchQuery, setSearchQuery] = useState("");
  const [traumaFilter, setTraumaFilter] = useState("ALL");
  const [isModalOpen, setIsModalOpen] = useState(false);
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState(null);

  const [formData, setFormData] = useState({
    name: "",
    license_number: "",
    trauma_level: "LEVEL_1",
    contact_phone: "",
    contact_email: "",
    address: "",
    city: "Bengaluru",
    latitude: 12.96,
    longitude: 77.58
  });

  const loadHospitals = async () => {
    setLoading(true);
    try {
      const data = await getHospitals();
      setHospitals(data);
    } catch (err) {
      console.error(err);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    loadHospitals();
  }, []);

  const handleCreateHospital = async (e) => {
    e.preventDefault();
    setSubmitting(true);
    setError(null);
    try {
      const newHospital = await createHospital(formData);
      setHospitals([newHospital, ...hospitals]);
      setIsModalOpen(false);
      setFormData({
        name: "",
        license_number: "",
        trauma_level: "LEVEL_1",
        contact_phone: "",
        contact_email: "",
        address: "",
        city: "Bengaluru",
        latitude: 12.96,
        longitude: 77.58
      });
    } catch (err) {
      setError(err.message || "Failed to create hospital record");
    } finally {
      setSubmitting(false);
    }
  };

  const filteredHospitals = hospitals.filter((h) => {
    const matchesSearch =
      h.name.toLowerCase().includes(searchQuery.toLowerCase()) ||
      h.license_number?.toLowerCase().includes(searchQuery.toLowerCase()) ||
      h.city?.toLowerCase().includes(searchQuery.toLowerCase());
    const matchesTrauma =
      traumaFilter === "ALL" || h.trauma_level === traumaFilter;
    return matchesSearch && matchesTrauma;
  });

  return (
    <div className="space-y-6">
      {/* Header */}
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-black tracking-tight text-slate-900">
            Hospital Network Directory
          </h1>
          <p className="text-sm text-slate-500 mt-1">
            Registered trauma hospitals, transfusion centers, and emergency clinical requisition points.
          </p>
        </div>

        <button
          onClick={() => setIsModalOpen(true)}
          className="inline-flex items-center gap-2 px-4 py-2 bg-rose-600 hover:bg-rose-700 text-white text-sm font-semibold rounded-lg shadow-xs transition"
        >
          <Plus className="w-4 h-4" />
          Enroll Hospital Facility
        </button>
      </div>

      {/* Filter and Search */}
      <SearchFilterBar
        searchQuery={searchQuery}
        onSearchChange={setSearchQuery}
        searchPlaceholder="Search by hospital name, license number, or city..."
        filters={[
          {
            value: traumaFilter,
            onChange: setTraumaFilter,
            options: [
              { label: "All Trauma Levels", value: "ALL" },
              { label: "Level 1 Trauma Center", value: "LEVEL_1" },
              { label: "Level 2 Regional Center", value: "LEVEL_2" },
              { label: "Level 3 Community Hospital", value: "LEVEL_3" }
            ]
          }
        ]}
        onReset={() => {
          setSearchQuery("");
          setTraumaFilter("ALL");
        }}
      />

      {loading ? (
        <LoadingSpinner message="Fetching verified hospital registry..." />
      ) : filteredHospitals.length === 0 ? (
        <EmptyState
          title="No hospitals match criteria"
          description="Adjust your search query or add a new trauma hospital facility."
          actionLabel="Enroll Hospital"
          onAction={() => setIsModalOpen(true)}
        />
      ) : (
        <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-6">
          {filteredHospitals.map((hosp) => (
            <div
              key={hosp.id}
              className="bg-white rounded-2xl border border-slate-200 p-5 shadow-xs hover:shadow-md transition flex flex-col justify-between"
            >
              <div>
                <div className="flex items-start justify-between gap-2 mb-3">
                  <div className="p-2.5 rounded-xl bg-rose-50 text-rose-600">
                    <Building2 className="w-6 h-6" />
                  </div>
                  <Badge variant={hosp.trauma_level === "LEVEL_1" ? "danger" : "info"}>
                    {hosp.trauma_level_display || hosp.trauma_level}
                  </Badge>
                </div>

                <h3 className="text-base font-bold text-slate-900 leading-snug">
                  {hosp.name}
                </h3>
                <p className="text-xs text-slate-500 font-mono mt-0.5">
                  Lic: {hosp.license_number}
                </p>

                <div className="mt-4 space-y-2 text-xs text-slate-600">
                  <div className="flex items-center gap-2">
                    <MapPin className="w-4 h-4 text-slate-400 shrink-0" />
                    <span className="truncate">{hosp.address}, {hosp.city}</span>
                  </div>
                  <div className="flex items-center gap-2">
                    <Phone className="w-4 h-4 text-slate-400 shrink-0" />
                    <span>{hosp.contact_phone}</span>
                  </div>
                  <div className="flex items-center gap-2">
                    <Mail className="w-4 h-4 text-slate-400 shrink-0" />
                    <span className="truncate">{hosp.contact_email}</span>
                  </div>
                </div>
              </div>

              <div className="mt-5 pt-4 border-t border-slate-100 flex items-center justify-between text-xs">
                <span className="text-slate-500 flex items-center gap-1 font-medium">
                  <Thermometer className="w-3.5 h-3.5 text-emerald-600" />
                  Cold-Chain Verified
                </span>
                <span className="text-emerald-700 bg-emerald-50 px-2 py-0.5 rounded-md font-semibold border border-emerald-200">
                  Active Partner
                </span>
              </div>
            </div>
          ))}
        </div>
      )}

      {/* Modal: Enroll New Hospital */}
      <Modal
        isOpen={isModalOpen}
        onClose={() => setIsModalOpen(false)}
        title="Enroll New Hospital Facility"
      >
        <ErrorAlert message={error} onDismiss={() => setError(null)} />
        <form onSubmit={handleCreateHospital} className="space-y-4">
          <div>
            <label className="block text-xs font-semibold text-slate-700 uppercase mb-1">
              Facility Legal Name
            </label>
            <input
              type="text"
              required
              value={formData.name}
              onChange={(e) => setFormData({ ...formData, name: e.target.value })}
              className="w-full px-3 py-2 text-sm bg-slate-50 border border-slate-200 rounded-lg focus:outline-hidden focus:ring-2 focus:ring-rose-500 focus:bg-white"
              placeholder="e.g. Apollo Speciality Hospital"
            />
          </div>

          <div className="grid grid-cols-2 gap-3">
            <div>
              <label className="block text-xs font-semibold text-slate-700 uppercase mb-1">
                License / Clinical ID
              </label>
              <input
                type="text"
                required
                value={formData.license_number}
                onChange={(e) =>
                  setFormData({ ...formData, license_number: e.target.value })
                }
                className="w-full px-3 py-2 text-sm bg-slate-50 border border-slate-200 rounded-lg focus:outline-hidden focus:ring-2 focus:ring-rose-500 focus:bg-white"
                placeholder="HOSP-BLR-099"
              />
            </div>
            <div>
              <label className="block text-xs font-semibold text-slate-700 uppercase mb-1">
                Trauma Capability
              </label>
              <select
                value={formData.trauma_level}
                onChange={(e) =>
                  setFormData({ ...formData, trauma_level: e.target.value })
                }
                className="w-full px-3 py-2 text-sm bg-slate-50 border border-slate-200 rounded-lg text-slate-700 focus:outline-hidden focus:ring-2 focus:ring-rose-500 focus:bg-white"
              >
                <option value="LEVEL_1">Level 1 Comprehensive Trauma</option>
                <option value="LEVEL_2">Level 2 Regional Trauma</option>
                <option value="LEVEL_3">Level 3 General Care</option>
              </select>
            </div>
          </div>

          <div className="grid grid-cols-2 gap-3">
            <div>
              <label className="block text-xs font-semibold text-slate-700 uppercase mb-1">
                Emergency 24/7 Phone
              </label>
              <input
                type="text"
                required
                value={formData.contact_phone}
                onChange={(e) =>
                  setFormData({ ...formData, contact_phone: e.target.value })
                }
                className="w-full px-3 py-2 text-sm bg-slate-50 border border-slate-200 rounded-lg focus:outline-hidden focus:ring-2 focus:ring-rose-500 focus:bg-white"
                placeholder="+91-80-22998877"
              />
            </div>
            <div>
              <label className="block text-xs font-semibold text-slate-700 uppercase mb-1">
                Transfusion Email
              </label>
              <input
                type="email"
                required
                value={formData.contact_email}
                onChange={(e) =>
                  setFormData({ ...formData, contact_email: e.target.value })
                }
                className="w-full px-3 py-2 text-sm bg-slate-50 border border-slate-200 rounded-lg focus:outline-hidden focus:ring-2 focus:ring-rose-500 focus:bg-white"
                placeholder="blooddesk@apollo.org"
              />
            </div>
          </div>

          <div>
            <label className="block text-xs font-semibold text-slate-700 uppercase mb-1">
              Physical Address & Landmark
            </label>
            <input
              type="text"
              required
              value={formData.address}
              onChange={(e) => setFormData({ ...formData, address: e.target.value })}
              className="w-full px-3 py-2 text-sm bg-slate-50 border border-slate-200 rounded-lg focus:outline-hidden focus:ring-2 focus:ring-rose-500 focus:bg-white"
              placeholder="Bannerghatta Road, 6th Phase"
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
              {submitting ? "Enrolling..." : "Enroll Facility"}
            </button>
          </div>
        </form>
      </Modal>
    </div>
  );
};
