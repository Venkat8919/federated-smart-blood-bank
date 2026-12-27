import React, { useState, useEffect, useCallback } from "react";
import { Thermometer, Warehouse, MapPin, RefreshCw, AlertTriangle } from "lucide-react";
import {
  getBloodBanks,
  getStorageUnits,
  createStorageUnit,
  getStorageUnitStatus,
  logStorageTemperature,
  getBankLocations,
  createBankLocation,
  updateBankLocation,
} from "../api/hospitals";
import { LoadingSpinner } from "../components/common/LoadingSpinner";
import { ErrorAlert } from "../components/common/ErrorAlert";
import { Badge } from "../components/common/Badge";
import { formatDateTime } from "../utils/formatters";

export const StorageManagementPage = () => {
  const [banks, setBanks] = useState([]);
  const [units, setUnits] = useState([]);
  const [locations, setLocations] = useState([]);
  const [selectedStatus, setSelectedStatus] = useState(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState(null);
  const [msg, setMsg] = useState(null);

  const [unitForm, setUnitForm] = useState({
    blood_bank: "",
    unit_name: "",
    target_temp_min: "2.0",
    target_temp_max: "6.0",
    capacity_units: 100,
    is_operational: true,
  });

  const [tempForm, setTempForm] = useState({
    storage_unit: "",
    temperature_c: "",
    notes: "",
  });

  const emptyLocForm = (defaultBankId = "") => ({
    id: null,
    blood_bank: defaultBankId,
    address_line: "",
    city: "",
    state: "",
    postal_code: "",
    latitude: "12.9716",
    longitude: "77.5946",
    service_radius_km: "150",
    max_transit_time_hours: "4.0",
    is_interbank_sharing_enabled: true,
  });

  const [locForm, setLocForm] = useState(emptyLocForm);

  const loadData = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const [b, u] = await Promise.all([
        getBloodBanks(),
        getStorageUnits(),
      ]);
      setBanks(b);
      setUnits(u);
      try {
        const l = await getBankLocations();
        setLocations(l);
      } catch (locErr) {
        setLocations([]);
        setError(`Bank locations failed to load: ${locErr.message || "request failed"}.`);
      }
      if (b.length > 0) {
        setUnitForm((p) => ({ ...p, blood_bank: p.blood_bank || b[0].id }));
        setLocForm((p) => ({ ...p, blood_bank: p.blood_bank || b[0].id }));
      }
      if (u.length > 0) {
        setTempForm((p) => ({ ...p, storage_unit: p.storage_unit || u[0].id }));
      }
    } catch (err) {
      setError(err.message || "Failed to load storage management data.");
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    loadData();
  }, [loadData]);

  const handleInspect = async (id) => {
    setError(null);
    try {
      const res = await getStorageUnitStatus(id);
      setSelectedStatus(res);
    } catch (err) {
      setError(err.message || "Failed to inspect storage unit.");
    }
  };

  const handleCreateUnit = async (e) => {
    e.preventDefault();
    setError(null);
    setMsg(null);
    try {
      await createStorageUnit({
        ...unitForm,
        target_temp_min: Number(unitForm.target_temp_min),
        target_temp_max: Number(unitForm.target_temp_max),
        capacity_units: Number(unitForm.capacity_units),
      });
      setMsg("Cold storage unit registered.");
      setUnitForm((p) => ({ ...p, unit_name: "" }));
      loadData();
    } catch (err) {
      setError(err.message || "Failed to create storage unit.");
    }
  };

  const handleLogTemp = async (e) => {
    e.preventDefault();
    setError(null);
    setMsg(null);
    try {
      const log = await logStorageTemperature(
        tempForm.storage_unit,
        Number(tempForm.temperature_c),
        tempForm.notes
      );
      setMsg(
        log.is_excursion
          ? `EXCURSION recorded (${log.temperature_c}°C) — critical alert generated!`
          : `Temperature reading recorded (${log.temperature_c}°C, within range).`
      );
      handleInspect(tempForm.storage_unit);
      loadData();
    } catch (err) {
      setError(err.message || "Failed to record temperature.");
    }
  };

  const handleSaveLocation = async (e) => {
    e.preventDefault();
    setError(null);
    setMsg(null);
    try {
      const payload = {
        blood_bank: locForm.blood_bank,
        address_line: locForm.address_line.trim(),
        city: locForm.city.trim(),
        state: locForm.state.trim(),
        postal_code: locForm.postal_code.trim(),
        latitude: Number(locForm.latitude),
        longitude: Number(locForm.longitude),
        service_radius_km: parseInt(locForm.service_radius_km, 10),
        max_transit_time_hours: Number(locForm.max_transit_time_hours),
        is_interbank_sharing_enabled: Boolean(locForm.is_interbank_sharing_enabled),
      };
      if (locForm.id) {
        await updateBankLocation(locForm.id, payload);
        setMsg("Location sharing policy updated.");
      } else {
        await createBankLocation(payload);
        setMsg("Location sharing policy created.");
      }
      setLocForm(emptyLocForm(banks[0]?.id || ""));
      await loadData();
    } catch (err) {
      setError(err.message || "Failed to save location policy.");
    }
  };

  if (loading) return <LoadingSpinner message="Loading Cold-Storage & Location Controls..." />;

  return (
    <div className="space-y-6">
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-black text-slate-900">Storage Units & Bank Locations</h1>
          <p className="text-sm text-slate-500 mt-1">
            Cold-chain capacity monitoring, temperature excursion logging & DSS sharing radius configuration.
          </p>
        </div>
        <button onClick={loadData} className="inline-flex items-center gap-2 px-3 py-2 bg-white border border-slate-300 text-xs font-semibold rounded-lg hover:bg-slate-50">
          <RefreshCw className="w-3.5 h-3.5" /> Refresh
        </button>
      </div>

      <ErrorAlert message={error} onDismiss={() => setError(null)} />
      {msg && <div className="p-3 rounded-xl bg-emerald-50 border border-emerald-200 text-emerald-800 text-sm">{msg}</div>}

      <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
        <div className="lg:col-span-2 bg-white rounded-2xl border border-slate-200 p-5">
          <h3 className="text-sm font-bold text-slate-900 flex items-center gap-2 mb-3">
            <Warehouse className="w-4 h-4 text-rose-600" /> Cold-Storage Units
          </h3>
          <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
            {units.map((u) => (
              <div key={u.id} className="p-4 border border-slate-200 rounded-xl space-y-2 text-xs">
                <div className="flex justify-between items-start gap-2">
                  <div>
                    <div className="font-bold text-slate-900">{u.unit_name}</div>
                    <div className="text-slate-500">{u.blood_bank_name}</div>
                  </div>
                  <Badge variant={u.latest_excursion ? "danger" : u.is_operational ? "success" : "warning"}>
                    {u.latest_excursion ? "EXCURSION" : u.is_operational ? "OPERATIONAL" : "OFFLINE"}
                  </Badge>
                </div>
                <div className="flex justify-between text-slate-600">
                  <span>Range: {u.target_temp_min}°C to {u.target_temp_max}°C</span>
                  <span>Stock: {u.current_units_count ?? 0}/{u.capacity_units}</span>
                </div>
                <div className="flex justify-between items-center pt-1">
                  <span className="text-slate-500">
                    Latest temp: {u.latest_temperature_c != null ? `${u.latest_temperature_c}°C` : "No reading"}
                  </span>
                  <button
                    onClick={() => handleInspect(u.id)}
                    className="px-2.5 py-1 bg-slate-100 hover:bg-slate-200 rounded-md font-semibold"
                  >
                    Inspect Status
                  </button>
                </div>
              </div>
            ))}
          </div>

          {selectedStatus && (
            <div className="mt-4 p-4 rounded-xl bg-slate-50 border border-slate-200 text-xs space-y-2">
              <div className="flex justify-between items-center">
                <span className="font-bold text-slate-900">
                  Status: {selectedStatus.storage_unit.unit_name} ({selectedStatus.utilization_pct}% full)
                </span>
                <span className="text-amber-700 font-semibold">
                  Expiring ≤ 5d: {selectedStatus.expiring_within_5d}
                </span>
              </div>
              <div className="space-y-1">
                {(selectedStatus.recent_temperature_logs || []).map((l) => (
                  <div key={l.id} className="flex justify-between text-[11px]">
                    <span>
                      {l.is_excursion && <AlertTriangle className="w-3 h-3 inline text-rose-600 mr-1" />}
                      {l.temperature_c}°C — {l.notes || "Routine check"}
                    </span>
                    <span className="text-slate-400">{formatDateTime(l.recorded_at)}</span>
                  </div>
                ))}
              </div>
            </div>
          )}
        </div>

        <div className="space-y-6">
          <form onSubmit={handleLogTemp} className="bg-white rounded-2xl border border-slate-200 p-5 space-y-3">
            <h3 className="text-sm font-bold text-slate-900 flex items-center gap-2">
              <Thermometer className="w-4 h-4 text-rose-600" /> Record Temperature Log
            </h3>
            <select required value={tempForm.storage_unit} onChange={(e) => setTempForm({ ...tempForm, storage_unit: e.target.value })} className="w-full px-3 py-2 text-xs border border-slate-300 rounded-lg">
              {units.map((u) => <option key={u.id} value={u.id}>{u.unit_name} ({u.target_temp_min}..{u.target_temp_max}°C)</option>)}
            </select>
            <input required type="number" step="0.1" value={tempForm.temperature_c} onChange={(e) => setTempForm({ ...tempForm, temperature_c: e.target.value })} className="w-full px-3 py-2 text-xs border border-slate-300 rounded-lg" placeholder="Temperature °C" />
            <input value={tempForm.notes} onChange={(e) => setTempForm({ ...tempForm, notes: e.target.value })} className="w-full px-3 py-2 text-xs border border-slate-300 rounded-lg" placeholder="Notes" />
            <button type="submit" className="w-full py-2 bg-rose-600 hover:bg-rose-700 text-white text-xs font-semibold rounded-lg">Log Temperature</button>
          </form>

          <form onSubmit={handleCreateUnit} className="bg-white rounded-2xl border border-slate-200 p-5 space-y-3">
            <h3 className="text-sm font-bold text-slate-900">Add Storage Unit</h3>
            <select required value={unitForm.blood_bank} onChange={(e) => setUnitForm({ ...unitForm, blood_bank: e.target.value })} className="w-full px-3 py-2 text-xs border border-slate-300 rounded-lg">
              {banks.map((b) => <option key={b.id} value={b.id}>{b.name}</option>)}
            </select>
            <input required placeholder="Unit Name (e.g. Cryo Freezer B)" value={unitForm.unit_name} onChange={(e) => setUnitForm({ ...unitForm, unit_name: e.target.value })} className="w-full px-3 py-2 text-xs border border-slate-300 rounded-lg" />
            <div className="grid grid-cols-2 gap-2">
              <input required type="number" step="0.1" placeholder="Min °C" value={unitForm.target_temp_min} onChange={(e) => setUnitForm({ ...unitForm, target_temp_min: e.target.value })} className="px-2 py-1.5 text-xs border border-slate-300 rounded-lg" />
              <input required type="number" step="0.1" placeholder="Max °C" value={unitForm.target_temp_max} onChange={(e) => setUnitForm({ ...unitForm, target_temp_max: e.target.value })} className="px-2 py-1.5 text-xs border border-slate-300 rounded-lg" />
            </div>
            <input required type="number" min="1" placeholder="Capacity (units)" value={unitForm.capacity_units} onChange={(e) => setUnitForm({ ...unitForm, capacity_units: e.target.value })} className="w-full px-3 py-2 text-xs border border-slate-300 rounded-lg" />
            <button type="submit" className="w-full py-2 bg-slate-900 hover:bg-slate-800 text-white text-xs font-semibold rounded-lg">Create Storage Unit</button>
          </form>
        </div>
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
        <div className="lg:col-span-2 bg-white rounded-2xl border border-slate-200 p-5">
          <h3 className="text-sm font-bold text-slate-900 flex items-center gap-2 mb-3">
            <MapPin className="w-4 h-4 text-rose-600" /> Blood Bank Location & Sharing Policies
          </h3>
          {locations.length === 0 ? (
            <p className="text-xs text-slate-500">No explicit location policies configured yet.</p>
          ) : (
            <div className="space-y-2">
              {locations.map((l) => (
                <div key={l.id} className="p-3 border border-slate-200 rounded-xl flex items-center justify-between text-xs gap-3">
                  <div>
                    <div className="font-bold text-slate-900">{l.blood_bank_name || l.blood_bank} — {l.city}, {l.state} {l.postal_code ? `(${l.postal_code})` : ""}</div>
                    {l.address_line && <div className="text-slate-500">{l.address_line}</div>}
                    <div className="text-slate-500">Coords: ({l.latitude}, {l.longitude}) • Radius: {l.service_radius_km} km • Max Transit: {l.max_transit_time_hours}h</div>
                  </div>
                  <div className="flex items-center gap-2 shrink-0">
                    <Badge variant={l.is_interbank_sharing_enabled ? "success" : "warning"}>
                      {l.is_interbank_sharing_enabled ? "Sharing ON" : "Paused"}
                    </Badge>
                    <button
                      type="button"
                      onClick={() =>
                        setLocForm({
                          id: l.id,
                          blood_bank: l.blood_bank,
                          address_line: l.address_line || "",
                          city: l.city || "",
                          state: l.state || "",
                          postal_code: l.postal_code || "",
                          latitude: String(l.latitude ?? ""),
                          longitude: String(l.longitude ?? ""),
                          service_radius_km: String(l.service_radius_km ?? "150"),
                          max_transit_time_hours: String(l.max_transit_time_hours ?? "4.0"),
                          is_interbank_sharing_enabled: Boolean(l.is_interbank_sharing_enabled),
                        })
                      }
                      className="px-2 py-1 border border-slate-300 rounded-md hover:bg-slate-50"
                    >
                      Edit
                    </button>
                  </div>
                </div>
              ))}
            </div>
          )}
        </div>

        <form onSubmit={handleSaveLocation} className="bg-white rounded-2xl border border-slate-200 p-5 space-y-2.5 text-xs">
          <div className="flex items-center justify-between">
            <h3 className="text-sm font-bold text-slate-900">{locForm.id ? "Edit Location Policy" : "Add Location Policy"}</h3>
            {locForm.id && (
              <button
                type="button"
                onClick={() => setLocForm(emptyLocForm(banks[0]?.id || ""))}
                className="text-[11px] font-semibold text-slate-500 hover:text-slate-800 underline"
              >
                Cancel Edit
              </button>
            )}
          </div>
          <select required aria-label="Location Blood Bank" value={locForm.blood_bank} onChange={(e) => setLocForm({ ...locForm, blood_bank: e.target.value })} className="w-full px-3 py-2 border border-slate-300 rounded-lg">
            {banks.map((b) => <option key={b.id} value={b.id}>{b.name}</option>)}
          </select>
          <input required aria-label="Address Line" placeholder="Address line" value={locForm.address_line} onChange={(e) => setLocForm({ ...locForm, address_line: e.target.value })} className="w-full px-3 py-1.5 border border-slate-300 rounded-lg" />
          <div className="grid grid-cols-2 gap-2">
            <input required aria-label="City" placeholder="City" value={locForm.city} onChange={(e) => setLocForm({ ...locForm, city: e.target.value })} className="px-2 py-1.5 border border-slate-300 rounded-lg" />
            <input required aria-label="State" placeholder="State" value={locForm.state} onChange={(e) => setLocForm({ ...locForm, state: e.target.value })} className="px-2 py-1.5 border border-slate-300 rounded-lg" />
            <input required aria-label="Postal Code" placeholder="Postal code" value={locForm.postal_code} onChange={(e) => setLocForm({ ...locForm, postal_code: e.target.value })} className="px-2 py-1.5 border border-slate-300 rounded-lg col-span-2" />
            <input required aria-label="Latitude" type="number" step="0.000001" placeholder="Lat" value={locForm.latitude} onChange={(e) => setLocForm({ ...locForm, latitude: e.target.value })} className="px-2 py-1.5 border border-slate-300 rounded-lg" />
            <input required aria-label="Longitude" type="number" step="0.000001" placeholder="Lon" value={locForm.longitude} onChange={(e) => setLocForm({ ...locForm, longitude: e.target.value })} className="px-2 py-1.5 border border-slate-300 rounded-lg" />
            <input required aria-label="Service Radius km" type="number" min="1" step="1" placeholder="Radius km" value={locForm.service_radius_km} onChange={(e) => setLocForm({ ...locForm, service_radius_km: e.target.value })} className="px-2 py-1.5 border border-slate-300 rounded-lg" />
            <input required aria-label="Max Transit Time Hours" type="number" min="0.1" step="0.1" placeholder="Max hrs" value={locForm.max_transit_time_hours} onChange={(e) => setLocForm({ ...locForm, max_transit_time_hours: e.target.value })} className="px-2 py-1.5 border border-slate-300 rounded-lg" />
          </div>
          <label className="flex items-center gap-2 font-semibold">
            <input type="checkbox" checked={locForm.is_interbank_sharing_enabled} onChange={(e) => setLocForm({ ...locForm, is_interbank_sharing_enabled: e.target.checked })} />
            Enable Inter-Bank Sharing
          </label>
          <button type="submit" className="w-full py-2 bg-rose-600 hover:bg-rose-700 text-white font-semibold rounded-lg">Save Location Policy</button>
        </form>
      </div>
    </div>
  );
};
