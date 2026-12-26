# INC-003 — TUI interaction and storage overview

**Status:** Active  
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
- [x] Screen map and keyboard interaction specification.
- [x] Responsive layout states and focus/selection behaviour.

**Acceptance criteria**
- [x] Primary workflows are keyboard-operable.
- [x] Essential information remains reachable at narrow terminal sizes through responsive stacking and scrollable detail panels.
- [x] Loading, empty, and error states are explicit.

### Sprint 2 — Storage overview
**Deliverables**
- [x] Overview with device summary, capacity indicators, mount state, and optional health indicators.

**Acceptance criteria**
- [x] Users can identify available devices and their state at a glance.
- [x] Unknown/unavailable metrics are not represented as zero or healthy.

### Sprint 3 — Topology and detail explorer
**Deliverables**
- [x] Navigable hierarchical storage view and coherent detail panel.

**Acceptance criteria**
- [x] Selecting a node exposes parent/children and relevant filesystem/mount details.
- [x] Relationships are not visually misrepresented.

### Sprint 4 — Search, sorting, and polish
**Deliverables**
- [x] Search/filter/sort, key-binding help, terminal-size and interaction tests.

**Acceptance criteria**
- [x] Search and sorting do not mutate inventory.
- [x] Selection remains stable when filtered or refreshed.
- [x] README and help match implementation.

## Explicitly out of scope

- Directory-level usage scans.
- Destructive storage operations.
- A graphical desktop interface or replacement of Textual.


## Implementation record

The former partition-card grid has been replaced with a keyboard-first storage console. Initial inventory discovery is now launched after the TUI mounts, so users see the loading state rather than waiting through a synchronous pre-launch scan.

- **Overview:** top-level device count, storage-layer count, mount-instance count, aggregate top-level capacity, and known health warnings.
- **Topology:** a Textual tree built from the structured inventory. Parent/child relationships are shown hierarchically; backing-device and holder relationships remain explicitly identified as separate relationships in the detail view rather than being falsely represented as a single-parent tree.
- **Details:** selected-node identity, block capacity, device class, read-only/removable/rotational attributes, filesystem identity and capacity, mount targets, parent/children, backing devices, and holders.
- **State separation:** filesystem utilisation and available capacity are distinct from physical-device health. Unknown and unqueried telemetry are not rendered as healthy.
- **Health:** optional SMART/NVMe queries are initiated only by the user on a physical disk and run off the UI thread. Warning and unknown states receive distinct visual treatment; known health can also be sorted and displayed in the topology.
- **Search and sort:** search spans device name/path, node and filesystem type, labels, UUIDs, model/vendor, transport, mount targets and available health status. Sorting supports name, capacity, mount point, filesystem type and health attention order. These operations only alter the view.
- **Responsiveness:** the workspace changes from side-by-side topology/details to a stacked layout on narrower terminals; the search/sort toolbar also stacks on very narrow terminals.
- **Operations:** inventory refresh, mount and unmount workflows run in worker threads. Refresh preserves the selected stable node identity where it remains visible. Mount/unmount continue to rely on the INC-001 verified-state semantics.
- **Keyboard:** Vim-style navigation, tree expansion/collapse, search, sort, health request, refresh, mount/unmount and quit are exposed in the Textual footer and documented in the README.

### Verification

- Automated TUI tests cover empty-inventory startup/navigation/refresh, background refresh, topology construction, node-detail updates, search, sorting and non-mutation of the inventory.
- The final CI matrix passed on Python 3.10–3.13: **47 tests passed**. See [GitHub Actions run 51922498123](https://github.com/zharia/disk_view/actions/runs/51922498123). The final startup-discovery adjustment is undergoing its own CI run.
- No directory usage scanning or destructive storage-management capability has been introduced.
