"""
api/routes_ml.py — ML Insights REST API
"""
from typing import Optional
from fastapi import APIRouter, Depends, Query
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession
from db.connection import get_db
from scheduler_sim.simulator import run_comparison

router = APIRouter()


@router.get("/ml/anomalies")
async def get_anomalies(
    node_id: Optional[str] = Query(None),
    hours: int = Query(default=6, le=72),
    limit: int = Query(default=100, le=500),
    db: AsyncSession = Depends(get_db),
):
    """Return recently detected anomalies."""
    conditions = [
        "is_anomaly = TRUE",
        "time >= NOW() - (:hours || ' hours')::INTERVAL",
    ]
    params = {"hours": hours, "limit": limit}

    if node_id:
        conditions.append("node_id = :node_id")
        params["node_id"] = node_id

    where = " AND ".join(conditions)
    result = await db.execute(
        text(f"""
            SELECT time, node_id, metric, metric_value, anomaly_score, severity
            FROM anomalies
            WHERE {where}
            ORDER BY time DESC
            LIMIT :limit
        """),
        params,
    )
    rows = result.fetchall()

    return {
        "anomalies": [
            {
                "timestamp": row[0].isoformat() if row[0] else None,
                "node_id": row[1],
                "metric": row[2],
                "metric_value": row[3],
                "anomaly_score": row[4],
                "severity": row[5],
            }
            for row in rows
        ],
        "total": len(rows),
        "period_hours": hours,
    }


@router.get("/ml/forecast")
async def get_forecast(
    node_id: Optional[str] = Query(None),
    db: AsyncSession = Depends(get_db),
):
    """Return latest load predictions per node."""
    result = await db.execute(
        text("""
            SELECT DISTINCT ON (node_id, metric, horizon_minutes)
                time, node_id, metric, predicted_value, horizon_minutes, model_version
            FROM ml_predictions
            WHERE (:node_id IS NULL OR node_id = :node_id)
              AND time >= NOW() - INTERVAL '2 hours'
            ORDER BY node_id, metric, horizon_minutes, time DESC
        """),
        {"node_id": node_id},
    )
    rows = result.fetchall()

    # Group by node
    by_node: dict = {}
    for row in rows:
        nid = row[1]
        if nid not in by_node:
            by_node[nid] = {"node_id": nid, "predictions": []}
        by_node[nid]["predictions"].append({
            "timestamp": row[0].isoformat() if row[0] else None,
            "metric": row[2],
            "predicted_value": row[3],
            "horizon_minutes": row[4],
            "model_version": row[5],
        })

    return {
        "forecasts": list(by_node.values()),
        "total_nodes": len(by_node),
    }


@router.get("/ml/scaling-recommendations")
async def get_scaling_recommendations(db: AsyncSession = Depends(get_db)):
    """Return auto-scaling recommendations based on latest forecasts."""
    result = await db.execute(
        text("""
            SELECT DISTINCT ON (node_id, metric, horizon_minutes)
                node_id, metric, predicted_value, horizon_minutes
            FROM ml_predictions
            WHERE time >= NOW() - INTERVAL '2 hours'
            ORDER BY node_id, metric, horizon_minutes, time DESC
        """),
    )
    rows = result.fetchall()

    predictions = [
        {
            "node_id": row[0],
            "metric": row[1],
            "predicted_value": row[2],
            "horizon_minutes": row[3],
        }
        for row in rows
    ]

    from ml.forecaster import LoadForecaster
    forecaster = LoadForecaster()
    recommendations = forecaster.generate_scaling_recommendations(predictions)

    return {
        "recommendations": recommendations,
        "based_on_predictions": len(predictions),
    }


@router.get("/scheduler/compare")
async def compare_schedulers(
    n_jobs: int = Query(default=50, ge=10, le=500, description="Number of jobs to simulate"),
):
    """
    Run FIFO vs Capacity Scheduler simulation and return comparison.
    Pure Python simulation — no real Hadoop required.
    """
    result = run_comparison(n_jobs=n_jobs)
    return result
