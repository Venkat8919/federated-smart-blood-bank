import React from "react";
import { Link, useNavigate } from "react-router-dom";
import { Menu, Bell, LogOut, Shield, Hospital, Building } from "lucide-react";
import { useAuth } from "../../context/AuthContext";

export const Topbar = ({ onToggleSidebar }) => {
  const { user, logout } = useAuth();
  const navigate = useNavigate();

  const handleLogout = async () => {
    await logout();
    navigate("/login", { replace: true });
  };

  const facilityLabel =
    user?.blood_bank_name ||
    user?.hospital_name ||
    (user?.role === "SYSTEM_ADMIN" ? "Federated Grid Authority" : "Clinical Network");

  const roleBadgeColor =
    user?.role === "SYSTEM_ADMIN"
      ? "bg-purple-50 text-purple-700 border-purple-200"
      : user?.role === "BANK_ADMIN"
      ? "bg-rose-50 text-rose-700 border-rose-200"
      : user?.role === "BANK_STAFF"
      ? "bg-blue-50 text-blue-700 border-blue-200"
      : user?.role === "HOSPITAL_STAFF"
      ? "bg-emerald-50 text-emerald-700 border-emerald-200"
      : "bg-slate-50 text-slate-700 border-slate-200";

  return (
    <header className="sticky top-0 z-30 h-16 bg-white border-b border-slate-200 px-4 md:px-6 flex items-center justify-between">
      {/* Left side: hamburger and network node */}
      <div className="flex items-center gap-4">
        <button
          onClick={onToggleSidebar}
          className="p-2 rounded-lg text-slate-500 hover:text-slate-700 hover:bg-slate-100 lg:hidden cursor-pointer"
          aria-label="Open sidebar"
        >
          <Menu className="w-5 h-5" />
        </button>

        <div className="flex items-center gap-2">
          <span className="inline-flex items-center gap-1.5 px-3 py-1 rounded-full text-xs font-semibold bg-emerald-50 text-emerald-700 border border-emerald-200">
            <span className="w-2 h-2 rounded-full bg-emerald-500 animate-pulse" />
            <span className="hidden sm:inline">Active Node:</span>
            {facilityLabel}
          </span>
        </div>
      </div>

      {/* Right side: verified role indicator, notification bell, user profile */}
      <div className="flex items-center gap-3">
        {/* Verified Role Badge */}
        <div className={`hidden md:inline-flex items-center gap-1.5 px-2.5 py-1 rounded-lg text-xs font-semibold border ${roleBadgeColor}`}>
          <Shield className="w-3.5 h-3.5" />
          <span>{user?.role_display || user?.role || "Authenticated"}</span>
        </div>

        {/* Notifications */}
        <Link
          to="/notifications"
          className="relative p-2 rounded-lg text-slate-500 hover:text-slate-700 hover:bg-slate-100 transition"
          aria-label="Notifications"
        >
          <Bell className="w-5 h-5" />
          <span className="absolute top-1.5 right-1.5 flex h-2 w-2">
            <span className="animate-ping absolute inline-flex h-full w-full rounded-full bg-rose-400 opacity-75"></span>
            <span className="relative inline-flex rounded-full h-2 w-2 bg-rose-600"></span>
          </span>
        </Link>

        {/* User avatar & logout */}
        <div className="flex items-center gap-2 pl-2 border-l border-slate-200">
          <Link
            to="/profile"
            className="flex items-center gap-2 p-1 rounded-lg hover:bg-slate-50 transition"
          >
            <div className="w-8 h-8 rounded-full bg-rose-100 text-rose-700 border border-rose-200 flex items-center justify-center font-bold text-xs">
              {user?.first_name ? user.first_name[0] : (user?.username ? user.username[0].toUpperCase() : "U")}
            </div>
            <div className="hidden lg:block text-left">
              <p className="text-xs font-semibold text-slate-800 leading-tight">
                {user?.first_name ? `${user.first_name} ${user.last_name || ""}`.trim() : (user?.username || "User")}
              </p>
              <p className="text-[10px] text-slate-400 font-medium">
                {user?.role_display || user?.role || "Staff"}
              </p>
            </div>
          </Link>

          <button
            onClick={handleLogout}
            title="Sign out of session"
            className="p-2 rounded-lg text-slate-400 hover:text-rose-600 hover:bg-rose-50 transition cursor-pointer"
          >
            <LogOut className="w-4 h-4" />
          </button>
        </div>
      </div>
    </header>
  );
};
