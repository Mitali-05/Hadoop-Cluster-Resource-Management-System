#!/usr/bin/env python3
"""
node_agent.py — Hadoop Monitor Node Agent
=========================================
Runs on each Hadoop cluster node. Collects system metrics via psutil
and publishes them to Kafka topic 'node-metrics'.

Usage:
    python node_agent.py --node-id datanode-1 --interval 5
"""

import argparse
import json
import logging
import os
import platform
import signal
import socket
import sys
import time
from datetime import datetime, timezone
from typing import Dict, Any

import psutil
from kafka import KafkaProducer
from kafka.errors import KafkaError

# ─── Logging ────────────────────────────────────────────────
logging.basicConfig(
    level=os.environ.get("LOG_LEVEL", "INFO"),
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    datefmt="%Y-%m-%dT%H:%M:%S",
)
logger = logging.getLogger("node_agent")


class NodeAgent:
    """
    Lightweight metrics collection agent for a single Hadoop node.
    Publishes metrics to Kafka at a configurable interval.
    """

    def __init__(
        self,
        node_id: str,
        kafka_servers: str,
        topic: str = "node-metrics",
        interval: int = 5,
    ):
        self.node_id = node_id
        self.hostname = socket.gethostname()
        self.interval = interval
        self.topic = topic
        self.running = True
        self._prev_disk_io = None
        self._prev_net_io = None
        self._prev_time = None

        self.producer = KafkaProducer(
            bootstrap_servers=kafka_servers.split(","),
            value_serializer=lambda v: json.dumps(v).encode("utf-8"),
            acks="all",
            retries=5,
            retry_backoff_ms=500,
        )
        logger.info(
            f"NodeAgent initialized | node_id={node_id} | hostname={self.hostname}"
        )

    def collect_cpu(self) -> Dict[str, Any]:
        """Collect CPU metrics with per-core breakdown."""
        cpu_times = psutil.cpu_times_percent(interval=1)
        return {
            "cpu_percent": psutil.cpu_percent(interval=None),
            "cpu_user": cpu_times.user,
            "cpu_system": cpu_times.system,
            "cpu_iowait": getattr(cpu_times, "iowait", 0.0),  # Linux only
            "cpu_count_logical": psutil.cpu_count(logical=True),
            "cpu_count_physical": psutil.cpu_count(logical=False),
            "cpu_freq_mhz": (
                psutil.cpu_freq().current if psutil.cpu_freq() else None
            ),
            "load_avg_1m": os.getloadavg()[0] if hasattr(os, "getloadavg") else 0.0,
            "load_avg_5m": os.getloadavg()[1] if hasattr(os, "getloadavg") else 0.0,
            "load_avg_15m": os.getloadavg()[2] if hasattr(os, "getloadavg") else 0.0,
        }

    def collect_memory(self) -> Dict[str, Any]:
        """Collect memory and swap metrics."""
        mem = psutil.virtual_memory()
        swap = psutil.swap_memory()
        return {
            "memory_total": mem.total,
            "memory_used": mem.used,
            "memory_available": mem.available,
            "memory_percent": mem.percent,
            "memory_buffers": getattr(mem, "buffers", 0),
            "memory_cached": getattr(mem, "cached", 0),
            "swap_total": swap.total,
            "swap_used": swap.used,
            "swap_percent": swap.percent,
        }

    def collect_disk(self) -> Dict[str, Any]:
        """Collect disk usage and I/O rates."""
        disk = psutil.disk_usage("/")
        disk_io = psutil.disk_io_counters()

        read_bytes_per_sec = 0
        write_bytes_per_sec = 0

        now = time.time()
        if self._prev_disk_io and self._prev_time:
            elapsed = now - self._prev_time
            if elapsed > 0:
                read_bytes_per_sec = (
                    disk_io.read_bytes - self._prev_disk_io.read_bytes
                ) / elapsed
                write_bytes_per_sec = (
                    disk_io.write_bytes - self._prev_disk_io.write_bytes
                ) / elapsed

        self._prev_disk_io = disk_io
        return {
            "disk_total": disk.total,
            "disk_used": disk.used,
            "disk_free": disk.free,
            "disk_percent": disk.percent,
            "disk_read_bytes_total": disk_io.read_bytes if disk_io else 0,
            "disk_write_bytes_total": disk_io.write_bytes if disk_io else 0,
            "disk_read_bytes_per_sec": round(read_bytes_per_sec, 2),
            "disk_write_bytes_per_sec": round(write_bytes_per_sec, 2),
        }

    def collect_network(self) -> Dict[str, Any]:
        """Collect network I/O rates."""
        net_io = psutil.net_io_counters()
        bytes_sent_per_sec = 0
        bytes_recv_per_sec = 0

        now = time.time()
        if self._prev_net_io and self._prev_time:
            elapsed = now - self._prev_time
            if elapsed > 0:
                bytes_sent_per_sec = (
                    net_io.bytes_sent - self._prev_net_io.bytes_sent
                ) / elapsed
                bytes_recv_per_sec = (
                    net_io.bytes_recv - self._prev_net_io.bytes_recv
                ) / elapsed

        self._prev_net_io = net_io
        self._prev_time = time.time()
        return {
            "net_bytes_sent_total": net_io.bytes_sent,
            "net_bytes_recv_total": net_io.bytes_recv,
            "net_bytes_sent_per_sec": round(bytes_sent_per_sec, 2),
            "net_bytes_recv_per_sec": round(bytes_recv_per_sec, 2),
            "net_packets_sent": net_io.packets_sent,
            "net_packets_recv": net_io.packets_recv,
            "net_errin": net_io.errin,
            "net_errout": net_io.errout,
        }

    def collect_processes(self) -> Dict[str, Any]:
        """Collect process counts."""
        procs = psutil.pids()
        return {
            "process_count": len(procs),
        }

    def build_payload(self) -> Dict[str, Any]:
        """Assemble full metrics payload."""
        payload = {
            "node_id": self.node_id,
            "hostname": self.hostname,
            "platform": platform.system(),
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "status": "healthy",
        }
        payload.update(self.collect_cpu())
        payload.update(self.collect_memory())
        payload.update(self.collect_disk())
        payload.update(self.collect_network())
        payload.update(self.collect_processes())
        return payload

    def publish(self, payload: Dict[str, Any]):
        """Send payload to Kafka."""
        try:
            future = self.producer.send(
                self.topic,
                key=self.node_id.encode("utf-8"),
                value=payload,
            )
            future.get(timeout=10)
            logger.debug(
                f"Published metrics | cpu={payload['cpu_percent']:.1f}% "
                f"| mem={payload['memory_percent']:.1f}%"
            )
        except KafkaError as e:
            logger.error(f"Kafka publish failed: {e}")

    def run(self):
        """Main collection loop."""
        logger.info(
            f"Starting collection loop | interval={self.interval}s"
        )

        def _shutdown(sig, frame):
            logger.info("Shutdown signal received")
            self.running = False

        signal.signal(signal.SIGTERM, _shutdown)
        signal.signal(signal.SIGINT, _shutdown)

        while self.running:
            try:
                payload = self.build_payload()
                self.publish(payload)
            except Exception as e:
                logger.error(f"Collection error: {e}", exc_info=True)
            time.sleep(self.interval)

        self.producer.flush()
        self.producer.close()
        logger.info("Agent stopped cleanly.")


def main():
    parser = argparse.ArgumentParser(description="Hadoop Monitor Node Agent")
    parser.add_argument(
        "--node-id",
        default=os.environ.get("NODE_ID", socket.gethostname()),
        help="Unique identifier for this node",
    )
    parser.add_argument(
        "--kafka-servers",
        default=os.environ.get("KAFKA_BOOTSTRAP_SERVERS", "localhost:9092"),
        help="Kafka bootstrap servers (comma-separated)",
    )
    parser.add_argument(
        "--topic",
        default=os.environ.get("KAFKA_TOPIC_NODE_METRICS", "node-metrics"),
        help="Kafka topic name",
    )
    parser.add_argument(
        "--interval",
        type=int,
        default=int(os.environ.get("COLLECTION_INTERVAL", 5)),
        help="Collection interval in seconds",
    )
    args = parser.parse_args()

    agent = NodeAgent(
        node_id=args.node_id,
        kafka_servers=args.kafka_servers,
        topic=args.topic,
        interval=args.interval,
    )
    agent.run()


if __name__ == "__main__":
    main()
