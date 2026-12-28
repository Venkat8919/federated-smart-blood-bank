import React, { createContext, useCallback, useContext, useMemo, useRef, useState } from "react";
import { AlertCircle, AlertTriangle, CheckCircle2, Info, X } from "lucide-react";

const ToastContext = createContext(null);

const TOAST_STYLES = {
  success: {
    container: "bg-emerald-50 border-emerald-200 text-emerald-900",
    icon: CheckCircle2,
    iconClass: "text-emerald-600",
    role: "status",
  },
  error: {
    container: "bg-rose-50 border-rose-200 text-rose-900",
    icon: AlertCircle,
    iconClass: "text-rose-600",
    role: "alert",
  },
  warning: {
    container: "bg-amber-50 border-amber-200 text-amber-900",
    icon: AlertTriangle,
    iconClass: "text-amber-600",
    role: "status",
  },
  info: {
    container: "bg-sky-50 border-sky-200 text-sky-900",
    icon: Info,
    iconClass: "text-sky-600",
    role: "status",
  },
};

export const ToastProvider = ({ children }) => {
  const [toasts, setToasts] = useState([]);
  const timersRef = useRef(new Map());
  const nextIdRef = useRef(1);

  const dismissToast = useCallback((id) => {
    const timer = timersRef.current.get(id);
    if (timer) {
      clearTimeout(timer);
      timersRef.current.delete(id);
    }
    setToasts((prev) => prev.filter((t) => t.id !== id));
  }, []);

  const showToast = useCallback(
    (message, type = "info", durationMs = 4500) => {
      const normalizedMsg = String(message || "").trim();
      if (!normalizedMsg) return null;
      const safeType = TOAST_STYLES[type] ? type : "info";
      let createdId = null;

      setToasts((prev) => {
        // Deduplicate identical active notifications
        if (prev.some((t) => t.type === safeType && t.message === normalizedMsg)) {
          return prev;
        }
        const id = nextIdRef.current++;
        createdId = id;
        const next = [...prev, { id, type: safeType, message: normalizedMsg }];
        return next.slice(-5); // Cap visible queue to 5 items
      });

      if (createdId !== null && durationMs > 0) {
        const timer = setTimeout(() => {
          dismissToast(createdId);
        }, durationMs);
        timersRef.current.set(createdId, timer);
      }

      return createdId;
    },
    [dismissToast]
  );

  const value = useMemo(
    () => ({
      showToast,
      dismissToast,
      success: (msg, duration) => showToast(msg, "success", duration),
      error: (msg, duration) => showToast(msg, "error", duration ?? 6000),
      warning: (msg, duration) => showToast(msg, "warning", duration),
      info: (msg, duration) => showToast(msg, "info", duration),
    }),
    [showToast, dismissToast]
  );

  return (
    <ToastContext.Provider value={value}>
      {children}
      {/* Global toast stack */}
      <div
        aria-live="polite"
        aria-atomic="false"
        className="fixed bottom-4 right-4 z-50 flex flex-col gap-2 w-full max-w-sm pointer-events-none px-4 sm:px-0"
      >
        {toasts.map((toast) => {
          const style = TOAST_STYLES[toast.type] || TOAST_STYLES.info;
          const Icon = style.icon;
          return (
            <div
              key={toast.id}
              role={style.role}
              className={`pointer-events-auto flex items-start gap-2.5 p-3.5 rounded-xl border shadow-lg text-xs font-medium transition-all ${style.container}`}
            >
              <Icon className={`w-4 h-4 shrink-0 mt-0.5 ${style.iconClass}`} />
              <span className="flex-1 leading-relaxed">{toast.message}</span>
              <button
                type="button"
                onClick={() => dismissToast(toast.id)}
                aria-label="Dismiss notification"
                className="p-0.5 rounded-md opacity-60 hover:opacity-100 hover:bg-black/5 transition cursor-pointer shrink-0"
              >
                <X className="w-3.5 h-3.5" />
              </button>
            </div>
          );
        })}
      </div>
    </ToastContext.Provider>
  );
};

const NOOP_TOAST = {
  showToast: () => null,
  dismissToast: () => {},
  success: () => null,
  error: () => null,
  warning: () => null,
  info: () => null,
};

export const useToast = () => {
  const ctx = useContext(ToastContext);
  // Safe fallback for isolated unit tests rendered without ToastProvider
  return ctx || NOOP_TOAST;
};
