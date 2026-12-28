import React, { useState, useEffect, useCallback } from "react";
import { Link } from "react-router-dom";
import {
  AlertTriangle,
  AlertCircle,
  Info,
  CheckCircle2,
  Clock,
  RefreshCw,
  ArrowRight
} from "lucide-react";
import {
  getNotifications,
  resolveNotification,
  getUserNotifications,
  getNotificationChannelStatus,
  markUserNotificationRead,
  markAllUserNotificationsRead
} from "../api/notifications";
import { useAuth } from "../context/AuthContext";
import { useToast } from "../context/ToastContext";
import { SearchFilterBar } from "../components/common/SearchFilterBar";
import { LoadingSpinner } from "../components/common/LoadingSpinner";
import { EmptyState } from "../components/common/EmptyState";
import { ErrorAlert } from "../components/common/ErrorAlert";
import { Badge } from "../components/common/Badge";
import { formatDateTime } from "../utils/formatters";

export const NotificationsPage = () => {
  const { user } = useAuth();
  const toast = useToast();
  const isBankOperator = [
    "SYSTEM_ADMIN",
    "SUPER_ADMIN",
    "BANK_ADMIN",
    "BANK_STAFF",
    "LAB_TECH"
  ].includes(user?.role);

  const [tab, setTab] = useState(isBankOperator ? "alerts" : "inbox");
  const [notifications, setNotifications] = useState([]);
  const [personalNotes, setPersonalNotes] = useState([]);
  const [channelStatus, setChannelStatus] = useState(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState(null);
  const [resolvingId, setResolvingId] = useState(null);
  const [searchQuery, setSearchQuery] = useState("");
  const [severityFilter, setSeverityFilter] = useState("ALL");
  const [statusFilter, setStatusFilter] = useState("ALL");

  const loadNotifications = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const promises = [
        getUserNotifications(),
        getNotificationChannelStatus().catch(() => null)
      ];
      if (isBankOperator) {
        promises.push(getNotifications());
      }
      const [inboxData, chStatus, alertsData] = await Promise.all(promises);
      setPersonalNotes(inboxData);
      setChannelStatus(chStatus);
      if (alertsData) setNotifications(alertsData);
    } catch (err) {
      setError(err.message || "Failed to load notifications.");
    } finally {
      setLoading(false);
    }
  }, [isBankOperator]);

  const getRelatedRoute = (note) => {
    const type = note?.related_object_type;
    if (!type) return null;
    if (type === "BloodRequisition") return "/requests";
    if (type === "BloodTransfer" || type === "TransferDispatch") return isBankOperator ? "/transfers" : null;
    if (type === "StorageUnit") return isBankOperator ? "/storage" : null;
    if (type === "DonationAppointment" || type === "Donor" || type === "HealthScreening") {
      return isBankOperator ? "/donors" : "/donor-portal";
    }
    if (type === "CustomUser") return isBankOperator ? "/profile" : "/profile";
    return null;
  };

  const handleMarkRead = async (id) => {
    try {
      const updated = await markUserNotificationRead(id);
      setPersonalNotes((prev) => prev.map((n) => (n.id === id ? updated : n)));
      window.dispatchEvent(new Event("notifications:updated"));
    } catch (err) {
      setError(err.message || "Failed to mark notification read.");
    }
  };

  const handleMarkAllRead = async () => {
    try {
      await markAllUserNotificationsRead();
      setPersonalNotes((prev) => prev.map((n) => ({ ...n, is_read: true })));
      window.dispatchEvent(new Event("notifications:updated"));
      toast.success("All personal notifications marked as read.");
    } catch (err) {
      const msg = err.message || "Failed to mark all notifications read.";
      setError(msg);
      toast.error(msg);
    }
  };

  useEffect(() => {
    loadNotifications();
  }, [loadNotifications]);

  const handleResolve = async (id) => {
    setResolvingId(id);
    setError(null);
    try {
      const updated = await resolveNotification(id);
      setNotifications((prev) =>
        prev.map((n) => (n.id === id ? { ...n, ...updated, is_resolved: true } : n))
      );
    } catch (err) {
      setError(err.message || "Failed to resolve alert.");
    } finally {
      setResolvingId(null);
    }
  };

  const filtered = notifications.filter((n) => {
    const q = searchQuery.toLowerCase();
    const matchesSearch =
      n.title?.toLowerCase().includes(q) ||
      n.message?.toLowerCase().includes(q) ||
      n.blood_bank_name?.toLowerCase().includes(q);
    const matchesSeverity =
      severityFilter === "ALL" || n.severity === severityFilter;
    const matchesStatus =
      statusFilter === "ALL"
        ? true
        : statusFilter === "ACTIVE"
        ? !n.is_resolved
        : n.is_resolved;

    return matchesSearch && matchesSeverity && matchesStatus;
  });

  return (
    <div className="space-y-6">
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-black tracking-tight text-slate-900">
            Clinical Alerts & System Notifications
          </h1>
          <p className="text-sm text-slate-500 mt-1">
            Live shortage warnings, expiry alerts, cold-chain breaches & transfer notifications from PostgreSQL.
          </p>
        </div>
        <button
          onClick={loadNotifications}
          className="inline-flex items-center gap-2 px-3 py-2 bg-white hover:bg-slate-50 text-slate-700 text-xs font-semibold rounded-lg border border-slate-300 transition"
        >
          <RefreshCw className="w-3.5 h-3.5" />
          Refresh Alerts
        </button>
      </div>

      <ErrorAlert message={error} onDismiss={() => setError(null)} />

      <div className="flex flex-wrap items-center justify-between gap-3 border-b border-slate-200 pb-2">
        <div className="flex gap-2">
          {isBankOperator && (
            <button
              onClick={() => setTab("alerts")}
              className={`px-3 py-1.5 rounded-lg text-xs font-semibold ${
                tab === "alerts" ? "bg-rose-600 text-white" : "bg-white border border-slate-200 text-slate-700"
              }`}
            >
              Bank System Alerts ({notifications.filter((n) => !n.is_resolved).length} active)
            </button>
          )}
          <button
            onClick={() => setTab("inbox")}
            className={`px-3 py-1.5 rounded-lg text-xs font-semibold ${
              tab === "inbox" ? "bg-rose-600 text-white" : "bg-white border border-slate-200 text-slate-700"
            }`}
          >
            Personal Inbox ({personalNotes.filter((n) => !n.is_read).length} unread)
          </button>
        </div>
        {channelStatus && (
          <span className="text-[11px] font-medium text-slate-500">
            Delivery mode: <strong className="text-slate-800">{channelStatus.default_mode}</strong>
            {" "}(Email: {channelStatus.email_enabled ? "ON" : "OFF"}, SMS: {channelStatus.sms_enabled ? "ON" : "OFF"})
          </span>
        )}
      </div>

      {tab === "inbox" ? (
        <div className="space-y-3">
          {personalNotes.some((n) => !n.is_read) && (
            <div className="flex justify-end">
              <button
                onClick={handleMarkAllRead}
                className="px-3 py-1.5 bg-slate-900 text-white text-xs font-semibold rounded-lg"
              >
                Mark All Read
              </button>
            </div>
          )}
          {loading ? (
            <LoadingSpinner message="Loading personal notifications..." />
          ) : personalNotes.length === 0 ? (
            <EmptyState
              title="Inbox empty"
              description="You have no personal notifications right now."
            />
          ) : (
            personalNotes.map((n) => (
              <div
                key={n.id}
                className={`p-4 rounded-2xl border flex flex-col sm:flex-row sm:items-center justify-between gap-3 ${
                  n.is_read ? "bg-slate-50 border-slate-200 opacity-80" : "bg-white border-rose-200"
                }`}
              >
                <div>
                  <div className="flex flex-wrap items-center gap-2">
                    <span className="text-sm font-bold text-slate-900">{n.title}</span>
                    <Badge variant={n.severity === "CRITICAL" ? "danger" : n.severity === "WARNING" ? "warning" : "info"}>
                      {n.category_display || n.category}
                    </Badge>
                    <span className="text-[10px] font-mono text-slate-500">{n.delivery_status}</span>
                  </div>
                  <p className="text-xs text-slate-600 mt-1">{n.message}</p>
                  <p className="text-[11px] text-slate-400 mt-1">{formatDateTime(n.created_at)}</p>
                </div>
                <div className="flex items-center gap-2 shrink-0">
                  {getRelatedRoute(n) && (
                    <Link
                      to={getRelatedRoute(n)}
                      className="inline-flex items-center gap-1 px-3 py-1.5 text-xs font-semibold text-rose-700 bg-rose-50 border border-rose-200 rounded-lg hover:bg-rose-100 transition"
                    >
                      Open
                      <ArrowRight className="w-3 h-3" />
                    </Link>
                  )}
                  {!n.is_read && (
                    <button
                      onClick={() => handleMarkRead(n.id)}
                      className="px-3 py-1.5 text-xs font-semibold border border-slate-300 rounded-lg hover:bg-slate-100 transition cursor-pointer"
                    >
                      Mark Read
                    </button>
                  )}
                </div>
              </div>
            ))
          )}
        </div>
      ) : (
        <>

      <SearchFilterBar
        searchQuery={searchQuery}
        onSearchChange={setSearchQuery}
        searchPlaceholder="Search alerts by title, message, or blood bank..."
        filters={[
          {
            value: severityFilter,
            onChange: setSeverityFilter,
            options: [
              { label: "All Severities", value: "ALL" },
              { label: "Critical", value: "CRITICAL" },
              { label: "Warning", value: "WARNING" },
              { label: "Informational", value: "INFO" }
            ]
          },
          {
            value: statusFilter,
            onChange: setStatusFilter,
            options: [
              { label: "All Statuses", value: "ALL" },
              { label: "Active Unresolved", value: "ACTIVE" },
              { label: "Resolved", value: "RESOLVED" }
            ]
          }
        ]}
        onReset={() => {
          setSearchQuery("");
          setSeverityFilter("ALL");
          setStatusFilter("ALL");
        }}
      />

      {loading ? (
        <LoadingSpinner message="Querying live alert stream..." />
      ) : filtered.length === 0 ? (
        <EmptyState
          title="No alerts found"
          description="There are currently no system alerts matching your criteria."
        />
      ) : (
        <div className="space-y-3">
          {filtered.map((item) => {
            const isCritical = item.severity === "CRITICAL";
            const isWarning = item.severity === "WARNING";

            return (
              <div
                key={item.id}
                className={`p-4 rounded-2xl border transition flex flex-col sm:flex-row sm:items-center justify-between gap-4 ${
                  item.is_resolved
                    ? "bg-slate-50/60 border-slate-200 opacity-75"
                    : isCritical
                    ? "bg-rose-50/70 border-rose-300 ring-1 ring-rose-200"
                    : isWarning
                    ? "bg-amber-50/70 border-amber-300"
                    : "bg-white border-slate-200"
                }`}
              >
                <div className="flex items-start gap-3">
                  <div
                    className={`p-2 rounded-xl mt-0.5 shrink-0 ${
                      isCritical
                        ? "bg-rose-600 text-white"
                        : isWarning
                        ? "bg-amber-600 text-white"
                        : "bg-sky-600 text-white"
                    }`}
                  >
                    {isCritical ? (
                      <AlertTriangle className="w-5 h-5" />
                    ) : isWarning ? (
                      <AlertCircle className="w-5 h-5" />
                    ) : (
                      <Info className="w-5 h-5" />
                    )}
                  </div>

                  <div>
                    <div className="flex flex-wrap items-center gap-2">
                      <h4 className="text-sm font-bold text-slate-900">{item.title}</h4>
                      <Badge variant={isCritical ? "danger" : isWarning ? "warning" : "info"}>
                        {item.severity_display || item.severity}
                      </Badge>
                      {item.blood_bank_name && (
                        <span className="text-[11px] font-medium text-slate-500">
                          {item.blood_bank_name}
                        </span>
                      )}
                    </div>

                    <p className="text-xs text-slate-600 mt-1">{item.message}</p>

                    <div className="flex items-center gap-4 text-[11px] text-slate-400 mt-2">
                      <span className="flex items-center gap-1">
                        <Clock className="w-3.5 h-3.5" />
                        {formatDateTime(item.created_at)}
                      </span>
                    </div>
                  </div>
                </div>

                <div className="flex items-center gap-2 shrink-0 sm:self-center">
                  {isCritical && !item.is_resolved && (
                    <Link
                      to="/sharing"
                      className="px-3 py-1.5 bg-rose-600 hover:bg-rose-700 text-white text-xs font-bold rounded-lg transition"
                    >
                      Mitigate Shortage
                    </Link>
                  )}

                  {!item.is_resolved ? (
                    <button
                      onClick={() => handleResolve(item.id)}
                      disabled={resolvingId === item.id}
                      className="px-3 py-1.5 bg-white hover:bg-slate-100 text-slate-700 text-xs font-semibold rounded-lg border border-slate-300 transition disabled:opacity-50"
                    >
                      {resolvingId === item.id ? "Resolving..." : "Acknowledge & Resolve"}
                    </button>
                  ) : (
                    <span className="inline-flex items-center gap-1 text-xs font-bold text-emerald-700 bg-emerald-50 px-2.5 py-1 rounded-md border border-emerald-200">
                      <CheckCircle2 className="w-3.5 h-3.5" />
                      Resolved
                    </span>
                  )}
                </div>
              </div>
            );
          })}
        </div>
      )}
        </>
      )}
    </div>
  );
};
