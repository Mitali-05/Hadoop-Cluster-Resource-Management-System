-- ============================================================
-- Hadoop Monitor — TimescaleDB Schema
-- Migration: 001_init.sql
-- ============================================================

-- Enable TimescaleDB extension
CREATE EXTENSION IF NOT EXISTS timescaledb;

-- ─── Node Metrics (hypertable) ────────────────────────────
CREATE TABLE IF NOT EXISTS node_metrics (
    time            TIMESTAMPTZ     NOT NULL,
    node_id         TEXT            NOT NULL,
    hostname        TEXT,
    cpu_percent     DOUBLE PRECISION,
    cpu_user        DOUBLE PRECISION,
    cpu_system      DOUBLE PRECISION,
    cpu_iowait      DOUBLE PRECISION,
    memory_total    BIGINT,
    memory_used     BIGINT,
    memory_percent  DOUBLE PRECISION,
    memory_available BIGINT,
    disk_total      BIGINT,
    disk_used       BIGINT,
    disk_percent    DOUBLE PRECISION,
    disk_read_bytes  BIGINT,
    disk_write_bytes BIGINT,
    net_bytes_sent  BIGINT,
    net_bytes_recv  BIGINT,
    load_avg_1m     DOUBLE PRECISION,
    load_avg_5m     DOUBLE PRECISION,
    load_avg_15m    DOUBLE PRECISION,
    status          TEXT DEFAULT 'healthy'
);

-- Convert to hypertable (partitioned by time)
SELECT create_hypertable('node_metrics', 'time', if_not_exists => TRUE);

-- Indexes for common query patterns
CREATE INDEX IF NOT EXISTS idx_node_metrics_node_time ON node_metrics (node_id, time DESC);
CREATE INDEX IF NOT EXISTS idx_node_metrics_cpu ON node_metrics (time DESC, cpu_percent);

-- Compression policy: compress chunks older than 7 days
SELECT add_compression_policy('node_metrics', INTERVAL '7 days');

-- Retention policy: drop data older than 90 days
SELECT add_retention_policy('node_metrics', INTERVAL '90 days');

-- ─── YARN Jobs ────────────────────────────────────────────
CREATE TABLE IF NOT EXISTS yarn_jobs (
    time                TIMESTAMPTZ     NOT NULL,
    job_id              TEXT            NOT NULL,
    job_name            TEXT,
    state               TEXT,           -- RUNNING, SUCCEEDED, FAILED, KILLED
    queue               TEXT,
    user_name           TEXT,
    submitted_time      BIGINT,
    started_time        BIGINT,
    finished_time       BIGINT,
    elapsed_ms          BIGINT,
    maps_total          INT,
    maps_completed      INT,
    reduces_total       INT,
    reduces_completed   INT,
    vcores_seconds      BIGINT,
    memory_seconds      BIGINT,
    allocated_mb        INT,
    allocated_vcores    INT,
    progress            DOUBLE PRECISION
);

SELECT create_hypertable('yarn_jobs', 'time', if_not_exists => TRUE);
CREATE INDEX IF NOT EXISTS idx_yarn_jobs_id_time ON yarn_jobs (job_id, time DESC);
CREATE INDEX IF NOT EXISTS idx_yarn_jobs_state ON yarn_jobs (state, time DESC);

-- ─── Alerts ───────────────────────────────────────────────
CREATE TABLE IF NOT EXISTS alerts (
    id              BIGSERIAL,
    time            TIMESTAMPTZ     NOT NULL DEFAULT NOW(),
    node_id         TEXT,
    alert_type      TEXT            NOT NULL,  -- cpu_high, memory_high, imbalance, node_down
    severity        TEXT            NOT NULL,  -- info, warning, critical
    metric_value    DOUBLE PRECISION,
    threshold_value DOUBLE PRECISION,
    message         TEXT,
    resolved        BOOLEAN         DEFAULT FALSE,
    resolved_at     TIMESTAMPTZ,
    notified        BOOLEAN         DEFAULT FALSE
);

SELECT create_hypertable('alerts', 'time', if_not_exists => TRUE);
CREATE INDEX IF NOT EXISTS idx_alerts_node_time ON alerts (node_id, time DESC);
CREATE INDEX IF NOT EXISTS idx_alerts_resolved ON alerts (resolved, time DESC);

