import React, { useState, useEffect, useCallback } from "react";
import { FileBarChart2, Download, RefreshCw } from "lucide-react";
import { getOperationalReport, downloadOperationalReportCsv } from "../api/ai";
import { useAuth } from "../context/AuthContext";
import { LoadingSpinner } from "../components/common/LoadingSpinner";
import { ErrorAlert } from "../components/common/ErrorAlert";
import { EmptyState } from "../components/common/EmptyState";

const ALL_REPORTS = [
  { key: "inventory", label: "Blood Inventory" },
  { key: "donations", label: "Blood Donations" },
  { key: "donors", label: "Donor Activity" },
  { key: "requisitions", label: "Hospital Requisitions" },
  { key: "transfers", label: "Inter-Bank Transfers" },
  { key: "wastage", label: "Wastage & Discards" },
  { key: "expired", label: "Expired Units" },
  { key: "forecasts", label: "Demand Forecasts" },
  { key: "federated", label: "Federated Learning" },
];

export const ReportsPage = () => {
  const { user } = useAuth();
  const isHospital = ["HOSPITAL_STAFF", "HOSPITAL_USER"].includes(user?.role);
  const availableTabs = isHospital
    ? ALL_REPORTS.filter((r) => r.key === "requisitions")
    : ALL_REPORTS;

  const [reportType, setReportType] = useState(availableTabs[0].key);
  const [report, setReport] = useState(null);
  const [loading, setLoading] = useState(true);
  const [downloading, setDownloading] = useState(false);
  const [error, setError] = useState(null);

  const loadReport = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const data = await getOperationalReport(reportType);
      setReport(data);
    } catch (err) {
      setError(err.message || "Failed to load operational report.");
    } finally {
      setLoading(false);
    }
  }, [reportType]);

  useEffect(() => {
    loadReport();
  }, [loadReport]);

  const handleDownload = async () => {
    setDownloading(true);
    setError(null);
    try {
      await downloadOperationalReportCsv(reportType);
    } catch (err) {
      setError(err.message || "Failed to export CSV.");
    } finally {
      setDownloading(false);
    }
  };

  return (
    <div className="space-y-6">
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-black text-slate-900 flex items-center gap-2">
            <FileBarChart2 className="w-6 h-6 text-rose-600" /> Operational Reports & Exports
          </h1>
          <p className="text-sm text-slate-500 mt-1">
            Live RBAC- and tenant-scoped PostgreSQL reports with RFC-4180 CSV downloads.
          </p>
        </div>
        <div className="flex gap-2">
          <button onClick={loadReport} className="inline-flex items-center gap-2 px-3 py-2 bg-white border border-slate-300 text-xs font-semibold rounded-lg hover:bg-slate-50">
            <RefreshCw className="w-3.5 h-3.5" /> Refresh
          </button>
          <button
            onClick={handleDownload}
            disabled={downloading}
            className="inline-flex items-center gap-2 px-3 py-2 bg-rose-600 hover:bg-rose-700 text-white text-xs font-semibold rounded-lg disabled:opacity-50"
          >
            <Download className="w-3.5 h-3.5" /> {downloading ? "Exporting..." : "Export CSV"}
          </button>
        </div>
      </div>

      <ErrorAlert message={error} onDismiss={() => setError(null)} />

      <div className="flex flex-wrap gap-2">
        {availableTabs.map((t) => (
          <button
            key={t.key}
            onClick={() => setReportType(t.key)}
            className={`px-3 py-1.5 rounded-lg text-xs font-semibold transition ${
              reportType === t.key ? "bg-slate-900 text-white" : "bg-white text-slate-700 border border-slate-200 hover:bg-slate-50"
            }`}
          >
            {t.label}
          </button>
        ))}
      </div>

      {loading ? (
        <LoadingSpinner message={`Generating ${reportType} report...`} />
      ) : !report || report.rows.length === 0 ? (
        <EmptyState
          title={`No rows in ${report?.title || reportType}`}
          description={`Scope: ${report?.scoped_blood_bank || "Current facility"}. No matching database records exist yet.`}
        />
      ) : (
        <div className="bg-white rounded-2xl border border-slate-200 overflow-hidden">
          <div className="p-4 border-b border-slate-100 flex flex-wrap items-center justify-between gap-2 text-xs">
            <span className="font-bold text-slate-900">{report.title}</span>
            <span className="text-slate-500">
              {report.row_count} rows • Scope: {report.scoped_blood_bank}
            </span>
          </div>
          <div className="overflow-x-auto">
            <table className="w-full text-xs text-left">
              <thead className="bg-slate-50 text-slate-500 uppercase border-b border-slate-200">
                <tr>
                  {report.columns.map((c) => (
                    <th key={c} className="px-3 py-2 whitespace-nowrap">{c.replaceAll("_", " ")}</th>
                  ))}
                </tr>
              </thead>
              <tbody>
                {report.rows.map((row, idx) => (
                  <tr key={idx} className="border-b border-slate-100">
                    {report.columns.map((c) => (
                      <td key={c} className="px-3 py-2 whitespace-nowrap text-slate-700">
                        {String(row[c] ?? "")}
                      </td>
                    ))}
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      )}
    </div>
  );
};
