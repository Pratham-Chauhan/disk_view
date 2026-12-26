"""Explicit, bounded storage operations and diagnostics."""
from __future__ import annotations

import os
import shutil
import subprocess


def open_mount_point(path: str) -> tuple[bool, str]:
    """Open an existing mount target with the desktop's configured file handler."""
    target = os.path.realpath(path)
    if not os.path.isdir(target):
        return False, f"Mount target is not an accessible directory: {path}"
    opener = shutil.which("xdg-open")
    if not opener:
        return False, "xdg-open is unavailable; open the mount path manually."
    try:
        subprocess.Popen(
            [opener, target], stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
            start_new_session=True,
        )
    except OSError as error:
        return False, f"Could not open mount target: {error}"
    return True, ""


def collect_kernel_diagnostics(runner=subprocess.run) -> tuple[str, str]:
    """Return recent kernel warnings/errors without requesting elevated access."""
    try:
        result = runner(
            ["journalctl", "--kernel", "--priority=warning", "--no-pager", "--lines=80", "--output=short-iso"],
            capture_output=True, text=True, timeout=8, check=False,
        )
        if result.returncode == 0 and result.stdout.strip():
            return result.stdout.strip(), "journalctl"
        journal_error = (result.stderr or result.stdout or "No kernel journal entries available").strip()
    except (OSError, subprocess.SubprocessError) as error:
        journal_error = str(error)
    try:
        result = runner(
            ["dmesg", "--level=err,warn", "--time-format=iso"],
            capture_output=True, text=True, timeout=8, check=False,
        )
        if result.returncode == 0:
            return (result.stdout.strip() or "No warning/error messages reported."), "dmesg"
        detail = (result.stderr or result.stdout or "dmesg was unavailable").strip()
    except (OSError, subprocess.SubprocessError) as error:
        detail = str(error)
    return f"Kernel diagnostics unavailable. journalctl: {journal_error}; dmesg: {detail}", "unavailable"
