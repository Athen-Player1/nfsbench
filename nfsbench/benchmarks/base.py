"""Base class for all benchmark tests."""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import tempfile
from abc import ABC, abstractmethod
from pathlib import Path
from typing import Any, Callable

from nfsbench.results import TestResult


class BaseBenchmark(ABC):
    """Base class for benchmark implementations."""

    name: str = "base"
    description: str = ""
    category: str = ""
    estimated_seconds: int = 30

    def __init__(self, target_dir: str, file_size_mb: int = 1024):
        self.target_dir = target_dir
        self.file_size_mb = file_size_mb
        self._work_dir: str | None = None
        self.fio_available = shutil.which("fio") is not None

    @property
    def work_dir(self) -> str:
        if self._work_dir is None:
            self._work_dir = os.path.join(self.target_dir, ".nfsbench_tmp")
            os.makedirs(self._work_dir, exist_ok=True)
        return self._work_dir

    def cleanup(self) -> None:
        """Remove temporary benchmark files."""
        if self._work_dir and os.path.exists(self._work_dir):
            shutil.rmtree(self._work_dir, ignore_errors=True)

    @abstractmethod
    def run(self, progress_callback: Callable[[str, float], None] | None = None) -> list[TestResult]:
        """Run the benchmark and return results.

        Args:
            progress_callback: Optional callback(status_message, pct_complete 0.0-1.0)

        Returns:
            List of TestResult objects.
        """
        ...

    def run_fio(self, job_params: dict[str, Any]) -> dict[str, Any] | None:
        """Run a fio job and return parsed JSON output."""
        if not self.fio_available:
            return None

        params = {
            "directory": self.work_dir,
            "output-format": "json",
            **job_params,
        }

        cmd = ["fio"]
        for k, v in params.items():
            if isinstance(v, bool):
                if v:
                    cmd.append(f"--{k}")
            else:
                cmd.append(f"--{k}={v}")

        try:
            result = subprocess.run(
                cmd,
                capture_output=True,
                text=True,
                timeout=300,
            )
            if result.returncode != 0:
                return None
            return json.loads(result.stdout)
        except (subprocess.TimeoutExpired, json.JSONDecodeError, FileNotFoundError):
            return None

    def _report(self, progress_callback: Callable[[str, float], None] | None, msg: str, pct: float) -> None:
        """Helper to call progress callback if provided."""
        if progress_callback:
            progress_callback(msg, pct)
