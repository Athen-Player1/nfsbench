"""Random I/O (IOPS) benchmarks."""

from __future__ import annotations

import os
import random
import time
from typing import Callable

from nfsbench.benchmarks.base import BaseBenchmark
from nfsbench.results import TestResult


class RandomIOBenchmark(BaseBenchmark):
    name = "Random IOPS"
    description = "4K/8K random read and write IOPS"
    category = "iops"
    estimated_seconds = 90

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
            ("Random 4K Read", "randread", "4k", "rand_read_iops"),
            ("Random 4K Write", "randwrite", "4k", "rand_write_iops"),
            ("Random 8K Mixed 70/30", "randrw", "8k", "rand_mixed_iops"),
        ]

        for i, (name, rw, bs, _metric_key) in enumerate(tests):
            pct = i / len(tests)
            self._report(cb, f"{name}...", pct)

            extra = {}
            if rw == "randrw":
                extra["rwmixread"] = "70"

            data = self.run_fio({
                "name": name.lower().replace(" ", "_"),
                "rw": rw,
                "bs": bs,
                "size": "256M",
                "numjobs": "1",
                "iodepth": "8",
                "runtime": "15",
                "time_based": True,
                "ioengine": "posixaio",
                "direct": "0",
                **extra,
            })

            if data and data.get("jobs"):
                job = data["jobs"][0]
                if rw == "randrw":
                    total_iops = job["read"]["iops"] + job["write"]["iops"]
                    details = {
                        "read_iops": job["read"]["iops"],
                        "write_iops": job["write"]["iops"],
                    }
                elif "read" in rw:
                    total_iops = job["read"]["iops"]
                    details = {"lat_ns_mean": job["read"]["lat_ns"]["mean"]}
                else:
                    total_iops = job["write"]["iops"]
                    details = {"lat_ns_mean": job["write"]["lat_ns"]["mean"]}

                results.append(TestResult(
                    name=name,
                    category="iops",
                    value=round(total_iops, 1),
                    unit="IOPS",
                    details=details,
                    duration_seconds=job.get("elapsed", 15),
                ))

        self._report(cb, "Done", 1.0)
        return results

    def _run_python_tests(self, cb: Callable[[str, float], None] | None) -> list[TestResult]:
        """Fallback pure-Python random I/O tests."""
        results: list[TestResult] = []
        test_file = os.path.join(self.work_dir, "rand_test.dat")
        file_size = 64 * 1024 * 1024  # 64MB for Python tests
        block_size = 4096
        num_positions = file_size // block_size
        test_duration = 10  # seconds

        # Create test file
        self._report(cb, "Preparing test file...", 0.0)
        data = os.urandom(block_size)
        with open(test_file, "wb") as f:
            for _ in range(num_positions):
                f.write(data)

        # Random Read
        self._report(cb, "Random 4K read (Python)...", 0.15)
        positions = [random.randint(0, num_positions - 1) * block_size for _ in range(200000)]
        ops = 0
        start = time.perf_counter()
        with open(test_file, "rb") as f:
            for pos in positions:
                if time.perf_counter() - start >= test_duration:
                    break
                f.seek(pos)
                f.read(block_size)
                ops += 1
        elapsed = time.perf_counter() - start
        iops = ops / elapsed
        results.append(TestResult(
            name="Random 4K Read",
            category="iops",
            value=round(iops, 1),
            unit="IOPS",
            duration_seconds=round(elapsed, 2),
            notes="Python fallback (fio not available)",
        ))

        # Random Write
        self._report(cb, "Random 4K write (Python)...", 0.55)
        ops = 0
        start = time.perf_counter()
        with open(test_file, "r+b") as f:
            for pos in positions:
                if time.perf_counter() - start >= test_duration:
                    break
                f.seek(pos)
                f.write(data)
                ops += 1
            f.flush()
            os.fsync(f.fileno())
        elapsed = time.perf_counter() - start
        iops = ops / elapsed
        results.append(TestResult(
            name="Random 4K Write",
            category="iops",
            value=round(iops, 1),
            unit="IOPS",
            duration_seconds=round(elapsed, 2),
            notes="Python fallback (fio not available)",
        ))

        self._report(cb, "Done", 1.0)
        return results
