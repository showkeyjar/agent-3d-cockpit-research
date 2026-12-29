#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""P11 宿主落地收口回归：CRLF 最小补丁、git apply 逐字验真、只看不碰、证据分层。"""
from __future__ import annotations

import hashlib
import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
for p in (str(HERE), str(HERE.parent)):
    if p not in sys.path:
        sys.path.insert(0, p)
import p11_activation as p11  # noqa: E402
import p7_activate as p7  # noqa: E402

SAMPLE_LF = (
    "# ruff: noqa: E501\n"
    'const BACKEND = "http://127.0.0.1:8770";\n'
    "let cockpitLoaded = false;\n"
    "function openCockpit(taskId) {\n"
    '  $("cockpit").src = BACKEND + "/?t=" + Date.now();\n'
    "  if (taskId) { post(taskId); }\n"
    "}\n"
    "function pushLiveRuns() { postMessage({type:'ice:live-runs'}); }\n"
)
# 模拟真实 ICE 控制台：多行上下文 + CRLF，保证补丁不能是全文件行尾改写
SAMPLE_CRLF = ("// header comment\r\n" * 20) + SAMPLE_LF.replace("\n", "\r\n")


def _sandbox(text: str) -> tuple[Path, Path]:
    base = Path(tempfile.mkdtemp(prefix="p11-test-"))
    ice = base / "ICE"
    (ice / "ice").mkdir(parents=True)
    src = ice / "ice" / "cockpit_console.py"
    src.write_bytes(text.encode("utf-8"))
    return ice, src


