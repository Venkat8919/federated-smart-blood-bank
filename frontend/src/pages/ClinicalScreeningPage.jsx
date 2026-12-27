import React, { useState, useEffect, useCallback } from "react";
import { ShieldCheck, Activity, Calendar, Tent, RefreshCw } from "lucide-react";
import {
  getDonors,
  getScreenings,
  recordScreening,
  getCamps,
  createCamp,
  getAppointments,
  confirmAppointment,
  rejectAppointment,
  completeAppointment,
} from "../api/donors";
import { getInventoryUnits, getTtiTests, recordTtiPanel } from "../api/inventory";
import { getBloodBanks } from "../api/hospitals";
import { LoadingSpinner } from "../components/common/LoadingSpinner";
import { ErrorAlert } from "../components/common/ErrorAlert";
import { Badge } from "../components/common/Badge";
import { formatDateTime } from "../utils/formatters";

const TTI_OPTIONS = ["NON_REACTIVE", "REACTIVE", "INDETERMINATE", "PENDING"];

export const ClinicalScreeningPage = () => {
  const [tab, setTab] = useState("tti");
  const [donors, setDonors] = useState([]);
  const [screenings, setScreenings] = useState([]);
  const [units, setUnits] = useState([]);
  const [ttiTests, setTtiTests] = useState([]);
  const [camps, setCamps] = useState([]);
  const [banks, setBanks] = useState([]);
  const [appointments, setAppointments] = useState([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState(null);
  const [msg, setMsg] = useState(null);

  const [ttiForm, setTtiForm] = useState({
    blood_unit: "",
    hiv_test: "NON_REACTIVE",
    hbsag_test: "NON_REACTIVE",
    hcv_test: "NON_REACTIVE",
    syphilis_test: "NON_REACTIVE",
    malaria_test: "NON_REACTIVE",
  });

  const [scrForm, setScrForm] = useState({
    donor: "",
    weight_kg: "65.0",
    hemoglobin_g_dl: "13.5",
    systolic_bp: "120",
    diastolic_bp: "80",
    pulse_rate: "72",
    is_eligible: true,
    notes: "",
  });

  const [campForm, setCampForm] = useState({
    blood_bank: "",
    camp_name: "",
    location_address: "",
    start_date: new Date(Date.now() + 86400000 * 7).toISOString().slice(0, 10),
    end_date: new Date(Date.now() + 86400000 * 7).toISOString().slice(0, 10),
    target_units: 50,
    organized_by: "Blood Bank Community Drive",
  });

  const loadData = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const [d, s, u, t, c, b, a] = await Promise.all([
        getDonors(),
        getScreenings(),
        getInventoryUnits(),
        getTtiTests(),
        getCamps(),
        getBloodBanks(),
        getAppointments(),
      ]);
      setDonors(d);
      setScreenings(s);
      setUnits(u);
      setTtiTests(t);
      setCamps(c);
      setBanks(b);
      setAppointments(a);
      if (b.length > 0) setCampForm((p) => ({ ...p, blood_bank: p.blood_bank || b[0].id }));
    } catch (err) {
      setError(err.message || "Failed to load clinical screening data.");
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    loadData();
  }, [loadData]);

  const handleTtiSubmit = async (e) => {
    e.preventDefault();
    setError(null);
    setMsg(null);
    try {
      await recordTtiPanel(ttiForm);
      setMsg("TTI 5-marker panel recorded. Unit status updated atomically per safety policy.");
      setTtiForm((p) => ({ ...p, blood_unit: "" }));
      loadData();
    } catch (err) {
      setError(err.message || "Failed to record TTI panel.");
    }
  };

  const handleScreeningSubmit = async (e) => {
    e.preventDefault();
    setError(null);
    setMsg(null);
    try {
      await recordScreening({
        ...scrForm,
        weight_kg: Number(scrForm.weight_kg),
        hemoglobin_g_dl: Number(scrForm.hemoglobin_g_dl),
        systolic_bp: Number(scrForm.systolic_bp),
        diastolic_bp: Number(scrForm.diastolic_bp),
        pulse_rate: Number(scrForm.pulse_rate),
      });
      setMsg("Pre-donation health screening saved.");
      loadData();
    } catch (err) {
      setError(err.message || "Failed to save screening.");
    }
  };

  const handleCampSubmit = async (e) => {
    e.preventDefault();
    setError(null);
    setMsg(null);
    try {
      await createCamp({
        ...campForm,
        target_units: Number(campForm.target_units),
      });
      setMsg("Donation camp created.");
      setCampForm((p) => ({ ...p, camp_name: "", location_address: "" }));
      loadData();
    } catch (err) {
      setError(err.message || "Failed to create camp.");
    }
  };

  const handleApptAction = async (id, action) => {
    setError(null);
    setMsg(null);
    try {
      if (action === "confirm") await confirmAppointment(id);
      else if (action === "reject") await rejectAppointment(id, "Declined by blood bank coordinator");
      else if (action === "complete") await completeAppointment(id);
      setMsg(`Appointment ${action}ed.`);
      loadData();
    } catch (err) {
      setError(err.message || `Failed to ${action} appointment.`);
    }
  };

  const quarantineUnits = units.filter((u) => u.status === "QUARANTINE" || u.status === "TESTED_SAFE");

  if (loading) return <LoadingSpinner message="Loading Clinical Screening & TTI Workbench..." />;

  return (
    <div className="space-y-6">
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-black text-slate-900">Clinical Screening & TTI Lab</h1>
          <p className="text-sm text-slate-500 mt-1">
            5-marker infectious disease screening, quarantine release, health screenings, camps & appointments.
          </p>
        </div>
        <button onClick={loadData} className="inline-flex items-center gap-2 px-3 py-2 bg-white border border-slate-300 text-xs font-semibold rounded-lg hover:bg-slate-50">
          <RefreshCw className="w-3.5 h-3.5" /> Refresh
        </button>
      </div>

      <ErrorAlert message={error} onDismiss={() => setError(null)} />
      {msg && <div className="p-3 rounded-xl bg-emerald-50 border border-emerald-200 text-emerald-800 text-sm">{msg}</div>}

      <div className="flex flex-wrap gap-2 border-b border-slate-200 pb-2">
        {[
          { key: "tti", label: `TTI Lab Panels (${quarantineUnits.length} pending)`, icon: ShieldCheck },
          { key: "screenings", label: "Donor Health Screenings", icon: Activity },
          { key: "appointments", label: `Appointments (${appointments.length})`, icon: Calendar },
          { key: "camps", label: `Donation Camps (${camps.length})`, icon: Tent },
        ].map((item) => {
          const Icon = item.icon;
          return (
            <button
              key={item.key}
              onClick={() => setTab(item.key)}
              className={`inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg text-xs font-semibold ${
                tab === item.key ? "bg-rose-600 text-white" : "bg-white text-slate-700 border border-slate-200"
              }`}
            >
              <Icon className="w-3.5 h-3.5" /> {item.label}
            </button>
          );
        })}
      </div>

      {tab === "tti" && (
        <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
          <form onSubmit={handleTtiSubmit} className="bg-white rounded-2xl border border-slate-200 p-5 space-y-3">
            <h3 className="text-sm font-bold text-slate-900">Record 5-Marker TTI Panel</h3>
            <select
              required
              value={ttiForm.blood_unit}
              onChange={(e) => setTtiForm({ ...ttiForm, blood_unit: e.target.value })}
              className="w-full px-3 py-2 text-xs border border-slate-300 rounded-lg"
            >
              <option value="">Select Quarantined / Non-Terminal Unit</option>
              {units
                .filter((u) => ["QUARANTINE", "TESTED_SAFE", "AVAILABLE"].includes(u.status))
                .map((u) => (
                  <option key={u.id} value={u.id}>
                    {u.unit_barcode} — {u.blood_group_display || u.blood_group} ({u.status})
                  </option>
                ))}
            </select>
            {[
              ["hiv_test", "HIV 1/2"],
              ["hbsag_test", "Hepatitis B (HBsAg)"],
              ["hcv_test", "Hepatitis C (HCV)"],
              ["syphilis_test", "Syphilis (RPR/VDRL)"],
              ["malaria_test", "Malaria"],
            ].map(([field, label]) => (
              <div key={field} className="flex items-center justify-between gap-2 text-xs">
                <span className="font-semibold text-slate-700">{label}</span>
                <select
                  value={ttiForm[field]}
                  onChange={(e) => setTtiForm({ ...ttiForm, [field]: e.target.value })}
                  className="px-2 py-1 border border-slate-300 rounded-md"
                >
                  {TTI_OPTIONS.map((o) => <option key={o} value={o}>{o}</option>)}
                </select>
              </div>
            ))}
            <button type="submit" className="w-full py-2 bg-rose-600 hover:bg-rose-700 text-white text-xs font-semibold rounded-lg">
              Submit Certified TTI Panel
            </button>
          </form>

          <div className="lg:col-span-2 bg-white rounded-2xl border border-slate-200 p-5">
            <h3 className="text-sm font-bold text-slate-900 mb-3">Certified TTI History</h3>
            <div className="overflow-x-auto">
              <table className="w-full text-xs text-left">
                <thead className="text-slate-500 uppercase border-b border-slate-200">
                  <tr>
                    <th className="py-2 pr-2">Barcode</th>
                    <th className="py-2 pr-2">HIV</th>
                    <th className="py-2 pr-2">HBsAg</th>
                    <th className="py-2 pr-2">HCV</th>
                    <th className="py-2 pr-2">Syph</th>
                    <th className="py-2 pr-2">Malaria</th>
                    <th className="py-2">Result</th>
                  </tr>
                </thead>
                <tbody>
                  {ttiTests.map((t) => (
                    <tr key={t.id} className="border-b border-slate-100">
                      <td className="py-2 pr-2 font-semibold">{t.unit_barcode || (t.blood_unit ? `Unit ${String(t.blood_unit).slice(0, 8)}` : "Unknown Unit")}</td>
                      <td className="py-2 pr-2">{t.hiv_test}</td>
                      <td className="py-2 pr-2">{t.hbsag_test}</td>
                      <td className="py-2 pr-2">{t.hcv_test}</td>
                      <td className="py-2 pr-2">{t.syphilis_test}</td>
                      <td className="py-2 pr-2">{t.malaria_test}</td>
                      <td className="py-2"><Badge variant={t.overall_safe ? "success" : "danger"}>{t.overall_safe ? "SAFE" : "UNSAFE"}</Badge></td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>
        </div>
      )}

      {tab === "screenings" && (
        <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
          <form onSubmit={handleScreeningSubmit} className="bg-white rounded-2xl border border-slate-200 p-5 space-y-3">
            <h3 className="text-sm font-bold text-slate-900">Record Donor Screening</h3>
            <select
              required
              value={scrForm.donor}
              onChange={(e) => setScrForm({ ...scrForm, donor: e.target.value })}
              className="w-full px-3 py-2 text-xs border border-slate-300 rounded-lg"
            >
              <option value="">Select Donor</option>
              {donors.map((d) => <option key={d.id} value={d.id}>{d.first_name} {d.last_name} ({d.blood_group_display})</option>)}
            </select>
            <div className="grid grid-cols-2 gap-2 text-xs">
              <input type="number" step="0.1" min="45" aria-label="Weight in kilograms" placeholder="Weight kg (≥45)" value={scrForm.weight_kg} onChange={(e) => setScrForm({ ...scrForm, weight_kg: e.target.value })} className="px-2 py-1.5 border border-slate-300 rounded-lg" />
              <input type="number" step="0.1" min="12" aria-label="Hemoglobin in g/dL" placeholder="Hb g/dL (≥12)" value={scrForm.hemoglobin_g_dl} onChange={(e) => setScrForm({ ...scrForm, hemoglobin_g_dl: e.target.value })} className="px-2 py-1.5 border border-slate-300 rounded-lg" />
              <input type="number" aria-label="Systolic BP in mmHg" placeholder="Systolic BP" value={scrForm.systolic_bp} onChange={(e) => setScrForm({ ...scrForm, systolic_bp: e.target.value })} className="px-2 py-1.5 border border-slate-300 rounded-lg" />
              <input type="number" aria-label="Diastolic BP in mmHg" placeholder="Diastolic BP" value={scrForm.diastolic_bp} onChange={(e) => setScrForm({ ...scrForm, diastolic_bp: e.target.value })} className="px-2 py-1.5 border border-slate-300 rounded-lg" />
              <input type="number" aria-label="Pulse rate in bpm" placeholder="Pulse bpm" value={scrForm.pulse_rate} onChange={(e) => setScrForm({ ...scrForm, pulse_rate: e.target.value })} className="px-2 py-1.5 border border-slate-300 rounded-lg col-span-2" />
            </div>
            <p className="text-[11px] text-slate-500">Backend enforces minimum vitals: weight ≥ 45 kg and Hb ≥ 12.0 g/dL.</p>
            <label className="flex items-center gap-2 text-xs font-semibold">
              <input type="checkbox" checked={scrForm.is_eligible} onChange={(e) => setScrForm({ ...scrForm, is_eligible: e.target.checked })} />
              Clinically Eligible to Donate
            </label>
            <textarea placeholder="Screening notes" value={scrForm.notes} onChange={(e) => setScrForm({ ...scrForm, notes: e.target.value })} className="w-full px-3 py-2 text-xs border border-slate-300 rounded-lg" />
            <button type="submit" className="w-full py-2 bg-rose-600 hover:bg-rose-700 text-white text-xs font-semibold rounded-lg">Save Health Screening</button>
          </form>

          <div className="lg:col-span-2 bg-white rounded-2xl border border-slate-200 p-5">
            <h3 className="text-sm font-bold text-slate-900 mb-3">Screening History</h3>
            <div className="overflow-x-auto">
              <table className="w-full text-xs text-left">
                <thead className="text-slate-500 uppercase border-b border-slate-200">
                  <tr>
                    <th className="py-2 pr-2">Donor</th>
                    <th className="py-2 pr-2">Wt / Hb</th>
                    <th className="py-2 pr-2">BP / Pulse</th>
                    <th className="py-2 pr-2">By</th>
                    <th className="py-2">Status</th>
                  </tr>
                </thead>
                <tbody>
                  {screenings.map((s) => (
                    <tr key={s.id} className="border-b border-slate-100">
                      <td className="py-2 pr-2 font-semibold">{s.donor_name || (s.donor ? `Donor ${String(s.donor).slice(0, 8)}` : "Unknown Donor")}</td>
                      <td className="py-2 pr-2">{s.weight_kg} kg / {s.hemoglobin_g_dl} g/dL</td>
                      <td className="py-2 pr-2">{s.systolic_bp}/{s.diastolic_bp} • {s.pulse_rate}</td>
                      <td className="py-2 pr-2">{s.screened_by_name || "-"}</td>
                      <td className="py-2"><Badge variant={s.is_eligible ? "success" : "danger"}>{s.is_eligible ? "ELIGIBLE" : "DEFERRED"}</Badge></td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>
        </div>
      )}

      {tab === "appointments" && (
        <div className="bg-white rounded-2xl border border-slate-200 p-5 space-y-3">
          <h3 className="text-sm font-bold text-slate-900">Donor Appointment Requests</h3>
          {appointments.length === 0 ? (
            <p className="text-xs text-slate-500">No appointment requests for your blood bank.</p>
          ) : (
            appointments.map((a) => (
              <div key={a.id} className="p-3 border border-slate-200 rounded-xl flex flex-wrap items-center justify-between gap-3 text-xs">
                <div>
                  <div className="font-bold text-slate-900">{a.donor_name} — {a.scheduled_date} ({a.preferred_slot})</div>
                  <div className="text-slate-500">{a.blood_bank_name} {a.camp_name ? `• ${a.camp_name}` : ""}</div>
                </div>
                <div className="flex items-center gap-2">
                  <Badge variant={a.status === "CONFIRMED" ? "success" : a.status === "REJECTED" ? "danger" : "info"}>{a.status}</Badge>
                  {a.status === "REQUESTED" && (
                    <>
                      <button onClick={() => handleApptAction(a.id, "confirm")} className="px-2.5 py-1 bg-emerald-600 text-white rounded-lg">Confirm</button>
                      <button onClick={() => handleApptAction(a.id, "reject")} className="px-2.5 py-1 bg-rose-600 text-white rounded-lg">Reject</button>
                    </>
                  )}
                  {a.status === "CONFIRMED" && (
                    <button onClick={() => handleApptAction(a.id, "complete")} className="px-2.5 py-1 bg-indigo-600 text-white rounded-lg">Mark Complete</button>
                  )}
                </div>
              </div>
            ))
          )}
        </div>
      )}

      {tab === "camps" && (
        <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
          <form onSubmit={handleCampSubmit} className="bg-white rounded-2xl border border-slate-200 p-5 space-y-3">
            <h3 className="text-sm font-bold text-slate-900">Create Donation Camp</h3>
            <select required value={campForm.blood_bank} onChange={(e) => setCampForm({ ...campForm, blood_bank: e.target.value })} className="w-full px-3 py-2 text-xs border border-slate-300 rounded-lg">
              {banks.map((b) => <option key={b.id} value={b.id}>{b.name}</option>)}
            </select>
            <input required placeholder="Camp Name" value={campForm.camp_name} onChange={(e) => setCampForm({ ...campForm, camp_name: e.target.value })} className="w-full px-3 py-2 text-xs border border-slate-300 rounded-lg" />
            <input required placeholder="Location Address" value={campForm.location_address} onChange={(e) => setCampForm({ ...campForm, location_address: e.target.value })} className="w-full px-3 py-2 text-xs border border-slate-300 rounded-lg" />
            <input required placeholder="Organized By" value={campForm.organized_by} onChange={(e) => setCampForm({ ...campForm, organized_by: e.target.value })} className="w-full px-3 py-2 text-xs border border-slate-300 rounded-lg" />
            <input required type="date" value={campForm.start_date} onChange={(e) => setCampForm({ ...campForm, start_date: e.target.value })} className="w-full px-3 py-2 text-xs border border-slate-300 rounded-lg" />
            <input required type="date" value={campForm.end_date} onChange={(e) => setCampForm({ ...campForm, end_date: e.target.value })} className="w-full px-3 py-2 text-xs border border-slate-300 rounded-lg" />
            <input required type="number" min="1" value={campForm.target_units} onChange={(e) => setCampForm({ ...campForm, target_units: e.target.value })} className="w-full px-3 py-2 text-xs border border-slate-300 rounded-lg" />
            <button type="submit" className="w-full py-2 bg-rose-600 hover:bg-rose-700 text-white text-xs font-semibold rounded-lg">Publish Camp</button>
          </form>

          <div className="lg:col-span-2 bg-white rounded-2xl border border-slate-200 p-5 space-y-2">
            <h3 className="text-sm font-bold text-slate-900 mb-2">Scheduled Camps</h3>
            {camps.map((c) => (
              <div key={c.id} className="p-3 border border-slate-200 rounded-xl flex justify-between text-xs">
                <div>
                  <div className="font-bold text-slate-900">{c.camp_name}</div>
                  <div className="text-slate-500">{c.blood_bank_name} • {c.location_address}</div>
                  <div className="text-slate-400">{c.start_date} → {c.end_date} • {c.organized_by}</div>
                </div>
                <Badge variant="info">Target: {c.target_units}</Badge>
              </div>
            ))}
          </div>
        </div>
      )}
    </div>
  );
};
