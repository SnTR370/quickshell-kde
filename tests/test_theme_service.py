#!/usr/bin/env python3
"""
ThemeService validation, startup consistency, apply-commit atomicity,
persistence gating, native Qt color validation, and shellPath resolution tests.

Safe-by-default layers (executed by `python3 -m unittest discover -s tests`):
1. Static contracts + qmllint on `services/theme/ThemeService.qml` (validation
   gates, non-blocking FileView configuration, native Qt.color() delegation,
   Quickshell.shellPath usage, no legacy file:// string stripping, apply-before-
   commit + deferred persistence, JsonStore preservation).
2. Deterministic Node `vm` behavioral tests against `services/theme/ThemeLoader.js`:
   - Delayed default theme load followed by configured theme load
   - Rapid consecutive theme selections with pending supersession
   - Out-of-order and superseded completions (both success and failure)
   - Token validation matching documented Qt 6 QColor::fromString hex formats
     (#RGB, #RRGGBB, #AARRGGBB, #RRRGGGBBB, #RRRRGGGGBBBB) + "transparent",
     delegating to injected native Qt.color() validator when provided, and
     rejecting unsupported #1234 and rgb()/rgba() syntax
   - Applied-state consistency: appliedThemeId and hasAppliedTheme update ONLY
     after applyTheme() succeeds; failed applyTheme() (throwing / false / missing)
     never updates applied state, never persists, and triggers cold-start recovery
   - Deferred persistence gating: separate requested / applied / persisted
     states; persist ONLY after authoritative saveThemeSelection() load
     succeeds and applies; never persist failed reads, invalid data, failed
     applies, superseded saves, plain selectTheme(), or automatic startup fallback
   - Missing file and failed read handling (preserving active theme, cold-start
     recovery to breeze-dark, no recovery loop if default fails)
   - Startup ordering (config-before-default, user-before-late-config, same-theme coalesce)
   - Real shipped `themes/*.json` validation
3. Filesystem path resolution tests with real directories containing spaces
   and real symlinked installation roots (including symlink retargeting).

Note on validation boundaries:
- Layers 1-3 verify static contracts, pure JS state/validation logic under
  synthetic request IDs / mock appliers, and real filesystem path resolution.
  They do NOT execute Quickshell's C++ FileView or Qt 6 QML Qt.color() runtime.

Opt-in offscreen layer (`QS_KDE_OFFSCREEN_TESTS=1`):
- `TestThemeServiceValidation.test_probe_validation_results` remains gated via
  `require_offscreen_tests()` and never executes during default discovery.
"""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from urllib.parse import quote

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from qs_test_env import (  # noqa: E402
    DEFAULT_WORKSPACE_LINKS,
    isolated_probe_env,
    isolated_probe_workspace,
    require_offscreen_tests,
    run_isolated_probe,
    write_probe,
)

THEME_LOADER_JS = os.path.join(REPO, "services/theme/ThemeLoader.js")
THEME_SERVICE_QML = os.path.join(REPO, "services/theme/ThemeService.qml")
THEMES_DIR = os.path.join(REPO, "themes")


PROBE_QML = """import QtQuick
import Quickshell
import "./services"

Scope {
    Timer {
        interval: 400; running: true; repeat: false
        onTriggered: {
            console.log("THEME-VALIDATION-RESULT:" + JSON.stringify({
                breeze: ThemeService.isValidThemeId("breeze-dark"),
                traversal: ThemeService.isValidThemeId("../../etc/passwd"),
                slash: ThemeService.isValidThemeId("a/b"),
                dotdot: ThemeService.isValidThemeId(".."),
                leadingDot: ThemeService.isValidThemeId(".hidden"),
                leadingDash: ThemeService.isValidThemeId("-arg"),
                number: ThemeService.isValidThemeId(42),
                nul: ThemeService.isValidThemeId(null),
                empty: ThemeService.isValidThemeId(""),
                space: ThemeService.isValidThemeId("   "),
                long: ThemeService.isValidThemeId("x".repeat(65)),
                ok64: ThemeService.isValidThemeId("x".repeat(64)),
                defaultApplied: Theme.activeThemeId === "breeze-dark" || Theme.activeThemeId === ""
            }));
            Qt.exit(0);
        }
    }
}
"""


