"""
ml/forecaster.py — Load Forecasting
=====================================
Predicts future CPU/memory load using time-series regression.
Produces next-hour predictions per node.
Also generates auto-scaling recommendations based on predictions.
"""

import asyncio
import logging
import os
from datetime import datetime, timezone, timedelta
from typing import Dict, List, Optional

import numpy as np
import pandas as pd
from sklearn.linear_model import Ridge
from sklearn.preprocessing import PolynomialFeatures
from sqlalchemy import text

from db.connection import AsyncSessionLocal

logger = logging.getLogger("ml.forecaster")

FORECAST_HORIZON = int(os.environ.get("ML_FORECAST_WINDOW_MINUTES", 60))
RETRAIN_INTERVAL = int(os.environ.get("ML_RETRAIN_INTERVAL_MINUTES", 30))


class LoadForecaster:
    """
    Per-node Ridge regression forecaster with polynomial features.
    Predicts CPU and memory load N minutes into the future.
    """

    def __init__(self):
        self._models: Dict[str, Dict] = {}  # node_id → {cpu_model, mem_model, ...}
        self._model_version = "v1.0"
        self._retrain_tick = 0

    async def run_scheduled(self):
        """Background loop: forecast every 5 minutes, retrain every N minutes."""
        logger.info(f"LoadForecaster started | horizon={FORECAST_HORIZON}min")

        while True:
            try:
                if self._retrain_tick % (RETRAIN_INTERVAL * 12) == 0:
                    await self.retrain_all()
                await self.forecast_and_persist()
                self._retrain_tick += 1
            except Exception as e:
                logger.error(f"Forecast error: {e}", exc_info=True)
            await asyncio.sleep(300)  # Run every 5 minutes

    async def _fetch_node_ids(self) -> List[str]:
        async with AsyncSessionLocal() as session:
            result = await session.execute(
                text("SELECT DISTINCT node_id FROM node_metrics WHERE time >= NOW() - INTERVAL '4 hours'")
            )
            return [row[0] for row in result.fetchall()]

    async def _fetch_time_series(self, node_id: str, hours: int = 12) -> Optional[pd.DataFrame]:
        """Fetch hourly-averaged metrics for model training."""
        async with AsyncSessionLocal() as session:
            result = await session.execute(
                text("""
                    SELECT
                        time_bucket('5 minutes', time) AS bucket,
                        AVG(cpu_percent) AS cpu_percent,
                        AVG(memory_percent) AS memory_percent
                    FROM node_metrics
                    WHERE node_id = :node_id
                      AND time >= NOW() - INTERVAL ':hours hours'
                      AND cpu_percent IS NOT NULL
                    GROUP BY bucket
                    ORDER BY bucket ASC
                """),
                {"node_id": node_id, "hours": hours},
            )
            rows = result.fetchall()

        if len(rows) < 20:
            return None

        df = pd.DataFrame(rows, columns=["time", "cpu_percent", "memory_percent"])
        df["time_ordinal"] = (df["time"] - df["time"].min()).dt.total_seconds() / 60  # minutes
        df["hour_of_day"] = pd.to_datetime(df["time"]).dt.hour
        df["minute_of_hour"] = pd.to_datetime(df["time"]).dt.minute
        return df

    def _build_features(self, df: pd.DataFrame) -> np.ndarray:
        """Build feature matrix with time-based features."""
        features = np.column_stack([
            df["time_ordinal"].values,
            df["hour_of_day"].values,
            np.sin(2 * np.pi * df["hour_of_day"].values / 24),  # cyclical
            np.cos(2 * np.pi * df["hour_of_day"].values / 24),
        ])
        poly = PolynomialFeatures(degree=2, include_bias=False)
        return poly.fit_transform(features), poly

    async def retrain_all(self):
        """Retrain forecasting models for all active nodes."""
        node_ids = await self._fetch_node_ids()
        logger.info(f"Retraining forecast models for {len(node_ids)} nodes")

        for node_id in node_ids:
            try:
                df = await self._fetch_time_series(node_id)
                if df is None:
                    continue

                X_raw = np.column_stack([
                    df["time_ordinal"].values,
                    df["hour_of_day"].values,
                    np.sin(2 * np.pi * df["hour_of_day"].values / 24),
                    np.cos(2 * np.pi * df["hour_of_day"].values / 24),
                ])
                poly = PolynomialFeatures(degree=2, include_bias=False)
                X = poly.fit_transform(X_raw)

                cpu_model = Ridge(alpha=1.0)
                cpu_model.fit(X, df["cpu_percent"].values)

                mem_model = Ridge(alpha=1.0)
                mem_model.fit(X, df["memory_percent"].values)

                self._models[node_id] = {
                    "cpu": cpu_model,
                    "memory": mem_model,
                    "poly": poly,
                    "last_time_ordinal": df["time_ordinal"].max(),
                    "last_hour": df["hour_of_day"].iloc[-1],
                    "trained_at": datetime.now(timezone.utc),
                }
                logger.info(f"Retrained forecaster for {node_id}")
            except Exception as e:
                logger.error(f"Forecast retrain failed for {node_id}: {e}")

    async def forecast_and_persist(self):
        """Generate predictions for each node and write to DB."""
        now = datetime.now(timezone.utc)
        node_ids = list(self._models.keys())

        for node_id in node_ids:
            m = self._models[node_id]
            try:
                predictions = []
                for horizon_min in [15, 30, 60]:
                    future_time_ordinal = m["last_time_ordinal"] + horizon_min
                    future_hour = (now + timedelta(minutes=horizon_min)).hour

                    X_future_raw = np.array([[
                        future_time_ordinal,
                        future_hour,
                        np.sin(2 * np.pi * future_hour / 24),
                        np.cos(2 * np.pi * future_hour / 24),
                    ]])
                    X_future = m["poly"].transform(X_future_raw)

                    cpu_pred = float(np.clip(m["cpu"].predict(X_future)[0], 0, 100))
                    mem_pred = float(np.clip(m["memory"].predict(X_future)[0], 0, 100))

                    predictions.append({
                        "node_id": node_id,
                        "horizon_minutes": horizon_min,
                        "cpu_predicted": cpu_pred,
                        "mem_predicted": mem_pred,
                    })

                # Persist to DB
                async with AsyncSessionLocal() as session:
                    for pred in predictions:
                        for metric, val in [("cpu_percent", pred["cpu_predicted"]), ("memory_percent", pred["mem_predicted"])]:
                            await session.execute(
                                text("""
                                    INSERT INTO ml_predictions (time, node_id, metric, predicted_value, horizon_minutes, model_version)
                                    VALUES (NOW(), :node_id, :metric, :predicted_value, :horizon_minutes, :model_version)
                                """),
                                {
                                    "node_id": node_id,
                                    "metric": metric,
                                    "predicted_value": val,
                                    "horizon_minutes": pred["horizon_minutes"],
                                    "model_version": self._model_version,
                                },
                            )
                    await session.commit()
            except Exception as e:
                logger.error(f"Forecast failed for {node_id}: {e}")

    async def get_predictions(self, node_id: Optional[str] = None, limit: int = 50) -> List[Dict]:
        """Retrieve latest predictions from DB."""
        async with AsyncSessionLocal() as session:
            query = text("""
                SELECT time, node_id, metric, predicted_value, horizon_minutes, model_version
                FROM ml_predictions
                WHERE (:node_id IS NULL OR node_id = :node_id)
                  AND time >= NOW() - INTERVAL '2 hours'
                ORDER BY time DESC
                LIMIT :limit
            """)
            result = await session.execute(query, {"node_id": node_id, "limit": limit})
            rows = result.fetchall()

        return [
            {
                "timestamp": row[0].isoformat(),
                "node_id": row[1],
                "metric": row[2],
                "predicted_value": row[3],
                "horizon_minutes": row[4],
                "model_version": row[5],
            }
            for row in rows
        ]

    def generate_scaling_recommendations(self, predictions: List[Dict]) -> List[Dict]:
        """
        Auto-scaling recommendation engine.
        Analyzes predictions and suggests adding/removing nodes.
        """
        recommendations = []
        node_preds: Dict[str, Dict] = {}

        for p in predictions:
            nid = p["node_id"]
            if nid not in node_preds:
                node_preds[nid] = {}
            key = f"{p['metric']}_{p['horizon_minutes']}"
            node_preds[nid][key] = p["predicted_value"]

        overloaded = []
        underloaded = []

        for node_id, preds in node_preds.items():
            cpu_60 = preds.get("cpu_percent_60", 0)
            mem_60 = preds.get("memory_percent_60", 0)

            if cpu_60 > 85 or mem_60 > 90:
                overloaded.append(node_id)
            elif cpu_60 < 20 and mem_60 < 25:
                underloaded.append(node_id)

        if len(overloaded) >= 2:
            recommendations.append({
                "action": "scale_out",
                "reason": f"{len(overloaded)} nodes predicted to be overloaded in 60min",
                "affected_nodes": overloaded,
                "suggestion": f"Add {len(overloaded) // 2 + 1} new DataNodes to distribute load",
                "urgency": "high",
            })

        if len(underloaded) >= 2:
            recommendations.append({
                "action": "scale_in",
                "reason": f"{len(underloaded)} nodes consistently underutilized",
                "affected_nodes": underloaded,
                "suggestion": f"Consider decommissioning {len(underloaded) // 2} DataNode(s) to reduce costs",
                "urgency": "low",
            })

        if not recommendations:
            recommendations.append({
                "action": "no_action",
                "reason": "Cluster resources within normal operating range",
                "suggestion": "No scaling changes recommended at this time",
                "urgency": "none",
            })

        return recommendations
