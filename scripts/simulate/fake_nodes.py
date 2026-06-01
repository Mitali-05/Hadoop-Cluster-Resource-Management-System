#!/usr/bin/env python3
"""
scripts/simulate/fake_nodes.py
================================
Simulates N Hadoop DataNodes sending metrics to Kafka.
Each node has a distinct "personality" (high CPU, high memory, balanced, etc.)
to produce realistic varied data for testing dashboards and alerts.

Usage:
    python fake_nodes.py --nodes 5 --interval 5
    python fake_nodes.py --nodes 3 --interval 2 --spike-node datanode-2
"""

import argparse
import json
import logging
import math
import os
import random
import signal
import sys
import time
from datetime import datetime, timezone
from typing import Dict, Any, Optional

from kafka import KafkaProducer
from kafka.errors import NoBrokersAvailable

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
)
logger = logging.getLogger("fake_nodes")


# ─── Node Profiles ───────────────────────────────────────
# Each profile defines baseline + variance for metrics
NODE_PROFILES = {
    "balanced":     {"cpu_base": 35, "cpu_var": 15, "mem_base": 55, "mem_var": 10},
    "cpu_heavy":    {"cpu_base": 70, "cpu_var": 20, "mem_base": 45, "mem_var": 8},
    "memory_heavy": {"cpu_base": 25, "cpu_var": 10, "mem_base": 80, "mem_var": 12},
    "idle":         {"cpu_base": 8,  "cpu_var": 5,  "mem_base": 30, "mem_var": 5},
    "overloaded":   {"cpu_base": 88, "cpu_var": 8,  "mem_base": 92, "mem_var": 5},
}

PROFILE_CYCLE = [
    "balanced", "cpu_heavy", "memory_heavy", "idle",
    "balanced", "overloaded", "balanced", "memory_heavy",
]


class FakeNode:
    """Simulates a single Hadoop DataNode's metric stream."""

    def __init__(self, node_id: str, profile_name: str):
        self.node_id = node_id
        self.hostname = node_id
        self.profile_name = profile_name
        self.profile = NODE_PROFILES[profile_name]
        self._tick = 0
        self._disk_read_total = random.randint(10_000_000, 500_000_000)
        self._disk_write_total = random.randint(10_000_000, 500_000_000)
        self._net_sent_total = random.randint(10_000_000, 1_000_000_000)
        self._net_recv_total = random.randint(10_000_000, 1_000_000_000)
        self._memory_total = random.choice([8, 16, 32, 64]) * 1024 * 1024 * 1024
        self._disk_total = random.choice([100, 200, 500, 1000]) * 1024 * 1024 * 1024
        self._spike_active = False
        self._spike_remaining = 0

    def activate_spike(self, duration_ticks: int = 10):
        """Trigger an artificial CPU spike."""
        self._spike_active = True
        self._spike_remaining = duration_ticks
        logger.warning(f"💥 Spike activated on {self.node_id} for {duration_ticks} ticks")

    def _sinusoidal_drift(self, base: float, amplitude: float, period: int = 60) -> float:
        """Add sinusoidal drift to simulate natural load cycles."""
        phase = (self._tick % period) / period * 2 * math.pi
        return base + amplitude * 0.5 * math.sin(phase)

    def collect(self) -> Dict[str, Any]:
        self._tick += 1

        p = self.profile
        cpu_base = self._sinusoidal_drift(p["cpu_base"], p["cpu_var"])
        mem_base = self._sinusoidal_drift(p["mem_base"], p["mem_var"], period=120)

        # Add Gaussian noise
        cpu = max(0.1, min(99.9, cpu_base + random.gauss(0, p["cpu_var"] * 0.3)))
        mem = max(0.1, min(99.9, mem_base + random.gauss(0, p["mem_var"] * 0.3)))

        # Spike override
        if self._spike_active:
            cpu = random.uniform(90, 99)
            self._spike_remaining -= 1
            if self._spike_remaining <= 0:
                self._spike_active = False
                logger.info(f"✅ Spike ended on {self.node_id}")

        disk_percent = max(10, min(95, 30 + random.gauss(5, 3)))

        # Simulate I/O deltas
        disk_read_delta = random.randint(100_000, 5_000_000)
        disk_write_delta = random.randint(50_000, 3_000_000)
        net_sent_delta = random.randint(10_000, 500_000)
        net_recv_delta = random.randint(10_000, 1_000_000)

        self._disk_read_total += disk_read_delta
        self._disk_write_total += disk_write_delta
        self._net_sent_total += net_sent_delta
        self._net_recv_total += net_recv_delta

        memory_used = int(self._memory_total * mem / 100)

        return {
            "node_id": self.node_id,
            "hostname": self.hostname,
            "profile": self.profile_name,
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "status": "healthy",
            # CPU
            "cpu_percent": round(cpu, 2),
            "cpu_user": round(cpu * 0.65, 2),
            "cpu_system": round(cpu * 0.20, 2),
            "cpu_iowait": round(cpu * 0.10, 2),
            "cpu_count_logical": 8,
            "cpu_count_physical": 4,
            # Memory
            "memory_total": self._memory_total,
            "memory_used": memory_used,
            "memory_available": self._memory_total - memory_used,
            "memory_percent": round(mem, 2),
            # Disk
            "disk_total": self._disk_total,
            "disk_used": int(self._disk_total * disk_percent / 100),
            "disk_percent": round(disk_percent, 2),
            "disk_read_bytes_total": self._disk_read_total,
            "disk_write_bytes_total": self._disk_write_total,
            "disk_read_bytes_per_sec": disk_read_delta,
            "disk_write_bytes_per_sec": disk_write_delta,
            # Network
            "net_bytes_sent_total": self._net_sent_total,
            "net_bytes_recv_total": self._net_recv_total,
            "net_bytes_sent_per_sec": net_sent_delta,
            "net_bytes_recv_per_sec": net_recv_delta,
            # Load averages (simulated)
            "load_avg_1m": round(cpu / 100 * 4 + random.gauss(0, 0.2), 2),
            "load_avg_5m": round(cpu / 100 * 3.5 + random.gauss(0, 0.1), 2),
            "load_avg_15m": round(cpu / 100 * 3 + random.gauss(0, 0.1), 2),
            "process_count": random.randint(120, 280),
        }


