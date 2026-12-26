# Engineering audit — INC-001 through INC-005

**Audit date:** 2026-12-26  
**Repository:** `zharia/disk_view`  
**Original audited baseline:** `542844da6acfb509ba60925cc3a91a950443fbd6`  
**Hardened implementation baseline:** `d631a9f63d2b14a727a219462cd39b2bc04b8c91`  
**Verification CI:** [run 51927913155](https://github.com/zharia/disk_view/actions/runs/51927913155) — all jobs passed on Python 3.10, 3.11, 3.12 and 3.13; 100 tests per matrix job, Ruff checks, and wheel/sdist build plus wheel import smoke test.

## 1. Executive assessment

INC-001 through INC-005 have each been delivered and their recorded milestone gates passed. The implementation has a sound overall direction: structured Linux inventory, explicit storage-layer relationships, separation of filesystem and block-device measurements, read-only discovery, opt-in health inspection, asynchronous TUI operations, and confirmation gates around state-changing actions.

**Post-remediation verdict: all seven identified findings are resolved in code or documentation and have regression evidence.** The hardened baseline passes the full Python matrix, selected Ruff checks, and distribution build/import checks. This is a strong automated assurance result, not a claim of physical-device certification.

The CI result is valid evidence that the declared suite passes on the four tested Python versions, including the new regression cases. It is not evidence that mount, unmount or device power-off has been exercised against real hardware; those mutation boundaries are deliberately mocked.

The audit distinguishes:
- **Delivered:** the feature exists and its stated milestone/CI evidence is recorded.
- **Verified:** a specific property is exercised by an automated test or observed CI result.
- **Resolved:** the identified defect has been corrected and the relevant regression evidence passes.
- **Environment limitation:** a behaviour intentionally not exercised against live host storage.

## 2. Increment-by-increment assessment

| Increment | Assessment | Principal observations |
|---|---|---|
| INC-001 — Correctness and reliability | **Delivered; broadly sound** | Capacity bases, empty inventory, refresh reconciliation, mount-state verification and subprocess failure handling have meaningful regression coverage. Contradictory measurements are now flagged and derived values suppressed. |
| INC-002 — Storage topology and intelligence | **Delivered; hardened** | Structured `lsblk` inventory, `findmnt` mount instances, `blkid` enrichment, unknown-type retention, major:minor identity and sysfs graph edges are represented. Power-off fails closed when relationship discovery is incomplete or an edge is unresolved. The model remains a snapshot of the current mount namespace, not a complete storage-management model. |
| INC-003 — TUI interaction and overview | **Delivered; broadly sound** | The interface has a topology explorer, details, search/sort, responsive layout and background refresh/health work. The recorded tests cover core navigation and empty states, but terminal-size and focus behaviour deserve broader automated coverage. |
| INC-004 — Filesystem usage analysis | **Delivered; hardened** | The scanner uses descriptor-relative, no-follow traversal, verifies opened directory identity and mount IDs, skips nested mounts, de-duplicates hard links, and supports per-worker cancellation. Permission, disappearing-entry and symlink-replacement cases are tested. |
| INC-005 — Advanced and safe operations | **Delivered; hardened** | Mounting rejects unsafe targets after fresh identity/mount-state validation. Eject requires complete fresh inventory and traverses child, holder and backing-device edges. The relevant collision, incomplete-graph and stale-state cases are tested. |

## 3. Findings

The following findings describe the original audited baseline. Their remediation and closure evidence are recorded in section 6.

### AUD-001 — Mount can obscure data in an existing target directory — RESOLVED

**Severity:** High  
**Affected:** INC-001, INC-005  
**Evidence:** `DeviceManager.mount_partition` derives `/mnt/<UUID-or-name>`, executes `sudo mkdir -p`, then mounts directly onto that path. There is no preflight check that an existing target is an ordinary directory, empty, and not already a mount target.

**Risk:** A mount over a non-empty directory hides the directory's existing contents for the duration of the mount. A pre-existing mount at the target can also cause ambiguous behaviour. This is not destructive to the hidden files, but it can make data appear to have vanished and is an avoidable operational hazard.

**Required closure:**
- Refresh and verify the selected device identity and current mount state before mutation.
- Reject a target that is already mounted by another source.
- Reject symlink targets, non-directory targets, and non-empty existing directories.
- Permit a missing target or an existing empty directory only.
- Add tests for each rejection path and for a safe empty target.

### AUD-002 — Eject preconditions do not traverse the complete storage graph — RESOLVED

**Severity:** High  
**Affected:** INC-002, INC-005  
**Evidence:** `eject_device` walks `StorageNode.children` and checks `mount_points`, while the model separately records `backing_devices` and `holders`. The eject method does not traverse holder edges. It also evaluates the in-memory inventory without refreshing it immediately before the power-off request.

**Risk:** A mounted device-mapper/holder layer may not be represented as a child in every inventory shape. A mount created after the last refresh can also make the precondition check stale. The current tests cover mounted children, but not holder-only relationships or stale inventory.

**Required closure:**
- Refresh inventory before checking power-off preconditions and abort if refresh fails.
- Traverse the relevant child and holder relationships with cycle protection; check every reachable node for mount targets.
- Revalidate that the selected node remains the same physical disk/path before invoking `udisksctl`.
- Add tests for holder-only mounted descendants, graph cycles, refresh failure and a changed/disappeared selected device.

A residual race remains possible if another process mounts a filesystem after the final check. The operation should minimise and document that race; userspace cannot make the host mount namespace immutable.

### AUD-003 — Directory scanning is not race-resistant against concurrent path replacement — RESOLVED

**Severity:** Medium  
**Affected:** INC-004  
**Evidence:** `scan_directory` uses path-based `os.scandir`, `DirEntry.stat` and recursive path opens. It avoids following symlinks in the ordinary, non-racing case, but the directory can be replaced between inspection and the subsequent path-based open.

**Risk:** A concurrent process with write access to a scanned directory could replace an inspected directory with a symlink or mount point between checks. The scanner's unconditional statement that it never follows symlinks is therefore stronger than the implementation can guarantee under adversarial concurrent mutation.

**Required closure:**
- Prefer descriptor-relative traversal (`openat`/directory file descriptors with `O_NOFOLLOW` where supported), and validate the opened object with `fstat`.
- Derive file type from the already obtained stat result rather than performing avoidable second path lookups.
- Recheck mount/device boundaries on the opened directory before descending.
- Add deterministic race-oriented tests around directory replacement and mount-boundary changes.
- Until then, document the scanner as best-effort safe against ordinary symlink traversal, not race-proof against hostile concurrent filesystem mutation.

### AUD-004 — Rescan cancellation state is shared through a mutable instance attribute — RESOLVED

**Severity:** Medium  
**Affected:** INC-004  
**Evidence:** `UsageScreen.action_rescan` sets `self._cancel_event` and immediately calls `_start_scan`, which replaces that attribute. The worker method `_scan` reads `self._cancel_event` when it begins, rather than receiving the event belonging to that particular worker.

**Risk:** If a prior worker has not begun executing when the attribute is replaced, it can observe the new event rather than its own cancellation event. Textual worker cancellation does not, by itself, guarantee termination of a running Python thread.

**Required closure:**
- Allocate one event per scan and capture it in the worker callable/arguments.
- Retain and cancel the prior worker's event before starting a new scan.
- Ignore stale completion/progress events by scan identity.
- Add a test that forces the old worker to start after a rescan has been requested and proves it cannot continue as an uncancelled duplicate.

### AUD-005 — Impossible capacity measurements can be converted into plausible values — RESOLVED

**Severity:** Medium  
**Affected:** INC-001, INC-002, INC-003  
**Evidence:** `PartitionInfo.used_size` clamps `filesystem_size - free_size` to zero. `_partition_from_node` similarly clamps `filesystem_size - filesystem_used` to zero when deriving free bytes.

**Risk:** If a source reports free bytes greater than total bytes, or used bytes greater than total bytes, the current calculation can present a plausible zero-free or 100%-used result instead of identifying inconsistent input. That undermines the stated principle that unknown or invalid measurements should not be fabricated.

**Required closure:**
- Validate `0 <= used <= total` and `0 <= free <= total` before deriving percentages.
- Represent contradictory measurements as unavailable and surface a diagnostic/warning.
- Add tests for negative, over-total and mutually inconsistent values.
- Preserve valid zero-capacity handling without division by zero.

### AUD-006 — Regression claims exceed the direct coverage visible in the suite — RESOLVED

**Severity:** Medium  
**Affected:** INC-001, INC-004, INC-005  
**Evidence:** The usage test module covers aggregation, symlinks, nested mounts, hard links, sparse files, cancellation, entry limits and missing roots, but does not directly exercise permission-denied paths, disappearing entries, or the path-replacement race described in AUD-003. The advanced-operation tests do not cover mount-target collisions, holder-only eject descendants, or stale eject inventory.

**Risk:** The increment records describe some failure modes as covered more comprehensively than the visible tests demonstrate. This makes the acceptance record difficult to rely on as an assurance artefact.

**Required closure:** Add the specific tests listed under AUD-001 through AUD-005 and revise each increment's verification record to distinguish tested behaviour from reasoned but untested behaviour.

### AUD-007 — Documentation and verification references had drifted — RESOLVED

**Severity:** Low  
**Affected:** README, increment tracker, roadmap and INC-001/003/005 records  
**Evidence:** The README simultaneously described filesystem usage analysis as implemented and planned, labelled INC-005 as current despite its completed status, and the roadmap still named INC-004 as the next target. INC-001 and INC-003 had mismatched run identifiers and hyperlink destinations; INC-005 cited a successful intermediate run rather than the latest final baseline run.

**Disposition:** Corrected in the audit documentation pass. The README and roadmap now identify all five increments as delivered and direct the next work to this audit. CI references in INC-001, INC-003 and INC-005 have been reconciled with the cited run identifiers.

## 4. Verification and evidence review

### Hardened baseline

- Implementation baseline: `d631a9f63d2b14a727a219462cd39b2bc04b8c91`.
- CI: [run 51927913155](https://github.com/zharia/disk_view/actions/runs/51927913155).
- Result: all four Python matrix jobs completed successfully.
- Each matrix job installed the project, compiled the application and tests, ran Ruff (`E4,E7,E9,F`), built wheel and source distributions, installed the wheel into an isolated target directory, smoke-imported application modules, and ran the unittest suite.
- Recorded test count: **100 tests per Python version**.
- Runtime dependencies declare compatible major-version bounds: Textual `>=8.2,<9`; Pydantic `>=2.12,<3`. This is deliberate compatibility bounding, not an exact lockfile.

### What this establishes

- The code imports/compiles under the declared Python matrix.
- The current automated regression suite passes in the Ubuntu CI environment.
- The package can be installed from the repository source in that environment.
- The mocked command boundaries and fixture-driven domain/UI cases pass.

### What this does not establish

- No real mount, unmount or device power-off was performed by the regression suite.
- CI does not establish correctness across every Linux distribution, util-linux version, storage controller, filesystem, mount namespace, terminal emulator or desktop session.
- The workflow runs selected Ruff correctness/import checks and builds/tests distributions; it does not run a static type checker, dependency vulnerability audit, or real-device integration suite.
- The project does not yet have a repository `LICENSE` file; the README correctly warns users not to assume redistribution rights.

## 5. Cross-cutting quality recommendations

1. Keep inventory read-only and keep all storage mutations behind explicit user intent.
2. Make preconditions fail closed when inventory is stale, incomplete or contradictory.
3. Treat unknown and inconsistent measurements as unknown; never convert them into reassuring-looking values.
4. Capture worker-specific cancellation state and reject stale asynchronous results.
5. **Completed:** CI now runs Ruff checks (`E4,E7,E9,F`) and builds/smoke-tests wheel and source distributions.
6. **Completed:** runtime dependencies are bounded to compatible major versions. Exact reproducibility would require a separately maintained lock/constraints file and is not claimed.
7. Keep README claims, increment acceptance records and CI references synchronised with the actual implementation.
8. Keep filesystem repair, formatting, partitioning, RAID/LVM mutation and encryption changes behind a separate safety/design approval gate.

## 6. Remediation and closure record

All findings are resolved:

| Finding | Resolution | Regression evidence |
|---|---|---|
| AUD-001 | Bind mount/unmount to the exact confirmed filesystem identity and mount-target set; freshly revalidate inventory; reject unsafe mount roots, symlinks, non-directories, non-empty and already-mounted targets; use a single-level `mkdir --` rather than `mkdir -p`. | Mount-target collision, symlink, non-directory, non-empty and safe empty-directory tests; changed filesystem identity and changed unmount-target confirmation tests. |
| AUD-002 | Refresh and revalidate disk identity; require `findmnt`; record sysfs graph completeness; traverse children, holders and backing-device edges with cycle protection; abort on incomplete/unresolved edges or mounted nodes. | Holder-only mounted layer, graph cycle, unresolved edge, incomplete sysfs, stale selection, refresh failure and unavailable/malformed-`findmnt` tests. |
| AUD-003 | Replace recursive path opens with descriptor-relative `stat` and `open(O_DIRECTORY | O_NOFOLLOW)`; compare opened directory device/inode and mount ID before descent. | Deterministic directory-to-symlink replacement, disappearing entry, permission denial and nested mount-boundary tests. |
| AUD-004 | Capture one cancellation event per worker, set/cancel the prior worker on rescan/unmount, and ignore stale worker completion. | Worker receives the exact event captured for its scan; stale progress is ignored; cancellation and partial-result tests. |
| AUD-005 | Preserve a capacity diagnostic, suppress derived values and percentages for contradictory inputs, and display capacity validation in the detail pane. | Negative/over-total/inconsistent free and available capacity model and builder tests. |
| AUD-006 | Added direct regression cases for the missing operation, scanner and capacity edge cases. | Full suite expanded from 66 to 100 tests per Python version, including stale mount/unmount confirmation, malformed `lsblk`/`findmnt` inventory and stale scan-progress cases. |
| AUD-007 | Reconciled README, roadmap, increment tracker, status labels and historical CI links. | Documentation changes committed and linked from the project index. |

### Verification

- [CI run 51927913155](https://github.com/zharia/disk_view/actions/runs/51927913155) passed on Python 3.10, 3.11, 3.12 and 3.13.
- Each job passed compile, Ruff static checks, wheel/sdist build, isolated wheel import smoke test, and all 96 regression tests.
- Runtime dependencies are bounded to Textual `>=8.2,<9` and Pydantic `>=2.12,<3`.
- No physical mount, unmount or power-off operation was performed in CI. Mutating command boundaries remain mocked by design.

### Residual limitations

- This is not a real-device certification. Filesystem, controller, util-linux, kernel and mount-namespace behaviour still varies across Linux hosts.
- A userspace precondition check cannot eliminate the final race where another privileged process changes the mount namespace immediately after the check. The implementation minimises this window and verifies observed post-operation state.
- The scanner is resistant to path substitution and checks mount IDs when procfs exposes them; it remains a live observation, not a snapshot, and files can change while being measured.
- No static type checker or dependency vulnerability scanner is configured.
- No repository `LICENSE` file exists; redistribution rights remain unspecified.
- Filesystem repair, formatting, partitioning, RAID/LVM mutation and encryption changes remain explicitly out of scope.

**Final disposition:** INC-001 through INC-005 remain delivered. AUD-001 through AUD-007 are **resolved** with automated regression evidence and passing CI. The project has a materially stronger reliability baseline; physical-device behaviour remains an explicit environment limitation rather than an untested claim of success.
