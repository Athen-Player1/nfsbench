# Contributing to nfsbench

Thanks for your interest in contributing to nfsbench!

## Development Setup

```bash
git clone <repo-url>
cd nfsbench
python -m venv .venv
source .venv/bin/activate
pip install -e ".[dev]"
```

## Adding a New Benchmark

1. Create a new file in `nfsbench/benchmarks/` (e.g., `my_bench.py`)
2. Subclass `BaseBenchmark` and implement the `run()` method
3. Return a list of `TestResult` objects
4. Add your benchmark class to `nfsbench/benchmarks/__init__.py`
5. Add corresponding rating thresholds in `nfsbench/ratings.py`

Example skeleton:

```python
from nfsbench.benchmarks.base import BaseBenchmark
from nfsbench.results import TestResult

class MyBenchmark(BaseBenchmark):
    name = "My Benchmark"
    description = "What it tests"
    category = "my_category"
    estimated_seconds = 30

    def run(self, progress_callback=None):
        results = []
        self._report(progress_callback, "Running...", 0.5)
        # ... your test logic ...
        results.append(TestResult(
            name="My Test",
            category="my_category",
            value=123.4,
            unit="ops/s",
        ))
        self.cleanup()
        return results
```

## Design Principles

- **fio when available, Python fallback always** — never require fio to run
- **No root required** — all tests must work in userspace on a mounted NFS share
- **Clean up after yourself** — always remove temp files in `cleanup()`
- **Report progress** — use `self._report()` so the TUI stays responsive
- **Keep tests fast in quick mode** — aim for under 30 seconds per benchmark

## Code Style

- Python 3.10+ (use `X | Y` union syntax, not `Union[X, Y]`)
- Use type annotations
- Keep imports sorted (stdlib, third-party, local)
- Run `ruff check .` before submitting
