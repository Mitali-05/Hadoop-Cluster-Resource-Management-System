// src/pages/Alerts.tsx
import React, { useEffect, useState } from "react";
import { Alert, fetchAlerts, resolveAlert } from "../utils/api";
import { AlertTriangle, CheckCircle, Filter, Bell } from "lucide-react";
import { formatDistanceToNow, parseISO, format } from "date-fns";
import clsx from "clsx";

const SEVERITY_STYLE: Record<string, string> = {
  critical: "bg-red-500/15 text-red-400 border-red-500/30",
  warning: "bg-amber-500/15 text-amber-400 border-amber-500/30",
  info: "bg-blue-500/15 text-blue-400 border-blue-500/30",
};

const TYPE_LABELS: Record<string, string> = {
  cpu_high: "CPU High",
  memory_high: "Memory High",
  disk_high: "Disk High",
  load_imbalance: "Load Imbalance",
  node_down: "Node Down",
};

export function Alerts() {
  const [alerts, setAlerts] = useState<Alert[]>([]);
  const [counts, setCounts] = useState<Record<string, number>>({});
  const [loading, setLoading] = useState(true);
  const [showResolved, setShowResolved] = useState(false);
  const [severityFilter, setSeverityFilter] = useState<string | undefined>();
  const [hours, setHours] = useState(24);

  const load = () => {
    fetchAlerts({
      resolved: showResolved ? undefined : false,
      severity: severityFilter,
      hours,
    })
      .then((res) => {
        setAlerts(res.alerts || []);
        setCounts(res.unresolved_by_severity || {});
      })
      .catch(console.error)
      .finally(() => setLoading(false));
  };

  useEffect(() => {
    load();
    const interval = setInterval(load, 15000);
    return () => clearInterval(interval);
  }, [showResolved, severityFilter, hours]);

  const handleResolve = async (id: number) => {
    await resolveAlert(id);
    load();
  };

  const totalUnresolved = Object.values(counts).reduce((a, b) => a + b, 0);

  return (
    <div className="min-h-screen bg-slate-900 text-slate-100 px-6 py-6">
      <div className="max-w-4xl mx-auto space-y-6">
        {/* Header */}
        <div className="flex items-center gap-3">
          <Bell size={20} className="text-amber-400" />
          <div>
            <h1 className="text-lg font-bold text-slate-100">Alerts</h1>
            <p className="text-xs text-slate-500">Cluster health events and threshold violations</p>
          </div>
        </div>

        {/* Summary */}
        <div className="grid grid-cols-3 gap-3">
          {["critical", "warning", "info"].map((sev) => {
            const count = counts[sev] || 0;
            return (
              <div
                key={sev}
                className={clsx(
                  "rounded-xl p-3 border cursor-pointer transition-all",
                  SEVERITY_STYLE[sev],
                  severityFilter === sev && "ring-1 ring-current"
                )}
                onClick={() => setSeverityFilter(severityFilter === sev ? undefined : sev)}
              >
                <div className="text-2xl font-bold font-mono">{count}</div>
                <div className="text-xs mt-1 capitalize opacity-80">{sev}</div>
              </div>
            );
          })}
        </div>

        {/* Filters */}
        <div className="flex items-center gap-3 flex-wrap">
          <div className="flex items-center gap-1.5 text-xs text-slate-500">
            <Filter size={12} />
            Filters:
          </div>
          <button
            onClick={() => setShowResolved(!showResolved)}
            className={clsx(
              "text-xs px-3 py-1.5 rounded-full border transition-colors",
              showResolved
                ? "bg-slate-600 text-slate-200 border-slate-500"
                : "text-slate-400 border-slate-700 hover:border-slate-500"
            )}
          >
            {showResolved ? "Showing all" : "Unresolved only"}
          </button>
          <div className="flex gap-1">
            {[6, 24, 72].map((h) => (
              <button
                key={h}
                onClick={() => setHours(h)}
                className={clsx(
                  "text-xs px-2.5 py-1.5 rounded-full border transition-colors",
                  hours === h
                    ? "bg-blue-500/20 text-blue-300 border-blue-500/40"
                    : "text-slate-400 border-slate-700 hover:border-slate-500"
                )}
              >
                {h}h
              </button>
            ))}
          </div>
          {totalUnresolved > 0 && (
            <span className="text-xs text-slate-500 ml-auto">
              {totalUnresolved} unresolved
            </span>
          )}
        </div>

        {/* Alert list */}
        {loading ? (
          <div className="space-y-2">
            {[...Array(5)].map((_, i) => (
              <div key={i} className="h-20 bg-slate-800 rounded-xl animate-pulse" />
            ))}
          </div>
        ) : alerts.length === 0 ? (
          <div className="flex flex-col items-center justify-center py-20 text-slate-500">
            <CheckCircle size={40} className="mb-3 opacity-30" />
            <p className="text-sm">No alerts match your filters</p>
          </div>
        ) : (
          <div className="space-y-2">
            {alerts.map((alert) => (
              <div
                key={alert.id}
                className={clsx(
                  "bg-slate-800 border rounded-xl p-4 flex items-start gap-4",
                  alert.resolved ? "border-slate-700 opacity-60" : "border-slate-700"
                )}
              >
                {/* Severity indicator */}
                <div
                  className={clsx(
                    "w-1.5 self-stretch rounded-full flex-shrink-0 mt-0.5",
                    alert.severity === "critical"
                      ? "bg-red-500"
                      : alert.severity === "warning"
                      ? "bg-amber-400"
                      : "bg-blue-400"
                  )}
                />

                <div className="flex-1 min-w-0">
                  {/* Top row */}
                  <div className="flex items-start justify-between gap-2">
                    <div>
                      <div className="flex items-center gap-2 flex-wrap">
                        <span
                          className={clsx(
                            "text-xs font-semibold uppercase tracking-wide",
                            alert.severity === "critical"
                              ? "text-red-400"
                              : alert.severity === "warning"
                              ? "text-amber-400"
                              : "text-blue-400"
                          )}
                        >
                          {TYPE_LABELS[alert.alert_type] || alert.alert_type}
                        </span>
                        <span className="text-xs text-slate-500 font-mono bg-slate-700 px-2 py-0.5 rounded">
                          {alert.node_id}
                        </span>
                        {alert.resolved && (
                          <span className="text-xs text-emerald-400 bg-emerald-500/10 px-2 py-0.5 rounded">
                            Resolved
                          </span>
                        )}
                      </div>
                      <p className="text-sm text-slate-300 mt-1">{alert.message}</p>
                    </div>
                    {!alert.resolved && (
                      <button
                        onClick={() => handleResolve(alert.id)}
                        className="flex-shrink-0 text-xs text-slate-500 hover:text-emerald-400 transition-colors flex items-center gap-1"
                      >
                        <CheckCircle size={13} /> Resolve
                      </button>
                    )}
                  </div>

                  {/* Bottom row */}
                  <div className="flex items-center gap-4 mt-2 text-xs text-slate-500">
                    <span>
                      {alert.metric_value?.toFixed(1)}%
                      <span className="text-slate-600"> vs threshold </span>
                      {alert.threshold_value}%
                    </span>
                    <span>
                      {formatDistanceToNow(parseISO(alert.timestamp), { addSuffix: true })}
                    </span>
                    <span className="text-slate-600">
                      {format(parseISO(alert.timestamp), "HH:mm:ss")}
                    </span>
                    {alert.resolved && alert.resolved_at && (
                      <span className="text-emerald-600">
                        Resolved {formatDistanceToNow(parseISO(alert.resolved_at), { addSuffix: true })}
                      </span>
                    )}
                  </div>
                </div>
              </div>
            ))}
          </div>
        )}
      </div>
    </div>
  );
}
