"""NFS mount detection and system information gathering."""

from __future__ import annotations

import os
import re
import shutil
import subprocess
from dataclasses import dataclass, field
from pathlib import Path


@dataclass
class MountInfo:
    """Information about an NFS mount point."""

    device: str = ""
    mount_point: str = ""
    fs_type: str = ""
    options: dict[str, str | bool] = field(default_factory=dict)
    nfs_version: str = ""
    rsize: int = 0
    wsize: int = 0
    proto: str = ""
    server: str = ""
    export_path: str = ""

    @property
    def is_sync(self) -> bool:
        return self.options.get("sync", False) is True

    @property
    def is_hard(self) -> bool:
        return self.options.get("hard", False) is True

    @property
    def summary(self) -> str:
        parts = [
            f"NFS{self.nfs_version}" if self.nfs_version else "NFS",
            self.proto.upper() if self.proto else None,
            f"rsize={self.rsize}" if self.rsize else None,
            f"wsize={self.wsize}" if self.wsize else None,
            "sync" if self.is_sync else "async",
            "hard" if self.is_hard else "soft",
        ]
        return ", ".join(p for p in parts if p)


@dataclass
class SystemInfo:
    """System and network information relevant to benchmarking."""

    hostname: str = ""
    kernel: str = ""
    fio_available: bool = False
    fio_version: str = ""
    cpu_count: int = 0
    memory_gb: float = 0.0


def parse_mount_options(options_str: str) -> dict[str, str | bool]:
    """Parse a comma-separated mount options string into a dict."""
    opts: dict[str, str | bool] = {}
    for part in options_str.split(","):
        part = part.strip()
        if "=" in part:
            key, val = part.split("=", 1)
            opts[key] = val
        else:
            opts[part] = True
    return opts


def detect_nfs_mounts() -> list[MountInfo]:
    """Detect all NFS mount points on the system."""
    mounts: list[MountInfo] = []

    proc_mounts = Path("/proc/mounts")
    if not proc_mounts.exists():
        return mounts

    content = proc_mounts.read_text()
    for line in content.splitlines():
        parts = line.split()
        if len(parts) < 4:
            continue
        device, mount_point, fs_type, options_str = parts[0], parts[1], parts[2], parts[3]

        if fs_type not in ("nfs", "nfs4"):
            continue

        options = parse_mount_options(options_str)

        info = MountInfo(
            device=device,
            mount_point=mount_point,
            fs_type=fs_type,
            options=options,
        )

        # Extract NFS version
        if fs_type == "nfs4":
            info.nfs_version = str(options.get("vers", "4"))
        else:
            info.nfs_version = str(options.get("vers", "3"))

        # Extract rsize/wsize
        if "rsize" in options:
            try:
                info.rsize = int(options["rsize"])
            except (ValueError, TypeError):
                pass
        if "wsize" in options:
            try:
                info.wsize = int(options["wsize"])
            except (ValueError, TypeError):
                pass

        # Extract protocol
        info.proto = str(options.get("proto", "tcp"))

        # Parse server and export path from device
        if ":" in device:
            info.server, info.export_path = device.split(":", 1)

        mounts.append(info)

    return mounts


def find_mount_for_path(path: str) -> MountInfo | None:
    """Find the NFS mount that contains the given path."""
    target = os.path.realpath(path)
    mounts = detect_nfs_mounts()

    best_match: MountInfo | None = None
    best_len = 0

    for m in mounts:
        mp = m.mount_point
        if target == mp or target.startswith(mp + "/"):
            if len(mp) > best_len:
                best_match = m
                best_len = len(mp)

    return best_match


def get_system_info() -> SystemInfo:
    """Gather system information relevant to benchmarking."""
    info = SystemInfo()

    # Hostname
    try:
        info.hostname = os.uname().nodename
    except Exception:
        info.hostname = "unknown"

    # Kernel
    try:
        info.kernel = os.uname().release
    except Exception:
        info.kernel = "unknown"

    # CPU count
    info.cpu_count = os.cpu_count() or 1

    # Memory
    try:
        meminfo = Path("/proc/meminfo").read_text()
        for line in meminfo.splitlines():
            if line.startswith("MemTotal:"):
                kb = int(re.search(r"\d+", line).group())
                info.memory_gb = round(kb / 1024 / 1024, 1)
                break
    except Exception:
        pass

    # fio
    fio_path = shutil.which("fio")
    if fio_path:
        info.fio_available = True
        try:
            result = subprocess.run(
                ["fio", "--version"],
                capture_output=True,
                text=True,
                timeout=5,
            )
            info.fio_version = result.stdout.strip()
        except Exception:
            info.fio_version = "unknown"

    return info


def check_mount_health(mount: MountInfo) -> list[dict[str, str]]:
    """Check mount options and return warnings/suggestions."""
    warnings: list[dict[str, str]] = []

    if mount.is_sync:
        warnings.append({
            "level": "warning",
            "message": "Mount is using 'sync' option — writes will be significantly slower",
            "suggestion": "Consider remounting with 'async' if data safety allows",
        })

    if not mount.is_hard:
        warnings.append({
            "level": "info",
            "message": "Mount is using 'soft' option — IO errors may occur under load",
            "suggestion": "Consider 'hard' mount for reliability during benchmarks",
        })

    if mount.rsize and mount.rsize < 65536:
        warnings.append({
            "level": "warning",
            "message": f"rsize={mount.rsize} is below recommended minimum (65536)",
            "suggestion": "Consider increasing rsize for better throughput",
        })

    if mount.wsize and mount.wsize < 65536:
        warnings.append({
            "level": "warning",
            "message": f"wsize={mount.wsize} is below recommended minimum (65536)",
            "suggestion": "Consider increasing wsize for better throughput",
        })

    if mount.nfs_version.startswith("3"):
        warnings.append({
            "level": "info",
            "message": "Using NFSv3 — consider NFSv4.x for better performance and security",
            "suggestion": "NFSv4 supports delegations, compound operations, and better caching",
        })

    return warnings
