"""
tests/unit/test_alert_engine.py
================================
Unit tests for pure-logic utilities and the scheduler simulator.
These require NO running services (no Kafka, no Postgres, no FastAPI).
"""
import sys
import os
import statistics
from datetime import datetime, timezone, timedelta

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "../../backend"))

from utils.metrics_math import (
    coefficient_of_variation,
    compute_cluster_balance,
    is_alert_in_cooldown,
    format_bytes,
    format_duration_sec,
)
from scheduler_sim.simulator import (
    FIFOScheduler,
    CapacityScheduler,
    ClusterResources,
    generate_sample_jobs,
    run_comparison,
)


class TestCoefficientOfVariation:
    def test_balanced_values(self):
        cv = coefficient_of_variation([40.0, 42.0, 41.0, 39.0, 43.0])
        assert cv < 0.05, f"Expected low CV for balanced load, got {cv:.4f}"

    def test_imbalanced_values(self):
        cv = coefficient_of_variation([5.0, 95.0, 5.0, 90.0, 8.0])
        assert cv > 0.5, f"Expected high CV for imbalanced load, got {cv:.4f}"

    def test_zero_mean_returns_zero(self):
        assert coefficient_of_variation([0.0, 0.0, 0.0]) == 0.0

    def test_single_element_returns_zero(self):
        assert coefficient_of_variation([55.0]) == 0.0

    def test_empty_list_returns_zero(self):
        assert coefficient_of_variation([]) == 0.0

    def test_identical_values_near_zero(self):
        assert coefficient_of_variation([50.0, 50.0, 50.0, 50.0]) == 0.0

    def test_cv_is_non_negative(self):
        for values in [[10, 20], [30, 40, 50, 60], [1, 100]]:
            assert coefficient_of_variation(values) >= 0.0


class TestComputeClusterBalance:
    def test_balanced_cluster(self):
        result = compute_cluster_balance([40.0, 42.0, 38.0, 41.0])
        assert result["status"] == "balanced"
        assert result["cv"] < 0.15

    def test_heavily_imbalanced(self):
        result = compute_cluster_balance([5.0, 95.0, 5.0, 90.0])
        assert result["status"] == "imbalanced"
        assert result["cv"] > 0.3

    def test_empty_values(self):
        result = compute_cluster_balance([])
        assert result["cv"] == 0.0
        assert result["status"] == "unknown"

    def test_single_node(self):
        result = compute_cluster_balance([75.0])
        assert result["cv"] == 0.0
        assert result["status"] == "unknown"

    def test_all_fields_present(self):
        result = compute_cluster_balance([30.0, 35.0, 32.0])
        for field in ("cv", "status", "recommendation"):
            assert field in result

    def test_recommendation_is_nonempty_string(self):
        result = compute_cluster_balance([50.0, 55.0, 48.0])
        assert isinstance(result["recommendation"], str) and len(result["recommendation"]) > 0


class TestAlertCooldown:
    def test_no_cooldown_first_time(self):
        assert not is_alert_in_cooldown({}, "datanode-1", "cpu_high")

    def test_cooldown_active_immediately_after(self):
        cooldowns = {"datanode-1:cpu_high": datetime.now(timezone.utc)}
        assert is_alert_in_cooldown(cooldowns, "datanode-1", "cpu_high", 300)

    def test_cooldown_expired(self):
        cooldowns = {"datanode-1:cpu_high": datetime.now(timezone.utc) - timedelta(seconds=400)}
        assert not is_alert_in_cooldown(cooldowns, "datanode-1", "cpu_high", 300)

    def test_different_type_not_cooled(self):
        cooldowns = {"datanode-1:cpu_high": datetime.now(timezone.utc)}
        assert not is_alert_in_cooldown(cooldowns, "datanode-1", "memory_high")

    def test_different_node_not_cooled(self):
        cooldowns = {"datanode-1:cpu_high": datetime.now(timezone.utc)}
        assert not is_alert_in_cooldown(cooldowns, "datanode-2", "cpu_high")

    def test_zero_cooldown_always_expired(self):
        cooldowns = {"datanode-1:cpu_high": datetime.now(timezone.utc)}
        assert not is_alert_in_cooldown(cooldowns, "datanode-1", "cpu_high", 0)

    def test_partial_cooldown_boundaries(self):
        cooldowns = {"n:disk": datetime.now(timezone.utc) - timedelta(seconds=50)}
        assert is_alert_in_cooldown(cooldowns, "n", "disk", 60)
        assert not is_alert_in_cooldown(cooldowns, "n", "disk", 30)


class TestFormatters:
    def test_format_bytes_b(self):    assert "B" in format_bytes(500)
    def test_format_bytes_kb(self):   assert "KB" in format_bytes(2048)
    def test_format_bytes_mb(self):   assert "MB" in format_bytes(5 * 1024 * 1024)
    def test_format_bytes_gb(self):   assert "GB" in format_bytes(3 * 1024 ** 3)
    def test_duration_seconds(self):  assert "s" in format_duration_sec(45) and "m" not in format_duration_sec(45)
    def test_duration_minutes(self):  assert "m" in format_duration_sec(180)
    def test_duration_hours(self):    assert "h" in format_duration_sec(7200)


