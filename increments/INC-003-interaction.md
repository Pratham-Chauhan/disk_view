# INC-003 — TUI interaction and storage overview

**Status:** Planned  
**Depends on:** INC-002 / M1  
**Target milestone:** M2 — Usable storage console

## Objective

Make the richer storage inventory comprehensible and navigable. Retain a keyboard-first Textual interface that is efficient over SSH and adapts to small terminals.

## Scope

- Add a storage overview showing devices, capacity, usage where meaningful, mount state, device class, and health where available.
- Provide a topology/detail explorer for device → partition/layer → filesystem → mount relationships.
- Distinguish physical-device health, filesystem health/availability, and capacity utilisation; never compress them into one ambiguous status.
- Improve visual hierarchy, selection, focus, empty/loading/error states, and narrow-terminal layout.
- Add search/filter and sorting by device, mount point, capacity, filesystem, and health.
- Consider a command palette only if it complements direct keyboard navigation.
- Keep existing Vim-style navigation where practical and document all key bindings.
- Run slow refresh/enrichment in the background with visible progress and cancellation where supported.

## Sprints

### Sprint 1 — Interaction model and layout
**Deliverables**
- [ ] Screen map and keyboard interaction specification.
- [ ] Responsive layout states and focus/selection behaviour.

**Acceptance criteria**
- Primary workflows are keyboard-operable.
- Essential information is not clipped at supported terminal sizes.
- Loading, empty, and error states are explicit.

### Sprint 2 — Storage overview
**Deliverables**
- [ ] Overview with device summary, capacity indicators, mount state, and optional health indicators.

**Acceptance criteria**
- Users can identify available devices and their state at a glance.
- Unknown/unavailable metrics are not represented as zero or healthy.

### Sprint 3 — Topology and detail explorer
**Deliverables**
- [ ] Navigable hierarchical storage view and coherent detail panel.

**Acceptance criteria**
- Selecting a node exposes parent/children and relevant filesystem/mount details.
- Relationships are not visually misrepresented.

### Sprint 4 — Search, sorting, and polish
**Deliverables**
- [ ] Search/filter/sort, key-binding help, terminal-size and interaction tests.

**Acceptance criteria**
- Search and sorting do not mutate inventory.
- Selection remains stable when filtered or refreshed.
- README and help match implementation.

## Explicitly out of scope

- Directory-level usage scans.
- Destructive storage operations.
- A graphical desktop interface or replacement of Textual.
