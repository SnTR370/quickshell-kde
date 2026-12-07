# KWin event-driven optimization — verified audit & design (2026-12-06)

Branch `perf/kwin-event-driven`, base af19eee. Task: eliminate redundant KWin
polling and helper-process churn without inventing state or adding backends.

## Verified root causes (source + live inspection, 2026-12-06)

1. **60 loadScript/unloadScript pairs/min**: `WindowService.syncTimer` (1 s)
   runs `kdotool getactivewindow`. Verified via `strings /usr/bin/kdotool`
   (v0.3.0): every query goes through `org.kde.kwin.Scripting loadScript` →
   `Script<id> run` → `unloadScript`. One poll = one pair + one process.
2. **80 WindowsRunner.Match/min**: `windowScanner` runs at 1 Hz whenever the
   bridge is inactive (bridge was Intellihide-gated; audit machine had it
   disabled) plus membership/action timers.
3. **20/min each for current/desktops/activeOutputName**: KWinService 3000 ms
   timer → `refreshDesktops()` (2 qdbus procs) + `refreshActiveOutput()`.
4. **Method-before-property fallback**: `current` and `desktops` are
   *properties* of `org.kde.KWin.VirtualDesktopManager` (verified by live
   introspection). qdbus6 method calls fall back to property reads.
   `qdbus6 --literal ... Properties.Get ... desktops` prints the SAME
   `[Argument: (uss) ...]` format the existing parser accepts (verified live);
   `Properties.Get ... current` prints the bare id.
5. **Bridge inactive with Intellihide off** and no active-window events, so
   every consumer paid the polling cost.

## Verified native API (installed KWin 6.8.3)

- `/usr/include/kwin/workspace.h`: signals `windowActivated(KWin::Window*)`
  (line 561) and `activeOutputChanged(KWin::LogicalOutput*)` (line 573);
  `Workspace::activeOutput()` exists.
- `/usr/include/kwin/window.h`: `Q_PROPERTY(bool active READ isActive NOTIFY
  activeChanged)`.
- Live D-Bus: `org.kde.KWin.VirtualDesktopManager` signals `currentChanged`,
  `desktopCreated/Removed/desktopDataChanged` exist (not consumed yet; the
  bridge already forwards desktop changes).
- Template connects are feature-detected. **Rig measurement (KWin 6.8.3):**
  the scripting `workspace` object exposes `windowActivated` (the
  activation path works end-to-end), but exposes NEITHER
  `activeOutputChanged` NOR `currentOutputChanged` — both read as undefined
  (the C++ Workspace signals at workspace.h:573 are not forwarded to the
  scripting wrapper). The template tries both spellings; on this KWin the
  output capability reports false and the shell simply keeps its 3 s output
  poll (graceful miss, no reduction). Do not "fix" this by faking the
  signal name.
- Capability proof is **arrival-based**: every snapshot also carries a
  standalone handshake record (`active` with the load-time uuid, `output`
  when readable). Suppression flags turn true only when such a record
  actually passes the compiled plugin end-to-end, and every new snapshot
  (new generation) unproves them until the next handshake arrives. A
  snapshot's `activeEvents`/`outputEvents` claim alone never suppresses
  anything: an older compiled plugin forwards those snapshot fields yet
  rejects the record types.

## Protocol v1 extension (same bridge, same bus contract)

New record types (C++ whitelist adds both):

- `{type:"active", uuid:"{...}"|""}` — from `workspace.windowActivated`
  (null/deleted → "").
- `{type:"output", name:"..."}` — from `workspace.activeOutputChanged`.
- Snapshot gains `active` (uuid of activated window at load, "" if none),
  `activeEvents` (bool: windowActivated connected), `outputEvents` (bool).

`BridgeRecords.applyBatch` surfaces `activeId`/`activeIdRaw`/`outputName`
(null = absent, "" = explicit none), snapshot capability booleans, plus
arrival evidence: `hasSnapshot` (new generation — previous proofs are stale)
and `activeEvent`/`outputEvent` (a genuine non-snapshot record applied).
Strict validation, never membership, never `changed` for states/outputs.
Old plugins never RECEIVE the new types: the template gates every extended
record (handshake and live events) behind the plugin's
`__PLUGIN_PROTOCOL__` substitution, so legacy plugins keep pure v1 traffic
with no rejections and no sequence gaps (see the 2026-12-07 addendum);
script and plugin ship from this repo and are rebuilt together (source-only
builds stay valid via the `optional plugin` loader degradation).

