#!/usr/bin/env python3
"""
scripts/simulate/load_spike.py
================================
Injects a CPU/memory spike on a specific node to test alert triggering.

Usage:
    python load_spike.py --node datanode-2 --cpu 95 --duration 30
    python load_spike.py --node datanode-3 --memory 93 --duration 60
    python load_spike.py --all-nodes --cpu 88    # Trigger cluster-wide imbalance alert
"""

import argparse
import json
import logging
import os
import random
import time
from datetime import datetime, timezone

from kafka import KafkaProducer

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
logger = logging.getLogger("load_spike")


def build_spike_payload(
    node_id: str,
    cpu: float,
    memory: float,
    disk: float,
) -> dict:
    memory_total = 32 * 1024 * 1024 * 1024
    memory_used = int(memory_total * memory / 100)
    disk_total = 500 * 1024 * 1024 * 1024

    return {
        "node_id": node_id,
        "hostname": node_id,
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "status": "healthy",
        "cpu_percent": round(cpu + random.gauss(0, 0.5), 2),
        "cpu_user": round(cpu * 0.75, 2),
        "cpu_system": round(cpu * 0.15, 2),
        "cpu_iowait": round(cpu * 0.05, 2),
        "memory_total": memory_total,
        "memory_used": memory_used,
        "memory_available": memory_total - memory_used,
        "memory_percent": round(memory + random.gauss(0, 0.3), 2),
        "disk_total": disk_total,
        "disk_used": int(disk_total * disk / 100),
        "disk_percent": round(disk, 2),
        "disk_read_bytes_total": random.randint(1_000_000, 50_000_000),
        "disk_write_bytes_total": random.randint(1_000_000, 50_000_000),
        "disk_read_bytes_per_sec": random.randint(100_000, 5_000_000),
        "disk_write_bytes_per_sec": random.randint(100_000, 3_000_000),
        "net_bytes_sent_total": random.randint(1_000_000, 100_000_000),
        "net_bytes_recv_total": random.randint(1_000_000, 100_000_000),
        "net_bytes_sent_per_sec": random.randint(10_000, 500_000),
        "net_bytes_recv_per_sec": random.randint(10_000, 500_000),
        "load_avg_1m": round(cpu / 100 * 8 + random.gauss(0, 0.5), 2),
        "load_avg_5m": round(cpu / 100 * 7 + random.gauss(0, 0.2), 2),
        "load_avg_15m": round(cpu / 100 * 6, 2),
        "process_count": random.randint(180, 300),
    }


def main():
    parser = argparse.ArgumentParser(description="Inject load spike into Hadoop Monitor")
    parser.add_argument("--node", default="datanode-1", help="Target node ID")
    parser.add_argument("--all-nodes", action="store_true", help="Spike all nodes (imbalance scenario)")
    parser.add_argument("--cpu", type=float, default=92.0, help="CPU% to inject")
    parser.add_argument("--memory", type=float, default=75.0, help="Memory% to inject")
    parser.add_argument("--disk", type=float, default=40.0, help="Disk% to inject")
    parser.add_argument("--duration", type=int, default=30, help="Duration in seconds")
    parser.add_argument("--interval", type=float, default=2.0, help="Publish interval")
    parser.add_argument("--kafka-servers", default=os.environ.get("KAFKA_BOOTSTRAP_SERVERS", "localhost:9092"))
    parser.add_argument("--topic", default="node-metrics")
    args = parser.parse_args()

    producer = KafkaProducer(
        bootstrap_servers=args.kafka_servers.split(","),
        value_serializer=lambda v: json.dumps(v).encode("utf-8"),
    )

    nodes = [f"datanode-{i}" for i in range(1, 7)] if args.all_nodes else [args.node]

    logger.warning(
        f"🚨 Injecting spike | nodes={nodes} | cpu={args.cpu}% | "
        f"memory={args.memory}% | duration={args.duration}s"
    )

    end_time = time.time() + args.duration
    published = 0

    while time.time() < end_time:
        for node_id in nodes:
            # For all-nodes mode, vary CPU to create imbalance
            cpu_val = args.cpu if not args.all_nodes else args.cpu * random.uniform(0.5, 1.1)
            payload = build_spike_payload(node_id, min(99.9, cpu_val), args.memory, args.disk)
            producer.send(args.topic, key=node_id.encode(), value=payload)
            published += 1

        producer.flush()
        remaining = max(0, end_time - time.time())
        logger.info(f"  Published spike for {nodes} | remaining={remaining:.1f}s")
        time.sleep(args.interval)

    producer.flush()
    producer.close()
    logger.info(f"✅ Spike injection complete. Published {published} payloads.")


if __name__ == "__main__":
    main()
