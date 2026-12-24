#!/usr/bin/env python3
"""Reusable Colosseum-isolated nested-KWin + PipeWire Live Preview test rig.

Feature-specific verification and benchmark harness for Native Dock Live Preview
(`WindowChooserPopup.qml` -> `WindowPreviewSurface.qml` -> `NativePipeWireStreamHost.qml`).

Safety & isolation invariants (builds directly on `tests/qs_test_env.py`):
  - Strictly opt-in: requires `QS_KDE_WAYLAND_RIG_TESTS=1` (fails closed otherwise).
  - Private restricted D-Bus session (empty `<servicedir>`, zero host service
    auto-activation) via `run_isolated_dbus_session()`.
  - Private `HOME`, `XDG_*_HOME`, `XDG_RUNTIME_DIR` (`0700`), and
    `PIPEWIRE_RUNTIME_DIR` (`0700`) outside the user's home and `/run/user`.
  - Private `pipewire` + `wireplumber` + `kwin_wayland --virtual` compositor
    on a unique Unix socket verified via `wait_for_wayland_socket()` and
    `verified_wayland_client_env()`.
  - Deterministic multi-window Qt6 synthetic test app (supports 1, 2, 4, 8, 16+
    real Wayland toplevel windows with varied aspect ratios).
  - Explicit process-group ownership (`start_new_session=True`), hard timeouts,
    and guaranteed `SIGTERM -> SIGKILL` cleanup in `finally`.
  - Machine-readable JSON output + optional isolated virtual screenshot capture.
  - NEVER touches physical KWin, host PipeWire, user configs, or live desktop.

Honesty note:
  Synthetic nested `kwin_wayland --virtual` measurements validate protocol,
  PipeWire linking, DMA-BUF negotiation, viewport culling, scroll-churn
  suppression, and teardown lifecycle. They are NOT physical Intel UHD /
  mixed-DPI multi-monitor GPU measurements.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time

TESTS_DIR = os.path.dirname(os.path.abspath(__file__))
REPO_DIR = os.path.dirname(TESTS_DIR)
if TESTS_DIR not in sys.path:
    sys.path.insert(0, TESTS_DIR)

from qs_test_env import (  # noqa: E402
    DBUS_CONFIG_ENV_VAR,
    IsolationError,
    isolated_probe_env,
    isolated_probe_workspace,
    run_isolated_dbus_session,
    terminate_process_group,
    unique_wayland_socket_name,
    verified_wayland_client_env,
    wait_for_wayland_socket,
    wayland_rig_tests_enabled,
)

# Varied synthetic window geometries to verify aspect-ratio handling (landscape,
# portrait, square, ultrawide) inside WindowPreviewSurface's fixed-height slot.
SYNTH_SPECS = [
    (360, 210, "#1f5a8a", "#f2b84b", "Landscape"),
    (220, 340, "#3b6e4c", "#f06e5c", "Portrait"),
    (260, 260, "#6d3b7d", "#55d6be", "Square"),
    (420, 160, "#8c4a27", "#88d4ff", "Ultrawide"),
]


def build_synthetic_windows_qml(count: int) -> str:
    specs_js = json.dumps(SYNTH_SPECS)
    return f"""import QtQuick
import QtQuick.Window

QtObject {{
    id: winFactory
    property var windows: []
    property var specs: {specs_js}
    property Component winComp: Component {{
        Window {{
            property string bgHex: "#225588"
            property string fgHex: "#eeaa22"
            property string labelText: ""
            visible: true
            color: bgHex
            Rectangle {{
                anchors.centerIn: parent
                width: Math.max(48, parent.width * 0.45)
                height: Math.max(32, parent.height * 0.35)
                radius: 8
                color: fgHex
                Text {{
                    anchors.centerIn: parent
                    text: labelText
                    color: "#111111"
                    font.pixelSize: 13
                    font.bold: true
                }}
            }}
        }}
    }}
    Component.onCompleted: {{
        const total = {int(count)};
        for (let i = 0; i < total; i++) {{
            const s = specs[i % specs.length];
            const w = winComp.createObject(winFactory, {{
                width: s[0],
                height: s[1],
                x: 40 + (i % 4) * 180,
                y: 40 + Math.floor(i / 4) * 120,
                bgHex: s[2],
                fgHex: s[3],
                labelText: "W" + (i + 1) + " " + s[4],
                title: "SynthWindow " + (i + 1) + " (" + s[4] + " — Long Synthetic Verification Title)"
            }});
            if (w) windows.push(w);
        }}
    }}
}}
"""


def build_chooser_probe_qml(
    uuids: list[str],
    max_streams: int,
    cycles: int,
    test_scroll: bool,
    test_disable_live: bool,
    screenshot_path: str,
    expect_stall: bool,
) -> str:
    uuids_js = json.dumps(uuids)
    shot_js = json.dumps(screenshot_path or "")
    return f"""import QtQuick
