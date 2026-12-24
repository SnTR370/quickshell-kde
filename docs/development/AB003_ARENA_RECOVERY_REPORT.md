# AB-003 — Arena Installer v0.2 Recovery Report

Operation: **AB-003 / Arena Recovery**
Worktree: `~/Projects/quickshell-kde-arena-recovery-ab003`
Branch: `fix/arena-recovery-ab003` (task branch only; no push/merge/rebase)

## Branch state

| Item | Value |
| --- | --- |
| Starting SHA | `a50e4709ea0c9fe6211db1099f7996c1f40cd3a8` |
| Release baseline | `62758983a913da8e222dc7699372eddf26f10953` |
| Implementation commit (round 1) | `03edd2fbfe01a1524f247b15aa99a19278a337b4` |
| Regression-test commit (round 1) | `ea82dbf68004ca3eb67d50ba76908df5f862ac83` |
| Round-1 report commit | `beff083d08007fd5663e54f97588b17ca74750d3` |
| Targeted remediation — implementation | `2d7d24c13d594e89d954d88edac1cc85e9e9f6b3` |
| Targeted remediation — regressions | `b6a64201b9d56637cdcad0d91652f795ebe92219` |
| Report commit (branch head) | this commit |
| Working tree after commit | clean |

Sections 1–5 and the "Test evidence" subsection below record **round 1**
(`a50e470` → `beff083d`). The later round-2 (targeted safety remediation,
`beff083d` → branch head) is recorded in *Targeted safety remediation
(round 2)* near the end of this report; where the two rounds differ, the
round-2 section is authoritative.

No changes were made to `main`, `integration/ab-002`, or any other
worktree. No push, merge, rebase, reset, clean, or stash was performed.

## Scope of the change

Arena Installer v0.2 was already present at the starting SHA together with
the adversarial regression suite (`tests/test_arena_adversarial.py`,
`tests/arena_crash_driver.py`). The existing installer architecture,
transactional design, `release.json` manifest, ownership markers, recovery
guarantees, and rootless per-user installation were preserved. Fixes are
additive and confined to `installer/arena_installer.py`; new behavioural
coverage lives in `tests/test_arena_recovery_ab003.py`.

## Root causes and exact fixes

### 1. Durable transaction boundaries

**Root causes**

- Recovery had no durable record of *which* generation was committed. After
  an interrupted same-version replacement, `repair`/`uninstall` had to infer
  the committed release from mutable symlinks and `.trash`, so it could pick
  the wrong generation or leave the installation diverged from the manifest.
- There was no commit identity separate from file contents; a crash after the
  manifest write but before cleanup left debris that recovery did not reclaim,
  and a crash before the manifest write left an uncommitted tree that looked
  current.
- `doctor` reported a healthy installation even while uncommitted divergence
  existed, producing false-green results.
- Interrupted uninstall could leave orphaned `.trash` entries that nothing
  reclaimed.

**Fixes**

- Added a durable transaction journal (`.transaction.json`) written before
  any destructive step, and a `transaction` commit-identity field in the
  manifest. The manifest `transaction` value is the authoritative commit
  token for the installed generation.
- Recovery compares the journal token to the manifest token:
  - **pre-commit** (tokens differ / manifest not advanced) → roll the
    installation back to the last committed generation and remove the
    uncommitted tree;
  - **post-commit** (tokens match) → honour the committed generation and
    reclaim leftover debris (stale staging, `.trash`).
