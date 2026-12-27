import React from "react";
import { AlertCircle, X } from "lucide-react";

export const ErrorAlert = ({ message, onDismiss, title = "Error Encountered" }) => {
  if (!message) return null;

  return (
    <div
      role="alert"
      className="p-4 mb-4 rounded-xl bg-rose-50 border border-rose-200 text-rose-800 flex items-start justify-between"
    >
      <div className="flex items-start gap-3">
        <AlertCircle className="w-5 h-5 text-rose-600 shrink-0 mt-0.5" />
        <div>
          <h4 className="text-sm font-semibold text-rose-900">{title}</h4>
          <p className="text-sm mt-0.5 text-rose-700">{message}</p>
        </div>
      </div>
      {onDismiss && (
        <button
          onClick={onDismiss}
          className="text-rose-400 hover:text-rose-600 transition p-1"
          aria-label="Dismiss error"
        >
          <X className="w-4 h-4" />
        </button>
      )}
    </div>
  );
};
