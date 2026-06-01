// src/pages/Jobs.tsx
import React, { useEffect, useState } from "react";
import { JobTable } from "../components/JobTable";
import { fetchJobStats } from "../utils/api";
import {
  BarChart, Bar, XAxis, YAxis, CartesianGrid, Tooltip, ResponsiveContainer, Cell,
} from "recharts";
import { Layers, CheckCircle, XCircle, Clock } from "lucide-react";
import clsx from "clsx";

interface QueueStat {
  queue: string;
  total_jobs: number;
  avg_elapsed_sec: number;
  max_elapsed_sec: number;
  succeeded: number;
  failed: number;
  success_rate_pct: number;
  total_vcores_sec: number;
  total_memory_sec: number;
}

const QUEUE_COLORS: Record<string, string> = {
  "high-priority": "#3b82f6",
  default: "#a855f7",
  batch: "#10b981",
  interactive: "#f59e0b",
};

export function Jobs() {
  const [stats, setStats] = useState<QueueStat[]>([]);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    fetchJobStats(24)
      .then((res) => setStats(res.by_queue || []))
      .catch(console.error)
      .finally(() => setLoading(false));
  }, []);

  const totalJobs = stats.reduce((s, q) => s + q.total_jobs, 0);
  const totalSucceeded = stats.reduce((s, q) => s + q.succeeded, 0);
  const totalFailed = stats.reduce((s, q) => s + q.failed, 0);
  const avgSuccessRate =
    stats.length > 0
      ? stats.reduce((s, q) => s + q.success_rate_pct, 0) / stats.length
      : 0;

  return (
    <div className="min-h-screen bg-slate-900 text-slate-100 px-6 py-6">
      <div className="max-w-screen-2xl mx-auto space-y-6">
        {/* Page header */}
        <div className="flex items-center gap-3">
          <Layers size={20} className="text-blue-400" />
          <div>
            <h1 className="text-lg font-bold text-slate-100">YARN Jobs</h1>
            <p className="text-xs text-slate-500">MapReduce job tracking — last 24 hours</p>
          </div>
        </div>

        {/* Summary stats */}
        <div className="grid grid-cols-2 lg:grid-cols-4 gap-4">
          {[
            {
              label: "Total Jobs",
              value: totalJobs,
              icon: <Layers size={14} />,
              color: "text-blue-400",
              bg: "bg-blue-500/15",
            },
            {
              label: "Succeeded",
              value: totalSucceeded,
              icon: <CheckCircle size={14} />,
              color: "text-emerald-400",
              bg: "bg-emerald-500/15",
            },
            {
              label: "Failed",
              value: totalFailed,
              icon: <XCircle size={14} />,
              color: "text-red-400",
              bg: "bg-red-500/15",
            },
            {
              label: "Success Rate",
              value: `${avgSuccessRate.toFixed(1)}%`,
              icon: <Clock size={14} />,
              color: avgSuccessRate >= 90 ? "text-emerald-400" : avgSuccessRate >= 75 ? "text-amber-400" : "text-red-400",
              bg: avgSuccessRate >= 90 ? "bg-emerald-500/15" : "bg-amber-500/15",
            },
          ].map((s) => (
            <div
              key={s.label}
              className="bg-slate-800 border border-slate-700 rounded-xl p-4"
            >
              <div className="flex items-center justify-between mb-3">
                <span className="text-xs text-slate-500 uppercase tracking-wider">{s.label}</span>
                <div className={clsx("p-1.5 rounded-lg", s.bg)}>
                  <span className={s.color}>{s.icon}</span>
                </div>
              </div>
              <div className={clsx("text-2xl font-bold font-mono", s.color)}>{s.value}</div>
            </div>
          ))}
        </div>

        <div className="grid grid-cols-1 xl:grid-cols-3 gap-6">
          {/* Queue breakdown chart */}
          <div className="bg-slate-800 border border-slate-700 rounded-xl p-5">
            <h2 className="text-sm font-semibold text-slate-200 mb-4">
              Jobs by Queue
            </h2>
            {loading ? (
              <div className="h-48 flex items-center justify-center text-slate-500 text-sm">
                Loading...
              </div>
            ) : (
              <ResponsiveContainer width="100%" height={200}>
                <BarChart
                  data={stats}
                  layout="vertical"
                  margin={{ top: 0, right: 10, left: 10, bottom: 0 }}
                >
                  <CartesianGrid strokeDasharray="3 3" stroke="#1e293b" horizontal={false} />
                  <XAxis type="number" tick={{ fill: "#64748b", fontSize: 10 }} tickLine={false} axisLine={false} />
                  <YAxis
                    dataKey="queue"
                    type="category"
                    tick={{ fill: "#94a3b8", fontSize: 11 }}
                    tickLine={false}
                    axisLine={false}
                    width={90}
                  />
                  <Tooltip
                    contentStyle={{ background: "#1e293b", border: "1px solid #334155", borderRadius: 8, fontSize: 11 }}
                    labelStyle={{ color: "#94a3b8" }}
                  />
                  <Bar dataKey="total_jobs" name="Total Jobs" radius={[0, 4, 4, 0]} maxBarSize={20}>
                    {stats.map((entry) => (
                      <Cell
                        key={entry.queue}
                        fill={QUEUE_COLORS[entry.queue] || "#64748b"}
                      />
                    ))}
                  </Bar>
                </BarChart>
              </ResponsiveContainer>
            )}

            {/* Queue table */}
            {!loading && stats.length > 0 && (
              <div className="mt-4 space-y-2">
                {stats.map((q) => (
                  <div
                    key={q.queue}
                    className="flex items-center justify-between text-xs"
                  >
                    <div className="flex items-center gap-2">
                      <div
                        className="w-2 h-2 rounded-full"
                        style={{ background: QUEUE_COLORS[q.queue] || "#64748b" }}
                      />
                      <span className="text-slate-300 font-mono">{q.queue}</span>
                    </div>
                    <div className="flex items-center gap-3 text-slate-500">
                      <span className="text-emerald-400">{q.success_rate_pct.toFixed(0)}% ✓</span>
                      <span>{q.avg_elapsed_sec.toFixed(0)}s avg</span>
                    </div>
                  </div>
                ))}
              </div>
            )}
          </div>

          {/* Job table */}
          <div className="xl:col-span-2 bg-slate-800 border border-slate-700 rounded-xl p-5">
            <h2 className="text-sm font-semibold text-slate-200 mb-4">
              Job Activity
            </h2>
            <JobTable limit={25} />
          </div>
        </div>
      </div>
    </div>
  );
}
