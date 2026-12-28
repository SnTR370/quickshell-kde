# quickshell-kde Arena Installer

A secure, transactional, per-user installer and uninstaller for
quickshell-kde. It installs frozen releases into versioned directories,
keeps an atomic `current` pointer, and never touches your configuration,
your Plasma session, or other Quickshell installations.

```
usage: arena_installer.py COMMAND ...

commands:
  install    install a release from a checkout directory or tar archive
  update     install a release over an existing installation
  rollback   switch 'current' back to the previous release
  uninstall  remove everything the installer owns
  repair     repair interrupted/partial state (pointer, launcher, leftovers)
  deactivate disable autostart and hand the session back to Plasma
  activate   reverse a deactivate (restores the recorded autostart choice)
  prune      remove old non-active releases (explicit retention)
  list       list installed releases
  doctor     check runtime dependencies and installation health
  status     show read-only installation and dependency status (--json)
```

## Arena Manager (Standalone Graphical Interface)

For everyday installation, updates, rollback, repair, and removal without
cloning the repository or using the CLI, download the standalone **QS-KDE Arena
Manager** portable `x86_64` AppImage from the independent `arena-manager-v*`
release on GitHub Releases:

```sh
sha256sum -c QS-KDE-Arena-Manager-0.1.1-x86_64.AppImage.sha256
chmod +x QS-KDE-Arena-Manager-0.1.1-x86_64.AppImage
./QS-KDE-Arena-Manager-0.1.1-x86_64.AppImage
```

- **Independent of QS-KDE:** Arena Manager bundles PySide6/Qt Quick and the
  trusted Arena Installer CLI inside the AppImage. It does not depend on
  `shell.qml`, `~/.local/share/quickshell-kde/current`, or a running QS-KDE
  session, so it stays usable for rollback, repair, or uninstall even if a
  shell release fails to start.
- **Host environment isolation:** `AppRun` preserves original host library and
  Qt paths (`ARENA_ORIG_*`) and restores them before launching
  `~/.local/bin/quickshell-kde` or running host tool checks.
- **FUSE-free fallback:** If FUSE is unavailable, pass
  `--appimage-extract-and-run`.
- **Running from a source checkout (requires `PySide6`):**
  `./installer/arena-manager`
- **Bundled licenses & redistribution:** See
  [installer/packaging/THIRD_PARTY_NOTICES.md](packaging/THIRD_PARTY_NOTICES.md)
  (also included inside the AppImage under
  `usr/share/licenses/qs-kde-arena-manager/`).
- **Known `v0.1.1` release-selection limitation:** The immutable `arena-manager-v0.1.1`
  AppImage was built before shell release discovery was decoupled from GitHub's
  repository-wide `/releases/latest` endpoint and extended with multi-page
  pagination. Once `arena-manager-v0.1.1` is promoted to repository-level Latest,
  the `v0.1.1` binary still excludes `arena-manager-*` and selects `ab.0.1` first
  by `published_at` (with a `"Published"` label), **however** if a newer
  experimental shell pre-release is published before the next Manager release
  (`v0.1.2+`), `v0.1.1` would sort that newer pre-release ahead of `ab.0.1`
  (and `v0.1.1` queries only the first 30 releases). Both limitations are fixed
  in the repository for future Manager builds.

Every mutating command accepts `--dry-run` (print the plan, change
nothing). `install`/`update` accept `--version ID`,
`--enable-autostart` (autostart is **off** by default), `--build-bridge`
(build the optional native KWin bridge) and `--allow-incompatible`
(proceed despite a declared runtime incompatibility). `prune` requires
`--keep N`.

For the common path there is a root-refusing bootstrap at the repository
root:

```sh
./install.sh                 # install this checkout for the current user
./install.sh --dry-run       # show the plan only
./install.sh --build-bridge  # include the optional native bridge
./install.sh doctor          # forward any installer command
```

It refuses to run as root, requires Python 3.9+, and delegates every
action to `arena_installer.py`.

## Install layout

```
$XDG_DATA_HOME/quickshell-kde/          (default: ~/.local/share/quickshell-kde)
├── releases/<version>/                 frozen release trees (immutable once activated)
│   └── .quickshell-kde-release         release marker (ownership proof)
├── releases/.staging-<id>/             transient staging (cleaned by the next install)
├── current -> releases/<version>       atomic pointer, swapped with rename(2)
├── .trash/                             rollback safety during re-installs
├── .transaction.json                   active process-crash recovery journal (cleared on commit)
├── manifest.json                       installation manifest (owned paths and commit token)
└── .lock                               flock(2) against concurrent installs

~/.local/bin/quickshell-kde             generated sh launcher (start / scoped 'kill')
~/.config/autostart/quickshell-kde.desktop   only with --enable-autostart
```

Your user configuration lives in `~/.config/quickshell-kde/` and is read
by the shell itself; the installer never reads, writes or deletes it.
Uninstall preserves it and tells you where it is.

## How a transaction works

1. Any pending `.transaction.json` journal is reconciled first; if it
   cannot be reconciled cleanly, the command fails closed and points you
   at `repair`.
