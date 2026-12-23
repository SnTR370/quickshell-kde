# AB-003 — KWin Bridge Reliability Report

- **Date:** 2026-12-23
- **Branch / worktree:** `fix/bridge-reliability-ab003` @ `~/Projects/quickshell-kde-bridge-reliability-ab003`
- **Starting SHA:** `62758983a913da8e222dc7699372eddf26f10953`
- **Input review:** `~/.gemini/antigravity-cli/brain/10299cc8-a16f-4500-ac2f-1e262d60eb92/QS-KDE-SONNET-INDEPENDENT-REVIEW.md` (§1 K1–K5)
- **Scope:** `services/kwin/bridge/kwinbridge.{h,cpp}`, `services/kwin/scripts/kwin-event-bridge.js`, `services/kwin/WindowService.qml`, `tests/test_kwin_bridge_reliability.py`, this report, `services/kwin/bridge/README.md`, `CHANGELOG.md`.
- **Execution limits honored:** no KWin script loading, no host D-Bus calls or introspection, no plugin build/link/load, no Quickshell/QML/KWin runtime, no live session, no runtime test opt-ins (`QS_KDE_*_TESTS` left unset/0).

**Evidence tags used below:** `V-SRC` = read in source at the starting SHA; `V-TST` = executed by an automated test in this session; `V-CXX` = `g++ -fsyntax-only` / Qt 6.12.1 `moc` parse of the changed sources; `KNOWLEDGE` = Qt/KWin behavior from background knowledge, **not measured here**; `UNV-RT` = requires runtime, **explicitly unverified**.

---

## 0. Outcome

| Finding | Review verdict | Independent verdict after source verification | Shipped |
|---|---|---|---|
| K1 sync D-Bus on GUI thread | CONFIRMED | **CONFIRMED**, plus the same pattern in `stop()`, plus a second observation the review did not mention (`serviceOwner()`), plus the combined-duration problem | yes — introspection-free calls + whole-sequence budget |
| K2 backoff reset in `reloadNow()` | CONFIRMED, narrowed | **CONFIRMED**; found one adjacent defect the review missed (`m_scriptLoaded` left stale `true` when `ensureScriptFile()` fails) | yes — reset removed |
| K3 `bridgeActive` on transport alone | CONFIRMED | **CONFIRMED**; consumer chain verified to be entirely inside `WindowService.qml` | yes — 4 explicit layers, arrival-gated |
| K4 JS closure / `Window` leak | OVERSTATED | **AGREE it is not a native leak**; the duplicate-record hazard is real but conditional | yes — disconnect + prune **and** epoch guard |
| K5 no snapshot arrival deadline | CONDITIONAL | **CONFIRMED as a real gap** in the state machine (the script cannot report delivery failure) | yes — bounded, generation-scoped deadline |

No protocol change, no new backend, no `WindowService` rewrite, no fallback polling removed, no Arena/notification/brightness/theme/live-preview code touched, unrelated duplicate-launch hypothesis untouched.

---

## 1. K1 — Synchronous D-Bus on the GUI thread

### Root cause (V-SRC, starting SHA)
Three blocking calls per load, and one per `stop()`:

- `loadScriptIntoKWin()` — `QDBusInterface scripting(...)` then `setTimeout(kDbusTimeoutMs)`, `call("unloadScript")`, `call("loadScript")`, a **second** `QDBusInterface scriptObject(...)` and `call("run")`.
- `stop()` — `QDBusInterface` + `call("unloadScript")`.
- Entry points that run on the GUI thread: `start()` (from `WindowService` → `BridgeHost.enable()` inside the `Loader`), `reloadNow()` (directly from `start()` and from `m_reloadTimer`), `stop()` (QML disable / destructor). Every retry repeats the sequence.

Two distinct problems:

1. `setTimeout()` was applied **after** construction. `QDBusInterface`'s constructor resolves the remote interface with an implicit synchronous `Introspect`, and that round trip is not covered by `setTimeout()` (`KNOWLEDGE`: `QDBusConnectionPrivate::findMetaObject`, Qt default timeout 25 s). `scriptObject` was constructed with no `isValid()` check at all, so its constructor always ran.
2. Even with every call individually bounded, three sequential blocking calls block for their **combined** duration (up to 3 × 2 s). A per-call timeout therefore does *not* bound the freeze below that timeout — the review's tier-1 fix alone would have left a 6 s worst case.

