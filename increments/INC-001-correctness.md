# INC-001 — Correctness and reliability

**Status:** Planned  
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
- [ ] Implement unambiguous capacity fields and derived values.
- [ ] Correct sector/byte conversion assumptions.
- [ ] Correct the filter threshold mismatch.
- [ ] Add tests for normal, zero, unknown, reserved-space, and boundary cases.

**Acceptance criteria**
- No calculation subtracts filesystem free bytes from partition capacity.
- Every displayed capacity/percentage uses a consistent measurement basis.
- No hard-coded 512-byte conversion remains without an explicit, tested source guarantee.
- Filter code, labels, and documentation agree exactly.
- Tests cover zero denominators and unavailable measurements.

### Sprint 2 — Make navigation and refresh total

**Deliverables**
- [ ] Guard empty device/partition collections.
- [ ] Reconcile selection after refresh and filtering.
- [ ] Handle devices and partitions disappearing between selection and action.
- [ ] Remove direct terminal print calls from application interaction paths.

**Acceptance criteria**
- Empty inventory does not raise during startup, navigation, refresh, or quit.
- Every navigation action selects a valid item or is a harmless no-op with appropriate feedback.
- Refresh cannot leave stale selection that crashes a later action.
- No application diagnostic corrupts the Textual display.

### Sprint 3 — Make mount state authoritative

**Deliverables**
- [ ] Rework mount/unmount around observed mount targets.
- [ ] Re-query system mount state after attempted operations.
- [ ] Preserve truthful state on command failure or partial success.
- [ ] Introduce consistent subprocess error handling and timeouts.

**Acceptance criteria**
- UI state derives from system state after an operation, not optimistic local mutation.
- Multiple mount targets and source/target distinctions are not collapsed into a false single state.
- Failed operations do not erase observed mount data.
- Tests mock success, failure, timeout, missing command, permission denial, and busy-device cases.
- No unit test performs a real mount or unmount.

### Sprint 4 — Decouple enrichment and close M0

**Deliverables**
- [ ] Remove synchronous SMART probing from base discovery.
- [ ] Make optional metadata enrichment non-blocking and permission-aware.
- [ ] Add regression coverage and update user/developer documentation.
- [ ] Record an M0 verification report in this directory.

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

- **Implementation commits:** pending
- **Tests and commands run:** pending
- **M0 result:** pending
- **Known limitations:** pending
