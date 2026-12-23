# AB-003 — Arena Installer v0.2 Recovery Report

Operation: **AB-003 / Arena Recovery**
Worktree: `~/Projects/quickshell-kde-arena-recovery-ab003`
Branch: `fix/arena-recovery-ab003` (task branch only; no push/merge/rebase)

## Branch state

| Item | Value |
| --- | --- |
| Starting SHA | `a50e4709ea0c9fe6211db1099f7996c1f40cd3a8` |
| Release baseline | `62758983a913da8e222dc7699372eddf26f10953` |
| Implementation commit | `03edd2fbfe01a1524f247b15aa99a19278a337b4` |
| Regression-test commit | `ea82dbf68004ca3eb67d50ba76908df5f862ac83` |
| Report commit (branch head) | this commit |
| Working tree after commit | clean |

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
