import React, { useRef, useState } from "react";
import { Eye, EyeOff, Lock } from "lucide-react";

const evaluateStrength = (value) => {
  if (!value) return { score: 0, label: "", barClass: "bg-slate-200", textClass: "text-slate-400" };
  let score = 0;
  if (value.length >= 8) score += 1;
  if (/[a-z]/.test(value) && /[A-Z]/.test(value)) score += 1;
  if (/\d/.test(value)) score += 1;
  if (/[^A-Za-z0-9]/.test(value)) score += 1;

  if (score <= 1) return { score: 1, label: "Weak", barClass: "bg-rose-500", textClass: "text-rose-600" };
  if (score === 2) return { score: 2, label: "Fair", barClass: "bg-amber-500", textClass: "text-amber-700" };
  if (score === 3) return { score: 3, label: "Good", barClass: "bg-sky-500", textClass: "text-sky-700" };
  return { score: 4, label: "Strong", barClass: "bg-emerald-500", textClass: "text-emerald-700" };
};

export const PasswordInput = ({
  value,
  onChange,
  name,
  id,
  placeholder = "Enter password",
  required = false,
  minLength,
  autoComplete,
  showIcon = true,
  showStrength = false,
  className = "",
  disabled = false,
}) => {
  const [visible, setVisible] = useState(false);
  const inputRef = useRef(null);

  const handleToggle = () => {
    const el = inputRef.current;
    const selStart = el?.selectionStart;
    const selEnd = el?.selectionEnd;
    setVisible((prev) => !prev);
    requestAnimationFrame(() => {
      if (inputRef.current) {
        inputRef.current.focus();
        if (typeof selStart === "number" && typeof selEnd === "number") {
          try {
            inputRef.current.setSelectionRange(selStart, selEnd);
          } catch {
            // Ignore selection errors in unsupported input states
          }
        }
      }
    });
  };

  const strength = showStrength ? evaluateStrength(value) : null;

  return (
    <div>
      <div className="relative">
        {showIcon && (
          <Lock className="w-4 h-4 text-slate-400 absolute left-3 top-1/2 -translate-y-1/2 pointer-events-none" />
        )}
        <input
          ref={inputRef}
          id={id}
          name={name}
          type={visible ? "text" : "password"}
          required={required}
          minLength={minLength}
          autoComplete={autoComplete}
          disabled={disabled}
          value={value}
          onChange={onChange}
          placeholder={placeholder}
          className={`w-full ${showIcon ? "pl-9" : "pl-3"} pr-10 py-2 text-sm bg-slate-50 border border-slate-200 rounded-lg focus:outline-hidden focus:ring-2 focus:ring-rose-500 focus:bg-white transition disabled:opacity-60 ${className}`}
        />
        <button
          type="button"
          onClick={handleToggle}
          aria-label={visible ? "Hide password" : "Show password"}
          title={visible ? "Hide password" : "Show password"}
          className="absolute right-2 top-1/2 -translate-y-1/2 p-1 rounded-md text-slate-400 hover:text-slate-700 hover:bg-slate-100 transition cursor-pointer"
        >
          {visible ? <EyeOff className="w-4 h-4" /> : <Eye className="w-4 h-4" />}
        </button>
      </div>

      {showStrength && value && (
        <div className="mt-1.5" aria-live="polite">
          <div className="grid grid-cols-4 gap-1">
            {[1, 2, 3, 4].map((level) => (
              <div
                key={level}
                className={`h-1 rounded-full transition-colors ${
                  strength.score >= level ? strength.barClass : "bg-slate-200"
                }`}
              />
            ))}
          </div>
          <p className={`text-[11px] font-medium mt-1 ${strength.textClass}`}>
            Password strength: {strength.label}
          </p>
        </div>
      )}
    </div>
  );
};