## Ownership decisions

- Active window: bridge events are authoritative while `bridgeActive &&
  bridgeActiveEvents`; kdotool poll demotes to the 5 s bridgeScannerTimer
  reconciliation + explicit refreshes (popup baseline, dock clicks). Without
  the proven capability the original 1 s poll is unchanged.
- `WindowService` stays the single writer of `root.activeWindowId`;
  `KWinService.applyExternalActiveWindow(raw)` only mirrors for the popup
  contract (generation/refreshed semantics untouched — popups still take
  their baseline from a fresh kdotool query).
- `KWinService.externalEventsActive` (written only by WindowService's
  handleBridgeBatch, granted on snapshot/desktop-record ARRIVAL, revoked on
  bridge drop and desync) widens the **desktop** reconciliation timer
  3 s → 30 s while the bridge actually delivers — a bridge whose script
  never loads delivers nothing and the 3 s cadence stays. Active output is
  a separate timer gated on `KWinService.externalOutputEvents` (granted
  only from an *arrived* output record), so its 3 s poll only widens once
  the newer extension is proven. Original cadence returns on any bridge
  drop or stream break.
- Bridge Loader decoupled from Intellihide: `active: root.isLiveKWinSession`.
- `parseWindowsOutput` computes a per-window signature and skips model
  reassignment + `windowsUpdated()` + revision bump when nothing changed
  (still applies active-window invalidation).
- D-Bus: `current`/`desktops` via `org.freedesktop.DBus.Properties.Get`
  (desktops keeps `--literal`); `setCurrentDesktop(id)` uses Properties.Set.

## Static contracts intentionally kept

Exactly three `repeat: true` timers in WindowService (meta-shortcuts
no-new-polling test); bridge membership debounced scanner; snapshot path
authority while bridge down; Intellihide pure logic untouched.

## Pre-existing plugin bug found (fixed here)

`KWinEventBridge::start` registered the bus name
`org.quickshell.kwineventbridge.<sha256[:8] of template path>`. D-Bus
well-known-name elements may not begin with a digit — when the hash does
(this checkout: `7087521e`), `registerService` rejects the name outright and
the bridge could NEVER start in that checkout. The hash element now carries
a `g` prefix (kwinbridge.cpp; mirrored in the integration test derivation),
and both failure paths log `bus.lastError().message()`.

## Verification status (2026-12-06)

- **Done (static/non-runtime):** BridgeRecords node unit suite (40 tests),
  static contract tests (bridge fallback 04/05/06, dock monitor profile
  gate), qmllint on changed QML.
- **Rig evidence obtained before the session's runtime halt:** bridge
  plugin built from source and loaded (previously never built here — see
  bug above); harness start + snapshot + desktop switch + spoofed
  `active`/`output` records reaching the C++ whitelist (`error:sender`, not
  `error:type`), `CAP-ACTIVE:true` and a real window's activation uuid
  arriving as an `active` record; `CAP-OUTPUT:false` on KWin 6.8.3
  (documented above).
- **DEFERRED / UNVERIFIED (runtime measurements halted on host freeze):**
  full integration E2E green run; `tests/test_kwin_call_frequency.py`
  fallback-vs-bridge measurements (helper-call reductions are therefore
  NOT yet measured — theoretical expectation only: getactivewindow 60/min
  → ≈12/min, WindowsRunner.Match → ≈12/min, Properties.Get 40/min →
  ≈4/min, while desktop/output events drive updates); Intellihide/popup
  runtime regressions on real hardware; `Properties.Set current` desktop
  switch against a live KWin (deliberately untested — would mutate a live
  session). Re-run these on a quiet machine before trusting the numbers.

## Reliability fixes (2026-12-07, follow-up to the pre-merge audits)

Two independent audits (session audit + AGY integration audit) confirmed
defects in the 2026-12-06 wave; all are fixed on this branch with
non-runtime regression tests (`tests/test_kwin_bridge_reliability.py`):