2. The source (checkout directory or tar archive) is scanned. Symlinks,
   special files, `.git/`, `__pycache__/`, `.rig/`, tests and project
   docs are rejected or excluded; a tree without `shell.qml` is refused.
3. Content is copied into `releases/.staging-<id>/` and re-verified
   (file count, `shell.qml`, marker) while the old release is still active.
4. A validated `.transaction.json` journal is persisted (`tmp + fsync +
   rename`) before any destructive mutation, recording the transaction ID
   and previous committed state.
5. The launcher (and autostart entry, if requested) is written via
   `tmp + rename` (refusing to overwrite foreign files), the staging
   directory is moved into `releases/<version>`, and `current` is swapped
   atomically.
6. The manifest is updated atomically (`tmp + fsync + rename`) with the
   matching transaction ID. **Manifest persistence is the durable commit
   boundary.** On process crash before commit, `repair` (or the next
   mutating command) rolls back to the last committed generation; on
   process crash after commit, it honors the committed generation and
   reclaims leftovers (`.trash`, stale staging) before clearing the
   journal. Power-loss durability is not claimed.

## Dependency diagnostics

`doctor` is version-aware where a version is documented:

- Required runtime tools are presence-checked; **quickshell** is also
  version-checked against the documented floor (`0.3.2`). An older
  Quickshell is a failure, not a note.
- Recommended tools are reported but never fail the check.
- Optional native-bridge **build components** (CMake, a C++17 compiler,
  Qt6 `Qml`/`DBus` dev headers, Qt ≥ 6.6) are reported separately; they
  are only needed for `--build-bridge`.
- The current release's bridge artifact state is reported as absent,
  partial (one `.so` missing) or complete.

`install`/`update` print a warning (without blocking) when required
runtime tools are missing, and refuse a release whose `release.json`
declares `min_installer_schema` newer than this installer or a
non-Linux `platforms` list.

## Compatibility metadata (optional)

`release.json` may add any of these fields; absent fields are ignored:

```json
{
  "version": "ab.0.1",
  "min_installer_schema": 1,
  "platforms": ["linux"],
  "quickshell_min": "0.3.2"
}
```

A declared `quickshell_min` above the detected version is a **blocker**
unless `--allow-incompatible` is passed (then it is printed as an
explicitly accepted risk). An undeterminable Quickshell version is a
warning, not a blocker. Hard incompatibilities (installer schema,
non-Linux) are always refused; the previous release stays active.

## Native KWin event bridge (optional)

The event bridge is two `.so` files built from `services/kwin/bridge/`
that must ship together (`RUNPATH=$ORIGIN`). The installer supports three
states:

- **No bridge in the source**: install normally; the shell uses the
  snapshot fallback.
- **Both artifacts prebuilt in the source**: they are scanned and shipped
  like any other file. A *partial* pair (only one `.so`) or a non-ELF file
  is refused rather than silently shipping a broken bridge.
- **`--build-bridge`**: builds out-of-tree with CMake and copies both
  artifacts into the staged release before activation. Missing build
  components or a build that does not produce both files fails the
  transaction before the commit point; the previous release stays active.

The check is static (both files present, non-empty, ELF magic). It does
**not** prove ABI compatibility with the running Quickshell's Qt build;
use the documented offscreen load check in `services/kwin/bridge/README.md`
for that.

## Activation and returning to Plasma

- `deactivate` removes the installer-owned autostart entry (if any),
  records that choice, and leaves every release, the launcher and your
  configuration in place. It never signals a running shell — stop the
  instance you started yourself, then log out/restart to return to your
  normal Plasma desktop.
- `activate` reverses it: it restores autostart only if it was enabled
  before (or `--enable-autostart` is passed) and never overwrites a
  foreign autostart file. Repeated deactivate/activate cycles preserve
  the recorded preference.
- Autostart remains **off** unless you opt in.

## Retention

Releases are never pruned automatically. `prune --keep N` removes old
releases beyond the newest N **removable** ones, and always protects the
manifest's `current`, `previous`, and whatever the live `current` symlink
points at. It refuses to run when installation state is inconsistent and
verifies each deleted tree's boundary and release marker.

## Version selection

`--version` wins; otherwise `release.json` (`{"version": "…"}`) in the
source root; otherwise `git describe --tags --always --dirty` if the
source is a git checkout; otherwise a `vYYYYMMDD-HHMMSS` timestamp.
Versions must match `[A-Za-z0-9][A-Za-z0-9._+-]{0,63}`.

## Typical session

```bash
# from a checkout or an archive, into your user account:
python3 installer/arena_installer.py install ~/Projects/quickshell-kde
python3 installer/arena_installer.py doctor
~/.local/bin/quickshell-kde          # start the shell

# upgrade, then decide you do not like it:
python3 installer/arena_installer.py update quickshell-kde-0.2.tar.gz
python3 installer/arena_installer.py rollback

# leave:
python3 installer/arena_installer.py uninstall --dry-run
python3 installer/arena_installer.py uninstall
```

