// src/components/SchedulerComparison.tsx
import React, { useEffect, useState } from "react";
import {
  BarChart, Bar, XAxis, YAxis, CartesianGrid, Tooltip,
  ResponsiveContainer, Legend,
} from "recharts";
import { SchedulerComparison as SchedulerComparisonType, fetchSchedulerComparison } from "../utils/api";
import clsx from "clsx";
import { Zap, Clock, TrendingDown } from "lucide-react";

export function SchedulerComparison() {
  const [data, setData] = useState<SchedulerComparisonType | null>(null);
  const [loading, setLoading] = useState(true);
  const [nJobs, setNJobs] = useState(50);

  useEffect(() => {
    setLoading(true);
    fetchSchedulerComparison(nJobs)
      .then(setData)
      .catch(console.error)
      .finally(() => setLoading(false));
  }, [nJobs]);

  if (loading) {
    return (
      <div className="h-48 flex items-center justify-center text-slate-500 text-sm">
        Running scheduler simulation...
      </div>
    );
  }

  if (!data) return null;

  const queueData = Object.keys(data.fifo.by_queue || {}).map((q) => ({
    queue: q,
    FIFO: data.fifo.by_queue[q]?.avg_wait_ms,
    Capacity: data.capacity.by_queue[q]?.avg_wait_ms,
  }));

  const summaryData = [
    {
      metric: "Avg Wait",
      FIFO: data.fifo.avg_wait_ms,
      Capacity: data.capacity.avg_wait_ms,
      unit: "ms",
    },
    {
      metric: "P95 Wait",
      FIFO: data.fifo.p95_wait_ms,
      Capacity: data.capacity.p95_wait_ms,
      unit: "ms",
    },
    {
      metric: "Total Time",
      FIFO: data.fifo.total_time_ms,
      Capacity: data.capacity.total_time_ms,
      unit: "ms",
    },
  ];

  const improvement = data.comparison.wait_time_improvement_pct;

  return (
    <div className="space-y-5">
      {/* Stats bar */}
      <div className="grid grid-cols-3 gap-3">
        {[
          {
            label: "Wait Time Reduction",
            value: `${improvement > 0 ? "↓" : "↑"} ${Math.abs(improvement).toFixed(1)}%`,
            icon: <TrendingDown size={14} />,
            color: improvement > 0 ? "text-emerald-400" : "text-red-400",
          },
          {
            label: "Jobs Simulated",
            value: data.simulation_params.n_jobs,
            icon: <Zap size={14} />,
            color: "text-blue-400",
          },
          {
            label: "Cluster vCores",
            value: data.simulation_params.cluster_vcores,
            icon: <Clock size={14} />,
            color: "text-slate-300",
          },
        ].map((stat) => (
          <div key={stat.label} className="bg-slate-700/50 rounded-lg p-3">
            <div className={clsx("flex items-center gap-1.5 mb-1", stat.color)}>
              {stat.icon}
              <span className="text-xs text-slate-400">{stat.label}</span>
            </div>
            <div className={clsx("text-lg font-bold font-mono", stat.color)}>
              {stat.value}
            </div>
          </div>
        ))}
      </div>

      {/* Queue wait time comparison */}
      <div>
        <h4 className="text-xs font-medium text-slate-400 mb-3 uppercase tracking-wider">
          Wait Time by Queue (ms)
        </h4>
        <ResponsiveContainer width="100%" height={170}>
          <BarChart data={queueData} margin={{ top: 0, right: 5, left: -20, bottom: 0 }}>
            <CartesianGrid strokeDasharray="3 3" stroke="#1e293b" />
            <XAxis dataKey="queue" tick={{ fill: "#64748b", fontSize: 10 }} tickLine={false} axisLine={false} />
            <YAxis tick={{ fill: "#64748b", fontSize: 10 }} tickLine={false} axisLine={false} />
            <Tooltip
              contentStyle={{ background: "#1e293b", border: "1px solid #334155", borderRadius: 8, fontSize: 11 }}
              labelStyle={{ color: "#94a3b8" }}
            />
            <Legend wrapperStyle={{ fontSize: 11, color: "#94a3b8" }} iconSize={8} />
            <Bar dataKey="FIFO" fill="#ef4444" radius={[3, 3, 0, 0]} maxBarSize={24} />
            <Bar dataKey="Capacity" fill="#3b82f6" radius={[3, 3, 0, 0]} maxBarSize={24} />
          </BarChart>
        </ResponsiveContainer>
      </div>

      {/* Recommendation */}
      <div className="bg-blue-500/10 border border-blue-500/20 rounded-lg p-3">
        <p className="text-xs text-blue-300">{data.comparison.recommendation}</p>
      </div>

      {/* Job count control */}
      <div className="flex items-center gap-3">
        <span className="text-xs text-slate-500">Simulate jobs:</span>
        {[25, 50, 100, 200].map((n) => (
          <button
            key={n}
            onClick={() => setNJobs(n)}
            className={clsx(
              "text-xs px-3 py-1 rounded-full border transition-colors",
              nJobs === n
                ? "bg-blue-500/20 text-blue-300 border-blue-500/40"
                : "text-slate-500 border-slate-700 hover:border-slate-500"
            )}
          >
            {n}
          </button>
        ))}
      </div>
    </div>
  );
}
