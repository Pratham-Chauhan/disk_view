# INC-002 — Storage topology and intelligence

**Status:** Complete — M1 passed  
**Depends on:** INC-001 / M0  
**Target milestone:** M1 — Trustworthy storage inventory

## Objective

Replace the narrow disk/partition view with a faithful, layered inventory of Linux storage. Make device identity, relationships, filesystem metadata, mount instances, and optional hardware health discoverable without privileged access for ordinary inspection.

## Scope

- Distinguish physical devices, partitions, loop devices, device-mapper nodes, logical volumes, RAID devices, encrypted mappings, filesystems, and mount instances.
- Represent parent/child and backing-device relationships. Do not flatten LVM, RAID, LUKS, multipath, or device-mapper structures into misleading independent disks.
- Use structured lsblk JSON (or a comparably structured interface) as a primary topology source; use findmnt for mount state and blkid for filesystem identity/type/UUID where available.
- Preserve unknown and unsupported device/filesystem types in inventory. Label them unknown or unsupported rather than silently omitting them.
- Expand the device-type model beyond a closed HDD/SSD/NVMe/loop list.
- Separate inventory acquisition from optional SMART/NVMe health, model, serial, and transport enrichment.
- Detect optional tools and capabilities at runtime. Missing smartctl, nvme, or permissions must degrade gracefully.
- Report health metrics according to device class. SATA SMART attributes are not interchangeable with NVMe percentage-used or media errors.
- Keep inventory operations read-only.

## Sprints

### Sprint 1 — Structured inventory source

**Deliverables**
- [x] Structured lsblk parser with explicit columns, byte sizes, JSON tree/merge, and compatibility fallbacks.
- [x] Fixtures covering SATA, NVMe, USB, loop, mapper/crypt, LVM, RAID, nested partitions, and unfamiliar node/filesystem types.
- [x] Stable major:minor identity with device-path fallback; merged duplicate nodes are deduplicated.

**Acceptance criteria**
- [x] Nested relationships survive parsing.
- [x] Unknown types remain visible.
- [x] Malformed or partial output is reported without crashing.

### Sprint 2 — Filesystem and mount reconciliation

**Deliverables**
- [x] Read-only findmnt and blkid adapters with optional-tool degradation.
- [x] Separate FilesystemInfo and MountInstance records; multi-source filesystems and multiple mount targets are retained.
- [x] Reconcile mount sources by device path, kernel name, or filesystem UUID.

**Acceptance criteria**
- [x] Source device, filesystem identity, and mount target are distinct.
- [x] Multiple mount targets are represented.
- [x] Missing tools and permission limits are explicit.

### Sprint 3 — Optional device health

**Deliverables**
- [x] Add opt-in read-only smartctl and nvme-cli collection, scheduled through a bounded worker pool.
- [x] Define NVMe endurance/error/temperature metrics separately from ATA SMART attributes; retain source and meaning per metric.
- [x] Keep health out of base discovery and expose asynchronous request_health futures.

**Acceptance criteria**
- [x] Base inventory remains available without health tools.
- [x] Metrics are labelled with source and semantics.
- [x] Unavailable is never reported as healthy.

### Sprint 4 — M1 integration and verification

**Deliverables**
- [x] Keep the current TUI compatible with layered nodes and expose node identity, parent/backing/holder edges, transport, and filesystem version in details.
- [x] Add fixture-driven tests for parser, adapters, relationships, fallback paths, health, and mount reconciliation.
- [x] Document Linux utility requirements, inventory semantics, optional health tools, and current UI limits.

**Acceptance criteria**
- [x] No supported device disappears because its type or filesystem is unfamiliar.
- [x] Topology and mount relationships are inspectable.
- [x] Discovery performs no privileged mutation.

## Implementation record

### Storage model and discovery

- Replaced `diskinfo` discovery with `lsblk --json --bytes --all --tree --merge`. Explicit output columns are used; older util-linux versions fall back to a reduced column set and, if necessary, retry without `--merge`.
- Device identity uses major:minor when available and the canonical device path otherwise. Duplicate appearances in merged trees are deduplicated.
- The graph retains node type, size, model/vendor/serial, transport, rotational/removable/read-only flags, filesystem/partition signatures, and explicit parent/child relationships. Filesystem UUIDs are distinct from container/signature UUIDs (LUKS, LVM PV, RAID member, swap). Sysfs slave/holder edges supplement the display tree for layered and N:M relationships.
- Unknown device classes and filesystem signatures remain visible. Known container signatures (LUKS, LVM PV, MD RAID members, swap) are not misrepresented as mounted filesystems.
- `blkid --output export` fills missing filesystem and partition identity without overwriting populated lsblk fields. `findmnt --json --list` provides mount instances with source(s), target, type, UUID, and options. Multi-source mount instances are reconciled to every backing block node.
- Filesystem identity is grouped independently from backing block nodes. Multi-source filesystems and multiple mount instances are preserved; `statvfs` supplies live mounted capacity where available.
- Normal discovery requires no `sudo` and does not invoke SMART utilities. Missing optional `blkid` or `findmnt` degrades gracefully and is exposed through capability flags and warnings; missing or malformed `lsblk` reports an error and retains the last known-good snapshot.

### Optional device health

- `request_health(node_id)` returns a Future so callers can request health outside the UI thread. It is never invoked by ordinary inventory refresh.
- NVMe health is collected with `nvme smart-log` when available; otherwise `smartctl` JSON is used where supported. ATA SMART and NVMe metrics retain distinct semantics, source, units, and descriptions.
- Missing tools, inaccessible devices, or absent health data are represented as unavailable/unknown, never healthy. Partial NVMe telemetry without its critical-warning field remains unknown; SMART non-zero warning exit codes are not silently labelled healthy.
- The existing TUI detail screen exposes storage-layer identity and relationships. Manual inventory refresh now runs in a Textual thread worker and restores selection after completion. Mount/unmount results remain unverified if a subsequent inventory refresh fails; the prior observed state is preserved.

### Verification

- Regression suite: **44 tests passed**, including Linux read-only inventory discovery, empty-inventory TUI behaviour, and background refresh execution.
- GitHub Actions: [run 51921077648](https://github.com/zharia/disk_view/actions/runs/51921077648) passed on Python 3.10, 3.11, 3.12, and 3.13; dependency installation, compileall, and full unittest suite.
- No mount, unmount, format, repair, or other storage mutation was performed by tests.

### Known limitations

- The model preserves topology as reported by lsblk and supplements it with sysfs slave/holder edges; it does not administer LVM, RAID, encryption, multipath, or ZFS.
- The current TUI presents descendants in the existing partition grid and exposes relationships in the details view. A dedicated hierarchical topology explorer and summary overview belong to INC-003.
- Health collection is an API capability, not yet a visible TUI workflow. Health history, background polling, and richer per-controller interpretation are deferred.
- Inventory is a snapshot refreshed on demand, not a live device-event monitor.
- Mount instances reflect the current process mount namespace.

## Explicitly out of scope

- Directory scanning and capacity analysis.
- Repartitioning, formatting, repair, encryption changes, or RAID/LVM administration.
- A hardware telemetry history service.
