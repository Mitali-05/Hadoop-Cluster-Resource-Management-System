"""
alerts/engine.py — Alert Engine
==================================
Polls latest metrics and fires alerts when thresholds are breached.
Supports Slack webhooks and SMTP email notifications.
"""

import asyncio
import logging
import os
import smtplib
import statistics
from datetime import datetime, timezone, timedelta
from email.mime.text import MIMEText
from typing import Dict, List, Optional

import aiohttp
from sqlalchemy import text

from aggregator.consumer import get_latest_metrics
from db.connection import AsyncSessionLocal

logger = logging.getLogger("alerts.engine")


class AlertEngine:
    """
    Periodically checks cluster metrics against thresholds and
    persists/notifies on breaches.
    """

    def __init__(self):
        self.cpu_threshold = float(os.environ.get("ALERT_CPU_THRESHOLD", 85))
        self.memory_threshold = float(os.environ.get("ALERT_MEMORY_THRESHOLD", 90))
        self.disk_threshold = float(os.environ.get("ALERT_DISK_THRESHOLD", 85))
        self.imbalance_cv_threshold = float(os.environ.get("ALERT_IMBALANCE_CV_THRESHOLD", 0.3))
        self.node_timeout_sec = int(os.environ.get("ALERT_NODE_TIMEOUT_SECONDS", 60))
        self.check_interval = 10  # seconds
        self.slack_webhook = os.environ.get("SLACK_WEBHOOK_URL", "")
        # Track recently fired alerts to avoid flooding (node_id + alert_type → last fired)
        self._alert_cooldowns: Dict[str, datetime] = {}
        self._cooldown_seconds = 300  # 5 min cooldown per alert type per node

    async def run(self):
        """Main alert checking loop."""
        logger.info(
            f"AlertEngine started | cpu>{self.cpu_threshold}% "
            f"| mem>{self.memory_threshold}% | disk>{self.disk_threshold}%"
        )
        while True:
            try:
                await self._check_all()
            except Exception as e:
                logger.error(f"Alert check error: {e}", exc_info=True)
            await asyncio.sleep(self.check_interval)

    async def _check_all(self):
        """Run all alert checks."""
        metrics = get_latest_metrics()
        if not metrics:
            return

        now = datetime.now(timezone.utc)
        cpu_values = []
        memory_values = []

        for node_id, data in metrics.items():
            cpu = data.get("cpu_percent", 0)
            memory = data.get("memory_percent", 0)
            disk = data.get("disk_percent", 0)
            cached_at_str = data.get("_cached_at")

            # Node timeout check
            if cached_at_str:
                try:
                    cached_at = datetime.fromisoformat(cached_at_str)
                    age_sec = (now - cached_at).total_seconds()
                    if age_sec > self.node_timeout_sec:
                        await self._fire(
                            node_id=node_id,
                            alert_type="node_down",
                            severity="critical",
                            metric_value=age_sec,
                            threshold_value=self.node_timeout_sec,
                            message=f"Node {node_id} has not sent metrics for {age_sec:.0f}s",
                        )
                except Exception:
                    pass

            # CPU threshold
            if cpu > self.cpu_threshold:
                severity = "critical" if cpu > 95 else "warning"
                await self._fire(
                    node_id=node_id,
                    alert_type="cpu_high",
                    severity=severity,
                    metric_value=cpu,
                    threshold_value=self.cpu_threshold,
                    message=f"CPU at {cpu:.1f}% on {node_id} (threshold: {self.cpu_threshold}%)",
                )
            cpu_values.append(cpu)

            # Memory threshold
            if memory > self.memory_threshold:
                severity = "critical" if memory > 95 else "warning"
                await self._fire(
                    node_id=node_id,
                    alert_type="memory_high",
                    severity=severity,
                    metric_value=memory,
                    threshold_value=self.memory_threshold,
                    message=f"Memory at {memory:.1f}% on {node_id} (threshold: {self.memory_threshold}%)",
                )
            memory_values.append(memory)

            # Disk threshold
            if disk > self.disk_threshold:
                await self._fire(
                    node_id=node_id,
                    alert_type="disk_high",
                    severity="warning",
                    metric_value=disk,
                    threshold_value=self.disk_threshold,
                    message=f"Disk at {disk:.1f}% on {node_id} (threshold: {self.disk_threshold}%)",
                )

        # Load imbalance check (coefficient of variation)
        if len(cpu_values) >= 2:
            cv = self._coefficient_of_variation(cpu_values)
            if cv > self.imbalance_cv_threshold:
                await self._fire(
                    node_id="cluster",
                    alert_type="load_imbalance",
                    severity="warning",
                    metric_value=round(cv, 3),
                    threshold_value=self.imbalance_cv_threshold,
                    message=(
                        f"Cluster CPU imbalance detected (CV={cv:.2f}). "
                        f"Min={min(cpu_values):.1f}%, Max={max(cpu_values):.1f}%"
                    ),
                )

    def _coefficient_of_variation(self, values: List[float]) -> float:
        """CV = std / mean. Measure of relative variability."""
        mean = statistics.mean(values)
        if mean == 0:
            return 0.0
        std = statistics.stdev(values)
        return std / mean

    def _is_cooldown(self, node_id: str, alert_type: str) -> bool:
        key = f"{node_id}:{alert_type}"
        last = self._alert_cooldowns.get(key)
        if last is None:
            return False
        return (datetime.now(timezone.utc) - last).total_seconds() < self._cooldown_seconds

    async def _fire(
        self,
        node_id: str,
        alert_type: str,
        severity: str,
        metric_value: float,
        threshold_value: float,
        message: str,
    ):
        """Persist alert and send notifications (with cooldown)."""
        if self._is_cooldown(node_id, alert_type):
            return

        key = f"{node_id}:{alert_type}"
        self._alert_cooldowns[key] = datetime.now(timezone.utc)

        logger.warning(f"ALERT [{severity.upper()}] {message}")

        # Persist to DB
        async with AsyncSessionLocal() as session:
            await session.execute(
                text("""
                    INSERT INTO alerts (
                        time, node_id, alert_type, severity,
                        metric_value, threshold_value, message
                    ) VALUES (
                        NOW(), :node_id, :alert_type, :severity,
                        :metric_value, :threshold_value, :message
                    )
                """),
                {
                    "node_id": node_id,
                    "alert_type": alert_type,
                    "severity": severity,
                    "metric_value": metric_value,
                    "threshold_value": threshold_value,
                    "message": message,
                },
            )
            await session.commit()

        # Send Slack notification
        if self.slack_webhook:
            await self._notify_slack(severity, message, node_id, alert_type)

    async def _notify_slack(
        self, severity: str, message: str, node_id: str, alert_type: str
    ):
        """Send alert to Slack via Incoming Webhook."""
        colors = {"critical": "#FF0000", "warning": "#FFA500", "info": "#36a64f"}
        emoji = {"critical": "🚨", "warning": "⚠️", "info": "ℹ️"}

        payload = {
            "attachments": [
                {
                    "color": colors.get(severity, "#999999"),
                    "title": f"{emoji.get(severity, '')} Hadoop Monitor Alert",
                    "text": message,
                    "fields": [
                        {"title": "Node", "value": node_id, "short": True},
                        {"title": "Type", "value": alert_type, "short": True},
                        {"title": "Severity", "value": severity.upper(), "short": True},
                    ],
                    "footer": "Hadoop Monitor",
                    "ts": int(datetime.now(timezone.utc).timestamp()),
                }
            ]
        }
        try:
            async with aiohttp.ClientSession() as http:
                await http.post(self.slack_webhook, json=payload, timeout=aiohttp.ClientTimeout(total=5))
        except Exception as e:
            logger.warning(f"Slack notification failed: {e}")

    def send_email_alert(self, subject: str, body: str):
        """Send SMTP email alert (synchronous, run in thread if needed)."""
        smtp_host = os.environ.get("SMTP_HOST")
        smtp_port = int(os.environ.get("SMTP_PORT", 587))
        smtp_user = os.environ.get("SMTP_USER")
        smtp_password = os.environ.get("SMTP_PASSWORD")
        to_addr = os.environ.get("ALERT_EMAIL_TO")

        if not all([smtp_host, smtp_user, smtp_password, to_addr]):
            return

        msg = MIMEText(body)
        msg["Subject"] = subject
        msg["From"] = smtp_user
        msg["To"] = to_addr

        try:
            with smtplib.SMTP(smtp_host, smtp_port) as server:
                server.starttls()
                server.login(smtp_user, smtp_password)
                server.send_message(msg)
        except Exception as e:
            logger.warning(f"Email alert failed: {e}")
