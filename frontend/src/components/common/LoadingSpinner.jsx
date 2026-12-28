import React from "react";
import { Loader2 } from "lucide-react";

export const LoadingSpinner = ({ message = "Loading data...", size = "md", fullHeight = false }) => {
  const sizeClasses = {
    sm: "w-5 h-5",
    md: "w-8 h-8",
    lg: "w-12 h-12"
  };

  return (
    <div
      role="status"
      aria-live="polite"
      className={`flex flex-col items-center justify-center p-8 ${
        fullHeight ? "min-h-[50vh]" : ""
      }`}
    >
      <Loader2 className={`${sizeClasses[size]} animate-spin text-rose-600 mb-3`} />
      {message && <p className="text-sm font-medium text-slate-500 animate-pulse">{message}</p>}
    </div>
  );
};
