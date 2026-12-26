# INC-002 — Storage topology and intelligence

**Status:** Planned  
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
- [ ] Structured lsblk parser.
- [ ] Fixtures covering SATA, NVMe, USB, loop, mapper, LVM, RAID, and nested partitions.
- [ ] Stable device identity strategy.

**Acceptance criteria**
- Nested relationships survive parsing.
- Unknown types remain visible.
- Malformed or partial output is reported without crashing.

### Sprint 2 — Filesystem and mount reconciliation

**Deliverables**
- [ ] findmnt and blkid adapters.
- [ ] Explicit filesystem and mount-instance records.
- [ ] Reconciliation between block topology and mounted filesystems.

**Acceptance criteria**
- Source device, filesystem identity, and mount target are distinct.
- Multiple mount targets are represented.
- Missing tools and permission limits are explicit.

### Sprint 3 — Optional device health

**Deliverables**
- [ ] Optional SMART/NVMe capability detection and read-only health collection.
- [ ] Per-device-class metric definitions.
- [ ] Non-blocking enrichment lifecycle.

**Acceptance criteria**
- Base inventory remains available without health tools.
- Metrics are labelled with source and semantics.
- Unavailable is never reported as healthy.

### Sprint 4 — M1 integration and verification

**Deliverables**
- [ ] Integrate richer model with current screens.
- [ ] Inventory fixtures and adapter tests.
- [ ] Document supported and partially supported topology.

**Acceptance criteria**
- No supported device disappears because its type or filesystem is unfamiliar.
- Topology and mount relationships are inspectable.
- Discovery performs no privileged mutation.

## Explicitly out of scope

- Directory scanning and capacity analysis.
- Repartitioning, formatting, repair, encryption changes, or RAID/LVM administration.
- A hardware telemetry history service.