class TestClusterResources:
    def test_initial_free_capacity(self):
        c = ClusterResources(total_vcores=16, total_memory_mb=32768)
        assert c.free_vcores == 16 and c.free_memory_mb == 32768

    def test_can_allocate_within_limits(self):
        assert ClusterResources(total_vcores=16, total_memory_mb=32768).can_allocate(8, 16384)

    def test_cannot_allocate_over_vcores(self):
        assert not ClusterResources(total_vcores=8, total_memory_mb=32768).can_allocate(10, 1024)

    def test_cannot_allocate_over_memory(self):
        assert not ClusterResources(total_vcores=32, total_memory_mb=4096).can_allocate(1, 8192)

    def test_allocate_and_release_cycle(self):
        c = ClusterResources(total_vcores=16, total_memory_mb=32768)
        c.allocate(4, 8192)
        assert c.used_vcores == 4
        c.release(4, 8192)
        assert c.used_vcores == 0

    def test_release_does_not_go_negative(self):
        c = ClusterResources()
        c.release(999, 999999)
        assert c.used_vcores == 0 and c.used_memory_mb == 0

    def test_exact_capacity_boundary(self):
        c = ClusterResources(total_vcores=8, total_memory_mb=16384)
        assert c.can_allocate(8, 16384)
        c.allocate(8, 16384)
        assert not c.can_allocate(1, 1)


class TestFIFOScheduler:
    def test_completes_all_jobs(self):
        jobs = generate_sample_jobs(20, seed=1)
        completed = FIFOScheduler(ClusterResources()).run_simulation(jobs)
        assert len(completed) == 20

    def test_all_wait_times_non_negative(self):
        for job in FIFOScheduler(ClusterResources()).run_simulation(generate_sample_jobs(15, seed=42)):
            assert job.wait_time >= 0, f"{job.job_id} wait_time={job.wait_time}"

    def test_finish_after_start(self):
        for job in FIFOScheduler(ClusterResources()).run_simulation(generate_sample_jobs(10, seed=7)):
            assert job.finish_time >= job.start_time


class TestCapacityScheduler:
    def test_completes_all_jobs(self):
        completed = CapacityScheduler(ClusterResources()).run_simulation(generate_sample_jobs(20, seed=1))
        assert len(completed) == 20

    def test_all_wait_times_non_negative(self):
        for job in CapacityScheduler(ClusterResources()).run_simulation(generate_sample_jobs(20, seed=99)):
            assert job.wait_time >= 0, f"{job.job_id} wait_time={job.wait_time}"

    def test_finish_after_start(self):
        for job in CapacityScheduler(ClusterResources()).run_simulation(generate_sample_jobs(10, seed=5)):
            assert job.finish_time >= job.start_time

    def test_high_priority_not_starved_vs_batch(self):
        completed = CapacityScheduler(ClusterResources()).run_simulation(generate_sample_jobs(60, seed=77))
        hp = [j.wait_time for j in completed if j.queue == "high-priority"]
        batch = [j.wait_time for j in completed if j.queue == "batch"]
        if hp and batch:
            assert statistics.mean(hp) <= statistics.mean(batch) * 2.0


class TestRunComparison:
    def test_structure(self):
        r = run_comparison(n_jobs=20)
        assert all(k in r for k in ("fifo", "capacity", "comparison", "simulation_params"))

    def test_job_counts_match(self):
        r = run_comparison(n_jobs=30)
        assert r["fifo"]["jobs_completed"] == 30
        assert r["capacity"]["jobs_completed"] == 30

    def test_comparison_fields(self):
        cmp = run_comparison(n_jobs=20)["comparison"]
        assert "wait_time_improvement_pct" in cmp
        assert isinstance(cmp["recommendation"], str)

    def test_fifo_stats_fields_present(self):
        fifo = run_comparison(n_jobs=20)["fifo"]
        for field in ("avg_wait_ms", "median_wait_ms", "max_wait_ms", "p95_wait_ms", "total_time_ms"):
            assert field in fifo, f"Missing FIFO field: {field}"

    def test_by_queue_breakdown(self):
        r = run_comparison(n_jobs=20)
        assert "by_queue" in r["fifo"] and "by_queue" in r["capacity"]

    def test_wait_times_non_negative(self):
        r = run_comparison(n_jobs=25)
        assert r["fifo"]["avg_wait_ms"] >= 0
        assert r["capacity"]["avg_wait_ms"] >= 0

    def test_deterministic_with_same_seed(self):
        r1 = run_comparison(n_jobs=15)
        r2 = run_comparison(n_jobs=15)
        assert r1["fifo"]["avg_wait_ms"] == r2["fifo"]["avg_wait_ms"]

    def test_larger_job_count(self):
        # With 100 jobs and a fixed cluster, some may not finish within the
        # default 600s time limit — verify at least 80% complete successfully.
        r = run_comparison(n_jobs=100)
        assert r["fifo"]["jobs_completed"] >= 80
        assert r["capacity"]["jobs_completed"] >= 80
