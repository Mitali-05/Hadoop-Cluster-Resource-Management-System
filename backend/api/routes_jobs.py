"""
api/routes_jobs.py — YARN Jobs API
"""
from datetime import datetime, timezone
from typing import Optional
from fastapi import APIRouter, Depends, Query
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession
from db.connection import get_db

router = APIRouter()


@router.get("/jobs")
async def get_jobs(
    state: Optional[str] = Query(None, description="Filter by state: RUNNING, SUCCEEDED, FAILED"),
    queue: Optional[str] = Query(None),
    limit: int = Query(default=50, le=500),
    hours: int = Query(default=24, le=168),
    db: AsyncSession = Depends(get_db),
):
    """List YARN jobs with optional filters."""
    conditions = ["time >= NOW() - (:hours || ' hours')::INTERVAL"]
    params = {"hours": hours, "limit": limit}

    if state:
        conditions.append("state = :state")
        params["state"] = state.upper()
    if queue:
        conditions.append("queue = :queue")
        params["queue"] = queue

    where = " AND ".join(conditions)
    result = await db.execute(
        text(f"""
            SELECT DISTINCT ON (job_id)
                time, job_id, job_name, state, queue, user_name,
                elapsed_ms, maps_total, maps_completed,
                reduces_total, reduces_completed,
                allocated_mb, allocated_vcores, progress
            FROM yarn_jobs
            WHERE {where}
            ORDER BY job_id, time DESC
            LIMIT :limit
        """),
        params,
    )
    rows = result.fetchall()

    jobs = []
    for row in rows:
        elapsed_sec = (row[6] or 0) / 1000
        jobs.append({
            "timestamp": row[0].isoformat() if row[0] else None,
            "job_id": row[1],
            "job_name": row[2],
            "state": row[3],
            "queue": row[4],
            "user": row[5],
            "elapsed_sec": round(elapsed_sec, 1),
            "elapsed_human": _format_duration(elapsed_sec),
            "maps": {"total": row[7], "completed": row[8]},
            "reduces": {"total": row[9], "completed": row[10]},
            "resources": {"allocated_mb": row[11], "allocated_vcores": row[12]},
            "progress": row[13],
        })

    # Summary stats
    summary_result = await db.execute(
        text("""
            SELECT state, COUNT(*) FROM yarn_jobs
            WHERE time >= NOW() - (:hours || ' hours')::INTERVAL
            GROUP BY state
        """),
        {"hours": hours},
    )
    state_counts = {row[0]: row[1] for row in summary_result.fetchall()}

    return {
        "jobs": jobs,
        "total": len(jobs),
        "summary": state_counts,
        "period_hours": hours,
    }


@router.get("/jobs/stats")
async def get_job_stats(
    hours: int = Query(default=24, le=168),
    db: AsyncSession = Depends(get_db),
):
    """Aggregate job execution statistics."""
    result = await db.execute(
        text("""
            SELECT
                queue,
                COUNT(*) AS total_jobs,
                AVG(elapsed_ms) AS avg_elapsed_ms,
                MAX(elapsed_ms) AS max_elapsed_ms,
                SUM(CASE WHEN state = 'SUCCEEDED' THEN 1 ELSE 0 END) AS succeeded,
                SUM(CASE WHEN state = 'FAILED' THEN 1 ELSE 0 END) AS failed,
                SUM(vcores_seconds) AS total_vcores_sec,
                SUM(memory_seconds) AS total_memory_sec
            FROM yarn_jobs
            WHERE time >= NOW() - (:hours || ' hours')::INTERVAL
            GROUP BY queue
            ORDER BY total_jobs DESC
        """),
        {"hours": hours},
    )
    return {
        "by_queue": [
            {
                "queue": row[0],
                "total_jobs": row[1],
                "avg_elapsed_sec": round((row[2] or 0) / 1000, 1),
                "max_elapsed_sec": round((row[3] or 0) / 1000, 1),
                "succeeded": row[4],
                "failed": row[5],
                "success_rate_pct": round(row[4] / row[1] * 100, 1) if row[1] > 0 else 0,
                "total_vcores_sec": row[6],
                "total_memory_sec": row[7],
            }
            for row in result.fetchall()
        ]
    }


def _format_duration(seconds: float) -> str:
    if seconds < 60:
        return f"{seconds:.0f}s"
    elif seconds < 3600:
        return f"{seconds/60:.1f}m"
    else:
        return f"{seconds/3600:.1f}h"
