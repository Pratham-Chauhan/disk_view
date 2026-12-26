"""Command-line entry point for Disk View."""

from __future__ import annotations

import argparse
from importlib.metadata import PackageNotFoundError, version


def _version() -> str:
    try:
        return version("disk_view")
    except PackageNotFoundError:
        return "0.3.0"


def build_parser() -> argparse.ArgumentParser:
    """Build the public command-line parser."""
    parser = argparse.ArgumentParser(
        prog="disk-view",
        description=(
            "Explore Linux block devices, partitions, filesystems, mount points "
            "and storage usage in an interactive terminal interface."
        ),
        epilog=(
            "Run disk-view with no arguments to open the interactive interface. "
            "Use the in-app keyboard shortcuts shown in the footer for navigation."
        ),
        formatter_class=argparse.ArgumentDefaultsHelpFormatter,
    )
    parser.add_argument(
        "-V", "--version",
        action="version",
        version=f"%(prog)s {_version()}",
        help="show the installed version and exit",
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    """Parse command-line arguments and launch the interactive application."""
    build_parser().parse_args(argv)
    # Keep help/version fast: do not initialise storage discovery or load Textual.
    from .disk_tui import DiskTuiApp

    DiskTuiApp().run()
    return 0
