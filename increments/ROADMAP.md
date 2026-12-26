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
INC-002 is complete and M1 has passed. Inventory derives from structured system interfaces, represents layered devices and mount instances, and degrades gracefully when optional utilities or permissions are absent. The Python 3.10–3.13 CI matrix passed all 44 tests.

### M2 — Usable storage console
INC-003 is complete and M2 has passed. The Textual interface now provides a responsive storage overview, searchable and sortable topology explorer, node details, and opt-in device-health inspection. Initial discovery and subsequent refresh/health operations run in background workers. The Python 3.10–3.13 CI matrix passed all 47 tests.

### M3 — Actionable capacity insight
INC-004 is complete and M3 has passed. The on-demand TUI scanner reports apparent and allocated sizes, respects nested mount boundaries, avoids symlink traversal, de-duplicates hard links, and supports live progress, cancellation and bounded scans. The Python 3.10–3.13 CI matrix passed all 55 tests.

### M4 — Controlled storage management
INC-005 is complete and M4 has passed. Disk View provides confirmed mount/unmount, verified removable-device power-off, identifier clipboard support, file-manager handoff and read-only kernel diagnostics. Filesystem maintenance remains deferred behind a separate approval gate. The Python 3.10–3.13 CI matrix passed all 66 tests.

## Cross-cutting quality gates

- **Correctness:** displayed values have documented meanings and consistent units.
- **Resilience:** missing commands, permissions, device changes, malformed output, and timeouts do not crash the TUI.
- **Safety:** discovery is read-only; operations are explicit; no automatic formatting, repair, wiping, or partition changes.
- **Responsiveness:** slow external commands do not freeze navigation or prevent cancellation/quit.
- **Portability:** unit conversions follow explicit source-API contracts (not assumed hardware sector sizes), and unfamiliar filesystem types are not silently filtered out.
- **Testability:** parsing and domain logic have fixture-driven tests; subprocess boundaries are mocked; host integration tests are explicitly gated.
- **Documentation:** user-visible behaviour, dependencies, key bindings, and limitations remain accurate.

## Post-audit quality gate

The cross-increment hardening pass is complete. CI now passes **100 tests** on Python 3.10–3.13, runs selected Ruff static checks, builds wheel and source distributions, and smoke-imports the built wheel. The original M0–M4 test counts above remain historical milestone records; the post-audit matrix is the current cross-increment verification baseline. See [AUDIT-INC-001-005.md](AUDIT-INC-001-005.md) for resolved findings and residual environment limitations.

## Scope discipline

The five planned increments have been delivered, and the post-delivery hardening audit is closed. The immediate product state is a hardened inspection and controlled-operations baseline. Further capabilities should be separately scoped; filesystem repair, formatting, partitioning, RAID/LVM mutation and encryption changes remain behind an independent safety/design approval gate.
