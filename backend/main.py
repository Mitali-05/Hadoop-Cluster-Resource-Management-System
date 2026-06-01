"""
main.py — Hadoop Monitor Backend
==================================
FastAPI application entrypoint. Wires together:
  - REST API routes
  - WebSocket streaming
  - Kafka consumer (background task)
  - ML scheduler (background task)
"""

import asyncio
import logging
import os
from contextlib import asynccontextmanager

from dotenv import load_dotenv
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.gzip import GZipMiddleware

from api.routes_metrics import router as metrics_router
from api.routes_jobs import router as jobs_router
from api.routes_alerts import router as alerts_router
from api.routes_ml import router as ml_router
from api.routes_ws import router as ws_router
from aggregator.consumer import KafkaMetricsConsumer
from alerts.engine import AlertEngine
from db.connection import init_db
from ml.anomaly import AnomalyDetector
from ml.forecaster import LoadForecaster

load_dotenv()

logging.basicConfig(
    level=os.environ.get("LOG_LEVEL", "INFO"),
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
)
logger = logging.getLogger("hadoop_monitor")

# ─── Background tasks registry ────────────────────────────
_background_tasks = []


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Startup / shutdown lifecycle manager."""
    logger.info("🚀 Starting Hadoop Monitor Backend")

    # Initialize database connection pool
    await init_db()
    logger.info("✅ Database connection pool ready")

    # Start Kafka consumer
    consumer = KafkaMetricsConsumer(
        bootstrap_servers=os.environ.get(
            "KAFKA_BOOTSTRAP_SERVERS", "localhost:9092"
        ),
    )
    task_consumer = asyncio.create_task(consumer.start())
    _background_tasks.append(task_consumer)
    logger.info("✅ Kafka consumer started")

    # Start alert engine
    alert_engine = AlertEngine()
    task_alerts = asyncio.create_task(alert_engine.run())
    _background_tasks.append(task_alerts)
    logger.info("✅ Alert engine started")

    # Start anomaly detector
    anomaly_detector = AnomalyDetector()
    task_anomaly = asyncio.create_task(anomaly_detector.run_scheduled())
    _background_tasks.append(task_anomaly)
    logger.info("✅ Anomaly detector started")

    # Start load forecaster
    forecaster = LoadForecaster()
    task_forecast = asyncio.create_task(forecaster.run_scheduled())
    _background_tasks.append(task_forecast)
    logger.info("✅ Load forecaster started")

    logger.info("🎯 Hadoop Monitor Backend ready | http://0.0.0.0:8000/docs")
    yield

    # Shutdown
    logger.info("🛑 Shutting down background tasks...")
    for task in _background_tasks:
        task.cancel()
    await asyncio.gather(*_background_tasks, return_exceptions=True)
    logger.info("✅ Clean shutdown complete")


# ─── FastAPI App ──────────────────────────────────────────
app = FastAPI(
    title="Hadoop Cluster Monitor API",
    description=(
        "Production-grade distributed monitoring system for Hadoop clusters. "
        "Tracks node metrics, YARN jobs, load balance, and provides ML-powered insights."
    ),
    version="1.0.0",
    docs_url="/docs",
    redoc_url="/redoc",
    lifespan=lifespan,
)

# ─── Middleware ───────────────────────────────────────────
cors_origins = os.environ.get("CORS_ORIGINS", "http://localhost:3000").split(",")
app.add_middleware(
    CORSMiddleware,
    allow_origins=cors_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)
app.add_middleware(GZipMiddleware, minimum_size=1000)

# ─── Routers ─────────────────────────────────────────────
app.include_router(metrics_router, prefix="/api/v1", tags=["Node Metrics"])
app.include_router(jobs_router, prefix="/api/v1", tags=["YARN Jobs"])
app.include_router(alerts_router, prefix="/api/v1", tags=["Alerts"])
app.include_router(ml_router, prefix="/api/v1", tags=["ML Insights"])
app.include_router(ws_router, tags=["WebSocket"])


@app.get("/health", tags=["Health"])
async def health_check():
    """Health check endpoint for load balancers and Docker healthchecks."""
    return {"status": "healthy", "service": "hadoop-monitor-backend"}


@app.get("/", tags=["Root"])
async def root():
    return {
        "service": "Hadoop Cluster Monitor",
        "version": "1.0.0",
        "docs": "/docs",
        "health": "/health",
    }
