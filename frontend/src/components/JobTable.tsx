// src/components/JobTable.tsx
import React, { useEffect, useState } from "react";
import { YarnJob, fetchJobs } from "../utils/api";
import clsx from "clsx";
import { RefreshCw } from "lucide-react";

const STATE_STYLE: Record<string, string> = {
  RUNNING: "bg-blue-500/20 text-blue-300 border-blue-500/30",
  SUCCEEDED: "bg-emerald-500/20 text-emerald-300 border-emerald-500/30",
  FAILED: "bg-red-500/20 text-red-300 border-red-500/30",
  KILLED: "bg-slate-500/20 text-slate-300 border-slate-500/30",
  SUBMITTED: "bg-amber-500/20 text-amber-300 border-amber-500/30",
};

interface Props {
  stateFilter?: string;
  limit?: number;
}

export function JobTable({ stateFilter, limit = 20 }: Props) {
  const [jobs, setJobs] = useState<YarnJob[]>([]);
  const [summary, setSummary] = useState<Record<string, number>>({});
  const [loading, setLoading] = useState(true);
  const [activeFilter, setActiveFilter] = useState<string | undefined>(stateFilter);

  const load = () => {
    fetchJobs({ state: activeFilter, limit, hours: 24 })
      .then((res) => {
        setJobs(res.jobs);
        setSummary(res.summary || {});
      })
      .catch(console.error)
      .finally(() => setLoading(false));
  };

  useEffect(() => {
    load();
    const interval = setInterval(load, 15000);
    return () => clearInterval(interval);
  }, [activeFilter, limit]);

  const filters = ["All", "RUNNING", "SUCCEEDED", "FAILED"];

  return (
    <div>
      {/* Filter tabs + stats */}
      <div className="flex items-center justify-between mb-4">
        <div className="flex gap-1">
          {filters.map((f) => {
            const val = f === "All" ? undefined : f;
            const count = f === "All"
              ? Object.values(summary).reduce((a, b) => a + b, 0)
              : summary[f] || 0;
            return (
              <button
                key={f}
                onClick={() => setActiveFilter(val)}
                className={clsx(
                  "text-xs px-3 py-1 rounded-full border transition-colors",
                  activeFilter === val
                    ? "bg-blue-500/20 text-blue-300 border-blue-500/40"
                    : "text-slate-400 border-slate-700 hover:border-slate-500"
                )}
              >
                {f} {count > 0 && <span className="ml-1 opacity-70">{count}</span>}
              </button>
            );
          })}
        </div>
        <button
          onClick={load}
          className="text-slate-500 hover:text-slate-300 transition-colors"
        >
          <RefreshCw size={14} className={loading ? "animate-spin" : ""} />
        </button>
      </div>

      {/* Table */}
      <div className="overflow-x-auto">
        <table className="w-full text-xs">
          <thead>
            <tr className="text-slate-500 border-b border-slate-700">
              <th className="text-left py-2 pr-4 font-medium">Job</th>
              <th className="text-left py-2 pr-4 font-medium">Queue</th>
              <th className="text-left py-2 pr-4 font-medium">State</th>
              <th className="text-left py-2 pr-4 font-medium">Progress</th>
              <th className="text-left py-2 pr-4 font-medium">Duration</th>
              <th className="text-left py-2 font-medium">Resources</th>
            </tr>
          </thead>
          <tbody>
            {jobs.map((job) => (
              <tr
                key={job.job_id}
                className="border-b border-slate-700/50 hover:bg-slate-700/30 transition-colors"
              >
                <td className="py-2.5 pr-4">
                  <div className="font-mono text-slate-200 truncate max-w-[160px]">
                    {job.job_name}
                  </div>
                  <div className="text-slate-600 font-mono text-[10px] mt-0.5 truncate max-w-[160px]">
                    {job.job_id}
                  </div>
                </td>
                <td className="py-2.5 pr-4">
                  <span className="bg-slate-700 text-slate-300 px-2 py-0.5 rounded text-[10px]">
                    {job.queue}
                  </span>
                </td>
                <td className="py-2.5 pr-4">
                  <span
                    className={clsx(
                      "px-2 py-0.5 rounded-full border text-[10px] font-medium",
                      STATE_STYLE[job.state] || STATE_STYLE.SUBMITTED
                    )}
                  >
                    {job.state}
                  </span>
                </td>
                <td className="py-2.5 pr-4">
                  <div className="flex items-center gap-2">
                    <div className="w-16 h-1.5 bg-slate-700 rounded-full overflow-hidden">
                      <div
                        className={clsx(
                          "h-full rounded-full",
                          job.state === "FAILED"
                            ? "bg-red-500"
                            : job.state === "SUCCEEDED"
                            ? "bg-emerald-500"
                            : "bg-blue-500"
                        )}
                        style={{ width: `${job.progress}%` }}
                      />
                    </div>
                    <span className="text-slate-400 font-mono">
                      {job.progress.toFixed(0)}%
                    </span>
                  </div>
                </td>
                <td className="py-2.5 pr-4 font-mono text-slate-400">
                  {job.elapsed_human}
                </td>
                <td className="py-2.5">
                  <span className="text-slate-500 font-mono">
                    {job.resources.allocated_vcores}v / {(job.resources.allocated_mb / 1024).toFixed(0)}GB
                  </span>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
        {jobs.length === 0 && !loading && (
          <div className="text-center py-10 text-slate-500 text-sm">
            No jobs found for this filter
          </div>
        )}
      </div>
    </div>
  );
}
