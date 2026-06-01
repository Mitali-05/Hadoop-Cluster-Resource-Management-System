// src/utils/api.ts
import axios from "axios";

const BASE_URL = process.env.REACT_APP_API_URL || "http://localhost:8000";

export const api = axios.create({
  baseURL: `${BASE_URL}/api/v1`,
  timeout: 15000,
  headers: { "Content-Type": "application/json" },
});

// ── Types ─────────────────────────────────────────────────
export interface NodeData {
  node_id: string;
  hostname: string;
  ip_address?: string;
  rack?: string;
  status: "healthy" | "degraded" | "unreachable" | "unknown";
  cpu_percent: number | null;
  cpu_user?: number;
  cpu_system?: number;
  memory_percent: number | null;
  memory_total_gb?: number;
  memory_used_gb?: number;
  disk_percent: number | null;
  disk_total_gb?: number;
  load_avg_1m?: number;
  load_avg_5m?: number;
  net_bytes_sent_per_sec?: number;
  net_bytes_recv_per_sec?: number;
  last_seen?: string;
}

export interface ClusterSummary {
  total_nodes: number;
  healthy_nodes: number;
  avg_cpu: number;
  avg_memory: number;
  max_cpu: number;
  max_memory: number;
  balance_cv: number;
  balance_status: string;
  balance_recommendation: string;
}

export interface NodesResponse {
  nodes: NodeData[];
  cluster: ClusterSummary;
  as_of: string;
}

export interface MetricDataPoint {
  timestamp: string;
  avg_cpu: number;
  max_cpu: number;
  avg_memory: number;
  avg_disk: number;
  avg_load: number;
  samples: number;
}

export interface YarnJob {
  timestamp: string;
  job_id: string;
  job_name: string;
  state: "RUNNING" | "SUCCEEDED" | "FAILED" | "KILLED" | "SUBMITTED";
  queue: string;
  user: string;
  elapsed_sec: number;
  elapsed_human: string;
  maps: { total: number; completed: number };
  reduces: { total: number; completed: number };
  resources: { allocated_mb: number; allocated_vcores: number };
  progress: number;
}

export interface Alert {
  id: number;
  timestamp: string;
  node_id: string;
  alert_type: string;
  severity: "critical" | "warning" | "info";
  metric_value: number;
  threshold_value: number;
  message: string;
  resolved: boolean;
  resolved_at?: string;
}

export interface Anomaly {
  timestamp: string;
  node_id: string;
  metric: string;
  metric_value: number;
  anomaly_score: number;
  severity: string;
}

export interface Prediction {
  timestamp: string;
  metric: string;
  predicted_value: number;
  horizon_minutes: number;
  model_version: string;
}

export interface ScalingRecommendation {
  action: "scale_out" | "scale_in" | "no_action";
  reason: string;
  affected_nodes?: string[];
  suggestion: string;
  urgency: "high" | "medium" | "low" | "none";
}

export interface SchedulerComparison {
  simulation_params: { n_jobs: number; cluster_vcores: number; cluster_memory_mb: number };
  fifo: {
    scheduler: string;
    jobs_completed: number;
    avg_wait_ms: number;
    median_wait_ms: number;
    max_wait_ms: number;
    p95_wait_ms: number;
    total_time_ms: number;
    by_queue: Record<string, { count: number; avg_wait_ms: number }>;
  };
  capacity: {
    scheduler: string;
    jobs_completed: number;
    avg_wait_ms: number;
    median_wait_ms: number;
    max_wait_ms: number;
    p95_wait_ms: number;
    total_time_ms: number;
    by_queue: Record<string, { count: number; avg_wait_ms: number }>;
  };
  comparison: {
    wait_time_improvement_pct: number;
    total_time_improvement_pct: number;
    recommendation: string;
  };
}

// ── API Calls ─────────────────────────────────────────────
export const fetchNodes = (): Promise<NodesResponse> =>
  api.get("/nodes").then((r) => r.data);

export const fetchNodeMetrics = (
  nodeId: string,
  hours = 1,
  bucket = "1 minute"
): Promise<{ node_id: string; data: MetricDataPoint[] }> =>
  api.get(`/nodes/${nodeId}/metrics`, { params: { hours, bucket } }).then((r) => r.data);

export const fetchLoadBalance = () =>
  api.get("/load-balance").then((r) => r.data);

export const fetchJobs = (params?: {
  state?: string;
  queue?: string;
  hours?: number;
  limit?: number;
}) => api.get("/jobs", { params }).then((r) => r.data);

export const fetchJobStats = (hours = 24) =>
  api.get("/jobs/stats", { params: { hours } }).then((r) => r.data);

export const fetchAlerts = (params?: {
  resolved?: boolean;
  severity?: string;
  hours?: number;
}) => api.get("/alerts", { params }).then((r) => r.data);

export const resolveAlert = (id: number) =>
  api.post(`/alerts/${id}/resolve`).then((r) => r.data);

export const fetchAnomalies = (params?: { node_id?: string; hours?: number }) =>
  api.get("/ml/anomalies", { params }).then((r) => r.data);

export const fetchForecast = (nodeId?: string) =>
  api.get("/ml/forecast", { params: nodeId ? { node_id: nodeId } : {} }).then((r) => r.data);

export const fetchScalingRecommendations = () =>
  api.get("/ml/scaling-recommendations").then((r) => r.data);

export const fetchSchedulerComparison = (nJobs = 50): Promise<SchedulerComparison> =>
  api.get("/scheduler/compare", { params: { n_jobs: nJobs } }).then((r) => r.data);
