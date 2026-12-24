# KWin event bridge (compiled QML plugin)

This directory contains the compiled Qt6 QML plugin behind the event-driven
window state (P0 #9) and, since 2026-12-06, window activation and
active-output events (see `docs/development/KWIN_EVENT_DRIVEN_2026-12-06.md`).
`WindowService.qml` loads `BridgeHost.qml` (here) through a `Loader` in every
live KWin session (independent of the Intellihide setting); the plugin exports
the `KWinEventBridge` QML element that receives live window events from a
resident KWin script (`services/kwin/scripts/kwin-event-bridge.js`) over
D-Bus. The script reports which native event signals it connected
(`activeEvents`/`outputEvents` snapshot fields) and, right after each
snapshot, sends one handshake `active`/`output` record. The shell's
suppression is **arrival-based**: a fallback poll is only demoted once a
genuine record has actually passed this plugin end-to-end, and every new
snapshot (new generation), desync or bridge drop unproves the flags until
the next handshake. Note: on KWin 6.8.3 the scripting wrapper exposes no
output-change signal at all — the output path gracefully reports `false`
and its 3 s poll keeps running (`workspace.activeScreen` is the real
scripting property for the active output name, but it has no change signal
and can never replace polling).

## Protocol compatibility (rebuild required for the extension)

The standalone `active`/`output` records are a **protocol-2 extension**.
The plugin substitutes `__PLUGIN_PROTOCOL__` into the script template with
the protocol it implements (see `kPluginProtocol` in `kwinbridge.cpp`), and
the template connects/sends the extension only when that number is >= 2.
A plugin built before the token existed performs no substitution; the
template then reads the identifier as undefined (`typeof` is safe on
undeclared ids) and sends **v1 records only** — so an old plugin keeps fully
functional legacy behavior: no record is ever rejected, no sequence number
is consumed invisibly, and no desync/reload storm can occur. The extension
(polling reductions for activation events) requires a plugin rebuilt from
the current sources. Both runtime test rigs detect a stale build (the token
string is absent from the binary) and skip with a rebuild hint.
`tests/test_kwin_bridge_reliability.py` proves the old-plugin contract by
executing the template without substitution.

## Reliability layers and retry behavior (AB-003, 2026-12-23)

Readiness is **layered**; only the last layer may suppress fallback polling
(see `docs/development/AB003_KWIN_BRIDGE_RELIABILITY_REPORT.md`):

| Layer | Source | Meaning |
|---|---|---|
| `active` | plugin | bus endpoint registered (transport initialized) |
| `connected` | plugin | `org.kde.KWin` currently has an owner |
| `scriptLoaded` | plugin | KWin accepted `loadScript` + `run` for the **current generation** |
| `snapshotSeen` | plugin | the shell's merge layer **applied** a snapshot payload of this generation (confirmed through `noteSnapshotApplied()`) |
| `bridgeActive` | `WindowService.qml` | transport up **and** `WindowService` itself observed a snapshot → bridge is authoritative |

- `WindowService` gates on **its own arrival observation**, not on the plugin's
  claim, so a stale-but-working protocol-1 binary is never demoted.
  `scriptLoaded` is read `=== true` (undefined on an old binary = "not
  reported", never a hard gate). The plugin exposes no combined `ready` flag:
  the composition lives in the consumer and cannot drift.
- `noteSnapshotApplied()` is an **in-process QML call**, not a D-Bus member: it is
  `Q_INVOKABLE` (not a slot, not `Q_SCRIPTABLE`), so `record()` stays the only
  bus-exported method. The QML guards it with `typeof`, so a plugin binary that
  predates it keeps working (its deadline stays envelope-driven, as before).
- **Bounded D-Bus (K1):** every `org.kde.KWin` call is a `QDBusMessage`
  `bus.call(..., QDBus::Block, timeout)` — `QDBusInterface` is not used, because
  its constructor performs an implicit synchronous `Introspect` that
  `setTimeout()` cannot bound. The unload/load/run sequence additionally runs
  under a total `kLoadBudgetMs` budget, so a hung KWin cannot freeze the GUI
  thread for the sum of the individual timeouts. The GUI thread is still
  blocked for up to that budget; there is no asynchronous load lifecycle. The
  arithmetic lives in `dbusbudget.h` (`qsbridge::boundedCallTimeoutMs`, Qt-free
  so the tests compile and execute it): each call computes one strictly
  positive timeout, and a budget of zero or less aborts the sequence instead of
  passing a non-positive timeout — Qt would read a negative value as "use the
  default timeout" (25 s).
- **Reload backoff (K2):** 200 ms doubling to a 5000 ms cap. It is reset **only**
  when `record()` accepts a validated record (healthy traffic), never when a
  load is merely accepted — otherwise a persistent post-load desync would retry
  at the minimum delay forever.
- **Arrival deadline (K5):** after an accepted load the plugin arms one
  single-shot `kSnapshotArrivalMs` deadline. A snapshot the consumer **applied**
  cancels it (not merely one whose envelope passed validation — the merge layer
  can reject the payload, and a rejected snapshot must not disarm recovery); if
  it expires, the plugin emits `desynchronized("no-snapshot")` and queues one
  reload. Stale callbacks, wrong generations and unrelated records cannot
  satisfy it, and reloads can neither overlap nor stack retry timers.
- **KWin owner replacement (R1):** a direct owner swap (nonempty → nonempty,
  with no intermediate empty owner) never changes `connected`, so the plugin
  invalidates the stream itself and emits
  `desynchronized("kwin-owner-replaced")` to force the shell to drop cached
  authority and every event proof. Duplicate watcher signals for the owner we
  are already bound to are ignored (no invalidation, no reload).
- **Cleanup ownership (R4):** `m_scriptRegisteredInKWin` records that KWin may
  hold a script under our stable plugin name — set as soon as `loadScript`
  returns an id, so a load that then fails at `run()` is still unloaded by
  `stop()`. It is cleared only by a confirmed unload or by the owning KWin
  instance disappearing, and is independent of the readiness flags. Only our own
  stable plugin name is ever passed to `unloadScript`.
- **Script signal lifetime (K4):** the resident script disconnects and prunes a
  window's signal handlers on `windowRemoved` and epoch-guards each registration,
  so JS bookkeeping is bounded by live windows and a re-introduced window
  identity cannot emit duplicate `update` records. This is JS-side hygiene, not
  a native `Window` leak (KWin owns those QObjects).

**Rebuild required** for the backoff fix, the arrival deadline and the two new
properties. With a pre-AB-003 binary the shell still behaves correctly: the
gate is arrival-based, so nothing regresses — you just keep the old retry and
blocking behavior.

## What is committed vs. built

| File | Committed | Notes |
|------|-----------|-------|
| `kwinbridge.h/.cpp`, `CMakeLists.txt` | yes | plugin sources |
| `BridgeHost.qml` | yes | Loader host used by WindowService |
| `qmldir`, `kwineventbridge.qmltypes` | yes | module registration (`optional plugin`) |
| `libkwineventbridgeplugin.so`, `libkwineventbridge.so` | **no** | built locally, see below |

The binaries are **not** committed: they are specific to the local Qt build
and CPU, and committing them would ship machine-specific artifacts that can
break on any other system. The `qmldir` registers the plugin as
`optional plugin kwineventbridgeplugin`, so a checkout without binaries is
still valid QML.

## Build requirements

- Linux, CMake >= 3.21, a C++17 compiler
- Qt6 >= 6.6 with the **Qml** and **DBus** modules and their development
  headers (e.g. `qt6-base-dev`, `qt6-declarative-dev` on Debian/Ubuntu,
  `qt6-base`/`qt6-declarative` on Arch)
- No KDE/Plasma libraries — the plugin only talks D-Bus to
  `org.kde.KWin` at runtime

## Build and install (into this checkout)

From the repository root:

```sh
cmake -S services/kwin/bridge -B /tmp/kwineventbridge-build -DCMAKE_BUILD_TYPE=Release
cmake --build /tmp/kwineventbridge-build -j4
cp /tmp/kwineventbridge-build/libkwineventbridgeplugin.so \
   /tmp/kwineventbridge-build/libkwineventbridge.so \
   services/kwin/bridge/
```

The two `.so` files **must be copied together** into this directory: the
plugin's runpath is `$ORIGIN`, so it loads its sibling backing library
`libkwineventbridge.so` from wherever the plugin itself lies.

## ABI requirements

- The plugin links `libQt6Qml.so.6`, `libQt6DBus.so.6`, `libQt6Core.so.6`
  (Qt 6 minor versions keep ABI compatibility within the Qt 6 series for
  these modules).
- The plugin must be built by the **same major Qt 6 line** the running
  Quickshell uses. A plugin built against a different Qt build (e.g. a
  distro Qt vs. a self-compiled Quickshell against another Qt) fails to load.

## Availability check and fallback

To check whether the plugin loads in your Quickshell's Qt (run from the
repository root; use your Qt 6 `qml` runtime — on Arch that is
`/usr/lib/qt6/bin/qml`, `/usr/bin/qml` may be the Qt 5 one):

```sh
cat >/tmp/bridge-check.qml <<EOF
import QtQuick
Item {
    Loader {
        source: "$(pwd)/services/kwin/bridge/BridgeHost.qml"
        onStatusChanged: {
            console.log("BRIDGE-CHECK:" + (status === Loader.Ready ? "READY" : "ERROR"));
            Qt.exit(status === Loader.Ready ? 0 : 3);
        }
    }
}
EOF
QT_FORCE_STDERR_LOGGING=1 qml -platform offscreen /tmp/bridge-check.qml
```

Exit code 0 with `BRIDGE-CHECK:READY` means the plugin loads; exit code 3
with `BRIDGE-CHECK:ERROR` (plus the Qt error message) means it does not.
This uses the same local `file://` load path `WindowService` uses
(`BridgeRecords.resolveBridgeHostUrl(Quickshell.shellDir)` ->
`file://<shellDir>/services/kwin/bridge/BridgeHost.qml`, bypassing
Quickshell's virtual `qs:@/` URL scheme so Qt's `QQmlPluginImporter` resolves
the sibling `.so` files from disk), and is also what
`tests/test_bridge_fallback.py` asserts automatically.

At shell runtime the check is automatic: if the binaries are missing,
unloadable or ABI-incompatible, the `Loader` for `BridgeHost.qml` reports
`Loader.Error`, WindowService logs `KWin event bridge plugin unavailable;
keeping snapshot sync`, and the dock keeps using the pre-existing
snapshot-based sync path (`kdotool kwinscript` snapshots on desktop
changes). Nothing breaks — you only lose the event-driven responsiveness.
