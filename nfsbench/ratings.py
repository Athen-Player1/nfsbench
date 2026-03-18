"""Performance rating engine — contextual ratings for benchmark results."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any


@dataclass
class RatingThresholds:
    """Thresholds for rating a metric on a 1-5 scale.

    Values are ordered from worst (1-star) to best (5-star).
    For 'higher_is_better' metrics: value >= threshold[i] earns stars.
    For 'lower_is_better' metrics: value <= threshold[i] earns stars.
    """

    thresholds: list[float]  # 5 values for 1-5 stars
    higher_is_better: bool = True


# Default rating thresholds — tuned for 1GbE NFS.
# These represent reasonable expectations; the tool reports the rating
# alongside the raw number so users can judge for themselves.
RATING_PROFILES: dict[str, dict[str, RatingThresholds]] = {
    "1gbe": {
        "seq_read_mbps": RatingThresholds([20, 50, 80, 100, 112], higher_is_better=True),
        "seq_write_mbps": RatingThresholds([10, 30, 60, 80, 100], higher_is_better=True),
        "rand_read_iops": RatingThresholds([500, 2000, 5000, 10000, 20000], higher_is_better=True),
        "rand_write_iops": RatingThresholds([200, 1000, 3000, 7000, 15000], higher_is_better=True),
        "metadata_create_ops": RatingThresholds([100, 500, 1500, 3000, 5000], higher_is_better=True),
        "metadata_stat_ops": RatingThresholds([500, 2000, 5000, 10000, 20000], higher_is_better=True),
        "metadata_delete_ops": RatingThresholds([100, 500, 1500, 3000, 5000], higher_is_better=True),
        "metadata_readdir_ops": RatingThresholds([50, 200, 500, 1000, 2000], higher_is_better=True),
        "latency_avg_ms": RatingThresholds([50, 20, 10, 5, 2], higher_is_better=False),
        "latency_p99_ms": RatingThresholds([200, 100, 50, 20, 10], higher_is_better=False),
    },
    "10gbe": {
        "seq_read_mbps": RatingThresholds([100, 300, 600, 900, 1100], higher_is_better=True),
        "seq_write_mbps": RatingThresholds([50, 200, 400, 700, 1000], higher_is_better=True),
        "rand_read_iops": RatingThresholds([2000, 8000, 20000, 50000, 100000], higher_is_better=True),
        "rand_write_iops": RatingThresholds([1000, 5000, 15000, 30000, 70000], higher_is_better=True),
        "metadata_create_ops": RatingThresholds([200, 1000, 3000, 6000, 10000], higher_is_better=True),
        "metadata_stat_ops": RatingThresholds([1000, 5000, 10000, 25000, 50000], higher_is_better=True),
        "metadata_delete_ops": RatingThresholds([200, 1000, 3000, 6000, 10000], higher_is_better=True),
        "metadata_readdir_ops": RatingThresholds([100, 500, 1000, 2500, 5000], higher_is_better=True),
        "latency_avg_ms": RatingThresholds([20, 10, 5, 2, 1], higher_is_better=False),
        "latency_p99_ms": RatingThresholds([100, 50, 20, 10, 5], higher_is_better=False),
    },
}


def rate_value(value: float, thresholds: RatingThresholds) -> int:
    """Rate a value on a 1-5 scale based on thresholds. Returns 0 if below all."""
    if thresholds.higher_is_better:
        rating = 0
        for i, t in enumerate(thresholds.thresholds):
            if value >= t:
                rating = i + 1
            else:
                break
        return rating
    else:
        rating = 0
        for i, t in enumerate(thresholds.thresholds):
            if value <= t:
                rating = i + 1
            else:
                break
        return rating


def get_rating(metric_key: str, value: float, profile: str = "1gbe") -> int:
    """Get a rating for a specific metric value."""
    profiles = RATING_PROFILES.get(profile, RATING_PROFILES["1gbe"])
    thresholds = profiles.get(metric_key)
    if not thresholds:
        return 0
    return rate_value(value, thresholds)


def rating_to_dots(rating: int, max_rating: int = 5) -> str:
    """Convert a numeric rating to a visual dot display."""
    filled = "\u25cf"  # ●
    empty = "\u25cb"   # ○
    return filled * rating + empty * (max_rating - rating)


def rating_to_color(rating: int) -> str:
    """Return a Rich color name for a rating level."""
    colors = {
        0: "dim",
        1: "red",
        2: "dark_orange",
        3: "yellow",
        4: "green",
        5: "bright_green",
    }
    return colors.get(rating, "dim")


def generate_notes(metric_key: str, value: float, mount_info: dict[str, Any] | None = None) -> str:
    """Generate contextual notes for a result."""
    notes: list[str] = []

    if metric_key == "seq_write_mbps" and mount_info:
        if mount_info.get("sync"):
            notes.append("sync mount penalty")

    if metric_key in ("seq_read_mbps", "seq_write_mbps"):
        if value > 110:
            notes.append("Near 1GbE wire speed")
        elif value > 1000:
            notes.append("Near 10GbE wire speed")

    if metric_key.startswith("metadata_") and value < 500:
        notes.append("Below typical for local storage")

    if metric_key == "latency_p99_ms" and value > 50:
        notes.append("High tail latency")

    return "; ".join(notes) if notes else ""
