"""CLI entry point for nfsbench."""

from __future__ import annotations

import json
import sys
from pathlib import Path

import click

from nfsbench import __version__


@click.command()
@click.argument("target", default=".", type=click.Path(exists=True))
@click.option(
    "--mode", "-m",
    type=click.Choice(["quick", "full", "custom"]),
    default="quick",
    help="Benchmark mode: quick (3 min), full (15 min), or custom.",
)
@click.option("--headless", is_flag=True, help="Run without TUI, output to stdout.")
@click.option("--json-out", "-j", type=click.Path(), help="Write JSON results to file.")
@click.option("--csv-out", "-c", type=click.Path(), help="Write CSV results to file.")
@click.option(
    "--file-size", "-s",
    type=int,
    default=256,
    help="Test file size in MB for throughput tests (default: 256).",
)
@click.option(
    "--profile", "-p",
    type=click.Choice(["1gbe", "10gbe"]),
    default="1gbe",
    help="Network profile for rating thresholds.",
)
@click.option("--compare", type=click.Path(exists=True), help="Compare against a previous result JSON.")
@click.option("--list-results", is_flag=True, help="List saved benchmark results.")
@click.version_option(__version__)
def main(
    target: str,
    mode: str,
    headless: bool,
    json_out: str | None,
    csv_out: str | None,
    file_size: int,
    profile: str,
    compare: str | None,
    list_results: bool,
) -> None:
    """NFS share benchmarking suite.

    TARGET is the path to the NFS mount point or a directory on it.
    Defaults to the current directory.
    """
    if list_results:
        _list_results()
        return

    if compare:
        _compare_results(compare)
        return

    if headless:
        _run_headless(target, mode, file_size, profile, json_out, csv_out)
    else:
        _run_tui(target, mode, file_size, profile)


def _list_results() -> None:
    from nfsbench.results import list_saved_results, load_result

    files = list_saved_results()
    if not files:
        click.echo("No saved results found.")
        return

    click.echo(f"{'Timestamp':<22} {'Mount':<30} {'Mode':<8} {'Tests':<6}")
    click.echo("-" * 70)
    for f in files[:20]:
        try:
            run = load_result(f)
            click.echo(f"{run.timestamp[:19]:<22} {run.mount_point:<30} {run.run_mode:<8} {len(run.tests):<6}")
        except Exception:
            click.echo(f"{f.name:<22} (corrupt)")


def _compare_results(compare_path: str) -> None:
    from rich.console import Console
    from rich.table import Table

    from nfsbench.results import list_saved_results, load_result, compare_runs

    baseline = load_result(Path(compare_path))
    recent = list_saved_results()
    if not recent:
        click.echo("No recent results to compare against.")
        return

    current = load_result(recent[0])
    diffs = compare_runs(baseline, current)

    console = Console()
    table = Table(title="Benchmark Comparison")
    table.add_column("Test", style="bold")
    table.add_column("Baseline", justify="right")
    table.add_column("Current", justify="right")
    table.add_column("Change", justify="right")

    for d in diffs:
        pct = d["pct_change"]
        color = "green" if d["improved"] else "red" if abs(pct) > 5 else "yellow"
        sign = "+" if pct > 0 else ""
        table.add_row(
            d["name"],
            f"{d['baseline']:.1f} {d['unit']}",
            f"{d['current']:.1f} {d['unit']}",
            f"[{color}]{sign}{pct:.1f}%[/{color}]",
        )

    console.print(table)


