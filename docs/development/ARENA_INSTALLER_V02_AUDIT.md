# Arena Installer v0.2 — audit and scope

Date: 2026-12-09
Baseline: `a.b-0.02v` (6275898)
Branch: `feat/arena-installer`

## Preflight evidence

- Feature worktree: `~/Projects/quickshell-kde-arena-installer`.
- `feat/arena-installer` was at 667aabc, which is an **ancestor** of the
  release baseline 6275898. Rebased onto 6275898 (no replay needed; the
  v0.1 installer commit is already contained in the baseline).
- Installer source is byte-identical between 667aabc and 6275898.
- Baseline tests: `python3 -m unittest tests.test_arena_installer` → 47/47 OK.
- Default discovery: `python3 -m unittest discover -s tests` → 452 OK, 42 gated skips.

## What already works (v0.1)

Transactional per-user install with staging + atomic `current` symlink,
ownership manifest, safe uninstall, rollback ping-pong, flock, archive
hardening, interrupted-run cleanup, `doctor`, `list`, `--dry-run`.

## Demonstrated gaps (v0.2 scope)

1. **Dependencies are presence-only.** `doctor` uses `shutil.which` and never
   checks versions; `docs/INSTALLATION.md` admits this ("checks executable
   availability, not every service or version requirement"). The documented
   runtime floor is Quickshell 0.3.2+, Qt 6.
2. **No build-component handling.** The optional native KWin event bridge
   (`services/kwin/bridge/`) must be built manually and copied into the
   checkout before install. The installer neither builds it nor diagnoses
   build prerequisites, and a partial `.so` pair is not detected.
3. **No compatibility gate.** `release.json` is read only for `version`;
   a release requiring a newer installer schema or an unsupported platform
   is installed blindly.
4. **No partial-state repair command.** `doctor` detects a dangling
   `current` or missing launcher but the user has to hand-edit; only a full
   reinstall repairs it.
5. **Activation is one-way in practice.** There is no reversible
   activate/deactivate for autostart, so "return to Plasma" is guidance
   only, not an installer action.
6. **No retention control.** Releases accumulate without bound.
7. **No single entrypoint.** Every action requires the full
   `python3 installer/arena_installer.py ...` incantation.

## v0.2 deliverables

- Version-aware dependency diagnostics (Quickshell floor, Qt, build tools).
- Optional native bridge build integrated transactionally (`--build-bridge`),
  including both-`.so` verification and actionable failures.
- `release.json` compatibility gating.
- `repair` command for interrupted/partial state (conservative, dry-runnable).
- `deactivate` / `activate` (autostart-only, never kills processes).
- `prune --keep N` (explicit only; never removes current/previous).
- `install.sh` root-refusing bootstrap.
- New tests + an isolated end-to-end lifecycle run.

## Audit findings resolved in v0.2

| Finding | Resolution | Regression test |
| --- | --- | --- |
| Symlink swap then manifest write failure | `activate` returns the trash path; `cmd_install` restores the previous pointer and removes/restores the tree on save failure | `TestTransactionConsistency` (3 tests) |
| Interrupted same-version replacement | old tree parked in `.trash` is recovered by `repair` | `test_repair_recovers_interrupted_same_version_replacement` |
| Crash between activation and manifest persistence | manifest stays authoritative; `repair` relinks to its committed release, never the orphan | `test_repair_uses_manifest_not_orphan_as_source_of_truth` |
| Prune could delete live target | protects manifest current/previous **and** the real symlink target; refuses inconsistent state | `TestPrune` |
| Repeated deactivate lost preference | `autostart_preferred` preserved across calls | `test_repeated_deactivate_preserves_preference` |
| Foreign autostart overwrite | `activate` routes through `write_autostart` which refuses foreign files | `test_activate_never_overwrites_foreign_autostart` |
| Silent incompatible activation | `quickshell_min` is a blocker unless `--allow-incompatible`; unknown version is a warning | `TestCompatibilityGate` |
| Partial/non-ELF bridge shipped | static both-files + ELF-magic validation; partial prebuilt refused | `TestBridgeBuild` |
| Stub CMake mistaken for compilation proof | real out-of-tree build performed in isolated HOME; stub tests only cover plumbing | manual evidence below |
| Dry-run/failed command created state via lock | `InstallerLock(create=False)` for read/repair commands | `TestNoStateOnAbsentInstall` |
| Failed cleanup reported as success | repair re-checks leftover existence and reports failures | implementation + review |

## Final validation (2026-12-09)

- `python3 -m py_compile` installer + tests: OK.
- `sh -n install.sh`: OK.
- `tests.test_arena_installer`: **92 tests, OK** (47 v0.1 + 45 v0.2).
- `python3 -m unittest discover -s tests`: **497 tests, OK, 42 gated skips**.
- Isolated real-repo lifecycle (temp HOME, spaces in path):
  install → update → rollback ×2 → deactivate → activate → repair →
  prune → doctor OK → uninstall; user config preserved; data root clean.
- Real native bridge build (not a stub) in an isolated HOME: both ELF
  `.so` produced and shipped; `doctor` reports complete; offscreen
  `qml` load check returns `BRIDGE-CHECK:READY`.

## Non-goals / preserved rules

No root/sudo, no package installation, no network, no Plasma/session
mutation, no rewrite of the v0.1 transactional core, no changes to dock or
rendering, no merge to `main`.
