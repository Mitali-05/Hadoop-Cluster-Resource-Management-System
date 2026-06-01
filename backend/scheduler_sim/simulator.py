"""
scheduler_sim/simulator.py — YARN Scheduler Simulator
=======================================================
Simulates FIFO vs Capacity Scheduler behavior for educational
and benchmarking purposes. Demonstrates queue wait times,
resource utilization, and job throughput differences.
"""

import asyncio
import heapq
import random
import statistics
from dataclasses import dataclass, field
from typing import List, Dict, Any, Tuple
from datetime import datetime


@dataclass(order=True)
class Job:
    """Represents a simulated Hadoop job."""
    priority: int
    job_id: str = field(compare=False)
    name: str = field(compare=False)
    queue: str = field(compare=False)
    user: str = field(compare=False)
    cpu_required: int = field(compare=False)   # vCores
    memory_required: int = field(compare=False)  # MB
    duration_ms: int = field(compare=False)    # Expected runtime
    submit_time: float = field(compare=False)
    start_time: float = field(default=0.0, compare=False)
    finish_time: float = field(default=0.0, compare=False)
    wait_time: float = field(default=0.0, compare=False)


@dataclass
class ClusterResources:
    """Simulated cluster resource pool."""
    total_vcores: int = 32
    total_memory_mb: int = 65536  # 64GB
    used_vcores: int = 0
    used_memory_mb: int = 0

    @property
    def free_vcores(self) -> int:
        return self.total_vcores - self.used_vcores

    @property
    def free_memory_mb(self) -> int:
        return self.total_memory_mb - self.used_memory_mb

    def can_allocate(self, vcores: int, memory: int) -> bool:
        return vcores <= self.free_vcores and memory <= self.free_memory_mb

    def allocate(self, vcores: int, memory: int):
        self.used_vcores += vcores
        self.used_memory_mb += memory

    def release(self, vcores: int, memory: int):
        self.used_vcores = max(0, self.used_vcores - vcores)
        self.used_memory_mb = max(0, self.used_memory_mb - memory)


class FIFOScheduler:
    """
    First-In-First-Out Scheduler.
    Jobs are served strictly in submission order regardless of size or priority.
    """

    def __init__(self, cluster: ClusterResources):
        self.cluster = cluster
        self.queue: List[Job] = []
        self.running: List[Job] = []
        self.completed: List[Job] = []
        self.current_time = 0.0

    def submit(self, job: Job):
        self.queue.append(job)

    def tick(self, delta_ms: float = 100):
        """Advance simulation by delta_ms milliseconds."""
        self.current_time += delta_ms

        # Finish completed jobs
        still_running = []
        for job in self.running:
            if self.current_time >= job.finish_time:
                self.cluster.release(job.cpu_required, job.memory_required)
                self.completed.append(job)
            else:
                still_running.append(job)
        self.running = still_running

        # Schedule from queue (FIFO order)
        while self.queue:
            next_job = self.queue[0]
            if self.cluster.can_allocate(next_job.cpu_required, next_job.memory_required):
                self.queue.pop(0)
                next_job.start_time = self.current_time
                next_job.finish_time = self.current_time + next_job.duration_ms
                next_job.wait_time = max(0.0, self.current_time - next_job.submit_time)
                self.cluster.allocate(next_job.cpu_required, next_job.memory_required)
                self.running.append(next_job)
            else:
                break  # FIFO: can't skip jobs

    def run_simulation(self, jobs: List[Job], time_limit_ms: int = 600_000) -> List[Job]:
        """Run full simulation until all jobs complete or time limit."""
        for job in sorted(jobs, key=lambda j: j.submit_time):
            self.submit(job)

        while (self.queue or self.running) and self.current_time < time_limit_ms:
            self.tick(500)

        return self.completed


class CapacityScheduler:
    """
    Capacity Scheduler simulation.
    Multiple queues with capacity guarantees and preemption.
    Queues: high-priority (40%), default (40%), batch (20%)
    """

    QUEUE_CAPACITIES = {
        "high-priority": 0.40,
        "default": 0.40,
        "batch": 0.20,
    }

    def __init__(self, cluster: ClusterResources):
        self.cluster = cluster
        self.queues: Dict[str, List[Job]] = {q: [] for q in self.QUEUE_CAPACITIES}
        self.running: List[Job] = []
        self.completed: List[Job] = []
        self.current_time = 0.0

    def submit(self, job: Job):
        queue_name = job.queue if job.queue in self.queues else "default"
        self.queues[queue_name].append(job)
        # Sort queue by priority within each queue
        self.queues[queue_name].sort(key=lambda j: j.priority)

    def _queue_vcores_capacity(self, queue: str) -> int:
        return int(self.cluster.total_vcores * self.QUEUE_CAPACITIES[queue])

    def _queue_used_vcores(self, queue: str) -> int:
        return sum(j.cpu_required for j in self.running if j.queue == queue)

    def tick(self, delta_ms: float = 100):
        self.current_time += delta_ms

        # Finish completed jobs
        still_running = []
        for job in self.running:
            if self.current_time >= job.finish_time:
                self.cluster.release(job.cpu_required, job.memory_required)
                self.completed.append(job)
            else:
                still_running.append(job)
        self.running = still_running

        # Schedule from each queue (respect capacity guarantees)
        for queue_name, queue_jobs in self.queues.items():
            if not queue_jobs:
                continue

            queue_capacity = self._queue_vcores_capacity(queue_name)
            queue_used = self._queue_used_vcores(queue_name)

            # Can schedule if under queue capacity OR cluster has excess
            schedulable = []
            remaining = list(queue_jobs)
            for job in queue_jobs:
                within_capacity = (queue_used + job.cpu_required) <= queue_capacity
                cluster_ok = self.cluster.can_allocate(job.cpu_required, job.memory_required)

                if cluster_ok and (within_capacity or self.cluster.free_vcores > self.cluster.total_vcores * 0.1):
                    schedulable.append(job)
                    remaining.remove(job)
                    job.start_time = self.current_time
                    job.finish_time = self.current_time + job.duration_ms
                    job.wait_time = max(0.0, self.current_time - job.submit_time)
                    self.cluster.allocate(job.cpu_required, job.memory_required)
                    self.running.append(job)
                    queue_used += job.cpu_required

            self.queues[queue_name] = remaining

    def run_simulation(self, jobs: List[Job], time_limit_ms: int = 600_000) -> List[Job]:
        for job in sorted(jobs, key=lambda j: j.submit_time):
            self.submit(job)

        while (any(self.queues.values()) or self.running) and self.current_time < time_limit_ms:
            self.tick(500)

        return self.completed