1. **Legacy-plugin reload storm (HIGH).** The plugin's `record()` checks
   the type whitelist BEFORE the sequence bookkeeping. A plugin built
   before the extension rejects `active`/`output` records after the script
   already consumed their sequence numbers, so the next accepted record
   gapped → `desynchronized("sequence")` → reload → new snapshot+handshake
   → same gap on the next event: a perpetual ~200 ms–5 s loadScript/
   unloadScript churn with `windowStates` wiped per cycle — precisely the
   churn this branch set out to remove, triggered for every user who
   pulled the new script without rebuilding the (uncommitted, locally
   built — and installer-shipped) plugin. The design claim "an older
   plugin keeps every poll" was true for polling but missed this storm.
   **Fix:** explicit plugin protocol capability. The plugin substitutes
   `__PLUGIN_PROTOCOL__` (=`kPluginProtocol`, currently 2) into the
   template; an unsubstituted template reads the identifier as undefined
   (`typeof`-safe) and sends v1 records only — no rejections, no gaps,
   legacy behavior fully intact (proven by executing the template under
   node with a mock workspace, in both modes, with a strict
   consecutive-sequence assertion).
2. **`m_lastSeq` never reset on reload (pre-existing, HIGH).** `reloadNow()`
   changed the generation but kept the previous stream's last accepted
   sequence, so a new generation's first records (snapshot included) were
   silently dropped as "duplicates" — after any KWin restart or desync
   recovery the bridge delivered nothing until the new session happened to
   exceed the stale counter. **Fix:** `m_lastSeq = 0` in `reloadNow()`;
   within-generation duplicate protection and sender/generation guards
   unchanged.
3. **Capability invalidation on stream breaks (MEDIUM).** A desync left
   `bridgeActiveEvents`/`bridgeOutputEvents`/`externalEventsActive`
   proven with a dead stream. **Fix:** the desynchronized and
   bridge-drop handlers unprove every event-derived capability (and the
   pending activation) until fresh records re-prove them.
4. **New-window activation race (MEDIUM).** An activation event arriving
   before membership discovery was validated against a stale window model
   and dropped, leaving the dock's active-app indicator wrong until the
   5 s safety net. **Fix:** the rejected activation is kept pending and
   re-applied by the scanner pass (`pendingBridgeActiveRaw`); no polling
   was added.
5. **Desktop widening on availability, not arrival (LOW/MEDIUM).**
   `externalEventsActive` followed `bridgeActive`, so a bridge whose
   script never loaded delivered no desktop events while polling had
   already widened to 30 s. **Fix:** granted only on snapshot/desktop
   record arrival (a successful script load always delivers a snapshot).
6. **Invented output signal spelling (evidence).** `currentOutputChanged`
   exists nowhere in the installed KWin headers; `workspace.activeScreen`
   is the real scripting property for the active output (KDE's own shipped
   scripts compare `window.output === workspace.activeScreen`) but has no
   change signal. **Fix:** only `activeOutputChanged` (the real C++ signal,
   workspace.h) is tried; `activeScreen` only seeds the handshake name.
   Output polling stays on unless an output record actually arrives.
7. **Unsafe frequency rig (AGY).** `tests/test_kwin_call_frequency.py`
   violated the test isolation contract (C2 scanner failures: unwrapped
   quickshell launch), re-added `DBUS_SESSION_BUS_ADDRESS` from the ambient
   environment without verifying it was the private bus, and cleaned up
   kwin with a bare `kill()`. **Fix:** bus address verified against the
   recorded live address (abort otherwise), quickshell/kwin in their own
   process groups with `killpg` cleanup, C2-clean launch structure, and
   the whole rig is now opt-in (`QS_KDE_BRIDGE_FREQ_TESTS=1`; unified with
   the central `QS_KDE_WAYLAND_RIG_TESTS` gate and the sanctioned
   `run_isolated_dbus_session`/`isolated_probe_env` outer launch during the
   a.b-0.02v Wave 2 integration on `integration/ab-002`). Both runtime
   rigs skip when the locally built plugin predates the protocol token.

**Still deferred (unchanged):** `Properties.Set current` desktop switch and
all frequency/runtime measurements — not re-verified in this session; no
claim is made that they work. The locally built `.so` files in this
checkout predate the protocol token (binaries are never committed); rebuild
`services/kwin/bridge` before running the integration or frequency rigs.
