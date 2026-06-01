// src/components/AlertPanel.tsx
import React, { useEffect, useState } from "react";
import { Alert, fetchAlerts, resolveAlert } from "../utils/api";
import { AlertTriangle, AlertCircle, Info, CheckCircle, Bell } from "lucide-react";
import { formatDistanceToNow, parseISO } from "date-fns";
import clsx from "clsx";

const SEVERITY_CONFIG = {
  critical: {
    icon: <AlertCircle size={14} />,
    bg: "bg-red-500/10 border-red-500/30",
    text: "text-red-400",
    badge: "bg-red-500/20 text-red-300",
    dot: "bg-red-500",
  },
  warning: {
    icon: <AlertTriangle size={14} />,
    bg: "bg-amber-500/10 border-amber-500/30",
    text: "text-amber-400",
    badge: "bg-amber-500/20 text-amber-300",
    dot: "bg-amber-400",
  },
  info: {
    icon: <Info size={14} />,
    bg: "bg-blue-500/10 border-blue-500/30",
    text: "text-blue-400",
    badge: "bg-blue-500/20 text-blue-300",
    dot: "bg-blue-400",
  },
};

export function AlertPanel({ maxItems = 10 }: { maxItems?: number }) {
  const [alerts, setAlerts] = useState<Alert[]>([]);
  const [counts, setCounts] = useState<Record<string, number>>({});
  const [loading, setLoading] = useState(true);

  const load = () => {
    fetchAlerts({ resolved: false, hours: 24 })
      .then((res) => {
        setAlerts(res.alerts.slice(0, maxItems));
        setCounts(res.unresolved_by_severity || {});
      })
      .catch(console.error)
      .finally(() => setLoading(false));
  };

  useEffect(() => {
    load();
    const interval = setInterval(load, 15000);
    return () => clearInterval(interval);
  }, []);

  const handleResolve = async (id: number) => {
    await resolveAlert(id);
    load();
  };

  if (loading) {
    return (
      <div className="flex items-center justify-center py-8 text-slate-500 text-sm">
        Loading alerts...
      </div>
    );
  }

  return (
    <div>
      {/* Summary badges */}
      <div className="flex gap-2 mb-4">
        {["critical", "warning", "info"].map((sev) => {
          const count = counts[sev] || 0;
          if (!count) return null;
          const cfg = SEVERITY_CONFIG[sev as keyof typeof SEVERITY_CONFIG];
          return (
            <span key={sev} className={clsx("text-xs px-2 py-1 rounded-full font-medium", cfg.badge)}>
              {count} {sev}
            </span>
          );
        })}
        {Object.keys(counts).length === 0 && (
          <span className="text-xs text-emerald-400 flex items-center gap-1">
            <CheckCircle size={12} /> All clear
          </span>
        )}
      </div>

      {alerts.length === 0 ? (
        <div className="flex flex-col items-center justify-center py-10 text-slate-500">
          <Bell size={32} className="mb-2 opacity-30" />
          <p className="text-sm">No active alerts</p>
        </div>
      ) : (
        <div className="space-y-2">
          {alerts.map((alert) => {
            const cfg =
              SEVERITY_CONFIG[alert.severity as keyof typeof SEVERITY_CONFIG] ||
              SEVERITY_CONFIG.info;
            return (
              <div
                key={alert.id}
                className={clsx(
                  "border rounded-lg p-3 flex items-start gap-3",
                  cfg.bg
                )}
              >
                <div className={clsx("mt-0.5 flex-shrink-0", cfg.text)}>
                  {cfg.icon}
                </div>
                <div className="flex-1 min-w-0">
                  <div className="flex items-center gap-2 flex-wrap">
                    <span
                      className={clsx(
                        "text-xs font-semibold uppercase tracking-wide",
                        cfg.text
                      )}
                    >
                      {alert.alert_type.replace(/_/g, " ")}
                    </span>
                    <span className="text-xs text-slate-500 font-mono">
                      {alert.node_id}
                    </span>
                  </div>
                  <p className="text-xs text-slate-300 mt-1 leading-relaxed">
                    {alert.message}
                  </p>
                  <div className="flex items-center justify-between mt-2">
                    <span className="text-xs text-slate-500">
                      {formatDistanceToNow(parseISO(alert.timestamp), {
                        addSuffix: true,
                      })}
                    </span>
                    <button
                      onClick={() => handleResolve(alert.id)}
                      className="text-xs text-slate-400 hover:text-emerald-400 transition-colors"
                    >
                      Resolve ✓
                    </button>
                  </div>
                </div>
              </div>
            );
          })}
        </div>
      )}
    </div>
  );
}
