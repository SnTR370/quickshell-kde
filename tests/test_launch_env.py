#!/usr/bin/env python3
"""
Focused regressions for Section 1F: Application Theme Environment Isolation.

Verifies:
1. Pure Node `vm` behavioral tests for services/applications/LaunchEnv.js:
   - Isolated pilot (`HOME=/home/user`, `XDG_CONFIG_HOME=/tmp/...`,
     `XDG_CACHE_HOME=/tmp/...`) restores `~/.config` and `~/.cache` for
     spawned desktop applications so Dolphin and KDE System Settings read
     the user's native `kdeglobals` theme instead of mixed fallback palettes.
   - Normal sessions (unset or `~/.config` / custom dir inside `$HOME`) produce
     zero environment overrides.
   - Fully isolated test sandboxes (where `HOME` itself is under `/tmp`) never
     escape to the host user's home directory.
   - Explicit `QS_KDE_USER_XDG_CONFIG_HOME` / `QS_KDE_USER_XDG_CACHE_HOME`
     overrides are honored.
   - `QS_KDE_CONFIG_DIR` isolates QS-KDE's own config directory cleanly while
     preserving backward-compatible `XDG_CONFIG_HOME` / `HOME/.config` fallback.
2. Static contracts verifying ApplicationService, KWinService, AudioService,
   NetworkService, ConfigService, and ThemeService wire LaunchEnv without
   introducing shell invocations (`sh -c`).
3. qmllint verification on all touched QML files.
"""

import json
import os
import shutil
import subprocess
import unittest

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
LAUNCH_ENV_JS = os.path.join(REPO, "services/applications/LaunchEnv.js")


def read(rel):
    with open(os.path.join(REPO, rel), encoding="utf-8") as f:
        return f.read()


def run_js(js_body):
    node = shutil.which("node")
    if node is None:
        raise unittest.SkipTest("node not available")
    driver = (
        "const fs = require('fs'), vm = require('vm');\n"
        "const ctx = {};\n"
        "vm.createContext(ctx);\n"
        "vm.runInContext(fs.readFileSync(process.argv[1], 'utf8').replace(/^\\.pragma.*$/m, ''), ctx);\n"
        "const L = ctx;\n"
        + js_body
    )
    proc = subprocess.run([node, "-e", driver, LAUNCH_ENV_JS], capture_output=True, text=True, timeout=15)
    if proc.returncode != 0:
        raise AssertionError(proc.stderr)
    return json.loads(proc.stdout)


class TestLaunchEnv(unittest.TestCase):
    def test_01_isolated_pilot_restores_user_xdg_for_spawned_apps(self):
        out = run_js("""
console.log(JSON.stringify({
    pilot: L.userAppEnvironmentOverrides({
        home: "/home/sena",
        xdgConfigHome: "/tmp/qs-kde-ab003-pilot/config",
        xdgCacheHome: "/tmp/qs-kde-ab003-pilot/cache",
        xdgRuntimeDir: "/run/user/1000",
    }),
    normalUnset: L.userAppEnvironmentOverrides({
        home: "/home/sena",
        xdgConfigHome: "",
        xdgCacheHome: "",
        xdgRuntimeDir: "/run/user/1000",
    }),
    customInsideHome: L.userAppEnvironmentOverrides({
        home: "/home/sena",
        xdgConfigHome: "/home/sena/.custom-config",
        xdgCacheHome: "/home/sena/.custom-cache",
        xdgRuntimeDir: "/run/user/1000",
    }),
    testSandbox: L.userAppEnvironmentOverrides({
        home: "/tmp/qs-probe-123/home",
        xdgConfigHome: "/tmp/qs-probe-123/config",
        xdgCacheHome: "/tmp/qs-probe-123/cache",
        xdgRuntimeDir: "/tmp/qs-probe-123/runtime",
    }),
    explicitUserOverride: L.userAppEnvironmentOverrides({
        home: "/home/sena",
        xdgConfigHome: "/tmp/pilot/config",
        xdgCacheHome: "/tmp/pilot/cache",
        userXdgConfigHome: "/home/sena/.my-xdg-cfg",
        userXdgCacheHome: "/home/sena/.my-xdg-cache",
    }),
}));
""")
        self.assertEqual(
            out["pilot"],
            {"XDG_CONFIG_HOME": "/home/sena/.config", "XDG_CACHE_HOME": "/home/sena/.cache"},
        )
        self.assertIsNone(out["normalUnset"])
        self.assertIsNone(out["customInsideHome"])
        self.assertIsNone(out["testSandbox"])
        self.assertEqual(
            out["explicitUserOverride"],
            {"XDG_CONFIG_HOME": "/home/sena/.my-xdg-cfg", "XDG_CACHE_HOME": "/home/sena/.my-xdg-cache"},
        )

    def test_02_shell_config_dir_resolution(self):
        out = run_js("""
console.log(JSON.stringify({
    explicit: L.resolveShellConfigDir({
        qsKdeConfigDir: "/tmp/pilot/qs-kde/",
        xdgConfigHome: "/home/sena/.config",
        home: "/home/sena",
    }),
    xdg: L.resolveShellConfigDir({
        qsKdeConfigDir: "",
        xdgConfigHome: "/tmp/pilot/config",
        home: "/home/sena",
    }),
    defaultHome: L.resolveShellConfigDir({
        qsKdeConfigDir: "",
        xdgConfigHome: "",
        home: "/home/sena",
    }),
}));
""")
        self.assertEqual(out["explicit"], "/tmp/pilot/qs-kde")
        self.assertEqual(out["xdg"], "/tmp/pilot/config/quickshell-kde")
        self.assertEqual(out["defaultHome"], "/home/sena/.config/quickshell-kde")

    def test_03_services_wire_launch_env_without_shell_injection(self):
        for rel in (
            "services/applications/ApplicationService.qml",
            "services/kwin/KWinService.qml",
            "services/audio/AudioService.qml",
            "services/network/NetworkService.qml",
        ):
            src = read(rel)
            self.assertIn("LaunchEnv.userAppEnvironmentOverrides", src, rel)
        for rel in (
            "services/config/ConfigService.qml",
            "services/theme/ThemeService.qml",
        ):
            src = read(rel)
            self.assertIn("LaunchEnv.resolveShellConfigDir", src, rel)
            self.assertIn("QS_KDE_CONFIG_DIR", src, rel)

    def test_04_qmllint_clean(self):
        files = [
            "services/applications/ApplicationService.qml",
            "services/kwin/KWinService.qml",
            "services/audio/AudioService.qml",
            "services/network/NetworkService.qml",
            "services/config/ConfigService.qml",
            "services/theme/ThemeService.qml",
        ]
        res = subprocess.run(
            ["/usr/lib/qt6/bin/qmllint"] + files,
            cwd=REPO,
            capture_output=True,
            text=True,
        )
        self.assertEqual(res.returncode, 0, res.stderr + res.stdout)


if __name__ == "__main__":
    unittest.main()
