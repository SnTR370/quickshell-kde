# AB-003 — KWin Bridge Reliability Report

- **Date:** 2026-12-23
- **Branch / worktree:** `fix/bridge-reliability-ab003` @ `~/Projects/quickshell-kde-bridge-reliability-ab003`
- **Starting SHA:** `62758983a913da8e222dc7699372eddf26f10953`
- **Input review:** `~/.gemini/antigravity-cli/brain/10299cc8-a16f-4500-ac2f-1e262d60eb92/QS-KDE-SONNET-INDEPENDENT-REVIEW.md` (§1 K1–K5)
- **Scope:** `services/kwin/bridge/kwinbridge.{h,cpp}`, `services/kwin/scripts/kwin-event-bridge.js`, `services/kwin/WindowService.qml`, `tests/test_kwin_bridge_reliability.py`, this report, `services/kwin/bridge/README.md`, `CHANGELOG.md`.
- **Second wave:** the review of `f0b8c131` produced four further findings (R1–R4), all confirmed and resolved; see §10. Sections §3/§5 describe the shipped final behavior.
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
`active` (bus endpoint registered) · `connected` (`org.kde.KWin` has an owner) · **new** `scriptLoaded` (KWin accepted `loadScript` + `run` for the current generation) · **new** `snapshotSeen` (the consumer **applied** a snapshot payload this object accepted for the current generation — envelope validation here, payload validation in the shell's merge layer, confirmation through `noteSnapshotApplied()`; see §10 R2). No combined `ready` property was added: the composition belongs to the consumer, and a second composition in the plugin would be able to drift from it.

QML (`WindowService.qml`):
- `bridgeTransportActive` — the old transport expression, unchanged in meaning.
- `bridgeScriptLoaded` — reads `item.scriptLoaded === true`, so a plugin binary predating the property reads "not reported" instead of throwing, and a demonstrably-delivering stream is never gated on a plugin that cannot report.
- `bridgeSnapshotSeen` — set **only** from a snapshot the merge layer actually applied: `handleBridgeBatch` feeds `applyBatch()`'s result into the pure `BridgeRecords.nextReadiness()` transition (§10 R2) and assigns the returned state, so a rejected snapshot payload proves nothing and a standalone capability record cannot outrun the snapshot.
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
- Cancelled by `noteSnapshotApplied()` — the consumer's confirmation that it **applied** a snapshot payload of the current stream (§10 R2). Envelope acceptance in `record()` deliberately does **not** cancel it, so a snapshot the merge layer rejects cannot disarm recovery. An unrelated record, a wrong-generation record or a stale duplicate cannot cancel it either.
- On expiry: `desynchronized("no-snapshot")` + `scheduleReload()`. Guarded by `if (!m_active || m_snapshotSeen) return;` (stale callback / already-proven stream), never calls `reloadNow()` directly (no overlapping synchronous reload), never resets the backoff, and `scheduleReload()` returns early while a reload is already queued (no stacked timers). `resetStreamState()` stops it, so reload/desync/owner change/teardown all invalidate the deadline.
- New `desynchronized` reason string `no-snapshot`; `WindowService` already logs any reason and unproves everything on desync, so the QML side needs no new branch.

---

## 6. Tests

File: `tests/test_kwin_bridge_reliability.py` — 22 → 53 → **79 tests** (**+31** in the first wave, **+26** in the remediation wave §10). Safe-by-default tier only: pure JS under `node` (`vm`), a compiled pure-arithmetic probe, and source control-flow contracts. No QML runtime, no KWin, no D-Bus, no `QS_KDE_*` opt-ins. `tests/test_bridge_fallback.py` keeps its 6 tests with three assertions retargeted to the new readiness wiring.

| Class | Tests | Method |
|---|---|---|
| `TestReloadBackoffK2` | 5 | `reloadNow()`/deadline handler contain no backoff assignment; exactly one reset exists and sits in `record()` behind the sequence gate; `scheduleReload()` arms before doubling, clamps to the max, keeps the re-entry guard; arithmetic over the parsed constants walks 200→400→800→1600→3200→5000, saturates, and returns to 200 only via healthy traffic |
| `TestSynchronousDbusBoundsK1` | 5 | comment-stripped source contains no `QDBusInterface` and no `setTimeout(`; exactly 3 bounded calls in the load + 1 in `stop()`; helper uses `createMethodCall` + `QDBus::Block` with an explicit timeout; one shared budget computation evaluated per call (`nextCallMs()` ×3); `kDbusTimeoutMs ≤ kLoadBudgetMs < 3 × kDbusTimeoutMs`; `ReplyMessage` checks and the negative-id guard present |
| `TestSnapshotReadinessLayersK3` | 8 | header exposes `scriptLoaded`/`snapshotSeen` with NOTIFY and keeps `active`/`connected`, with no combined `ready` property; readiness cannot come from the envelope alone (proving lives in `noteSnapshotApplied()`, behind the active/not-queued guard, and the QML notes only after `res.hasSnapshot`); every invalidation path (reload, owner lost, owner gained, stop, resetStreamState) clears the layers; owner changes never call `reloadNow()` directly and keep the `m_reloadQueued` guard (rapid churn); the QML gate requires `bridgeSnapshotSeen` and the old transport-only definition is gone; `scriptLoaded === true` is undefined-tolerant; desync **and** transport loss clear it and the clear is not keyed on `bridgeActive`; the grant happens in exactly one place, derived from `nextReadiness()`; `handleBridgeBatch` contains no bare `root.bridgeActive` gate (no circularity); all five fallback consumer gates still read `bridgeActive` |
| `TestSnapshotArrivalDeadlineK5` | 5 | armed only after a successful load (index order), single arm site; single-shot and connected exactly once with only 3 `QTimer`s total; `record()` cannot stop the timer at all and cancellation happens only in `noteSnapshotApplied()` (which must not touch the backoff); handler guards `!m_active \|\| m_snapshotSeen`, emits `no-snapshot`, requeues without `reloadNow()` and without touching the backoff; constants bounded (`deadline < 30 s`, `> kReloadBackoffMinMs`, `> kDbusTimeoutMs`) |
| `TestSnapshotApplicationConsistencyR2` | 7 | **behavioral, real `BridgeRecords.js` under node** (`applyBatch` + `nextReadiness`): rejected snapshot (no/`windows` array, or one bad window record → atomic rejection) applies nothing, leaves cached state untouched and proves nothing; capability records before any applied snapshot grant nothing while the records themselves stay valid; an applied snapshot + handshake proves all three; records after an applied snapshot prove only their own capability; a fresh snapshot drops the previous generation's proofs; the transition is total for empty/`null` input |
| `TestSnapshotProofIsConsumerConfirmedR2` | 5 | `record()` contains no deadline stop and no readiness proof; `noteSnapshotApplied()` is the single proving site (guarded by `!m_active \|\| m_reloadQueued`); exactly one `m_snapshotSeen = true` in the plugin; the note is `Q_INVOKABLE` and `record()` stays the only `Q_SCRIPTABLE` member of the comment-stripped header; the QML notes only inside the `res.hasSnapshot` branch behind a `typeof` guard and wires readiness solely from `nextReadiness()` |
| `TestOwnerReplacementR1` | 5 | control-flow contracts on `handleKWinOwnerChanged()`: duplicate-owner noise returns before any invalidation; the replacement path invalidates (stream, scriptLoaded, cleanup obligation) and emits `desynchronized("kwin-owner-replaced")` **before** the single coalesced `scheduleReload()` and never calls `reloadNow()`; `replacement` is decided from the previously tracked owner before it is overwritten and gates the emission; the nonempty path never goes through `setConnected(false)`; the QML desync handler already unproves cached authority + every capability for any reason string |
| `TestPositiveDbusBudgetR3` | 4 | **compiles and executes the shipped `dbusbudget.h`** (g++/clang++, skipped if absent): full/capped/partial values, 0 exactly at and after exhaustion, huge elapsed values cannot wrap negative, degenerate inputs refused, and 100+ sampled inputs are always `0` or strictly positive and ≤ per-call; plus the plugin uses the one shared helper and each timeout variable is computed once, checked once, passed once (word-boundary counted) |
| `TestScriptCleanupOwnershipR4` | 4 | the obligation is recorded after a returned script id and **before** `run` (so a failed/timed-out run still owns cleanup) and before `setScriptLoaded(true)`; `stop()` unloads on the obligation, not on readiness; both owner-change paths drop the obligation of the dead instance; the flag is cleared only after KWin confirmed an unload and before a new instance is registered; every `unloadScript` site passes only `{m_pluginName}` |
| `TestReadinessModuleContractR2` | 1 | the readiness rule is declared once in the merge module and consumed once in QML, with no surviving inline grant of the capability flags |
| `TestWindowSignalLifetimeK4` | 8 | **executes the real template** under node against mock signals with multi-handler + optional `disconnect`: 200 add/remove cycles leave only the 5 workspace-level handlers live; a live window holds exactly 8; remove + re-add of the **same** object emits exactly one `update` per fired signal; the same scenario with `disconnect` **unavailable** (16 handlers still live, proving the epoch guard is what carries the guarantee) also emits one; retained handlers of a removed window are inert when invoked directly; 500 churn cycles keep the workspace registrations constant; with no protocol substitution the record types and sequence numbers are unchanged |

### Results (V-TST)
- `python3 -m unittest tests.test_kwin_bridge_reliability` → **79 passed** (first wave: 53).
- Full safe-by-default discovery `python3 -m unittest discover -s tests` → **509 tests, 42 skipped, 1 error**. Baselines in this same sandbox: **452/42/1** at `62758983` and **483/42/1** at `f0b8c131` — identical single error, `test_safety_defaults.TestWaylandSocketReadinessContract.test_verified_wayland_client_env_rejects_unready_non_socket_and_symlink`, which fails at `socket.bind()` with `EPERM` because the sandbox forbids creating that AF_UNIX socket. Sandbox artifact, pre-existing, unrelated to KWin; no new failures anywhere (the repo's `qmllint` gates in `test_milestone_3a`/`test_dock_*` stay green).
- **Negative controls:** the first-wave tests were run against a pristine copy of `62758983` (`git archive` into `/tmp`, tests copied in): **26 fail/error, 5 pass**. The remediation-wave tests were run the same way against a pristine copy of `f0b8c131`: **23 fail/error** of the new/changed tests (R1 5, R2 12, R3 1 plugin-side, R4 4, plus the superseded K3/K5 contracts), 1 class skipped because `dbusbudget.h` does not exist at that revision, and the first-wave guards unrelated to R1–R4 still passing. The 5 that pass at baseline are intentional preservation guards (`test_live_window_keeps_exactly_one_registration`, `test_handlers_of_a_removed_window_are_inert`, `test_owner_changes_never_reload_directly_or_stack_timers`, `test_fallback_consumers_still_key_off_bridge_active`, `test_lifetime_hygiene_does_not_change_protocol_v1_output`), so they are expected to hold both before and after.
- **C++ parse evidence (V-CXX), not a build:** `g++ -fsyntax-only -std=c++17 $(pkg-config --cflags Qt6DBus Qt6Qml) services/kwin/bridge/kwinbridge.cpp` → exit 0; Qt 6.12.1 `moc` on `kwinbridge.h` + `-fsyntax-only` on the generated meta-object code → exit 0. **The plugin was not compiled, linked or loaded, and no `.so` was produced or run in the host session.**
- `node --check` on the substituted template and on `BridgeRecords.js` (pragma stripped) → exit 0. `qmllint` (PATH `qmllint 1.0`, the version the repo gates on, and `/usr/lib/qt6/bin/qmllint 6.12.1`) → exit 0 for `WindowService.qml`. Qt 6.12.1 warning count is **7** versus **4** at `62758983`: all of them are the same `missing-property`-on-`QObject` class produced by the optional native plugin not being built in this environment (`active`, `connected`, `enable`, `scriptLoaded`, `noteSnapshotApplied` ×2); every one of those members exists in `kwinbridge.h`.
- **Compiled behavioral probe (V-CXX):** `g++ -std=c++17 -Wall -Werror -I services/kwin/bridge <probe> -o probe` including the shipped `dbusbudget.h`, then executed — 4 tests, no Qt, no D-Bus, no plugin. The plugin itself is still never compiled, linked or loaded.

---

## 7. Remaining runtime requirements — explicitly UNVERIFIED

Must be measured in an opted-in isolated rig (`QS_KDE_WAYLAND_RIG_TESTS=1`, restricted private D-Bus per `AGENTS.md`); none of it was run here:

1. **K1 wall clock:** a fake `org.kde.KWin` that never replies; assert the shell's freeze ≈ `kLoadBudgetMs` and that **no `Introspect`** appears on the bus. The 25 s introspection figure is `KNOWLEDGE`, never measured.
2. **K1 async decision:** whether a 4 s worst case still needs the async lifecycle (see §1) — decide from that measurement, not from this report.
3. **K2 cadence:** real reload delays with a wrong-generation-only fake script (200 → 400 → … → 5000) and recovery after a healthy record.
4. **K3 rig:** `bridgeActive` false in a forced silent-load state, `kdotool` snapshot fallback observed, and the `onBridgeActiveChanged` behavior during reloads (the review's own open concern) — the flag now flips false on desync, which newly triggers `refreshWindowOutputs()`.
5. **K4:** whether KWin's script engine implements `signal.disconnect(fn)` for the same function object (the epoch guard makes this hygiene-only, but it should be confirmed rather than assumed), and whether KWin ever re-emits `windowAdded` for the same `Window`.
6. **K5:** deadline fires ≈ 3 s after a silent load, `desynchronized("no-snapshot")` reaches `WindowService`, and a slow-but-valid first snapshot (< 3 s) never triggers it.
7. **Protocol-1 compatibility:** a stale protocol-1 `.so` with the new script — `scriptLoaded` must read `false`/undefined while snapshot arrival still grants readiness, and `noteSnapshotApplied()` must be skipped by the `typeof` guard instead of throwing.
9. **Direct owner replacement (R1):** with a real KWin restart / `kwin_wayland --replace`, confirm exactly one `desynchronized("kwin-owner-replaced")`, no reload storm from duplicate watcher signals, and that the shell refills state through the snapshot fallback while the bridge re-arms a generation.
10. **Applied-snapshot confirmation timing (R2):** confirm on a real session that the consumer's `nextReadiness()` grant and `noteSnapshotApplied()` land well inside `kSnapshotArrivalMs` (3000 ms) under load; the deadline is now armed until *application*, not until *reception*.
11. **Cleanup obligation (R4):** with a fake `org.kde.kwin.Scripting` that answers `loadScript` and then times out on `run`, confirm `stop()` still issues exactly one `unloadScript` for our own plugin name and leaves no registered script behind.
12. **Bus surface:** in the isolated rig, introspect the bridge's own bus name and confirm `record` is still the only exported method after adding the in-process `Q_INVOKABLE` (`ExportScriptableSlots` exports only `Q_SCRIPTABLE` slots).
8. Existing runtime suites to re-run after a plugin rebuild: `tests/test_kwin_bridge_integration.py`, `tests/test_kwin_call_frequency.py` (both already skip when the local `.so` predates the protocol token).

---

## 8. Integration risks

1. **A plugin rebuild is required** to get K2, K5 and the `scriptLoaded`/`snapshotSeen` properties. With a stale `.so`: the old 2 s-per-call + introspection behavior remains, no deadline is armed, `bridgeScriptLoaded` reads false — and `bridgeActive` still works because it gates on QML-observed arrival, not on the new properties. No new failure mode is introduced for stale binaries.
2. **More fallback work in the broken states.** `bridgeActive` now goes false for loaded-but-silent / load-failing bridges, so the 1 Hz scanner, `refreshActiveWindow()` and the `kdotool` output/state snapshot resume. That is the intended pre-bridge behavior; process launches stay guarded by the existing `if (!proc.running)` checks and the 5 s safety-net timer is disabled in that state (it is gated on `bridgeActive`).
3. **New `onBridgeActiveChanged` activations.** Desync now clears the snapshot layer, so the drop handler (capability unproving + `refreshWindowOutputs()`) runs where it previously did not. The completed `kdotool` snapshot is discarded if the bridge becomes authoritative first (`if (exitCode === 0 && !root.bridgeActive ...)`), so a bridge snapshot and a `kdotool` snapshot cannot both land for the same revision. Flap frequency `UNV-RT`.
4. **Scanner pruning resumes in unproven states** (`if (!root.bridgeActive)` guard). Correct by construction — while no snapshot arrived, the bridge never wrote `windowStates`/`windowOutputs`, so there is nothing live to race — but it is a real behavior change versus the transport-only gate.
5. **GUI thread still blocks** up to `kLoadBudgetMs` per load attempt (see §1; async lifecycle deliberately deferred, §7.2).
6. **Deadline-driven reloads cost KWin script load/unload pairs** every ≈ 3.2 → 8 s while a bridge stays silent. Bounded, self-limiting, and strictly better than the previous permanent silence, but it is extra KWin scripting traffic in a pathological state.
7. `desynchronized` gained two reason strings (`no-snapshot`, and `kwin-owner-replaced` in the remediation wave); consumers treat unknown reasons generically (`WindowService` logs and unproves), so no consumer change was needed.
8. **R1 costs a state refill per genuine owner replacement.** The emission wipes `windowStates`/`windowOutputs` because they came from a dead KWin instance; the fallback path refills them. Duplicate watcher noise for the same owner is deduplicated and costs nothing, but a compositor that repeatedly swaps the name would repeatedly refill — bounded by the same `if (!proc.running)` guards as every other fallback.
9. **R2 couples plugin recovery to the consumer.** The arrival deadline is now only cancelled by a consumer that reports an applied snapshot. `WindowService` and the plugin ship in the same checkout, so the note always exists for a matching pair; a mismatched pairing (e.g. a new plugin binary dropped next to an old QML tree) would make the bridge reload every `kSnapshotArrivalMs` + backoff while delivering usable data. That coupling did not exist before this wave and is the main thing to watch in the rig.
10. **R2 keeps every fallback at full cadence in the "no applied snapshot" state** — including `KWinService`'s 3 s active-output poll, which the first wave would have widened to 30 s on a stray output record. Strictly safer, but it is more polling than the first wave had in that pathological state.
11. **R4 can issue one extra `unloadScript`** (bounded by `kDbusTimeoutMs`) when a previous unload errored, because the obligation is only cleared on a confirmed reply.
12. **Two extra `missing-property` qmllint warnings** in environments without the built plugin (see §6); they are the same class as the three pre-existing ones and disappear when the module's types are available.

---

## 9. Files changed

| File | Change |
|---|---|
| `services/kwin/bridge/kwinbridge.h` | `scriptLoaded`/`snapshotSeen` properties + NOTIFY, `m_snapshotTimer`, `m_snapshotSeen`, `handleSnapshotDeadline()`, `setScriptLoaded()`, layered-readness contract in the header comment |
| `services/kwin/bridge/kwinbridge.cpp` | K1 introspection-free bounded calls + `kLoadBudgetMs` sequence budget; K2 backoff reset removed + named backoff constants + stale `scriptLoaded` fix; K5 `kSnapshotArrivalMs` deadline, its guards and its cancellation; snapshot/loaded invalidation routed through `resetStreamState()` |
| `services/kwin/bridge/dbusbudget.h` | **new (R3)** dependency-free `qsbridge::boundedCallTimeoutMs()`: strictly positive, capped, `0` when exhausted; compiled and executed by the test suite |
| `services/kwin/bridge/CMakeLists.txt` | lists `dbusbudget.h` in `SOURCES` |
| `services/kwin/scripts/kwin-event-bridge.js` | K4 per-window connection bookkeeping (`windowConns`), `windowEpochs` epoch guard, `unwatchWindow()` disconnect + prune, guarded `disconnect`, one handler per registration |
| `services/kwin/BridgeRecords.js` | **new (R2)** `nextReadiness(prev, res)`: the single tested rule for snapshot/capability proofs — applied snapshot required, fresh snapshot drops stale generation proofs, capability records only count inside a proven stream |
| `services/kwin/WindowService.qml` | K3 four readiness layers, arrival-gated `bridgeActive`, transport-loss invalidation handler, desync invalidation, no-circularity documentation; R2 replaces the inline grant with `BridgeRecords.nextReadiness()` and notes applied snapshots to the plugin (`noteSnapshotApplied()`, `typeof`-guarded) |
| `tests/test_kwin_bridge_reliability.py` | +31 tests (K1–K5) then +26 (R1–R4): comment-stripping and QML-body helpers, node lifetime driver, node readiness-transition driver, compiled budget probe |
| `tests/test_bridge_fallback.py` | three static assertions retargeted from the superseded inline grants to the `nextReadiness()` wiring (test count unchanged) |
| `services/kwin/bridge/README.md`, `CHANGELOG.md`, this report | documentation |

---

## 10. Second wave — remediation of the review of `f0b8c131` (R1–R4)

All four review findings were **confirmed in source**; each is fixed with the smallest change that removes the failure mode, without a protocol change, without a new backend, and without touching the arrival-proven event model.

| # | Finding | Independent verdict | Severity | Shipped |
|---|---|---|---|---|
| R1 | Nonempty→nonempty owner replacement leaves `connected=true` with native readiness reset but no QML notification | **CONFIRMED** | MEDIUM (stale authority over a dead KWin instance) | explicit invalidation + `desynchronized("kwin-owner-replaced")` |
| R2 | Envelope-accepted snapshot cancels the deadline although the merge layer can still reject it; capability records can outrun the snapshot | **CONFIRMED** (both halves) | MEDIUM (recovery stall / premature poll suppression) | consumer-confirmed proof + single tested readiness rule |
| R3 | `budgetLeft()` and `callCeiling()` re-read the clock, so a non-positive timeout could reach `bus.call()` | **CONFIRMED** | LOW-MEDIUM (Qt treats a negative timeout as its 25 s default) | shared pure helper, computed-checked-passed once |
| R4 | Clearing `scriptLoaded` can drop a real unload obligation (loadScript accepted, `run` failed/timed out) | **CONFIRMED** | LOW-MEDIUM (script left resident until the next shell start) | separate cleanup-ownership flag |

### R1 — Direct KWin owner replacement

**Root cause (V-SRC at `f0b8c131`).** `handleKWinOwnerChanged()` discarded `oldOwner` and treated every nonempty `newOwner` identically: `m_kwinOwner = newOwner; setConnected(true); scheduleReload();`. On a name takeover / compositor restart that reports owner A → owner B without an intermediate empty owner, `connected` never changes, so `bridgeTransportActive` never changes, so `onBridgeTransportActiveChanged` never runs. The C++ side *was* reset (via `scheduleReload()` → `resetStreamState()`), but no signal carried that to QML: `bridgeSnapshotSeen`, `bridgeActiveEvents`, `bridgeOutputEvents`, `KWinService.external*Events` and the cached `windowStates`/`windowOutputs` all stayed as they were, and `bridgeActive` stayed **true** — the shell kept serving window state from a dead KWin instance while suppressing every fallback. The queued reload also reset readiness without any consumer being told, which is the "native readiness reset, QML not notified" symptom exactly.

**Fix.** The handler now (a) returns early on duplicate signals for the owner it is already bound to (`newOwner == m_kwinOwner && m_connected`) so watcher noise neither invalidates nor reschedules, and (b) on an actual identity change invalidates **before** scheduling: `resetStreamState()` (stream + `m_snapshotSeen` + arrival deadline), `setScriptLoaded(false)`, clearing the R4 cleanup obligation of the instance that just died, and `emit desynchronized("kwin-owner-replaced")` — gated on `replacement`, computed from the previously tracked owner *before* it is overwritten. Emitting on the existing desync channel is what reaches QML: its handler already drops cached authority and unproves every event capability for any reason string, so no new consumer branch and no new property was needed. `connected` is never toggled on this path, so nothing depends on an intermediate disconnected state, and scheduling stays a single coalesced `scheduleReload()` (still never `reloadNow()`).

**Why the emission is gated.** For the *first* owner after `start()` nothing was ever proven, and a desync emission has a real cost (it wipes `windowStates`/`windowOutputs`, including state the `kdotool` fallback legitimately populated). Only a replacement can leave stale authority behind.

**Evidence.** `TestOwnerReplacementR1` (5 tests) asserts the control flow: noise guard precedes the assignment; invalidation and emission precede the single `scheduleReload()`; `replacement` decided before the overwrite and gating the emission; the nonempty path never calls `setConnected(false)`; the QML desync handler unproves all seven state/proof items. 4 of 5 fail at `f0b8c131`. Cross-instance records were already rejected by the `sender != m_kwinOwner` check, so no stale *data* could be applied — the defect was authority and recovery, not injection.

### R2 — Snapshot acceptance vs. deadline/readiness consistency

**Root cause (V-SRC).** `record()` stopped the arrival deadline and set `m_snapshotSeen` as soon as a snapshot **envelope** passed sender/generation/sequence validation. The payload is validated later, in `BridgeRecords.applyPayload()`, which rejects an entire snapshot when `windows` is missing/not an array **or when a single window record is malformed** (`return false` — atomic). QML then never saw `hasSnapshot`, so `bridgeActive` correctly stayed false, but the plugin had already disarmed its only recovery mechanism: no deadline, no reload, permanently "transport healthy, consumer unusable". Second half, confirmed: `KWinService.externalOutputEvents` was assigned from `root.bridgeOutputEvents` **without** any applied-snapshot precondition, so a standalone `output` record arriving before an applied snapshot (exactly the handshake that follows a rejected snapshot) widened KWinService's active-output poll from 3 s to 30 s and let `bridgeMembershipTimer` skip `refreshActiveWindow()` — premature suppression of fallback polling.

**Fix, without duplicating validation.** The plugin no longer proves anything from a record: `record()` cannot stop the timer or set `snapshotSeen` at all. The consumer confirms with `noteSnapshotApplied()` (`Q_INVOKABLE`, guarded by `!m_active || m_reloadQueued`), which `handleBridgeBatch` calls **only** after `applyBatch()` reported `hasSnapshot` — i.e. after its own payload validation. C++ `snapshotSeen` and QML `bridgeSnapshotSeen` now mean the same thing ("a snapshot of this stream was applied"), the merge layer's validator stays the single validator, and a rejected snapshot leaves the deadline armed so the existing K2-backed reload machinery recovers. The method is an in-process QML call, deliberately not `Q_SCRIPTABLE` and not a slot, so `record()` remains the only bus-reachable member; the call site is `typeof`-guarded so plugin binaries predating it keep working.

**Capability gating.** The grant rule moved verbatim into the pure merge module as `BridgeRecords.nextReadiness(prev, res)` and QML now just applies its result (`bridgeSnapshotSeen`, `bridgeActiveEvents`, `bridgeOutputEvents`, and `KWinService.externalOutputEvents` all come from the returned object). Rules: proofs come only from what was **applied**; a fresh snapshot drops the previous generation's proofs before re-granting; a standalone capability record grants its capability only inside a snapshot-proven stream. This made the rule executable under node instead of being inferred from QML text, and it removed the second copy of the rule that used to live inline. The pre-existing, separately-proven desktop grant (`res.hasSnapshot || res.desktopId` → `externalEventsActive`) is intentionally unchanged: a desktop record is the live event that the desktop poll replaces, and that contract is locked by `test_bridge_fallback`.

**Older-plugin compatibility.** Protocol-1 plugins never send standalone records, so `nextReadiness()` grants them exactly what the old code did (snapshot only, capabilities false); the handshake-after-snapshot protocol-2 flow is unchanged and still proves both capabilities in the batch that carries the applied snapshot (tested).

**Evidence.** `TestSnapshotApplicationConsistencyR2` (7, **behavioral** over the real merge module), `TestSnapshotProofIsConsumerConfirmedR2` (5), `TestReadinessModuleContractR2` (1), plus the retargeted K3/K5 contracts. 12 R2 tests fail at `f0b8c131`, including all seven behavioral ones.

### R3 — Strictly positive D-Bus timeout budget

**Root cause (V-SRC).** `loadScriptIntoKWin()` guarded with `if (budgetLeft() <= 0) return false;` and then passed a **separately computed** `callCeiling()`; both call `clock.elapsed()`. Time advances between the two reads, so the value actually passed could be `0` or negative after passing the guard. That matters concretely because Qt treats a negative timeout as "use the default timeout" (25 s), i.e. the exact unbounded freeze the budget exists to prevent, and `qMin()` would happily propagate it.

**Fix.** A dependency-free helper in `services/kwin/bridge/dbusbudget.h`, `qsbridge::boundedCallTimeoutMs(elapsedMs, budgetMs, perCallMs)`, computes one value: `0` when the budget (or either input) is non-positive, otherwise `min(left, perCallMs)`. The call site does `const int unloadMs = nextCallMs(); if (unloadMs <= 0) return false; boundedKWinCall(..., unloadMs);` — the checked value is the passed value, and it is strictly positive. No `budgetLeft()`/`callCeiling()`/`qMin(kDbusTimeoutMs…)` remains, and the helper is the only place the arithmetic exists. This stays synchronous: no async lifecycle, no state machine (unchanged deliberate scope decision, §1).

**Evidence.** `TestPositiveDbusBudgetR3` compiles the shipped header with `-Wall -Werror` (no Qt, no D-Bus, no plugin) and **executes** it: 2000/2000/1000/1 at 0/500/3000/3999 ms elapsed, 0 at exactly and beyond the 4000 ms budget, 0 for a 10⁹ ms elapsed value that would otherwise wrap, `0` for degenerate `budget`/`perCall`, and 136 sampled inputs are all either 0 or `0 < v ≤ 2000`; it skips cleanly if no C++ compiler exists. The plugin-side assertion (one shared helper, each variable computed/checked/passed exactly once, word-boundary counted so `loadMs` cannot match inside `unloadMs`) fails at `f0b8c131`.

### R4 — Script cleanup ownership

**Root cause (V-SRC).** `stop()` unloaded only `if (m_scriptLoaded && m_connected)`, and `m_scriptLoaded` was set only after `run()` succeeded. So: `loadScript` accepted (KWin now holds a script under our stable `m_pluginName`) followed by a failed or timed-out `run` → `m_scriptLoaded == false` → `stop()` unloads nothing and leaves the script resident in the compositor until some later `start()` happens to clean it by name. The earlier `ensureScriptFile()` failure path leaves nothing registered in KWin (the load is never attempted) but can leave a stale generated `bridge.js` on disk, which `stop()` already removes; the previous-generation case was already handled because each cycle's `unloadScript` precedes its `loadScript`.

**Fix — cleanup ownership separated from readiness.** New `m_scriptRegisteredInKWin`: set immediately after `loadScript` returns a non-negative id (before `run`), cleared only when an `unloadScript` actually returned a reply, and cleared when the owning KWin instance disappears (owner lost and owner replaced — its scripts died with it, and unloading against a *different* instance would be wrong). `stop()` and the reload cycle unload on the obligation, not on readiness, so a partially loaded script is always cleaned up. Readiness (`scriptLoaded`) is untouched as a statement about the current generation. Plugin identity stays the stable hash-based `m_pluginName`, and both `unloadScript` call sites pass `{m_pluginName}` — asserted by test — so no unrelated script can ever be unloaded.

**Evidence.** `TestScriptCleanupOwnershipR4` (4 tests: obligation recorded after the id and before `run`/`setScriptLoaded(true)`; obligation-based unload in `stop()` with the readiness-based condition asserted gone; both owner paths dropping the dead instance's obligation; clearing only after a confirmed unload and before re-registering; both unload sites restricted to `{m_pluginName}`). 4 of 4 fail at `f0b8c131`.

### What this wave deliberately did not do

No asynchronous D-Bus lifecycle (unchanged, §1); no protocol or record-format change; no new bridge layer beyond the single tested `nextReadiness()` rule; no change to the KWin script template in this wave; no change to the desktop-widening grant; no runtime opt-ins, no D-Bus, no plugin build.