NODE_DRIVER = r"""
const fs = require('fs');
const vm = require('vm');
const src = fs.readFileSync(process.argv[1], 'utf8').replace(/^\.pragma.*$/m, '');
const ctx = {};
vm.createContext(ctx);
vm.runInContext(src, ctx);

const input = JSON.parse(process.argv[2]);
const out = {};

const resolvePath = id => (input.shellDir ? (input.shellDir + '/themes/' + id + '.json') : ('/shell/themes/' + id + '.json'));

function buildColorValidator(spec) {
    if (!spec) return undefined;
    if (spec.mode === 'allowList') {
        const set = new Set(spec.allowed || []);
        return s => set.has(s);
    }
    if (spec.mode === 'throwOnInvalid') {
        const set = new Set(spec.allowed || []);
        return s => {
            if (!set.has(s)) throw new Error('Invalid color name: ' + s);
            return true;
        };
    }
    return undefined;
}

if (input.op === 'validateIds') {
    out.results = {};
    for (const [k, v] of Object.entries(input.cases)) {
        out.results[k] = ctx.isValidThemeId(v);
    }
} else if (input.op === 'parse') {
    const validator = buildColorValidator(input.colorValidator);
    out.parsed = ctx.parseThemeJson(input.raw, input.expectedId, validator);
} else if (input.op === 'resolvePath') {
    const shellPathFn = input.hasShellPath
        ? (rel => input.shellDir + '/' + rel)
        : null;
    out.resolved = ctx.resolveShellFilePath(input.relativePath, shellPathFn, input.fallbackUrl);
} else if (input.op === 'scenario') {
    const state = ctx.createState();
    const steps = [];
    const applied = [];
    const persisted = [];
    const started = [];
    const validator = buildColorValidator(input.colorValidator);

    for (const ev of input.events) {
        if (ev.type === 'recordPersisted') {
            ctx.recordPersistedTheme(state, ev.themeId);
            steps.push({ ev, res: { kind: 'recorded' }, state: JSON.parse(JSON.stringify(state)) });
        } else if (ev.type === 'request') {
            const res = ctx.requestTheme(state, ev.themeId, ev.source, resolvePath, { persist: !!ev.persist });
            if (res.kind === 'start') started.push(res.request);
            steps.push({ ev, res, state: JSON.parse(JSON.stringify(state)) });
        } else if (ev.type === 'complete') {
            const completeOpts = { colorValidator: validator };
            if (ev.applyMode === 'throw') {
                completeOpts.applyTheme = () => { throw new Error(ev.applyError || 'Theme.applyTheme failed'); };
            } else if (ev.applyMode === 'returnFalse') {
                completeOpts.applyTheme = () => false;
            } else if (ev.applyMode !== 'missing') {
                completeOpts.applyTheme = data => { applied.push(data); };
            }
            const res = ctx.completeRead(state, ev.requestId, ev.outcome, resolvePath, completeOpts);
            if (res.kind === 'apply' && res.shouldPersist) {
                persisted.push(res.themeId);
                ctx.recordPersistedTheme(state, res.themeId);
            }
            if (res.nextRequest) started.push(res.nextRequest);
            steps.push({ ev, res, state: JSON.parse(JSON.stringify(state)) });
        }
    }
    out.steps = steps;
    out.applied = applied;
    out.persisted = persisted;
    out.started = started;
    out.finalState = state;
}

console.log(JSON.stringify(out));
"""


def run_node(payload):
    if shutil.which("node") is None:
        raise unittest.SkipTest("node is required for JS unit tests")
    proc = subprocess.run(
        ["node", "-e", NODE_DRIVER, THEME_LOADER_JS, json.dumps(payload)],
        cwd=REPO,
        capture_output=True,
        text=True,
        timeout=15,
    )
    if proc.returncode != 0:
        raise AssertionError(f"node driver failed ({proc.returncode}): {proc.stderr}")
    return json.loads(proc.stdout)


def load_theme_text(theme_id):
    with open(os.path.join(THEMES_DIR, f"{theme_id}.json"), encoding="utf-8") as fh:
        return fh.read()


class TestThemeServiceValidation(unittest.TestCase):
    def test_select_theme_gates_on_validation(self):
        with open(THEME_SERVICE_QML, encoding="utf-8") as f:
            src = f.read()
        self.assertIn("function isValidThemeId(themeId)", src)
        self.assertIn('if (!isValidThemeId(themeId)) {\n            Log.warn("ThemeService", "Rejected invalid theme id: " + themeId);', src)
        self.assertIn('if (!isValidThemeId(themeId)) {\n            Log.warn("ThemeService", "Refused to save invalid theme id: " + themeId);', src)

    def test_fileview_native_color_apply_atomicity_and_shellpath_contracts(self):
        with open(THEME_SERVICE_QML, encoding="utf-8") as f:
            src = f.read()
        with open(THEME_LOADER_JS, encoding="utf-8") as f:
            loader_src = f.read()

        # Non-blocking read-only FileView owned by ThemeLoader state machine
        self.assertIn("FileView {", src)
        self.assertIn("preload: true", src)
        self.assertIn("blockLoading: false", src)
        self.assertIn("blockAllReads: false", src)
        self.assertIn("watchChanges: false", src)
        self.assertIn("themeFileView.reload()", src)
        self.assertIn("themeFileView.activeRequestId = 0;", src)
        self.assertNotIn('["cat",', src)
        self.assertNotIn("Process {", src)

        # Native Qt 6.2+ Qt.color() delegation; no large hardcoded named-color table or CSS rgb/rgba parser
        self.assertIn("function _isValidQtColor(value)", src)
        self.assertIn("Qt.color(trimmed)", src)
        self.assertIn("colorValidator: root._isValidQtColor", src)
        self.assertNotIn("NAMED_COLORS", loader_src)
        self.assertNotIn("rgb(", loader_src)
        self.assertNotIn("rgba(", loader_src)

        # Apply happens inside ThemeLoader.completeRead before applied state updates
        self.assertIn("applyTheme: function(themeData)", src)
        self.assertIn("Theme.applyTheme(themeData);", src)

        # Native Quickshell.shellPath replaces fragile file:// string stripping
        self.assertIn("Quickshell.shellPath(rel)", src)
        self.assertNotIn('.toString().replace(/^file:\\/\\//, "")', src)

        # Separated requested / applied / persisted states and deferred save after apply
        self.assertIn("property string requestedThemeId:", src)
        self.assertIn("property string appliedThemeId:", src)
        self.assertIn("property string persistedThemeId:", src)
        self.assertIn("if (res.shouldPersist)", src)
        self.assertIn('themeConfigStore.save({ "activeTheme": res.themeId });', src)

        def fn_body(sig):
            start = src.index(sig)
            open_idx = src.index("{", start)
            depth = 0
            for idx in range(open_idx, len(src)):
                if src[idx] == "{":
                    depth += 1
                elif src[idx] == "}":
                    depth -= 1
                    if depth == 0:
                        return src[open_idx + 1:idx]
            raise AssertionError(f"Unclosed function block for {sig}")

        save_body = fn_body("function saveThemeSelection(themeId)")
        self.assertNotIn("themeConfigStore.save(", save_body)
        self.assertIn('root._requestTheme(cleanId, "user", true);', save_body)

        sel_body = fn_body("function selectTheme(themeId)")
        self.assertNotIn("themeConfigStore.save(", sel_body)
        self.assertIn('root._requestTheme(themeId, "user", false);', sel_body)

        # JsonStore persistence and fallback semantics preserved
        self.assertIn("JsonStore {", src)
        self.assertIn("onSavedValue:", src)

    def test_qml_lint(self):
        res = subprocess.run(
            ["qmllint", "services/theme/ThemeService.qml"],
            cwd=REPO, capture_output=True, text=True)
        self.assertEqual(res.returncode, 0, f"qmllint failed: {res.stderr}")

    def test_probe_validation_results(self):
        require_offscreen_tests("ThemeService offscreen QML validation probe")
        if shutil.which("quickshell") is None or shutil.which("dbus-run-session") is None:
            self.skipTest("quickshell or dbus-run-session not available")
        with tempfile.TemporaryDirectory(prefix="qs-theme-") as tmpdir:
            # Probe lives in a throwaway symlink workspace inside tmpdir:
            # repo-relative imports and Quickshell.shellPath("themes/...") resolve.
            workspace = isolated_probe_workspace(
                os.path.join(tmpdir, "ws"),
                links=DEFAULT_WORKSPACE_LINKS + ("themes",),
            )
            probe = write_probe(workspace, PROBE_QML, "_theme_validation_probe.qml")
            env = isolated_probe_env(tmpdir)
            env.update({
                "XDG_CONFIG_HOME": tmpdir,
            })
            proc = run_isolated_probe(probe, env, timeout=60)
            combined = (proc.stdout or "") + "\n" + (proc.stderr or "")
            lines = [ln for ln in combined.splitlines() if "THEME-VALIDATION-RESULT:" in ln]
            self.assertTrue(lines, f"missing marker in output:\n{combined}")
            data = json.loads(lines[-1].split("THEME-VALIDATION-RESULT:", 1)[1])
            for key in ("breeze",):
                self.assertTrue(data[key], f"{key} must be a valid theme id")
            for key in ("traversal", "slash", "dotdot", "leadingDot", "leadingDash",
                        "number", "nul", "empty", "space", "long"):
                self.assertFalse(data[key], f"{key} must be rejected")
            self.assertTrue(data["ok64"], "64-char id within charset must be accepted")