import Quickshell
import "./services"
import "./modules/dock"
import "./modules/dock/LivePreviewPolicy.js" as Policy

ShellRoot {{
    id: root

    property var windowUuids: {uuids_js}
    property int configuredMaxStreams: {int(max_streams)}
    property int targetCycles: {int(cycles)}
    property bool runScrollTest: {"true" if test_scroll else "false"}
    property bool runDisableTest: {"true" if test_disable_live else "false"}
    property bool expectStall: {"true" if expect_stall else "false"}
    property string screenshotTarget: {shot_js}

    property var report: ({{
        windowCount: {len(uuids)},
        maxStreams: {int(max_streams)},
        capabilityReason: "",
        cycles: [],
        scrollTest: null,
        disableWhileLive: null,
        stallFallback: null,
        screenshotSaved: false
    }})

    FloatingWindow {{
        id: hostWin
        implicitWidth: 1200
        implicitHeight: 760
        visible: true
        color: "#16181d"

        Item {{
            id: dockAnchor
            x: 560
            y: 700
            width: 48
            height: 48
        }}
    }}

    WindowChooserPopup {{
        id: chooser
        parentWindow: hostWin
        anchorItem: dockAnchor
        edge: "bottom"
        appId: "org.kde.synthpreview"
        app: ApplicationService.getAppById("org.kde.synthpreview")
        visible: false
    }}

    function collectSurfaces(item, out) {{
        if (!item) return out;
        if (item.previewState !== undefined && item.streamRequested !== undefined && item.canonicalUuid !== undefined) {{
            out.push(item);
        }}
        const kids = item.children || [];
        for (let i = 0; i < kids.length; i++) collectSurfaces(kids[i], out);
        return out;
    }}

    function findFlickable(item) {{
        if (!item) return null;
        if (item.contentY !== undefined && item.contentHeight !== undefined && item.boundsBehavior !== undefined) return item;
        const kids = item.children || [];
        for (let i = 0; i < kids.length; i++) {{
            const f = findFlickable(kids[i]);
            if (f) return f;
        }}
        return null;
    }}

    function snapshotSurfaces() {{
        const list = collectSurfaces(chooser.surface, []);
        let activeRequested = 0;
        let withNode = 0;
        let liveCount = 0;
        let dmaBufCount = 0;
        let fallbackUnavailable = 0;
        let sizes = [];
        let activeUuids = [];
        let states = [];
        for (let i = 0; i < list.length; i++) {{
            const s = list[i];
            states.push(s.previewState);
            if (s.streamRequested) activeRequested += 1;
            if (s.nodeId > 0) withNode += 1;
            if (s.isLive) {{
                liveCount += 1;
                activeUuids.push(s.canonicalUuid);
                sizes.push([s.streamSize.width, s.streamSize.height]);
                if (s.usingDmaBuf) dmaBufCount += 1;
            }}
            if (s.previewState === "fallback-unavailable") fallbackUnavailable += 1;
        }}
        return {{
            totalSurfaces: list.length,
            activeRequested: activeRequested,
            withNode: withNode,
            liveCount: liveCount,
            dmaBufCount: dmaBufCount,
            fallbackUnavailable: fallbackUnavailable,
            sizes: sizes,
            activeUuids: activeUuids,
            states: states,
            planActive: chooser.streamPlan ? chooser.streamPlan.activeUuids.length : 0,
            planOffscreen: chooser.streamPlan ? chooser.streamPlan.offscreenCount : 0,
            planCapped: chooser.streamPlan ? chooser.streamPlan.cappedCount : 0
        }};
    }}

    Timer {{
        id: driver
        interval: 80
        repeat: false
        running: true
        property int phase: 0
        property int cycleIdx: 0
        property int pollCount: 0
        property double tOpen: 0
        property double tSettled: -1
        property double tFirstNode: -1
        property double tFirstLive: -1
        property double tAllLive: -1
        property int maxObservedActive: 0
        property int scrollStep: 0
        property var scrollSnapshots: []

        onTriggered: {{
            try {{
                if (phase === 0) {{
                    ApplicationService.applications = [
                        {{ id: "org.kde.synthpreview", name: "SynthPreview", icon: "applications-system", aliases: ["org.kde.synthpreview"] }}
                    ];
                    ApplicationService.loading = false;
                    ConfigService.setDockLivePreviews(true);
                    ConfigService.setDockLivePreviewMaxStreams(root.configuredMaxStreams);

                    const wins = [];
                    const states = {{}};
                    for (let i = 0; i < root.windowUuids.length; i++) {{
                        const u = root.windowUuids[i];
                        wins.push({{
                            id: "0_{{" + u + "}}",
                            appId: "org.kde.synthpreview",
                            resourceClass: "org.kde.synthpreview",
                            title: "SynthWindow " + (i + 1) + " — Long Title Verification Case",
                            icon: "applications-system"
                        }});
                        states[u] = {{
                            minimized: false,
                            maximized: (i === 1),
                            onAllDesktops: true,
                            desktops: ["d1"],
                            closeable: true
                        }};
                    }}
                    WindowService.windows = wins;
                    WindowService.windowStates = states;
                    WindowService.windowStateRevision += 1;

                    phase = 1;
                    driver.interval = 60;
                    driver.restart();
                }} else if (phase === 1) {{
                    // Open chooser for cycle
                    tOpen = Date.now();
                    tSettled = -1;
                    tFirstNode = -1;
                    tFirstLive = -1;
                    tAllLive = -1;
                    maxObservedActive = 0;
                    pollCount = 0;
                    chooser.visible = true;
                    phase = 2;
                    driver.interval = 20;
                    driver.restart();
                }} else if (phase === 2) {{
                    pollCount += 1;
                    const now = Date.now();
                    if (chooser.previewSettled && tSettled < 0) tSettled = now - tOpen;
                    const snap = root.snapshotSurfaces();
                    if (snap.activeRequested > maxObservedActive) maxObservedActive = snap.activeRequested;
                    if (snap.withNode > 0 && tFirstNode < 0) tFirstNode = now - tOpen;
                    if (snap.liveCount > 0 && tFirstLive < 0) tFirstLive = now - tOpen;

                    if (root.expectStall) {{
                        // Stall/fallback mode: wait until all planned slots hit fallback-unavailable
                        const doneStall = chooser.previewSettled
                            && snap.planActive > 0
                            && snap.fallbackUnavailable >= snap.planActive
                            && snap.activeRequested === 0;
                        if (doneStall || pollCount >= 140) {{
                            root.report.stallFallback = {{
                                elapsedMs: now - tOpen,
                                settledMs: tSettled,
                                firstNodeMs: tFirstNode,
                                snap: snap
                            }};
                            chooser.close();
                            phase = 9;
                            driver.interval = 120;
                            driver.restart();
                            return;
                        }}
                        driver.interval = 25;
                        driver.restart();
                        return;
                    }}

                    const expectedLive = snap.planActive;
                    const readyNow = chooser.previewSettled && expectedLive > 0 && snap.liveCount >= expectedLive;
                    if (readyNow || pollCount >= 140) {{
                        if (readyNow) tAllLive = now - tOpen;
                        root.report.cycles.push({{
                            cycle: cycleIdx + 1,
                            settledMs: tSettled,
                            firstNodeMs: tFirstNode,
                            firstLiveMs: tFirstLive,
                            allLiveMs: tAllLive,
                            maxObservedActive: maxObservedActive,
                            snap: snap
                        }});
                        // Optional isolated screenshot on cycle 1 once live: wait for
                        // fallbackCurtain's fast fade-out animation (150ms) first so the
                        // captured frame verifies the unveiled live DMA-BUF thumbnail.
                        if (cycleIdx === 0 && readyNow && root.screenshotTarget.length > 0 && chooser.surface) {{
                            phase = 10;
                            driver.interval = 260;
                            driver.restart();
                            return;
                        }}
                        // On final cycle run scroll & disable tests while open before closing
                        if (cycleIdx === root.targetCycles - 1 && root.runScrollTest && root.windowUuids.length >= 8) {{
                            scrollStep = 0;
                            scrollSnapshots = [];
                            phase = 4;
                            driver.interval = 80;
                            driver.restart();
                            return;
                        }}
                        if (cycleIdx === root.targetCycles - 1 && root.runDisableTest) {{
                            phase = 6;
                            driver.interval = 80;
                            driver.restart();
                            return;
                        }}
                        chooser.close();
                        phase = 3;
                        driver.interval = 120;
                        driver.restart();
                    }} else {{
                        driver.interval = 20;
                        driver.restart();
                    }}
                }} else if (phase === 3) {{
                    // Post-close teardown verification
                    const closedSnap = root.snapshotSurfaces();
                    const last = root.report.cycles[root.report.cycles.length - 1];
                    if (last) {{
                        last.afterClose = {{
                            activeRequested: closedSnap.activeRequested,
                            withNode: closedSnap.withNode,
                            liveCount: closedSnap.liveCount,
                            leaseOwner: Policy.activeStreamLeaseOwner()
                        }};
                    }}
                    cycleIdx += 1;
                    if (cycleIdx < root.targetCycles) {{
                        phase = 1;
                        driver.interval = 100;
                        driver.restart();
                    }} else {{
                        phase = 9;
                        driver.interval = 60;
                        driver.restart();
                    }}
                }} else if (phase === 4) {{
                    // Rapid scroll sweep across large list (verifies scrollSettleTimer suppresses intermediate churn)
                    const flick = root.findFlickable(chooser.surface);
                    const targets = [180, 420, 720, 1056];
                    if (flick && scrollStep < targets.length) {{
                        const maxY = Math.max(0, flick.contentHeight - flick.height);
                        flick.contentY = Math.min(targets[scrollStep], maxY);
                        const sNow = root.snapshotSurfaces();
                        scrollSnapshots.push({{
                            step: scrollStep,
                            contentY: flick.contentY,
                            settledContentY: chooser.settledContentY,
                            activeRequested: sNow.activeRequested,
                            planActive: sNow.planActive
                        }});
                        scrollStep += 1;
                        driver.interval = 25;
                        driver.restart();
                    }} else {{
                        // Wait for scrollSettleTimer (90ms) + new live frames
                        pollCount = 0;
                        phase = 5;
                        driver.interval = 140;
                        driver.restart();
                    }}
                }} else if (phase === 5) {{
                    pollCount += 1;
                    const sAfter = root.snapshotSurfaces();
                    if ((sAfter.planActive > 0 && sAfter.liveCount >= sAfter.planActive) || pollCount >= 40) {{
                        root.report.scrollTest = {{
                            rapidSteps: scrollSnapshots,
                            finalSettledContentY: chooser.settledContentY,
                            afterScrollSnap: sAfter
                        }};
                        if (root.runDisableTest) {{
                            phase = 6;
                            driver.interval = 40;
                            driver.restart();
                        }} else {{
                            chooser.close();
                            phase = 3;
                            driver.interval = 120;
                            driver.restart();
                        }}
                    }} else {{
                        driver.interval = 25;
                        driver.restart();
                    }}
                }} else if (phase === 6) {{
                    // Disable live previews while actively streaming -> verify immediate teardown
                    ConfigService.setDockLivePreviews(false);
                    phase = 7;
                    driver.interval = 80;
                    driver.restart();
                }} else if (phase === 7) {{
                    const disabledSnap = root.snapshotSurfaces();
                    const leaseWhileDisabled = Policy.activeStreamLeaseOwner();
                    ConfigService.setDockLivePreviews(true);
                    pollCount = 0;
                    root.report.disableWhileLive = {{
                        disabledActiveRequested: disabledSnap.activeRequested,
                        disabledWithNode: disabledSnap.withNode,
                        disabledLiveCount: disabledSnap.liveCount,
                        disabledLeaseOwner: leaseWhileDisabled
                    }};
                    phase = 8;
                    driver.interval = 200;
                    driver.restart();
                }} else if (phase === 8) {{
                    pollCount += 1;
                    const reSnap = root.snapshotSurfaces();
                    if ((chooser.previewSettled && reSnap.planActive > 0 && reSnap.liveCount >= reSnap.planActive) || pollCount >= 40) {{
                        root.report.disableWhileLive.reenabledLiveCount = reSnap.liveCount;
                        root.report.disableWhileLive.reenabledDmaBufCount = reSnap.dmaBufCount;
                        chooser.close();
                        phase = 3;
                        driver.interval = 120;
                        driver.restart();
                    }} else {{
                        driver.interval = 25;
                        driver.restart();
                    }}
                }} else if (phase === 10) {{
                    // Curtain fade complete; perform async grabToImage now
                    chooser.surface.grabToImage(function(img) {{
                        root.report.screenshotSaved = img.saveToFile(root.screenshotTarget);
                    }});
                    phase = 11;
                    driver.interval = 220;
                    driver.restart();
                }} else if (phase === 11) {{
                    // Continue after async grabToImage completed
                    if (cycleIdx === root.targetCycles - 1 && root.runScrollTest && root.windowUuids.length >= 8) {{
                        scrollStep = 0;
                        scrollSnapshots = [];
                        phase = 4;
                        driver.interval = 60;
                        driver.restart();
                        return;
                    }}
                    if (cycleIdx === root.targetCycles - 1 && root.runDisableTest) {{
                        phase = 6;
                        driver.interval = 60;
                        driver.restart();
                        return;
                    }}
                    chooser.close();
                    phase = 3;
                    driver.interval = 120;
                    driver.restart();
                }} else if (phase === 9) {{
                    const finalSnap = root.snapshotSurfaces();
                    root.report.capabilityReason = chooser.previewCapability ? chooser.previewCapability.reason : "";
                    root.report.finalClean = (finalSnap.activeRequested === 0 && finalSnap.withNode === 0 && finalSnap.liveCount === 0 && Policy.activeStreamLeaseOwner() === "");
                    console.log("LIVE_PREVIEW_RIG_RESULT:" + JSON.stringify(root.report));
                    Qt.quit();
                }}
            }} catch (e) {{
                console.log("LIVE_PREVIEW_RIG_ERROR:" + String(e));
                Qt.quit();
            }}
        }}
    }}
}}
"""


def _find_descendant_pid(root_pid: int, target_comm: str = "quickshell") -> int | None:
    """Locate the actual client process inside dbus-run-session for accurate RSS/CPU."""
    queue = [root_pid]
    seen = set()
    while queue:
        pid = queue.pop(0)
        if pid in seen:
            continue
        seen.add(pid)
        try:
            with open(f"/proc/{pid}/comm", encoding="utf-8") as fh:
                if fh.read().strip() == target_comm:
                    return pid
            task_dir = f"/proc/{pid}/task"
            for tid in os.listdir(task_dir):
                ch_path = os.path.join(task_dir, tid, "children")
                if os.path.isfile(ch_path):
                    with open(ch_path, encoding="utf-8") as cf:
                        for tok in cf.read().split():
                            if tok.isdigit():
                                queue.append(int(tok))
        except OSError:
            continue
    return None


def _read_proc_metrics(pid: int) -> dict | None:
    try:
        rss_kb = None
        with open(f"/proc/{pid}/status", encoding="utf-8") as fh:
            for line in fh:
                if line.startswith("VmRSS:"):
                    rss_kb = int(line.split()[1])
                    break
        cpu_ms = None
        with open(f"/proc/{pid}/stat", encoding="utf-8") as fh:
            raw = fh.read()
            rp = raw.rfind(")")
            fields = raw[rp + 2:].split()
            ticks = int(fields[11]) + int(fields[12])
            hz = os.sysconf(os.sysconf_names["SC_CLK_TCK"])
            cpu_ms = round((ticks * 1000.0) / hz, 2)
        return {"rss_kb": rss_kb, "cpu_ms": cpu_ms}
    except (OSError, ValueError, IndexError):
        return None


def _wait_for_pipewire(pw_dir: str, timeout: float = 10.0) -> str:
    sock = os.path.join(pw_dir, "pipewire-0")
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if os.path.exists(sock):
            return sock
        time.sleep(0.1)
    raise RuntimeError(f"timed out waiting for private pipewire socket: {sock}")


def _query_window_uuids(env: dict, expected: int, timeout: float = 20.0) -> list[str]:
    deadline = time.monotonic() + timeout
    re_uuid = re.compile(r'"0_\{([0-9a-fA-F-]{36})\}"')
    while time.monotonic() < deadline:
        proc = subprocess.run(
            ["qdbus6", "--literal", "org.kde.KWin", "/WindowsRunner", "org.kde.krunner1.Match", ""],
            env=env,
            capture_output=True,
            text=True,
            timeout=5,
        )
        if proc.returncode == 0:
            found = list(dict.fromkeys(re_uuid.findall(proc.stdout)))
            if len(found) >= expected:
                return found[:expected]
        time.sleep(0.2)
    raise RuntimeError(f"timed out waiting for {expected} synthetic window UUIDs from isolated KWin")


def run_inner_rig(args: argparse.Namespace) -> int:
    tmpdir = args.inner_tmpdir
    runtime_dir = os.environ["XDG_RUNTIME_DIR"]
    pw_dir = os.environ["PIPEWIRE_RUNTIME_DIR"]
    inner_dbus_conf = os.environ.get(DBUS_CONFIG_ENV_VAR, "")
    if not inner_dbus_conf or not os.path.isfile(inner_dbus_conf):
        raise IsolationError("inner rig requires restricted D-Bus config via " + DBUS_CONFIG_ENV_VAR)

    sock_name = unique_wayland_socket_name("liveprev")
    procs: list[subprocess.Popen] = []
    logs = []

    def spawn_child(cmd: list[str], env: dict, log_name: str) -> subprocess.Popen:
        lf = open(os.path.join(tmpdir, log_name), "w", encoding="utf-8")
        logs.append(lf)
        p = subprocess.Popen(
            cmd,
            stdout=lf,
            stderr=subprocess.STDOUT,
            env=env,
            start_new_session=True,
        )
        procs.append(p)
        return p

    try:
        # 1. Private PipeWire (+ WirePlumber unless testing stall fallback)
        pw_env = dict(os.environ)
        spawn_child(["pipewire"], pw_env, "pipewire.log")
        _wait_for_pipewire(pw_dir, timeout=10.0)
        if not args.simulate_stall and shutil.which("wireplumber"):
            spawn_child(["wireplumber"], pw_env, "wireplumber.log")
            time.sleep(0.4)

        # 2. Private virtual KWin compositor
        kwin_env = dict(os.environ)
        kwin_env.pop("QT_QPA_PLATFORM", None)
        kwin_env.pop("WAYLAND_DISPLAY", None)
        kwin = spawn_child(
            [
                "kwin_wayland",
                "--virtual",
                "--width", "1280",
                "--height", "800",
                "--no-lockscreen",
                "--no-global-shortcuts",
                "--no-kactivities",
                "--socket", sock_name,
            ],
            kwin_env,
            "kwin.log",
        )
        wait_for_wayland_socket(runtime_dir, sock_name, timeout=15.0, compositor_proc=kwin)
        kde_base_env = dict(os.environ)
        kde_base_env["XDG_CURRENT_DESKTOP"] = "KDE"
        kde_base_env["KDE_FULL_SESSION"] = "true"
        client_env = verified_wayland_client_env(
            kde_base_env, sock_name, allow_kde_session_simulation=True
        )

        # 3. Deterministic synthetic multi-window Qt6 app
        ws = isolated_probe_workspace(os.path.join(tmpdir, "ws"))
        synth_qml = os.path.join(ws, "_synth_windows.qml")
        with open(synth_qml, "w", encoding="utf-8") as fh:
            fh.write(build_synthetic_windows_qml(args.windows))
        qml6 = shutil.which("qml6") or "/usr/lib/qt6/bin/qml"
        spawn_child([qml6, synth_qml], client_env, "synth.log")

        uuids = _query_window_uuids(dict(os.environ), expected=args.windows, timeout=20.0)

        # 4. Run real WindowChooserPopup + NativePipeWireStreamHost inside isolated client
        probe_path = os.path.join(ws, "_live_preview_rig_probe.qml")
        shot_path = args.screenshot or ""
        with open(probe_path, "w", encoding="utf-8") as fh:
            fh.write(
                build_chooser_probe_qml(
                    uuids=uuids,
                    max_streams=args.max_streams,
                    cycles=args.cycles,
                    test_scroll=args.test_scroll,
                    test_disable_live=args.test_disable_live,
                    screenshot_path=shot_path,
                    expect_stall=args.simulate_stall,
                )
            )

        qs_env = dict(client_env, QSG_INFO="1")
        qs_log_path = os.path.join(tmpdir, "qs.log")
        qs_lf = open(qs_log_path, "w", encoding="utf-8")
        logs.append(qs_lf)
        qs = subprocess.Popen(
            [
                "dbus-run-session",
                "--config-file=" + inner_dbus_conf,
                "--",
                "quickshell",
                "-p",
                probe_path,
                "--no-duplicate",
            ],
            stdout=qs_lf,
            stderr=subprocess.STDOUT,
            env=qs_env,
            start_new_session=True,
        )
        procs.append(qs)

        rss_samples: list[int] = []
        last_cpu_ms = None
        client_pid = None
        deadline = time.monotonic() + float(args.probe_timeout)
        while time.monotonic() < deadline:
            if client_pid is None:
                client_pid = _find_descendant_pid(qs.pid)
            m = _read_proc_metrics(client_pid or qs.pid)
            if m:
                if m["rss_kb"] is not None:
                    rss_samples.append(m["rss_kb"])
                if m["cpu_ms"] is not None:
                    last_cpu_ms = m["cpu_ms"]
            if qs.poll() is not None:
                break
            time.sleep(0.1)

        if qs.poll() is None:
            terminate_process_group(qs.pid, grace_seconds=2.0)
            qs.wait(timeout=5)
        qs_lf.flush()

        with open(qs_log_path, encoding="utf-8", errors="replace") as fh:
            qs_text = fh.read()

        qsg_lines = [
            ln.strip()
            for ln in qs_text.splitlines()
            if any(k in ln for k in ("Creating QRhi", "OpenGL VENDOR", "Total time spent on pipeline"))
        ][:6]
        summary = {
            "windows": args.windows,
            "max_streams": args.max_streams,
            "cycles_requested": args.cycles,
            "simulate_stall": args.simulate_stall,
            "client_rc": qs.returncode,
            "rss_kb_peak": max(rss_samples) if rss_samples else None,
            "cpu_ms_total": last_cpu_ms,
            "qsg_lines": qsg_lines,
        }
        marker = "LIVE_PREVIEW_RIG_RESULT:"
        if "LIVE_PREVIEW_RIG_ERROR:" in qs_text:
            idx = qs_text.index("LIVE_PREVIEW_RIG_ERROR:")
            summary["error"] = qs_text[idx:idx + 600]
            print("LIVE_PREVIEW_RIG_JSON:" + json.dumps(summary))
            return 1
        if marker in qs_text:
            line = qs_text.split(marker, 1)[1].splitlines()[0].strip()
            summary["probe"] = json.loads(line)
            print("LIVE_PREVIEW_RIG_JSON:" + json.dumps(summary))
            return 0
        summary["log_tail"] = qs_text[-1200:]
        print("LIVE_PREVIEW_RIG_JSON:" + json.dumps(summary))
        return 1
    finally:
        for p in reversed(procs):
            if p.poll() is None:
                terminate_process_group(p.pid, grace_seconds=2.0)
                try:
                    p.wait(timeout=5)
                except Exception:
                    pass
        for lf in logs:
            try:
                lf.close()
            except Exception:
                pass


def run_rig_scenario(
    windows: int = 2,
    max_streams: int = 6,
    cycles: int = 2,
    test_scroll: bool = False,
    test_disable_live: bool = False,
    simulate_stall: bool = False,
    screenshot: str = "",
    timeout: float = 75.0,
) -> dict:
    """Run one isolated Live Preview scenario and return parsed JSON summary."""
    if not wayland_rig_tests_enabled():
        raise IsolationError(
            "Live Preview Wayland rig is opt-in only; set QS_KDE_WAYLAND_RIG_TESTS=1."
        )
    with tempfile.TemporaryDirectory(prefix="qs-liveprev-rig-") as tmpdir:
        env = isolated_probe_env(tmpdir)
        cmd = [
            sys.executable,
            os.path.abspath(__file__),
            "--inner-tmpdir", tmpdir,
            "--windows", str(windows),
            "--max-streams", str(max_streams),
            "--cycles", str(cycles),
            "--probe-timeout", str(max(20, int(timeout - 15))),
        ]
        if test_scroll:
            cmd.append("--test-scroll")
        if test_disable_live:
            cmd.append("--test-disable-live")
        if simulate_stall:
            cmd.append("--simulate-stall")
        if screenshot:
            cmd.extend(["--screenshot", screenshot])

        proc = run_isolated_dbus_session(
            cmd,
            env=env,
            timeout=timeout,
            cwd=REPO_DIR,
            allow_kde_session_simulation=True,
        )
        combined = (proc.stdout or "") + "\n" + (proc.stderr or "")
        marker = "LIVE_PREVIEW_RIG_JSON:"
        if marker not in combined:
            raise RuntimeError(
                f"Live Preview rig produced no JSON result (rc={proc.returncode}):\n{combined[-1500:]}"
            )
        line = combined.split(marker, 1)[1].splitlines()[0].strip()
        data = json.loads(line)
        data["exit_code"] = proc.returncode
        return data


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Colosseum-isolated nested-KWin + PipeWire Live Preview test rig (opt-in)."
    )
    parser.add_argument("--inner-tmpdir", default="", help="Internal isolated session directory.")
    parser.add_argument("--windows", type=int, default=2, help="Number of synthetic KWin windows (1..16).")
    parser.add_argument("--max-streams", type=int, default=6, help="Configured dockLivePreviewMaxStreams (1..12).")
    parser.add_argument("--cycles", type=int, default=2, help="Open/close cycles to execute.")
    parser.add_argument("--probe-timeout", type=int, default=45, help="Per-run probe timeout seconds.")
    parser.add_argument("--test-scroll", action="store_true", help="Run rapid scroll churn test (for >=8 windows).")
    parser.add_argument("--test-disable-live", action="store_true", help="Test disabling previews while streaming.")
    parser.add_argument("--simulate-stall", action="store_true", help="Omit WirePlumber to verify watchdog timeout/fallback.")
    parser.add_argument("--screenshot", default="", help="Optional output PNG path for isolated chooser screenshot.")
    parser.add_argument(
        "--benchmark-suite",
        action="store_true",
        help="Run full 1, 2, 4, 8, 16 synthetic window benchmark matrix.",
    )
    parser.add_argument("--json-out", default="", help="Optional path to write JSON report.")
    args = parser.parse_args(argv)

    if args.inner_tmpdir:
        return run_inner_rig(args)

    if args.benchmark_suite:
        results = []
        for count in (1, 2, 4, 8, 16):
            shot = ""
            if args.screenshot and count == 4:
                shot = args.screenshot
            res = run_rig_scenario(
                windows=count,
                max_streams=args.max_streams,
                cycles=args.cycles,
                test_scroll=(count >= 8),
                test_disable_live=(count == 4),
                screenshot=shot,
            )
            results.append(res)
        payload = {"benchmark_suite": results}
        if args.json_out:
            with open(args.json_out, "w", encoding="utf-8") as fh:
                json.dump(payload, fh, indent=2)
        print(json.dumps(payload, indent=2))
        return 0 if all(r.get("exit_code") == 0 for r in results) else 1

    res = run_rig_scenario(
        windows=args.windows,
        max_streams=args.max_streams,
        cycles=args.cycles,
        test_scroll=args.test_scroll,
        test_disable_live=args.test_disable_live,
        simulate_stall=args.simulate_stall,
        screenshot=args.screenshot,
    )
    if args.json_out:
        with open(args.json_out, "w", encoding="utf-8") as fh:
            json.dump(res, fh, indent=2)
    print(json.dumps(res, indent=2))
    return int(res.get("exit_code", 1))


if __name__ == "__main__":
    raise SystemExit(main())