### Implementation
- Removed `#include <QDBusInterface>`; all four KWin calls now go through one file-local helper `boundedKWinCall()` that builds `QDBusMessage::createMethodCall(...)` + `bus.call(msg, QDBus::Block, timeoutMs)`. No introspection, so the round trip is the only blocking work and it is bounded by the timeout.
- `loadScriptIntoKWin()` now runs under a `QElapsedTimer` **sequence budget** (`kLoadBudgetMs = 4000`). Each call gets `qMin(kDbusTimeoutMs, budgetLeft())`, and the function aborts before starting a call once the budget is exhausted. Worst-case blocking for the load sequence is the budget, not the sum of the calls; `stop()` keeps a single call at `kDbusTimeoutMs`.
- Reply validation moved from `QDBusReply::isValid()` to explicit `QDBusMessage::ReplyMessage` type checks + argument checks (negative `scriptId` guard preserved) + `bus.isConnected()` guard. Error replies from an unknown service/interface/path and timeouts (`NoReply`) now fail the load exactly where `isValid()` used to.
- **Deliberately unchanged:** `bus.interface()->serviceOwner(kKWinService)` in `start()`. It is answered by `dbus-daemon` from its own name registry and cannot block on a hung KWin; changing it would widen the diff without a defensible bound.
- **Not attempted (reported separately, as instructed):** a full asynchronous lifecycle (`asyncCall` + chained `QDBusPendingCallWatcher`, `m_scriptLoaded` set in the final watcher). It converts a linear function into a state machine with reload/owner-change/teardown races and **cannot be validated in this session** (no Quickshell, no KWin, no D-Bus). Tier 1 + the sequence budget is the smallest provably correct improvement; the GUI thread is still blocked up to the budget.

### Honest bound
Worst case per load attempt on a hung KWin: ≈ 4 s (`kLoadBudgetMs`) instead of up to 25 s (introspection) + 6 s (three calls). The 25 s figure is `KNOWLEDGE`; the real figure is `UNV-RT` (rig measurement required).

---

## 2. K2 — Premature reload-backoff reset

### Root cause (V-SRC)
`reloadNow()` ended with `m_reloadBackoffMs = 200;` while `record()` already reset the backoff on validated traffic (`m_lastSeq = seq; m_reloadBackoffMs = 200;`). `scheduleReload()` arms `m_reloadTimer` with the current backoff and then doubles it (clamped to 5000). With a *persistent post-load desync* — the script loads fine but its generation/sequence never validates — each cycle was: `scheduleReload` (arm backoff, double) → `reloadNow()` succeeds → **reset to 200**. The retry period stayed pinned at 200 ms forever, and every cycle re-ran the K1 synchronous D-Bus work. The `reloadNow()` reset was redundant for the healthy case and harmful for the desync case.

### Implementation
Deleted that single reset. `record()` holds the only assignment of the minimum backoff, and it sits **after** the sender / generation / sequence gates, so only an accepted record can restore the minimum. `reloadNow()` and `handleSnapshotDeadline()` never touch the backoff. Named the ladder `kReloadBackoffMinMs = 200` / `kReloadBackoffMaxMs = 5000` so the contract is explicit.

**Adjacent defect found and fixed:** at the starting SHA `reloadNow()` cleared `m_scriptLoaded` only on the `!m_connected` early return. When `ensureScriptFile()` failed (or the load failed), `m_scriptLoaded` kept its previous `true` across the cycle — harmless before, but it would have made the new `scriptLoaded` layer lie. It is now cleared at the top of `reloadNow()` (before any work for the new generation) via `setScriptLoaded()`.

### Effective cadence (derived from the two shipped statements)
- Load failing (no deadline armed): 200 → 400 → 800 → 1600 → 3200 → 5000 → 5000 ms.
- Silent successful load (deadline 3000 ms + armed backoff): ≈ 3.2 → 3.4 → 3.8 → 4.6 → 6.2 → 8.0 → 8.0 s per attempt.
- Healthy accepted record: backoff returns to 200.

---

## 3. K3 — Arrival-proven snapshot readiness

### Root cause (V-SRC)
`bridgeActive` was `bridgeLoader.item !== null && item.active && item.connected` — pure transport. `start()` returns `true` and stays `active && connected` even when `m_scriptLoaded == false` (script load failing) and even when the script loaded but delivered nothing. Consumers that suppress fallback work on that flag:

