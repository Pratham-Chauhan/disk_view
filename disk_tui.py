import argparse

from disk_view.disk_tui import DiskTuiApp, main

if __name__ == "__main__":
    parser = argparse.ArgumentParser(
        prog="disk-view",
        description="A Textual-based TUI for viewing and mounting disk partitions",
    )
    version = '0.2.1'
    parser.add_argument(
        "-v",
        "--version",
        action="version",
        version=f"%(prog)s {version}",
        help="show version and exit",
    )
    parser.parse_args()

    main()