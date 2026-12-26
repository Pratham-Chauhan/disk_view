# INC-001 — Correctness and reliability

**Status:** Complete  
**Priority:** First  
**Target milestone:** M0 — Baseline correctness

## Objective

Make the existing application trustworthy before adding capabilities. Correct size accounting, device navigation, filtering, refresh behaviour, mount-state handling, discovery latency, and terminal output. Establish a testable boundary around system calls.

## Scope and workstreams

### A — Capacity semantics and units

- Separate block-device/partition capacity from filesystem capacity.
- Never calculate filesystem used bytes as partition size minus filesystem free bytes.
- Model filesystem total, available-to-unprivileged-user, and free bytes distinctly where exposed. Reserved blocks and metadata can make these values differ.
- Calculate filesystem used bytes from filesystem total minus filesystem free only when both values describe the same filesystem measurement.
- Use explicit byte units. Remove unconditional multiplication by 512 unless the source API explicitly guarantees 512-byte sectors; otherwise obtain the correct logical sector size or consume byte-valued output.
- Define safe behaviour for unknown, zero, or unavailable values; percentages must not divide by zero or fabricate values.

### B — Navigation, filtering, and refresh

- Guard navigation when there are no block devices or visible partitions.
- Correct partition-filter thresholds and align implementation, labels, help, and README. Current code and comments disagree on the small-partition threshold.
- Handle a selected partition disappearing or becoming hidden.
- After refresh, reconcile selection by stable identity where possible; otherwise choose a valid deterministic fallback.
- Keep the UI usable when inventory is empty or devices appear/disappear during refresh.

### C — Mount lifecycle and state truth

- Treat operating-system mount information as authoritative; a requested operation is not proof of success.
- Distinguish a source device from one or more mount targets. Do not assume unmounting by partition path describes every arrangement.
- Re-query mount state after an operation and update the UI from observed state.
- Never forcibly clear mount state while the system still reports a mount.
- Offer mount actions only for eligible filesystem-bearing devices; represent unsupported, encrypted, swap, and non-filesystem devices distinctly as inventory support grows.
- Surface permission failures, missing commands, timeouts, and busy/already-mounted conditions.

### D — Discovery latency and subprocess hygiene

- Remove SMART model-family probing from mandatory synchronous discovery.
- Treat SMART/model metadata as optional enrichment; it must not block basic inventory or prompt for sudo.
- Handle missing executables, OS errors, malformed output, non-zero exits, and timeouts.
- Route diagnostics through Textual notifications/logging rather than print calls while the TUI is active.
- Centralise command execution enough to make calls mockable and apply consistent timeout/error handling.

### E — Tests and documentation

- Test capacity calculations, byte conversion, zero/unknown values, filter boundaries, empty navigation, selection reconciliation, and mount-state reconciliation.
- Use fake command output and mocks; unit tests must not invoke sudo or mutate host storage.
- Add regression tests for every corrected defect.
- Reconcile README key bindings, filter descriptions, install instructions, and optional system dependencies with actual behaviour.
- Record known limitations explicitly.

## Sprints

### Sprint 1 — Establish domain correctness

**Deliverables**
- [x] Implement unambiguous capacity fields and derived values.
- [x] Verify and document the diskinfo 512-byte-block contract; centralise conversion.
- [x] Correct the HIDE_EXTRA threshold to 100 MiB and align the binding label.
- [x] Add normal, zero, unknown, reserved-space, and capacity-basis regression tests.

**Acceptance criteria**
- No calculation subtracts filesystem free bytes from partition capacity.
- Every displayed capacity/percentage uses a consistent measurement basis.
- No hard-coded 512-byte conversion remains without an explicit, tested source guarantee.
- Filter code, labels, and documentation agree exactly.
- Tests cover zero denominators and unavailable measurements.

### Sprint 2 — Make navigation and refresh total

**Deliverables**
- [x] Guard empty device/partition collections and missing selection paths.
- [x] Reconcile selection by partition path after refresh and choose a visible fallback.
- [x] Re-query inventory after mount/unmount and make stale/missing selection actions harmless.
- [x] Remove active diagnostic prints from TUI paths.

**Acceptance criteria**
- Empty inventory does not raise during startup, navigation, refresh, or quit.
- Every navigation action selects a valid item or is a harmless no-op with appropriate feedback.
- Refresh cannot leave stale selection that crashes a later action.
- No application diagnostic corrupts the Textual display.

### Sprint 3 — Make mount state authoritative

**Deliverables**
- [x] Use findmnt-derived mount targets and unmount by target, including nested/multiple targets in deepest-first order.
- [x] Re-query partition state after successful and failed mount/unmount attempts.
- [x] Preserve observed mounts and report remaining targets or command errors.
- [x] Centralise privileged command execution with bounded timeouts and common error reporting.

