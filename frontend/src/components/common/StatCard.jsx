import React from "react";

export const StatCard = ({
  title,
  value,
  icon: Icon,
  trend,
  trendType = "neutral",
  subtext,
  color = "rose",
  onClick
}) => {
  const colorThemes = {
    rose: {
      bg: "bg-rose-50",
      text: "text-rose-600",
      border: "border-rose-100",
      hover: "hover:border-rose-200"
    },
    emerald: {
      bg: "bg-emerald-50",
      text: "text-emerald-600",
      border: "border-emerald-100",
      hover: "hover:border-emerald-200"
    },
    sky: {
      bg: "bg-sky-50",
      text: "text-sky-600",
      border: "border-sky-100",
      hover: "hover:border-sky-200"
    },
    amber: {
      bg: "bg-amber-50",
      text: "text-amber-600",
      border: "border-amber-100",
      hover: "hover:border-amber-200"
    },
    indigo: {
      bg: "bg-indigo-50",
      text: "text-indigo-600",
      border: "border-indigo-100",
      hover: "hover:border-indigo-200"
    },
    slate: {
      bg: "bg-slate-100",
      text: "text-slate-700",
      border: "border-slate-200",
      hover: "hover:border-slate-300"
    }
  };

  const theme = colorThemes[color] || colorThemes.rose;

  const trendStyles = {
    positive: "text-emerald-700 bg-emerald-50 border-emerald-200",
    negative: "text-rose-700 bg-rose-50 border-rose-200",
    warning: "text-amber-700 bg-amber-50 border-amber-200",
    neutral: "text-slate-600 bg-slate-50 border-slate-200"
  };

  const handleKeyDown = (e) => {
    if (onClick && (e.key === "Enter" || e.key === " ")) {
      e.preventDefault();
      onClick();
    }
  };

  return (
    <div
      onClick={onClick}
      onKeyDown={handleKeyDown}
      role={onClick ? "button" : undefined}
      tabIndex={onClick ? 0 : undefined}
      className={`bg-white rounded-xl p-5 border border-slate-200 shadow-xs transition-all duration-150 ${
        onClick
          ? `cursor-pointer hover:shadow-md ${theme.hover} focus:outline-hidden focus:ring-2 focus:ring-rose-500/30`
          : "hover:border-slate-300/80"
      }`}
    >
      <div className="flex items-center justify-between gap-2">
        <p className="text-sm font-medium text-slate-500 truncate">{title}</p>
        {Icon && (
          <div className={`p-2.5 rounded-lg shrink-0 ${theme.bg} ${theme.text}`}>
            <Icon className="w-5 h-5" />
          </div>
        )}
      </div>

      <div className="mt-3 flex items-baseline justify-between gap-2">
        <h3 className="text-2xl font-bold tracking-tight text-slate-900 tabular-nums">{value}</h3>
        {trend && (
          <span
            className={`text-xs font-semibold px-2 py-0.5 rounded-full border shrink-0 ${
              trendStyles[trendType] || trendStyles.neutral
            }`}
          >
            {trend}
          </span>
        )}
      </div>

      {subtext && <p className="mt-2 text-xs text-slate-500 leading-relaxed">{subtext}</p>}
    </div>
  );
};
