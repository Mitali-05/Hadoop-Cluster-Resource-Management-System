// src/App.tsx
import React from "react";
import { BrowserRouter, Routes, Route, NavLink } from "react-router-dom";
import { Dashboard } from "./pages/Dashboard";
import { Jobs } from "./pages/Jobs";
import { Alerts } from "./pages/Alerts";
import { MLInsights } from "./pages/MLInsights";
import {
  LayoutDashboard, Layers, Bell, Brain, Github,
} from "lucide-react";
import clsx from "clsx";

const NAV_LINKS = [
  { to: "/", label: "Dashboard", icon: <LayoutDashboard size={16} />, exact: true },
  { to: "/jobs", label: "Jobs", icon: <Layers size={16} /> },
  { to: "/alerts", label: "Alerts", icon: <Bell size={16} /> },
  { to: "/ml", label: "ML Insights", icon: <Brain size={16} /> },
];

function Sidebar() {
  return (
    <aside className="w-52 flex-shrink-0 bg-slate-900 border-r border-slate-800 flex flex-col min-h-screen sticky top-0">
      {/* Logo */}
      <div className="px-5 py-5 border-b border-slate-800">
        <div className="flex items-center gap-2.5">
          <div className="w-8 h-8 bg-gradient-to-br from-blue-500 to-blue-700 rounded-lg flex items-center justify-center text-white font-bold text-sm">
            H
          </div>
          <div>
            <div className="text-sm font-bold text-slate-100 leading-none">
              HadoopMon
            </div>
            <div className="text-[10px] text-slate-500 mt-0.5">v1.0.0</div>
          </div>
        </div>
      </div>

      {/* Nav links */}
      <nav className="flex-1 px-3 py-4 space-y-1">
        {NAV_LINKS.map((link) => (
          <NavLink
            key={link.to}
            to={link.to}
            end={link.exact}
            className={({ isActive }) =>
              clsx(
                "flex items-center gap-3 px-3 py-2.5 rounded-lg text-sm transition-all",
                isActive
                  ? "bg-blue-500/15 text-blue-300 font-medium"
                  : "text-slate-400 hover:text-slate-200 hover:bg-slate-800"
              )
            }
          >
            {link.icon}
            {link.label}
          </NavLink>
        ))}
      </nav>

      {/* Footer */}
      <div className="px-5 py-4 border-t border-slate-800">
        <a
          href="https://github.com/yourusername/hadoop-monitor"
          target="_blank"
          rel="noopener noreferrer"
          className="flex items-center gap-2 text-xs text-slate-500 hover:text-slate-300 transition-colors"
        >
          <Github size={13} />
          View on GitHub
        </a>
        <p className="text-[10px] text-slate-700 mt-2">
          Powered by FastAPI · Kafka · TimescaleDB
        </p>
      </div>
    </aside>
  );
}

export default function App() {
  return (
    <BrowserRouter>
      <div className="flex bg-slate-900 min-h-screen">
        <Sidebar />
        <main className="flex-1 overflow-auto">
          <Routes>
            <Route path="/" element={<Dashboard />} />
            <Route path="/jobs" element={<Jobs />} />
            <Route path="/alerts" element={<Alerts />} />
            <Route path="/ml" element={<MLInsights />} />
          </Routes>
        </main>
      </div>
    </BrowserRouter>
  );
}
