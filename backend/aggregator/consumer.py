"""
aggregator/consumer.py — Kafka Consumer
=========================================
Consumes node-metrics and yarn-jobs topics and writes to TimescaleDB.
Runs as a background asyncio task.
"""

import asyncio
import json
import logging
import os
from datetime import datetime, timezone
from typing import Any, Dict

from aiokafka import AIOKafkaConsumer
from sqlalchemy import text

from db.connection import AsyncSessionLocal

logger = logging.getLogger("aggregator.consumer")

# In-memory cache of latest metrics per node (for WebSocket broadcast)
_latest_metrics: Dict[str, Dict] = {}
_metrics_queue: asyncio.Queue = asyncio.Queue(maxsize=10000)


def get_latest_metrics() -> Dict[str, Dict]:
    return _latest_metrics.copy()


def get_metrics_queue() -> asyncio.Queue:
    return _metrics_queue


class KafkaMetricsConsumer:
    """
    Async Kafka consumer that persists metrics to TimescaleDB.
    Handles node-metrics and yarn-jobs topics.
    """

    def __init__(
        self,
        bootstrap_servers: str,
        group_id: str = "hadoop-monitor-group",
    ):
        self.bootstrap_servers = bootstrap_servers
        self.group_id = group_id
        self.topics = [
            os.environ.get("KAFKA_TOPIC_NODE_METRICS", "node-metrics"),
            os.environ.get("KAFKA_TOPIC_YARN_JOBS", "yarn-jobs"),
        ]

    async def start(self):
        """Main consumer loop."""
        consumer = AIOKafkaConsumer(
            *self.topics,
            bootstrap_servers=self.bootstrap_servers,
            group_id=self.group_id,
            value_deserializer=lambda v: json.loads(v.decode("utf-8")),
            auto_offset_reset="latest",
            enable_auto_commit=True,
        )

        logger.info(f"Connecting to Kafka: {self.bootstrap_servers}")
        await consumer.start()
        logger.info(f"Subscribed to topics: {self.topics}")

        try:
            async for msg in consumer:
                try:
                    await self._process_message(msg.topic, msg.value)
                except Exception as e:
                    logger.error(
                        f"Error processing message from {msg.topic}: {e}",
                        exc_info=True,
                    )
        finally:
            await consumer.stop()

    async def _process_message(self, topic: str, payload: Dict[str, Any]):
        """Route message to appropriate handler."""
        if topic == os.environ.get("KAFKA_TOPIC_NODE_METRICS", "node-metrics"):
            await self._handle_node_metric(payload)
        elif topic == os.environ.get("KAFKA_TOPIC_YARN_JOBS", "yarn-jobs"):
            await self._handle_yarn_job(payload)

    async def _handle_node_metric(self, payload: Dict[str, Any]):
        """Persist node metric to TimescaleDB and update in-memory cache."""
        node_id = payload.get("node_id", "unknown")

        # Update in-memory cache for WebSocket consumers
        _latest_metrics[node_id] = {**payload, "_cached_at": datetime.now(timezone.utc).isoformat()}

        # Push to WebSocket queue (non-blocking)
        try:
            _metrics_queue.put_nowait({"type": "node_metric", "data": payload})
        except asyncio.QueueFull:
            pass  # Drop if queue full; dashboard will catch up

        # Persist to TimescaleDB
        async with AsyncSessionLocal() as session:
            await session.execute(
                text("""
                    INSERT INTO node_metrics (
                        time, node_id, hostname,
                        cpu_percent, cpu_user, cpu_system, cpu_iowait,
                        memory_total, memory_used, memory_percent, memory_available,
                        disk_total, disk_used, disk_percent,
                        disk_read_bytes, disk_write_bytes,
                        net_bytes_sent, net_bytes_recv,
                        load_avg_1m, load_avg_5m, load_avg_15m,
                        status
                    ) VALUES (
                        :time, :node_id, :hostname,
                        :cpu_percent, :cpu_user, :cpu_system, :cpu_iowait,
                        :memory_total, :memory_used, :memory_percent, :memory_available,
                        :disk_total, :disk_used, :disk_percent,
                        :disk_read_bytes, :disk_write_bytes,
                        :net_bytes_sent, :net_bytes_recv,
                        :load_avg_1m, :load_avg_5m, :load_avg_15m,
                        :status
                    )
                    ON CONFLICT DO NOTHING
                """),
                {
                    "time": payload.get("timestamp", datetime.now(timezone.utc).isoformat()),
                    "node_id": node_id,
                    "hostname": payload.get("hostname"),
                    "cpu_percent": payload.get("cpu_percent"),
                    "cpu_user": payload.get("cpu_user"),
                    "cpu_system": payload.get("cpu_system"),
                    "cpu_iowait": payload.get("cpu_iowait", 0),
                    "memory_total": payload.get("memory_total"),
                    "memory_used": payload.get("memory_used"),
                    "memory_percent": payload.get("memory_percent"),
                    "memory_available": payload.get("memory_available"),
                    "disk_total": payload.get("disk_total"),
                    "disk_used": payload.get("disk_used"),
                    "disk_percent": payload.get("disk_percent"),
                    "disk_read_bytes": payload.get("disk_read_bytes_total", 0),
                    "disk_write_bytes": payload.get("disk_write_bytes_total", 0),
                    "net_bytes_sent": payload.get("net_bytes_sent_total", 0),
                    "net_bytes_recv": payload.get("net_bytes_recv_total", 0),
                    "load_avg_1m": payload.get("load_avg_1m", 0),
                    "load_avg_5m": payload.get("load_avg_5m", 0),
                    "load_avg_15m": payload.get("load_avg_15m", 0),
                    "status": payload.get("status", "healthy"),
                },
            )
            # Upsert node registry heartbeat
            await session.execute(
                text("""
                    INSERT INTO node_registry (node_id, hostname, last_heartbeat, status)
                    VALUES (:node_id, :hostname, NOW(), 'healthy')
                    ON CONFLICT (node_id) DO UPDATE
                        SET last_heartbeat = NOW(), status = 'healthy'
                """),
                {"node_id": node_id, "hostname": payload.get("hostname", node_id)},
            )
            await session.commit()
        logger.debug(f"Persisted metric | node={node_id} cpu={payload.get('cpu_percent'):.1f}%")

    async def _handle_yarn_job(self, payload: Dict[str, Any]):
        """Persist YARN job to TimescaleDB."""
        async with AsyncSessionLocal() as session:
            await session.execute(
                text("""
                    INSERT INTO yarn_jobs (
                        time, job_id, job_name, state, queue, user_name,
                        submitted_time, started_time, finished_time, elapsed_ms,
                        maps_total, maps_completed, reduces_total, reduces_completed,
                        vcores_seconds, memory_seconds,
                        allocated_mb, allocated_vcores, progress
                    ) VALUES (
                        :time, :job_id, :job_name, :state, :queue, :user_name,
                        :submitted_time, :started_time, :finished_time, :elapsed_ms,
                        :maps_total, :maps_completed, :reduces_total, :reduces_completed,
                        :vcores_seconds, :memory_seconds,
                        :allocated_mb, :allocated_vcores, :progress
                    )
                    ON CONFLICT DO NOTHING
                """),
                {
                    "time": payload.get("timestamp", datetime.now(timezone.utc).isoformat()),
                    "job_id": payload.get("job_id"),
                    "job_name": payload.get("job_name"),
                    "state": payload.get("state"),
                    "queue": payload.get("queue"),
                    "user_name": payload.get("user_name"),
                    "submitted_time": payload.get("submitted_time", 0),
                    "started_time": payload.get("started_time", 0),
                    "finished_time": payload.get("finished_time", 0),
                    "elapsed_ms": payload.get("elapsed_ms", 0),
                    "maps_total": payload.get("maps_total", 0),
                    "maps_completed": payload.get("maps_completed", 0),
                    "reduces_total": payload.get("reduces_total", 0),
                    "reduces_completed": payload.get("reduces_completed", 0),
                    "vcores_seconds": payload.get("vcores_seconds", 0),
                    "memory_seconds": payload.get("memory_seconds", 0),
                    "allocated_mb": payload.get("allocated_mb", 0),
                    "allocated_vcores": payload.get("allocated_vcores", 0),
                    "progress": payload.get("progress", 0.0),
                },
            )
            await session.commit()
        logger.debug(f"Persisted job | id={payload.get('job_id')} state={payload.get('state')}")
