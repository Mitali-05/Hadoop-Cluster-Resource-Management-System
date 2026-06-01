"""
tests/integration/test_api.py
==============================
Integration tests for the FastAPI endpoints.
Requires a running backend (docker-compose up backend timescaledb).

Run with:
    pytest tests/integration/ -v --tb=short
"""
import pytest
import httpx

BASE_URL = "http://localhost:8000"


@pytest.fixture
def client():
    return httpx.Client(base_url=BASE_URL, timeout=15)


class TestHealth:
    def test_health_endpoint(self, client):
        resp = client.get("/health")
        assert resp.status_code == 200
        data = resp.json()
        assert data["status"] == "healthy"

    def test_root_endpoint(self, client):
        resp = client.get("/")
        assert resp.status_code == 200
        data = resp.json()
        assert "service" in data
        assert "docs" in data


class TestMetricsAPI:
    def test_get_nodes(self, client):
        resp = client.get("/api/v1/nodes")
        assert resp.status_code == 200
        data = resp.json()
        assert "nodes" in data
        assert "cluster" in data
        assert "as_of" in data

    def test_cluster_summary_fields(self, client):
        resp = client.get("/api/v1/nodes")
        cluster = resp.json()["cluster"]
        for field in ["total_nodes", "healthy_nodes", "avg_cpu", "avg_memory", "balance_cv"]:
            assert field in cluster, f"Missing field: {field}"

    def test_get_load_balance(self, client):
        resp = client.get("/api/v1/load-balance")
        assert resp.status_code == 200
        data = resp.json()
        assert "nodes" in data
        assert "analysis" in data
        assert "suggestions" in data

    def test_node_metrics_invalid_bucket(self, client):
        resp = client.get("/api/v1/nodes/datanode-1/metrics", params={"bucket": "invalid"})
        assert resp.status_code == 400


class TestJobsAPI:
    def test_get_jobs(self, client):
        resp = client.get("/api/v1/jobs")
        assert resp.status_code == 200
        data = resp.json()
        assert "jobs" in data
        assert "total" in data

    def test_get_jobs_state_filter(self, client):
        for state in ["RUNNING", "SUCCEEDED", "FAILED"]:
            resp = client.get("/api/v1/jobs", params={"state": state})
            assert resp.status_code == 200
            data = resp.json()
            for job in data["jobs"]:
                assert job["state"] == state, f"Expected {state}, got {job['state']}"

    def test_get_job_stats(self, client):
        resp = client.get("/api/v1/jobs/stats")
        assert resp.status_code == 200
        data = resp.json()
        assert "by_queue" in data


class TestAlertsAPI:
    def test_get_alerts(self, client):
        resp = client.get("/api/v1/alerts")
        assert resp.status_code == 200
        data = resp.json()
        assert "alerts" in data
        assert "unresolved_by_severity" in data

    def test_get_unresolved_alerts(self, client):
        resp = client.get("/api/v1/alerts", params={"resolved": False})
        assert resp.status_code == 200
        for alert in resp.json()["alerts"]:
            assert not alert["resolved"]

    def test_get_alerts_severity_filter(self, client):
        for severity in ["critical", "warning", "info"]:
            resp = client.get("/api/v1/alerts", params={"severity": severity})
            assert resp.status_code == 200
            for alert in resp.json()["alerts"]:
                assert alert["severity"] == severity


class TestMLAPI:
    def test_get_anomalies(self, client):
        resp = client.get("/api/v1/ml/anomalies")
        assert resp.status_code == 200
        data = resp.json()
        assert "anomalies" in data
        assert "total" in data

    def test_get_forecast(self, client):
        resp = client.get("/api/v1/ml/forecast")
        assert resp.status_code == 200
        data = resp.json()
        assert "forecasts" in data

    def test_get_scaling_recommendations(self, client):
        resp = client.get("/api/v1/ml/scaling-recommendations")
        assert resp.status_code == 200
        data = resp.json()
        assert "recommendations" in data

    def test_scheduler_compare_default(self, client):
        resp = client.get("/api/v1/scheduler/compare")
        assert resp.status_code == 200
        data = resp.json()
        assert "fifo" in data
        assert "capacity" in data
        assert data["fifo"]["jobs_completed"] == 50
        assert data["capacity"]["jobs_completed"] == 50

    def test_scheduler_compare_custom_jobs(self, client):
        resp = client.get("/api/v1/scheduler/compare", params={"n_jobs": 100})
        assert resp.status_code == 200
        assert resp.json()["fifo"]["jobs_completed"] == 100

    def test_scheduler_compare_min_jobs(self, client):
        resp = client.get("/api/v1/scheduler/compare", params={"n_jobs": 5})
        # Below minimum (10), should return 422
        assert resp.status_code == 422
