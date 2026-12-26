<div align="center">

# Disk View

### Understand your storage. Navigate it with precision.

**A lightweight, keyboard-driven Linux disk and partition explorer — right in your terminal.**

[![Python](https://img.shields.io/badge/Python-3.10%2B-3776AB?logo=python&logoColor=white)](https://www.python.org/)
[![Textual](https://img.shields.io/badge/Terminal_UI-Textual-5B8DEF)](https://textual.textualize.io/)
[![Platform](https://img.shields.io/badge/Platform-Linux-FCC624?logo=linux&logoColor=black)](https://www.kernel.org/)

</div>

---

Disk View brings essential disk and partition information into a compact, interactive terminal interface. Instead of piecing together the output of several command-line utilities, you can inspect detected storage devices, navigate their partitions, understand mounted filesystem usage, and perform basic mount operations from one place.

It is designed for people who work close to their systems: Linux desktop users, developers, administrators, and anyone who would rather see the shape of their storage than guess at it. Its keyboard-first interface is equally at home on a local machine or an SSH session.

The ambition is straightforward: make storage easier to understand, easier to inspect, and harder to manage by accident.

<p align="center">
  <img src="app_screenshot.png" alt="Disk View terminal interface showing detected storage devices, partition usage bars and keyboard-driven navigation" width="900">
</p>

## Why Disk View?

Storage is foundational infrastructure, yet understanding its state often requires moving between tools, remembering device names, and mentally assembling a picture from disconnected outputs. That friction wastes time and makes it easier to overlook a full filesystem, an unexpected mount, or a device whose identity is unclear.

Disk View aims to make that picture immediate.

- **Less guesswork:** see disks and their partitions together, with visual usage indicators.
- **Faster diagnosis:** inspect filesystem details and mount points without repeatedly switching tools.
- **A more approachable terminal:** make useful storage information accessible through a navigable interface rather than requiring users to memorise command syntax.
- **A lighter operational footprint:** keep the experience terminal-native, suitable for remote administration and systems where a full graphical disk utility is unnecessary.
- **Optional hardware diagnostics:** request SMART or NVMe health data separately, without making health utilities or elevated privileges prerequisites for inventory.

Better visibility is a modest but meaningful contribution to better computing: it helps people use existing storage more deliberately, diagnose problems sooner, and make informed decisions before taking action. Disk View is being developed with that practical purpose in mind.

## Features

### Available today

- **Structured storage inventory** — discover block-device topology with `lsblk`, retain layered nodes and unfamiliar device/filesystem types, and expose parent/backing relationships.
- **Filesystem and mount inventory** — reconcile filesystem identity with `blkid` and actual mount instances with `findmnt`.
- **Disk and partition overview** — display detected block devices and their partitions.
- **Visual capacity indicators** — show partition usage with compact bars.
- **Keyboard-first navigation** — move through devices and partitions using Vim-style keys or the arrow keys.
- **Partition and layer details** — inspect device identity, parent/backing relationships, transport, filesystem type/version, labels, UUIDs, capacity, and mount points.
- **Mount and unmount** — invoke basic mount and unmount operations for selected partitions.
- **Usage display toggle** — switch the partition summary between used-space and free-space views.
- **Partition filtering** — cycle through visibility modes to reduce clutter from smaller partitions.
- **Responsive layout** — adjust the partition grid to the available terminal width.

### On the roadmap

The baseline correctness work and structured Linux storage inventory are implemented. Disk View discovers block topology with lsblk, reconciles mount instances with findmnt, and enriches filesystem identity with blkid.

Planned work includes:

- Correct filesystem capacity accounting and robust handling of unusual or empty device inventories.
- More reliable mount-state discovery and refresh behaviour.
- A more comprehensive TUI overview and topology explorer.
- Optional SMART and NVMe health information.
- A clearer storage overview and detail explorer.
- On-demand directory usage analysis to find where filesystem space is being consumed.
- Carefully guarded storage operations with explicit confirmation and verified outcomes.

See the [development roadmap](increments/ROADMAP.md) and [increment plans](increments/README.md) for the delivery sequence, milestones, sprint scopes, and acceptance criteria. The baseline correctness increment is complete; the next planned stage is a more faithful model of the Linux storage stack. Planned capabilities should not be mistaken for features already implemented.

## Installation

### Requirements

- Linux
- Python 3.10 or later
- `findmnt` from util-linux for mount-target discovery
- The Python dependencies declared in `pyproject.toml`

The application currently uses:

- Linux `lsblk`, `findmnt`, and `blkid` from util-linux for read-only storage discovery.
- Optional `smartctl` and `nvme` command-line utilities for on-demand device health data.
- [Textual](https://textual.textualize.io/) for the terminal user interface.
- [Pydantic](https://docs.pydantic.dev/) for data models.

Basic inspection is intended to run as an ordinary user. Mounting and unmounting generally require appropriate system privileges. SMART model-family enrichment is not part of mandatory discovery. Base inventory does not invoke `smartctl` or request elevated privileges.

### Install from source

Clone this repository and install it into a virtual environment:

```bash
git clone https://github.com/zharia/disk_view.git
cd disk_view

python -m venv .venv
source .venv/bin/activate

python -m pip install --upgrade pip
python -m pip install .
```

Start Disk View:

```bash
disk-view
```

For development, install the project in editable mode:

```bash
python -m pip install -e .
```

## Usage

Launch the application with:

```bash
disk-view
```

### Keyboard controls

| Key | Action |
|:---:|---|
| `j` / `↓` | Move to the next block device |
| `k` / `↑` | Move to the previous block device |
| `h` / `←` | Move to the previous partition |
| `l` / `→` | Move to the next partition |
| `i` | Show details for the selected partition |
| `m` | Mount the selected partition |
| `M` | Unmount the selected partition |
| `u` | Toggle used-space / free-space display |
| `p` | Cycle visibility: all, hide partitions smaller than 100 MiB, hide partitions up to 1 GiB |
| `r` | Refresh the device inventory |
| `q` | Quit |

The exact set of visible partitions depends on the devices and filesystems detected by the host system.

## Safety and operational notes

Disk View is a storage inspection tool with basic mount-management functionality. Mounting and unmounting change system state and may require elevated privileges.

- Review the selected device and partition before invoking a mount operation.
- Do not run the entire application as root merely to inspect storage.
- Avoid experimenting with mount or unmount operations on filesystems that are in active use.
- Disk View is not currently a partition editor, formatter, filesystem repair utility, backup tool, or substitute for specialist storage administration software.
- Always maintain independent backups of data that matters.

The project roadmap prioritises accurate state reporting and safe operation. Until those improvements are implemented and verified, use established system tools for critical storage-management tasks.

## Development

Disk View is being developed incrementally, with correctness as the first gate.

| Increment | Focus |
|---|---|
| **INC-001** | Correctness and reliability of existing behaviour |
| **INC-002** | Storage topology and device/filesystem intelligence |
| **INC-003** | TUI interaction and storage overview |
| **INC-004** | Filesystem usage analysis |
| **INC-005** | Advanced and safe storage operations |

Each increment is divided into sprints with deliverables and testable acceptance criteria.

- [Development plan and status](increments/README.md)
- [Full roadmap and milestones](increments/ROADMAP.md)
- [Completed: INC-001 — Correctness and reliability](increments/INC-001-correctness.md)  
[Current priority: INC-002 — Storage topology and intelligence](increments/INC-002-storage-model.md)

### Running the tests

The regression suite uses Python's standard library and mocks system-command boundaries; it does not mount or unmount real devices:

```bash
python -m unittest discover -s tests -v
```

### Development principles

- Correctness before feature expansion.
- Read-only inspection by default.
- Clear distinction between observed system state and requested actions.
- Graceful handling of missing tools, permissions, and changing devices.
- Tests that do not require real disks, root privileges, or destructive host operations.
- A lightweight, keyboard-first terminal experience.

## Contributing

Ideas, bug reports, and improvements are welcome.

Before undertaking substantial work:

1. Read the [roadmap](increments/ROADMAP.md) to understand the intended direction.
2. Check the relevant increment for scope and acceptance criteria.
3. Keep changes focused and include tests for corrected behaviour.
4. Update documentation when user-visible behaviour or requirements change.

When reporting a bug, include where possible:

- Linux distribution and kernel version.
- Python version.
- Disk View version.
- The command used to launch the application.
- Relevant terminal output or a screenshot.
- A description of what you expected and what happened instead.

Please do not include sensitive device identifiers, serial numbers, or filesystem details in public reports unless you are comfortable sharing them.

## Project lineage

Disk View is maintained in this repository as a fork of [Pratham-Chauhan/disk_view](https://github.com/Pratham-Chauhan/disk_view). The upstream project established the original Textual-based disk and partition interface; this repository continues that work with a documented programme of reliability, storage-model, and usability improvements.

## Licence

No `LICENSE` file is currently present in this repository. Until a licence is added, do not assume that the project is available for redistribution, modification, or other reuse beyond the permissions granted by GitHub's hosting terms.

---

<div align="center">

**Know what is attached. Know where the space goes. Make informed decisions.**

</div>
