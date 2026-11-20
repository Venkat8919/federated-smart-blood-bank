import React from "react";
import { Link, useNavigate } from "react-router-dom";
import { Menu, Bell, LogOut, Shield, Hospital, Building } from "lucide-react";
import { useAuth } from "../../context/AuthContext";
import { USER_ROLES } from "../../utils/constants";

export const Topbar = ({ onToggleSidebar }) => {
  const { user, logout, switchDemoRole } = useAuth();
  const navigate = useNavigate();

  const handleRoleChange = (e) => {
    switchDemoRole(e.target.value);
  };

  const handleLogout = () => {
    logout();
    navigate("/login");
  };

  return (
    <header className="sticky top-0 z-30 h-16 bg-white border-b border-slate-200 px-4 md:px-6 flex items-center justify-between">
      {/* Left side: hamburger and network node */}
      <div className="flex items-center gap-4">
        <button
          onClick={onToggleSidebar}
          className="p-2 rounded-lg text-slate-500 hover:text-slate-700 hover:bg-slate-100 lg:hidden"
          aria-label="Open sidebar"
        >
          <Menu className="w-5 h-5" />
        </button>

        <div className="flex items-center gap-2">
          <span className="inline-flex items-center gap-1.5 px-3 py-1 rounded-full text-xs font-semibold bg-emerald-50 text-emerald-700 border border-emerald-200">
            <span className="w-2 h-2 rounded-full bg-emerald-500 animate-pulse" />
            <span className="hidden sm:inline">Federated Node:</span>
            {user?.blood_bank_name || user?.hospital_name || "Metro Central Hub"}
          </span>
        </div>
      </div>

      {/* Right side: quick role switcher, notification bell, user profile */}
      <div className="flex items-center gap-3">
        {/* Quick Demo Role Switcher for examiner / testing */}
        <div className="hidden md:flex items-center gap-1.5 text-xs bg-slate-50 border border-slate-200 rounded-lg px-2 py-1">
          <Shield className="w-3.5 h-3.5 text-slate-500" />
          <span className="text-slate-500 font-medium">Role:</span>
          <select
            value={
              user?.role === USER_ROLES.SYSTEM_ADMIN
                ? "system_admin"
                : user?.role === USER_ROLES.BANK_ADMIN
                ? "bank_admin"
                : user?.role === USER_ROLES.BANK_STAFF
                ? "bank_staff"
                : "hospital_staff"
            }
            onChange={handleRoleChange}
            className="bg-transparent font-semibold text-slate-700 focus:outline-hidden cursor-pointer"
          >
            <option value="bank_admin">Bank Admin (Metro Central)</option>
            <option value="hospital_staff">Hospital Staff (Victoria)</option>
            <option value="bank_staff">Bank Staff (Phlebotomy)</option>
            <option value="system_admin">System Admin</option>
          </select>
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
              {user?.first_name ? user.first_name[0] : "U"}
            </div>
            <div className="hidden lg:block text-left">
              <p className="text-xs font-semibold text-slate-800 leading-tight">
                {user?.first_name || "User"}
              </p>
              <p className="text-[10px] text-slate-400 font-medium">
                {user?.role_display || "Staff"}
              </p>
            </div>
          </Link>

          <button
            onClick={handleLogout}
            title="Sign out"
            className="p-2 rounded-lg text-slate-400 hover:text-rose-600 hover:bg-rose-50 transition"
          >
            <LogOut className="w-4 h-4" />
          </button>
        </div>
      </div>
    </header>
  );
};
