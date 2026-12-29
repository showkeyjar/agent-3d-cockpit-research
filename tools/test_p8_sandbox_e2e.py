#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""P8 沙箱 E2E 与封存回归：隔离、不碰 8790/用户工作树、锚点修正、证据分层。"""
from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import p7_activate as p7  # noqa: E402
import p8_sandbox_e2e as p8  # noqa: E402


class TestP8SandboxE2E(unittest.TestCase):
    def test_selfcheck(self):
        self.assertEqual(p8.selfcheck(), 0)

    def test_never_touches_user_8790(self):
        self.assertNotEqual(p8.free_port(), 8790)
        with self.assertRaises(p8.SandboxError):
            p8.run_e2e(port=8790)

    def test_sandbox_only_patches_copy(self):
        src = p8.DEFAULT_ICE / "ice" / "cockpit_console.py"
        before = src.read_bytes()
        with tempfile.TemporaryDirectory() as td:
            sb = p8.build_sandbox(p8.DEFAULT_ICE, Path(td), patch=True)
            self.assertTrue(sb["patched"])
            self.assertTrue(sb["source_worktree_untouched"])
            self.assertNotEqual(sb["src_console_md5"], sb["sandbox_console_md5"])
            text = Path(sb["console"]).read_text(encoding="utf-8")
            self.assertIn(p7.MARK_BEGIN, text)
            self.assertIn(p7.URL_NEW, text)
            self.assertEqual(src.read_bytes(), before)

    def test_real_html_multi_anchor_patch_and_exact_revert(self):
        real = (p8.DEFAULT_ICE / "ice" / "cockpit_console.py").read_text(encoding="utf-8")
        count = real.count(p7.URL_OLD)
        self.assertGreaterEqual(count, 2, "真实 HTML 存在多处 iframe 重载锚点")
        patched, info = p7.ice_console_patch(real)
        self.assertTrue(info["applied"])
        self.assertEqual(info["url_replacements"], count)
        self.assertNotIn(p7.URL_OLD, patched)
        self.assertIn(p7.LOAD_HOOK, patched)
        fn = patched.find("function openCockpit(taskId) {")
        body = patched[fn:patched.find("\n}\n", fn)]
        self.assertIn("pushProgressReport();", body)
        # load 监听必须在顶层，而非嵌在 refreshHealth 等条件分支内
        hook_line = [ln for ln in patched.splitlines() if ln.strip() == p7.LOAD_HOOK]
        self.assertEqual(len(hook_line), 1)
        reverted, rinfo = p7.revert_ice_console_patch(patched)
        self.assertTrue(rinfo["reverted"])
        self.assertEqual(reverted, real)

    def test_seal_never_promotes_hypotheses(self):
        stub = {
            "passed": True, "port": 8799, "isolated": True,
            "checks": {"iframe_report_param": True, "unified_postmessage": True},
            "failure_reason": "",
        }
        sealed = p8.seal(out_dir=None, e2e=stub)
        self.assertEqual(sealed["layer"], "装置层（apparatus-only）")
        self.assertTrue(sealed["apparatus"]["p8_sandbox_e2e"])
        self.assertTrue(all(v == "【真人】待验" for v in sealed["human_layer"]["hypotheses"].values()))
        self.assertIn("未完成", sealed["human_layer"]["m3_status"])
        md = p8.render_seal_md(sealed)
        self.assertIn("装置层", md)
        self.assertIn("【真人】待验", md)
        self.assertIn("M3：**未完成", md)


if __name__ == "__main__":
    unittest.main(verbosity=2)
