"""Concurrency scaling benchmarks — how performance changes with thread count."""

from __future__ import annotations

import os
import time
from concurrent.futures import ThreadPoolExecutor
from typing import Callable

from nfsbench.benchmarks.base import BaseBenchmark
from nfsbench.results import TestResult


class ConcurrencyBenchmark(BaseBenchmark):
    name = "Concurrency Scaling"
    description = "Throughput and IOPS scaling with 1/2/4/8 threads"
    category = "concurrency"
    estimated_seconds = 120

    def run(self, progress_callback: Callable[[str, float], None] | None = None) -> list[TestResult]:
        results: list[TestResult] = []
        thread_counts = [1, 2, 4, 8]

        if self.fio_available:
            results.extend(self._run_fio_tests(thread_counts, progress_callback))
        else:
            results.extend(self._run_python_tests(thread_counts, progress_callback))

        self.cleanup()
        return results

    def _run_fio_tests(self, thread_counts: list[int], cb: Callable[[str, float], None] | None) -> list[TestResult]:
        results: list[TestResult] = []

        for i, nj in enumerate(thread_counts):
            pct = i / len(thread_counts)
            self._report(cb, f"Random read x{nj} threads...", pct)

            data = self.run_fio({
                "name": f"conc_read_{nj}",
                "rw": "randread",
                "bs": "4k",
                "size": "128M",
                "numjobs": str(nj),
                "iodepth": "8",
                "runtime": "10",
                "time_based": True,
                "ioengine": "posixaio",
                "direct": "0",
                "group_reporting": True,
            })

            if data and data.get("jobs"):
                job = data["jobs"][0]
                total_iops = job["read"]["iops"]
                results.append(TestResult(
                    name=f"Random Read x{nj}",
                    category="concurrency",
                    value=round(total_iops, 1),
                    unit="IOPS",
                    details={"threads": nj, "lat_mean_ms": round(job["read"]["lat_ns"]["mean"] / 1e6, 3)},
                    duration_seconds=job.get("elapsed", 10),
                ))

        self._report(cb, "Done", 1.0)
        return results

    def _run_python_tests(self, thread_counts: list[int], cb: Callable[[str, float], None] | None) -> list[TestResult]:
        results: list[TestResult] = []

        # Prepare test files
        conc_dir = os.path.join(self.work_dir, "concurrency")
        os.makedirs(conc_dir, exist_ok=True)
        file_size = 32 * 1024 * 1024
        block = os.urandom(4096)

        for t in range(max(thread_counts)):
            path = os.path.join(conc_dir, f"conc_{t}.dat")
            if not os.path.exists(path):
                with open(path, "wb") as f:
                    for _ in range(file_size // 4096):
                        f.write(block)

        def _read_worker(file_idx: int, duration: float) -> int:
            import random
            path = os.path.join(conc_dir, f"conc_{file_idx}.dat")
            ops = 0
            positions = file_size // 4096
            start = time.perf_counter()
            with open(path, "rb") as f:
                while time.perf_counter() - start < duration:
                    f.seek(random.randint(0, positions - 1) * 4096)
                    f.read(4096)
                    ops += 1
            return ops

        for i, nj in enumerate(thread_counts):
            pct = i / len(thread_counts)
            self._report(cb, f"Random read x{nj} threads (Python)...", pct)

            duration = 8.0
            start = time.perf_counter()
            with ThreadPoolExecutor(max_workers=nj) as pool:
                futures = [pool.submit(_read_worker, t % max(thread_counts), duration) for t in range(nj)]
                total_ops = sum(f.result() for f in futures)
            elapsed = time.perf_counter() - start
            iops = total_ops / elapsed

            results.append(TestResult(
                name=f"Random Read x{nj}",
                category="concurrency",
                value=round(iops, 1),
                unit="IOPS",
                details={"threads": nj},
                duration_seconds=round(elapsed, 2),
                notes="Python fallback",
            ))

        self._report(cb, "Done", 1.0)
        return results