def _run_headless(
    target: str, mode: str, file_size: int, profile: str,
    json_out: str | None, csv_out: str | None,
) -> None:
    from rich.console import Console
    from rich.table import Table
    from rich.progress import Progress, SpinnerColumn, TextColumn, BarColumn, TimeElapsedColumn

    from nfsbench.benchmarks import ALL_BENCHMARKS, QUICK_BENCHMARKS
    from nfsbench.detection import find_mount_for_path, get_system_info, check_mount_health
    from nfsbench.ratings import get_rating, rating_to_dots, generate_notes
    from nfsbench.results import BenchmarkRun

    console = Console()

    # Detection
    mount = find_mount_for_path(target)
    sysinfo = get_system_info()

    console.print(f"\n[bold cyan]nfsbench v{__version__}[/bold cyan]")
    if mount:
        console.print(f"  Target: [bold]{mount.device}[/bold]")
        console.print(f"  Mount:  {mount.mount_point}")
        console.print(f"  Config: {mount.summary}")
        warnings = check_mount_health(mount)
        for w in warnings:
            icon = "\u26a0" if w["level"] == "warning" else "\u2139"
            console.print(f"  {icon}  {w['message']}")
    else:
        console.print(f"  Target: [bold]{target}[/bold] (NFS mount not detected)")

    console.print(f"  fio:    {'v' + sysinfo.fio_version if sysinfo.fio_available else 'not found (using Python fallback)'}")
    console.print()

    # Select benchmarks
    benchmarks_cls = ALL_BENCHMARKS if mode == "full" else QUICK_BENCHMARKS
    run = BenchmarkRun(
        mount_point=mount.mount_point if mount else target,
        mount_info=mount.__dict__ if mount else {},
        system_info=sysinfo.__dict__,
        run_mode=mode,
    )

    import time
    total_start = time.perf_counter()

    with Progress(
        SpinnerColumn(),
        TextColumn("[progress.description]{task.description}"),
        BarColumn(bar_width=40),
        TextColumn("[progress.percentage]{task.percentage:>3.0f}%"),
        TimeElapsedColumn(),
        console=console,
    ) as progress:
        for bench_cls in benchmarks_cls:
            bench = bench_cls(target, file_size)
            task = progress.add_task(bench.name, total=100)

            def update_progress(msg: str, pct: float, _task=task) -> None:
                progress.update(_task, completed=pct * 100, description=f"{bench.name}: {msg}")

            results = bench.run(progress_callback=update_progress)
            progress.update(task, completed=100)

            for r in results:
                r.rating = get_rating(
                    _metric_key_for(r),
                    r.value,
                    profile,
                )
                if not r.notes:
                    r.notes = generate_notes(
                        _metric_key_for(r),
                        r.value,
                        mount.__dict__ if mount else None,
                    )
                run.add_result(r)

    run.total_duration = time.perf_counter() - total_start

    # Display results table
    console.print()
    table = Table(title="[bold]Benchmark Results[/bold]", show_lines=True)
    table.add_column("Test", style="bold", min_width=22)
    table.add_column("Result", justify="right", min_width=12)
    table.add_column("Rating", justify="center", min_width=7)
    table.add_column("Notes", min_width=20)

    for r in run.tests:
        from nfsbench.ratings import rating_to_color
        color = rating_to_color(r.rating)
        table.add_row(
            r.name,
            f"{_format_value(r.value)} {r.unit}",
            f"[{color}]{rating_to_dots(r.rating)}[/{color}]",
            r.notes,
        )

    console.print(table)
    console.print(f"\n  Total time: {run.total_duration:.1f}s")

    # Save and export
    saved_path = run.save()
    console.print(f"  Results saved: {saved_path}")

    if json_out:
        Path(json_out).write_text(run.to_json())
        console.print(f"  JSON exported: {json_out}")

    if csv_out:
        Path(csv_out).write_text(run.to_csv())
        console.print(f"  CSV exported: {csv_out}")

    console.print()


def _run_tui(target: str, mode: str, file_size: int, profile: str) -> None:
    from nfsbench.app import NFSBenchApp

    app = NFSBenchApp(target=target, mode=mode, file_size=file_size, profile=profile)
    app.run()


def _metric_key_for(result) -> str:
    """Map a TestResult to a rating metric key."""
    name_lower = result.name.lower()
    mapping = {
        "sequential read": "seq_read_mbps",
        "sequential write": "seq_write_mbps",
        "sequential re-read": "seq_read_mbps",
        "random 4k read": "rand_read_iops",
        "random 4k write": "rand_write_iops",
        "random 8k mixed": "rand_read_iops",
        "file create": "metadata_create_ops",
        "file stat": "metadata_stat_ops",
        "file delete": "metadata_delete_ops",
        "readdir": "metadata_readdir_ops",
        "file rename": "metadata_create_ops",
        "read latency": "latency_avg_ms",
        "write latency": "latency_avg_ms",
    }
    for key, metric in mapping.items():
        if key in name_lower:
            return metric
    return ""


def _format_value(value: float) -> str:
    """Format a numeric value for display."""
    if value >= 10000:
        return f"{value / 1000:.1f}K"
    elif value >= 1000:
        return f"{value:,.0f}"
    elif value >= 1:
        return f"{value:.1f}"
    else:
        return f"{value:.3f}"


if __name__ == "__main__":
    main()
