"""Safe, cancellable directory-usage scanning for mounted Linux filesystems.

Apparent size is the sum of regular-file st_size values. Allocated size is
st_blocks * 512 (Linux stat semantics). Symlinks are reported but never followed.
Nested mount points are boundaries, including bind mounts on the same st_dev.
"""
from __future__ import annotations

import os
import threading
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable, Optional


class ScanCancelled(Exception):
    """Raised when a caller cancels a directory scan."""


@dataclass
class UsageEntry:
    name: str
    path: str
    is_directory: bool
    apparent_bytes: int = 0
    allocated_bytes: int = 0
    file_count: int = 0
    directory_count: int = 0
    children: list["UsageEntry"] = field(default_factory=list)


@dataclass
class ScanIssue:
    path: str
    message: str


@dataclass
class UsageScanResult:
    root: UsageEntry
    scanned_files: int
    scanned_directories: int
    skipped_mounts: list[str]
    issues: list[ScanIssue]
    cancelled: bool = False
    truncated: bool = False


def _mount_points():
    """Read mount targets from mountinfo; decode Linux octal path escapes."""
    points = set()
    try:
        with open("/proc/self/mountinfo", encoding="utf-8") as stream:
            for line in stream:
                fields = line.split()
                if len(fields) > 4:
                    points.add(fields[4].replace("\\040", " ").replace(
                        "\\011", "\t").replace("\\012", "\n").replace(
                        "\\134", "\\"))
    except OSError:
        pass
    return points


def scan_directory(
    root_path: str | os.PathLike,
    *,
    cancel_event: Optional[threading.Event] = None,
    mount_points: Optional[set[str]] = None,
    max_entries: int = 2_000_000,
    progress_callback: Optional[Callable[[int, int], None]] = None,
) -> UsageScanResult:
    """Scan one mounted filesystem without following symlinks or crossing mounts.

    The selected root is canonicalised once. The scan is read-only. Permission
    and race errors are retained as issues and do not abort sibling traversal.
    Hard-linked regular files are counted once per scan (at their first
    encountered path), avoiding inflated totals.
    """
    cancel_event = cancel_event or threading.Event()
    root = os.path.abspath(os.fspath(root_path))
    root_real = os.path.realpath(root)
    root_stat = os.stat(root_real, follow_symlinks=False)
    if not os.path.isdir(root_real):
        raise NotADirectoryError(root_real)
    root_dev = root_stat.st_dev
    all_mounts = {os.path.abspath(p) for p in (mount_points if mount_points is not None else _mount_points())}
    boundaries = {
        p for p in all_mounts
        if p != root_real and os.path.commonpath((root_real, p)) == root_real
    }
    skipped = []
    issues = []
    seen_files = set()
    scanned_files = 0
    scanned_dirs = 0
    entries_seen = 0
    truncated = False
    cancelled = False

    def walk(path: str, name: str) -> UsageEntry:
        nonlocal scanned_files, scanned_dirs, entries_seen, truncated, cancelled
        if cancel_event.is_set():
            cancelled = True
            return UsageEntry(name=name, path=path, is_directory=True)
        directory = UsageEntry(name=name, path=path, is_directory=True)
        scanned_dirs += 1
        try:
            with os.scandir(path) as iterator:
                children = sorted(iterator, key=lambda item: item.name.casefold())
        except OSError as error:
            issues.append(ScanIssue(path, str(error)))
            return directory

        for item in children:
            if cancel_event.is_set():
                cancelled = True
                break
            if truncated:
                break
            entries_seen += 1
            if progress_callback is not None and entries_seen % 128 == 0:
                progress_callback(scanned_files, scanned_dirs)
            if entries_seen > max_entries:
                truncated = True
                return directory
            child_path = os.path.join(path, item.name)
            try:
                info = item.stat(follow_symlinks=False)
            except OSError as error:
                issues.append(ScanIssue(child_path, str(error)))
                continue

            if item.is_symlink():
                # Symlink metadata is deliberately not treated as target usage.
                continue

            if item.is_dir(follow_symlinks=False):
                real_child = os.path.abspath(child_path)
                if real_child in boundaries:
                    skipped.append(real_child)
                    continue
                if info.st_dev != root_dev:
                    skipped.append(real_child)
                    continue
                try:
                    child = walk(real_child, item.name)
                except RecursionError:
                    issues.append(ScanIssue(real_child, "Directory nesting exceeds safe recursion depth"))
                    continue
                directory.children.append(child)
                directory.apparent_bytes += child.apparent_bytes
                directory.allocated_bytes += child.allocated_bytes
                directory.file_count += child.file_count
                directory.directory_count += child.directory_count + 1
            elif item.is_file(follow_symlinks=False):
                inode = (info.st_dev, info.st_ino)
                if inode in seen_files:
                    continue
                seen_files.add(inode)
                scanned_files += 1
                apparent = max(0, int(info.st_size))
                allocated = max(0, int(getattr(info, "st_blocks", 0)) * 512)
                file_entry = UsageEntry(
                    name=item.name, path=child_path, is_directory=False,
                    apparent_bytes=apparent, allocated_bytes=allocated,
                    file_count=1,
                )
                directory.children.append(file_entry)
                directory.apparent_bytes += apparent
                directory.allocated_bytes += allocated
                directory.file_count += 1
        directory.children.sort(
            key=lambda child: (
                -child.allocated_bytes, -child.apparent_bytes, child.name.casefold()
            )
        )
        return directory

    result_root = walk(root_real, os.path.basename(root_real) or root_real)
    if progress_callback is not None:
        progress_callback(scanned_files, scanned_dirs)
    return UsageScanResult(
        root=result_root, scanned_files=scanned_files,
        scanned_directories=scanned_dirs, skipped_mounts=sorted(set(skipped)),
        issues=issues, cancelled=cancelled, truncated=truncated,
    )
