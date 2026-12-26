"""Safe, cancellable directory-usage scanning for mounted Linux filesystems.

Apparent size is the sum of regular-file st_size values. Allocated size is
st_blocks * 512 (Linux stat semantics). Symlinks are reported but never followed.
Nested mount points are boundaries, including bind mounts on the same st_dev.
"""
from __future__ import annotations

import os
import stat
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


def _fd_mount_id(fd: int) -> Optional[int]:
    """Return the Linux mount ID for an open descriptor when procfs exposes it."""
    try:
        with open(f"/proc/self/fdinfo/{fd}", encoding="ascii") as stream:
            for line in stream:
                if line.startswith("mnt_id:"):
                    return int(line.split(":", 1)[1].strip())
    except (OSError, ValueError):
        return None
    return None


def scan_directory(
    root_path: str | os.PathLike,
    *,
    cancel_event: Optional[threading.Event] = None,
    mount_points: Optional[set[str]] = None,
    max_entries: int = 2_000_000,
    progress_callback: Optional[Callable[[int, int], None]] = None,
) -> UsageScanResult:
    """Scan a filesystem using descriptor-relative, no-follow directory traversal.

    The root is resolved once, then opened without following a final symlink.
    Every descendant is statted relative to its already-open parent descriptor;
    directories are opened with O_NOFOLLOW and checked again with fstat before
    descent. This prevents a concurrent rename/symlink substitution from
    redirecting traversal outside the selected tree.

    Mount IDs (when available), explicit mount targets, and st_dev all act as
    traversal boundaries. Permission and race errors are retained per path.
    """
    cancel_event = cancel_event or threading.Event()
    root = os.path.abspath(os.fspath(root_path))
    root_real = os.path.realpath(root)
    root_flags = os.O_RDONLY | getattr(os, "O_DIRECTORY", 0) | getattr(os, "O_CLOEXEC", 0)
    root_flags |= getattr(os, "O_NOFOLLOW", 0)
    root_fd = os.open(root_real, root_flags)
    root_stat = os.fstat(root_fd)
    if not stat.S_ISDIR(root_stat.st_mode):
        os.close(root_fd)
        raise NotADirectoryError(root_real)

    root_dev = root_stat.st_dev
    root_mount_id = _fd_mount_id(root_fd)
    all_mounts = {
        os.path.abspath(os.path.normpath(os.fspath(point)))
        for point in (mount_points if mount_points is not None else _mount_points())
    }
    boundaries = set()
    for point in all_mounts:
        try:
            if point != root_real and os.path.commonpath((root_real, point)) == root_real:
                boundaries.add(point)
        except ValueError:
            continue

    skipped = []
    issues = []
    seen_files = set()
    scanned_files = 0
    scanned_dirs = 0
    entries_seen = 0
    truncated = False
    cancelled = False
    stat_module = stat

    def is_mount_boundary(path: str, child_stat, child_mount_id: Optional[int]) -> bool:
        if path in boundaries or child_stat.st_dev != root_dev:
            return True
        return (
            root_mount_id is not None
            and child_mount_id is not None
            and child_mount_id != root_mount_id
        )

    def walk(directory_fd: int, path: str, name: str) -> UsageEntry:
        nonlocal scanned_files, scanned_dirs, entries_seen, truncated, cancelled
        directory = UsageEntry(name=name, path=path, is_directory=True)
        if cancel_event.is_set():
            cancelled = True
            return directory
        scanned_dirs += 1

        duplicate_fd = os.dup(directory_fd)
        try:
            with os.scandir(duplicate_fd) as iterator:
                names = sorted((entry.name for entry in iterator), key=str.casefold)
        except OSError as error:
            issues.append(ScanIssue(path, str(error)))
            return directory
        finally:
            os.close(duplicate_fd)

        for child_name in names:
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
                break

            child_path = os.path.join(path, child_name)
            try:
                info = os.stat(child_name, dir_fd=directory_fd, follow_symlinks=False)
            except OSError as error:
                issues.append(ScanIssue(child_path, str(error)))
                continue

            if stat_module.S_ISLNK(info.st_mode):
                continue

            if stat_module.S_ISDIR(info.st_mode):
                if child_path in boundaries or info.st_dev != root_dev:
                    skipped.append(child_path)
                    continue
                flags = (
                    os.O_RDONLY
                    | getattr(os, "O_DIRECTORY", 0)
                    | getattr(os, "O_CLOEXEC", 0)
                    | getattr(os, "O_NOFOLLOW", 0)
                )
                child_fd = None
                try:
                    child_fd = os.open(child_name, flags, dir_fd=directory_fd)
                    opened = os.fstat(child_fd)
                    if (
                        not stat_module.S_ISDIR(opened.st_mode)
                        or opened.st_dev != info.st_dev
                        or opened.st_ino != info.st_ino
                    ):
                        issues.append(ScanIssue(child_path, "Directory changed during scan; descent skipped"))
                        continue
                    if is_mount_boundary(child_path, opened, _fd_mount_id(child_fd)):
                        skipped.append(child_path)
                        continue
                    try:
                        child = walk(child_fd, child_path, child_name)
                    except RecursionError:
                        issues.append(ScanIssue(child_path, "Directory nesting exceeds safe recursion depth"))
                        continue
                except OSError as error:
                    issues.append(ScanIssue(child_path, str(error)))
                    continue
                finally:
                    if child_fd is not None:
                        os.close(child_fd)
                directory.children.append(child)
                directory.apparent_bytes += child.apparent_bytes
                directory.allocated_bytes += child.allocated_bytes
                directory.file_count += child.file_count
                directory.directory_count += child.directory_count + 1
            elif stat_module.S_ISREG(info.st_mode):
                inode = (info.st_dev, info.st_ino)
                if inode in seen_files:
                    continue
                seen_files.add(inode)
                scanned_files += 1
                apparent = max(0, int(info.st_size))
                allocated = max(0, int(getattr(info, "st_blocks", 0)) * 512)
                directory.children.append(UsageEntry(
                    name=child_name, path=child_path, is_directory=False,
                    apparent_bytes=apparent, allocated_bytes=allocated,
                    file_count=1,
                ))
                directory.apparent_bytes += apparent
                directory.allocated_bytes += allocated
                directory.file_count += 1

        directory.children.sort(
            key=lambda child: (
                -child.allocated_bytes, -child.apparent_bytes, child.name.casefold()
            )
        )
        return directory

    try:
        result_root = walk(root_fd, root_real, os.path.basename(root_real) or root_real)
    finally:
        os.close(root_fd)
    if progress_callback is not None:
        progress_callback(scanned_files, scanned_dirs)
    return UsageScanResult(
        root=result_root, scanned_files=scanned_files,
        scanned_directories=scanned_dirs, skipped_mounts=sorted(set(skipped)),
        issues=issues, cancelled=cancelled, truncated=truncated,
    )
