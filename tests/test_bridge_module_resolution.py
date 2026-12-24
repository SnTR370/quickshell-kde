#!/usr/bin/env python3
"""Regression tests for native KWinEventBridge QML plugin path resolution.

In Quickshell, shell QML files execute under the virtual `qs:@/` URL scheme
via QsUrlInterceptor. A relative Loader source (`source: "bridge/BridgeHost.qml"`)
resolves to `qs:@/qs/services/kwin/bridge/BridgeHost.qml`, which prevents Qt's
QQmlPluginImporter from resolving dynamic plugins (`.so`) from a local
directory (`module "." plugin "kwineventbridgeplugin" not found`).

These safe-by-default tests verify:
  * BridgeRecords.resolveBridgeHostUrl() maps absolute shellDir paths to
    properly percent-encoded `file:///` URLs (and preserves fallback when
    shellDir is absent).
  * WindowService.qml routes bridgeLoader.source through
    BridgeRecords.resolveBridgeHostUrl(Quickshell.shellDir).
  * Bridge CMakeLists.txt / qmldir preserve public Qt ABI linkage, `$ORIGIN`
    RPATH, and `optional plugin` graceful fallback.
  * When compiled `.so` artifacts are present locally, read-only ELF inspection
    verifies `$ORIGIN` RUNPATH, sibling backing library linkage, and zero
    `Qt_6_PRIVATE_API` symbol dependencies.

SAFE: Pure Node vm execution, static file assertions, and optional read-only
`readelf` inspection. Never starts quickshell, qml, kwin, or D-Bus.
"""
import json
import os
import shutil
import subprocess
import unittest

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BRIDGE_RECORDS_JS = os.path.join(REPO, "services/kwin/BridgeRecords.js")
WINDOW_SERVICE_QML = os.path.join(REPO, "services/kwin/WindowService.qml")
BRIDGE_DIR = os.path.join(REPO, "services/kwin/bridge")


def run_resolve_cases(cases):
    node = shutil.which("node")
    if not node:
        raise unittest.SkipTest("node is not installed")
    driver = r"""
const fs = require("fs");
const vm = require("vm");
const src = fs.readFileSync(process.argv[1], "utf8").replace(/^\s*\.pragma\s+library\s*/m, "");
const ctx = {};
vm.createContext(ctx);
vm.runInContext(src, ctx);
const inputs = JSON.parse(process.argv[2]);
const out = inputs.map(v => ctx.resolveBridgeHostUrl(v));
process.stdout.write(JSON.stringify(out));
"""
    proc = subprocess.run(
        [node, "-e", driver, BRIDGE_RECORDS_JS, json.dumps(cases)],
        capture_output=True,
        text=True,
        timeout=15,
        check=True,
    )
    return json.loads(proc.stdout)


class TestBridgeModuleResolution(unittest.TestCase):
    def test_01_resolve_bridge_host_url_cases(self):
        cases = [
            "/home/sena/Projects/quickshell-kde-ab-01",
            "/home/sena/Projects/quickshell-kde-ab-01///",
            "/home/sena/My Shells/qs #1 100%",
            "file:///opt/qs-kde/",
            "",
            None,
            "relative/path",
        ]
        results = run_resolve_cases(cases)
        self.assertEqual(
            results,
            [
                "file:///home/sena/Projects/quickshell-kde-ab-01/services/kwin/bridge/BridgeHost.qml",
                "file:///home/sena/Projects/quickshell-kde-ab-01/services/kwin/bridge/BridgeHost.qml",
                "file:///home/sena/My%20Shells/qs%20%231%20100%25/services/kwin/bridge/BridgeHost.qml",
                "file:///opt/qs-kde/services/kwin/bridge/BridgeHost.qml",
                "bridge/BridgeHost.qml",
                "bridge/BridgeHost.qml",
                "bridge/BridgeHost.qml",
            ],
        )

    def test_02_window_service_uses_local_file_url_for_bridge_loader(self):
        with open(WINDOW_SERVICE_QML, encoding="utf-8") as fh:
            src = fh.read()
        loader_start = src.index("id: bridgeLoader")
        loader_end = src.index("\n    }", loader_start)
        loader_block = src[loader_start:loader_end]
        self.assertIn(
            "source: Qt.resolvedUrl(BridgeRecords.resolveBridgeHostUrl(Quickshell.shellDir))",
            loader_block,
        )
        self.assertNotIn('source: "bridge/BridgeHost.qml"', loader_block)

    def test_03_bridge_metadata_and_cmake_contracts(self):
        with open(os.path.join(BRIDGE_DIR, "qmldir"), encoding="utf-8") as fh:
            qmldir = fh.read()
        self.assertIn("module KWinEventBridge", qmldir)
        self.assertIn("optional plugin kwineventbridgeplugin", qmldir)
        self.assertIn("classname KWinEventBridgePlugin", qmldir)

        with open(os.path.join(BRIDGE_DIR, "CMakeLists.txt"), encoding="utf-8") as fh:
            cmake = fh.read()
        self.assertIn('INSTALL_RPATH "$ORIGIN"', cmake)
        self.assertIn("Qt6::Qml Qt6::DBus", cmake)
        self.assertNotIn("Private", cmake)

    def test_04_built_plugin_elf_invariants_if_present(self):
        plugin = os.path.join(BRIDGE_DIR, "libkwineventbridgeplugin.so")
        backing = os.path.join(BRIDGE_DIR, "libkwineventbridge.so")
        if not (os.path.exists(plugin) and os.path.exists(backing)):
            self.skipTest("compiled bridge binaries not present in checkout")
        readelf = shutil.which("readelf")
        if not readelf:
            self.skipTest("readelf not installed")

        dyn = subprocess.check_output([readelf, "-d", plugin], text=True)
        self.assertIn("[libkwineventbridge.so]", dyn)
        self.assertIn("[$ORIGIN]", dyn)

        for path in (plugin, backing):
            vers = subprocess.check_output([readelf, "-V", path], text=True)
            self.assertNotIn(
                "Qt_6_PRIVATE_API",
                vers,
                f"{os.path.basename(path)} must not link Qt private ABI",
            )


if __name__ == "__main__":
    unittest.main()
