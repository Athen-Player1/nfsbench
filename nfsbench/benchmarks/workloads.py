"""Realistic workload benchmarks — simulates real application I/O patterns."""

from __future__ import annotations

import os
import random
import time
from typing import Callable

from nfsbench.benchmarks.base import BaseBenchmark
from nfsbench.results import TestResult


class WorkloadBenchmark(BaseBenchmark):
    name = "Realistic Workloads"
    description = "Simulated build, log writer, and app server I/O patterns"
    category = "workloads"
    estimated_seconds = 90

    def run(self, progress_callback: Callable[[str, float], None] | None = None) -> list[TestResult]:
        results: list[TestResult] = []

        self._report(progress_callback, "Build simulation...", 0.0)
        results.append(self._build_simulation())

        self._report(progress_callback, "Log writer simulation...", 0.33)
        results.append(self._log_writer_simulation())

        self._report(progress_callback, "App server simulation...", 0.66)
        results.append(self._app_server_simulation())

        self._report(progress_callback, "Done", 1.0)
        self.cleanup()
        return results

    def _build_simulation(self) -> TestResult:
        """Simulate a software build: many small file reads, moderate writes, heavy metadata."""
        build_dir = os.path.join(self.work_dir, "build_sim")
        os.makedirs(build_dir, exist_ok=True)

        num_source_files = 500
        num_output_files = 200
        source_sizes = [random.randint(512, 32768) for _ in range(num_source_files)]
        output_sizes = [random.randint(1024, 65536) for _ in range(num_output_files)]

        start = time.perf_counter()

        # Phase 1: Create "source" files
        for i, size in enumerate(source_sizes):
            path = os.path.join(build_dir, f"src_{i:04d}.c")
            with open(path, "wb") as f:
                f.write(os.urandom(size))

        # Phase 2: Read all source files (simulating compiler reads)
        for i in range(num_source_files):
            path = os.path.join(build_dir, f"src_{i:04d}.c")
            with open(path, "rb") as f:
                f.read()
            os.stat(path)

        # Phase 3: Write output files
        for i, size in enumerate(output_sizes):
            path = os.path.join(build_dir, f"out_{i:04d}.o")
            with open(path, "wb") as f:
                f.write(os.urandom(size))

        # Phase 4: Stat all outputs
        for i in range(num_output_files):
            path = os.path.join(build_dir, f"out_{i:04d}.o")
            os.stat(path)

        elapsed = time.perf_counter() - start
        total_ops = num_source_files * 3 + num_output_files * 2  # create+read+stat + create+stat
        ops_per_sec = total_ops / elapsed

        return TestResult(
            name="Build Simulation",
            category="workloads",
            value=round(ops_per_sec, 1),
            unit="ops/s",
            details={
                "source_files": num_source_files,
                "output_files": num_output_files,
                "elapsed": round(elapsed, 3),
                "total_ops": total_ops,
            },
            duration_seconds=round(elapsed, 2),
            notes="Mixed metadata + small I/O",
        )

    def _log_writer_simulation(self) -> TestResult:
        """Simulate log writing: sequential appends to multiple files."""
        log_dir = os.path.join(self.work_dir, "log_sim")
        os.makedirs(log_dir, exist_ok=True)

        num_log_files = 4
        line_size = 256
        duration = 10.0
        line_data = os.urandom(line_size)

        files = []
        for i in range(num_log_files):
            path = os.path.join(log_dir, f"app_{i}.log")
            files.append(open(path, "wb"))

        lines_written = 0
        start = time.perf_counter()
        while time.perf_counter() - start < duration:
            f = files[lines_written % num_log_files]
            f.write(line_data)
            f.write(b"\n")
            lines_written += 1
            # Periodic flush every 100 lines
            if lines_written % 100 == 0:
                f.flush()

        for f in files:
            f.flush()
            os.fsync(f.fileno())
            f.close()

        elapsed = time.perf_counter() - start
        throughput_mbps = (lines_written * (line_size + 1)) / (1024 * 1024) / elapsed
        lines_per_sec = lines_written / elapsed

        return TestResult(
            name="Log Writer",
            category="workloads",
            value=round(lines_per_sec, 1),
            unit="lines/s",
            details={
                "log_files": num_log_files,
                "total_lines": lines_written,
                "throughput_mbps": round(throughput_mbps, 2),
            },
            duration_seconds=round(elapsed, 2),
            notes="Sequential append, periodic flush",
        )

    def _app_server_simulation(self) -> TestResult:
        """Simulate app server: mostly small random reads with occasional writes."""
        app_dir = os.path.join(self.work_dir, "app_sim")
        os.makedirs(app_dir, exist_ok=True)

        # Create "data" files
        num_files = 100
        file_size = 16384
        for i in range(num_files):
            path = os.path.join(app_dir, f"data_{i:04d}.dat")
            with open(path, "wb") as f:
                f.write(os.urandom(file_size))

        duration = 10.0
        ops = 0
        reads = 0
        writes = 0
        start = time.perf_counter()

        while time.perf_counter() - start < duration:
            file_idx = random.randint(0, num_files - 1)
            path = os.path.join(app_dir, f"data_{file_idx:04d}.dat")

            if random.random() < 0.9:
                # 90% reads
                with open(path, "rb") as f:
                    offset = random.randint(0, file_size - 4096)
                    f.seek(offset)
                    f.read(4096)
                reads += 1
            else:
                # 10% writes
                with open(path, "r+b") as f:
                    offset = random.randint(0, file_size - 4096)
                    f.seek(offset)
                    f.write(os.urandom(4096))
                writes += 1
            ops += 1

        elapsed = time.perf_counter() - start
        ops_per_sec = ops / elapsed

        return TestResult(
            name="App Server",
            category="workloads",
            value=round(ops_per_sec, 1),
            unit="ops/s",
            details={
                "reads": reads,
                "writes": writes,
                "read_pct": round(reads / ops * 100, 1) if ops else 0,
            },
            duration_seconds=round(elapsed, 2),
            notes="90/10 read/write mix, 4K random",
        )
