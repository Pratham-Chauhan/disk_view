# INC-005 — Advanced and safe storage operations

**Status:** Complete — M4 passed  
**Depends on:** INC-001 / M0 and INC-002 / M1  
**Target milestone:** M4 — Controlled storage management

## Objective

Add useful operational actions only after inventory and state modelling are trustworthy. Every mutating action must be explicit, preconditioned, confirmed where consequential, and verified against observed system state.

## Implemented operation contracts

| Operation | Target / preconditions | Privilege and side effects | Verification |
|---|---|---|---|
| Mount | Freshly revalidated filesystem; supported type; `findmnt` available; target under a real mount root and either absent or an empty non-symlink directory; target not already mounted | Narrowly scoped sudo `mkdir --`/mount; no recursive `mkdir -p` | Refresh and confirm proposed target appears in observed mount table |
| Unmount | Freshly revalidated filesystem identity; `findmnt` available; current mount targets read from refreshed inventory | Narrowly scoped sudo umount; no force flag; busy targets fail visibly | Refresh and confirm all observed targets are gone |
| Power off removable disk | Freshly revalidated physical disk identified as removable or USB; `findmnt` and complete sysfs relationships available; no mounted or unresolved child/holder/backing layer | udisksctl power-off; polkit may prompt; device disconnects | Refresh inventory and confirm device identity/path disappeared |
| Copy identifiers | Selected inventory node | Terminal clipboard integration; no storage mutation | Clipboard receives device path and available UUID/PARTUUID/signature identifiers |
| Open mount point | Selected node has an existing mount target | xdg-open with argument vector, no shell; launches configured file handler | Target existence checked before launch; launch failure reported |
| Kernel diagnostics | Explicit user request | Read-only journalctl -k with dmesg fallback; no automatic sudo | Bounded output and explicit source/unavailable status |
| Device health | Selected physical disk; explicit H request | Existing opt-in SMART/NVMe query in background | Existing health model reports observed status/metrics; unknown is not healthy |

## Delivery record

Final verification: [GitHub Actions run 51924711063](https://github.com/zharia/disk_view/actions/runs/51924711063) passed on Python 3.10, 3.11, 3.12 and 3.13. Each job ran **66 tests** successfully.

### Sprint 1 — Operation framework and threat model — Complete
- Defined target, precondition, privilege, side-effect and verification contracts for every implemented operation.
- Added a reusable confirmation screen with explicit confirm/cancel paths.
- Mount, unmount and power-off remain unavailable until the exact target and consequence are displayed and confirmed.
- No operation uses a shell command string; commands are argument vectors.
- The application itself is not elevated. Existing mount operations use narrow sudo command invocations; removable power-off delegates authorisation to udisks2/polkit.

### Sprint 2 — Low-risk convenience operations — Implemented
- Copy selected device path and available filesystem UUID, PARTUUID and signature UUID to the terminal clipboard.
- Open the selected mount target with xdg-open after checking that it is an accessible directory.
- Display up to 80 kernel warning/error journal lines; fall back to warning/error-level dmesg when the journal is unavailable.
- Diagnostic collection is user-triggered, bounded by subprocess timeouts, and never automatically requests elevated privileges.

### Sprint 3 — Mount/eject and diagnostics — Implemented
- Mount confirmation identifies device path, filesystem type and proposed mount target. Before mutation, the operation refreshes identity and mount state, requires `findmnt`, rejects a symlink/non-directory/non-empty/already-mounted target, validates the mount-root path, and creates only the final directory level.
- Unmount confirmation enumerates all observed mount targets and warns that applications may receive I/O errors. Unmount is not forced.
- Existing mount/unmount operations continue to run in background workers and reconcile observed state.
- Safe power-off is restricted to physical disks marked removable or transported over USB.
- Power-off refreshes and revalidates device path/major:minor identity before checking preconditions. It requires `findmnt` and complete sysfs edge discovery, traverses children, holders and backing-device edges with cycle protection, and fails closed on unresolved graph edges or any mounted node. It then invokes udisksctl power-off, refreshes inventory, and only reports success when the device disappears.
- Existing SMART/NVMe telemetry remains explicit and asynchronous; no health query is triggered automatically.

### Sprint 4 — Maintenance integrations — Deferred behind separate approval
- No filesystem repair, formatting, wiping, partitioning, RAID/LVM mutation, encryption changes or automatic cleanup is enabled.
- These operations require a separately approved design, filesystem-specific preconditions, stronger target confirmation, and independent destructive-operation tests.

## Safety properties and limitations

- All actions are explicit; no mount, unmount, eject, diagnostic or health operation is triggered during inventory discovery.
- Mount and unmount commands are narrowly scoped; the application is not run as root.
- Unmount is not forced. Busy filesystems remain mounted and the observed state is reported.
- Eject is unavailable when removability/USB transport is not positively identified, `findmnt` is unavailable, sysfs relationship discovery is incomplete, any graph edge is unresolved, or any reachable node remains mounted.
- Eject success requires the selected device to disappear from the refreshed inventory; a zero exit code alone is insufficient.
- Clipboard support depends on terminal/host clipboard integration. A terminal without clipboard support may not expose copied text to the desktop.
- xdg-open requires a desktop file handler; it is naturally unavailable in some headless SSH sessions.
- Kernel logs may be restricted by system policy. The UI reports unavailable diagnostics rather than attempting privilege escalation.
- No automatic maintenance or destructive operation is implemented.

## Acceptance criteria

- [x] Each implemented action has documented target, risk, privilege and verification semantics.
- [x] Unsupported operations are unavailable rather than guessed.
- [x] Mount/unmount require explicit confirmation naming the exact target(s).
- [x] Mount/unmount success is reconciled against observed system state.
- [x] Copy/open/diagnostics are non-destructive and keyboard accessible.
- [x] Diagnostic commands are bounded and do not request sudo.
- [x] Safe eject requires removable/USB identity, no mounted descendants, explicit confirmation and post-action inventory verification.
- [x] Slow operations execute outside the UI thread.
- [x] Python 3.10–3.13 CI matrix passes on the implementation commit; 66 tests passed in each matrix job.

## Post-delivery hardening

- Mounting no longer uses `mkdir -p`. It revalidates the selected node after a fresh inventory read, requires mount-state visibility, and aborts if filesystem name/type/UUID changed after the confirmation screen. It validates the mount root, sanitises the target name, and rejects symlinks, non-directories, non-empty directories, and existing mount points.
- Unmounting now refreshes and revalidates the selected filesystem and obtains its current targets from the fresh inventory before issuing any `umount` command. If the current target set differs from the set shown in the confirmation screen, the operation aborts and requires renewed confirmation. Stale targets are not acted upon; unavailable inventory fails closed.
- Eject now revalidates the selected disk's stable ID, path and major:minor identity after refresh. It requires `findmnt` and successful sysfs discovery for both `slaves` and `holders`; graph traversal covers child, holder and backing-device edges, detects cycles, and refuses unresolved relationships.
- Added regression coverage for stale/disappeared selections, refresh failures, holder-only mounted layers, incomplete/unresolved graph edges, unavailable mount inventory, and mount-target collisions.
- CI now runs Ruff, builds wheel and source distributions, smoke-imports the wheel, and runs 93 regression tests per Python version.

## Explicitly out of scope

- Automatic repair or cleanup.
- Unattended destructive operations.
- Formatting, wiping, repartitioning or filesystem conversion.
- Encryption, RAID or LVM mutation.
- Replacing specialist administration tools for every storage stack.