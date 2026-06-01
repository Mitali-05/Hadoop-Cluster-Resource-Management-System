#!/usr/bin/env python3
"""
yarn_poller.py — YARN REST API Poller
======================================
Polls the YARN ResourceManager REST API for job and cluster metrics,
publishing data to Kafka topic 'yarn-jobs'.

YARN REST API Docs:
https://hadoop.apache.org/docs/stable/hadoop-yarn/hadoop-yarn-site/ResourceManagerRest.html
"""

import json
import logging
import os
import signal
import time
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

import requests
from kafka import KafkaProducer
from kafka.errors import KafkaError

logging.basicConfig(
    level=os.environ.get("LOG_LEVEL", "INFO"),
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
)
logger = logging.getLogger("yarn_poller")


class YARNPoller:
    """
    Polls YARN ResourceManager for cluster and application metrics.
    Falls back to simulated data if YARN is not available.
    """

    def __init__(
        self,
        yarn_host: str,
        yarn_port: int,
        kafka_servers: str,
        topic: str = "yarn-jobs",
        interval: int = 15,
        simulate: bool = False,
    ):
        self.base_url = f"http://{yarn_host}:{yarn_port}/ws/v1"
        self.topic = topic
        self.interval = interval
        self.simulate = simulate
        self.running = True
        self._job_counter = 0

        self.session = requests.Session()
        self.session.headers.update({"Accept": "application/json"})

        self.producer = KafkaProducer(
            bootstrap_servers=kafka_servers.split(","),
            value_serializer=lambda v: json.dumps(v).encode("utf-8"),
            acks="all",
            retries=3,
        )
        logger.info(
            f"YARNPoller initialized | yarn={self.base_url} | simulate={simulate}"
        )

    def get_cluster_metrics(self) -> Optional[Dict]:
        """Fetch cluster-level YARN metrics."""
        try:
            resp = self.session.get(
                f"{self.base_url}/cluster/metrics", timeout=5
            )
            resp.raise_for_status()
            return resp.json().get("clusterMetrics", {})
        except requests.RequestException as e:
            logger.warning(f"YARN cluster metrics unavailable: {e}")
            return None

    def get_applications(
        self, states: str = "RUNNING,SUBMITTED,ACCEPTED"
    ) -> List[Dict]:
        """Fetch application list from YARN."""
        try:
            resp = self.session.get(
                f"{self.base_url}/cluster/apps",
                params={"states": states, "limit": 100},
                timeout=10,
            )
            resp.raise_for_status()
            data = resp.json()
            apps = data.get("apps", {})
            if not apps:
                return []
            return apps.get("app", [])
        except requests.RequestException as e:
            logger.warning(f"YARN apps unavailable: {e}")
            return []

    def get_scheduler_info(self) -> Optional[Dict]:
        """Fetch YARN scheduler information."""
        try:
            resp = self.session.get(
                f"{self.base_url}/cluster/scheduler", timeout=5
            )
            resp.raise_for_status()
            return resp.json().get("scheduler", {})
        except requests.RequestException as e:
            logger.warning(f"YARN scheduler info unavailable: {e}")
            return None

    def _simulate_job(self) -> Dict[str, Any]:
        """Generate a simulated YARN job payload for dev/demo."""
        import random

        self._job_counter += 1
        states = ["RUNNING", "SUCCEEDED", "RUNNING", "RUNNING", "FAILED"]
        queues = ["default", "high-priority", "batch", "interactive"]
        users = ["hdfs", "mapred", "spark", "analyst1", "etl-user"]

        job_id = f"job_1700000000000_{self._job_counter:04d}"
        state = random.choice(states)
        elapsed = random.randint(5000, 3600000)
        maps_total = random.randint(4, 64)
        reduces_total = random.randint(1, 8)
        maps_done = (
            maps_total
            if state == "SUCCEEDED"
            else random.randint(0, maps_total)
        )
        reduces_done = (
            reduces_total
            if state == "SUCCEEDED"
            else random.randint(0, reduces_total)
        )

        return {
            "job_id": job_id,
            "job_name": f"WordCount_{random.randint(1, 999)}",
            "state": state,
            "queue": random.choice(queues),
            "user_name": random.choice(users),
            "submitted_time": int(time.time() * 1000) - elapsed - 10000,
            "started_time": int(time.time() * 1000) - elapsed,
            "finished_time": int(time.time() * 1000) if state == "SUCCEEDED" else 0,
            "elapsed_ms": elapsed,
            "maps_total": maps_total,
            "maps_completed": maps_done,
            "reduces_total": reduces_total,
            "reduces_completed": reduces_done,
            "vcores_seconds": random.randint(1000, 50000),
            "memory_seconds": random.randint(100000, 5000000),
            "allocated_mb": random.choice([1024, 2048, 4096, 8192]),
            "allocated_vcores": random.randint(1, 8),
            "progress": (
                100.0
                if state == "SUCCEEDED"
                else round(random.uniform(0, 99), 1)
            ),
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "source": "simulated",
        }

    def _transform_app(self, app: Dict) -> Dict[str, Any]:
        """Normalize a YARN application object to our schema."""
        return {
            "job_id": app.get("id", ""),
            "job_name": app.get("name", ""),
            "state": app.get("state", "UNKNOWN"),
            "queue": app.get("queue", "default"),
            "user_name": app.get("user", ""),
            "submitted_time": app.get("submittedTime", 0),
            "started_time": app.get("startedTime", 0),
            "finished_time": app.get("finishedTime", 0),
            "elapsed_ms": app.get("elapsedTime", 0),
            "maps_total": app.get("mapsTotal", 0),
            "maps_completed": app.get("mapsCompleted", 0),
            "reduces_total": app.get("reducesTotal", 0),
            "reduces_completed": app.get("reducesCompleted", 0),
            "vcores_seconds": app.get("vcoreSeconds", 0),
            "memory_seconds": app.get("memorySeconds", 0),
            "allocated_mb": app.get("allocatedMB", 0),
            "allocated_vcores": app.get("allocatedVCores", 0),
            "progress": app.get("progress", 0.0),
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "source": "yarn_api",
        }

    def publish_jobs(self, jobs: List[Dict]):
        """Publish job payloads to Kafka."""
        for job in jobs:
            try:
                future = self.producer.send(
                    self.topic,
                    key=job["job_id"].encode("utf-8"),
                    value=job,
                )
                future.get(timeout=10)
            except KafkaError as e:
                logger.error(f"Failed to publish job {job.get('job_id')}: {e}")

        logger.info(f"Published {len(jobs)} job metrics")

    def run(self):
        """Main polling loop."""
        logger.info(f"Starting YARN polling loop | interval={self.interval}s")

        def _shutdown(sig, frame):
            self.running = False

        signal.signal(signal.SIGTERM, _shutdown)
        signal.signal(signal.SIGINT, _shutdown)

        while self.running:
            try:
                if self.simulate:
                    import random
                    jobs = [self._simulate_job() for _ in range(random.randint(1, 5))]
                else:
                    raw_apps = self.get_applications()
                    jobs = [self._transform_app(app) for app in raw_apps]
                    if not jobs:
                        logger.info("No active YARN applications found")

                if jobs:
                    self.publish_jobs(jobs)

                # Also publish cluster-level scheduler metrics
                scheduler = (
                    None if self.simulate else self.get_scheduler_info()
                )
                if scheduler:
                    self.producer.send(
                        "yarn-scheduler",
                        value={
                            "timestamp": datetime.now(timezone.utc).isoformat(),
                            "scheduler": scheduler,
                        },
                    )
            except Exception as e:
                logger.error(f"Polling error: {e}", exc_info=True)

            time.sleep(self.interval)

        self.producer.flush()
        self.producer.close()
        logger.info("YARNPoller stopped.")


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser()
    parser.add_argument("--yarn-host", default=os.environ.get("YARN_RM_HOST", "localhost"))
    parser.add_argument("--yarn-port", type=int, default=int(os.environ.get("YARN_RM_PORT", 8088)))
    parser.add_argument("--kafka-servers", default=os.environ.get("KAFKA_BOOTSTRAP_SERVERS", "localhost:9092"))
    parser.add_argument("--interval", type=int, default=15)
    parser.add_argument("--simulate", action="store_true", help="Use simulated data (no real YARN needed)")
    args = parser.parse_args()

    poller = YARNPoller(
        yarn_host=args.yarn_host,
        yarn_port=args.yarn_port,
        kafka_servers=args.kafka_servers,
        interval=args.interval,
        simulate=args.simulate,
    )
    poller.run()
