# Disk View

An interactive disk and partition explorer for Linux, built with [Textual](https://github.com/Textualize/textual).

<!-- ![TUI Screenshot](app_screenshot.png) -->
<img src="app_screenshot.png" width="900">

## Development plan

The project roadmap, increments, milestones, and sprint plans are maintained in the [increments directory](increments/README.md).

## Features

- Mount / unmount partitions
- Visual disk usage bar for each partition
- Vim-style navigation (jkhl)
- Detailed info panel for every partition
- Toggle between used and free space views
- Hide small/system partitions (all / hide < 100 MB / hide < 1 GB)

## Installation

Requires **Python 3.10+**.

```bash
git clone https://github.com/Pratham-Chauhan/disk_view
cd disk_view
pip install .
```

Run it:

```bash
disk-view
```

For development:

```bash
pip install -e .
textual run disk_tui.py
```

## Requirements

The app needs a couple of system tools for full functionality:

- `smartmontools` (optional) - reads disk model family (e.g., `sudo apt install smartmontools`)
- `sudo` access for mount/unmount operations

## Usage

| Key | Action |
|-----|--------|
| `h` `j` `k` `l` | Navigate partitions |
| `i` | Show partition details |
| `m` / `M` | Mount / unmount selected partition |
| `u` | Toggle used / free space view |
| `p` | Cycle partition filter (all → <100 MB → <1 GB) |
| `r` | Refresh disks |
| `q` | Quit |


Contributions, suggestions, and feedback are always welcome!