| Consumer | Effect while transport-only-active |
|---|---|
| `refreshWindowOutputs()` | early-returns → no `kdotool` output/state snapshot |
| `outputsSyncProc.onExited` | discards a completed snapshot as a race |
| scanner output/state prune guard | pruning suspended |
| `syncTimer` (1 Hz) | `refreshWindows()` suppressed |
| `bridgeScannerTimer` (5 s) | runs as the only safety net |
| `onBridgeActiveChanged` | drop-driven recovery not triggered |

Result: with a failing or silent script the bridge is trusted, `windowStates`/`windowOutputs` stay empty, and the state that Intellihide, window filtering and previews consume is missing.

### Consumer-chain audit
All `bridgeActive` reads live in `services/kwin/WindowService.qml` (lines 332, 335, 348, 381, 556, 898, 906, and the drop handler); no other QML/JS file reads it (verified by repo-wide grep). `KWinService.externalEventsActive` / `externalOutputEvents` were already arrival-proven (granted on `res.hasSnapshot || res.desktopId` / genuine record arrival, revoked on desync and drop) and are unchanged.

### Implementation — four separate layers
C++ (`kwinbridge.h`) now reports the layers instead of one flag:
`active` (bus endpoint registered) · `connected` (`org.kde.KWin` has an owner) · **new** `scriptLoaded` (KWin accepted `loadScript` + `run` for the current generation) · **new** `snapshotSeen` (a sender/generation/sequence-validated `snapshot` record was accepted). No combined `ready` property was added: the composition belongs to the consumer, and a second composition in the plugin would be able to drift from it.

QML (`WindowService.qml`):
- `bridgeTransportActive` — the old transport expression, unchanged in meaning.
- `bridgeScriptLoaded` — reads `item.scriptLoaded === true`, so a plugin binary predating the property reads "not reported" instead of throwing, and a demonstrably-delivering stream is never gated on a plugin that cannot report.
- `bridgeSnapshotSeen` — set **only** in `handleBridgeBatch` when `res.hasSnapshot` (the record survived plugin envelope validation *and* `BridgeRecords` validation).
- `bridgeActive = bridgeTransportActive && bridgeSnapshotSeen` — the single consumer gate; every existing consumer keeps reading `bridgeActive`, so protocol and consumer behavior are otherwise untouched.
- Invalidation: desync handler clears it; `onBridgeTransportActiveChanged` clears it on transport loss (Loader item gone, `start()` failure, KWin owner loss/teardown). On the C++ side `resetStreamState()` owns `m_snapshotSeen`/the deadline and is reached by reload, every desync reason, owner change and `stop()`.
- **No circular dependency:** the invalidation handler is keyed to the *transport* layer, never to `bridgeActive` (clearing `bridgeSnapshotSeen` recomputes `bridgeActive`; keying off `bridgeActive` would make the invalidation path depend on the flag it clears). `handleBridgeBatch` is never gated on `bridgeActive` — the batch that *produces* readiness must be applied first. A test asserts both properties.
- Protocol-1 fallback and protocol-2 gating untouched: `activeEvents`/`outputEvents` handshake proofs, `EXTENDED_RECORDS` gating and the sequence/generation/sender validation are unchanged.

