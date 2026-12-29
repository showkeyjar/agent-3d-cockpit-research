#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""session_report_auto 只读适配器回归：零编造、无判据域误报、白名单安全。"""

import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from conversation_adapter import build_auto_report  # noqa: E402


def _row(ty, **kw):
    return {"type": ty, "timestamp": 1000, **kw}


def _sample_jsonl() -> str:
    rows = [
        _row("message", role="user", content=[
            {"type": "input_text", "text": "<user_query>要不要保留 3D？</user_query>"}
        ]),
        _row("function_call", callId="c1", name="Bash", arguments='{"command":"pytest"}'),
        _row("function_call_result", callId="c1", status="completed", output="ok 3 passed"),
        _row("function_call", callId="c2", name="Read", arguments='{"file_path":"x.md"}'),
        _row("function_call_result", callId="c2", status="completed", output="# doc"),
        _row("function_call", callId="q1", name="AskUserQuestion",
             arguments=json.dumps({"questions": [{"question": "载体选哪个？", "header": "载体",
                 "options": [{"label": "轻量插件"}, {"label": "独立3D"}]}]}, ensure_ascii=False)),
        _row("function_call_result", callId="q1", status="completed",
             output={"type": "text", "text": " · 载体选哪个？ → 轻量插件"}),
        _row("message", role="assistant", content=[{"type": "text", "text": "采用轻量插件。"}]),
    ]
    return "\n".join(json.dumps(r, ensure_ascii=False) for r in rows) + "\n"


class TestSessionReportAuto(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.projects = Path(self.tmp.name)
        slug = self.projects / "d-code-ai-agent-3d-cockpit-research"
        slug.mkdir(parents=True)
        self.session = slug / "s1.jsonl"
        self.session.write_text(_sample_jsonl(), encoding="utf-8")

    def tearDown(self):
        self.tmp.cleanup()

    def test_auto_report_has_decisions_and_unselected_paths(self):
        r = build_auto_report("auto", projects_dir=str(self.projects))
        self.assertTrue(r["ok"])
        md = r["markdown"]
        self.assertIn("载体选哪个？", md)
        self.assertIn("已选：轻量插件", md)
        self.assertIn("未选之路：独立3D", md)
        self.assertEqual(r["structured"]["stats"]["roadsNotTaken"], 1)
        self.assertEqual(r["structured"]["counts"]["tool_ok"], 3)

    def test_no_llm_criteria_false_positives(self):
        """会话流 source=user/tool/assistant 不得被 llm 四态判据误报为假进度。"""
        r = build_auto_report("s1", projects_dir=str(self.projects))
        md = r["markdown"]
        self.assertNotIn("UNKNOWN_SOURCE", md)
        self.assertNotIn("P2_MISSING_OUTPUT", md)
        self.assertIn("不冒充 llm 执行链", md)

    def test_readonly_and_whitelist(self):
        before = self.session.stat().st_mtime_ns
        r = build_auto_report("s1", projects_dir=str(self.projects))
        self.assertTrue(r["ok"])
        self.assertEqual(self.session.stat().st_mtime_ns, before)
        with self.assertRaises(ValueError):
            build_auto_report("../secret", projects_dir=str(self.projects))


if __name__ == "__main__":
    unittest.main()
