# INC-004 — Filesystem usage analysis

**Status:** Planned  
**Depends on:** INC-002 / M1; preferably INC-003 / M2  
**Target milestone:** M3 — Actionable capacity insight

## Objective

Help users understand what consumes space on mounted filesystems. Provide a focused, efficient directory-usage explorer without confusing filesystem accounting with raw partition capacity.

## Scope

- Add an on-demand directory-usage view for mounted filesystems, conceptually similar to ncdu.
- Scan only the selected filesystem and make mount-boundary behaviour explicit; do not traverse into other mounted filesystems accidentally.
- Show apparent size and, where feasible, allocated size as distinct measures.
- Support largest-first sorting, depth navigation, hidden-file inclusion, and a clear scan summary.
- Make scans cancellable, bounded, and responsive; surface permission-denied and unreadable paths without aborting the whole scan.
- Do not follow symlinks by default; prevent cycles and escape from the selected filesystem.
- Do not claim duplicate-file detection unless content identity is checked. Treat deduplication as a separate opt-in feature.
- Keep results ephemeral initially; persistence and trend history require a separate design decision.

## Sprints

### Sprint 1 — Scanner design and safety
**Deliverables**
- [ ] Scanner interface, traversal policy, filesystem-boundary rules, symlink and error-handling tests.

**Acceptance criteria**
- Scanner cannot silently cross mount boundaries or follow symlink cycles.
- Cancellation is deterministic.

### Sprint 2 — Directory-usage engine
**Deliverables**
- [ ] Incremental directory aggregation and largest-first results.
- [ ] Apparent/allocated size semantics.

**Acceptance criteria**
- Results are internally consistent for nested directories.
- Permission failures are visible.
- Totals are labelled with their measurement basis.

### Sprint 3 — TUI integration
**Deliverables**
- [ ] Directory explorer screen, progress/cancel controls, navigation and sorting.

**Acceptance criteria**
- Users can descend/ascend directories, identify large consumers, and return without losing filesystem context.

### Sprint 4 — Performance and verification
**Deliverables**
- [ ] Representative fixture/performance tests and user documentation.

**Acceptance criteria**
- Scanning remains responsive and cancellable on large trees.
- Ordinary scanning requires no elevated privileges.
- Limitations are documented.

## Explicitly out of scope

- Automatic deletion or cleanup.
- Duplicate removal.
- Filesystem repair or optimisation.
- Continuous background scanning or historical trend collection.
