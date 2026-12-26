# Disk View roadmap

## Product direction

Evolve Disk View from a compact disk-and-partition TUI into a dependable **storage inspection and management console** for Linux. It should remain fast, legible over SSH, and useful without elevated privileges. The roadmap separates correcting today's implementation from adding new intelligence and management capabilities.

## Delivery sequence

| Order | Increment | Outcome | Exit milestone |
|---|---|---|---|
| 1 | [INC-001 — Correctness and reliability](INC-001-correctness.md) | Existing information and actions are accurate, resilient, and testable. | Existing workflows behave correctly under empty, unusual, refreshed, mounted, and failing conditions. |
| 2 | [INC-002 — Storage topology and intelligence](INC-002-storage-model.md) | The app represents the Linux storage stack and reports optional health without blocking discovery. | Device, partition, layer, filesystem, and mount relationships are represented without silently dropping unknown types. |
| 3 | [INC-003 — Interaction and overview](INC-003-interaction.md) | The TUI makes storage state and navigation substantially clearer. | Overview and detail workflows work across terminal sizes and keyboard-only operation. |
| 4 | [INC-004 — Filesystem usage analysis](INC-004-usage-analysis.md) | Users can find where mounted filesystem capacity is being consumed. | An efficient, cancellable directory-usage view reports meaningful sizes and respects permission boundaries. |
| 5 | [INC-005 — Advanced and safe operations](INC-005-advanced-operations.md) | Selected storage operations are available through explicit, guarded workflows. | High-impact actions are gated, accurately reported, and never implied by read-only inspection. |

## Milestones

### M0 — Baseline correctness
INC-001 is complete and M0 has passed. The Linux CI matrix (Python 3.10–3.13) verifies dependency installation, application compilation, the regression suite, read-only host inventory discovery, and empty-inventory TUI behaviour. The app must not crash on an empty device list, misstate capacity, lose selection unpredictably, or claim an operation succeeded when observed system state disagrees.

### M1 — Trustworthy storage inventory
INC-002 is complete and M1 has passed. Inventory derives from structured system interfaces, represents layered devices and mount instances, and degrades gracefully when optional utilities or permissions are absent. The Python 3.10–3.13 CI matrix passed all 40 tests.

### M2 — Usable storage console
Delivered by INC-003. The overview answers what storage exists, how it is connected, how full it is, and whether anything is unhealthy without requiring traversal of every partition.

### M3 — Actionable capacity insight
Delivered by INC-004. Users can investigate directory-level consumption without confusing filesystem capacity with block-device capacity.

### M4 — Controlled storage management
Delivered by INC-005. Supported operations have explicit preconditions, confirmation, result verification, and failure reporting.

## Cross-cutting quality gates

- **Correctness:** displayed values have documented meanings and consistent units.
- **Resilience:** missing commands, permissions, device changes, malformed output, and timeouts do not crash the TUI.
- **Safety:** discovery is read-only; operations are explicit; no automatic formatting, repair, wiping, or partition changes.
- **Responsiveness:** slow external commands do not freeze navigation or prevent cancellation/quit.
- **Portability:** unit conversions follow explicit source-API contracts (not assumed hardware sector sizes), and unfamiliar filesystem types are not silently filtered out.
- **Testability:** parsing and domain logic have fixture-driven tests; subprocess boundaries are mocked; host integration tests are explicitly gated.
- **Documentation:** user-visible behaviour, dependencies, key bindings, and limitations remain accurate.

## Scope discipline

The next target is INC-003 — TUI interaction and storage overview. Preserve the correctness and inventory guarantees established in M0/M1; defer directory scanning and advanced management to their planned increments.
