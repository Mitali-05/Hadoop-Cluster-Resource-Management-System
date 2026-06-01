// src/pages/Dashboard.tsx
import React, { useEffect, useState } from "react";
import { NodeCard } from "../components/NodeCard";
import { MetricsChart } from "../components/MetricsChart";
import { AlertPanel } from "../components/AlertPanel";
import { LoadBalanceChart } from "../components/LoadBalanceChart";
import { useWebSocket } from "../hooks/useWebSocket";
import { fetchNodes, NodeData, ClusterSummary } from "../utils/api";
import { Activity, Server, Cpu, MemoryStick, AlertTriangle, Wifi, WifiOff } from "lucide-react";
import clsx from "clsx";

const WS_URL = process.env.REACT_APP_WS_URL || "ws://localhost:8000";

function StatCard({
  label, value, sub, icon, color,
}: {
  label: string; value: string | number; sub?: string; icon: React.ReactNode; color: string;
}) {
  return (
    <div className="bg-slate-800 border border-slate-700 rounded-xl p-4">
      <div className="flex items-center justify-between mb-3">
        <span className="text-xs text-slate-500 font-medium uppercase tracking-wider">{label}</span>
        <div className={clsx("p-1.5 rounded-lg", color)}>{icon}</div>
      </div>
      <div className="text-2xl font-bold font-mono text-slate-100">{value}</div>
      {sub && <div className="text-xs text-slate-500 mt-1">{sub}</div>}
    </div>
  );
}

