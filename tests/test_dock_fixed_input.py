#!/usr/bin/env python3
"""P0 fixed-dock input regression tests.

Live bug (user-confirmed on release a.b-0.01v, Plasma 6.8.3, KWin Wayland,
Quickshell 0.3.2): when both auto-hide and intellihide are disabled — the
Settings window toggles, `ConfigService.setDockAutoHide(false)` /
`setDockIntellihide(false)` — while the dock is hidden, the dock slides in
and stays visible but becomes unclickable.

Root cause: modules/dock/Dock.qml bound the PanelWindow `mask` (and the
`BackgroundEffect.blurRegion`) to `dockSurface`, whose autohide slide is a
QML `Translate` transform. Quickshell's `Region` builds its rect from the
item's `mapToScene()` — which bakes that transform in — and only
re-evaluates on x/y/width/height changes, never on transform-only changes
(src/core/region.cpp, v0.3.2). Switching into fixed mode while the dock
was hidden therefore rebuilt the input region once, at the translated
(off-surface) position — e.g. add(12, 92, 190, 60) on a 214x68 surface —
and froze it there. An input region outside the wl_surface is clipped
away by the compositor: effectively empty, i.e. a visible but unclickable
dock. The same staleness applied to the blur region.

Fix: `dockRestArea`, an untransformed sibling mirroring dockSurface's rest
geometry (x/y/width/height); mask and blur regions track it. A sibling is
required: a child's mapToScene() would inherit dockSurface's Translate.

The E2E test below reproduces the exact live path in an isolated nested
KWin (private XDG dirs via qs_test_env.isolated_probe_env + throwaway
D-Bus + kwin_wayland --virtual, the Colosseum isolation pattern): it
loads the real Dock.qml in autohide mode, lets it settle hidden,
switches to fixed mode at runtime and parses the client's WAYLAND_DEBUG
protocol stream, asserting the dock layer surface's final wl_surface
input region lies inside the surface and covers the dock (not the 8px
edge trigger strip). Protocol-level input region inspection is the
compositor contract for clickability; physical pointer verification on
the live session remains a manual smoke test.

The E2E class is GATED: it runs only with QS_KDE_WAYLAND_RIG_TESTS=1
(the central safe-by-default rig opt-in from tests/qs_test_env.py;
unified during a.b-0.02v Wave 1 integration — the source branch used a
provisional QS_KDE_GRAPHICAL_RIG_TESTS name), until the
virtualized-compositor isolation pattern is re-validated as a hardened
isolation guarantee. The static regression tests above run
unconditionally and carry the contract by default.
"""

import json
import os
import re
import shutil
import signal
import subprocess
import sys
import tempfile
import time
import unittest

TESTS_DIR = os.path.dirname(os.path.abspath(__file__))
REPO_DIR = os.path.dirname(TESTS_DIR)
sys.path.insert(0, TESTS_DIR)
from qs_test_env import (  # noqa: E402
    DBUS_CONFIG_ENV_VAR,
    isolated_probe_env,
    isolated_probe_workspace,
    require_wayland_rig_tests,
)

DOCK_QML = os.path.join(REPO_DIR, "modules/dock", "Dock.qml")


def read(path):
    with open(path, encoding="utf-8") as f:
        return f.read()


# ---------------------------------------------------------------------------
# Static contract tests (always run).
# ---------------------------------------------------------------------------