class TestP11Activation(unittest.TestCase):
    def test_crlf_patch_is_minimal_and_byte_exact(self) -> None:
        ice, src = _sandbox(SAMPLE_CRLF)
        before = src.read_bytes()
        out = ice.parent / "out"
        mf = p11.emit_package(ice, out)
        self.assertEqual(mf["eol_preserved"], "CRLF")
        self.assertEqual(src.read_bytes(), before, "emit-patch 绝不修改源文件")
        fwd = (out / p11.FORWARD_NAME).read_bytes().decode("utf-8")
        # 最小增量：不改动未涉及的 20 行头注释
        self.assertLess(fwd.count("\n"), 60)
        self.assertIn("\r\n", fwd, "补丁须保留原 CRLF 行尾")
        ok, patched, err = p11.git_apply_in_temp(before, fwd)
        self.assertTrue(ok, err)
        expected = p7.ice_console_patch(SAMPLE_CRLF.replace("\r\n", "\n"))[0].replace("\n", "\r\n")
        self.assertEqual(patched, expected.encode("utf-8"))
        self.assertEqual(patched.count(b"\r\n"), patched.count(b"\n"), "应用后仍为 CRLF")
        rev = (out / p11.REVERSE_NAME).read_bytes().decode("utf-8")
        ok_r, reverted, err_r = p11.git_apply_in_temp(patched, rev)
        self.assertTrue(ok_r, err_r)
        self.assertEqual(reverted, before, "反向补丁须逐字还原")

    def test_lf_source_supported(self) -> None:
        ice, src = _sandbox(SAMPLE_LF)
        before = src.read_bytes()
        out = ice.parent / "out"
        mf = p11.emit_package(ice, out)
        self.assertEqual(mf["eol_preserved"], "LF")
        v = p11.verify_package(out, ice)
        self.assertTrue(v["pass"], str(v["checks"]))
        self.assertEqual(src.read_bytes(), before)

    def test_verify_package_detects_tampering(self) -> None:
        ice, _ = _sandbox(SAMPLE_CRLF)
        out = ice.parent / "out"
        p11.emit_package(ice, out)
        pf = out / p11.FORWARD_NAME
        pf.write_bytes(pf.read_bytes().replace(b"setInterval(pushProgressReport, 3000);", b"// removed"))
        v = p11.verify_package(out, ice)
        self.assertFalse(v["pass"])
        self.assertFalse(v["checks"]["forward_sha256"])
        self.assertFalse(v["checks"]["patched_sha256"])

    def test_diagnose_stages(self) -> None:
        ice, src = _sandbox(SAMPLE_CRLF)
        d1 = p11.diagnose_console(ice)
        self.assertEqual(d1["stage"], "applicable")
        self.assertEqual(d1["eol"], "CRLF")
        self.assertEqual(d1["anchors"]["url_old"], 1)
        self.assertTrue(d1["applicable"])
        out = ice.parent / "out"
        self.assertFalse((out / p11.FORWARD_NAME).exists())
        p11.emit_package(ice, out)
        applied, patched, err = p11.git_apply_in_temp(src.read_bytes(),
                                                      (out / p11.FORWARD_NAME).read_bytes().decode("utf-8"))
        self.assertTrue(applied, err)
        src.write_bytes(patched)
        d2 = p11.diagnose_console(ice)
        self.assertEqual(d2["stage"], "already_applied")
        self.assertTrue(d2["p10_complete"])
        with self.assertRaises(p11.DeliveryError):
            p11.emit_package(ice, out)
        # 用反向补丁逐字还原后再制造锚点漂移
        ok_r, clean, err_r = p11.git_apply_in_temp(src.read_bytes(),
                                                   (out / p11.REVERSE_NAME).read_bytes().decode("utf-8"))
        self.assertTrue(ok_r, err_r)
        self.assertEqual(clean, SAMPLE_CRLF.encode("utf-8"))
        src.write_bytes(clean.replace(b"function pushLiveRuns() {", b"// drifted"))
        d3 = p11.diagnose_console(ice)
        self.assertEqual(d3["stage"], "anchor_drift")
        self.assertFalse(d3["applicable"])

    def test_real_ice_console_readonly_diagnosis(self) -> None:
        ice_root = p11.ROOT.parent / "ICE"
        path = p7.ice_console_path(ice_root)
        if not path.is_file():
            self.skipTest("本机无 ICE 工作树")
        before = hashlib.sha256(path.read_bytes()).hexdigest()
        d = p11.diagnose_console(ice_root)
        self.assertIn(d["stage"], ("applicable", "already_applied", "anchor_drift", "apply_unverified"))
        self.assertEqual(d["eol"], "CRLF")
        self.assertEqual(hashlib.sha256(path.read_bytes()).hexdigest(), before, "诊断不得改动真实工作树")

    def test_status_and_seal_never_promote_human_layer(self) -> None:
        st = p11.status()
        self.assertEqual(st["contract"], p11.CONTRACT)
        self.assertTrue(all(v == "【真人】待验" for v in st["hypotheses"].values()))
        self.assertIn("未完成", st["m3_status"])
        owners = {b["owner"] for b in st["blocking_actions"]}
        self.assertTrue(owners.issubset({"ICE 侧", "用户", "用户/ICE 侧"}))
        self.assertEqual(len(st["dsh"]["profiles"]), 3)
        with tempfile.TemporaryDirectory(prefix="p11-seal-") as td:
            s = p11.seal(out_dir=Path(td))
            self.assertFalse(s["human_layer"]["data_present"])
            self.assertIn("不得宣布 M3 完成", s["human_layer"]["decision"])
            self.assertTrue((Path(td) / "p11-result.json").is_file())
            self.assertTrue((Path(td) / "p11-result.md").is_file())
            self.assertEqual(len(s["apparatus_verified"]), 12)

    def test_real_package_verify(self) -> None:
        ice_root = p11.ROOT.parent / "ICE"
        path = p7.ice_console_path(ice_root)
        if not path.is_file() or p11.diagnose_console(ice_root)["stage"] != "applicable":
            self.skipTest("真实 ICE 工作树当前不适用")
        out = Path(tempfile.mkdtemp(prefix="p11-real-"))
        before = path.read_bytes()
        p11.emit_package(ice_root, out)
        v = p11.verify_package(out, ice_root)
        self.assertTrue(v["pass"], str(v["checks"]))
        self.assertEqual(path.read_bytes(), before, "真实交付验真不得改动工作树")


if __name__ == "__main__":
    unittest.main(verbosity=2)
