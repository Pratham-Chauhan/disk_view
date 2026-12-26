# Command-line reference

Disk View is an interactive terminal application. Its command-line interface is intentionally small: launch the interface, inspect the built-in help, or print the installed version.

## Commands

| Invocation | Behaviour |
|---|---|
| `disk-view` | Launch the interactive storage explorer |
| `disk-view --help` | Show command-line help and exit |
| `disk-view -h` | Short form of `--help` |
| `disk-view --version` | Print the installed version and exit |
| `disk-view -V` | Short form of `--version` |
| `python -m disk_view` | Launch the same interactive application |
| `python -m disk_view --help` | Show command-line help and exit |

The application does not currently accept device paths or perform storage mutations through command-line flags. Mount, unmount and power-off operations are deliberately initiated from the interactive interface, where the selected device and confirmation can be reviewed.

## Manual page

After installing the package, consult the manual with:

```sh
man disk-view
```

The section 1 manual page documents invocation, options, interactive keyboard shortcuts, runtime requirements and safety boundaries. The page is included in the Python distribution under `share/man/man1/disk-view.1`; whether it is installed into the system manual directory depends on the installer or operating-system package used.

## Runtime requirements

- Linux and Python 3.10 or later.
- `lsblk` from util-linux for block-device discovery.
- `findmnt` for mount-state verification and guarded mount/unmount/power-off.
- `blkid` for optional filesystem identity enrichment.
- Optional `smartctl` and `nvme` utilities for on-demand device health data.

See the [README](../README.md) for installation, operational safety and the interactive key reference.