class TestFixedDockInputContract(unittest.TestCase):
    """Source-level contracts pinning the fixed-mode input region fix."""

    @classmethod
    def setUpClass(cls):
        cls.dock = read(DOCK_QML)

    def test_mask_tracks_rest_area_in_fixed_mode(self):
        """The mask's fixed-mode branch must reference dockRestArea, not the
        transform-carrying dockSurface (whose mapToScene bakes in the slide
        Translate and never re-evaluates on transform-only changes)."""
        self.assertRegex(
            self.dock,
            r"item:\s*!dockWindow\.autoHide\s*\?\s*dockRestArea\s*:\s*"
            r"\(dockWindow\.isRevealed\s*\?\s*dockInteractiveArea\s*:\s*edgeTrigger\)",
            "mask must be: !autoHide ? dockRestArea : (isRevealed ? dockInteractiveArea : edgeTrigger)")

    def test_hide_capable_mask_branches_preserved(self):
        """Auto-hide/intellihide behavior is unchanged: revealed keeps the
        interactive area, hidden keeps only the physical edge trigger."""
        self.assertIn("dockWindow.isRevealed ? dockInteractiveArea : edgeTrigger", self.dock)

    def test_rest_area_mirrors_surface_rest_geometry_without_transform(self):
        """dockRestArea must mirror dockSurface's x/y/width/height (the rest
        geometry — the slide Translate never touches those) and must not
        declare any transform of its own."""
        m = re.search(r"Item\s*\{[^{}]*id:\s*dockRestArea.*?\n\s*\}", self.dock, re.DOTALL)
        self.assertIsNotNone(m, "Dock.qml must declare Item { id: dockRestArea }")
        block = m.group(0)
        for prop in ("x", "y", "width", "height"):
            self.assertRegex(
                block, rf"{prop}:\s*dockSurface\.{prop}\b",
                f"dockRestArea.{prop} must mirror dockSurface.{prop}")
        self.assertNotIn("transform", block,
                         "dockRestArea must NOT carry a transform: Region bakes "
                         "mapToScene transforms into its rect and never re-evaluates "
                         "on transform changes")

    def test_surface_slide_transform_preserved(self):
        """The visual autohide slide (Translate on dockSurface) is untouched."""
        self.assertIn("transform: Translate", self.dock)

    def test_blur_region_tracks_rest_area(self):
        """The blur region must not reference the translated surface either
        (same root cause: stale off-surface region after mode switches)."""
        blur = re.search(r"BackgroundEffect\.blurRegion:\s*Region\s*\{[^}]*\}", self.dock, re.DOTALL)
        self.assertIsNotNone(blur, "Dock.qml must declare a blurRegion")
        self.assertIn("dockRestArea", blur.group(0))
        self.assertNotIn("dockSurface", blur.group(0))

    def test_no_region_references_the_translated_surface(self):
        """Tripwire: no Region in the dock module may bind its item to
        dockSurface (transform-carrying) — only dockRestArea / untransformed
        interaction items are valid Region targets."""
        for m in re.finditer(r"Region\s*\{([^}]*)\}", self.dock, re.DOTALL):
            body = m.group(1)
            item = re.search(r"item:\s*([^,\n}]+)", body)
            if item:
                expr = item.group(1)
                self.assertNotIn("dockSurface", expr,
                                  "Region item must not reference dockSurface: "
                                  + expr.strip())


# ---------------------------------------------------------------------------
# Isolated KWin rig E2E (throwaway D-Bus session + kwin_wayland --virtual).
# ---------------------------------------------------------------------------

PROBE = """import QtQuick
import "./services"
import "./modules/dock"

QtObject {
    id: root
    property Timer switcher: Timer {
        interval: 3000
        running: true
        repeat: false
        onTriggered: {
            console.log("RIG FIXED-SWITCH");
            ConfigService.setDockAutoHide(false);
            ConfigService.setDockIntellihide(false);
        }
    }
    property var dockRef: null
    Component.onCompleted: {
        const c = Qt.createComponent(Qt.resolvedUrl("./modules/dock/Dock.qml"));
        root.dockRef = c.createObject(null);
        if (!root.dockRef) console.log("RIG DOCK-FAILED", c.errorString());
    }
}
"""