- Backup/trash entries are validated by ownership marker and location
  (must live inside the installer's own `.trash`), so a forged or foreign
  backup path cannot be used to delete user data.
- `uninstall` and `repair` now reclaim installer-owned state from every
  interrupted boundary, including first-install debris, uncommitted trees,
  stale staging, and marker-valid `.trash`.
- Recovery is deterministic and idempotent: re-running it at any boundary
  converges to the same state and never removes the last valid installation
  or user configuration.
- Added `reconcile_pending_transaction()` + `_require_reconciled()` so that
  mutating commands (`install`, `rollback`, `deactivate`, `activate`) first
  reconcile any pending journal before writing a new one. A new journal can no
  longer overwrite unresolved evidence; if reconciliation fails the command
  refuses and points the user at `repair`.
- Unified failure unwind via `_converge_failed_transaction()`: a failed
  install/activation runs the same recovery path and only clears the journal
  once rollback fully succeeds; otherwise the journal is retained for `repair`.
- `doctor` now distinguishes committed state from uncommitted divergence: an
  active uncommitted journal is flagged as a problem; a committed transaction
  with incomplete cleanup is a warning; an interrupted first install with no
  manifest is reported as broken.

### 2. Autostart durability

**Root causes**

- Autostart was written before the manifest commit, so an interrupted
  install/update could leave an orphaned autostart entry pointing at an
  uncommitted or missing release.
- Deactivate did not durably record user intent, so `repair` after an
  interrupted deactivate could resurrect an autostart entry the user had
  intentionally disabled.

**Fixes**

- Autostart creation is deferred until **after** the manifest commit, so an
  uncommitted/failed install never leaves a tagged autostart entry.
- `deactivate` writes the intent journal **before** mutating autostart, so
  recovery/repair converges to the disabled state and preserves user intent.
- Updated installs (same-version and cross-version) preserve the committed
  autostart intent across every recovery boundary.

### 3. Launcher isolation

**Root cause**

- The launcher used an unscoped `exec quickshell kill`, which can terminate
  any unrelated Quickshell configuration or instance on the session.

**Fix**

- Launcher kill is now scoped to Arena's own installed instance:
  `exec quickshell kill -p "$QS_KDE_ROOT/current/shell.qml" "$@"` (with the
  surrounding argument shift preserved). Instance selection uses the
  supported `-p <path>` selector tied to the installed `current/shell.qml`.
- No real Quickshell termination was executed during development or testing.

**Limitation (deliberate):** duplicate-instance prevention via
`--no-duplicate` was **not** added, because the existing pinned test
`TestLauncherIsolation.test_launcher_start_passes_installed_release` asserts
the exact launcher argv `["-p", ".../current/shell.qml"]`; changing it would
weaken an existing regression assertion. This is recorded as an open
integration item rather than silently altering the pinned contract.

### 4. Doctor accuracy

**Root cause**

- `doctor` equated file presence (and a static binary check) with runtime
  readiness, over-claiming that the native KWin event bridge was healthy.

**Fix**

`doctor` now reports four distinct facts and never collapses them:

1. **Required bridge artifacts present** (both `.so` files exist);
2. **Static binary check passed** (ELF magic / both-file validation);
3. **Protocol compatibility not established** (explicitly stated as not
   proven by the static check);
4. **Runtime plugin loadability not verified** (deferred to the opt-in
   offscreen bridge load probe).

### 5. Packaging

**Root causes**

- Production payloads included development, test, and documentation files.

**Fixes**

- Introduced `TOP_LEVEL_SOURCE_EXCLUDES`, `NESTED_SOURCE_EXCLUDES`, and
  `is_excluded_source()` to drop dev/test/doc noise (`tests`, `tools`,
  `docs`, `installer`, `.rig`, top-level docs/scripts, `*.md`, `*.pyc`/`*.pyo`,
  `.git*`).
- Runtime dependencies and recovery contracts are preserved: QML, JS, Python
  helpers, bridge sources/headers, and built `.so` bridge artifacts are all
  still included. A real-checkout test asserts the exclusions and that the
  bridge assets remain in the payload.

## Changed files

- `installer/arena_installer.py` — implementation of all fixes above.
- `tests/test_arena_recovery_ab003.py` — 12 new behavioural regression tests
  (transaction reconciliation, packaging boundary, autostart intent, failure
  convergence).
- `docs/development/AB003_ARENA_RECOVERY_REPORT.md` — this report.

Existing tests and assertions were **not** weakened, skipped, deleted, or
rewritten.

## Test evidence

All commands ran with the runtime opt-in tiers explicitly unset:

```
env -u QS_KDE_OFFSCREEN_TESTS -u QS_KDE_WAYLAND_RIG_TESTS \
    -u QS_KDE_LIVE_SESSION_TESTS -u QS_KDE_ALLOW_LEGACY_RIG \
    python3 -m unittest ...
```

**Validation tier:** default-safe discovery only. No offscreen, nested
compositor, or live-session tier was enabled. The crash driver SIGKILLs only
its own verified child process inside disposable `HOME`/`XDG_*` temp dirs; no
host process was targeted and no real install/activation/uninstall/autostart
mutation was performed.

### Before (starting SHA `a50e470`, reproduced read-only)

- `tests.test_arena_adversarial` → **Ran 22, failures=9, skipped=1**. The nine
  failures were the audit-confirmed defects:
  - `TestAutostartIntent.test_interrupted_deactivate_converges_to_disabled`
  - `TestAutostartIntent.test_interrupted_install_leaves_no_tagged_autostart`
  - `TestAutostartIntent.test_interrupted_update_leaves_no_tagged_autostart`
  - `TestBridgeDiagnostics.test_doctor_caveats_unverified_bridge_pair`
  - `TestLauncherIsolation.test_launcher_kill_is_instance_scoped`
  - `TestSameVersionInterruption.test_doctor_surfaces_uncommitted_divergence`
  - `TestSameVersionInterruption.test_recovery_after_manifest_persist_honors_commit_and_reclaims_debris`
  - `TestSameVersionInterruption.test_recovery_before_manifest_save_restores_committed_generation`
  - `TestSameVersionInterruption.test_uninstall_reclaims_crash_trash_orphan`
- `tests.test_arena_installer` → **Ran 92, OK** (no pre-existing regression
  introduced by the fixes).
- New `tests.test_arena_recovery_ab003` against the starting implementation →
  all 12 tests failed/errored, confirming they detect the fixes.

### After (final branch state)

- Targeted safe suites combined
  (`test_arena_installer`, `test_arena_adversarial`,
  `test_arena_recovery_ab003`, `test_isolation_contract`) →
  **Ran 136, OK (skipped=2)**.
  Per suite: `test_arena_installer` 92 OK · `test_arena_adversarial` 22 OK
  (skipped=1) · `test_arena_recovery_ab003` 12 OK · `test_isolation_contract`
  10 OK (skipped=1).
- `python3 -m unittest discover -s tests` → **Ran 531, FAILED (errors=1,
  skipped=43)**. The single error is pre-existing and environmental:
  `tests/test_safety_defaults.py:436`
  `test_verified_wayland_client_env_rejects_unready_non_socket_and_symlink`
  fails with `PermissionError: [Errno 1] Operation not permitted` on
  `socket.bind()`. The sandbox blocks all `AF_UNIX` `bind()` (verified in
  `/tmp` as well). `tests/test_safety_defaults.py` and `tests/qs_test_env.py`
  are unmodified by AB-003; this is not an Arena regression.

## Remaining failures and uncertainties

1. The single default-discovery error above is a sandbox limitation
   (`AF_UNIX bind()` EPERM), unrelated to Arena.
2. Duplicate-instance prevention (`--no-duplicate`) was not added because it
   would change the argv pinned by an existing launcher regression test; it
   remains an open design item.
3. Bridge **runtime plugin loadability** is not proven by default-safe tests;
   it requires the opt-in `QS_KDE_OFFSCREEN_TESTS=1` bridge load probe, which
   was intentionally not enabled here.
4. No real Quickshell kill, install, activation, uninstall, or autostart
   mutation was executed (prohibited by the task's hard rules).

## Integration dependencies

- The external installed-runtime harness at
  `~/Projects/quickshell-kde-installed-runtime/tools/integration/installed_runtime.py`
  keeps its own `SOURCE_EXCLUDES` / `scan_tree()` mirror of payload
  exclusions. It must be updated **separately** (outside this worktree) to
  match the new `TOP_LEVEL_SOURCE_EXCLUDES` / `NESTED_SOURCE_EXCLUDES` /
  `is_excluded_source()` boundary. It was not modified here.
- Proof of bridge runtime loadability depends on running the opt-in
  `QS_KDE_OFFSCREEN_TESTS=1` bridge load probe in a safe environment.


---

## Targeted safety remediation (round 2)

After round 1 four additional defects were independently reproduced by
executing the delivered recovery functions against disposable directories.
Each was treated as a confirmed regression case. The fixes below are
surgical; the installer architecture, journal/manifest transaction model,
ownership markers, recovery guarantees and rootless per-user installation
are unchanged.

Additionally, a concurrency review of the first-install recovery branches of
`cmd_repair` and `cmd_uninstall` identified a locking race that was confirmed
and fixed.

### R1 — invalid journal must fail closed

**Root cause.** `load_journal()` returned `None` for a malformed, unreadable,
or foreign journal. `reconcile_pending_transaction()` then reported an empty
failure list, so the next mutating command could treat the journal as absent
and overwrite unresolved transaction evidence.

**Fix.**

- `load_journal()` now returns `None` **only** for a genuinely absent journal
  (`FileNotFoundError`/`NotADirectoryError`). Every other failure (symlink
  journal, unreadable file, malformed JSON, non-object JSON) raises
  `InstallerError` and leaves the file untouched.
- New `_validate_journal()` validates schema, `app`, transaction identity
  (`txid`), operation (`install`/`update`/`deactivate`), version (and
  `previous_current` when present), boolean flags, absolute-or-null backup,
  `had_target`/backup consistency, and the deactivate `preferred` flag
  **before any mutation**.
- `reconcile_pending_transaction()` surfaces the validation error as a
  reconciliation failure, so `_require_reconciled()` blocks `install`,
  `update`, `rollback`, `activate`, and `deactivate`. `repair` and `uninstall`
  propagate the error; `doctor` reports it as a `[BROKEN]` consistency
  problem.
- The invalid journal is never rewritten or removed by the failing command.

**Regression coverage.** `TestJournalFailClosedAB003`
(`test_invalid_journals_fail_closed_everywhere`,
`test_symlinked_journal_is_rejected_and_left_untouched`) and
`TestFirstInstallInvalidJournalAB003`
(`test_invalid_journal_blocks_first_install_debris_cleanup`).

### R2 — false success during recovery

**Root cause.** `_restore_current()` swallowed `OSError` from `os.replace()`.
`_recover_transaction()` therefore reported no failures and cleared the
journal while the `current` symlink was left dangling / wrong. Best-effort
helpers (`remove_if_ours()`, `clear_journal()`, `clean_stale_staging()`) could
likewise hide incomplete work.

**Fix.**

- `_restore_current()` now returns an error string (never swallows), and
  verifies the committed release marker and the restored pointer before
  reporting success.
- Added `_committed_release_problem()` and `_current_pointer_problem()`; the
  committed and uncommitted recovery branches verify both the committed
  generation and the `current` pointer before declaring convergence.
- For an uncommitted cross-version failure the pointer is relinked to the
  committed generation in Phase A **before** the uncommitted tree is removed,
  so the pointer can never be left dangling.
- `clear_journal()` raises on unlink failure or a surviving path;
  `remove_if_ours()` returns an error string instead of silently swallowing;
  `clean_stale_staging()` and `reclaim_trash()` return `(removed, failures)`.
- The journal is cleared only when every required restoration/cleanup step
  succeeded. `cmd_repair()` stops before any unrelated plan mutations when
  `_recover_transaction()` reports a blocking failure.

**Regression coverage.** `TestVerifiedRecoveryConvergenceAB003`:
`test_pointer_restore_failure_is_not_reported_as_success` (injects
`PermissionError` into `os.replace`), `test_clear_journal_failure_is_reported_and_journal_kept`,
`test_repair_stops_unrelated_mutations_after_recovery_failure`.

### R3 — intermediate symlink escape

**Root cause.** `_backup_problem()` relied on lexical `abspath` containment
and a final-component symlink check. A `.trash/redirect` symlink pointing
outside the managed trash made `.trash/redirect/v1` pass validation, and the
committed reclaim path then deleted the external fixture through
`safe_rmtree()`.

**Fix.**

- Added `_managed_child_problem(path, parent)`: the target must be a direct
  child of the expected parent, the parent must not be a symlink, the parent
  must resolve to itself, the real parent of the target must equal the real
  parent, and the final component must not be a symlink.
- `safe_rmtree()` / `safe_rmfile()` and `_backup_problem()` use this check, so
  intermediate-component traversal is rejected for **both** pre-commit
  restore and post-commit reclaim.
- `reclaim_trash()` skips symlink entries and refuses a symlinked trash root,
  and returns per-entry failures instead of silently ignoring errors.
- `find_trashed_release()` applies the same containment check (and rejects a
  symlinked trash root). `Paths._reject_managed_symlinks()` also rejects a
  symlinked `.trash`.

**Regression coverage.** `TestTrashContainmentAB003`:
`test_precommit_restore_rejects_symlinked_trash_traversal`,
`test_committed_reclaim_rejects_symlinked_trash_traversal`,
`test_reclaim_trash_is_marker_scoped_and_skips_symlinks`,
`test_reclaim_trash_refuses_symlinked_trash_root`.

### R4 — committed autostart convergence

**Root cause.** A committed install/update manifest could request autostart
while the deferred autostart file had not yet been written (crash after the
manifest commit). `_recover_transaction()` cleared the journal and reported
success without materializing the committed intent.

**Fix.**

- New `_reconcile_committed_autostart()` runs in the committed branch of
  `_recover_transaction()`: when the manifest requests autostart (and is not
  deactivated), it materializes the installer-tagged entry, records ownership,
  and returns `manifest_changed` so the caller persists the manifest before
  clearing the journal.
- It never resurrects disabled intent (deactivate commits and
  `deactivated=true` skip it) and never overwrites a foreign autostart file
  (it reports a blocking failure and retains the journal).
- Because recovery runs through `_require_reconciled()` for every mutating
  command, a subsequent `activate` (not only explicit `repair`) completes the
  committed autostart obligation.

**Regression coverage.** `TestAutostartRecoveryAB003`:
`test_committed_deferred_autostart_materialized_by_mutating_command`,
`test_repair_materializes_committed_deferred_autostart`,
`test_committed_autostart_recovery_never_overwrites_foreign_entry`,
`test_committed_deactivate_recovery_does_not_resurrect_autostart`.

### Locking race — revalidate under the lock

**Root cause.** `cmd_repair()` and `cmd_uninstall()` chose the first-install
recovery branch from a manifest/journal observation made **before** acquiring
`InstallerLock`. A concurrent installation committing between that
observation and lock acquisition could then be deleted by the stale
first-install recovery (`_recover_first_install`).

**Fix.**

- Both commands now acquire `InstallerLock(create=False)` and revalidate the
  authoritative manifest/journal state **under the lock** before any
  destructive recovery; the first-install branch is taken only when the
  manifest is still absent under the lock.

**Regression coverage.** `TestLockRaceAB003`:
`test_repair_revalidates_manifest_under_lock` and
`test_uninstall_revalidates_manifest_under_lock` — a mocked race runs a real
committed `install` subprocess inside the lock wrapper's `__enter__`, before
the lock is acquired, then asserts the fresh commit survives (repair) or is
handled as a real committed install (uninstall).

### Crash recovery vs power-loss durability (explicit scope)

The journal uses `fsync` on the journal file and `write_journal()` is atomic
via `os.replace`. The guarantees validated here are **process-crash**
guarantees (SIGKILL injection with proven boundary stamps). They establish
deterministic, idempotent recovery from an interrupted process. They do
**not** constitute a formal power-loss durability proof: directory-entry
`fsync` of the containing directories is not performed/asserted, and no
power-cut / block-device fault injection was run. No power-loss guarantee is
claimed.

### Changed files (round 2)

- `installer/arena_installer.py` — R1–R4 + lock revalidation fixes
  (`load_journal`/`_validate_journal`, `clear_journal`, `remove_if_ours`,
  `clean_stale_staging`, `reclaim_trash`, `_managed_child_problem`,
  `safe_rmtree`/`safe_rmfile`, `_file_is_ours`, `_committed_release_problem`,
  `_current_pointer_problem`, `_restore_current`, `_backup_problem`,
  `_recover_first_install`, `_reconcile_committed_autostart`,
  `_recover_transaction`, `reconcile_pending_transaction`, `cmd_repair`,
  `cmd_uninstall`, `find_trashed_release`, `_consistency_problems`,
  `cmd_doctor`).
- `tests/test_arena_recovery_ab003.py` — 16 new focused behavioural
  regressions (R1–R4 + lock race) on disposable fixtures with controlled
  error injection; all pre-existing tests/assertions preserved.
- `docs/development/AB003_ARENA_RECOVERY_REPORT.md` — this section.

### Validation tier and results (round 2)

Validation tier: **default-safe discovery only**. Runtime opt-in tiers were
explicitly unset; no offscreen QML, nested compositor, live-session, or real
install/activation/uninstall/autostart change was executed. Controlled error
injection ran in-process against disposable temporary `HOME`/`XDG_*` roots.

Commands (opt-ins unset):

```
env -u QS_KDE_OFFSCREEN_TESTS -u QS_KDE_WAYLAND_RIG_TESTS \
    -u QS_KDE_LIVE_SESSION_TESTS -u QS_KDE_ALLOW_LEGACY_RIG \
    python3 -m unittest tests.test_arena_installer \
        tests.test_arena_adversarial tests.test_arena_recovery_ab003 \
        tests.test_isolation_contract

env -u QS_KDE_OFFSCREEN_TESTS -u QS_KDE_WAYLAND_RIG_TESTS \
    -u QS_KDE_LIVE_SESSION_TESTS -u QS_KDE_ALLOW_LEGACY_RIG \
    python3 -m unittest discover -s tests
```

| Check | Before (`beff083d`) | After (branch head) |
| --- | --- | --- |
| Targeted safe suites (4 modules) | Ran 136, OK (skipped=2) | **Ran 152, OK (skipped=2)** |
| `tests.test_arena_recovery_ab003` | Ran 12, OK | **Ran 28, OK** |
| Full safe discovery | Ran 531, errors=1, skipped=43 | **Ran 547, errors=1, skipped=43** |

Per-suite after: `test_arena_installer` 92 OK · `test_arena_adversarial` 22 OK
(skipped=1) · `test_arena_recovery_ab003` 28 OK · `test_isolation_contract`
10 OK (skipped=1).

The single full-discovery error is unchanged and pre-existing/environmental:
`tests/test_safety_defaults.py:436`
`test_verified_wayland_client_env_rejects_unready_non_socket_and_symlink`
(`PermissionError: [Errno 1] Operation not permitted` on `socket.bind()`).
The sandbox blocks all `AF_UNIX` `bind()`; that test and
`tests/qs_test_env.py` are unmodified by AB-003. It is not an Arena
regression.

### Remaining failures, limitations and uncertainties (round 2)

1. The single default-discovery `AF_UNIX bind()` EPERM error is a sandbox
   limitation, unrelated to Arena (unchanged from round 1).
2. Duplicate-instance prevention (`--no-duplicate`) remains an open design
   item (would change the argv pinned by an existing launcher regression
   test).
3. Bridge **runtime plugin loadability** is still not proven by default-safe
   tests; it requires the opt-in offscreen bridge load probe.
4. Power-loss durability is not claimed (see scope note above); only
   process-crash recovery was validated.
5. `reclaim_trash()` / `safe_rmtree()` containment rules assume the managed
   `.trash` and `releases/` directories are not replaced by symlinks; direct
   symlinks are rejected, and intermediate-component traversal is rejected by
   `_managed_child_problem()`. A TOCTOU replacement by a hostile concurrent
   local user is out of scope (single-user rootless installation model).
6. No real Quickshell kill, install, activation, uninstall or autostart
   mutation was executed (prohibited by the task's hard rules).

### Integration dependencies (round 2)

- Unchanged from round 1: the external installed-runtime harness keeps its
  own payload-exclusion mirror and must be updated separately; bridge runtime
  loadability depends on the opt-in probe.
- Any external tooling that consumed `reclaim_trash()` or
  `clean_stale_staging()` as list-returning helpers must now consume the
  `(removed, failures)` tuple (internal-only call sites were updated).
