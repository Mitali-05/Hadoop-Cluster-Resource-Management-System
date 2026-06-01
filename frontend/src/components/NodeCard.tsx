// src/components/NodeCard.tsx
import React from "react";
import { NodeData } from "../utils/api";
import { Cpu, MemoryStick, HardDrive, Activity, Wifi, WifiOff } from "lucide-react";
import clsx from "clsx";

interface Props {
  node: NodeData;
  onClick?: () => void;
  selected?: boolean;
}

function GaugeBar({
  value,
  label,
  icon,
}: {
  value: number | null;
  label: string;
  icon: React.ReactNode;
}) {
  const pct = value ?? 0;
  const color =
    pct >= 90
      ? "bg-red-500"
      : pct >= 75
      ? "bg-amber-400"
      : pct >= 50
      ? "bg-blue-400"
      : "bg-emerald-400";

  return (
    <div className="mb-2">
      <div className="flex items-center justify-between text-xs mb-1">
        <span className="flex items-center gap-1 text-slate-400">
          {icon}
          {label}
        </span>
        <span
          className={clsx(
            "font-mono font-semibold",
            pct >= 90
              ? "text-red-400"
              : pct >= 75
              ? "text-amber-400"
              : "text-slate-200"
          )}
        >
          {value !== null ? `${pct.toFixed(1)}%` : "—"}
        </span>
      </div>
      <div className="h-1.5 bg-slate-700 rounded-full overflow-hidden">
        <div
          className={clsx("h-full rounded-full transition-all duration-700", color)}
          style={{ width: `${pct}%` }}
        />
      </div>
    </div>
  );
}

export function NodeCard({ node, onClick, selected }: Props) {
  const statusColor = {
    healthy: "bg-emerald-500",
    degraded: "bg-amber-400",
    unreachable: "bg-red-500",
    unknown: "bg-slate-500",
  }[node.status];

  const statusText = {
    healthy: "Healthy",
    degraded: "Degraded",
    unreachable: "Unreachable",
    unknown: "Unknown",
  }[node.status];

  return (
    <div
      onClick={onClick}
      className={clsx(
        "bg-slate-800 border rounded-xl p-4 cursor-pointer transition-all duration-200",
        "hover:border-blue-500/60 hover:bg-slate-750 hover:shadow-lg hover:shadow-blue-500/5",
        selected
          ? "border-blue-500 ring-1 ring-blue-500/30"
          : "border-slate-700"
      )}
    >
      {/* Header */}
      <div className="flex items-start justify-between mb-3">
        <div>
          <h3 className="font-semibold text-slate-100 text-sm font-mono">
            {node.node_id}
          </h3>
          <p className="text-xs text-slate-500 mt-0.5">{node.ip_address || node.hostname}</p>
        </div>
        <div className="flex items-center gap-1.5">
          <div className={clsx("w-2 h-2 rounded-full", statusColor)} />
          <span className={clsx(
            "text-xs font-medium",
            node.status === "healthy"
              ? "text-emerald-400"
              : node.status === "degraded"
              ? "text-amber-400"
              : "text-red-400"
          )}>
            {statusText}
          </span>
        </div>
      </div>

      {/* Rack badge */}
      {node.rack && (
        <div className="mb-3">
          <span className="text-xs bg-slate-700 text-slate-400 px-2 py-0.5 rounded-full">
            {node.rack}
          </span>
        </div>
      )}

      {/* Gauges */}
      <GaugeBar
        value={node.cpu_percent}
        label="CPU"
        icon={<Cpu size={10} />}
      />
      <GaugeBar
        value={node.memory_percent}
        label="Memory"
        icon={<MemoryStick size={10} />}
      />
      <GaugeBar
        value={node.disk_percent}
        label="Disk"
        icon={<HardDrive size={10} />}
      />

      {/* Footer stats */}
      <div className="flex items-center justify-between mt-3 pt-3 border-t border-slate-700">
        <div className="flex items-center gap-1 text-xs text-slate-500">
          <Activity size={10} />
          <span>Load: {node.load_avg_1m?.toFixed(2) ?? "—"}</span>
        </div>
        {node.net_bytes_recv_per_sec !== undefined ? (
          <div className="flex items-center gap-1 text-xs text-slate-500">
            <Wifi size={10} />
            <span>
              {formatBytes(node.net_bytes_recv_per_sec)}/s
            </span>
          </div>
        ) : (
          <WifiOff size={10} className="text-slate-600" />
        )}
      </div>
    </div>
  );
}

function formatBytes(bytes: number): string {
  if (bytes < 1024) return `${bytes}B`;
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)}KB`;
  return `${(bytes / (1024 * 1024)).toFixed(1)}MB`;
}
