# Development increments

This directory is the working plan for Disk View. It records the agreed sequence, milestone outcomes, sprint-sized work packages, acceptance criteria, and material decisions.

## Delivery principles

1. **Correctness before capability.** Fix inaccurate information, unsafe assumptions, and unreliable interactions before adding features.
2. **Read-only by default.** Discovery and inspection never modify storage. Mutating operations remain explicit, separately confirmed, and verifiable.
3. **Preserve the lightweight TUI.** Textual remains the interaction foundation; new dependencies require a clear benefit.
4. **Model storage faithfully.** Distinguish physical devices, partition tables, block-device layers, filesystems, and mount instances. Do not hide unfamiliar storage merely because it is not yet understood.
5. **Test without modifying the host.** Core logic uses fixtures and mocked system commands; ordinary tests require neither real disks nor privileges.
6. **Demonstrable delivery.** Each sprint ends with a coherent, testable result. Update this plan as evidence and scope change.

## Planning vocabulary

- **Increment:** a coherent body of product capability with a measurable outcome.
- **Milestone:** a release-quality checkpoint within or across increments.
- **Sprint:** a bounded implementation package with explicit outputs and acceptance criteria.

Sprint labels indicate order, not fixed calendar duration. Split oversized work rather than weakening acceptance criteria.

## Current status

| Increment | Theme | Status |
|---|---|---|
| INC-001 | Correctness and reliability of existing behaviour | **Complete — M0 passed** |
| INC-002 | Storage topology and trustworthy device/filesystem intelligence | **Complete — M1 passed** |
| INC-003 | TUI interaction and storage overview | **Complete — M2 passed** |
| INC-004 | Filesystem usage analysis | **Complete — M3 passed** |
| INC-005 | Safe, advanced storage operations | **Complete — M4 passed** |\n| INC-006 | Restore and extend the visual disk layout | **Active — visual view rebuilt; validation underway** |

See the [roadmap](ROADMAP.md), [engineering audit](AUDIT-INC-001-005.md), and individual increment plans in this directory. INC-006 is the active product increment and restores the original visual disk layout on the hardened storage model.

**Post-delivery audit:** The cross-increment findings AUD-001 through AUD-007 have been resolved and regression-tested. The follow-up CI matrix passes 100 tests on Python 3.10–3.13, runs Ruff static checks, and builds/import-tests wheel and source distributions. Mount, unmount and power-off remain mocked in automated tests by design; no physical storage mutation is claimed. See the audit closure record for exact evidence and residual limitations.

## Working conventions

- Keep this index and the relevant increment document current as work proceeds.
- At sprint start, mark its status and record dependencies or scope changes.
- At completion, record implementation references, tests, outcomes, and known limitations.
- An increment is complete only when its acceptance criteria and milestone gate pass.
- Do not silently expand scope; place new work in a later sprint or record an explicit plan change.
- Prefer focused commits on the existing default branch unless a separate branch is explicitly authorised.

## Status vocabulary

- **Planned:** scoped but not started.
- **Active:** implementation underway.
- **Blocked:** waiting on a named dependency.
- **Complete:** acceptance criteria satisfied and evidence recorded.
- **Deferred:** intentionally moved out of the current sequence.
