"""
utils/metrics_math.py
======================
Pure-Python utility functions with zero external dependencies.
These can be unit-tested without Kafka, SQLAlchemy, or FastAPI running.
"""

import statistics
from typing import List, Dict
from datetime import datetime, timezone


def coefficient_of_variation(values: List[float]) -> float:
    """
    Compute the Coefficient of Variation (std / mean).
    Returns 0.0 for empty or single-element lists.
    A higher CV means more spread / imbalance.
    """
    if len(values) < 2:
        return 0.0
    mean = statistics.mean(values)
    if mean == 0:
        return 0.0
    return statistics.stdev(values) / mean


def compute_cluster_balance(cpu_values: List[float]) -> Dict:
    """
    Evaluate cluster load balance using CPU CV.
    Returns a dict with cv, status, and recommendation.
    """
    if not cpu_values or len(cpu_values) < 2:
        return {
            "cv": 0.0,
            "status": "unknown",
            "recommendation": "Need more nodes for balance analysis",
        }
    cv = round(coefficient_of_variation(cpu_values), 3)

    if cv < 0.15:
        status = "balanced"
        recommendation = "Excellent load distribution. No action needed."
    elif cv < 0.30:
        status = "slightly_imbalanced"
        recommendation = "Minor imbalance detected. Monitor for trends."
    else:
        status = "imbalanced"
        recommendation = (
            "Significant load imbalance. Consider task migration or adding nodes."
        )

    return {"cv": cv, "status": status, "recommendation": recommendation}


def is_alert_in_cooldown(
    cooldowns: Dict[str, datetime],
    node_id: str,
    alert_type: str,
    cooldown_seconds: int = 300,
) -> bool:
    """
    Check whether an alert for (node_id, alert_type) is still in its cooldown window.
    Pure function — takes the cooldowns dict as input rather than reading from self.
    """
    key = f"{node_id}:{alert_type}"
    last_fired = cooldowns.get(key)
    if last_fired is None:
        return False
    elapsed = (datetime.now(timezone.utc) - last_fired).total_seconds()
    return elapsed < cooldown_seconds


def format_bytes(n: float) -> str:
    """Human-readable byte size."""
    for unit in ("B", "KB", "MB", "GB", "TB"):
        if abs(n) < 1024.0:
            return f"{n:.1f} {unit}"
        n /= 1024.0
    return f"{n:.1f} PB"


def format_duration_sec(seconds: float) -> str:
    """Human-readable duration from seconds."""
    if seconds < 60:
        return f"{seconds:.0f}s"
    elif seconds < 3600:
        return f"{seconds / 60:.1f}m"
    else:
        return f"{seconds / 3600:.1f}h"
