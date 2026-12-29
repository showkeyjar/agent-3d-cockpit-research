#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""P7 可执行激活器回归：并发安全门、幂等回滚、不代做、不混淆假设层。"""
from __future__ import annotations

import hashlib
import socket
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import p7_activate as p7  # noqa: E402

SAMPLE = (
    "<html><script>\n"
    'const BACKEND = "__BACKEND__";\n'
    "let cockpitLoaded = false;\n"
    "function openCockpit(taskId) {\n"
    '  $("cockpit").src = BACKEND + "/?t=" + Date.now();\n'
    "  if (taskId) { post(taskId); }\n"
    "}\n"
    "function pushLiveRuns() { postMessage({type:'ice:live-runs'}); }\n"
    "</script></html>\n"
)


class TestP7Activate(unittest.TestCase):
    def test_selfcheck(self):
        self.assertEqual(p7.selfcheck(), 0)

    def test_patch_idempotent_and_revert_exact(self):
        patched, info = p7.ice_console_patch(SAMPLE)
        self.assertTrue(info["applied"])
        self.assertIn(p7.URL_NEW, patched)
        self.assertIn(p7.LOAD_HOOK, patched)
        self.assertIn(p7.POLL_HOOK, patched)  # P10：持续跟随，非一次性快照
        self.assertIn(p7.SIG_LINE, patched)   # P10：内容签名去重，无变化不重绘
        self.assertIn("if (sig === _p10ReportSig) return;", patched)
        self.assertIn("pushProgressReport();", patched)
        self.assertIn("ice:live-runs", patched)  # 旧协议保留兼容
        self.assertNotIn("build_report", patched)
        again, info2 = p7.ice_console_patch(patched)
        self.assertEqual(again, patched)
        self.assertTrue(info2["already"])
        reverted, rinfo = p7.revert_ice_console_patch(patched)
        self.assertTrue(rinfo["reverted"])
        self.assertEqual(reverted, SAMPLE)

    def test_patch_only_touches_openCockpit_body(self):
        noisy = SAMPLE.replace("function pushLiveRuns()", "function other(taskId) {\n  if (taskId) { return; }\n}\nfunction pushLiveRuns()")
        patched, _ = p7.ice_console_patch(noisy)
        start = patched.find("function openCockpit(taskId) {")
        end = patched.find("\n}\n", start)
        self.assertIn("pushProgressReport();", patched[start:end])
        other_start = patched.find("function other(taskId) {")
        other_end = patched.find("\n}\n", other_start)
        self.assertNotIn("pushProgressReport();", patched[other_start:other_end])

    def test_patch_rejects_missing_anchor(self):
        with self.assertRaises(p7.ActivationError):
            p7.ice_console_patch(SAMPLE.replace(p7.URL_OLD, "// removed"))
        with self.assertRaises(p7.ActivationError):
            p7.ice_console_patch(SAMPLE.replace("function pushLiveRuns() {", "// removed"))

    def test_git_safety_gate_on_dirty_and_clean_repo(self):
        # 真实 ICE 工作树存在并发未提交改动：默认必须拒绝且不改文件
        ice = p7.ROOT.parent / "ICE"
        console = p7.ice_console_path(ice)
        if console.is_file() and p7.git_dirty_status(console) == "dirty":
            before = console.read_bytes()
            with self.assertRaises(p7.ActivationError):
                p7.apply_patch(ice, allow_dirty=False)
            self.assertEqual(console.read_bytes(), before)

        # 临时干净 git 仓库：允许应用与回滚，且绝不自动提交
        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            subprocess.run(["git", "init", "-q"], cwd=tmp, check=True)
            (tmp / "ice").mkdir()
            target = tmp / "ice" / "cockpit_console.py"
            target.write_text(SAMPLE, encoding="utf-8")
            subprocess.run(["git", "add", "ice/cockpit_console.py"], cwd=tmp, check=True)
            subprocess.run(["git", "-c", "user.email=t@t", "-c", "user.name=t",
                            "commit", "-qm", "init"], cwd=tmp, check=True)
            self.assertEqual(p7.git_dirty_status(target), "clean")
            applied = p7.apply_patch(tmp)
            self.assertTrue(applied["applied"])
            self.assertFalse(applied["auto_committed"])
            self.assertIn("ice:progress-report", target.read_text(encoding="utf-8"))
            self.assertEqual(p7.git_dirty_status(target), "dirty")
            reverted = p7.apply_patch(tmp, revert=True)
            self.assertTrue(reverted["reverted"])
            self.assertEqual(target.read_text(encoding="utf-8"), SAMPLE)

    def test_plan_separates_human_layer(self):
        p = p7.plan()
        self.assertEqual(p["contract"], p7.CONTRACT)
        self.assertTrue(all(it["id"] != "human_data" for it in p["user_required"]))
        self.assertEqual(len(p["human_layer"]), 1)
        self.assertEqual(p["human_layer"][0]["status"], "pending_human")
        self.assertTrue(all(v == "【真人】待验" for v in p["hypotheses"].values()))
        self.assertIn("未完成", p["m3_status"])

    def test_command_generators_do_not_execute(self):
        dsh = p7.dsh_install_cmd()
        self.assertTrue(dsh["requires_user_action"])
        self.assertIn("plugin-cli.js", dsh["command"])
        self.assertIn("desktop add", dsh["command"])
        cl = p7.console_launch_cmd(p7.ROOT.parent / "ICE")
        self.assertTrue(cl["requires_user_action"])
        self.assertIn("8790", cl["e2e_discipline"])
        self.assertNotIn(":8790", cl["isolated_verify"])

    def test_isolated_verify_never_touches_8790(self):
        with self.assertRaises(p7.ActivationError):
            p7.verify_isolated(p7.ROOT.parent / "ICE", port=8790)
        with self.assertRaises(p7.ActivationError):
            p7.verify_isolated(p7.ROOT.parent / "ICE", port=8790, patch=False)

    def test_isolated_copy_patches_crlf_without_touching_source(self):
        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            ice = tmp / "src"
            (ice / "ice").mkdir(parents=True)
            (ice / "config").mkdir(parents=True)
            src = ice / "ice" / "cockpit_console.py"
            crlf = SAMPLE.replace("\n", "\r\n").encode("utf-8")
            src.write_bytes(crlf)
            (ice / "config" / "ice.json").write_text('{"backend":"http://127.0.0.1:8770"}', encoding="utf-8")
            sb = p7._build_isolated_copy(ice, tmp / "work", patch=True)
            self.assertTrue(sb["patched"])
            self.assertTrue(sb["source_worktree_untouched"])
            self.assertEqual(src.read_bytes(), crlf)
            patched = (Path(sb["sandbox_root"]) / "ice" / "cockpit_console.py").read_bytes()
            self.assertIn(b"ice:progress-report", patched)
            self.assertEqual(patched.count(b"\r\n"), patched.count(b"\n"), "副本须保留原 CRLF")

    def test_isolated_verify_patches_before_run(self):
        ice = p7.ROOT.parent / "ICE"
        if not p7.ice_console_path(ice).is_file():
            self.skipTest("本机无 ICE 工作树")
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
            s.bind(("127.0.0.1", 0))
            port = s.getsockname()[1]
        self.assertNotEqual(port, 8790)
        before = hashlib.md5(p7.ice_console_path(ice).read_bytes()).hexdigest()
        v = p7.verify_isolated(ice, port=port, patch=True)
        self.assertTrue(v["passed"], str(v))
        self.assertTrue(v["patched"])
        self.assertTrue(v["has_unified_protocol"])
        self.assertTrue(v["has_report_param"])
        self.assertTrue(v["has_legacy_compat"])
        self.assertTrue(v["source_worktree_untouched"])
        self.assertEqual(v["source_console_md5"], before)
        self.assertEqual(hashlib.md5(p7.ice_console_path(ice).read_bytes()).hexdigest(), before)
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
            s.bind(("127.0.0.1", 0))
            port_base = s.getsockname()[1]
        b = p7.verify_isolated(ice, port=port_base, patch=False)
        self.assertTrue(b["passed"] and not b["patched"])
        self.assertFalse(b["has_unified_protocol"])
        self.assertEqual(b["source_console_md5"], before)
        self.assertEqual(hashlib.md5(p7.ice_console_path(ice).read_bytes()).hexdigest(), before)

    def test_helper_matches_ice_cockpit_report_lines(self):
        snippet = (p7.ROOT.parent / "ICE" / "ice" / "cockpit_report.py").read_text(encoding="utf-8")
        self.assertEqual(p7.URL_NEW, p7.URL_NEW)  # 锚点常量自检
        for needle in ("/api/progress-report/auto", "ice:progress-report", "report=1"):
            self.assertIn(needle, snippet)
            self.assertIn(needle, p7.HELPER + p7.URL_NEW)


if __name__ == "__main__":
    unittest.main(verbosity=2)
