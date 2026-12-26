# INC-004 — Filesystem usage analysis

**Status:** Complete — M3 passed  
**Depends on:** INC-002 / M1; INC-003 / M2  
**Target milestone:** M3 — Actionable capacity insight

## Objective

Help users understand what consumes space on mounted filesystems. Provide an on-demand, read-only directory-usage explorer without confusing filesystem accounting with raw partition capacity.

## Scope and safety contract

- Scan only a selected mounted filesystem; nested mount points are explicit boundaries, including bind mounts on the same device.
- Report apparent size (st_size) and allocated size (st_blocks × 512 on Linux) as separate measurements.
- Do not follow symlinks. Do not traverse across device boundaries.
- Count hard-linked regular files once per scan to avoid inflated aggregate totals.
- Surface permission and race errors per path; continue scanning unaffected siblings.
- Support deterministic cancellation and an entry ceiling for bounded interactive scans.
- Keep results ephemeral. No deletion, cleanup, deduplication, repair, or privileged operations.

## Delivery record

### Sprint 1 — Scanner design and safety — Complete
- Added disk_view/usage.py with an isolated scanner and typed result/issue records.
- Resolves the selected root once and traverses by open directory descriptors. Entries are inspected with descriptor-relative stat; child directories are opened with O_DIRECTORY|O_NOFOLLOW and verified with fstat before descent. Symlink substitution between inspection and open is rejected.
- Reads /proc/self/mountinfo to identify nested mount boundaries; compares Linux mount IDs from /proc/self/fdinfo where available, and also checks st_dev. This detects bind mounts on the same device as well as ordinary filesystem boundaries.
- Tracks (st_dev, st_ino) for hard-link de-duplication within a scan.
- Permission and disappearing-path errors are retained as issues rather than aborting the entire scan.
- Cancellation returns partial aggregate results; interactive scans are capped at 50,000 directory entries.

### Sprint 2 — Directory-usage engine — Complete
- Aggregates apparent and allocated byte counts independently from leaf files through their parent directories.
- Sorts child entries largest allocated first, then apparent size, then name.
- Exposes file/directory counts, skipped mount points, path issues, cancellation and truncation state.
- Sparse files retain their logical size while allocated blocks remain separately observable.

### Sprint 3 — TUI integration — Complete
- Added u to open a usage screen for the selected mounted filesystem node.
- Runs scanning in a Textual worker thread; the inventory and topology view remain intact beneath the pushed screen.
- Presents directory hierarchy with both size measures and supports largest-first navigation.
- c requests cancellation, r rescans, and Esc/q returns to the storage console.
- No automatic scan occurs at startup. A mount target that has disappeared is rejected with an explicit notification.

### Sprint 4 — Tests, performance and documentation — Implemented
- Added tests/test_usage.py for nested aggregation, symlink safety including deterministic directory-to-symlink replacement, same-device nested mount boundaries, hard links, sparse files, cancellation, entry limits, missing roots, permission-denied directories, and disappearing entries. Worker tests verify each scan captures its own cancellation event.
- Interactive scan bound: 50,000 entries. This bounds scan work and the number of rows subsequently materialised by the TUI.
- Updated README controls, feature description and usage instructions.
- GitHub Actions run [51923733059](https://github.com/zharia/disk_view/actions/runs/51923733059) passed on Python 3.10, 3.11, 3.12 and 3.13; **55 tests passed** in each matrix job.

## Measurement semantics and limitations

- **Apparent bytes:** sum of regular-file st_size; this is logical file length.
- **Allocated bytes:** sum of Linux st_blocks × 512; this is the filesystem-reported allocation, not a guarantee of physical media consumption.
- Directory metadata, symlink target contents, device nodes, sockets and other non-regular files are not included in file totals.
- Hard-linked files are charged to the first encountered path only. Their allocation is not duplicated across directory totals.
- Filesystem compression, reflinks, snapshots, quotas and copy-on-write sharing can make allocated totals differ from physical device consumption.
- The scan is a live observation, not a filesystem snapshot; files may change while it runs. Descriptor-relative traversal prevents path replacement from redirecting recursion through a symlink; opened directory identity and mount ID are rechecked before descent.
- The interactive view deliberately limits a scan to 50,000 entries. Truncated scans are labelled as partial.
- Permission errors are collected by the scanner; a summary count is shown in the TUI.

## Acceptance criteria

- [x] Scanner cannot follow symlink cycles or symlink targets.
- [x] Nested mount points are skipped even when they share the root device number.
- [x] Cancellation returns partial results and a cancellation state.
- [x] Apparent and allocated sizes remain distinct throughout aggregation and display.
- [x] Hard links are not double-counted.
- [x] Permission and race errors are represented without aborting sibling traversal.
- [x] Scanning is on-demand and runs off the TUI thread.
- [x] Interactive scans are bounded and no privileged access is required.
- [x] Python 3.10–3.13 CI matrix passes on the implementation commit; 55 tests passed on each version.

## Post-delivery hardening

- Directory traversal now uses descriptor-relative operations and O_NOFOLLOW rather than recursively reopening path strings.
- The scanner compares opened-directory device/inode identity with the preceding no-follow stat and uses mount IDs when available to reject same-device bind-mount crossings.
- Each Textual scan worker receives an immutable reference to its own cancellation event. Rescans set the previous event, cancel the prior worker, and stale worker completions are ignored.
- Permission denial, disappearing entries, and deterministic directory-to-symlink replacement have regression coverage.
- The cross-increment verification matrix now runs 96 tests per Python version; see the [engineering audit](AUDIT-INC-001-005.md).

## Explicitly out of scope

- Automatic deletion or cleanup.
- Duplicate removal or content hashing.
- Filesystem repair or optimisation.
- Continuous background scanning or historical trend collection.