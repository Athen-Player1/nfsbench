"""Benchmark test modules."""

from nfsbench.benchmarks.sequential import SequentialBenchmark
from nfsbench.benchmarks.random_io import RandomIOBenchmark
from nfsbench.benchmarks.metadata import MetadataBenchmark
from nfsbench.benchmarks.latency import LatencyBenchmark
from nfsbench.benchmarks.concurrency import ConcurrencyBenchmark
from nfsbench.benchmarks.workloads import WorkloadBenchmark

ALL_BENCHMARKS = [
    SequentialBenchmark,
    RandomIOBenchmark,
    MetadataBenchmark,
    LatencyBenchmark,
    ConcurrencyBenchmark,
    WorkloadBenchmark,
]

QUICK_BENCHMARKS = [
    SequentialBenchmark,
    RandomIOBenchmark,
    MetadataBenchmark,
    LatencyBenchmark,
]

__all__ = [
    "ALL_BENCHMARKS",
    "QUICK_BENCHMARKS",
    "SequentialBenchmark",
    "RandomIOBenchmark",
    "MetadataBenchmark",
    "LatencyBenchmark",
    "ConcurrencyBenchmark",
    "WorkloadBenchmark",
]
