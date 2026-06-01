"""
api/routes_alerts.py — Alerts REST API
"""
from typing import Optional
from fastapi import APIRouter, Depends, Query
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession
from db.connection import get_db

router = APIRouter()


@router.get("/alerts")
async def get_alerts(
    resolved: Optional[bool] = Query(None, description="Filter by resolved status"),
    severity: Optional[str] = Query(None, description="Filter: critical, warning, info"),
    node_id: Optional[str] = Query(None),
    hours: int = Query(default=24, le=168),
    limit: int = Query(default=100, le=1000),
    db: AsyncSession = Depends(get_db),
):
    """Retrieve alerts with optional filters."""
    conditions = ["time >= NOW() - (:hours || ' hours')::INTERVAL"]
    params = {"hours": hours, "limit": limit}

    if resolved is not None:
        conditions.append("resolved = :resolved")
        params["resolved"] = resolved
    if severity:
        conditions.append("severity = :severity")
        params["severity"] = severity
    if node_id:
        conditions.append("node_id = :node_id")
        params["node_id"] = node_id

    where = " AND ".join(conditions)
    result = await db.execute(
        text(f"""
            SELECT id, time, node_id, alert_type, severity,
                   metric_value, threshold_value, message, resolved, resolved_at
            FROM alerts
            WHERE {where}
            ORDER BY time DESC
            LIMIT :limit
        """),
        params,
    )
    rows = result.fetchall()

    # Summary counts
    summary = await db.execute(
        text("""
            SELECT severity, COUNT(*) FROM alerts
            WHERE time >= NOW() - (:hours || ' hours')::INTERVAL
              AND resolved = FALSE
            GROUP BY severity
        """),
        {"hours": hours},
    )
    severity_counts = {row[0]: row[1] for row in summary.fetchall()}

    return {
        "alerts": [
            {
                "id": row[0],
                "timestamp": row[1].isoformat() if row[1] else None,
                "node_id": row[2],
                "alert_type": row[3],
                "severity": row[4],
                "metric_value": row[5],
                "threshold_value": row[6],
                "message": row[7],
                "resolved": row[8],
                "resolved_at": row[9].isoformat() if row[9] else None,
            }
            for row in rows
        ],
        "total": len(rows),
        "unresolved_by_severity": severity_counts,
        "period_hours": hours,
    }


@router.post("/alerts/{alert_id}/resolve")
async def resolve_alert(alert_id: int, db: AsyncSession = Depends(get_db)):
    """Mark an alert as resolved."""
    await db.execute(
        text("""
            UPDATE alerts
            SET resolved = TRUE, resolved_at = NOW()
            WHERE id = :id
        """),
        {"id": alert_id},
    )
    await db.commit()
    return {"status": "resolved", "alert_id": alert_id}


@router.delete("/alerts/resolved")
async def purge_resolved_alerts(
    hours: int = Query(default=168, description="Purge resolved alerts older than N hours"),
    db: AsyncSession = Depends(get_db),
):
    """Purge resolved alerts older than N hours."""
    result = await db.execute(
        text("""
            DELETE FROM alerts
            WHERE resolved = TRUE
              AND resolved_at < NOW() - (:hours || ' hours')::INTERVAL
        """),
        {"hours": hours},
    )
    await db.commit()
    return {"status": "purged", "rows_deleted": result.rowcount}