def create_producer(kafka_servers: str) -> Optional[KafkaProducer]:
    """Create Kafka producer with retry logic."""
    for attempt in range(10):
        try:
            producer = KafkaProducer(
                bootstrap_servers=kafka_servers.split(","),
                value_serializer=lambda v: json.dumps(v).encode("utf-8"),
                acks="all",
                retries=3,
                retry_backoff_ms=500,
                request_timeout_ms=10000,
            )
            logger.info(f"✅ Connected to Kafka: {kafka_servers}")
            return producer
        except NoBrokersAvailable:
            logger.warning(f"Kafka not ready, retry {attempt+1}/10 in 5s...")
            time.sleep(5)
    logger.error("❌ Could not connect to Kafka after 10 attempts")
    return None


def main():
    parser = argparse.ArgumentParser(description="Simulate Hadoop node metrics")
    parser.add_argument("--nodes", type=int, default=5, help="Number of nodes to simulate")
    parser.add_argument("--interval", type=float, default=5.0, help="Publish interval (seconds)")
    parser.add_argument("--kafka-servers", default=os.environ.get("KAFKA_BOOTSTRAP_SERVERS", "localhost:9092"))
    parser.add_argument("--topic", default="node-metrics")
    parser.add_argument("--spike-node", help="Node ID to immediately spike (e.g. datanode-2)")
    args = parser.parse_args()

    # Build nodes
    nodes = []
    for i in range(args.nodes):
        node_id = f"datanode-{i+1}"
        profile = PROFILE_CYCLE[i % len(PROFILE_CYCLE)]
        node = FakeNode(node_id, profile)
        nodes.append(node)
        logger.info(f"  Created node: {node_id} (profile: {profile})")

    # Also simulate a namenode
    namenode = FakeNode("namenode-1", "balanced")
    nodes.append(namenode)

    # Trigger immediate spike if requested
    if args.spike_node:
        for node in nodes:
            if node.node_id == args.spike_node:
                node.activate_spike(duration_ticks=20)
                break

    producer = create_producer(args.kafka_servers)
    if not producer:
        sys.exit(1)

    running = True

    def _shutdown(sig, frame):
        nonlocal running
        logger.info("Shutting down simulation...")
        running = False

    signal.signal(signal.SIGTERM, _shutdown)
    signal.signal(signal.SIGINT, _shutdown)

    logger.info(f"🚀 Simulating {len(nodes)} nodes every {args.interval}s → topic '{args.topic}'")

    tick = 0
    while running:
        tick += 1

        # Every 2 minutes, randomly spike a random node briefly
        if tick % int(120 / args.interval) == 0 and random.random() < 0.3:
            spike_target = random.choice(nodes)
            spike_target.activate_spike(duration_ticks=int(30 / args.interval))

        for node in nodes:
            payload = node.collect()
            try:
                producer.send(
                    args.topic,
                    key=node.node_id.encode("utf-8"),
                    value=payload,
                )
            except Exception as e:
                logger.error(f"Publish failed for {node.node_id}: {e}")

        producer.flush()
        logger.info(
            f"[tick={tick}] Published {len(nodes)} metrics | "
            f"sample cpu={nodes[0].collect()['cpu_percent']:.1f}%"
        )
        time.sleep(args.interval)

    producer.flush()
    producer.close()
    logger.info("Simulation stopped.")


if __name__ == "__main__":
    main()
