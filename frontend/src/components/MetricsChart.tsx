// src/components/MetricsChart.tsx
import React, { useEffect, useState } from "react";
import {
  AreaChart,
  Area,
  XAxis,
  YAxis,
  CartesianGrid,
  Tooltip,
  ResponsiveContainer,
  Legend,
} from "recharts";
import { fetchNodeMetrics, MetricDataPoint } from "../utils/api";
import { format, parseISO } from "date-fns";

interface Props {
  nodeId: string;
  hours?: number;
}

const CustomTooltip = ({ active, payload, label }: any) => {
  if (!active || !payload?.length) return null;
  return (
    <div className="bg-slate-800 border border-slate-600 rounded-lg p-3 shadow-xl text-xs">
      <p className="text-slate-400 mb-2">{label}</p>
      {payload.map((p: any) => (
        <div key={p.dataKey} className="flex items-center gap-2">
          <div className="w-2 h-2 rounded-full" style={{ background: p.color }} />
          <span className="text-slate-300">{p.name}:</span>
          <span className="text-white font-mono font-semibold">
            {p.value?.toFixed(1)}%
          </span>
        </div>
      ))}
    </div>
  );
};

export function MetricsChart({ nodeId, hours = 1 }: Props) {
  const [data, setData] = useState<MetricDataPoint[]>([]);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    setLoading(true);
    fetchNodeMetrics(nodeId, hours)
      .then((res) => setData(res.data))
      .catch(console.error)
      .finally(() => setLoading(false));

    const interval = setInterval(() => {
      fetchNodeMetrics(nodeId, hours)
        .then((res) => setData(res.data))
        .catch(console.error);
    }, 30000);

    return () => clearInterval(interval);
  }, [nodeId, hours]);

  const formatted = data.map((d) => ({
    ...d,
    time: format(parseISO(d.timestamp), "HH:mm"),
  }));

  if (loading) {
    return (
      <div className="h-64 flex items-center justify-center text-slate-500 text-sm">
        Loading metrics...
      </div>
    );
  }

  if (!data.length) {
    return (
      <div className="h-64 flex items-center justify-center text-slate-500 text-sm">
        No data available for this time range
      </div>
    );
  }

  return (
    <ResponsiveContainer width="100%" height={260}>
      <AreaChart data={formatted} margin={{ top: 5, right: 10, left: -20, bottom: 0 }}>
        <defs>
          <linearGradient id="cpuGrad" x1="0" y1="0" x2="0" y2="1">
            <stop offset="5%" stopColor="#3b82f6" stopOpacity={0.3} />
            <stop offset="95%" stopColor="#3b82f6" stopOpacity={0} />
          </linearGradient>
          <linearGradient id="memGrad" x1="0" y1="0" x2="0" y2="1">
            <stop offset="5%" stopColor="#a855f7" stopOpacity={0.3} />
            <stop offset="95%" stopColor="#a855f7" stopOpacity={0} />
          </linearGradient>
          <linearGradient id="diskGrad" x1="0" y1="0" x2="0" y2="1">
            <stop offset="5%" stopColor="#10b981" stopOpacity={0.2} />
            <stop offset="95%" stopColor="#10b981" stopOpacity={0} />
          </linearGradient>
        </defs>
        <CartesianGrid strokeDasharray="3 3" stroke="#1e293b" />
        <XAxis
          dataKey="time"
          tick={{ fill: "#64748b", fontSize: 11 }}
          tickLine={false}
          axisLine={false}
        />
        <YAxis
          domain={[0, 100]}
          tick={{ fill: "#64748b", fontSize: 11 }}
          tickLine={false}
          axisLine={false}
          tickFormatter={(v) => `${v}%`}
        />
        <Tooltip content={<CustomTooltip />} />
        <Legend
          wrapperStyle={{ fontSize: 11, color: "#94a3b8" }}
          iconType="circle"
          iconSize={8}
        />
        <Area
          type="monotone"
          dataKey="avg_cpu"
          name="CPU"
          stroke="#3b82f6"
          strokeWidth={2}
          fill="url(#cpuGrad)"
          dot={false}
          activeDot={{ r: 4, fill: "#3b82f6" }}
        />
        <Area
          type="monotone"
          dataKey="avg_memory"
          name="Memory"
          stroke="#a855f7"
          strokeWidth={2}
          fill="url(#memGrad)"
          dot={false}
          activeDot={{ r: 4, fill: "#a855f7" }}
        />
        <Area
          type="monotone"
          dataKey="avg_disk"
          name="Disk"
          stroke="#10b981"
          strokeWidth={1.5}
          fill="url(#diskGrad)"
          dot={false}
          activeDot={{ r: 4, fill: "#10b981" }}
        />
      </AreaChart>
    </ResponsiveContainer>
  );
}
