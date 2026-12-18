import React, { useState, useEffect, useCallback } from "react";
import { Building2, Plus, Phone, MapPin } from "lucide-react";
import { useAuth } from "../context/AuthContext";
import { getHospitals, createHospital } from "../api/hospitals";
import { SearchFilterBar } from "../components/common/SearchFilterBar";
import { Modal } from "../components/common/Modal";
import { LoadingSpinner } from "../components/common/LoadingSpinner";
import { EmptyState } from "../components/common/EmptyState";
import { ErrorAlert } from "../components/common/ErrorAlert";
import { Badge } from "../components/common/Badge";

const initialHospitalForm = {
  name: "",
  license_number: "",
  trauma_level: 1,
  contact_phone: "",
  address_line: "",
  latitude: "12.960000",
  longitude: "77.580000"
};

export const HospitalManagementPage = () => {
  const { isSystemAdmin } = useAuth();
  const [hospitals, setHospitals] = useState([]);
  const [loading, setLoading] = useState(true);
  const [searchQuery, setSearchQuery] = useState("");
  const [traumaFilter, setTraumaFilter] = useState("ALL");
  const [isModalOpen, setIsModalOpen] = useState(false);
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState(null);
  const [formData, setFormData] = useState(initialHospitalForm);

  const loadHospitals = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const data = await getHospitals();
      setHospitals(data);
    } catch (err) {
      setError(err.message || "Failed to load hospitals.");
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    loadHospitals();
  }, [loadHospitals]);

  const handleCreateHospital = async (e) => {
    e.preventDefault();
    setSubmitting(true);
    setError(null);
    try {
      const payload = {
        ...formData,
        trauma_level: parseInt(formData.trauma_level, 10),
        latitude: Number(parseFloat(formData.latitude).toFixed(6)),
        longitude: Number(parseFloat(formData.longitude).toFixed(6))
      };
      const newHospital = await createHospital(payload);
      setHospitals((prev) => [newHospital, ...prev]);
      setIsModalOpen(false);
      setFormData(initialHospitalForm);
    } catch (err) {
      setError(err.message || "Failed to create hospital record.");
    } finally {
      setSubmitting(false);
    }
  };

  const filteredHospitals = hospitals.filter((h) => {
    const q = searchQuery.toLowerCase();
    const matchesSearch =
      h.name?.toLowerCase().includes(q) ||
      h.license_number?.toLowerCase().includes(q) ||
      h.address_line?.toLowerCase().includes(q);
    const matchesTrauma =
      traumaFilter === "ALL" || String(h.trauma_level) === traumaFilter;
    return matchesSearch && matchesTrauma;
  });

  return (
    <div className="space-y-6">
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-black tracking-tight text-slate-900">
            Hospital Network Directory
          </h1>
          <p className="text-sm text-slate-500 mt-1">
            Registered trauma hospitals and clinical requisition points backed by PostgreSQL.
          </p>
        </div>

        {isSystemAdmin && (
          <button
            onClick={() => setIsModalOpen(true)}
            className="inline-flex items-center gap-2 px-4 py-2 bg-rose-600 hover:bg-rose-700 text-white text-sm font-semibold rounded-lg shadow-xs transition"
          >
            <Plus className="w-4 h-4" />
            Enroll Hospital Facility
          </button>
        )}
      </div>

      <ErrorAlert message={error} onDismiss={() => setError(null)} />

      <SearchFilterBar
        searchQuery={searchQuery}
        onSearchChange={setSearchQuery}
        searchPlaceholder="Search by hospital name, license number, or address..."
        filters={[
          {
            value: traumaFilter,
            onChange: setTraumaFilter,
            options: [
              { label: "All Trauma Levels", value: "ALL" },
              { label: "Level 1 Comprehensive", value: "1" },
              { label: "Level 2 Regional", value: "2" },
              { label: "Level 3 Community", value: "3" },
              { label: "Level 4 Basic", value: "4" }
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
          description="Adjust your search query or enroll a new trauma hospital facility."
          actionLabel={isSystemAdmin ? "Enroll Hospital" : undefined}
          onAction={isSystemAdmin ? () => setIsModalOpen(true) : undefined}
        />
      ) : (
        <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-6">
          {filteredHospitals.map((hosp) => {
            const lat = Number(hosp.latitude);
            const lon = Number(hosp.longitude);
            return (
              <div
                key={hosp.id}
                className="bg-white rounded-2xl border border-slate-200 p-5 shadow-xs hover:shadow-md transition flex flex-col justify-between"
              >
                <div>
                  <div className="flex items-start justify-between gap-2 mb-3">
                    <div className="p-2.5 rounded-xl bg-rose-50 text-rose-600">
                      <Building2 className="w-6 h-6" />
                    </div>
                    <Badge variant={Number(hosp.trauma_level) === 1 ? "danger" : "info"}>
                      {hosp.trauma_level_display || `Level ${hosp.trauma_level}`}
                    </Badge>
                  </div>

                  <h3 className="text-base font-bold text-slate-900 leading-snug">{hosp.name}</h3>
                  <p className="text-xs text-slate-500 font-mono mt-0.5">
                    License: {hosp.license_number}
                  </p>

                  <div className="mt-4 space-y-2 text-xs text-slate-600">
                    <div className="flex items-center gap-2">
                      <MapPin className="w-4 h-4 text-slate-400 shrink-0" />
                      <span className="truncate">{hosp.address_line || "Address not recorded"}</span>
                    </div>
                    <div className="flex items-center gap-2">
                      <Phone className="w-4 h-4 text-slate-400 shrink-0" />
                      <span>{hosp.contact_phone}</span>
                    </div>
                  </div>
                </div>

                <div className="mt-5 pt-4 border-t border-slate-100 flex items-center justify-between text-xs">
                  <span className="text-slate-500 font-mono">
                    {Number.isFinite(lat) ? lat.toFixed(4) : "N/A"},{" "}
                    {Number.isFinite(lon) ? lon.toFixed(4) : "N/A"}
                  </span>
                  <Badge variant={hosp.is_active ? "success" : "default"}>
                    {hosp.is_active ? "Active" : "Inactive"}
                  </Badge>
                </div>
              </div>
            );
          })}
        </div>
      )}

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
              className="w-full px-3 py-2 text-sm bg-slate-50 border border-slate-200 rounded-lg"
            />
          </div>

          <div className="grid grid-cols-2 gap-3">
            <div>
              <label className="block text-xs font-semibold text-slate-700 uppercase mb-1">
                License / Accreditation ID
              </label>
              <input
                type="text"
                required
                value={formData.license_number}
                onChange={(e) => setFormData({ ...formData, license_number: e.target.value })}
                className="w-full px-3 py-2 text-sm bg-slate-50 border border-slate-200 rounded-lg"
              />
            </div>
            <div>
              <label className="block text-xs font-semibold text-slate-700 uppercase mb-1">
                Trauma Level (1–4)
              </label>
              <select
                value={formData.trauma_level}
                onChange={(e) => setFormData({ ...formData, trauma_level: Number(e.target.value) })}
                className="w-full px-3 py-2 text-sm bg-slate-50 border border-slate-200 rounded-lg"
              >
                <option value={1}>Level 1 Comprehensive Trauma</option>
                <option value={2}>Level 2 Regional Trauma</option>
                <option value={3}>Level 3 Community Hospital</option>
                <option value={4}>Level 4 Basic Stabilization</option>
              </select>
            </div>
          </div>

          <div>
            <label className="block text-xs font-semibold text-slate-700 uppercase mb-1">
              Emergency 24/7 Phone
            </label>
            <input
              type="text"
              required
              value={formData.contact_phone}
              onChange={(e) => setFormData({ ...formData, contact_phone: e.target.value })}
              className="w-full px-3 py-2 text-sm bg-slate-50 border border-slate-200 rounded-lg"
            />
          </div>

          <div>
            <label className="block text-xs font-semibold text-slate-700 uppercase mb-1">
              Address Line
            </label>
            <input
              type="text"
              required
              value={formData.address_line}
              onChange={(e) => setFormData({ ...formData, address_line: e.target.value })}
              className="w-full px-3 py-2 text-sm bg-slate-50 border border-slate-200 rounded-lg"
            />
          </div>

          <div className="grid grid-cols-2 gap-3">
            <div>
              <label className="block text-xs font-semibold text-slate-700 uppercase mb-1">Latitude</label>
              <input
                type="number"
                step="0.000001"
                required
                value={formData.latitude}
                onChange={(e) => setFormData({ ...formData, latitude: e.target.value })}
                className="w-full px-3 py-2 text-sm bg-slate-50 border border-slate-200 rounded-lg"
              />
            </div>
            <div>
              <label className="block text-xs font-semibold text-slate-700 uppercase mb-1">Longitude</label>
              <input
                type="number"
                step="0.000001"
                required
                value={formData.longitude}
                onChange={(e) => setFormData({ ...formData, longitude: e.target.value })}
                className="w-full px-3 py-2 text-sm bg-slate-50 border border-slate-200 rounded-lg"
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
              className="px-4 py-2 text-xs font-bold text-white bg-rose-600 hover:bg-rose-700 rounded-lg transition disabled:opacity-50"
            >
              {submitting ? "Enrolling..." : "Enroll Facility"}
            </button>
          </div>
        </form>
      </Modal>
    </div>
  );
};