class TestThemeServiceConsistency(unittest.TestCase):
    """Deterministic unit tests for ThemeLoader request ownership, validation, apply atomicity, and persistence."""

    def test_theme_id_validation_preserves_user_defined_ids_and_blocks_traversal(self):
        res = run_node({
            "op": "validateIds",
            "cases": {
                "breeze": "breeze-dark",
                "userCustom": "my_custom.theme-2",
                "ok64": "x" * 64,
                "tooLong": "x" * 65,
                "traversal": "../../etc/passwd",
                "slash": "sub/theme",
                "dotdot": "a..b",
                "leadingDot": ".hidden",
                "leadingDash": "-flag",
                "empty": "",
                "spaces": "   ",
                "number": 42,
                "nul": None,
            },
        })["results"]
        self.assertTrue(res["breeze"])
        self.assertTrue(res["userCustom"])
        self.assertTrue(res["ok64"])
        for bad in ("tooLong", "traversal", "slash", "dotdot", "leadingDot", "leadingDash", "empty", "spaces", "number", "nul"):
            self.assertFalse(res[bad], f"{bad} must be rejected")

    def test_all_shipped_theme_files_parse_cleanly(self):
        for tid in ("breeze-dark", "catppuccin-mocha", "nord", "tokyo-night"):
            res = run_node({
                "op": "parse",
                "raw": load_theme_text(tid),
                "expectedId": tid,
            })["parsed"]
            self.assertTrue(res["ok"], f"Shipped theme {tid} failed validation: {res}")
            self.assertEqual(res["data"]["id"], tid)

    def test_token_type_validation_matches_qcolor_and_delegates_to_native_validator(self):
        # 1. Malformed supplied token values & unsupported non-QColor syntax must fail
        invalid_cases = [
            ('{"background":true}', "boolean color"),
            ('{"background":123}', "numeric color"),
            ('{"background":null}', "null color"),
            ('{"background":""}', "empty color"),
            ('{"background":"not-a-color"}', "invalid color keyword"),
            ('{"background":"#1234"}', "unsupported 4-digit #RGBA hex"),
            ('{"background":"#12345"}', "invalid 5-digit hex"),
            ('{"background":"#1234567"}', "invalid 7-digit hex"),
            ('{"background":"#gggggg"}', "non-hex chars"),
            ('{"background":"rgb(61, 174, 233)"}', "unsupported CSS rgb() string"),
            ('{"background":"rgba(63, 70, 76, 0.85)"}', "unsupported CSS rgba() string"),
            ('{"radiusSmall":"not-a-number"}', "string radius"),
            ('{"radiusMedium":true}', "boolean radius"),
            ('{"radiusLarge":-4}', "negative radius"),
            ('{"radiusFull":"9999"}', "string radiusFull"),
            ('{"fontFamily":42}', "numeric fontFamily"),
            ('{"fontFamilyMono":""}', "empty fontFamilyMono"),
            ('{"fontFamily":"   "}', "whitespace fontFamily"),
            ('{"background":"#232629","radiusSmall":"not-a-number"}', "mixed valid and invalid token"),
            ('{"background":"#232629","primary":false}', "valid background with invalid primary"),
            ('{"background":"#232629","id":"../../evil"}', "invalid metadata id"),
            ('{"background":"#232629","name":123}', "invalid metadata name"),
            ('{"radiusFull":9999}', "unconsumed radiusFull alone without consumed tokens"),
        ]
        for raw, label in invalid_cases:
            res = run_node({"op": "parse", "raw": raw, "expectedId": "bad-custom"})["parsed"]
            self.assertFalse(res["ok"], f"Expected rejection for {label}: {raw}")
            self.assertEqual(res["phase"], "validate", f"Unexpected phase for {label}: {res}")

        # 2. All 5 documented Qt 6 QColor::fromString hex formats + transparent + valid partials
        valid_cases = [
            ('{"background":"#fff"}', "3-digit #RGB"),
            ('{"background":"#002b36"}', "6-digit #RRGGBB"),
            ('{"primary":"#803daee9"}', "8-digit #AARRGGBB"),
            ('{"background":"#111222333"}', "9-digit #RRRGGGBBB"),
            ('{"background":"#111122223333"}', "12-digit #RRRRGGGGBBBB"),
            ('{"background":"transparent"}', "transparent keyword"),
            ('{"radiusSmall":0,"radiusMedium":8.5}', "zero and fractional numeric radii"),
            ('{"fontFamily":"Inter, Noto Sans, sans-serif"}', "font token only"),
            ('{"background":"#101418","author":"user","customNote":"keep"}', "partial theme with extra metadata"),
        ]
        for raw, label in valid_cases:
            res = run_node({"op": "parse", "raw": raw, "expectedId": "my-partial"})["parsed"]
            self.assertTrue(res["ok"], f"Valid QColor/partial theme rejected ({label}): {res}")
            self.assertEqual(res["data"]["id"], "my-partial")

        # 3. Delegation to injected native Qt.color() validator (preserves custom Qt SVG named colors
        #    without hardcoded table and catches validator exceptions)
        res_named_ok = run_node({
            "op": "parse",
            "raw": '{"background":"steelblue","foreground":"white"}',
            "expectedId": "qt-named-custom",
            "colorValidator": {"mode": "throwOnInvalid", "allowed": ["steelblue", "white"]},
        })["parsed"]
        self.assertTrue(res_named_ok["ok"], f"Injected validator must allow Qt named colors: {res_named_ok}")
        self.assertEqual(res_named_ok["data"]["background"], "steelblue")

        res_named_bad = run_node({
            "op": "parse",
            "raw": '{"background":"not-a-qt-color"}',
            "expectedId": "qt-named-bad",
            "colorValidator": {"mode": "throwOnInvalid", "allowed": ["steelblue", "white"]},
        })["parsed"]
        self.assertFalse(res_named_bad["ok"])
        self.assertEqual(res_named_bad["phase"], "validate")

    def test_failed_apply_never_updates_applied_state_or_persists(self):
        breeze_raw = load_theme_text("breeze-dark")
        nord_raw = load_theme_text("nord")
        tokyo_raw = load_theme_text("tokyo-night")

        # 1. Apply throws after nord is already applied & persisted -> appliedThemeId and
        #    persistedThemeId MUST remain "nord", never "tokyo-night".
        res_after_valid = run_node({
            "op": "scenario",
            "events": [
                {"type": "recordPersisted", "themeId": "nord"},
                {"type": "request", "themeId": "nord", "source": "config", "persist": False},
                {"type": "complete", "requestId": 1, "outcome": {"ok": True, "text": nord_raw}},
                {"type": "request", "themeId": "tokyo-night", "source": "user", "persist": True},
                {"type": "complete", "requestId": 2, "outcome": {"ok": True, "text": tokyo_raw}, "applyMode": "throw", "applyError": "QML binding failure"},
            ],
        })
        step_fail = res_after_valid["steps"][4]
        self.assertEqual(step_fail["res"]["kind"], "error")
        self.assertFalse(step_fail["res"]["applied"])
        self.assertFalse(step_fail["res"]["shouldPersist"])
        self.assertEqual(step_fail["res"]["error"]["phase"], "apply")
        self.assertIn("QML binding failure", step_fail["res"]["error"]["detail"])
        self.assertEqual(res_after_valid["finalState"]["appliedThemeId"], "nord")
        self.assertTrue(res_after_valid["finalState"]["hasAppliedTheme"])
        self.assertEqual(res_after_valid["finalState"]["persistedThemeId"], "nord")
        self.assertEqual(res_after_valid["persisted"], [])

        # 2. Apply throws on cold start (saveThemeSelection before any theme applied):
        #    appliedThemeId stays "", hasAppliedTheme stays False, never persists, and
        #    recovers automatically to breeze-dark (also without persisting recovery).
        res_cold = run_node({
            "op": "scenario",
            "events": [
                {"type": "recordPersisted", "themeId": "breeze-dark"},
                {"type": "request", "themeId": "tokyo-night", "source": "user", "persist": True},
                {"type": "complete", "requestId": 1, "outcome": {"ok": True, "text": tokyo_raw}, "applyMode": "throw"},
                {"type": "complete", "requestId": 2, "outcome": {"ok": True, "text": breeze_raw}},
            ],
        })
        step_cold_fail = res_cold["steps"][2]
        self.assertEqual(step_cold_fail["res"]["kind"], "error-recover")
        self.assertFalse(step_cold_fail["res"]["applied"])
        self.assertFalse(step_cold_fail["res"]["shouldPersist"])
        self.assertEqual(step_cold_fail["state"]["appliedThemeId"], "")
        self.assertFalse(step_cold_fail["state"]["hasAppliedTheme"])
        self.assertEqual(step_cold_fail["res"]["nextRequest"]["themeId"], "breeze-dark")
        self.assertEqual(step_cold_fail["res"]["nextRequest"]["source"], "recovery")
        # After recovery succeeds: breeze-dark is applied, but NOT persisted
        self.assertEqual(res_cold["finalState"]["appliedThemeId"], "breeze-dark")
        self.assertTrue(res_cold["finalState"]["hasAppliedTheme"])
        self.assertEqual(res_cold["persisted"], [])

        # 3. Missing applier or applyTheme returning false must never mark applied or persist
        for mode in ("missing", "returnFalse"):
            res_mode = run_node({
                "op": "scenario",
                "events": [
                    {"type": "request", "themeId": "breeze-dark", "source": "user", "persist": True},
                    {"type": "complete", "requestId": 1, "outcome": {"ok": True, "text": breeze_raw}, "applyMode": mode},
                ],
            })
            self.assertEqual(res_mode["steps"][1]["res"]["kind"], "error", f"{mode} must fail")
            self.assertEqual(res_mode["steps"][1]["res"]["error"]["phase"], "apply")
            self.assertEqual(res_mode["finalState"]["appliedThemeId"], "")
            self.assertFalse(res_mode["finalState"]["hasAppliedTheme"])
            self.assertEqual(res_mode["persisted"], [])
            # Default theme apply failure must not infinite-loop recovery
            self.assertIsNone(res_mode["steps"][1]["res"]["nextRequest"])

    def test_persistence_gating_only_persists_authoritative_applied_save_requests(self):
        breeze_raw = load_theme_text("breeze-dark")
        nord_raw = load_theme_text("nord")
        tokyo_raw = load_theme_text("tokyo-night")
        cat_raw = load_theme_text("catppuccin-mocha")

        # 1. Explicit saveThemeSelection() does NOT persist before read/apply completes;
        #    persists ONLY after authoritative load succeeds, validates, and applies.
        res_save = run_node({
            "op": "scenario",
            "events": [
                {"type": "recordPersisted", "themeId": "breeze-dark"},
                {"type": "request", "themeId": "nord", "source": "user", "persist": True},
                {"type": "complete", "requestId": 1, "outcome": {"ok": True, "text": nord_raw}},
            ],
        })
        self.assertEqual(res_save["steps"][1]["state"]["desiredThemeId"], "nord")
        self.assertEqual(res_save["steps"][1]["state"]["appliedThemeId"], "")
        self.assertEqual(res_save["steps"][1]["state"]["persistedThemeId"], "breeze-dark")
        self.assertTrue(res_save["steps"][2]["res"]["shouldPersist"])
        self.assertEqual(res_save["persisted"], ["nord"])
        self.assertEqual(res_save["finalState"]["appliedThemeId"], "nord")
        self.assertEqual(res_save["finalState"]["persistedThemeId"], "nord")

        # 2. selectTheme() (persist=False) applies without persisting
        res_select = run_node({
            "op": "scenario",
            "events": [
                {"type": "recordPersisted", "themeId": "nord"},
                {"type": "request", "themeId": "tokyo-night", "source": "user", "persist": False},
                {"type": "complete", "requestId": 1, "outcome": {"ok": True, "text": tokyo_raw}},
            ],
        })
        self.assertFalse(res_select["steps"][2]["res"]["shouldPersist"])
        self.assertEqual(res_select["persisted"], [])
        self.assertEqual(res_select["finalState"]["appliedThemeId"], "tokyo-night")
        self.assertEqual(res_select["finalState"]["persistedThemeId"], "nord")

        # 3. Failed read (missing/unreadable) on saveThemeSelection() never persists
        res_missing = run_node({
            "op": "scenario",
            "events": [
                {"type": "recordPersisted", "themeId": "nord"},
                {"type": "request", "themeId": "nord", "source": "config", "persist": False},
                {"type": "complete", "requestId": 1, "outcome": {"ok": True, "text": nord_raw}},
                {"type": "request", "themeId": "missing-custom", "source": "user", "persist": True},
                {"type": "complete", "requestId": 2, "outcome": {"ok": False, "errorCode": 2, "errorText": "FileNotFound"}},
            ],
        })
        self.assertFalse(res_missing["steps"][4]["res"]["shouldPersist"])
        self.assertEqual(res_missing["persisted"], [])
        self.assertEqual(res_missing["finalState"]["appliedThemeId"], "nord")
        self.assertEqual(res_missing["finalState"]["persistedThemeId"], "nord")

        # 4. Invalid theme data (bad token types) on saveThemeSelection() never persists
        res_invalid = run_node({
            "op": "scenario",
            "events": [
                {"type": "recordPersisted", "themeId": "nord"},
                {"type": "request", "themeId": "nord", "source": "config", "persist": False},
                {"type": "complete", "requestId": 1, "outcome": {"ok": True, "text": nord_raw}},
                {"type": "request", "themeId": "bad-custom", "source": "user", "persist": True},
                {"type": "complete", "requestId": 2, "outcome": {"ok": True, "text": '{"background":true}'}},
            ],
        })
        self.assertEqual(res_invalid["steps"][4]["res"]["kind"], "error")
        self.assertEqual(res_invalid["steps"][4]["res"]["error"]["phase"], "validate")
        self.assertFalse(res_invalid["steps"][4]["res"]["shouldPersist"])
        self.assertEqual(res_invalid["persisted"], [])
        self.assertEqual(res_invalid["finalState"]["appliedThemeId"], "nord")
        self.assertEqual(res_invalid["finalState"]["persistedThemeId"], "nord")

        # 5. Superseded save request followed by plain selectTheme(): neither persists
        res_sup_sel = run_node({
            "op": "scenario",
            "events": [
                {"type": "recordPersisted", "themeId": "breeze-dark"},
                {"type": "request", "themeId": "nord", "source": "user", "persist": True},
                {"type": "request", "themeId": "tokyo-night", "source": "user", "persist": False},
                {"type": "complete", "requestId": 1, "outcome": {"ok": True, "text": nord_raw}},
                {"type": "complete", "requestId": 2, "outcome": {"ok": True, "text": tokyo_raw}},
            ],
        })
        self.assertEqual(res_sup_sel["steps"][3]["res"]["kind"], "superseded")
        self.assertFalse(res_sup_sel["steps"][3]["res"]["shouldPersist"])
        self.assertFalse(res_sup_sel["steps"][4]["res"]["shouldPersist"])
        self.assertEqual(res_sup_sel["persisted"], [])
        self.assertEqual(res_sup_sel["finalState"]["appliedThemeId"], "tokyo-night")
        self.assertEqual(res_sup_sel["finalState"]["persistedThemeId"], "breeze-dark")

        # 6. Superseded save request followed by newer save request: only final save persists
        res_sup_save = run_node({
            "op": "scenario",
            "events": [
                {"type": "recordPersisted", "themeId": "breeze-dark"},
                {"type": "request", "themeId": "nord", "source": "user", "persist": True},
                {"type": "request", "themeId": "catppuccin-mocha", "source": "user", "persist": True},
                {"type": "complete", "requestId": 1, "outcome": {"ok": True, "text": nord_raw}},
                {"type": "complete", "requestId": 2, "outcome": {"ok": True, "text": cat_raw}},
            ],
        })
        self.assertEqual(res_sup_save["persisted"], ["catppuccin-mocha"])
        self.assertEqual(res_sup_save["finalState"]["appliedThemeId"], "catppuccin-mocha")
        self.assertEqual(res_sup_save["finalState"]["persistedThemeId"], "catppuccin-mocha")

        # 7. Automatic startup default & cold-start recovery fallback NEVER persist
        res_fallback = run_node({
            "op": "scenario",
            "events": [
                {"type": "recordPersisted", "themeId": "missing-configured"},
                {"type": "request", "themeId": "breeze-dark", "source": "default", "persist": True},
                {"type": "request", "themeId": "missing-configured", "source": "config", "persist": True},
                {"type": "complete", "requestId": 1, "outcome": {"ok": True, "text": breeze_raw}},
                {"type": "complete", "requestId": 2, "outcome": {"ok": False, "errorCode": 2, "errorText": "FileNotFound"}},
                {"type": "complete", "requestId": 3, "outcome": {"ok": True, "text": breeze_raw}},
            ],
        })
        self.assertEqual(res_fallback["finalState"]["appliedThemeId"], "breeze-dark")
        self.assertEqual(res_fallback["persisted"], [])
        self.assertEqual(res_fallback["finalState"]["persistedThemeId"], "missing-configured")

    def test_delayed_default_load_followed_by_configured_theme_applies_configured_only(self):
        breeze_raw = load_theme_text("breeze-dark")
        nord_raw = load_theme_text("nord")

        res = run_node({
            "op": "scenario",
            "events": [
                {"type": "request", "themeId": "breeze-dark", "source": "default"},
                {"type": "request", "themeId": "nord", "source": "config"},
                {"type": "complete", "requestId": 1, "outcome": {"ok": True, "text": breeze_raw}},
                {"type": "complete", "requestId": 2, "outcome": {"ok": True, "text": nord_raw}},
            ],
        })

        self.assertEqual(res["steps"][0]["res"]["kind"], "start")
        self.assertEqual(res["steps"][1]["res"]["kind"], "queued")
        self.assertEqual(res["steps"][2]["res"]["kind"], "superseded")
        self.assertFalse(res["steps"][2]["res"]["applied"])
        self.assertEqual(res["steps"][2]["res"]["nextRequest"]["themeId"], "nord")
        self.assertEqual(res["steps"][3]["res"]["kind"], "apply")
        self.assertEqual(res["steps"][3]["res"]["themeId"], "nord")

        self.assertEqual([t["id"] for t in res["applied"]], ["nord"])
        self.assertEqual(res["finalState"]["appliedThemeId"], "nord")
        self.assertEqual(res["finalState"]["desiredThemeId"], "nord")
        self.assertIsNone(res["finalState"]["inFlight"])
        self.assertIsNone(res["finalState"]["pending"])

    def test_rapid_consecutive_theme_selections_coalesce_and_apply_last_only(self):
        breeze_raw = load_theme_text("breeze-dark")
        tokyo_raw = load_theme_text("tokyo-night")

        res = run_node({
            "op": "scenario",
            "events": [
                {"type": "request", "themeId": "breeze-dark", "source": "default"},
                {"type": "request", "themeId": "catppuccin-mocha", "source": "user"},
                {"type": "request", "themeId": "nord", "source": "user"},
                {"type": "request", "themeId": "tokyo-night", "source": "user"},
                {"type": "complete", "requestId": 1, "outcome": {"ok": True, "text": breeze_raw}},
                {"type": "complete", "requestId": 4, "outcome": {"ok": True, "text": tokyo_raw}},
            ],
        })

        self.assertEqual([r["themeId"] for r in res["started"]], ["breeze-dark", "tokyo-night"])
        self.assertEqual([t["id"] for t in res["applied"]], ["tokyo-night"])
        self.assertEqual(res["finalState"]["appliedThemeId"], "tokyo-night")
        self.assertEqual(res["finalState"]["desiredThemeId"], "tokyo-night")
        self.assertEqual(res["finalState"]["latestRequestId"], 4)

    def test_out_of_order_and_stale_completions_are_ignored(self):
        breeze_raw = load_theme_text("breeze-dark")
        nord_raw = load_theme_text("nord")
        tokyo_raw = load_theme_text("tokyo-night")

        res = run_node({
            "op": "scenario",
            "events": [
                {"type": "request", "themeId": "breeze-dark", "source": "default"},
                {"type": "request", "themeId": "nord", "source": "config"},
                {"type": "complete", "requestId": 2, "outcome": {"ok": True, "text": nord_raw}},
                {"type": "complete", "requestId": 99, "outcome": {"ok": True, "text": tokyo_raw}},
                {"type": "complete", "requestId": 1, "outcome": {"ok": True, "text": breeze_raw}},
                {"type": "complete", "requestId": 1, "outcome": {"ok": True, "text": breeze_raw}},
                {"type": "complete", "requestId": 2, "outcome": {"ok": True, "text": nord_raw}},
                {"type": "complete", "requestId": 2, "outcome": {"ok": True, "text": breeze_raw}},
            ],
        })

        self.assertEqual(res["steps"][2]["res"]["kind"], "ignored")
        self.assertTrue(res["steps"][2]["res"]["stale"])
        self.assertEqual(res["steps"][3]["res"]["kind"], "ignored")
        self.assertEqual(res["steps"][5]["res"]["kind"], "ignored")
        self.assertEqual(res["steps"][7]["res"]["kind"], "ignored")
        self.assertEqual([t["id"] for t in res["applied"]], ["nord"])
        self.assertEqual(res["finalState"]["appliedThemeId"], "nord")

    def test_invalid_theme_files_preserve_active_theme_or_recover_on_cold_start(self):
        nord_raw = load_theme_text("nord")
        breeze_raw = load_theme_text("breeze-dark")

        for bad_payload in (
            "{not valid json", "", "   \n ", "[]", "null", "42",
            "{}", '{"unrelated": 1}', '{"background": true}', '{"radiusSmall": "not-a-number"}',
            '{"background": "#1234"}', '{"background": "rgb(1,2,3)"}',
        ):
            res = run_node({
                "op": "scenario",
                "events": [
                    {"type": "request", "themeId": "nord", "source": "config"},
                    {"type": "complete", "requestId": 1, "outcome": {"ok": True, "text": nord_raw}},
                    {"type": "request", "themeId": "corrupt-custom", "source": "user"},
                    {"type": "complete", "requestId": 2, "outcome": {"ok": True, "text": bad_payload}},
                ],
            })
            self.assertEqual(res["steps"][3]["res"]["kind"], "error", f"payload {bad_payload!r} must fail")
            self.assertIn(res["steps"][3]["res"]["error"]["phase"], ("parse", "validate"))
            self.assertEqual([t["id"] for t in res["applied"]], ["nord"])
            self.assertEqual(res["finalState"]["appliedThemeId"], "nord")

        res_cold = run_node({
            "op": "scenario",
            "events": [
                {"type": "request", "themeId": "breeze-dark", "source": "default"},
                {"type": "request", "themeId": "broken-config-theme", "source": "config"},
                {"type": "complete", "requestId": 1, "outcome": {"ok": True, "text": breeze_raw}},
                {"type": "complete", "requestId": 2, "outcome": {"ok": True, "text": "{corrupt"}},
                {"type": "complete", "requestId": 3, "outcome": {"ok": True, "text": breeze_raw}},
            ],
        })
        self.assertEqual(res_cold["steps"][3]["res"]["kind"], "error-recover")
        self.assertEqual(res_cold["steps"][3]["res"]["nextRequest"]["themeId"], "breeze-dark")
        self.assertEqual(res_cold["steps"][3]["res"]["nextRequest"]["source"], "recovery")
        self.assertEqual([t["id"] for t in res_cold["applied"]], ["breeze-dark"])
        self.assertEqual(res_cold["finalState"]["appliedThemeId"], "breeze-dark")

    def test_missing_file_and_failed_read_recover_safely_without_looping(self):
        nord_raw = load_theme_text("nord")
        breeze_raw = load_theme_text("breeze-dark")

        res_missing = run_node({
            "op": "scenario",
            "events": [
                {"type": "request", "themeId": "breeze-dark", "source": "default"},
                {"type": "request", "themeId": "nonexistent-theme", "source": "config"},
                {"type": "complete", "requestId": 1, "outcome": {"ok": True, "text": breeze_raw}},
                {"type": "complete", "requestId": 2, "outcome": {"ok": False, "errorCode": 2, "errorText": "FileNotFound"}},
                {"type": "complete", "requestId": 3, "outcome": {"ok": True, "text": breeze_raw}},
            ],
        })
        self.assertEqual(res_missing["steps"][3]["res"]["kind"], "error-recover")
        self.assertEqual(res_missing["steps"][3]["res"]["error"]["phase"], "read")
        self.assertIn("FileNotFound", res_missing["steps"][3]["res"]["error"]["detail"])
        self.assertEqual(res_missing["finalState"]["appliedThemeId"], "breeze-dark")

        res_perm = run_node({
            "op": "scenario",
            "events": [
                {"type": "request", "themeId": "nord", "source": "config"},
                {"type": "complete", "requestId": 1, "outcome": {"ok": True, "text": nord_raw}},
                {"type": "request", "themeId": "unreadable-theme", "source": "user"},
                {"type": "complete", "requestId": 2, "outcome": {"ok": False, "errorCode": 3, "errorText": "PermissionDenied"}},
            ],
        })
        self.assertEqual(res_perm["steps"][3]["res"]["kind"], "error")
        self.assertIsNone(res_perm["steps"][3]["res"]["nextRequest"])
        self.assertEqual(res_perm["finalState"]["appliedThemeId"], "nord")

        res_default_fail = run_node({
            "op": "scenario",
            "events": [
                {"type": "request", "themeId": "breeze-dark", "source": "default"},
                {"type": "complete", "requestId": 1, "outcome": {"ok": False, "errorCode": 2, "errorText": "FileNotFound"}},
            ],
        })
        self.assertEqual(res_default_fail["steps"][1]["res"]["kind"], "error")
        self.assertIsNone(res_default_fail["steps"][1]["res"]["nextRequest"])
        self.assertIsNone(res_default_fail["finalState"]["inFlight"])

    def test_user_defined_theme_and_startup_priority_invariants(self):
        custom_json = json.dumps({"name": "Solar Custom", "background": "#002b36", "primary": "#268bd2"})
        breeze_raw = load_theme_text("breeze-dark")
        tokyo_raw = load_theme_text("tokyo-night")

        res_user = run_node({
            "op": "scenario",
            "events": [
                {"type": "request", "themeId": "solar-custom_v1", "source": "config"},
                {"type": "request", "themeId": "breeze-dark", "source": "default"},
                {"type": "complete", "requestId": 1, "outcome": {"ok": True, "text": custom_json}},
            ],
        })
        self.assertEqual(res_user["steps"][1]["res"]["kind"], "ignored")
        self.assertEqual(res_user["applied"][0]["id"], "solar-custom_v1")
        self.assertEqual(res_user["finalState"]["appliedThemeId"], "solar-custom_v1")

        res_prio = run_node({
            "op": "scenario",
            "events": [
                {"type": "request", "themeId": "breeze-dark", "source": "default"},
                {"type": "request", "themeId": "tokyo-night", "source": "user"},
                {"type": "request", "themeId": "nord", "source": "config"},
                {"type": "complete", "requestId": 1, "outcome": {"ok": True, "text": breeze_raw}},
                {"type": "complete", "requestId": 2, "outcome": {"ok": True, "text": tokyo_raw}},
            ],
        })
        self.assertEqual(res_prio["steps"][2]["res"]["kind"], "ignored")
        self.assertEqual(res_prio["steps"][2]["res"]["reason"], "superseded-by-user")
        self.assertEqual(res_prio["finalState"]["appliedThemeId"], "tokyo-night")

        res_coal = run_node({
            "op": "scenario",
            "events": [
                {"type": "request", "themeId": "breeze-dark", "source": "default"},
                {"type": "request", "themeId": "breeze-dark", "source": "config"},
                {"type": "complete", "requestId": 1, "outcome": {"ok": True, "text": breeze_raw}},
            ],
        })
        self.assertEqual(res_coal["steps"][1]["res"]["kind"], "coalesced")
        self.assertEqual(len(res_coal["started"]), 1)
        self.assertEqual(res_coal["finalState"]["appliedThemeId"], "breeze-dark")