# [ts] {queue}  -> zwlr_layer_shell_v1#N.get_layer_surface(new id
#     zwlr_layer_surface_v1#L, wl_surface#S, ..., "quickshell:dock")
RE_LAYER_SURFACE = re.compile(
    r"get_layer_surface\(new id zwlr_layer_surface_v1#(\d+), wl_surface#(\d+),.*\"quickshell:dock\"\)")
RE_SET_SIZE = re.compile(r"-> zwlr_layer_surface_v1#(\d+)\.set_size\((\d+), (\d+)\)")
RE_CONFIGURE = re.compile(r"zwlr_layer_surface_v1#(\d+)\.configure\(\d+, (\d+), (\d+)\)")
RE_EXCLUSIVE = re.compile(r"-> zwlr_layer_surface_v1#(\d+)\.set_exclusive_zone\((-?\d+)\)")
RE_REGION_ADD = re.compile(r"-> wl_region#(\d+)\.add\((-?\d+), (-?\d+), (\d+), (\d+)\)")
RE_SET_INPUT = re.compile(r"-> wl_surface#(\d+)\.set_input_region\(wl_region#(\d+)\)")


def parse_dock_input_regions(log):
    """Return (surface_size, regions, exclusive_zones) for the dock layer
    surface. `regions` is the ordered list of (x, y, w, h) input regions the
    client published on the dock's wl_surface."""
    layer_id = surface_id = None
    for m in RE_LAYER_SURFACE.finditer(log):
        layer_id, surface_id = m.group(1), m.group(2)
    if layer_id is None:
        raise AssertionError("no quickshell:dock layer surface in protocol log")

    size = (0, 0)
    for m in RE_SET_SIZE.finditer(log):
        if m.group(1) == layer_id:
            size = (int(m.group(2)), int(m.group(3)))
    for m in RE_CONFIGURE.finditer(log):
        if m.group(1) == layer_id:
            size = (int(m.group(2)), int(m.group(3)))

    exclusive = [int(m.group(2)) for m in RE_EXCLUSIVE.finditer(log)
                 if m.group(1) == layer_id]

    region_rects = {}
    regions = []
    for line in log.splitlines():
        m = RE_REGION_ADD.search(line)
        if m:
            region_rects[m.group(1)] = tuple(int(g) for g in m.groups()[1:])
            continue
        m = RE_SET_INPUT.search(line)
        if m and m.group(1) == surface_id:
            rect = region_rects.get(m.group(2))
            if rect is not None:
                regions.append(rect)
    return size, regions, exclusive


def wait_for(predicate, timeout_s, what):
    deadline = time.monotonic() + timeout_s
    while time.monotonic() < deadline:
        if predicate():
            return True
        time.sleep(0.2)
    raise AssertionError("timed out waiting for " + what)


def terminate_group(proc, grace_s=10.0):
    """Terminate a launch AND every process it forked into its own session.

    The rig's launches use start_new_session=True, so the child is its own
    process-group leader and the kill reaches wrapped children (e.g.
    dbus-run-session -> quickshell) that a bare terminate()/kill() could
    orphan if the wrapper does not forward the signal.
    """
    if proc.poll() is not None:
        return
    try:
        os.killpg(os.getpgid(proc.pid), signal.SIGTERM)
    except (ProcessLookupError, PermissionError):
        proc.terminate()
    deadline = time.monotonic() + grace_s
    while proc.poll() is None and time.monotonic() < deadline:
        time.sleep(0.1)
    if proc.poll() is None:
        try:
            os.killpg(os.getpgid(proc.pid), signal.SIGKILL)
        except (ProcessLookupError, PermissionError):
            proc.kill()
    proc.wait(timeout=10)


