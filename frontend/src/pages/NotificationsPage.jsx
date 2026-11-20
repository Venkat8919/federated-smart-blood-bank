import React, { useState, useEffect } from "react";
import { Link } from "react-router-dom";
import {
  Bell,
  AlertTriangle,
  AlertCircle,
  Info,
  CheckCircle2,
  Clock,
  ArrowRight
} from "lucide-react";
import { getNotifications, resolveNotification } from "../api/notifications";
import { SearchFilterBar } from "../components/common/SearchFilterBar";
import { LoadingSpinner } from "../components/common/LoadingSpinner";
import { EmptyState } from "../components/common/EmptyState";
import { Badge } from "../components/common/Badge";
import { formatDateTime } from "../utils/formatters";

export const NotificationsPage = () => {
  const [notifications, setNotifications] = useState([]);
  const [loading, setLoading] = useState(true);
  const [searchQuery, setSearchQuery] = useState("");
  const [severityFilter, setSeverityFilter] = useState("ALL");
  const [statusFilter, setStatusFilter] = useState("ALL");

  const loadNotifications = async () => {
    setLoading(true);
    try {
      const data = await getNotifications();
      setNotifications(data);
    } catch (err) {
      console.error(err);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    loadNotifications();
  }, []);

  const handleResolve = async (id) => {
    try {
      await resolveNotification(id);
      setNotifications(
        notifications.map((n) =>
          n.id === id ? { ...n, is_resolved: true } : n
        )
      );
    } catch (err) {
      console.error("Failed to resolve alert", err);
    }
  };

  const filtered = notifications.filter((n) => {
    const q = searchQuery.toLowerCase();
    const matchesSearch =
      n.title?.toLowerCase().includes(q) || n.message?.toLowerCase().includes(q);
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
      {/* Header */}
      <div>
        <h1 className="text-2xl font-black tracking-tight text-slate-900">
          Clinical Alerts & System Notifications
        </h1>
        <p className="text-sm text-slate-500 mt-1">
          Real-time shortage warnings, expiring component chronometers & transfer dispatches.
        </p>
      </div>

      {/* Filter and Search */}
      <SearchFilterBar
        searchQuery={searchQuery}
        onSearchChange={setSearchQuery}
        searchPlaceholder="Search notifications by keyword..."
        filters={[
          {
            value: severityFilter,
            onChange: setSeverityFilter,
            options: [
              { label: "All Severities", value: "ALL" },
              { label: "Critical Shortage", value: "CRITICAL" },
              { label: "Warning / Expiry", value: "WARNING" },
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
        <LoadingSpinner message="Querying regional alert stream..." />
      ) : filtered.length === 0 ? (
        <EmptyState
          title="No alerts found"
          description="There are currently no active alerts matching your criteria."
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
                    <div className="flex items-center gap-2">
                      <h4 className="text-sm font-bold text-slate-900">
                        {item.title}
                      </h4>
                      <Badge variant={isCritical ? "danger" : isWarning ? "warning" : "info"}>
                        {item.severity}
                      </Badge>
                    </div>

                    <p className="text-xs text-slate-600 mt-1">
                      {item.message}
                    </p>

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
                      className="px-3 py-1.5 bg-white hover:bg-slate-100 text-slate-700 text-xs font-semibold rounded-lg border border-slate-300 transition"
                    >
                      Acknowledge & Resolve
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
    </div>
  );
};