def generate_sample_jobs(n: int = 50, seed: int = 42) -> List[Job]:
    """Generate a realistic mix of Hadoop jobs for simulation."""
    random.seed(seed)
    queues = ["high-priority", "default", "default", "batch", "batch"]
    users = ["analytics", "etl-pipeline", "reporting", "batch-user", "admin"]
    jobs = []

    for i in range(n):
        queue = random.choice(queues)
        priority = {"high-priority": 1, "default": 5, "batch": 10}[queue]

        jobs.append(Job(
            priority=priority,
            job_id=f"job_{i+1:04d}",
            name=f"MapReduceJob_{i+1}",
            queue=queue,
            user=random.choice(users),
            cpu_required=random.choice([1, 2, 2, 4, 4, 8]),
            memory_required=random.choice([1024, 2048, 2048, 4096, 8192]),
            duration_ms=random.randint(5_000, 120_000),
            submit_time=random.uniform(0, 60_000),
        ))

    return jobs


def run_comparison(n_jobs: int = 50) -> Dict[str, Any]:
    """
    Run both schedulers on identical job sets and compare results.
    Returns comprehensive comparison metrics.
    """
    jobs = generate_sample_jobs(n_jobs)

    # Deep copy jobs for each scheduler
    import copy
    jobs_fifo = copy.deepcopy(jobs)
    jobs_capacity = copy.deepcopy(jobs)

    # FIFO simulation
    fifo_cluster = ClusterResources()
    fifo_scheduler = FIFOScheduler(fifo_cluster)
    fifo_completed = fifo_scheduler.run_simulation(jobs_fifo)

    # Capacity simulation
    cap_cluster = ClusterResources()
    cap_scheduler = CapacityScheduler(cap_cluster)
    cap_completed = cap_scheduler.run_simulation(jobs_capacity)

    def summarize(completed: List[Job], label: str) -> Dict:
        if not completed:
            return {}
        wait_times = [j.wait_time for j in completed]
        durations = [j.finish_time - j.start_time for j in completed]
        return {
            "scheduler": label,
            "jobs_completed": len(completed),
            "avg_wait_ms": round(statistics.mean(wait_times), 1),
            "median_wait_ms": round(statistics.median(wait_times), 1),
            "max_wait_ms": round(max(wait_times), 1),
            "p95_wait_ms": round(sorted(wait_times)[int(len(wait_times) * 0.95)], 1),
            "avg_duration_ms": round(statistics.mean(durations), 1),
            "total_time_ms": round(max(j.finish_time for j in completed), 1),
            "by_queue": {
                queue: {
                    "count": sum(1 for j in completed if j.queue == queue),
                    "avg_wait_ms": round(
                        statistics.mean([j.wait_time for j in completed if j.queue == queue] or [0]), 1
                    ),
                }
                for queue in ["high-priority", "default", "batch"]
            },
        }

    fifo_stats = summarize(fifo_completed, "FIFO")
    cap_stats = summarize(cap_completed, "Capacity")

    # Calculate improvement
    if fifo_stats and cap_stats:
        wait_improvement_pct = (
            (fifo_stats["avg_wait_ms"] - cap_stats["avg_wait_ms"])
            / fifo_stats["avg_wait_ms"]
            * 100
        ) if fifo_stats["avg_wait_ms"] > 0 else 0

        total_time_diff_pct = (
            (fifo_stats["total_time_ms"] - cap_stats["total_time_ms"])
            / fifo_stats["total_time_ms"]
            * 100
        ) if fifo_stats["total_time_ms"] > 0 else 0
    else:
        wait_improvement_pct = 0
        total_time_diff_pct = 0

    return {
        "simulation_params": {
            "n_jobs": n_jobs,
            "cluster_vcores": 32,
            "cluster_memory_mb": 65536,
        },
        "fifo": fifo_stats,
        "capacity": cap_stats,
        "comparison": {
            "wait_time_improvement_pct": round(wait_improvement_pct, 1),
            "total_time_improvement_pct": round(total_time_diff_pct, 1),
            "recommendation": (
                "Capacity Scheduler recommended for mixed workloads with SLA requirements"
                if wait_improvement_pct > 5
                else "Both schedulers perform similarly for this workload mix"
            ),
        },
        "generated_at": datetime.utcnow().isoformat(),
    }
