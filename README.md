# nfsbench

A comprehensive NFS share benchmarking suite with a modern terminal UI. Runs on the client side of an NFS mount and provides detailed performance analysis across throughput, IOPS, metadata operations, latency, concurrency scaling, and realistic workload simulations.

![Python 3.10+](https://img.shields.io/badge/python-3.10%2B-blue)
![License: MIT](https://img.shields.io/badge/license-MIT-green)

## Features

- **6 benchmark categories** — sequential throughput, random IOPS, metadata ops, latency profiling, concurrency scaling, and realistic workload simulations
- **Modern TUI** — interactive terminal interface with live progress, color-coded ratings, and detailed results
- **Headless mode** — JSON/CSV output for CI pipelines and scripting
- **Smart ratings** — contextual 1-5 star ratings calibrated for 1GbE and 10GbE networks
- **Mount health checks** — auto-detects NFS mount options and warns about suboptimal configuration
- **Historical comparison** — auto-saves results and diffs against previous runs
- **fio integration** — uses fio when available for accurate I/O measurement, with pure Python fallback
- **No root required** — runs entirely in userspace

## Quick Start

```bash
# Install
pip install -e .

# Run with TUI (interactive)
nfsbench /mnt/nfs

# Run headless
nfsbench /mnt/nfs --headless

# Export results
nfsbench /mnt/nfs --headless --json-out results.json --csv-out results.csv
```

Or run directly without installing:

```bash
pip install textual rich click
python -m nfsbench /mnt/nfs
```

## Usage

```
Usage: nfsbench [OPTIONS] [TARGET]

  NFS share benchmarking suite.

  TARGET is the path to the NFS mount point or a directory on it.
  Defaults to the current directory.

Options:
  -m, --mode [quick|full|custom]  Benchmark mode: quick (~3 min), full (~15 min), or custom
  --headless                      Run without TUI, output to stdout
  -j, --json-out PATH             Write JSON results to file
  -c, --csv-out PATH              Write CSV results to file
  -s, --file-size INTEGER         Test file size in MB for throughput tests (default: 256)
  -p, --profile [1gbe|10gbe]      Network profile for rating thresholds
  --compare PATH                  Compare against a previous result JSON
  --list-results                  List saved benchmark results
  --version                       Show the version and exit
  --help                          Show this message and exit
```

## Benchmark Modes

### Quick (default, ~3 minutes)
Runs the four core benchmarks:
- Sequential throughput (read/write/re-read)
- Random IOPS (4K read/write, 8K mixed)
- Metadata operations (create/stat/readdir/rename/delete)
- Latency profiling (read/write with p50/p95/p99)

### Full (~15 minutes)
Runs everything in quick mode plus:
- Concurrency scaling (1/2/4/8 threads)
- Realistic workloads (build simulation, log writer, app server)

## TUI Keyboard Shortcuts

| Key | Action |
|-----|--------|
| `r` | Run benchmark |
| `1` | Switch to quick mode |
| `2` | Switch to full mode |
| `d` | Toggle detail panel for selected result |
| `e` | Export results to JSON + CSV |
| `q` | Quit |

## Benchmark Details

### Sequential Throughput
Measures large-file sequential read and write speeds using 1MB block sizes. Also tests re-read performance to assess client-side NFS data cache effectiveness.

### Random IOPS
Tests 4K random read/write and 8K mixed (70/30 read/write) operations. Uses queue depth of 8 to simulate realistic concurrent access.

### Metadata Operations
Pure Python tests that measure the rate of file creation, stat, deletion, readdir (directory listing), and rename operations. These are often the real bottleneck on NFS.

### Latency Profile
Measures per-operation latency distributions with average, p50, p95, and p99 percentiles. Uses single-threaded 4K random I/O with queue depth 1 for accurate latency measurement.

### Concurrency Scaling
Runs the same random read workload with 1, 2, 4, and 8 threads to show how well the NFS mount scales under parallel access.

### Realistic Workloads
- **Build simulation** — creates source files, reads them, writes output files (mimics `make`)
- **Log writer** — sequential appends to multiple log files with periodic flush
- **App server** — 90/10 random read/write mix across many small files

## Rating System

Results are rated 1-5 stars based on the selected network profile:

| Rating | Meaning |
|--------|---------|
| ●●●●● | Excellent — near theoretical maximum |
| ●●●●○ | Good — well-optimized |
| ●●●○○ | Average — typical performance |
| ●●○○○ | Below average — room for improvement |
| ●○○○○ | Poor — likely misconfigured |

Use `--profile 10gbe` if you're on a 10 Gigabit network to adjust thresholds accordingly.

## Mount Health Checks

nfsbench automatically inspects your NFS mount options and warns about:

- **sync mounts** — dramatically reduce write throughput
- **soft mounts** — can cause I/O errors under load
- **small rsize/wsize** — wastes round-trips (recommends >= 65536)
- **NFSv3** — suggests upgrading to NFSv4 for delegations and better caching

## Results Storage

All benchmark runs are automatically saved to `~/.nfsbench/results/` as JSON files. Use these for:

```bash
# List previous runs
nfsbench --list-results

# Compare current results against a baseline
nfsbench --compare ~/.nfsbench/results/nfsbench_20260318_143022.json
```

## Dependencies

**Required:**
- Python 3.10+
- [Textual](https://github.com/Textualize/textual) — TUI framework
- [Rich](https://github.com/Textualize/rich) — terminal formatting
- [Click](https://github.com/pallets/click) — CLI framework

**Optional:**
- [fio](https://github.com/axboe/fio) — provides more accurate throughput/IOPS/latency measurements. Install with your package manager (`apt install fio`, `dnf install fio`, etc.). Without fio, nfsbench falls back to pure Python I/O tests.

## Project Structure

```
nfsbench/
├── pyproject.toml
├── nfsbench/
│   ├── __main__.py          # Entry point
│   ├── app.py               # Textual TUI application
│   ├── app.tcss             # TUI theme (Tokyo Night-inspired)
│   ├── cli.py               # CLI with Click
│   ├── detection.py         # NFS mount detection and health checks
│   ├── ratings.py           # Performance rating engine
│   ├── results.py           # Results storage, comparison, export
│   ├── benchmarks/
│   │   ├── base.py          # Base benchmark class
│   │   ├── sequential.py    # Sequential throughput
│   │   ├── random_io.py     # Random IOPS
│   │   ├── metadata.py      # Metadata operations
│   │   ├── latency.py       # Latency profiling
│   │   ├── concurrency.py   # Thread scaling
│   │   └── workloads.py     # Realistic workload simulations
│   └── widgets/             # Custom TUI widgets
└── LICENSE
```

## License

MIT