export function Dashboard() {
  const [nodes, setNodes] = useState<NodeData[]>([]);
  const [cluster, setCluster] = useState<ClusterSummary | null>(null);
  const [selectedNode, setSelectedNode] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);

  const { status: wsStatus, liveMetrics } = useWebSocket(`${WS_URL}/ws/metrics`);

  // Load initial data
  useEffect(() => {
    fetchNodes()
      .then((res) => {
        setNodes(res.nodes);
        setCluster(res.cluster);
        if (res.nodes.length > 0 && !selectedNode) {
          setSelectedNode(res.nodes[0].node_id);
        }
      })
      .catch(console.error)
      .finally(() => setLoading(false));
  }, []);

  // Merge live WebSocket updates into node list
  useEffect(() => {
    if (Object.keys(liveMetrics).length === 0) return;
    setNodes((prev) =>
      prev.map((node) => {
        const live = liveMetrics[node.node_id];
        if (!live) return node;
        return {
          ...node,
          cpu_percent: live.cpu_percent ?? node.cpu_percent,
          memory_percent: live.memory_percent ?? node.memory_percent,
          disk_percent: live.disk_percent ?? node.disk_percent,
          load_avg_1m: live.load_avg_1m ?? node.load_avg_1m,
          net_bytes_recv_per_sec: live.net_bytes_recv_per_sec ?? node.net_bytes_recv_per_sec,
          status: "healthy",
        };
      })
    );
  }, [liveMetrics]);

  return (
    <div className="min-h-screen bg-slate-900 text-slate-100">
      {/* Top bar */}
      <header className="bg-slate-800/80 backdrop-blur-sm border-b border-slate-700 px-6 py-3 sticky top-0 z-10">
        <div className="max-w-screen-2xl mx-auto flex items-center justify-between">
          <div className="flex items-center gap-3">
            <div className="w-7 h-7 bg-blue-500 rounded-lg flex items-center justify-center">
              <Activity size={15} className="text-white" />
            </div>
            <div>
              <h1 className="font-bold text-slate-100 text-sm leading-none">
                Hadoop Monitor
              </h1>
              <p className="text-[10px] text-slate-500 mt-0.5">
                Cluster Resource Utilization Dashboard
              </p>
            </div>
          </div>
          <div className="flex items-center gap-2">
            <div className={clsx(
              "flex items-center gap-1.5 text-xs px-2.5 py-1 rounded-full",
              wsStatus === "connected"
                ? "bg-emerald-500/15 text-emerald-400"
                : "bg-red-500/15 text-red-400"
            )}>
              {wsStatus === "connected" ? <Wifi size={11} /> : <WifiOff size={11} />}
              {wsStatus === "connected" ? "Live" : wsStatus}
            </div>
          </div>
        </div>
      </header>

      <div className="max-w-screen-2xl mx-auto px-6 py-6 space-y-6">
        {/* Cluster stats row */}
        {cluster && (
          <div className="grid grid-cols-2 lg:grid-cols-4 gap-4">
            <StatCard
              label="Total Nodes"
              value={cluster.total_nodes}
              sub={`${cluster.healthy_nodes} healthy`}
              icon={<Server size={14} className="text-blue-400" />}
              color="bg-blue-500/15"
            />
            <StatCard
              label="Avg CPU"
              value={`${cluster.avg_cpu.toFixed(1)}%`}
              sub={`Peak: ${cluster.max_cpu.toFixed(1)}%`}
              icon={<Cpu size={14} className="text-amber-400" />}
              color="bg-amber-500/15"
            />
            <StatCard
              label="Avg Memory"
              value={`${cluster.avg_memory.toFixed(1)}%`}
              sub={`Peak: ${cluster.max_memory.toFixed(1)}%`}
              icon={<MemoryStick size={14} className="text-purple-400" />}
              color="bg-purple-500/15"
            />
            <StatCard
              label="Balance Score"
              value={cluster.balance_status.replace(/_/g, " ")}
              sub={`CV: ${(cluster.balance_cv * 100).toFixed(1)}%`}
              icon={<AlertTriangle size={14} className={
                cluster.balance_cv < 0.15 ? "text-emerald-400" :
                cluster.balance_cv < 0.3 ? "text-amber-400" : "text-red-400"
              } />}
              color={
                cluster.balance_cv < 0.15 ? "bg-emerald-500/15" :
                cluster.balance_cv < 0.3 ? "bg-amber-500/15" : "bg-red-500/15"
              }
            />
          </div>
        )}

        <div className="grid grid-cols-1 xl:grid-cols-3 gap-6">
          {/* Node grid */}
          <div className="xl:col-span-2 space-y-4">
            <h2 className="text-sm font-semibold text-slate-300 flex items-center gap-2">
              <Server size={14} className="text-slate-500" />
              DataNodes
              <span className="text-xs text-slate-600 font-normal">
                ({nodes.length} nodes — click to inspect)
              </span>
            </h2>
            {loading ? (
              <div className="grid grid-cols-2 md:grid-cols-3 gap-3">
                {[...Array(6)].map((_, i) => (
                  <div key={i} className="h-44 bg-slate-800 rounded-xl animate-pulse" />
                ))}
              </div>
            ) : (
              <div className="grid grid-cols-2 md:grid-cols-3 gap-3">
                {nodes.map((node) => (
                  <NodeCard
                    key={node.node_id}
                    node={node}
                    selected={selectedNode === node.node_id}
                    onClick={() => setSelectedNode(node.node_id)}
                  />
                ))}
              </div>
            )}

            {/* Selected node chart */}
            {selectedNode && (
              <div className="bg-slate-800 border border-slate-700 rounded-xl p-4">
                <div className="flex items-center justify-between mb-4">
                  <h3 className="text-sm font-semibold text-slate-200">
                    {selectedNode} — Metrics History
                  </h3>
                  <span className="text-xs text-slate-500">Last 1 hour</span>
                </div>
                <MetricsChart nodeId={selectedNode} hours={1} />
              </div>
            )}
          </div>

          {/* Right panel */}
          <div className="space-y-4">
            {/* Alerts */}
            <div className="bg-slate-800 border border-slate-700 rounded-xl p-4">
              <h3 className="text-sm font-semibold text-slate-200 mb-4 flex items-center gap-2">
                <AlertTriangle size={14} className="text-amber-400" />
                Active Alerts
              </h3>
              <AlertPanel maxItems={8} />
            </div>

            {/* Load balance */}
            <div className="bg-slate-800 border border-slate-700 rounded-xl p-4">
              <h3 className="text-sm font-semibold text-slate-200 mb-4 flex items-center gap-2">
                <Activity size={14} className="text-blue-400" />
                Load Distribution
              </h3>
              <LoadBalanceChart />
            </div>
          </div>
        </div>
      </div>
    </div>
  );
}