-- ─── ML Predictions ───────────────────────────────────────
CREATE TABLE IF NOT EXISTS ml_predictions (
    time            TIMESTAMPTZ     NOT NULL,
    node_id         TEXT            NOT NULL,
    metric          TEXT            NOT NULL,  -- cpu_percent, memory_percent
    predicted_value DOUBLE PRECISION,
    actual_value    DOUBLE PRECISION,
    horizon_minutes INT,                       -- how far ahead was predicted
    model_version   TEXT
);

SELECT create_hypertable('ml_predictions', 'time', if_not_exists => TRUE);
CREATE INDEX IF NOT EXISTS idx_ml_predictions_node ON ml_predictions (node_id, metric, time DESC);

-- ─── Anomalies ────────────────────────────────────────────
CREATE TABLE IF NOT EXISTS anomalies (
    time            TIMESTAMPTZ     NOT NULL,
    node_id         TEXT            NOT NULL,
    metric          TEXT            NOT NULL,
    metric_value    DOUBLE PRECISION,
    anomaly_score   DOUBLE PRECISION,  -- IsolationForest score (-1 to 1)
    is_anomaly      BOOLEAN         NOT NULL,
    severity        TEXT            -- low, medium, high
);

SELECT create_hypertable('anomalies', 'time', if_not_exists => TRUE);
CREATE INDEX IF NOT EXISTS idx_anomalies_node_time ON anomalies (node_id, time DESC);

-- ─── Continuous Aggregates (materialized views) ───────────
-- 1-minute averages (for real-time dashboard)
CREATE MATERIALIZED VIEW IF NOT EXISTS node_metrics_1min
WITH (timescaledb.continuous) AS
SELECT
    time_bucket('1 minute', time) AS bucket,
    node_id,
    AVG(cpu_percent)        AS avg_cpu,
    MAX(cpu_percent)        AS max_cpu,
    AVG(memory_percent)     AS avg_memory,
    MAX(memory_percent)     AS max_memory,
    AVG(disk_percent)       AS avg_disk,
    COUNT(*)                AS sample_count
FROM node_metrics
GROUP BY bucket, node_id
WITH NO DATA;

-- 1-hour aggregates (for trend charts)
CREATE MATERIALIZED VIEW IF NOT EXISTS node_metrics_1hour
WITH (timescaledb.continuous) AS
SELECT
    time_bucket('1 hour', time) AS bucket,
    node_id,
    AVG(cpu_percent)        AS avg_cpu,
    MAX(cpu_percent)        AS max_cpu,
    AVG(memory_percent)     AS avg_memory,
    MAX(memory_percent)     AS max_memory,
    AVG(disk_percent)       AS avg_disk,
    COUNT(*)                AS sample_count
FROM node_metrics
GROUP BY bucket, node_id
WITH NO DATA;

-- Refresh policies
SELECT add_continuous_aggregate_policy('node_metrics_1min',
    start_offset => INTERVAL '10 minutes',
    end_offset   => INTERVAL '1 minute',
    schedule_interval => INTERVAL '1 minute');

SELECT add_continuous_aggregate_policy('node_metrics_1hour',
    start_offset => INTERVAL '3 hours',
    end_offset   => INTERVAL '1 hour',
    schedule_interval => INTERVAL '1 hour');

-- ─── Seed node registry ───────────────────────────────────
CREATE TABLE IF NOT EXISTS node_registry (
    node_id         TEXT PRIMARY KEY,
    hostname        TEXT,
    ip_address      TEXT,
    rack            TEXT DEFAULT 'default',
    registered_at   TIMESTAMPTZ DEFAULT NOW(),
    last_heartbeat  TIMESTAMPTZ,
    status          TEXT DEFAULT 'unknown'
);

-- Insert sample nodes for development
INSERT INTO node_registry (node_id, hostname, ip_address, rack) VALUES
    ('namenode-1',  'namenode',   '10.0.0.1', '/rack1'),
    ('datanode-1',  'datanode-1', '10.0.0.2', '/rack1'),
    ('datanode-2',  'datanode-2', '10.0.0.3', '/rack1'),
    ('datanode-3',  'datanode-3', '10.0.0.4', '/rack2'),
    ('datanode-4',  'datanode-4', '10.0.0.5', '/rack2'),
    ('datanode-5',  'datanode-5', '10.0.0.6', '/rack2')
ON CONFLICT (node_id) DO NOTHING;
