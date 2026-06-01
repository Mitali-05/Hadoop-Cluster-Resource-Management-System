// src/pages/MLInsights.tsx
import React, { useEffect, useState } from "react";
import { SchedulerComparison } from "../components/SchedulerComparison";
import {
  fetchAnomalies, fetchForecast, fetchScalingRecommendations,
  Anomaly, ScalingRecommendation,
} from "../utils/api";
import {
  LineChart, Line, XAxis, YAxis, CartesianGrid, Tooltip,
  ResponsiveContainer, ReferenceLine,
} from "recharts";
import { Brain, TrendingUp, Zap, TriangleAlert, ChevronRight } from "lucide-react";
import { formatDistanceToNow, parseISO, format } from "date-fns";
import clsx from "clsx";

const URGENCY_STYLE: Record<string, string> = {
  high: "border-red-500/40 bg-red-500/10",
  medium: "border-amber-500/40 bg-amber-500/10",
  low: "border-blue-500/40 bg-blue-500/10",
  none: "border-emerald-500/40 bg-emerald-500/10",
};

const ACTION_ICON: Record<string, string> = {
  scale_out: "⬆",
  scale_in: "⬇",
  no_action: "✓",
};

export function MLInsights() {
  const [anomalies, setAnomalies] = useState<Anomaly[]>([]);
  const [forecasts, setForecasts] = useState<any[]>([]);
  const [recommendations, setRecommendations] = useState<ScalingRecommendation[]>([]);
  const [loadingAnomalies, setLoadingAnomalies] = useState(true);
  const [loadingForecasts, setLoadingForecasts] = useState(true);
  const [loadingRecs, setLoadingRecs] = useState(true);

  useEffect(() => {
    fetchAnomalies({ hours: 6 })
      .then((r) => setAnomalies(r.anomalies || []))
      .catch(console.error)
      .finally(() => setLoadingAnomalies(false));

    fetchForecast()
      .then((r) => setForecasts(r.forecasts || []))
      .catch(console.error)
      .finally(() => setLoadingForecasts(false));

    fetchScalingRecommendations()
      .then((r) => setRecommendations(r.recommendations || []))
      .catch(console.error)
      .finally(() => setLoadingRecs(false));
  }, []);

  // Build chart data for anomalies timeline
  const anomalyChartData = anomalies.slice(0, 30).map((a) => ({
    time: format(parseISO(a.timestamp), "HH:mm"),
    value: a.metric_value,
    score: Math.abs(a.anomaly_score) * 100,
    node: a.node_id,
  })).reverse();

  return (
    <div className="min-h-screen bg-slate-900 text-slate-100 px-6 py-6">
      <div className="max-w-screen-2xl mx-auto space-y-6">
        {/* Header */}
        <div className="flex items-center gap-3">
          <Brain size={20} className="text-purple-400" />
          <div>
            <h1 className="text-lg font-bold text-slate-100">ML Insights</h1>
            <p className="text-xs text-slate-500">
              Anomaly detection · Load forecasting · Auto-scaling recommendations
            </p>
          </div>
        </div>

        <div className="grid grid-cols-1 xl:grid-cols-3 gap-6">
          {/* Left: Anomalies + Forecasts */}
          <div className="xl:col-span-2 space-y-6">
            {/* Anomaly Detection */}
            <div className="bg-slate-800 border border-slate-700 rounded-xl p-5">
              <div className="flex items-center gap-2 mb-4">
                <TriangleAlert size={15} className="text-amber-400" />
                <h2 className="text-sm font-semibold text-slate-200">
                  Anomaly Detection
                </h2>
                <span className="text-xs text-slate-500">IsolationForest — last 6h</span>
                <span className={clsx(
                  "ml-auto text-xs px-2 py-0.5 rounded-full",
                  anomalies.length > 0
                    ? "bg-amber-500/20 text-amber-300"
                    : "bg-emerald-500/20 text-emerald-300"
                )}>
                  {anomalies.length} detected
                </span>
              </div>

              {/* Chart */}
              {anomalyChartData.length > 0 ? (
                <ResponsiveContainer width="100%" height={180}>
                  <LineChart data={anomalyChartData} margin={{ top: 5, right: 10, left: -25, bottom: 0 }}>
                    <CartesianGrid strokeDasharray="3 3" stroke="#1e293b" />
                    <XAxis dataKey="time" tick={{ fill: "#64748b", fontSize: 10 }} tickLine={false} axisLine={false} />
                    <YAxis tick={{ fill: "#64748b", fontSize: 10 }} tickLine={false} axisLine={false} />
                    <Tooltip
                      contentStyle={{ background: "#1e293b", border: "1px solid #334155", borderRadius: 8, fontSize: 11 }}
                      formatter={(v: any, name: string) => [
                        name === "value" ? `${v?.toFixed(1)}%` : `${v?.toFixed(1)}`,
                        name === "value" ? "CPU %" : "Anomaly Score"
                      ]}
                    />
                    <ReferenceLine y={85} stroke="#ef4444" strokeDasharray="4 4" strokeWidth={1} />
                    <Line
                      type="monotone"
                      dataKey="value"
                      stroke="#f59e0b"
                      strokeWidth={2}
                      dot={(props: any) => {
                        const { cx, cy, payload } = props;
                        if (payload.score > 40) {
                          return <circle key={`dot-${cx}-${cy}`} cx={cx} cy={cy} r={5} fill="#ef4444" stroke="#1e293b" strokeWidth={2} />;
                        }
                        return <circle key={`dot-${cx}-${cy}`} cx={cx} cy={cy} r={2} fill="#f59e0b" />;
                      }}
                    />
                  </LineChart>
                </ResponsiveContainer>
              ) : (
                <div className="h-40 flex items-center justify-center text-slate-500 text-sm">
                  {loadingAnomalies ? "Running anomaly detection..." : "No anomalies detected in last 6 hours ✓"}
                </div>
              )}

              {/* Anomaly list */}
              {anomalies.length > 0 && (
                <div className="mt-4 space-y-1.5 max-h-48 overflow-y-auto">
                  {anomalies.slice(0, 10).map((a, i) => (
                    <div
                      key={i}
                      className={clsx(
                        "flex items-center justify-between text-xs px-3 py-2 rounded-lg border",
                        a.severity === "high"
                          ? "bg-red-500/10 border-red-500/30"
                          : a.severity === "medium"
                          ? "bg-amber-500/10 border-amber-500/30"
                          : "bg-slate-700/50 border-slate-600"
                      )}
                    >
                      <div className="flex items-center gap-3">
                        <span className="font-mono text-slate-300">{a.node_id}</span>
                        <span className="text-slate-500">{a.metric}</span>
                        <span className="font-mono font-semibold text-white">
                          {a.metric_value?.toFixed(1)}%
                        </span>
                      </div>
                      <div className="flex items-center gap-2 text-slate-500">
                        <span>score: {Math.abs(a.anomaly_score).toFixed(3)}</span>
                        <span>{formatDistanceToNow(parseISO(a.timestamp), { addSuffix: true })}</span>
                      </div>
                    </div>
                  ))}
                </div>
              )}
            </div>

            {/* Forecasts */}
            <div className="bg-slate-800 border border-slate-700 rounded-xl p-5">
              <div className="flex items-center gap-2 mb-4">
                <TrendingUp size={15} className="text-blue-400" />
                <h2 className="text-sm font-semibold text-slate-200">
                  Load Forecast
                </h2>
                <span className="text-xs text-slate-500">Ridge regression — 15/30/60min ahead</span>
              </div>

              {loadingForecasts ? (
                <div className="h-32 flex items-center justify-center text-slate-500 text-sm">
                  Computing forecasts...
                </div>
              ) : forecasts.length === 0 ? (
                <div className="h-32 flex items-center justify-center text-slate-500 text-sm">
                  Insufficient data for forecasting. Run simulation for a few minutes.
                </div>
              ) : (
                <div className="space-y-3">
                  {forecasts.slice(0, 5).map((f) => {
                    const cpuPreds = f.predictions.filter((p: any) => p.metric === "cpu_percent");
                    const memPreds = f.predictions.filter((p: any) => p.metric === "memory_percent");
                    return (
                      <div key={f.node_id} className="bg-slate-700/40 rounded-lg p-3">
                        <div className="font-mono text-sm text-slate-200 mb-2">{f.node_id}</div>
                        <div className="grid grid-cols-2 gap-4">
                          {/* CPU predictions */}
                          <div>
                            <div className="text-xs text-slate-500 mb-1">CPU Forecast</div>
                            <div className="flex gap-2">
                              {[15, 30, 60].map((horizon) => {
                                const pred = cpuPreds.find((p: any) => p.horizon_minutes === horizon);
                                const val = pred?.predicted_value ?? null;
                                return (
                                  <div key={horizon} className="text-center">
                                    <div className={clsx(
                                      "text-sm font-bold font-mono",
                                      val && val > 85 ? "text-red-400" : val && val > 70 ? "text-amber-400" : "text-blue-400"
                                    )}>
                                      {val !== null ? `${val.toFixed(1)}%` : "—"}
                                    </div>
                                    <div className="text-[10px] text-slate-600">{horizon}m</div>
                                  </div>
                                );
                              })}
                            </div>
                          </div>
                          {/* Memory predictions */}
                          <div>
                            <div className="text-xs text-slate-500 mb-1">Memory Forecast</div>
                            <div className="flex gap-2">
                              {[15, 30, 60].map((horizon) => {
                                const pred = memPreds.find((p: any) => p.horizon_minutes === horizon);
                                const val = pred?.predicted_value ?? null;
                                return (
                                  <div key={horizon} className="text-center">
                                    <div className={clsx(
                                      "text-sm font-bold font-mono",
                                      val && val > 90 ? "text-red-400" : val && val > 75 ? "text-amber-400" : "text-purple-400"
                                    )}>
                                      {val !== null ? `${val.toFixed(1)}%` : "—"}
                                    </div>
                                    <div className="text-[10px] text-slate-600">{horizon}m</div>
                                  </div>
                                );
                              })}
                            </div>
                          </div>
                        </div>
                      </div>
                    );
                  })}
                </div>
              )}
            </div>
          </div>

          {/* Right: Scaling Recs + Scheduler */}
          <div className="space-y-6">
            {/* Auto-scaling recommendations */}
            <div className="bg-slate-800 border border-slate-700 rounded-xl p-5">
              <div className="flex items-center gap-2 mb-4">
                <Zap size={15} className="text-emerald-400" />
                <h2 className="text-sm font-semibold text-slate-200">
                  Auto-scaling
                </h2>
              </div>

              {loadingRecs ? (
                <div className="text-sm text-slate-500 text-center py-6">
                  Analyzing cluster capacity...
                </div>
              ) : (
                <div className="space-y-3">
                  {recommendations.map((rec, i) => (
                    <div
                      key={i}
                      className={clsx(
                        "border rounded-xl p-3",
                        URGENCY_STYLE[rec.urgency] || URGENCY_STYLE.none
                      )}
                    >
                      <div className="flex items-center gap-2 mb-1.5">
                        <span className="text-lg">{ACTION_ICON[rec.action] || "?"}</span>
                        <span className="text-sm font-semibold text-slate-200 capitalize">
                          {rec.action.replace(/_/g, " ")}
                        </span>
                        {rec.urgency !== "none" && (
                          <span className={clsx(
                            "ml-auto text-[10px] px-2 py-0.5 rounded-full font-medium uppercase",
                            rec.urgency === "high" ? "bg-red-500/20 text-red-300" :
                            rec.urgency === "medium" ? "bg-amber-500/20 text-amber-300" :
                            "bg-blue-500/20 text-blue-300"
                          )}>
                            {rec.urgency}
                          </span>
                        )}
                      </div>
                      <p className="text-xs text-slate-400 leading-relaxed">{rec.reason}</p>
                      <div className="flex items-start gap-1 mt-2">
                        <ChevronRight size={12} className="text-blue-400 mt-0.5 flex-shrink-0" />
                        <p className="text-xs text-blue-300">{rec.suggestion}</p>
                      </div>
                      {rec.affected_nodes && rec.affected_nodes.length > 0 && (
                        <div className="flex flex-wrap gap-1 mt-2">
                          {rec.affected_nodes.map((n) => (
                            <span key={n} className="text-[10px] font-mono bg-slate-700 text-slate-400 px-1.5 py-0.5 rounded">
                              {n}
                            </span>
                          ))}
                        </div>
                      )}
                    </div>
                  ))}
                </div>
              )}
            </div>

            {/* Scheduler comparison */}
            <div className="bg-slate-800 border border-slate-700 rounded-xl p-5">
              <div className="flex items-center gap-2 mb-4">
                <Brain size={15} className="text-purple-400" />
                <h2 className="text-sm font-semibold text-slate-200">
                  Scheduler Analysis
                </h2>
              </div>
              <SchedulerComparison />
            </div>
          </div>
        </div>
      </div>
    </div>
  );
}
