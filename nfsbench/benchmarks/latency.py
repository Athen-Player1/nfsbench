"""Latency profiling benchmarks — measures per-operation latency distributions."""

from __future__ import annotations

import os
import statistics
import time
from typing import Callable

from nfsbench.benchmarks.base import BaseBenchmark
from nfsbench.results import TestResult


class LatencyBenchmark(BaseBenchmark):
    name = "Latency Profile"
    description = "Per-operation latency with p50/p95/p99 distributions"
    category = "latency"
    estimated_seconds = 45

    def run(self, progress_callback: Callable[[str, float], None] | None = None) -> list[TestResult]:
        results: list[TestResult] = []

        if self.fio_available:
            results.extend(self._run_fio_tests(progress_callback))
        else:
            results.extend(self._run_python_tests(progress_callback))

        self.cleanup()
        return results

    def _run_fio_tests(self, cb: Callable[[str, float], None] | None) -> list[TestResult]:
        results: list[TestResult] = []

        tests = [
            ("Read Latency", "randread", "4k"),
            ("Write Latency", "randwrite", "4k"),
        ]

        for i, (name, rw, bs) in enumerate(tests):
            pct = i / len(tests)
            self._report(cb, f"{name}...", pct)

            data = self.run_fio({
                "name": name.lower().replace(" ", "_"),
                "rw": rw,
                "bs": bs,
                "size": "128M",
                "numjobs": "1",
                "iodepth": "1",
                "runtime": "10",
                "time_based": True,
                "ioengine": "posixaio",
                "direct": "0",
            })

            if data and data.get("jobs"):
                job = data["jobs"][0]
                io_type = "read" if "read" in rw else "write"
                lat = job[io_type]["lat_ns"]
                mean_ms = lat["mean"] / 1_000_000
                p50 = lat.get("percentile", {}).get("50.000000", 0) / 1_000_000
                p95 = lat.get("percentile", {}).get("95.000000", 0) / 1_000_000
                p99 = lat.get("percentile", {}).get("99.000000", 0) / 1_000_000

                results.append(TestResult(
                    name=f"{name} (avg)",
                    category="latency",
                    value=round(mean_ms, 3),
                    unit="ms",
                    details={
                        "p50_ms": round(p50, 3),
                        "p95_ms": round(p95, 3),
                        "p99_ms": round(p99, 3),
                        "min_ms": round(lat.get("min", 0) / 1_000_000, 3),
                        "max_ms": round(lat.get("max", 0) / 1_000_000, 3),
                    },
                    duration_seconds=job.get("elapsed", 10),
                ))

        self._report(cb, "Done", 1.0)
        return results

    def _run_python_tests(self, cb: Callable[[str, float], None] | None) -> list[TestResult]:
        """Fallback: measure individual operation latencies with Python."""
        results: list[TestResult] = []
        test_file = os.path.join(self.work_dir, "latency_test.dat")
        block = os.urandom(4096)

        # Write latency
        self._report(cb, "Write latency (Python)...", 0.0)
        latencies_us: list[float] = []
        with open(test_file, "wb") as f:
            for _ in range(1000):
                start = time.perf_counter()
                f.write(block)
                f.flush()
                os.fsync(f.fileno())
                elapsed_us = (time.perf_counter() - start) * 1_000_000
                latencies_us.append(elapsed_us)

        write_stats = self._compute_stats(latencies_us)
        results.append(TestResult(
            name="Write Latency (avg)",
            category="latency",
            value=round(write_stats["mean"] / 1000, 3),  # us -> ms
            unit="ms",
            details={
                "p50_ms": round(write_stats["p50"] / 1000, 3),
                "p95_ms": round(write_stats["p95"] / 1000, 3),
                "p99_ms": round(write_stats["p99"] / 1000, 3),
            },
            notes="Python fallback — includes fsync",
        ))

        # Read latency
        self._report(cb, "Read latency (Python)...", 0.5)
        latencies_us = []
        with open(test_file, "rb") as f:
            size = os.path.getsize(test_file)
            import random
            positions = [random.randint(0, max(0, size - 4096)) for _ in range(1000)]
            for pos in positions:
                f.seek(pos)
                start = time.perf_counter()
                f.read(4096)
                elapsed_us = (time.perf_counter() - start) * 1_000_000
                latencies_us.append(elapsed_us)

        read_stats = self._compute_stats(latencies_us)
        results.append(TestResult(
            name="Read Latency (avg)",
            category="latency",
            value=round(read_stats["mean"] / 1000, 3),
            unit="ms",
            details={
                "p50_ms": round(read_stats["p50"] / 1000, 3),
                "p95_ms": round(read_stats["p95"] / 1000, 3),
                "p99_ms": round(read_stats["p99"] / 1000, 3),
            },
            notes="Python fallback",
        ))

        self._report(cb, "Done", 1.0)
        return results

    @staticmethod
    def _compute_stats(values: list[float]) -> dict[str, float]:
        if not values:
            return {"mean": 0, "p50": 0, "p95": 0, "p99": 0}
        sorted_vals = sorted(values)
        n = len(sorted_vals)
        return {
            "mean": statistics.mean(sorted_vals),
            "p50": sorted_vals[int(n * 0.50)],
            "p95": sorted_vals[int(n * 0.95)],
            "p99": sorted_vals[int(n * 0.99)],
        }