def run_inner(testroot):
    """Rig phases inside the dbus-run-session. Raises on any failure."""
    logs = os.path.join(testroot, "logs")
    config = os.path.join(testroot, "config", "quickshell-kde")
    for d in (logs, config):
        os.makedirs(d, exist_ok=True)
    # Single creation point: the outer test's isolated_probe_env() created
    # the private runtime dir (mode 0700) before starting dbus-run-session,
    # which places its transient bus socket there. Re-creating it here is
    # what crashed the inner rig with FileExistsError.
    runtime = os.environ.get("XDG_RUNTIME_DIR")
    assert runtime, "inner rig must run under the isolated XDG_RUNTIME_DIR"
    workspace = isolated_probe_workspace(
        os.path.join(testroot, "ws"),
        links=("services", "config", "components", "modules", "themes"))
    probe = os.path.join(workspace, "probe.qml")
    with open(probe, "w", encoding="utf-8") as f:
        f.write(PROBE)
    with open(os.path.join(config, "dock_config.json"), "w", encoding="utf-8") as f:
        json.dump({
            "enabled": True, "floating": True, "edge": "bottom", "edgeOffset": 8,
            "reserveSpace": True, "iconSize": 44, "autoHide": True,
            "hideDelay": 350, "revealDelay": 120, "monitors": "all",
            "pinned": ["org.kde.dolphin"],
        }, f)

    # Isolation contract (R4/R5): every quickshell execution path in this
    # file is wrapped in the private session bus started by the outer test
    # via ["dbus-run-session", "--config-file=<restricted>", "--",
    # sys.executable, __file__, "--inner", root]; the probe launch below is
    # additionally wrapped in its own dbus-run-session over the SAME
    # restricted config so it can never see the developer's session bus —
    # and can never auto-activate host portal/secret services — even if the
    # outer wrapper were removed. Fail closed when the restricted config is
    # not reachable instead of falling back to an unrestricted bus.

    kwin = subprocess.Popen(
        ["kwin_wayland", "--virtual", "--width", "1280", "--height", "800",
         "--no-lockscreen", "--no-kactivities", "--socket", "kwine2e"],
        stdout=open(os.path.join(logs, "kwin.log"), "w"),
        stderr=subprocess.STDOUT, env=os.environ, start_new_session=True)
    try:
        wait_for(lambda: os.path.exists(os.path.join(runtime, "kwine2e")),
                 15, "kwin wayland socket")

        inner_dbus_conf = os.environ.get(DBUS_CONFIG_ENV_VAR, "")
        assert inner_dbus_conf and os.path.isfile(inner_dbus_conf), (
            "inner rig requires the restricted D-Bus config passed by the "
            "outer isolated environment (" + DBUS_CONFIG_ENV_VAR + ")")
        probe_env = dict(os.environ, WAYLAND_DISPLAY="kwine2e", QT_QPA_PLATFORM="wayland")
        probe_env["WAYLAND_DEBUG"] = "1"
        qs = subprocess.Popen(
            ["dbus-run-session", "--config-file=" + inner_dbus_conf, "--",
             "quickshell", "-p", probe, "--no-duplicate"],
            stdout=open(os.path.join(logs, "qs.log"), "w"),
            stderr=open(os.path.join(logs, "wayland.log"), "w"),
            env=probe_env, start_new_session=True)
        try:
            wait_for(lambda: "RIG FIXED-SWITCH" in read(os.path.join(logs, "qs.log")),
                     30, "fixed-mode switch marker")
            time.sleep(2.0)  # let the reveal animation and region settle
        finally:
            terminate_group(qs)

        wl_log = read(os.path.join(logs, "wayland.log"))
        size, regions, exclusive = parse_dock_input_regions(wl_log)
        win_w, win_h = size
        print("RIG-STEP surface=%dx%d regions=%s exclusive=%s" % (win_w, win_h, regions, exclusive))

        assert regions, "no input regions published on the dock surface"
        assert any(r[3] == 8 for r in regions), \
            "autohide hidden state must publish the 8px edge trigger strip, got %s" % (regions,)

        final = regions[-1]
        fx, fy, fw, fh = final
        assert fh == 60, \
            "fixed-mode input region must cover the dock surface (iconSize 44 + 16 " \
            "= 60 high), got %s" % (final,)
        assert fw >= 100, "fixed-mode input region must span the dock, got %s" % (final,)
        assert fy >= 0 and fy + fh <= win_h and fx >= 0 and fx + fw <= win_w, (
            "fixed-mode input region must lie INSIDE the layer surface "
            "(%dx%d); stale translated region %s is the unclickable-dock "
            "regression" % (win_w, win_h, final))
        assert exclusive and exclusive[-1] == 68, \
            "switching to fixed mode must reserve the exclusive zone " \
            "(iconSize 44 + 16 + floating offset 8), got %s" % (exclusive,)
        print("RIG-STEP fixed-region-inside-surface")
    finally:
        terminate_group(kwin)


