"""
api/routes_metrics.py — Node Metrics REST API
"""

import statistics
from datetime import datetime, timezone, timedelta
from typing import List, Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from aggregator.consumer import get_latest_metrics
from db.connection import get_db

router = APIRouter()


class NodeSummary(BaseModel):
    node_id: str
    hostname: Optional[str]
    status: str
    cpu_percent: Optional[float]
    memory_percent: Optional[float]
    disk_percent: Optional[float]
    load_avg_1m: Optional[float]
    last_seen: Optional[str]


class ClusterSummary(BaseModel):
    total_nodes: int
    healthy_nodes: int
    avg_cpu: float
    avg_memory: float
    max_cpu: float
    max_memory: float
    balance_cv: float
    balance_status: str
    balance_recommendation: str


@router.get("/nodes", response_model=dict)
async def get_nodes(db: AsyncSession = Depends(get_db)):
    """
    Returns latest metrics for all registered nodes plus cluster balance analysis.
    """
    latest = get_latest_metrics()

    now = datetime.now(timezone.utc)
    nodes = []
    cpu_values = []
    mem_values = []

    # Query node registry
    result = await db.execute(
        text("SELECT node_id, hostname, ip_address, rack, last_heartbeat, status FROM node_registry ORDER BY node_id")
    )
    registry = {row[0]: dict(zip(["node_id","hostname","ip_address","rack","last_heartbeat","status"], row)) for row in result.fetchall()}

    # Merge with live metrics
    all_node_ids = set(list(registry.keys()) + list(latest.keys()))
    for node_id in sorted(all_node_ids):
        live = latest.get(node_id, {})
        reg = registry.get(node_id, {})

        cpu = live.get("cpu_percent")
        mem = live.get("memory_percent")
        disk = live.get("disk_percent")
        last_seen_str = live.get("_cached_at") or live.get("timestamp")

        # Determine status
        status = "unknown"
        if last_seen_str:
            try:
                last_seen = datetime.fromisoformat(last_seen_str.replace("Z", "+00:00"))
                age = (now - last_seen).total_seconds()
                status = "healthy" if age < 60 else ("degraded" if age < 300 else "unreachable")
            except Exception:
                pass

        node_data = {
            "node_id": node_id,
            "hostname": live.get("hostname") or reg.get("hostname", node_id),
            "ip_address": reg.get("ip_address"),
            "rack": reg.get("rack", "default"),
            "status": status,
            "cpu_percent": cpu,
            "cpu_user": live.get("cpu_user"),
            "cpu_system": live.get("cpu_system"),
            "memory_percent": mem,
            "memory_total_gb": round(live.get("memory_total", 0) / (1024**3), 2) if live.get("memory_total") else None,
            "memory_used_gb": round(live.get("memory_used", 0) / (1024**3), 2) if live.get("memory_used") else None,
            "disk_percent": disk,
            "disk_total_gb": round(live.get("disk_total", 0) / (1024**3), 2) if live.get("disk_total") else None,
            "load_avg_1m": live.get("load_avg_1m"),
            "load_avg_5m": live.get("load_avg_5m"),
            "net_bytes_sent_per_sec": live.get("net_bytes_sent_per_sec"),
            "net_bytes_recv_per_sec": live.get("net_bytes_recv_per_sec"),
            "last_seen": last_seen_str,
        }
        nodes.append(node_data)

        if cpu is not None:
            cpu_values.append(cpu)
        if mem is not None:
            mem_values.append(mem)

    # Cluster balance
    balance = _compute_balance(cpu_values)

    return {
        "nodes": nodes,
        "cluster": {
            "total_nodes": len(nodes),
            "healthy_nodes": sum(1 for n in nodes if n["status"] == "healthy"),
            "avg_cpu": round(statistics.mean(cpu_values), 2) if cpu_values else 0,
            "avg_memory": round(statistics.mean(mem_values), 2) if mem_values else 0,
            "max_cpu": round(max(cpu_values), 2) if cpu_values else 0,
            "max_memory": round(max(mem_values), 2) if mem_values else 0,
            "balance_cv": balance["cv"],
            "balance_status": balance["status"],
            "balance_recommendation": balance["recommendation"],
        },
        "as_of": now.isoformat(),
    }


