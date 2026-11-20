import React from "react";
import { NavLink } from "react-router-dom";
import {
  LayoutDashboard,
  Building2,
  Warehouse,
  Droplet,
  Users,
  ClipboardList,
  GitPullRequest,
  Share2,
  Truck,
  TrendingUp,
  Cpu,
  HelpCircle,
  Bell,
  UserCheck,
  ShieldAlert
} from "lucide-react";
import { useAuth } from "../../context/AuthContext";

export const Sidebar = ({ isOpen, onClose }) => {
  const { user } = useAuth();

  const navSections = [
    {
      title: "Overview",
      items: [
        { name: "Dashboard", to: "/", icon: LayoutDashboard }
      ]
    },
    {
      title: "Facilities & Registry",
      items: [
        { name: "Blood Banks", to: "/blood-banks", icon: Warehouse },
        { name: "Hospitals", to: "/hospitals", icon: Building2 },
        { name: "Donor Management", to: "/donors", icon: Users },
        { name: "Donation Records", to: "/donations", icon: ClipboardList }
      ]
    },
    {
      title: "Inventory & Logistics",
      items: [
        { name: "Blood Inventory", to: "/inventory", icon: Droplet },
        { name: "Blood Requests", to: "/requests", icon: GitPullRequest },
        { name: "Inter-Bank Sharing", to: "/sharing", icon: Share2 },
        { name: "Transfer Tracking", to: "/transfers", icon: Truck }
      ]
    },
    {
      title: "AI & Intelligence",
      items: [
        { name: "Demand Prediction", to: "/prediction", icon: TrendingUp },
        { name: "Federated Learning", to: "/federated-learning", icon: Cpu },
        { name: "SHAP Explainability", to: "/explainability", icon: HelpCircle }
      ]
    },
    {
      title: "System & Account",
      items: [
        { name: "Notifications", to: "/notifications", icon: Bell },
        { name: "User Profile", to: "/profile", icon: UserCheck }
      ]
    }
  ];

  return (
    <>
      {/* Mobile backdrop */}
      {isOpen && (
        <div
          className="fixed inset-0 z-40 bg-slate-900/50 backdrop-blur-xs lg:hidden"
          onClick={onClose}
        />
      )}

      {/* Sidebar container */}
      <aside
        className={`fixed top-0 bottom-0 left-0 z-40 w-64 bg-slate-900 text-slate-300 flex flex-col transition-transform duration-200 ease-in-out lg:translate-x-0 ${
          isOpen ? "translate-x-0" : "-translate-x-full"
        }`}
      >
        {/* Brand header */}
        <div className="h-16 px-6 flex items-center gap-3 border-b border-slate-800 bg-slate-950/40">
          <div className="w-9 h-9 rounded-xl bg-gradient-to-tr from-rose-600 to-rose-500 flex items-center justify-center text-white shadow-md shadow-rose-900/30">
            <Droplet className="w-5 h-5 fill-white" />
          </div>
          <div>
            <h1 className="font-bold text-white text-base tracking-tight leading-none">
              FedBlood<span className="text-rose-500 font-black">.AI</span>
            </h1>
            <p className="text-[10px] text-slate-400 font-medium tracking-wider uppercase mt-1">
              Federated Smart Network
            </p>
          </div>
        </div>

        {/* Navigation list */}
        <nav className="flex-1 overflow-y-auto px-3 py-4 space-y-6 text-xs">
          {navSections.map((section, idx) => (
            <div key={idx}>
              <div className="px-3 mb-2 font-bold uppercase tracking-wider text-slate-400">
                {section.title}
              </div>
              <div className="space-y-0.5">
                {section.items.map((item) => {
                  const Icon = item.icon;
                  return (
                    <NavLink
                      key={item.to}
                      to={item.to}
                      end={item.to === "/"}
                      onClick={() => {
                        if (window.innerWidth < 1024) onClose();
                      }}
                      className={({ isActive }) =>
                        `flex items-center gap-3 px-3 py-2 rounded-lg text-sm font-medium transition-all ${
                          isActive
                            ? "bg-rose-600 text-white shadow-xs font-semibold"
                            : "text-slate-300 hover:bg-slate-800/80 hover:text-white"
                        }`
                      }
                    >
                      <Icon className="w-4 h-4 shrink-0" />
                      <span>{item.name}</span>
                    </NavLink>
                  );
                })}
              </div>
            </div>
          ))}
        </nav>

        {/* User facility badge in footer */}
        <div className="p-4 border-t border-slate-800 bg-slate-950/60">
          <div className="flex items-center gap-3">
            <div className="w-8 h-8 rounded-full bg-slate-800 border border-slate-700 flex items-center justify-center text-rose-400 font-bold text-xs shrink-0">
              {user?.first_name ? user.first_name[0] : "A"}
            </div>
            <div className="overflow-hidden">
              <p className="text-xs font-semibold text-white truncate">
                {user?.first_name ? `${user.first_name} ${user.last_name || ""}` : "Clinical Officer"}
              </p>
              <p className="text-[11px] text-slate-400 truncate">
                {user?.blood_bank_name || user?.hospital_name || "Regional Network"}
              </p>
            </div>
          </div>
        </div>
      </aside>
    </>
  );
};