**Acceptance criteria**
- UI state derives from system state after an operation, not optimistic local mutation.
- Multiple mount targets and source/target distinctions are not collapsed into a false single state.
- Failed operations do not erase observed mount data.
- Tests mock success, failure, timeout, missing command, permission denial, and busy-device cases.
- No unit test performs a real mount or unmount.

### Sprint 4 — Decouple enrichment and close M0

**Deliverables**
- [x] Remove SMART probing from base discovery; no sudo or smartctl call is made during inventory refresh.
- [x] Retain model-family probing only as an explicit optional helper; it is not invoked by discovery.
- [x] Add isolated regression tests and update usage/prerequisite documentation.
- [x] Record implementation and verification limits below.

**Acceptance criteria**
- Basic inventory completes without smartmontools and without sudo prompting.
- Slow or failed optional enrichment does not block navigation or hide discovered devices.
- All INC-001 regression tests pass.
- README accurately describes behaviour and prerequisites.
- M0 is marked complete only after the full acceptance set is verified.

## Explicitly out of scope

- New dashboard or visual redesign.
- Full LVM/RAID/LUKS/ZFS/Btrfs topology support.
- Directory-usage scanning.
- New destructive or maintenance operations.
- Broad dependency replacement or wholesale architecture rewrite.

## Completion record

### Implemented

- Filesystem capacity, free blocks, and unprivileged available bytes are distinct fields. Used bytes and percentages are derived only from filesystem total and filesystem free blocks; partition capacity is never mixed into that calculation.
- At the time of INC-001, the diskinfo API contract was checked: its disk and partition sizes were returned in 512-byte blocks. INC-002 subsequently replaced diskinfo discovery with `lsblk --bytes`; the legacy conversion helper and dependency have now been removed.
- Filesystem accounting uses `statvfs` at an observed mount target to obtain `f_blocks`, `f_bfree`, and `f_bavail`. If those measurements are unavailable, usage is shown as unavailable rather than fabricated.
- Filesystem discovery no longer filters out unrecognised types. The closed `BlockDevice.type` literal was removed so unfamiliar device classes do not fail model validation.
- Mount targets are discovered with `findmnt`; mount/unmount results are reconciled against observed state. Multiple mount targets are handled individually.
- Base discovery no longer calls `sudo smartctl`; SMART enrichment is not a prerequisite for the inventory.
- Empty navigation, stale selections, hidden selections, and refresh reconciliation are guarded. Unknown usage bars are suppressed.
- Active TUI diagnostics no longer write directly to stdout.

### Regression coverage

The new `tests/test_correctness.py` covers filesystem-versus-partition accounting, reserved space, zero and unknown values, block-unit conversion, multiple and nested mount targets, missing `findmnt`, escaped mount-path decoding, verified mount success, unobserved mount success, permission errors, timeout/missing-command handling, multi-target unmount, busy-target failure, unsupported swap mounting, base discovery without SMART enrichment, read-only host inventory discovery, and empty-inventory TUI startup/navigation/refresh.

### Verification record

- **Local command:** `python -m unittest discover -s tests -v`
- **Local harness:** 17 domain regression cases passed using a minimal `diskinfo` import stub because the local execution environment lacked `diskinfo` and `textual`.
- **GitHub Actions:** [run 51919496333](https://github.com/zharia/disk_view/actions/runs/51919496333) passed on Ubuntu for Python 3.10, 3.11, 3.12, and 3.13. Each matrix job installed the declared project dependencies, compiled the application and tests, and passed all 19 tests, including the read-only host inventory smoke test and empty-inventory Textual test.
- **Environment limitation:** no real mount or unmount was performed; those operations are deliberately exercised only through mocked subprocess boundaries. The GitHub Actions Linux smoke test exercised real read-only device discovery and mount-table inspection.

### Post-delivery capacity hardening

- Contradictory filesystem measurements are no longer clamped into plausible values. Negative totals/used/free/available values, free capacity above total, available capacity above free, and used capacity above total are marked unavailable with a diagnostic.
- Derived used/free percentages are suppressed when the underlying measurements are inconsistent.
- The device detail pane explicitly displays capacity validation status and suppresses impossible utilisation percentages.
- Regression cases cover contradictory free/available values and source measurements where used bytes exceed total bytes.

### M0 result

**M0 passed.** Implementation, mocked failure-path coverage, empty-inventory TUI coverage, real read-only Linux inventory discovery, dependency installation, and the Python 3.10–3.13 CI matrix are complete. Mount and unmount mutations remain mocked by design; no host storage was changed during verification.

### Known limitations

- `findmnt` and `statvfs` are Linux system interfaces and require a functioning host mount namespace.
- When a filesystem is not mounted, filesystem capacity/usage is intentionally unknown; partition capacity remains separately available.
- Model-family SMART enrichment is currently absent from the default UI and discovery path. A later optional health-enrichment increment can add it without blocking inventory.
- The current model exposes the first mount target as the legacy `mount_point` field while retaining the complete `mount_points` collection.
- No full topology support for LVM, RAID, LUKS, ZFS, or other layered storage is claimed by this increment.
