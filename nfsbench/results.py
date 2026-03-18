"""Results storage, comparison, and export."""

from __future__ import annotations

import json
import csv
import io
from dataclasses import dataclass, field, asdict
from datetime import datetime
from pathlib import Path
from typing import Any


RESULTS_DIR = Path.home() / ".nfsbench" / "results"


@dataclass
class TestResult:
    """Result from a single benchmark test."""

    name: str
    category: str
    value: float
    unit: str
    details: dict[str, Any] = field(default_factory=dict)
    duration_seconds: float = 0.0
    rating: int = 0  # 0-5 scale
    notes: str = ""


@dataclass
class BenchmarkRun:
    """A complete benchmark run with all results."""

    timestamp: str = ""
    mount_point: str = ""
    mount_info: dict[str, Any] = field(default_factory=dict)
    system_info: dict[str, Any] = field(default_factory=dict)
    tests: list[TestResult] = field(default_factory=list)
    run_mode: str = "quick"  # quick, full, custom
    total_duration: float = 0.0

    def __post_init__(self):
        if not self.timestamp:
            self.timestamp = datetime.now().isoformat()

    def add_result(self, result: TestResult) -> None:
        self.tests.append(result)

    def get_by_category(self, category: str) -> list[TestResult]:
        return [t for t in self.tests if t.category == category]

    def to_dict(self) -> dict[str, Any]:
        return {
            "timestamp": self.timestamp,
            "mount_point": self.mount_point,
            "mount_info": self.mount_info,
            "system_info": self.system_info,
            "run_mode": self.run_mode,
            "total_duration": self.total_duration,
            "tests": [asdict(t) for t in self.tests],
        }

    def to_json(self, indent: int = 2) -> str:
        return json.dumps(self.to_dict(), indent=indent)

    def to_csv(self) -> str:
        output = io.StringIO()
        writer = csv.writer(output)
        writer.writerow([
            "Category", "Test", "Value", "Unit", "Rating", "Duration(s)", "Notes",
        ])
        for t in self.tests:
            writer.writerow([
                t.category, t.name, f"{t.value:.2f}", t.unit,
                t.rating, f"{t.duration_seconds:.2f}", t.notes,
            ])
        return output.getvalue()

    def save(self) -> Path:
        """Save results to ~/.nfsbench/results/."""
        RESULTS_DIR.mkdir(parents=True, exist_ok=True)
        ts = datetime.fromisoformat(self.timestamp).strftime("%Y%m%d_%H%M%S")
        filename = f"nfsbench_{ts}.json"
        path = RESULTS_DIR / filename
        path.write_text(self.to_json())
        return path


def load_result(path: Path) -> BenchmarkRun:
    """Load a benchmark run from a JSON file."""
    data = json.loads(path.read_text())
    run = BenchmarkRun(
        timestamp=data["timestamp"],
        mount_point=data["mount_point"],
        mount_info=data.get("mount_info", {}),
        system_info=data.get("system_info", {}),
        run_mode=data.get("run_mode", "unknown"),
        total_duration=data.get("total_duration", 0.0),
    )
    for t in data.get("tests", []):
        run.tests.append(TestResult(**t))
    return run


def list_saved_results() -> list[Path]:
    """List all saved result files, newest first."""
    if not RESULTS_DIR.exists():
        return []
    files = sorted(RESULTS_DIR.glob("nfsbench_*.json"), reverse=True)
    return files


def compare_runs(a: BenchmarkRun, b: BenchmarkRun) -> list[dict[str, Any]]:
    """Compare two benchmark runs and return differences."""
    diffs: list[dict[str, Any]] = []

    b_tests = {t.name: t for t in b.tests}

    for t_a in a.tests:
        t_b = b_tests.get(t_a.name)
        if not t_b:
            continue

        if t_a.value == 0:
            pct_change = 0.0
        else:
            pct_change = ((t_b.value - t_a.value) / t_a.value) * 100

        # For latency, lower is better; for throughput/IOPS, higher is better
        lower_is_better = t_a.unit in ("ms", "us", "ns")
        if lower_is_better:
            improved = pct_change < 0
        else:
            improved = pct_change > 0

        diffs.append({
            "name": t_a.name,
            "category": t_a.category,
            "unit": t_a.unit,
            "baseline": t_a.value,
            "current": t_b.value,
            "pct_change": pct_change,
            "improved": improved,
        })

    return diffs
