import React from "react";
import { NavLink, useNavigate } from "react-router-dom";
import { useAuth } from "../context/AuthContext";
import {
  Activity, Bell, LineChart, Map, Cpu, Tag as TagIcon,
  Users as UsersIcon, Building2, LogOut, FileBarChart2, Radio, Antenna
} from "lucide-react";

// Super Admin: everything
const superAdminNav = [
  { to: "/dashboard", label: "Overview", icon: Activity, testId: "nav-dashboard" },
  { to: "/mimics", label: "Mimics", icon: Map, testId: "nav-mimics" },
  { to: "/alarms", label: "Alarms", icon: Bell, testId: "nav-alarms" },
  { to: "/trends", label: "Trends", icon: LineChart, testId: "nav-trends" },
  { to: "/reports", label: "Reports", icon: FileBarChart2, testId: "nav-reports" },
  { to: "/sites", label: "Sites", icon: Building2, testId: "nav-sites" },
  { to: "/devices", label: "Devices", icon: Cpu, testId: "nav-devices" },
  { to: "/tags", label: "Tags", icon: TagIcon, testId: "nav-tags" },
  { to: "/ingestion", label: "Ingestion", icon: Antenna, testId: "nav-ingestion" },
  { to: "/users", label: "Users", icon: UsersIcon, testId: "nav-users" },
];

// Plant Admin: config within their sites, no user management
const plantAdminNav = [
  { to: "/dashboard", label: "Overview", icon: Activity, testId: "nav-dashboard" },
  { to: "/mimics", label: "Mimics", icon: Map, testId: "nav-mimics" },
  { to: "/alarms", label: "Alarms", icon: Bell, testId: "nav-alarms" },
  { to: "/trends", label: "Trends", icon: LineChart, testId: "nav-trends" },
  { to: "/reports", label: "Reports", icon: FileBarChart2, testId: "nav-reports" },
  { to: "/devices", label: "Devices", icon: Cpu, testId: "nav-devices" },
  { to: "/tags", label: "Tags", icon: TagIcon, testId: "nav-tags" },
  { to: "/ingestion", label: "Ingestion", icon: Antenna, testId: "nav-ingestion" },
];

const clientNav = [
  { to: "/dashboard", label: "Overview", icon: Activity, testId: "nav-dashboard" },
  { to: "/mimics", label: "Mimics", icon: Map, testId: "nav-mimics" },
  { to: "/alarms", label: "Alarms", icon: Bell, testId: "nav-alarms" },
  { to: "/trends", label: "Trends", icon: LineChart, testId: "nav-trends" },
  { to: "/reports", label: "Reports", icon: FileBarChart2, testId: "nav-reports" },
];

const ROLE_LABEL = { super_admin: "SUPER ADMIN", plant_admin: "PLANT ADMIN", client: "CLIENT", admin: "SUPER ADMIN" };

export default function AppShell({ children }) {
  const { user, logout } = useAuth();
  const nav = useNavigate();
  const items = user?.role === "super_admin" || user?.role === "admin"
    ? superAdminNav
    : user?.role === "plant_admin" ? plantAdminNav : clientNav;

  const handleLogout = async () => { await logout(); nav("/login"); };

  return (
    <div className="min-h-screen flex bg-[#0B0D0F] text-[#E3E8EE]">
      <aside className="w-40 border-r border-[#2C3238] bg-[#0B0D0F] flex flex-col sticky top-0 h-screen shrink-0" data-testid="sidebar">
        <div className="h-14 flex items-center px-4 border-b border-[#2C3238] gap-3">
          {/* <Radio className="text-[#00E5FF]" size={22} /> */}
          <img class="text-[#00E5FF]" height="40" width="80" alt="ST-Scada Logo" src="/images/st-logo.png"></img>
          {/* <div>
            <div className="font-heading font-black text-base leading-none">ST<span className="text-[#00E5FF]">.SCADA</span></div>
            <div className="scada-label leading-none mt-1">v1.0 // industrial</div>
          </div> */}
        </div>
        <nav className="flex-1 py-2 overflow-y-auto">
          {items.map((it) => (
            <NavLink
              key={it.to}
              to={it.to}
              data-testid={it.testId}
              className={({ isActive }) =>
                `flex items-center gap-3 px-4 py-3 text-lg border-l-2 transition-colors ${
                  isActive
                    ? "text-[#E3E8EE] bg-[#14171A] border-[#00E5FF]"
                    : "text-[#9BA4B5] hover:text-[#E3E8EE] hover:bg-[#14171A] border-transparent hover:border-[#00E5FF]"
                }`
              }
              end={it.to === "/dashboard"}
            >
              <it.icon size={16} />
              <span className="font-mono-metric uppercase tracking-wider text-[0.72rem]">{it.label}</span>
            </NavLink>
          ))}
        </nav>
        <div className="border-t border-[#2C3238] p-3 text-xs space-y-2">
          <div>
            <div className="scada-label">Operator</div>
            <div className="text-[#E3E8EE] truncate" data-testid="user-name">{user?.name}</div>
            <div className="text-[#9BA4B5] text-[10px]">{user?.email}</div>
            <div className="text-[#00E5FF] text-[10px] uppercase tracking-widest mt-1">{ROLE_LABEL[user?.role] || user?.role}</div>
          </div>
          <button
            data-testid="logout-btn"
            onClick={handleLogout}
            className="w-full flex items-center justify-center gap-2 border border-[#2C3238] hover:border-[#FF3B30] hover:text-[#FF3B30] text-[#9BA4B5] py-2 font-mono-metric uppercase tracking-wider text-[10px] transition-colors"
          >
            <LogOut size={12} /> Sign Out
          </button>
        </div>
      </aside>

      <div className="flex-1 flex flex-col min-w-0">
        <header className="h-14 border-b border-[#2C3238] flex items-center justify-between px-6 sticky top-0 z-40 bg-[#0B0D0F]/95 backdrop-blur" data-testid="topbar">
          <div className="flex items-center gap-3">
            <div className="w-2 h-2 bg-[#00E676] rounded-full animate-pulse" />
            <span className="scada-label">SYSTEM ONLINE</span>
            <span className="text-[#5A6573]">|</span>
            <span className="font-mono-metric text-xs text-[#9BA4B5]">{new Date().toLocaleString()}</span>
          </div>
          <div className="font-mono-metric text-[10px] uppercase tracking-[0.3em] text-[#5A6573]">
            REAL-TIME / READ-ONLY
          </div>
        </header>
        <main className="flex-1 p-6 overflow-auto">{children}</main>
      </div>
    </div>
  );
}
