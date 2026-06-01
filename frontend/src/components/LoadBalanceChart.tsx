// src/components/LoadBalanceChart.tsx
import React, { useEffect, useState } from "react";
import {
  BarChart,
  Bar,
  XAxis,
  YAxis,
  CartesianGrid,
  Tooltip,
  ResponsiveContainer,
  Cell,
  ReferenceLine,
} from "recharts";
import { fetchLoadBalance } from "../utils/api";
import clsx from "clsx";

interface NodeBalance {
  node_id: string;
  cpu_percent: number;
  memory_percent: number;
  role: "overloaded" | "underloaded" | "normal";
}

const CustomTooltip = ({ active, payload, label }: any) => {
  if (!active || !payload?.length) return null;
  return (
    <div className="bg-slate-800 border border-slate-600 rounded-lg p-3 text-xs shadow-xl">
      <p className="font-mono font-semibold text-slate-200 mb-1">{label}</p>
      {payload.map((p: any) => (
        <div key={p.name} className="flex justify-between gap-4">
          <span className="text-slate-400">{p.name}</span>
          <span className="font-mono text-white">{p.value?.toFixed(1)}%</span>
        </div>
      ))}
    </div>
  );
};

function getBarColor(role: string, metric: "cpu" | "mem") {
  if (role === "overloaded") return metric === "cpu" ? "#ef4444" : "#f97316";
  if (role === "underloaded") return metric === "cpu" ? "#22d3ee" : "#818cf8";
  return metric === "cpu" ? "#3b82f6" : "#a855f7";
}

export function LoadBalanceChart() {
  const [data, setData] = useState<NodeBalance[]>([]);
  const [analysis, setAnalysis] = useState<any>(null);
  const [suggestions, setSuggestions] = useState<string[]>([]);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    const load = () => {
      fetchLoadBalance()
        .then((res) => {
          setData(res.nodes || []);
          setAnalysis(res.analysis);
          setSuggestions(res.suggestions || []);
        })
        .catch(console.error)
        .finally(() => setLoading(false));
    };
    load();
    const interval = setInterval(load, 20000);
    return () => clearInterval(interval);
  }, []);

  if (loading) {
    return (
      <div className="h-48 flex items-center justify-center text-slate-500 text-sm">
        Analyzing load distribution...
      </div>
    );
  }

  const chartData = data.map((n) => ({
    node: n.node_id.replace("datanode-", "DN-").replace("namenode-", "NN-"),
    CPU: n.cpu_percent,
    Memory: n.memory_percent,
    role: n.role,
    full_id: n.node_id,
  }));

  const avgCpu = analysis?.avg_cpu ?? 0;

  return (
    <div>
      {/* Balance status */}
      {analysis && (
        <div className="flex items-center gap-4 mb-4 text-xs">
          <div className="flex items-center gap-1.5">
            <span className="text-slate-500">Balance CV:</span>
            <span
              className={clsx(
                "font-mono font-semibold",
                analysis.cv > 0.3
                  ? "text-red-400"
                  : analysis.cv > 0.15
                  ? "text-amber-400"
                  : "text-emerald-400"
              )}
            >
              {(analysis.cv * 100).toFixed(1)}%
            </span>
          </div>
          <div className="flex items-center gap-1.5">
            <span className="text-slate-500">Status:</span>
            <span
              className={clsx(
                "px-2 py-0.5 rounded-full text-[10px] font-medium",
                analysis.status === "balanced"
                  ? "bg-emerald-500/20 text-emerald-300"
                  : analysis.status === "slightly_imbalanced"
                  ? "bg-amber-500/20 text-amber-300"
                  : "bg-red-500/20 text-red-300"
              )}
            >
              {analysis.status?.replace(/_/g, " ")}
            </span>
          </div>
        </div>
      )}

      <ResponsiveContainer width="100%" height={200}>
        <BarChart data={chartData} margin={{ top: 5, right: 5, left: -25, bottom: 0 }}>
          <CartesianGrid strokeDasharray="3 3" stroke="#1e293b" />
          <XAxis
            dataKey="node"
            tick={{ fill: "#64748b", fontSize: 10 }}
            tickLine={false}
            axisLine={false}
          />
          <YAxis
            domain={[0, 100]}
            tick={{ fill: "#64748b", fontSize: 10 }}
            tickLine={false}
            axisLine={false}
            tickFormatter={(v) => `${v}%`}
          />
          <Tooltip content={<CustomTooltip />} />
          <ReferenceLine
            y={avgCpu}
            stroke="#f59e0b"
            strokeDasharray="4 4"
            strokeWidth={1.5}
            label={{ value: "avg", fill: "#f59e0b", fontSize: 9, position: "right" }}
          />
          <Bar dataKey="CPU" radius={[3, 3, 0, 0]} maxBarSize={20}>
            {chartData.map((entry, i) => (
              <Cell key={i} fill={getBarColor(entry.role, "cpu")} />
            ))}
          </Bar>
          <Bar dataKey="Memory" radius={[3, 3, 0, 0]} maxBarSize={20}>
            {chartData.map((entry, i) => (
              <Cell key={i} fill={getBarColor(entry.role, "mem")} />
            ))}
          </Bar>
        </BarChart>
      </ResponsiveContainer>

      {/* Suggestions */}
      {suggestions.length > 0 && (
        <div className="mt-3 space-y-1">
          {suggestions.map((s, i) => (
            <p key={i} className="text-xs text-slate-400 flex gap-2">
              <span className="text-blue-400 flex-shrink-0">→</span>
              <span>{s}</span>
            </p>
          ))}
        </div>
      )}
    </div>
  );
}
