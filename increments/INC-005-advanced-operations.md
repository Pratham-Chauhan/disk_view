# INC-005 — Advanced and safe storage operations

**Status:** Active — Sprint 1 / operation contracts and safety review  
**Depends on:** INC-001 / M0 and INC-002 / M1  
**Target milestone:** M4 — Controlled storage management

## Objective

Add useful operational actions only after inventory and state modelling are trustworthy. Every mutating action must be explicit, preconditioned, confirmed where consequential, and verified against observed system state.

## Scope

Potential operations, subject to per-operation design and safety review:

- Mount/unmount with mount-target awareness and verified outcomes.
- Open or copy a mount point, UUID, PARTUUID, device path, or filesystem identifier.
- Rescan a device and refresh inventory.
- Safe eject where transport and platform support it.
- Display relevant kernel/device messages for diagnosis.
- Launch supported read-only SMART/NVMe diagnostics with clear duration and device impact.
- Present filesystem-specific maintenance guidance; repair tools require a separately designed, explicitly confirmed workflow.
- Surface unused partitions, capacity warnings, duplicate mount points, and risky configurations as findings, not automatic actions.

## Safety requirements

- Read-only inspection remains the default.
- No automatic formatting, wiping, repartitioning, repair, filesystem conversion, encryption change, or RAID/LVM mutation.
- Each operation defines supported device/filesystem types, preconditions, privileges, side effects, cancellation, and verification.
- Confirmation identifies the exact target and consequence; destructive actions require stronger confirmation than reversible actions.
- Never infer success from process exit alone where system state can be re-queried.
- Errors preserve last observed state and explain what to inspect next.
- Privileged commands are narrowly scoped; do not run the whole application as root.

## Sprints

### Sprint 1 — Operation framework and threat model
**Deliverables**
- [x] Operation contract and target/risk model defined for convenience actions, mount lifecycle, kernel diagnostics and removable-device power-off.
- [ ] Confirmation patterns and verification are being implemented; maintenance integrations remain behind a separate approval gate.

**Acceptance criteria**
- Every proposed action has documented target, risk, privilege, and verification semantics.
- Unsupported operations are unavailable rather than guessed.

### Sprint 2 — Low-risk convenience operations
**Deliverables**
- [ ] Copy identifiers, open mount point, refresh/rescan, diagnostic context.

**Acceptance criteria**
- Convenience actions are non-destructive, keyboard accessible, and fail visibly when unsupported.

### Sprint 3 — Mount/eject and diagnostics
**Deliverables**
- [ ] Polished mount lifecycle, supported safe eject, read-only health tests and progress reporting.

**Acceptance criteria**
- Operations are target-aware, explicitly invoked, cancellable where possible, and verified from system state.

### Sprint 4 — Maintenance integrations (separate approval gate)
**Deliverables**
- [ ] Design and, only after explicit approval, carefully gated filesystem-maintenance integrations.

**Acceptance criteria**
- No maintenance operation is enabled without filesystem-specific preconditions, data-loss warnings where relevant, exact-target confirmation, and tested failure handling.

## Explicitly out of scope

- Automatic repair or cleanup.
- Unattended destructive operations.
- Replacing specialist administration tools for every storage stack.
