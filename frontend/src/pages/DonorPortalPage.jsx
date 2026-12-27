import React, { useState, useEffect, useCallback } from "react";
import {
  HeartPulse,
  Calendar,
  Activity,
  Bell,
  CheckCircle2,
  XCircle,
  AlertTriangle,
  RefreshCw,
} from "lucide-react";
import {
  getMyDonorProfile,
  registerMyDonorProfile,
  updateMyDonorProfile,
  getMyDonationHistory,
  getMyScreenings,
  getMyEligibility,
  getMyDonorNotifications,
  getCamps,
  getAppointments,
  createAppointment,
  cancelAppointment,
} from "../api/donors";
import { getBloodBanks } from "../api/hospitals";
import { BloodGroupList } from "../utils/constants";
import { LoadingSpinner } from "../components/common/LoadingSpinner";
import { ErrorAlert } from "../components/common/ErrorAlert";
import { Badge } from "../components/common/Badge";
import { formatDateTime } from "../utils/formatters";

export const DonorPortalPage = () => {
  const [profile, setProfile] = useState(null);
  const [needsProfile, setNeedsProfile] = useState(false);
  const [eligibility, setEligibility] = useState(null);
  const [history, setHistory] = useState([]);
  const [screenings, setScreenings] = useState([]);
  const [notifications, setNotifications] = useState([]);
  const [camps, setCamps] = useState([]);
  const [banks, setBanks] = useState([]);
  const [appointments, setAppointments] = useState([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState(null);
  const [success, setSuccess] = useState(null);
  const [activeTab, setActiveTab] = useState("overview");

  const [regForm, setRegForm] = useState({
    first_name: "",
    last_name: "",
    national_id: "",
    date_of_birth: "1995-01-01",
    gender: "Prefer not to say",
    blood_group: "O_POSITIVE",
  });

  const [apptForm, setApptForm] = useState({
    blood_bank: "",
    camp: "",
    scheduled_date: new Date(Date.now() + 86400000 * 3).toISOString().slice(0, 10),
    preferred_slot: "09:00-11:00",
    notes: "",
  });

  const loadPortal = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const failures = [];
      const [campsRes, banksRes, apptRes, notesRes] = await Promise.allSettled([
        getCamps(),
        getBloodBanks(),
        getAppointments(),
        getMyDonorNotifications(),
      ]);

      if (campsRes.status === "fulfilled") {
        setCamps(campsRes.value);
      } else {
        setCamps([]);
        failures.push(`camps (${campsRes.reason?.message || "request failed"})`);
      }

      if (banksRes.status === "fulfilled") {
        setBanks(banksRes.value);
        if (banksRes.value.length > 0) {
          setApptForm((p) => ({ ...p, blood_bank: p.blood_bank || banksRes.value[0].id }));
        }
      } else {
        setBanks([]);
        failures.push(`blood banks (${banksRes.reason?.message || "request failed"})`);
      }

      if (apptRes.status === "fulfilled") {
        setAppointments(apptRes.value);
      } else {
        setAppointments([]);
        failures.push(`appointments (${apptRes.reason?.message || "request failed"})`);
      }

      if (notesRes.status === "fulfilled") {
        setNotifications(notesRes.value?.results || []);
      } else {
        setNotifications([]);
        failures.push(`notifications (${notesRes.reason?.message || "request failed"})`);
      }

      try {
        const me = await getMyDonorProfile();
        setProfile(me);
        setNeedsProfile(false);
        const [eligRes, histRes, scrRes] = await Promise.allSettled([
          getMyEligibility(),
          getMyDonationHistory(),
          getMyScreenings(),
        ]);

        if (eligRes.status === "fulfilled") {
          setEligibility(eligRes.value);
        } else {
          setEligibility(null);
          failures.push(`eligibility (${eligRes.reason?.message || "request failed"})`);
        }

        if (histRes.status === "fulfilled") {
          setHistory(histRes.value?.results || []);
        } else {
          setHistory([]);
          failures.push(`donation history (${histRes.reason?.message || "request failed"})`);
        }

        if (scrRes.status === "fulfilled") {
          setScreenings(scrRes.value?.results || []);
        } else {
          setScreenings([]);
          failures.push(`screenings (${scrRes.reason?.message || "request failed"})`);
        }
      } catch (meErr) {
        if (meErr.status === 404) {
          setNeedsProfile(true);
          setProfile(null);
          setEligibility(null);
          setHistory([]);
          setScreenings([]);
        } else {
          throw meErr;
        }
      }

      if (failures.length > 0) {
        setError(`Some donor portal sections failed to load: ${failures.join("; ")}.`);
      }
    } catch (err) {
      setError(err.message || "Failed to load donor portal.");
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    loadPortal();
  }, [loadPortal]);

  const handleRegisterProfile = async (e) => {
    e.preventDefault();
    setError(null);
    setSuccess(null);
    try {
      await registerMyDonorProfile(regForm);
      setSuccess("Donor profile created successfully.");
      loadPortal();
    } catch (err) {
      setError(err.message || "Failed to create donor profile.");
    }
  };

  const handleProfileSave = async (e) => {
    e.preventDefault();
    setError(null);
    setSuccess(null);
    try {
      const updated = await updateMyDonorProfile({
        first_name: profile.first_name,
        last_name: profile.last_name,
        gender: profile.gender,
      });
      setProfile(updated);
      setSuccess("Profile updated.");
    } catch (err) {
      setError(err.message || "Failed to update profile.");
    }
  };

  const handleBookAppointment = async (e) => {
    e.preventDefault();
    setError(null);
    setSuccess(null);
    try {
      await createAppointment({
        blood_bank: apptForm.blood_bank,
        camp: apptForm.camp || null,
        scheduled_date: apptForm.scheduled_date,
        preferred_slot: apptForm.preferred_slot,
        notes: apptForm.notes,
      });
      setSuccess("Donation appointment requested.");
      setApptForm((p) => ({ ...p, notes: "" }));
      loadPortal();
    } catch (err) {
      setError(err.message || "Failed to book appointment.");
    }
  };

  const handleCancelAppointment = async (id) => {
    setError(null);
    try {
      await cancelAppointment(id);
      setSuccess("Appointment cancelled.");
      loadPortal();
    } catch (err) {
      setError(err.message || "Failed to cancel appointment.");
    }
  };

  if (loading) {
    return <LoadingSpinner message="Loading Donor Self-Service Portal..." />;
  }

  if (needsProfile) {
    return (
      <div className="max-w-2xl mx-auto space-y-6">
        <div>
          <h1 className="text-2xl font-black text-slate-900">Donor Self-Service Portal</h1>
          <p className="text-sm text-slate-500 mt-1">
            Create your personal donor profile to track eligibility, donations, and appointments.
          </p>
        </div>
        <ErrorAlert message={error} onDismiss={() => setError(null)} />
        <form onSubmit={handleRegisterProfile} className="bg-white rounded-2xl border border-slate-200 p-6 space-y-4">
          <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
            <input
              required
              placeholder="First Name"
              value={regForm.first_name}
              onChange={(e) => setRegForm({ ...regForm, first_name: e.target.value })}
              className="px-3 py-2 text-sm border border-slate-300 rounded-lg"
            />
            <input
              required
              placeholder="Last Name"
              value={regForm.last_name}
              onChange={(e) => setRegForm({ ...regForm, last_name: e.target.value })}
              className="px-3 py-2 text-sm border border-slate-300 rounded-lg"
            />
            <input
              required
              placeholder="National ID"
              value={regForm.national_id}
              onChange={(e) => setRegForm({ ...regForm, national_id: e.target.value })}
              className="px-3 py-2 text-sm border border-slate-300 rounded-lg"
            />
            <input
              required
              type="date"
              value={regForm.date_of_birth}
              onChange={(e) => setRegForm({ ...regForm, date_of_birth: e.target.value })}
              className="px-3 py-2 text-sm border border-slate-300 rounded-lg"
            />
            <select
              value={regForm.blood_group}
              onChange={(e) => setRegForm({ ...regForm, blood_group: e.target.value })}
              className="px-3 py-2 text-sm border border-slate-300 rounded-lg"
            >
              {BloodGroupList.map((g) => (
                <option key={g.value} value={g.value}>{g.label}</option>
              ))}
            </select>
            <input
              placeholder="Gender"
              value={regForm.gender}
              onChange={(e) => setRegForm({ ...regForm, gender: e.target.value })}
              className="px-3 py-2 text-sm border border-slate-300 rounded-lg"
            />
          </div>
          <button type="submit" className="px-4 py-2 bg-rose-600 hover:bg-rose-700 text-white text-sm font-semibold rounded-lg">
            Activate My Donor Profile
          </button>
        </form>
      </div>
    );
  }

  return (
    <div className="space-y-6">
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-black text-slate-900">Donor Self-Service Portal</h1>
          <p className="text-sm text-slate-500 mt-1">
            Personal eligibility, donation history, health screenings, appointments & notifications.
          </p>
        </div>
        <button
          onClick={loadPortal}
          className="inline-flex items-center gap-2 px-3 py-2 bg-white border border-slate-300 text-xs font-semibold rounded-lg hover:bg-slate-50"
        >
          <RefreshCw className="w-3.5 h-3.5" /> Refresh
        </button>
      </div>

      <ErrorAlert message={error} onDismiss={() => setError(null)} />
      {success && (
        <div className="p-3 rounded-xl bg-emerald-50 border border-emerald-200 text-emerald-800 text-sm">
          {success}
        </div>
      )}

      {profile && (
        <div className="grid grid-cols-1 md:grid-cols-4 gap-4">
          <div className="bg-white rounded-2xl border border-slate-200 p-4">
            <div className="text-xs font-semibold text-slate-500 uppercase">Blood Group</div>
            <div className="text-2xl font-black text-rose-600 mt-1">{profile.blood_group_display}</div>
            <div className="text-xs text-slate-500 mt-1">{profile.registered_bank_name || "Unassigned Bank"}</div>
          </div>
          <div className="bg-white rounded-2xl border border-slate-200 p-4">
            <div className="text-xs font-semibold text-slate-500 uppercase">Donation Eligibility</div>
            <div className="mt-2 flex items-center gap-2">
              {eligibility == null ? (
                <Badge variant="warning"><AlertTriangle className="w-3.5 h-3.5 inline mr-1" />Unavailable</Badge>
              ) : eligibility.is_eligible ? (
                <Badge variant="success"><CheckCircle2 className="w-3.5 h-3.5 inline mr-1" />Eligible</Badge>
              ) : (
                <Badge variant="danger"><XCircle className="w-3.5 h-3.5 inline mr-1" />Deferred</Badge>
              )}
            </div>
            <div className="text-xs text-slate-500 mt-1">
              {eligibility == null
                ? "Eligibility check could not be loaded. Refresh or contact your blood bank."
                : eligibility.reason || profile.eligibility_reason}
            </div>
          </div>
          <div className="bg-white rounded-2xl border border-slate-200 p-4">
            <div className="text-xs font-semibold text-slate-500 uppercase">Total Donations</div>
            <div className="text-2xl font-black text-slate-900 mt-1">{profile.total_donations}</div>
            <div className="text-xs text-slate-500 mt-1">Last: {profile.last_donation_date || "None yet"}</div>
          </div>
          <div className="bg-white rounded-2xl border border-slate-200 p-4">
            <div className="text-xs font-semibold text-slate-500 uppercase">Appointments</div>
            <div className="text-2xl font-black text-slate-900 mt-1">{appointments.length}</div>
            <div className="text-xs text-slate-500 mt-1">{notifications.filter((n) => !n.is_read).length} unread alerts</div>
          </div>
        </div>
      )}

      <div className="flex flex-wrap gap-2 border-b border-slate-200 pb-2">
        {[
          { key: "overview", label: "Profile & History", icon: HeartPulse },
          { key: "appointments", label: "Appointments & Camps", icon: Calendar },
          { key: "screenings", label: "Screenings", icon: Activity },
          { key: "notifications", label: "My Notifications", icon: Bell },
        ].map((t) => {
          const Icon = t.icon;
          return (
            <button
              key={t.key}
              onClick={() => setActiveTab(t.key)}
              className={`inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg text-xs font-semibold ${
                activeTab === t.key ? "bg-rose-600 text-white" : "bg-white text-slate-700 border border-slate-200"
              }`}
            >
              <Icon className="w-3.5 h-3.5" /> {t.label}
            </button>
          );
        })}
      </div>

      {activeTab === "overview" && profile && (
        <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
          <form onSubmit={handleProfileSave} className="bg-white rounded-2xl border border-slate-200 p-5 space-y-3">
            <h3 className="text-sm font-bold text-slate-900">Personal Details</h3>
            <div>
              <label className="text-xs font-semibold text-slate-500">First Name</label>
              <input
                value={profile.first_name}
                onChange={(e) => setProfile({ ...profile, first_name: e.target.value })}
                className="w-full mt-1 px-3 py-2 text-sm border border-slate-300 rounded-lg"
              />
            </div>
            <div>
              <label className="text-xs font-semibold text-slate-500">Last Name</label>
              <input
                value={profile.last_name}
                onChange={(e) => setProfile({ ...profile, last_name: e.target.value })}
                className="w-full mt-1 px-3 py-2 text-sm border border-slate-300 rounded-lg"
              />
            </div>
            <div>
              <label className="text-xs font-semibold text-slate-500">Gender</label>
              <input
                value={profile.gender}
                onChange={(e) => setProfile({ ...profile, gender: e.target.value })}
                className="w-full mt-1 px-3 py-2 text-sm border border-slate-300 rounded-lg"
              />
            </div>
            <button type="submit" className="px-4 py-2 bg-rose-600 hover:bg-rose-700 text-white text-xs font-semibold rounded-lg">
              Save Changes
            </button>
          </form>

          <div className="lg:col-span-2 bg-white rounded-2xl border border-slate-200 p-5">
            <h3 className="text-sm font-bold text-slate-900 mb-3">Personal Donation History</h3>
            {history.length === 0 ? (
              <p className="text-xs text-slate-500">No donations recorded yet.</p>
            ) : (
              <div className="overflow-x-auto">
                <table className="w-full text-xs text-left">
                  <thead className="text-slate-500 uppercase border-b border-slate-200">
                    <tr>
                      <th className="py-2 pr-3">Donation #</th>
                      <th className="py-2 pr-3">Bank</th>
                      <th className="py-2 pr-3">Volume</th>
                      <th className="py-2 pr-3">Date</th>
                      <th className="py-2">Status</th>
                    </tr>
                  </thead>
                  <tbody>
                    {history.map((h) => (
                      <tr key={h.id} className="border-b border-slate-100">
                        <td className="py-2 pr-3 font-semibold">{h.donation_number}</td>
                        <td className="py-2 pr-3">{h.blood_bank_name}</td>
                        <td className="py-2 pr-3">{h.volume_ml} mL</td>
                        <td className="py-2 pr-3">{formatDateTime(h.collection_date)}</td>
                        <td className="py-2"><Badge variant={h.status === "CLEARED" ? "success" : "warning"}>{h.status}</Badge></td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </div>
        </div>
      )}

      {activeTab === "appointments" && (
        <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
          <form onSubmit={handleBookAppointment} className="bg-white rounded-2xl border border-slate-200 p-5 space-y-3">
            <h3 className="text-sm font-bold text-slate-900">Request Donation Appointment</h3>
            <select
              required
              value={apptForm.blood_bank}
              onChange={(e) => setApptForm({ ...apptForm, blood_bank: e.target.value })}
              className="w-full px-3 py-2 text-sm border border-slate-300 rounded-lg"
            >
              <option value="">Select Blood Bank</option>
              {banks.map((b) => <option key={b.id} value={b.id}>{b.name}</option>)}
            </select>
            <select
              value={apptForm.camp}
              onChange={(e) => setApptForm({ ...apptForm, camp: e.target.value })}
              className="w-full px-3 py-2 text-sm border border-slate-300 rounded-lg"
            >
              <option value="">Walk-in at Blood Bank (Optional Camp)</option>
              {camps.map((c) => <option key={c.id} value={c.id}>{c.camp_name}</option>)}
            </select>
            <input
              type="date"
              required
              value={apptForm.scheduled_date}
              onChange={(e) => setApptForm({ ...apptForm, scheduled_date: e.target.value })}
              className="w-full px-3 py-2 text-sm border border-slate-300 rounded-lg"
            />
            <select
              value={apptForm.preferred_slot}
              onChange={(e) => setApptForm({ ...apptForm, preferred_slot: e.target.value })}
              className="w-full px-3 py-2 text-sm border border-slate-300 rounded-lg"
            >
              <option value="09:00-11:00">09:00 - 11:00</option>
              <option value="11:00-13:00">11:00 - 13:00</option>
              <option value="14:00-16:00">14:00 - 16:00</option>
              <option value="16:00-18:00">16:00 - 18:00</option>
            </select>
            <textarea
              placeholder="Optional note"
              value={apptForm.notes}
              onChange={(e) => setApptForm({ ...apptForm, notes: e.target.value })}
              className="w-full px-3 py-2 text-sm border border-slate-300 rounded-lg"
            />
            <button type="submit" className="w-full py-2 bg-rose-600 hover:bg-rose-700 text-white text-xs font-semibold rounded-lg">
              Submit Appointment Request
            </button>
          </form>

          <div className="lg:col-span-2 bg-white rounded-2xl border border-slate-200 p-5 space-y-4">
            <h3 className="text-sm font-bold text-slate-900">My Appointments</h3>
            {appointments.length === 0 ? (
              <p className="text-xs text-slate-500">No appointments booked yet.</p>
            ) : (
              <div className="space-y-2">
                {appointments.map((a) => (
                  <div key={a.id} className="p-3 border border-slate-200 rounded-xl flex items-center justify-between gap-3">
                    <div className="text-xs">
                      <div className="font-bold text-slate-900">{a.blood_bank_name} — {a.scheduled_date} ({a.preferred_slot})</div>
                      <div className="text-slate-500">{a.camp_name || "Blood Bank Center"} {a.rejection_reason ? `• ${a.rejection_reason}` : ""}</div>
                    </div>
                    <div className="flex items-center gap-2">
                      <Badge variant={a.status === "CONFIRMED" ? "success" : a.status === "REJECTED" ? "danger" : "info"}>
                        {a.status}
                      </Badge>
                      {["REQUESTED", "CONFIRMED"].includes(a.status) && (
                        <button
                          onClick={() => handleCancelAppointment(a.id)}
                          className="px-2.5 py-1 text-xs border border-slate-300 rounded-lg hover:bg-slate-50"
                        >
                          Cancel
                        </button>
                      )}
                    </div>
                  </div>
                ))}
              </div>
            )}
          </div>
        </div>
      )}

      {activeTab === "screenings" && (
        <div className="bg-white rounded-2xl border border-slate-200 p-5">
          <h3 className="text-sm font-bold text-slate-900 mb-3">My Health Screening Vitals</h3>
          {screenings.length === 0 ? (
            <p className="text-xs text-slate-500">No pre-donation screenings recorded yet.</p>
          ) : (
            <div className="overflow-x-auto">
              <table className="w-full text-xs text-left">
                <thead className="text-slate-500 uppercase border-b border-slate-200">
                  <tr>
                    <th className="py-2 pr-3">Date</th>
                    <th className="py-2 pr-3">Weight (kg)</th>
                    <th className="py-2 pr-3">Hemoglobin</th>
                    <th className="py-2 pr-3">BP</th>
                    <th className="py-2 pr-3">Pulse</th>
                    <th className="py-2">Outcome</th>
                  </tr>
                </thead>
                <tbody>
                  {screenings.map((s) => (
                    <tr key={s.id} className="border-b border-slate-100">
                      <td className="py-2 pr-3">{formatDateTime(s.screening_date)}</td>
                      <td className="py-2 pr-3">{s.weight_kg}</td>
                      <td className="py-2 pr-3">{s.hemoglobin_g_dl} g/dL</td>
                      <td className="py-2 pr-3">{s.systolic_bp}/{s.diastolic_bp}</td>
                      <td className="py-2 pr-3">{s.pulse_rate} bpm</td>
                      <td className="py-2"><Badge variant={s.is_eligible ? "success" : "danger"}>{s.is_eligible ? "Eligible" : "Deferred"}</Badge></td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </div>
      )}

      {activeTab === "notifications" && (
        <div className="bg-white rounded-2xl border border-slate-200 p-5 space-y-2">
          <h3 className="text-sm font-bold text-slate-900 mb-2">Personal Notifications</h3>
          {notifications.length === 0 ? (
            <p className="text-xs text-slate-500">No notifications yet.</p>
          ) : (
            notifications.map((n) => (
              <div key={n.id} className="p-3 border border-slate-200 rounded-xl">
                <div className="flex items-center justify-between gap-2">
                  <span className="text-xs font-bold text-slate-900">{n.title}</span>
                  <Badge variant="info">{n.delivery_status}</Badge>
                </div>
                <p className="text-xs text-slate-600 mt-1">{n.message}</p>
                <p className="text-[11px] text-slate-400 mt-1">{formatDateTime(n.created_at)}</p>
              </div>
            ))
          )}
        </div>
      )}
    </div>
  );
};