class TestThemeShellPathResolution(unittest.TestCase):
    """Task 3: validate Quickshell.shellPath with spaces and symlinked roots."""

    def test_paths_with_spaces_and_symlinked_installation_roots(self):
        with tempfile.TemporaryDirectory(prefix="qs theme spaces ") as tmpdir:
            real_v1 = os.path.join(tmpdir, "install root v1 with spaces")
            real_v2 = os.path.join(tmpdir, "install root v2 with spaces")
            symlink_parent = os.path.join(tmpdir, "config dir with spaces")
            active_link = os.path.join(symlink_parent, "active shell root")

            os.makedirs(os.path.join(real_v1, "themes"))
            os.makedirs(os.path.join(real_v1, "config"))
            os.makedirs(os.path.join(real_v2, "themes"))
            os.makedirs(symlink_parent)

            v1_theme = {"name": "Nord V1", "id": "nord", "background": "#111111"}
            v2_theme = {"name": "Nord V2", "id": "nord", "background": "#222222"}
            cfg_data = {"activeTheme": "nord"}

            with open(os.path.join(real_v1, "themes", "nord.json"), "w", encoding="utf-8") as fh:
                json.dump(v1_theme, fh)
            with open(os.path.join(real_v1, "config", "theme_config.json"), "w", encoding="utf-8") as fh:
                json.dump(cfg_data, fh)
            with open(os.path.join(real_v2, "themes", "nord.json"), "w", encoding="utf-8") as fh:
                json.dump(v2_theme, fh)

            os.symlink(real_v1, active_link)

            broken_legacy_url = "file://" + quote(os.path.join(active_link, "themes", "nord.json"))
            broken_legacy_path = broken_legacy_url.replace("file://", "", 1)
            self.assertIn("%20", broken_legacy_path)
            self.assertFalse(os.path.exists(broken_legacy_path), "Legacy URL-strip must be demonstrated broken on spaces")

            resolved_theme = run_node({
                "op": "resolvePath",
                "hasShellPath": True,
                "shellDir": active_link,
                "relativePath": "themes/nord.json",
                "fallbackUrl": broken_legacy_url,
            })["resolved"]
            self.assertNotIn("%20", resolved_theme)
            self.assertTrue(os.path.isfile(resolved_theme), f"Resolved path must exist on disk: {resolved_theme}")
            with open(resolved_theme, encoding="utf-8") as fh:
                self.assertEqual(json.load(fh)["background"], "#111111")

            resolved_cfg = run_node({
                "op": "resolvePath",
                "hasShellPath": True,
                "shellDir": active_link,
                "relativePath": "config/theme_config.json",
                "fallbackUrl": "",
            })["resolved"]
            self.assertTrue(os.path.isfile(resolved_cfg))
            with open(resolved_cfg, encoding="utf-8") as fh:
                self.assertEqual(json.load(fh)["activeTheme"], "nord")

            tmp_link = active_link + ".next"
            os.symlink(real_v2, tmp_link)
            os.replace(tmp_link, active_link)
            with open(resolved_theme, encoding="utf-8") as fh:
                self.assertEqual(json.load(fh)["background"], "#222222")

            fallback_decoded = run_node({
                "op": "resolvePath",
                "hasShellPath": False,
                "shellDir": "",
                "relativePath": "themes/nord.json",
                "fallbackUrl": broken_legacy_url,
            })["resolved"]
            self.assertEqual(fallback_decoded, os.path.join(active_link, "themes", "nord.json"))
            self.assertTrue(os.path.isfile(fallback_decoded))


if __name__ == "__main__":
    unittest.main()
