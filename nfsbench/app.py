"""Textual TUI application for nfsbench."""

from __future__ import annotations

import asyncio
import time
from dataclasses import asdict
from pathlib import Path
from typing import Any

from rich.text import Text
from textual import work
from textual.app import App, ComposeResult
from textual.binding import Binding
from textual.containers import Horizontal, Vertical, Container
from textual.widgets import (
    Button,
    DataTable,
    Footer,
    Header,
    Label,
    ProgressBar,
    Static,
)

from nfsbench import __version__
from nfsbench.benchmarks import ALL_BENCHMARKS, QUICK_BENCHMARKS
from nfsbench.benchmarks.base import BaseBenchmark
from nfsbench.detection import (
    MountInfo,
    SystemInfo,
    check_mount_health,
    find_mount_for_path,
    get_system_info,
)
from nfsbench.ratings import (
    get_rating,
    rating_to_color,
    rating_to_dots,
    generate_notes,
)
from nfsbench.results import BenchmarkRun, TestResult


# Map result names to rating metric keys
_METRIC_KEY_MAP = {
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


def _metric_key_for(result: TestResult) -> str:
    name_lower = result.name.lower()
    for key, metric in _METRIC_KEY_MAP.items():
        if key in name_lower:
            return metric
    return ""


def _format_value(value: float) -> str:
    if value >= 10000:
        return f"{value / 1000:.1f}K"
    elif value >= 1000:
        return f"{value:,.0f}"
    elif value >= 1:
        return f"{value:.1f}"
    else:
        return f"{value:.3f}"


class NFSBenchApp(App):
    """The nfsbench TUI application."""

    CSS_PATH = "app.tcss"
    TITLE = "nfsbench"

    BINDINGS = [
        Binding("q", "quit", "Quit", priority=True),
        Binding("r", "run_benchmark", "Run", priority=True),
        Binding("e", "export", "Export"),
        Binding("1", "set_mode('quick')", "Quick"),
        Binding("2", "set_mode('full')", "Full"),
        Binding("d", "toggle_details", "Details"),
    ]

    def __init__(
        self,
        target: str = ".",
        mode: str = "quick",
        file_size: int = 256,
        profile: str = "1gbe",
        **kwargs: Any,
    ):
        super().__init__(**kwargs)
        self.target = target
        self.mode = mode
        self.file_size = file_size
        self.profile = profile
        self.mount_info: MountInfo | None = None
        self.sys_info: SystemInfo | None = None
        self.run_data: BenchmarkRun | None = None
        self._running = False

    def compose(self) -> ComposeResult:
        yield Static(
            f"[bold #7aa2f7]  nfsbench[/bold #7aa2f7] [dim]v{__version__}[/dim]  "
            "[dim]NFS Share Benchmarking Suite[/dim]",
            id="header-bar",
        )

        yield Static("Detecting NFS mount...", id="mount-info")
        yield Static("", id="warnings-container")

        with Horizontal(id="mode-buttons"):
            yield Button("Quick Bench", id="btn-quick", classes="active")
            yield Button("Full Suite", id="btn-full")

        with Vertical(id="progress-container"):
            yield Static("[bold]Progress[/bold]", id="progress-title")
            yield ProgressBar(total=100, show_eta=True, id="main-progress")
            yield Static("Ready — press [bold]r[/bold] to start", id="progress-status")

        with Vertical(id="results-container"):
            yield Static("[bold]Results[/bold]", id="results-title")
            yield DataTable(id="results-table")

        with Vertical(id="detail-panel"):
            yield Static("", id="detail-title")
            yield Static("", id="detail-content")

        with Horizontal(id="footer-bar"):
            yield Static("[#7aa2f7 bold]r[/] Run  ", classes="footer-desc")
            yield Static("[#7aa2f7 bold]1[/] Quick  ", classes="footer-desc")
            yield Static("[#7aa2f7 bold]2[/] Full  ", classes="footer-desc")
            yield Static("[#7aa2f7 bold]e[/] Export  ", classes="footer-desc")
            yield Static("[#7aa2f7 bold]d[/] Details  ", classes="footer-desc")
            yield Static("[#7aa2f7 bold]q[/] Quit", classes="footer-desc")

    def on_mount(self) -> None:
        """Initialize on mount."""
        self._detect_mount()
        self._setup_table()

    def _detect_mount(self) -> None:
        self.mount_info = find_mount_for_path(self.target)
        self.sys_info = get_system_info()

        info_widget = self.query_one("#mount-info", Static)
        if self.mount_info:
            m = self.mount_info
            info_widget.update(
                f"[bold #585b70]Target:[/]  [bold]{m.device}[/bold]\n"
                f"[bold #585b70]Mount:[/]   {m.mount_point}\n"
                f"[bold #585b70]Config:[/]  {m.summary}\n"
                f"[bold #585b70]fio:[/]     "
                f"{'v' + self.sys_info.fio_version if self.sys_info.fio_available else 'not found (Python fallback)'}"
            )

            warnings = check_mount_health(m)
            if warnings:
                warn_widget = self.query_one("#warnings-container", Static)
                lines = []
                for w in warnings:
                    icon = "\u26a0" if w["level"] == "warning" else "\u2139"
                    color = "#f9e2af" if w["level"] == "warning" else "#89b4fa"
                    lines.append(f"[{color}]  {icon}  {w['message']}[/{color}]")
                warn_widget.update("\n".join(lines))
        else:
            info_widget.update(
                f"[bold #585b70]Target:[/]  [bold]{self.target}[/bold]\n"
                f"[bold #585b70]Mount:[/]   [dim]NFS mount not detected — running on local path[/dim]\n"
                f"[bold #585b70]fio:[/]     "
                f"{'v' + self.sys_info.fio_version if self.sys_info.fio_available else 'not found (Python fallback)'}"
            )

    def _setup_table(self) -> None:
        table = self.query_one("#results-table", DataTable)
        table.add_columns("Test", "Result", "Rating", "Duration", "Notes")
        table.cursor_type = "row"
        table.zebra_stripes = True

    def on_button_pressed(self, event: Button.Pressed) -> None:
        if event.button.id == "btn-quick":
            self.action_set_mode("quick")
        elif event.button.id == "btn-full":
            self.action_set_mode("full")

    def action_set_mode(self, mode: str) -> None:
        self.mode = mode
        btn_quick = self.query_one("#btn-quick", Button)
        btn_full = self.query_one("#btn-full", Button)

        btn_quick.remove_class("active")
        btn_full.remove_class("active")

        if mode == "quick":
            btn_quick.add_class("active")
        else:
            btn_full.add_class("active")

        status = self.query_one("#progress-status", Static)
        status.update(f"Mode: [bold]{mode}[/bold] — press [bold]r[/bold] to start")

    def action_run_benchmark(self) -> None:
        if self._running:
            return
        self._running = True
        self.run_benchmarks()

    @work(thread=True)
    def run_benchmarks(self) -> None:
        """Run benchmarks in a worker thread."""
        benchmarks_cls = ALL_BENCHMARKS if self.mode == "full" else QUICK_BENCHMARKS

        self.run_data = BenchmarkRun(
            mount_point=self.mount_info.mount_point if self.mount_info else self.target,
            mount_info=self.mount_info.__dict__ if self.mount_info else {},
            system_info=self.sys_info.__dict__ if self.sys_info else {},
            run_mode=self.mode,
        )

        total_benchmarks = len(benchmarks_cls)
        total_start = time.perf_counter()

        # Clear table
        self.call_from_thread(self._clear_table)

        for bench_idx, bench_cls in enumerate(benchmarks_cls):
            bench = bench_cls(self.target, self.file_size)

            base_pct = (bench_idx / total_benchmarks) * 100
            step_pct = (1 / total_benchmarks) * 100

            def progress_cb(msg: str, pct: float, _base=base_pct, _step=step_pct) -> None:
                overall = _base + pct * _step
                self.call_from_thread(self._update_progress, overall, f"{bench.name}: {msg}")

            self.call_from_thread(
                self._update_progress,
                base_pct,
                f"[bold]{bench.name}[/bold]...",
            )

            results = bench.run(progress_callback=progress_cb)

            for r in results:
                r.rating = get_rating(_metric_key_for(r), r.value, self.profile)
                if not r.notes:
                    r.notes = generate_notes(
                        _metric_key_for(r),
                        r.value,
                        self.mount_info.__dict__ if self.mount_info else None,
                    )
                self.run_data.add_result(r)
                self.call_from_thread(self._add_result_row, r)

        self.run_data.total_duration = time.perf_counter() - total_start

        # Save results
        saved_path = self.run_data.save()

        self.call_from_thread(
            self._update_progress,
            100,
            f"[bold #9ece6a]Complete[/bold #9ece6a] — "
            f"{self.run_data.total_duration:.1f}s — saved to {saved_path}",
        )
        self._running = False

    def _clear_table(self) -> None:
        table = self.query_one("#results-table", DataTable)
        table.clear()

    def _update_progress(self, pct: float, status: str) -> None:
        bar = self.query_one("#main-progress", ProgressBar)
        bar.update(progress=pct)
        status_widget = self.query_one("#progress-status", Static)
        status_widget.update(status)

    def _add_result_row(self, result: TestResult) -> None:
        table = self.query_one("#results-table", DataTable)
        color = rating_to_color(result.rating)
        dots = rating_to_dots(result.rating)

        value_str = f"{_format_value(result.value)} {result.unit}"
        duration_str = f"{result.duration_seconds:.1f}s" if result.duration_seconds else ""

        table.add_row(
            result.name,
            value_str,
            Text(dots, style=color),
            duration_str,
            result.notes or "",
        )

    def action_export(self) -> None:
        if not self.run_data:
            status = self.query_one("#progress-status", Static)
            status.update("[#f7768e]No results to export — run a benchmark first[/]")
            return

        # Save JSON and CSV
        ts = self.run_data.timestamp[:19].replace(":", "").replace("-", "")
        json_path = Path(f"nfsbench_{ts}.json")
        csv_path = Path(f"nfsbench_{ts}.csv")

        json_path.write_text(self.run_data.to_json())
        csv_path.write_text(self.run_data.to_csv())

        status = self.query_one("#progress-status", Static)
        status.update(f"Exported: [bold]{json_path}[/bold] and [bold]{csv_path}[/bold]")

    def action_toggle_details(self) -> None:
        panel = self.query_one("#detail-panel", Vertical)
        if "visible" in panel.classes:
            panel.remove_class("visible")
            return

        if not self.run_data or not self.run_data.tests:
            return

        table = self.query_one("#results-table", DataTable)
        row_key = table.cursor_row
        if row_key is None or row_key >= len(self.run_data.tests):
            return

        result = self.run_data.tests[row_key]
        title = self.query_one("#detail-title", Static)
        content = self.query_one("#detail-content", Static)

        title.update(f"[bold #bb9af7]{result.name}[/bold #bb9af7] — {result.category}")

        detail_lines = []
        for k, v in result.details.items():
            if isinstance(v, float):
                detail_lines.append(f"  [#585b70]{k}:[/] {v:.3f}")
            else:
                detail_lines.append(f"  [#585b70]{k}:[/] {v}")

        content.update("\n".join(detail_lines) if detail_lines else "  No additional details")
        panel.add_class("visible")
