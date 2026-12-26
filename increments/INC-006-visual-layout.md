# INC-006 — Restore the visual disk layout

**Status:** Active — implementation and regression validation underway  
**Depends on:** INC-002 / M1, INC-003 / M2, post-audit hardening

## Objective

Restore the original Disk View visual affordance as the primary interface: separate physical-disk panels, partition cards, and proportional filesystem usage bars. Rebuild it on the current structured storage inventory and retain the full topology explorer as an alternate view.

## Product decisions

- Visual disk layout is the default view; press `v` to switch to the topology tree and press it again to return.
- Each physical disk is represented independently, with its model, path, capacity and transport.
- Partition and meaningful layered/filesystem nodes are represented as cards beneath the owning disk.
- Filesystem utilisation bars are rendered only when the reported percentage, total and used capacity are present and internally plausible. Unknown or contradictory values are explicitly unavailable; they are never rendered as zero.
- The topology view remains available for inspecting relationships which cannot be represented faithfully as a simple partition grid.
- The existing details panel, search, sorting, health telemetry and guarded storage operations remain shared by both views.
- Visual selection follows the same stable storage-node identity used by the topology and operation code.

## Sprint 1 — Visual overview

- [x] Restore independent physical-disk panels.
- [x] Render partition/layer cards with labels, paths, filesystem type, capacity and mount state.
- [x] Render proportional used/free bars only for validated filesystem measurements.
- [x] Retain layered-device links in card context.
- [x] Make the visual layout the default and retain topology as an alternate view.
- [x] Preserve shared details, filtering and sorting.

## Sprint 2 — Interaction and verification

- [x] Add keyboard selection across visible visual cards.
- [x] Add fixture-driven UI regression coverage for the visual view, selection and view switching (execution pending CI).
- [ ] Run the complete test suite, Ruff checks and packaging/CI matrix.
- [ ] Review terminal widths and high-cardinality devices against a live Linux inventory.
- [ ] Replace or recapture the README screenshot from the rebuilt interface.

## Safety invariants

- No storage operation is implemented in the visual widgets. Existing confirmation, identity revalidation and post-operation verification remain authoritative.
- The visualisation is a presentation of the current inventory snapshot, not a new discovery source.
- Device capacity and filesystem capacity remain distinct.
- Missing or invalid capacity telemetry is never converted into a plausible-looking percentage.
- Layered devices remain inspectable in the topology view even when a concise visual card cannot express every relationship.

## Completion gate

INC-006 is complete when the visual UI tests and full CI matrix pass, both views remain usable, responsive layout has been checked on a live system, and the README image represents the rebuilt interface.
