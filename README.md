<div align="center">

# Disk View

### Understand your storage. Navigate it with precision.

**A visual, keyboard-driven Linux disk and partition explorer — right in your terminal.**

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

Better visibility is a modest but meaningful contribution to better computing: it helps people use existing storage more deliberately, diagnose problems sooner, and make informed decisions before taking action. Disk View is being developed with that practical purpose in mind.

## Features

### Available today

- **Structured storage inventory** — discover block-device topology with `lsblk`, retain layered nodes and unfamiliar device/filesystem types, and expose parent/backing relationships.
- **Filesystem and mount inventory** — reconcile filesystem identity with `blkid` and actual mount instances with `findmnt`.
- **Storage overview** — see top-level devices, storage-layer count, mount instances, largest top-level node capacity, and known health warnings.
- **Hierarchical topology explorer** — navigate disks, partitions, mapper layers and other block nodes while retaining parent/child context.
- **Filesystem capacity indicators** — see filesystem size, used capacity, available-to-user capacity and utilisation where the host exposes those measurements; contradictory values are flagged and suppressed rather than clamped into plausible figures.
- **Keyboard-first navigation** — move through the topology using Vim-style keys or the arrow keys.
- **Search and sorting** — filter by device name, path, filesystem, UUID, model or mount point; sort by name, capacity, mount point, filesystem type or health status.
- **Detailed storage inspection** — inspect identity, parent/backing relationships, transport, filesystem type/version, labels, UUIDs, mount targets and capacity semantics.
- **Optional device health** — request SMART or NVMe telemetry on demand for a selected physical disk; health is distinct from filesystem utilisation.
- **Guarded mount and unmount** — revalidate the selected filesystem and exact confirmed target set, require a trustworthy `findmnt` snapshot, reject symlink/non-directory/non-empty/already-mounted targets, and verify the resulting mount table.
- **Safe removable-device power-off** — refresh and verify disk identity, require complete sysfs relationship discovery and `findmnt`, traverse child/holder/backing edges with cycle protection, reject mounted or unresolved layers, and verify disappearance from refreshed inventory.
- **Operational convenience** — copy device/filesystem identifiers, open a mounted filesystem in the desktop file manager, and inspect recent kernel warnings/errors without automatically elevating privileges.
- **Responsive layout** — disk panels, partition cards and the detail pane adapt to terminal width; the full topology remains available as an alternate view.

### On the roadmap

The correctness, structured-inventory, storage-console and on-demand filesystem-usage capabilities are implemented. Planned work includes:

- Filesystem-specific maintenance integrations, subject to a separate safety and approval gate. On-demand directory-usage analysis is implemented in INC-004, not planned work.

See the [development roadmap](increments/ROADMAP.md) and [increment plans](increments/README.md) for the delivery sequence, milestones, sprint scopes, and acceptance criteria. INC-001 through INC-005 are complete; INC-006 restores and extends the original visual disk layout. The post-audit CI matrix passes 96 tests on each of Python 3.10–3.13, runs Ruff static checks, and builds and smoke-tests wheel/sdist distributions. See the [engineering audit](increments/AUDIT-INC-001-005.md) for the closure record and remaining environment limitations. Planned capabilities should not be mistaken for features already implemented.

## Installation

### Requirements

- Linux
- Python 3.10 or later
- `lsblk` from util-linux (required); `findmnt` is required for mount-state verification and guarded mount/unmount/eject; `blkid` is an optional identity enrichment
- The Python dependencies declared in `pyproject.toml`

The application currently uses:

- Linux `lsblk`, `findmnt`, and `blkid` from util-linux for read-only storage discovery.
- Optional `smartctl` and `nvme` command-line utilities for on-demand health data; neither is required for normal inventory.
- [Textual](https://textual.textualize.io/) for the terminal user interface.
- [Pydantic](https://docs.pydantic.dev/) for data models.

Basic inspection is intended to run as an ordinary user. Mounting and unmounting generally require appropriate system privileges; removable-device power-off uses `udisksctl` and the host's polkit policy. Disk View asks for confirmation before consequential operations, requires fresh inventory before mutation, and verifies the observed state afterwards. Health telemetry is explicitly requested from the interface and is not part of mandatory discovery. Base inventory does not invoke `smartctl` or request elevated privileges.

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
| `v` | Switch between visual disk layout and storage topology |\n| `j` / `↓` | Select the next partition / layer in visual mode, or move to the next topology node |
| `k` / `↑` | Select the previous partition / layer in visual mode, or move to the previous topology node |
| `h` / `←` | Collapse the selected node or move to its parent |
| `l` / `→` | Expand the selected node or move to a child |
| `Enter` | Select the highlighted node |
| `Space` | Expand or collapse the highlighted node |
| `/` | Focus the search field |
| `s` | Focus the sort selector |
| `H` | Request optional SMART / NVMe health for a physical disk |
| `m` | Mount the selected filesystem-bearing node |
| `M` | Unmount the selected filesystem-bearing node |
| `r` | Refresh the storage inventory |
| `p` | Expand or collapse all top-level branches |
| `i` | Focus the selected-node details panel |
| `u` | Open filesystem usage analysis for the selected mounted node |
| `c` | Copy selected device and filesystem identifiers |
| `o` | Open the selected mount point in the desktop file manager |
| `d` | View recent kernel warnings and errors |
| `e` | Request guarded power-off of a removable/USB disk |
| `q` | Quit |

The visual layout and topology reflect the devices and filesystems detected by the host system. Search and sorting change only the displayed view, not the underlying inventory. In visual mode, `j` and `k` move the selection between displayed partition/layer cards; the detail panel follows the selection. Capacity bars are shown only when filesystem measurements are internally consistent and within range. Search and sorting apply to both views. Press `u` on a mounted filesystem node to launch a read-only directory scan. The usage view reports apparent and allocated sizes separately, skips nested mounts and symlinks, and supports `c` to cancel, `r` to rescan, and `Esc` to return.

## Safety and operational notes

Disk View is a storage inspection tool with basic mount-management functionality. Mounting and unmounting change system state and may require elevated privileges.

- Review the selected device and partition before invoking a mount operation.
- Do not run the entire application as root merely to inspect storage.
- Avoid experimenting with mount or unmount operations on filesystems that are in active use.
- Disk View is not currently a partition editor, formatter, filesystem repair utility, backup tool, or substitute for specialist storage administration software.
- Always maintain independent backups of data that matters.

Inventory collection is read-only and does not require elevated privileges. Mount, unmount and removable-device power-off remain explicit state-changing operations; review each confirmation carefully and use established system tools for critical storage-management tasks.

## Development

Disk View is developed incrementally, with correctness and trustworthy inventory as completed foundations.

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
- [Engineering audit of INC-001 through INC-005](increments/AUDIT-INC-001-005.md)
- [Completed: INC-001 — Correctness and reliability](increments/INC-001-correctness.md)  
[Completed: INC-002 — Storage topology and intelligence](increments/INC-002-storage-model.md)  
[Completed: INC-003 — TUI interaction and storage overview](increments/INC-003-interaction.md)  
[Completed: INC-004 — Filesystem usage analysis](increments/INC-004-usage-analysis.md)  
[Completed: INC-005 — Advanced and safe operations](increments/INC-005-advanced-operations.md)

### Running the tests

The regression suite uses Python's standard library and mocks system-command boundaries; it does not mount, unmount, or power off real devices. CI additionally runs Ruff and builds/import-tests both wheel and source distributions:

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


## Command-line help and manual

Disk View provides standard command-line help and version reporting:

```bash
disk-view --help
disk-view --version
```

You can also launch it as a Python module with `python -m disk_view`. After installation, the section 1 manual page is available as `man disk-view` where the installer places packaged manual pages. See the [command-line reference](docs/CLI.md) for invocation details and the manual-page installation note.