@router.get("/nodes/{node_id}/metrics")
async def get_node_metrics(
    node_id: str,
    hours: int = Query(default=1, ge=1, le=168, description="Hours of history"),
    bucket: str = Query(default="1 minute", description="Time bucket for aggregation"),
    db: AsyncSession = Depends(get_db),
):
    """Time-series metrics for a single node."""
    valid_buckets = {"1 minute", "5 minutes", "15 minutes", "1 hour"}
    if bucket not in valid_buckets:
        raise HTTPException(400, f"Invalid bucket. Choose from: {valid_buckets}")

    result = await db.execute(
        text(f"""
            SELECT
                time_bucket(:bucket, time) AS bucket,
                AVG(cpu_percent) AS avg_cpu,
                MAX(cpu_percent) AS max_cpu,
                AVG(memory_percent) AS avg_memory,
                AVG(disk_percent) AS avg_disk,
                AVG(load_avg_1m) AS avg_load,
                COUNT(*) AS samples
            FROM node_metrics
            WHERE node_id = :node_id
              AND time >= NOW() - (:hours || ' hours')::INTERVAL
            GROUP BY bucket
            ORDER BY bucket ASC
        """),
        {"bucket": bucket, "node_id": node_id, "hours": hours},
    )
    rows = result.fetchall()

    return {
        "node_id": node_id,
        "period_hours": hours,
        "bucket": bucket,
        "data": [
            {
                "timestamp": row[0].isoformat(),
                "avg_cpu": round(row[1] or 0, 2),
                "max_cpu": round(row[2] or 0, 2),
                "avg_memory": round(row[3] or 0, 2),
                "avg_disk": round(row[4] or 0, 2),
                "avg_load": round(row[5] or 0, 2),
                "samples": row[6],
            }
            for row in rows
        ],
    }


@router.get("/load-balance")
async def get_load_balance(db: AsyncSession = Depends(get_db)):
    """Detailed load balance analysis across all nodes."""
    latest = get_latest_metrics()

    if not latest:
        return {"status": "no_data", "nodes": [], "analysis": {}}

    nodes_analysis = []
    cpu_values = []

    for node_id, data in latest.items():
        cpu = data.get("cpu_percent", 0)
        mem = data.get("memory_percent", 0)
        cpu_values.append(cpu)
        nodes_analysis.append({
            "node_id": node_id,
            "cpu_percent": cpu,
            "memory_percent": mem,
            "role": "overloaded" if cpu > 80 else ("underloaded" if cpu < 20 else "normal"),
        })

    balance = _compute_balance(cpu_values)
    avg_cpu = statistics.mean(cpu_values) if cpu_values else 0

    overloaded = [n for n in nodes_analysis if n["role"] == "overloaded"]
    underloaded = [n for n in nodes_analysis if n["role"] == "underloaded"]

    suggestions = []
    if overloaded and underloaded:
        suggestions.append(
            f"Migrate tasks from {[n['node_id'] for n in overloaded]} "
            f"to {[n['node_id'] for n in underloaded]}"
        )
    if balance["cv"] > 0.3:
        suggestions.append("Consider enabling YARN's FairScheduler for automatic load balancing")
    if not suggestions:
        suggestions.append("Cluster load is well-balanced. No immediate action required.")

    return {
        "nodes": sorted(nodes_analysis, key=lambda x: x["cpu_percent"], reverse=True),
        "analysis": {
            "avg_cpu": round(avg_cpu, 2),
            "cv": balance["cv"],
            "status": balance["status"],
            "overloaded_nodes": [n["node_id"] for n in overloaded],
            "underloaded_nodes": [n["node_id"] for n in underloaded],
        },
        "suggestions": suggestions,
        "as_of": datetime.now(timezone.utc).isoformat(),
    }


def _compute_balance(cpu_values: List[float]) -> dict:
    if not cpu_values or len(cpu_values) < 2:
        return {"cv": 0.0, "status": "unknown", "recommendation": "Need more nodes for balance analysis"}
    mean = statistics.mean(cpu_values)
    std = statistics.stdev(cpu_values)
    cv = (std / mean) if mean > 0 else 0.0
    cv = round(cv, 3)

    if cv < 0.15:
        status = "balanced"
        recommendation = "Excellent load distribution. No action needed."
    elif cv < 0.30:
        status = "slightly_imbalanced"
        recommendation = "Minor imbalance detected. Monitor for trends."
    else:
        status = "imbalanced"
        recommendation = "Significant load imbalance. Consider task migration or adding nodes."

    return {"cv": cv, "status": status, "recommendation": recommendation}
