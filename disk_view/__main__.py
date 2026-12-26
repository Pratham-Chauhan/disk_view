"""Allow Disk View to be launched with python -m disk_view."""

from .cli import main

if __name__ == "__main__":
    raise SystemExit(main())
