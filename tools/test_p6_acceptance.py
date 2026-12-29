#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""P6 验收闸门回归：分层判定、只读事实、证据边界不可放松。"""
from __future__ import annotations

import contextlib
import io
import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import p6_acceptance as p6  # noqa: E402


def write_json(path: Path, obj: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(obj, ensure_ascii=False, indent=2), encoding="utf-8")


class TestP6Acceptance(unittest.TestCase):
    def test_selfcheck(self):
        self.assertEqual(p6.selfcheck(), 0)

    def test_contract_layer_schema_const(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            self.assertTrue(any(i["status"] == "missing" for i in p6.check_contract_layer(root)))
            write_json(root / "contracts" / "progress-report@1.schema.json",
                       {"properties": {"schema": {"const": p6.REPORT_SCHEMA}}})
            (root / "progress_core").mkdir()
            (root / "progress_core" / "__init__.py").write_text(p6.CORE_CONTRACT, encoding="utf-8")
            (root / "dsh-plugin" / "lib").mkdir(parents=True)
            (root / "dsh-plugin" / "lib" / "report-contract.js").write_text(p6.REPORT_SCHEMA, encoding="utf-8")
            items = {i["id"]: i for i in p6.check_contract_layer(root)}
            self.assertEqual(items["report_schema"]["status"], "ok")
            self.assertEqual(items["core_contract"]["status"], "ok")
            self.assertEqual(items["node_mirror"]["status"], "ok")

    def test_host_layer_registration_and_dsh(self):
        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            home, root, ice = tmp / "home", tmp / "root", tmp / "ICE"
            for d in (home, root, ice):
                d.mkdir()
            write_json(home / ".workbuddy" / "mcp.json",
                       {"mcpServers": {"thinking-map": {}, "ice": {}}})
            write_json(root / ".mcp.json", {"mcpServers": {"thinking-map": {}, "ice": {}}})
            (home / ".codex").mkdir()
            (home / ".codex" / "config.toml").write_text(
                '[mcp_servers."thinking-map"]\n[mcp_servers.ice]\n', encoding="utf-8")
            write_json(ice / "config" / "ice.json",
                       {"cockpit": {"backend": "http://127.0.0.1:8770", "console_port": 8790}})
            items = {i["id"]: i for i in p6.check_host_layer(home, root, ice)}
            self.assertEqual(items["workbuddy_mcp"]["status"], "ok")
            self.assertEqual(items["claude_code_mcp"]["status"], "ok")
            self.assertEqual(items["codex_mcp"]["status"], "ok")
            self.assertEqual(items["ice_config"]["status"], "ok")
            self.assertEqual(items["dsh_plugin"]["status"], "warn")  # 桌面 profile 未装 → 诚实提示

            # DSH 装好后即 ok
            write_json(home / ".dsh" / "profiles" / "desktop" / "package.json",
                       {"dependencies": {"@xidong-ai/dsh-thinking-map": "link:./dsh-plugin"}})
            items2 = {i["id"]: i for i in p6.check_host_layer(home, root, ice)}
            self.assertEqual(items2["dsh_plugin"]["status"], "ok")

    def test_host_layer_missing_registration(self):
        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            home, root, ice = tmp / "home", tmp / "root", tmp / "ICE"
            for d in (home, root, ice):
                d.mkdir()
            items = {i["id"]: i for i in p6.check_host_layer(home, root, ice)}
            self.assertEqual(items["workbuddy_mcp"]["status"], "missing")
            self.assertEqual(items["claude_code_mcp"]["status"], "missing")
            self.assertEqual(items["codex_mcp"]["status"], "missing")

    def _good_report(self) -> str:
        return json.dumps({"ok": True, "schema": p6.REPORT_SCHEMA,
                           "report": {"schema": p6.REPORT_SCHEMA, "summary": {"decisions": 4, "dropped": 3}}})

    def test_service_layer_ok_and_missing(self):
        with tempfile.TemporaryDirectory() as td:
            root, ice = Path(td) / "root", Path(td) / "ICE"
            (root / "prototype").mkdir(parents=True)
            (root / "prototype" / "index.html").write_text("applyProgressReport ice:progress-report", encoding="utf-8")
            (ice / "ice").mkdir(parents=True)
            (ice / "ice" / "cockpit_bridge.py").write_text("def progress_report_postmessage(report): pass", encoding="utf-8")
            (ice / "ice" / "cockpit_console.py").write_text("ice:progress-report", encoding="utf-8")

            def probe(url: str):
                if url.endswith("/api/health"):
                    return p6.ProbeResult(status=200, body="ok", error=None)
                if "/api/progress-report/" in url:
                    return p6.ProbeResult(status=200, body=self._good_report(), error=None)
                return p6.ProbeResult(status=200, body="console", error=None)

            items = {i["id"]: i for i in p6.check_service_layer(root, ice, probe)}
            for ident in ("backend_health", "unified_report", "three_d_consumer",
                          "ice_bridge", "ice_console_protocol", "ice_console_service"):
                self.assertEqual(items[ident]["status"], "ok", ident)
            self.assertIn("decisions=4", items["unified_report"]["evidence"])

            def bad_probe(url: str):
                return p6.ProbeResult(status=503 if "/api/health" in url else 200,
                                      body="{}" if "/api/health" in url else self._good_report(), error=None)

            items2 = {i["id"]: i for i in p6.check_service_layer(root, ice, bad_probe)}
            self.assertEqual(items2["backend_health"]["status"], "missing")
            (ice / "ice" / "cockpit_console.py").write_text("ice:live-runs", encoding="utf-8")
            items3 = {i["id"]: i for i in p6.check_service_layer(root, ice, bad_probe)}
            self.assertEqual(items3["ice_console_protocol"]["status"], "warn")
            self.assertIn("cockpit_report.py", items3["ice_console_protocol"]["fix"])

    def test_human_layer_never_promotes_hypotheses(self):
        self.assertEqual(p6.check_human_layer(None)[0]["status"], "pending_human")
        with tempfile.TemporaryDirectory() as td:
            d = Path(td)
            self.assertEqual(p6.check_human_layer(d)[0]["status"], "pending_human")
            (d / "m-records-all.csv").write_text("pid,s1\n", encoding="utf-8")
            (d / "rq5-records.csv").write_text("pid,r1\n", encoding="utf-8")
            (d / "p4-m2-bundle-1.json").write_text("{}", encoding="utf-8")
            item = p6.check_human_layer(d)[0]
            self.assertEqual(item["status"], "ok")
            self.assertIn("M2=1", item["evidence"])
            self.assertIn("RQ5=1", item["evidence"])
            report = p6.evaluate([p6._item("L0_CONTRACT", "a", "a", "ok", "e")] + p6.check_human_layer(d))
            self.assertTrue(report["human_data_present"])
            self.assertTrue(all(v == "【真人】待验" for v in report["hypotheses"].values()))
            self.assertIn("未完成", report["m3_status"])

    def test_strict_exit_and_render(self):
        empty_probe = lambda url: p6.ProbeResult(status=503, body="{}", error="down")  # noqa: E731
        args = lambda extra=[]: ["--root", str(self._tmp), "--home", str(self._tmp),  # noqa: E731
                                 "--ice-root", str(self._tmp / "ICE"), "--strict"] + extra
        with tempfile.TemporaryDirectory() as td, contextlib.redirect_stdout(io.StringIO()):
            self._tmp = Path(td)
            self.assertEqual(p6.main(args(), empty_probe), 1)
            md = (self._tmp / "p6-result.md")
            self.assertFalse(md.exists())
            self.assertEqual(p6.main(args(["--out-dir", str(self._tmp)]), empty_probe), 1)
            self.assertTrue(md.is_file())
            self.assertIn("【真人】待验", md.read_text(encoding="utf-8"))
            soft = ["--root", str(self._tmp), "--home", str(self._tmp), "--ice-root", str(self._tmp / "ICE")]
            self.assertEqual(p6.main(soft, empty_probe), 0)  # 不带 --strict 不阻断


if __name__ == "__main__":
    unittest.main(verbosity=2)
