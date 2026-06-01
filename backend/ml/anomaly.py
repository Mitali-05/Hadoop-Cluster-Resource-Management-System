"""
ml/anomaly.py — Anomaly Detection
====================================
Uses scikit-learn IsolationForest to detect anomalous CPU/memory readings.
Retrains on a rolling window of recent data. Runs as a scheduled background task.
"""

import asyncio
import logging
import os
from datetime import datetime, timezone, timedelta
from typing import Dict, List, Optional, Tuple

import numpy as np
import pandas as pd
from sklearn.ensemble import IsolationForest
from sklearn.preprocessing import StandardScaler
from sqlalchemy import text

from db.connection import AsyncSessionLocal

logger = logging.getLogger("ml.anomaly")

CONTAMINATION = float(os.environ.get("ML_ANOMALY_CONTAMINATION", 0.05))
RETRAIN_INTERVAL = int(os.environ.get("ML_RETRAIN_INTERVAL_MINUTES", 30))
TRAINING_WINDOW_HOURS = 6


class AnomalyDetector:
    """
    Per-node IsolationForest anomaly detector.
    Detects multi-variate anomalies across CPU, memory, and disk.
    """

    def __init__(self):
        self._models: Dict[str, IsolationForest] = {}
        self._scalers: Dict[str, StandardScaler] = {}
        self._model_version = "v1.0"
        self._feature_cols = ["cpu_percent", "memory_percent", "disk_percent", "load_avg_1m"]

    async def run_scheduled(self):
        """Background loop: retrain every N minutes, score continuously."""
        logger.info(f"AnomalyDetector started | retrain_interval={RETRAIN_INTERVAL}min")
        retrain_counter = 0

        while True:
            try:
                # Retrain models periodically
                if retrain_counter % (RETRAIN_INTERVAL * 6) == 0:  # every N*10s
                    await self.retrain_all()

                # Score recent data
                await self.score_recent()
                retrain_counter += 1
            except Exception as e:
                logger.error(f"Anomaly detection error: {e}", exc_info=True)

            await asyncio.sleep(10)

    async def _fetch_training_data(self, node_id: str) -> Optional[pd.DataFrame]:
        """Fetch recent metrics for a node for training."""
        async with AsyncSessionLocal() as session:
            result = await session.execute(
                text("""
                    SELECT time, cpu_percent, memory_percent, disk_percent, load_avg_1m
                    FROM node_metrics
                    WHERE node_id = :node_id
                      AND time >= NOW() - INTERVAL ':hours hours'
                      AND cpu_percent IS NOT NULL
                    ORDER BY time ASC
                """),
                {"node_id": node_id, "hours": TRAINING_WINDOW_HOURS},
            )
            rows = result.fetchall()

        if len(rows) < 50:
            return None  # Not enough data

        df = pd.DataFrame(rows, columns=["time"] + self._feature_cols)
        df[self._feature_cols] = df[self._feature_cols].fillna(0)
        return df

    async def _fetch_node_ids(self) -> List[str]:
        """Get list of all known nodes."""
        async with AsyncSessionLocal() as session:
            result = await session.execute(
                text("SELECT DISTINCT node_id FROM node_metrics WHERE time >= NOW() - INTERVAL '2 hours'")
            )
            return [row[0] for row in result.fetchall()]

    async def retrain_all(self):
        """Retrain IsolationForest models for all active nodes."""
        node_ids = await self._fetch_node_ids()
        logger.info(f"Retraining anomaly models for {len(node_ids)} nodes")

        for node_id in node_ids:
            try:
                df = await self._fetch_training_data(node_id)
                if df is None:
                    continue

                X = df[self._feature_cols].values
                scaler = StandardScaler()
                X_scaled = scaler.fit_transform(X)

                model = IsolationForest(
                    n_estimators=100,
                    contamination=CONTAMINATION,
                    random_state=42,
                    n_jobs=-1,
                )
                model.fit(X_scaled)

                self._models[node_id] = model
                self._scalers[node_id] = scaler
                logger.info(f"Retrained model for {node_id} on {len(df)} samples")
            except Exception as e:
                logger.error(f"Retrain failed for {node_id}: {e}")

    async def score_recent(self):
        """Score the last few minutes of data and persist anomalies."""
        node_ids = await self._fetch_node_ids()

        for node_id in node_ids:
            if node_id not in self._models:
                continue

            try:
                await self._score_node(node_id)
            except Exception as e:
                logger.error(f"Scoring failed for {node_id}: {e}")

    async def _score_node(self, node_id: str):
        """Score the last 2 minutes of data for a single node."""
        async with AsyncSessionLocal() as session:
            result = await session.execute(
                text("""
                    SELECT time, cpu_percent, memory_percent, disk_percent, load_avg_1m
                    FROM node_metrics
                    WHERE node_id = :node_id
                      AND time >= NOW() - INTERVAL '2 minutes'
                      AND cpu_percent IS NOT NULL
                    ORDER BY time ASC
                """),
                {"node_id": node_id},
            )
            rows = result.fetchall()

        if not rows:
            return

        df = pd.DataFrame(rows, columns=["time"] + self._feature_cols)
        df[self._feature_cols] = df[self._feature_cols].fillna(0)

        X = df[self._feature_cols].values
        X_scaled = self._scalers[node_id].transform(X)
        scores = self._models[node_id].score_samples(X_scaled)
        predictions = self._models[node_id].predict(X_scaled)  # -1 = anomaly, 1 = normal

        anomalies = []
        for i, (row, score, pred) in enumerate(zip(df.itertuples(), scores, predictions)):
            is_anomaly = pred == -1
            if is_anomaly:
                cpu = getattr(row, "cpu_percent", 0)
                severity = "high" if cpu > 90 else ("medium" if cpu > 75 else "low")
                anomalies.append({
                    "time": row.time,
                    "node_id": node_id,
                    "metric": "multivariate",
                    "metric_value": cpu,
                    "anomaly_score": float(score),
                    "is_anomaly": True,
                    "severity": severity,
                })

        if anomalies:
            async with AsyncSessionLocal() as session:
                for a in anomalies:
                    await session.execute(
                        text("""
                            INSERT INTO anomalies (time, node_id, metric, metric_value, anomaly_score, is_anomaly, severity)
                            VALUES (:time, :node_id, :metric, :metric_value, :anomaly_score, :is_anomaly, :severity)
                            ON CONFLICT DO NOTHING
                        """),
                        a,
                    )
                await session.commit()
            logger.info(f"Detected {len(anomalies)} anomalies on {node_id}")

    async def get_recent_anomalies(self, hours: int = 6, limit: int = 100) -> List[Dict]:
        """Query recent anomalies from DB for API responses."""
        async with AsyncSessionLocal() as session:
            result = await session.execute(
                text("""
                    SELECT time, node_id, metric, metric_value, anomaly_score, severity
                    FROM anomalies
                    WHERE is_anomaly = TRUE
                      AND time >= NOW() - INTERVAL ':hours hours'
                    ORDER BY time DESC
                    LIMIT :limit
                """),
                {"hours": hours, "limit": limit},
            )
            rows = result.fetchall()

        return [
            {
                "timestamp": row[0].isoformat() if row[0] else None,
                "node_id": row[1],
                "metric": row[2],
                "metric_value": row[3],
                "anomaly_score": row[4],
                "severity": row[5],
            }
            for row in rows
        ]