class TestKWinRigFixedDockInput(unittest.TestCase):
    """E2E: runtime autohide->fixed switch must land the dock's input region
    on its rest geometry (inside the layer surface).

    GATED: runs only with QS_KDE_WAYLAND_RIG_TESTS=1 (the central
    safe-by-default rig opt-in from tests/qs_test_env.py). The virtual-KWin
    isolation pattern is the repo's established rig recipe, but hardened
    compositor isolation has not been re-validated, so the default suite
    must never start a compositor.
    """

    @classmethod
    def setUpClass(cls):
        require_wayland_rig_tests(
            "fixed-dock input graphical KWin rig (opt-in only until "
            "hardened compositor isolation is validated)")
        missing = [t for t in ("kwin_wayland", "dbus-run-session", "quickshell")
                   if shutil.which(t) is None]
        if missing:
            raise unittest.SkipTest("missing required tools: " + ", ".join(missing))
        cls.testroot = tempfile.mkdtemp(prefix="qs-fixedinput-e2e-")

    @classmethod
    def tearDownClass(cls):
        if hasattr(cls, "testroot"):
            shutil.rmtree(cls.testroot, ignore_errors=True)

    def test_switch_to_fixed_keeps_input_region_on_surface(self):
        # Single isolation entry point (tests/qs_test_env.py): strips ALL
        # session-bound vars (incl. XAUTHORITY), agent sockets and
        # credential-shaped variables, confines HOME + every XDG_* dir to
        # testroot, and creates the private 0700 XDG_RUNTIME_DIR once —
        # dbus-run-session needs it to exist before the session starts.
        env = isolated_probe_env(self.testroot)
        # Compositor-side QPA choice of the established rig recipes
        # (test_runtime_ux test_11 / test_milestone_3a test_09); the probe
        # itself repoints WAYLAND_DISPLAY/QT_QPA_PLATFORM at the nested rig.
        env["QT_QPA_PLATFORM"] = "wayland"

        # Isolation contract (R5): the outer session bus must run on the
        # restricted --config-file= config that isolated_probe_env() wrote
        # (zero activatable host services); a bare `dbus-run-session --`
        # could auto-activate host portal/secret services.
        proc = subprocess.run(
            ["dbus-run-session", "--config-file=" + env[DBUS_CONFIG_ENV_VAR], "--",
             sys.executable, os.path.abspath(__file__),
             "--inner", self.testroot],
            env=env, capture_output=True, text=True, timeout=180)
        out = proc.stdout + proc.stderr
        self.assertIn("PY-RIG-PASS", out,
                      "isolated fixed-dock input rig failed (rc=%d):\n%s"
                      % (proc.returncode, out[-4000:]))
        self.assertNotIn("PY-RIG-FAIL", out)
        self.assertEqual(proc.returncode, 0)


def _main():
    if len(sys.argv) >= 3 and sys.argv[1] == "--inner":
        try:
            run_inner(sys.argv[2])
        except AssertionError as e:
            print("PY-RIG-FAIL:", e)
            sys.exit(1)
        print("PY-RIG-PASS")
        sys.exit(0)
    unittest.main()


if __name__ == "__main__":
    _main()