The gate stays on QML-observed arrival rather than on a C++ claim (the review's preferred shape) so a **stale but working** protocol-1 `.so` is never demoted — the same graceful-degradation doctrine the plugin README documents.

---

## 4. K4 — Window signal and closure lifetime

### Independently verified facts (V-SRC at starting SHA)
`watchWindow()` pushed 8 `[signal, handler]` pairs into the script-global `connections[]`; each handler closed over `w`. `windowRemoved` did `delete tracked[uuid]` and never disconnected or pruned, and `connections[]` was only ever appended to.

**This is not a native memory leak and is not claimed as one.** KWin owns and destroys the `Window` QObjects; the JS wrapper holds them non-owning, and Qt drops connections from a destroyed sender (`KNOWLEDGE`). What is real: unbounded JS-side bookkeeping proportional to *every window ever opened* (until the script is unloaded), and a conditional duplicate-record hazard if the same `Window` object is ever re-added (its `tracked[uuid] !== w` guard would pass again and the retained old handlers would emit alongside the new ones). Whether KWin re-emits `windowAdded` for the same object is `UNV-RT`.

### Implementation (minimal, engine-agnostic)
- Per-window bookkeeping: `windowConns[uuid]` holds that window's `[signal, handler]` pairs; `connections[]` is now workspace-level only and stays constant.
- `unwatchWindow(uuid)` runs on `windowRemoved`: deletes `tracked`/`windowEpochs`, disconnects each handler through a `typeof sig.disconnect === "function"` guard inside `try/catch`, and drops the pair list.
- **Epoch guard (`windowEpochs`)**: every watch gets a monotonically increasing token and its handler emits only while its own token is live. A superseded or removed registration is inert forever, so "one `update` per signal per live registration" holds even on an engine without `disconnect()` and even if KWin re-adds the same `Window` object. The guarantee rests on the epoch guard; disconnect is hygiene that releases the JS references earlier.
- One handler object per registration instead of eight closures, and `sendUpdate()`'s existing `tracked[uuid] !== w` check is preserved. Envelope, `seq`, handshake, protocol gating and record content unchanged (a test asserts byte-level v1 record/sequence equivalence through the churn path).

---

## 5. K5 — Bounded snapshot arrival deadline

### Root cause (V-SRC)
After `loadScriptIntoKWin()` succeeded, `reloadNow()` returned and armed nothing. The script's `send()` swallows `callDBus` failures and its own comment states error callbacks are never invoked, so a load that produces no accepted record (receiver bus-name mismatch, sender check failure, marshalling) produced a bridge that was permanently `active && connected` and permanently empty. Combined with the old K3 gate, the shell trusted it.

### Implementation
- `m_snapshotTimer` — one-shot, created once in the constructor (timer count stays at 3: flush, reload, snapshot).
- Armed **only** after `loadScriptIntoKWin()` returns true (`kSnapshotArrivalMs = 3000`), so a failed load keeps using `scheduleReload()` and never gets a second retry source.
- Cancelled by a **validated current-generation snapshot** in `record()` (inside the `type == "snapshot"` branch, after sender/generation/sequence validation). An unrelated record, a wrong-generation record or a stale duplicate cannot cancel it.
- On expiry: `desynchronized("no-snapshot")` + `scheduleReload()`. Guarded by `if (!m_active || m_snapshotSeen) return;` (stale callback / already-proven stream), never calls `reloadNow()` directly (no overlapping synchronous reload), never resets the backoff, and `scheduleReload()` returns early while a reload is already queued (no stacked timers). `resetStreamState()` stops it, so reload/desync/owner change/teardown all invalidate the deadline.
- New `desynchronized` reason string `no-snapshot`; `WindowService` already logs any reason and unproves everything on desync, so the QML side needs no new branch.

---

## 6. Tests

File: `tests/test_kwin_bridge_reliability.py` — 22 → **53 tests** (**+31**). Safe-by-default tier only: pure JS under `node` (`vm`) and static source contracts. No QML runtime, no KWin, no D-Bus, no `QS_KDE_*` opt-ins.

| Class | Tests | Method |
|---|---|---|
| `TestReloadBackoffK2` | 5 | `reloadNow()`/deadline handler contain no backoff assignment; exactly one reset exists and sits in `record()` behind the sequence gate; `scheduleReload()` arms before doubling, clamps to the max, keeps the re-entry guard; arithmetic over the parsed constants walks 200→400→800→1600→3200→5000, saturates, and returns to 200 only via healthy traffic |
| `TestSynchronousDbusBoundsK1` | 5 | comment-stripped source contains no `QDBusInterface` and no `setTimeout(`; exactly 3 bounded calls in the load + 1 in `stop()`; helper uses `createMethodCall` + `QDBus::Block` with an explicit timeout; 3 budget guards and one `qMin(kDbusTimeoutMs, budgetLeft())`; `kDbusTimeoutMs ≤ kLoadBudgetMs < 3 × kDbusTimeoutMs`; `ReplyMessage` checks and the negative-id guard present |
| `TestSnapshotReadinessLayersK3` | 8 | header exposes `scriptLoaded`/`snapshotSeen` with NOTIFY and keeps `active`/`connected`, with no combined `ready` property; `m_snapshotSeen = true` only inside the snapshot branch and after sender/generation/sequence validation; every invalidation path (reload, owner lost, owner gained, stop, resetStreamState) clears the layers; owner changes never call `reloadNow()` directly and keep the `m_reloadQueued` guard (rapid churn); the QML gate requires `bridgeSnapshotSeen` and the old transport-only definition is gone; `scriptLoaded === true` is undefined-tolerant; desync **and** transport loss clear it and the clear is not keyed on `bridgeActive`; grant happens exactly once from `res.hasSnapshot`; `handleBridgeBatch` contains no bare `root.bridgeActive` gate (no circularity); all five fallback consumer gates still read `bridgeActive` |
| `TestSnapshotArrivalDeadlineK5` | 5 | armed only after a successful load (index order), single arm site; single-shot and connected exactly once with only 3 `QTimer`s total; cancellation only in the snapshot branch; handler guards `!m_active \|\| m_snapshotSeen`, emits `no-snapshot`, requeues without `reloadNow()` and without touching the backoff; constants bounded (`deadline < 30 s`, `> kReloadBackoffMinMs`, `> kDbusTimeoutMs`) |
| `TestWindowSignalLifetimeK4` | 8 | **executes the real template** under node against mock signals with multi-handler + optional `disconnect`: 200 add/remove cycles leave only the 5 workspace-level handlers live; a live window holds exactly 8; remove + re-add of the **same** object emits exactly one `update` per fired signal; the same scenario with `disconnect` **unavailable** (16 handlers still live, proving the epoch guard is what carries the guarantee) also emits one; retained handlers of a removed window are inert when invoked directly; 500 churn cycles keep the workspace registrations constant; with no protocol substitution the record types and sequence numbers are unchanged |

### Results (V-TST)
- `python3 -m unittest tests.test_kwin_bridge_reliability` → **53 passed**.
- Full safe-by-default discovery `python3 -m unittest discover -s tests` → **483 tests, 42 skipped, 1 error**. Baseline at the starting SHA in this same sandbox: **452 tests, 42 skipped, 1 error** — identical single error, `test_safety_defaults.TestWaylandSocketReadinessContract.test_verified_wayland_client_env_rejects_unready_non_socket_and_symlink`, which fails at `socket.bind()` with `EPERM` because the sandbox forbids creating that AF_UNIX socket. Sandbox artifact, pre-existing, unrelated to KWin; no new failures anywhere (the repo's `qmllint` gates in `test_milestone_3a`/`test_dock_*` stay green).
- **Negative control:** the 31 new tests were run against a pristine copy of `62758983` (`git archive` into `/tmp`, tests copied in): **26 fail/error, 5 pass**. The 5 that pass at baseline are intentional preservation guards (`test_live_window_keeps_exactly_one_registration`, `test_handlers_of_a_removed_window_are_inert`, `test_owner_changes_never_reload_directly_or_stack_timers`, `test_fallback_consumers_still_key_off_bridge_active`, `test_lifetime_hygiene_does_not_change_protocol_v1_output`), so they are expected to hold both before and after.
- **C++ parse evidence (V-CXX), not a build:** `g++ -fsyntax-only -std=c++17 $(pkg-config --cflags Qt6DBus Qt6Qml) services/kwin/bridge/kwinbridge.cpp` → exit 0; Qt 6.12.1 `moc` on `kwinbridge.h` + `-fsyntax-only` on the generated meta-object code → exit 0. **The plugin was not compiled, linked or loaded, and no `.so` was produced or run in the host session.**
- `node --check` on the substituted template → exit 0. `qmllint` (PATH `qmllint 1.0`, the version the repo gates on, and `/usr/lib/qt6/bin/qmllint 6.12.1`) → exit 0 for `WindowService.qml`. Qt 6.12.1 warning delta is **+1** `missing-property` warning for `bridgeLoader.item.scriptLoaded` — the same pre-existing class already reported for `item.active`, `item.connected` and `item.enable` (4 such warnings at baseline), caused by the optional native plugin not being built in this environment; the property exists in `kwinbridge.h`.

---

## 7. Remaining runtime requirements — explicitly UNVERIFIED

Must be measured in an opted-in isolated rig (`QS_KDE_WAYLAND_RIG_TESTS=1`, restricted private D-Bus per `AGENTS.md`); none of it was run here:

1. **K1 wall clock:** a fake `org.kde.KWin` that never replies; assert the shell's freeze ≈ `kLoadBudgetMs` and that **no `Introspect`** appears on the bus. The 25 s introspection figure is `KNOWLEDGE`, never measured.
2. **K1 async decision:** whether a 4 s worst case still needs the async lifecycle (see §1) — decide from that measurement, not from this report.
3. **K2 cadence:** real reload delays with a wrong-generation-only fake script (200 → 400 → … → 5000) and recovery after a healthy record.
4. **K3 rig:** `bridgeActive` false in a forced silent-load state, `kdotool` snapshot fallback observed, and the `onBridgeActiveChanged` behavior during reloads (the review's own open concern) — the flag now flips false on desync, which newly triggers `refreshWindowOutputs()`.
5. **K4:** whether KWin's script engine implements `signal.disconnect(fn)` for the same function object (the epoch guard makes this hygiene-only, but it should be confirmed rather than assumed), and whether KWin ever re-emits `windowAdded` for the same `Window`.
6. **K5:** deadline fires ≈ 3 s after a silent load, `desynchronized("no-snapshot")` reaches `WindowService`, and a slow-but-valid first snapshot (< 3 s) never triggers it.
7. **Protocol-1 compatibility:** a stale protocol-1 `.so` with the new script — `scriptLoaded` must read `false`/undefined while snapshot arrival still grants readiness.
8. Existing runtime suites to re-run after a plugin rebuild: `tests/test_kwin_bridge_integration.py`, `tests/test_kwin_call_frequency.py` (both already skip when the local `.so` predates the protocol token).

---

## 8. Integration risks

1. **A plugin rebuild is required** to get K2, K5 and the `scriptLoaded`/`snapshotSeen` properties. With a stale `.so`: the old 2 s-per-call + introspection behavior remains, no deadline is armed, `bridgeScriptLoaded` reads false — and `bridgeActive` still works because it gates on QML-observed arrival, not on the new properties. No new failure mode is introduced for stale binaries.
2. **More fallback work in the broken states.** `bridgeActive` now goes false for loaded-but-silent / load-failing bridges, so the 1 Hz scanner, `refreshActiveWindow()` and the `kdotool` output/state snapshot resume. That is the intended pre-bridge behavior; process launches stay guarded by the existing `if (!proc.running)` checks and the 5 s safety-net timer is disabled in that state (it is gated on `bridgeActive`).
3. **New `onBridgeActiveChanged` activations.** Desync now clears the snapshot layer, so the drop handler (capability unproving + `refreshWindowOutputs()`) runs where it previously did not. The completed `kdotool` snapshot is discarded if the bridge becomes authoritative first (`if (exitCode === 0 && !root.bridgeActive ...)`), so a bridge snapshot and a `kdotool` snapshot cannot both land for the same revision. Flap frequency `UNV-RT`.
4. **Scanner pruning resumes in unproven states** (`if (!root.bridgeActive)` guard). Correct by construction — while no snapshot arrived, the bridge never wrote `windowStates`/`windowOutputs`, so there is nothing live to race — but it is a real behavior change versus the transport-only gate.
5. **GUI thread still blocks** up to `kLoadBudgetMs` per load attempt (see §1; async lifecycle deliberately deferred, §7.2).
6. **Deadline-driven reloads cost KWin script load/unload pairs** every ≈ 3.2 → 8 s while a bridge stays silent. Bounded, self-limiting, and strictly better than the previous permanent silence, but it is extra KWin scripting traffic in a pathological state.
7. `desynchronized` gained a new reason string (`no-snapshot`); consumers treat unknown reasons generically (`WindowService` logs and unproves), so no consumer change was needed.

---

## 9. Files changed

| File | Change |
|---|---|
| `services/kwin/bridge/kwinbridge.h` | `scriptLoaded`/`snapshotSeen` properties + NOTIFY, `m_snapshotTimer`, `m_snapshotSeen`, `handleSnapshotDeadline()`, `setScriptLoaded()`, layered-readness contract in the header comment |
| `services/kwin/bridge/kwinbridge.cpp` | K1 introspection-free bounded calls + `kLoadBudgetMs` sequence budget; K2 backoff reset removed + named backoff constants + stale `scriptLoaded` fix; K5 `kSnapshotArrivalMs` deadline, its guards and its cancellation; snapshot/loaded invalidation routed through `resetStreamState()` |
| `services/kwin/scripts/kwin-event-bridge.js` | K4 per-window connection bookkeeping (`windowConns`), `windowEpochs` epoch guard, `unwatchWindow()` disconnect + prune, guarded `disconnect`, one handler per registration |
| `services/kwin/WindowService.qml` | K3 four readiness layers, arrival-gated `bridgeActive`, transport-loss invalidation handler, desync invalidation, snapshot grant, no-circularity documentation |
| `tests/test_kwin_bridge_reliability.py` | +31 tests (K1–K5), comment-stripping and QML-body helpers, node lifetime driver |
| `services/kwin/bridge/README.md`, `CHANGELOG.md`, this report | documentation |