Dependencies are never installed automatically — no sudo, no pacman,
no paru, no remote scripts. `doctor` lists what is missing and which
package provides it (Arch package names; adapt for your distribution).

## Safety model

- **Ownership**: only paths recorded in `manifest.json` are ever
  deleted, and each one is re-validated at uninstall time (release
  directories must sit under `releases/`, be real directories, and
  carry a matching marker; the launcher and autostart files must carry
  the installer tag; nothing is followed through symlinks).
- **No symlink escapes**: sources containing symlinks are rejected;
  archive members that are symlinks/hardlinks or contain `..`/absolute
  paths are rejected before extraction; a `~/.local/share/quickshell-kde`
  that is itself a symlink is refused.
- **No unsafe roots**: `HOME=/`, non-absolute `XDG_DATA_HOME`, or an
  installation root colliding with `HOME`/`XDG_DATA_HOME` are refused.
- **Concurrency**: an flock on `.lock` serializes installs; a second
  concurrent installer exits with an error instead of racing.
- **Compiled KWin bridge is optional**: both `libkwineventbridgeplugin.so`
  and its sibling `libkwineventbridge.so` (`RUNPATH=$ORIGIN`) must be
  present together. The installer refuses a partial or non-ELF set,
  ships a prebuilt pair as-is, or builds both with `--build-bridge`.
  Without a valid pair the shell keeps its documented snapshot-based
  fallback. `doctor` reports absent/partial/complete; it does not claim
  Qt ABI compatibility (see the offscreen load check).
- **Autostart off by default**: nothing is added to
  `~/.config/autostart` unless `--enable-autostart` is passed.
- **No lock side effects**: commands other than `install`/`update` use a
  non-creating lock, so a `--dry-run` or a failed read-only command never
  creates installation state.

## Recovery

| Symptom | Recovery |
| :--- | :--- |
| install was interrupted (SIGKILL/power loss) | run `install` again — stale `.staging-*`/`current.tmp-*` leftovers are cleaned first; `doctor` lists them |
| `current` is dangling after a crash | run `repair` (restores the manifest's committed release and relinks); `doctor` explains what is wrong |
| launcher missing/broken after a crash | `repair` regenerates it (and refuses to overwrite a foreign file) |
| same-version reinstall interrupted (tree in `.trash`) | `repair` restores the parked tree from `.trash` |
| want the session back without uninstalling | `deactivate` (autostart off); `activate` reverses it |
| old releases piling up | `prune --keep N` (explicit; current/previous always kept) |
| release dir exists but not in manifest | `doctor` flags it as an orphan; `uninstall` will **not** delete it; installing the same version takes it over |
| wrong release active | `rollback` (ping-pongs `current`/`previous`), or `install --version <id>` any listed version |
| locked out by `.lock` | only if another installer is truly running; do not remove a lock file while another installer may hold it |
| launcher broken/missing | re-run `install`; the launcher is regenerated on every install/update |

Manual repair of last resort: `manifest.json` is plain JSON — the
`releases/` trees are self-contained, so `quickshell -p
<releases-dir>/shell.qml` runs any of them directly.

## Supported platforms

- Linux, KDE Plasma 6 / KWin Wayland (the shell's own requirement).
- Python **3.9+**, standard library only, for the installer itself.
- Runtime dependencies of the *shell* (Quickshell 0.3.2+, qdbus6,
  kdotool, gio, dbus-monitor, wpctl, loginctl, …) are listed and
  diagnosed by `doctor`; see the dependency table in the repository
  `README.md`. Arch package names are used as hints.
- Per-user only: everything lives under `$XDG_DATA_HOME`,
  `$XDG_CONFIG_HOME` and `~/.local/bin`. No root, ever.

## Security limitations (be honest about these)

- The installer copies whatever the source contains; it validates
  *structure* (no symlinks, no special files, `shell.qml` present), not
  *content*. Install only from sources you trust — the shell executes
  QML/JS and spawns helper processes.
- The manifest is not signed or tamper-proof. An attacker who can write
  to your `~/.local/share` can already replace the shell itself; the
  marker/tag re-validation at uninstall time defends against *accidents*
  (and naive scripts), not against a hostile local user.
- Advisory flock only protects against other *arena installer*
  processes, not against manual edits to the managed tree.
- Transaction journaling (`.transaction.json`) with manifest commit-token
  reconciliation provides deterministic, fail-closed **process-crash**
  recovery (validated under SIGKILL boundary injection). Power-loss
  durability (containing-directory `fsync` / block-device fault injection)
  is not claimed. Run `doctor` and `repair` after any unexpected shutdown.
- `--build-bridge` proves only that both ELF files were produced. ABI
  compatibility with the running Quickshell's Qt build is not verified by
  the installer; a mismatched plugin fails to load and the shell falls
  back to snapshots.
- `prune` deletes only marker-validated directories inside `releases/`,
  but it is still a destructive, explicit action with no undo.
- `--enable-autostart` writes one `.desktop` file; it does not
  integrate with systemd user units or Plasma's session restore.
