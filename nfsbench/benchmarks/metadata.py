"""Metadata operation benchmarks (create, stat, delete, readdir, rename)."""

from __future__ import annotations

import os
import time
from pathlib import Path
from typing import Callable

from nfsbench.benchmarks.base import BaseBenchmark
from nfsbench.results import TestResult


class MetadataBenchmark(BaseBenchmark):
    name = "Metadata Operations"
    description = "File create/stat/delete rates, readdir performance"
    category = "metadata"
    estimated_seconds = 60

    def __init__(self, target_dir: str, file_size_mb: int = 1024):
        super().__init__(target_dir, file_size_mb)
        self.num_files = 5000
        self.dir_sizes = [100, 1000, 10000]

    def run(self, progress_callback: Callable[[str, float], None] | None = None) -> list[TestResult]:
        results: list[TestResult] = []
        meta_dir = os.path.join(self.work_dir, "metadata")
        os.makedirs(meta_dir, exist_ok=True)

        # File Creation
        self._report(progress_callback, "File creation...", 0.0)
        results.append(self._test_create(meta_dir))

        # File Stat
        self._report(progress_callback, "File stat...", 0.2)
        results.append(self._test_stat(meta_dir))

        # Readdir
        self._report(progress_callback, "Directory listing...", 0.4)
        results.append(self._test_readdir(meta_dir))

        # Rename
        self._report(progress_callback, "File rename...", 0.6)
        results.append(self._test_rename(meta_dir))

        # File Deletion
        self._report(progress_callback, "File deletion...", 0.8)
        results.append(self._test_delete(meta_dir))

        self._report(progress_callback, "Done", 1.0)
        self.cleanup()
        return results

    def _test_create(self, base_dir: str) -> TestResult:
        create_dir = os.path.join(base_dir, "create_test")
        os.makedirs(create_dir, exist_ok=True)

        start = time.perf_counter()
        for i in range(self.num_files):
            path = os.path.join(create_dir, f"file_{i:06d}.tmp")
            with open(path, "wb") as f:
                f.write(b"\0")
        elapsed = time.perf_counter() - start
        ops_per_sec = self.num_files / elapsed

        return TestResult(
            name="File Create",
            category="metadata",
            value=round(ops_per_sec, 1),
            unit="ops/s",
            details={"num_files": self.num_files, "elapsed": round(elapsed, 3)},
            duration_seconds=round(elapsed, 2),
        )

    def _test_stat(self, base_dir: str) -> TestResult:
        create_dir = os.path.join(base_dir, "create_test")
        files = [os.path.join(create_dir, f) for f in os.listdir(create_dir)]

        start = time.perf_counter()
        for f in files:
            os.stat(f)
        elapsed = time.perf_counter() - start
        ops_per_sec = len(files) / elapsed

        return TestResult(
            name="File Stat",
            category="metadata",
            value=round(ops_per_sec, 1),
            unit="ops/s",
            details={"num_files": len(files), "elapsed": round(elapsed, 3)},
            duration_seconds=round(elapsed, 2),
        )

    def _test_readdir(self, base_dir: str) -> TestResult:
        create_dir = os.path.join(base_dir, "create_test")

        # Time how long it takes to list the directory
        iterations = 10
        start = time.perf_counter()
        for _ in range(iterations):
            entries = os.listdir(create_dir)
        elapsed = time.perf_counter() - start

        avg_time_ms = (elapsed / iterations) * 1000
        entries_per_sec = (len(entries) * iterations) / elapsed

        return TestResult(
            name="Readdir",
            category="metadata",
            value=round(entries_per_sec, 1),
            unit="entries/s",
            details={
                "dir_entries": len(entries),
                "iterations": iterations,
                "avg_time_ms": round(avg_time_ms, 2),
            },
            duration_seconds=round(elapsed, 2),
        )

    def _test_rename(self, base_dir: str) -> TestResult:
        rename_dir = os.path.join(base_dir, "rename_test")
        os.makedirs(rename_dir, exist_ok=True)

        num_renames = 2000
        # Create files to rename
        for i in range(num_renames):
            path = os.path.join(rename_dir, f"orig_{i:06d}.tmp")
            with open(path, "wb") as f:
                f.write(b"\0")

        start = time.perf_counter()
        for i in range(num_renames):
            src = os.path.join(rename_dir, f"orig_{i:06d}.tmp")
            dst = os.path.join(rename_dir, f"renamed_{i:06d}.tmp")
            os.rename(src, dst)
        elapsed = time.perf_counter() - start
        ops_per_sec = num_renames / elapsed

        return TestResult(
            name="File Rename",
            category="metadata",
            value=round(ops_per_sec, 1),
            unit="ops/s",
            details={"num_renames": num_renames, "elapsed": round(elapsed, 3)},
            duration_seconds=round(elapsed, 2),
        )

    def _test_delete(self, base_dir: str) -> TestResult:
        # Delete files from create_test and rename_test
        targets = []
        for subdir in ("create_test", "rename_test"):
            d = os.path.join(base_dir, subdir)
            if os.path.exists(d):
                targets.extend(os.path.join(d, f) for f in os.listdir(d))

        start = time.perf_counter()
        for f in targets:
            try:
                os.unlink(f)
            except FileNotFoundError:
                pass
        elapsed = time.perf_counter() - start
        ops_per_sec = len(targets) / elapsed if elapsed > 0 else 0

        return TestResult(
            name="File Delete",
            category="metadata",
            value=round(ops_per_sec, 1),
            unit="ops/s",
            details={"num_files": len(targets), "elapsed": round(elapsed, 3)},
            duration_seconds=round(elapsed, 2),
        )
