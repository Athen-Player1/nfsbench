"""Sequential throughput benchmarks (read/write/re-read)."""

from __future__ import annotations

import os
import time
from typing import Callable

from nfsbench.benchmarks.base import BaseBenchmark
from nfsbench.results import TestResult


class SequentialBenchmark(BaseBenchmark):
    name = "Sequential Throughput"
    description = "Large-file sequential read and write throughput"
    category = "throughput"
    estimated_seconds = 60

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
        size = f"{self.file_size_mb}M"

        # Sequential Read
        self._report(cb, "Sequential read...", 0.0)
        data = self.run_fio({
            "name": "seq_read",
            "rw": "read",
            "bs": "1M",
            "size": size,
            "numjobs": "1",
            "runtime": "15",
            "time_based": True,
            "ioengine": "posixaio",
            "direct": "0",
        })
        if data and data.get("jobs"):
            job = data["jobs"][0]
            bw_mbps = job["read"]["bw"] / 1024  # KiB/s -> MiB/s
            results.append(TestResult(
                name="Sequential Read",
                category="throughput",
                value=round(bw_mbps, 1),
                unit="MB/s",
                details={"iops": job["read"]["iops"], "lat_ns_mean": job["read"]["lat_ns"]["mean"]},
                duration_seconds=job.get("elapsed", 15),
            ))

        # Sequential Write
        self._report(cb, "Sequential write...", 0.33)
        data = self.run_fio({
            "name": "seq_write",
            "rw": "write",
            "bs": "1M",
            "size": size,
            "numjobs": "1",
            "runtime": "15",
            "time_based": True,
            "ioengine": "posixaio",
            "direct": "0",
        })
        if data and data.get("jobs"):
            job = data["jobs"][0]
            bw_mbps = job["write"]["bw"] / 1024
            results.append(TestResult(
                name="Sequential Write",
                category="throughput",
                value=round(bw_mbps, 1),
                unit="MB/s",
                details={"iops": job["write"]["iops"], "lat_ns_mean": job["write"]["lat_ns"]["mean"]},
                duration_seconds=job.get("elapsed", 15),
            ))

        # Re-read (tests client cache)
        self._report(cb, "Sequential re-read...", 0.66)
        data = self.run_fio({
            "name": "seq_reread",
            "rw": "read",
            "bs": "1M",
            "size": size,
            "numjobs": "1",
            "runtime": "10",
            "time_based": True,
            "ioengine": "posixaio",
            "direct": "0",
        })
        if data and data.get("jobs"):
            job = data["jobs"][0]
            bw_mbps = job["read"]["bw"] / 1024
            results.append(TestResult(
                name="Sequential Re-read",
                category="throughput",
                value=round(bw_mbps, 1),
                unit="MB/s",
                details={"iops": job["read"]["iops"]},
                duration_seconds=job.get("elapsed", 10),
                notes="Tests client-side cache effectiveness",
            ))

        self._report(cb, "Done", 1.0)
        return results

    def _run_python_tests(self, cb: Callable[[str, float], None] | None) -> list[TestResult]:
        """Fallback pure-Python sequential throughput tests."""
        results: list[TestResult] = []
        block_size = 1024 * 1024  # 1MB blocks
        total_bytes = self.file_size_mb * 1024 * 1024
        test_file = os.path.join(self.work_dir, "seq_test.dat")

        # Write test
        self._report(cb, "Sequential write (Python)...", 0.0)
        data = os.urandom(block_size)
        start = time.perf_counter()
        with open(test_file, "wb") as f:
            written = 0
            while written < total_bytes:
                f.write(data)
                written += block_size
            f.flush()
            os.fsync(f.fileno())
        elapsed = time.perf_counter() - start
        mbps = (total_bytes / (1024 * 1024)) / elapsed
        results.append(TestResult(
            name="Sequential Write",
            category="throughput",
            value=round(mbps, 1),
            unit="MB/s",
            duration_seconds=round(elapsed, 2),
            notes="Python fallback (fio not available)",
        ))

        # Read test
        self._report(cb, "Sequential read (Python)...", 0.4)
        start = time.perf_counter()
        with open(test_file, "rb") as f:
            while f.read(block_size):
                pass
        elapsed = time.perf_counter() - start
        mbps = (total_bytes / (1024 * 1024)) / elapsed
        results.append(TestResult(
            name="Sequential Read",
            category="throughput",
            value=round(mbps, 1),
            unit="MB/s",
            duration_seconds=round(elapsed, 2),
            notes="Python fallback (fio not available)",
        ))

        # Re-read test (should be cached)
        self._report(cb, "Sequential re-read (Python)...", 0.75)
        start = time.perf_counter()
        with open(test_file, "rb") as f:
            while f.read(block_size):
                pass
        elapsed = time.perf_counter() - start
        mbps = (total_bytes / (1024 * 1024)) / elapsed
        results.append(TestResult(
            name="Sequential Re-read",
            category="throughput",
            value=round(mbps, 1),
            unit="MB/s",
            duration_seconds=round(elapsed, 2),
            notes="Python fallback — tests client cache",
        ))

        self._report(cb, "Done", 1.0)
        return results
