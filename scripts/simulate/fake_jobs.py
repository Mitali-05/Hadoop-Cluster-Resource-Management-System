#!/usr/bin/env python3
"""
scripts/simulate/fake_jobs.py
================================
Simulates YARN job submissions to Kafka.
Generates realistic MapReduce job lifecycle events (SUBMITTED → RUNNING → SUCCEEDED/FAILED).

Usage:
    python fake_jobs.py --jobs 20 --interval 3
"""

import argparse
import json
import logging
import os
import random
import signal
import time
from datetime import datetime, timezone

from kafka import KafkaProducer

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
logger = logging.getLogger("fake_jobs")

QUEUES = ["default", "default", "high-priority", "batch", "batch", "interactive"]
USERS = ["hdfs", "mapred", "spark-user", "analyst1", "etl-pipeline", "reporting", "admin"]
JOB_TYPES = [
    "WordCount", "TeraSort", "PiEstimator", "RandomWriter",
    "DataCleaning", "LogAggregation", "ReportGeneration",
    "FeatureExtraction", "AnomalyDetection", "DataWarehouseETL",
]

COUNTER = 0


def generate_job_id() -> str:
    global COUNTER
    COUNTER += 1
    ts = int(time.time() * 1000)
    return f"job_{ts}_{COUNTER:04d}"


def build_job_payload(job_id: str, state: str, start_ms: int, elapsed_ms: int) -> dict:
    queue = random.choice(QUEUES)
    maps_total = random.randint(4, 128)
    reduces_total = random.randint(1, 16)

    if state == "SUCCEEDED":
        maps_completed = maps_total
        reduces_completed = reduces_total
        progress = 100.0
    elif state == "FAILED":
        maps_completed = random.randint(0, maps_total)
        reduces_completed = 0
        progress = round(maps_completed / maps_total * 60, 1)
    else:  # RUNNING
        map_progress = random.uniform(0.1, 0.95)
        maps_completed = int(maps_total * map_progress)
        reduces_completed = int(reduces_total * max(0, map_progress - 0.5) * 2)
        progress = round(map_progress * 80 + reduces_completed / max(1, reduces_total) * 20, 1)

    return {
        "job_id": job_id,
        "job_name": f"{random.choice(JOB_TYPES)}_{random.randint(1000, 9999)}",
        "state": state,
        "queue": queue,
        "user_name": random.choice(USERS),
        "submitted_time": start_ms - random.randint(500, 5000),
        "started_time": start_ms,
        "finished_time": (start_ms + elapsed_ms) if state in ("SUCCEEDED", "FAILED") else 0,
        "elapsed_ms": elapsed_ms,
        "maps_total": maps_total,
        "maps_completed": maps_completed,
        "reduces_total": reduces_total,
        "reduces_completed": reduces_completed,
        "vcores_seconds": random.randint(500, 50000),
        "memory_seconds": random.randint(100000, 5000000),
        "allocated_mb": random.choice([1024, 2048, 4096, 8192]),
        "allocated_vcores": random.randint(1, 8),
        "progress": progress,
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "source": "simulated",
    }


class JobSimulator:
    """Manages lifecycle of simulated jobs: RUNNING → SUCCEEDED/FAILED."""

    def __init__(self):
        self.active_jobs: dict = {}  # job_id → {start_ms, duration_ms, ...}

    def spawn_job(self) -> dict:
        job_id = generate_job_id()
        start_ms = int(time.time() * 1000)
        duration_ms = random.randint(8_000, 180_000)  # 8s to 3min
        self.active_jobs[job_id] = {
            "start_ms": start_ms,
            "duration_ms": duration_ms,
            "fail": random.random() < 0.08,  # 8% failure rate
        }
        payload = build_job_payload(job_id, "RUNNING", start_ms, 0)
        logger.info(f"  ▶ Job spawned: {job_id} ({payload['job_name']}) queue={payload['queue']}")
        return payload

    def tick(self) -> list:
        """Advance simulation and return list of payloads to publish."""
        now_ms = int(time.time() * 1000)
        payloads = []
        completed = []

        for job_id, meta in self.active_jobs.items():
            elapsed = now_ms - meta["start_ms"]
            if elapsed >= meta["duration_ms"]:
                state = "FAILED" if meta["fail"] else "SUCCEEDED"
                payload = build_job_payload(job_id, state, meta["start_ms"], elapsed)
                payloads.append(payload)
                completed.append(job_id)
                logger.info(
                    f"  {'✅' if state == 'SUCCEEDED' else '❌'} Job {state}: {job_id} "
                    f"(elapsed={elapsed/1000:.1f}s)"
                )
            else:
                # Publish progress update
                payload = build_job_payload(job_id, "RUNNING", meta["start_ms"], elapsed)
                payloads.append(payload)

        for job_id in completed:
            del self.active_jobs[job_id]

        return payloads


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--jobs", type=int, default=20, help="Max concurrent jobs")
    parser.add_argument("--interval", type=float, default=5.0, help="Tick interval in seconds")
    parser.add_argument("--kafka-servers", default=os.environ.get("KAFKA_BOOTSTRAP_SERVERS", "localhost:9092"))
    parser.add_argument("--topic", default="yarn-jobs")
    args = parser.parse_args()

    producer = KafkaProducer(
        bootstrap_servers=args.kafka_servers.split(","),
        value_serializer=lambda v: json.dumps(v).encode("utf-8"),
        acks=1,
        retries=3,
    )

    sim = JobSimulator()
    running = True

    def _shutdown(sig, frame):
        nonlocal running
        running = False

    signal.signal(signal.SIGINT, _shutdown)
    signal.signal(signal.SIGTERM, _shutdown)

    logger.info(f"🚀 Job simulator started | max_concurrent={args.jobs} | interval={args.interval}s")

    while running:
        # Spawn new jobs to maintain target concurrency
        while len(sim.active_jobs) < args.jobs:
            payload = sim.spawn_job()
            producer.send(args.topic, key=payload["job_id"].encode(), value=payload)

        # Tick and publish updates
        payloads = sim.tick()
        for p in payloads:
            producer.send(args.topic, key=p["job_id"].encode(), value=p)

        producer.flush()
        logger.info(
            f"Active jobs: {len(sim.active_jobs)} | "
            f"Published {len(payloads)} updates"
        )
        time.sleep(args.interval)

    producer.flush()
    producer.close()
    logger.info("Job simulator stopped.")


if __name__ == "__main__":
    main()
