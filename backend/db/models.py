"""
db/models.py — SQLAlchemy ORM Models
======================================
Mirrors the TimescaleDB hypertable schema.
"""

from datetime import datetime
from typing import Optional

from sqlalchemy import (
    BigInteger,
    Boolean,
    Column,
    DateTime,
    Double,
    Float,
    Integer,
    String,
    Text,
)
from sqlalchemy.sql import func

from db.connection import Base


class NodeMetric(Base):
    __tablename__ = "node_metrics"

    time = Column(DateTime(timezone=True), primary_key=True, default=func.now())
    node_id = Column(String(128), primary_key=True, nullable=False)
    hostname = Column(String(256))
    cpu_percent = Column(Float)
    cpu_user = Column(Float)
    cpu_system = Column(Float)
    cpu_iowait = Column(Float)
    memory_total = Column(BigInteger)
    memory_used = Column(BigInteger)
    memory_percent = Column(Float)
    memory_available = Column(BigInteger)
    disk_total = Column(BigInteger)
    disk_used = Column(BigInteger)
    disk_percent = Column(Float)
    disk_read_bytes = Column(BigInteger)
    disk_write_bytes = Column(BigInteger)
    net_bytes_sent = Column(BigInteger)
    net_bytes_recv = Column(BigInteger)
    load_avg_1m = Column(Float)
    load_avg_5m = Column(Float)
    load_avg_15m = Column(Float)
    status = Column(String(32), default="healthy")


class YarnJob(Base):
    __tablename__ = "yarn_jobs"

    time = Column(DateTime(timezone=True), primary_key=True, default=func.now())
    job_id = Column(String(256), primary_key=True, nullable=False)
    job_name = Column(Text)
    state = Column(String(32))
    queue = Column(String(128))
    user_name = Column(String(128))
    submitted_time = Column(BigInteger)
    started_time = Column(BigInteger)
    finished_time = Column(BigInteger)
    elapsed_ms = Column(BigInteger)
    maps_total = Column(Integer)
    maps_completed = Column(Integer)
    reduces_total = Column(Integer)
    reduces_completed = Column(Integer)
    vcores_seconds = Column(BigInteger)
    memory_seconds = Column(BigInteger)
    allocated_mb = Column(Integer)
    allocated_vcores = Column(Integer)
    progress = Column(Float)


class Alert(Base):
    __tablename__ = "alerts"

    id = Column(BigInteger, primary_key=True, autoincrement=True)
    time = Column(DateTime(timezone=True), default=func.now(), nullable=False)
    node_id = Column(String(128))
    alert_type = Column(String(64), nullable=False)
    severity = Column(String(32), nullable=False)
    metric_value = Column(Float)
    threshold_value = Column(Float)
    message = Column(Text)
    resolved = Column(Boolean, default=False)
    resolved_at = Column(DateTime(timezone=True))
    notified = Column(Boolean, default=False)


class MlPrediction(Base):
    __tablename__ = "ml_predictions"

    time = Column(DateTime(timezone=True), primary_key=True, default=func.now())
    node_id = Column(String(128), primary_key=True, nullable=False)
    metric = Column(String(64), primary_key=True, nullable=False)
    predicted_value = Column(Float)
    actual_value = Column(Float)
    horizon_minutes = Column(Integer)
    model_version = Column(String(32))


class Anomaly(Base):
    __tablename__ = "anomalies"

    time = Column(DateTime(timezone=True), primary_key=True, default=func.now())
    node_id = Column(String(128), primary_key=True, nullable=False)
    metric = Column(String(64), primary_key=True, nullable=False)
    metric_value = Column(Float)
    anomaly_score = Column(Float)
    is_anomaly = Column(Boolean, nullable=False)
    severity = Column(String(32))


class NodeRegistry(Base):
    __tablename__ = "node_registry"

    node_id = Column(String(128), primary_key=True)
    hostname = Column(String(256))
    ip_address = Column(String(64))
    rack = Column(String(128), default="default")
    registered_at = Column(DateTime(timezone=True), default=func.now())
    last_heartbeat = Column(DateTime(timezone=True))
    status = Column(String(32), default="unknown")
