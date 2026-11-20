import React from "react";
import { getStatusBadgeClass, getUrgencyBadgeClass } from "../../utils/formatters";

export const Badge = ({
  children,
  variant = "default",
  status = null,
  urgency = null,
  size = "md",
  className = ""
}) => {
  let colorClass = "bg-slate-100 text-slate-700 border-slate-200";

  if (status) {
    colorClass = getStatusBadgeClass(status);
  } else if (urgency) {
    colorClass = getUrgencyBadgeClass(urgency);
  } else {
    switch (variant) {
      case "danger":
      case "critical":
        colorClass = "bg-rose-50 text-rose-700 border-rose-200";
        break;
      case "warning":
        colorClass = "bg-amber-50 text-amber-700 border-amber-200";
        break;
      case "success":
        colorClass = "bg-emerald-50 text-emerald-700 border-emerald-200";
        break;
      case "info":
        colorClass = "bg-sky-50 text-sky-700 border-sky-200";
        break;
      case "purple":
        colorClass = "bg-purple-50 text-purple-700 border-purple-200";
        break;
      default:
        colorClass = "bg-slate-100 text-slate-700 border-slate-200";
    }
  }

  const sizeClass = size === "sm" ? "px-2 py-0.5 text-xs" : "px-2.5 py-1 text-xs";

  return (
    <span
      className={`inline-flex items-center font-medium border rounded-full ${sizeClass} ${colorClass} ${className}`}
    >
      {children}
    </span>
  );
};
