#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""method-map@1 收口进 MCP / skill 的契约回归：单一真相源、零入参四节、只读、不依赖 8770。"""

import asyncio
import hashlib
import json
import sys
import tempfile
import unittest
from pathlib import Path

_HERE = Path(__file__).resolve().parent
_ROOT = _HERE.parent
sys.path.insert(0, str(_HERE))
sys.path.insert(0, str(_ROOT))
sys.path.insert(0, str(_ROOT / "prototype" / "backend"))

from progress_core.method_map import project as core_project  # noqa: E402
import method_map as backend_method_map  # noqa: E402
from conversation_adapter import build_auto_report  # noqa: E402
import thinking_map_mcp_server as srv  # noqa: E402


def _row(ty, ts=1000, **kw):
    return {"type": ty, "timestamp": ts, **kw}


def _sample_jsonl() -> str:
    rows = [
        _row("message", 1000, role="user", content=[
            {"type": "input_text", "text": "<user_query>这个界面用不起来，分析原因</user_query>"}
        ]),
        _row("function_call", 1100, callId="c1", name="Bash", arguments='{"command":"pytest"}'),
        _row("function_call_result", 1150, callId="c1", status="completed", output="ok"),
        _row("function_call", 1200, callId="q1", name="AskUserQuestion",
             arguments=json.dumps({"questions": [{"question": "载体选哪个？",
                 "options": [{"label": "轻量插件"}, {"label": "独立3D"}]}]}, ensure_ascii=False)),
        _row("function_call_result", 1250, callId="q1", status="completed",
             output={"type": "text", "text": " · 载体选哪个？ → 轻量插件"}),
        _row("message", 2000, role="user", content=[
            {"type": "input_text", "text": "<user_query>这个配色风格做成自动适应调用它的智能体框架</user_query>"}
        ]),
        _row("function_call", 2100, callId="c2", name="Edit", arguments='{"file_path":"x.html"}'),
        _row("function_call_result", 2150, callId="c2", status="completed", output="ok"),
    ]
    return "\n".join(json.dumps(r, ensure_ascii=False) for r in rows) + "\n"


class TestMethodMapContract(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.projects = Path(self.tmp.name)
        slug = self.projects / "d-code-ai-agent-3d-cockpit-research"
        slug.mkdir(parents=True)
        self.session = slug / "s1.jsonl"
        self.session.write_text(_sample_jsonl(), encoding="utf-8")

    def tearDown(self):
        self.tmp.cleanup()

    def test_single_truth_core_and_backend_identical(self):
        a = core_project(self.session, tail_intents=6)
        b = backend_method_map.project(self.session, tail_intents=6)
        self.assertEqual(a, b)
        self.assertEqual(a["schema"], "agent-3d-cockpit/method-map@1")
        self.assertEqual(a["stats"]["intentRounds"], 2)
        self.assertEqual(a["stats"]["decisions"], 1)
        self.assertEqual(a["stats"]["roadsNotTaken"], 1)

    def test_auto_report_has_four_sections_and_method_map(self):
        r = build_auto_report("auto", projects_dir=str(self.projects))
        md = r["markdown"]
        for heading in ("## 一、决策骨架与未选之路", "## 二、阶段 × 思维工具谱系",
                        "## 三、你可能没留意的环节", "## 四、意图主线",
                        "## 诚实边界（不可回退）"):
            self.assertIn(heading, md)
        self.assertIn("归因", md)
        self.assertIn("阶段 #1 收敛", md)
        self.assertIn("工具谱系（跨阶段复用）", md)
        self.assertIn("未选之路：独立3D", md)
        self.assertIn("不判断你是否真的没留意", md)
        mm = r["structured"]["method_map"]
        self.assertEqual(mm["schema"], "agent-3d-cockpit/method-map@1")
        self.assertEqual(mm["stats"]["stages"], 2)
        self.assertNotIn("UNKNOWN_SOURCE", md)
        self.assertIn("不冒充 llm 执行链", md)

    def test_auto_report_readonly(self):
        before = self.session.stat().st_mtime_ns
        build_auto_report("s1", projects_dir=str(self.projects))
        self.assertEqual(self.session.stat().st_mtime_ns, before)

    def test_mcp_tool_registry_and_runs_json(self):
        names = {t.name for t in asyncio.run(srv.server.list_tools())}
        self.assertEqual(names, {"thinking_map_build", "digest_horizon", "progress_audit",
                                 "ledger_persist", "session_report", "method_map",
                                 "session_report_auto"})
        runs = [{"seq": 1, "kind": "intent", "context": "分析原因，为什么用不起来"},
                {"seq": 2, "kind": "tool", "context": "pytest"},
                {"seq": 3, "kind": "intent", "context": "把思维工具谱系做成 MCP skill"}]
        out = asyncio.run(srv.method_map(runs_json=json.dumps(runs, ensure_ascii=False)))
        self.assertIn("agent-3d-cockpit/method-map@1", out)
        self.assertIn("## 阶段 × 思维工具谱系", out)
        self.assertIn("## 你可能没留意的环节", out)
        self.assertIn("归因", out)
        self.assertIn("不调用 LLM", out)
        self.assertIn("【真人】待验", out)
        # Pi runs 没有结构化 AskUserQuestion，不得编造决策
        self.assertNotIn("决策骨架", out)

    def test_mcp_method_map_invalid_input_is_honest(self):
        out = asyncio.run(srv.method_map(runs_json="{not json"))
        self.assertIn("method_map 输入错误", out)
        out2 = asyncio.run(srv.method_map(session_id="../secret"))
        self.assertIn("method_map 读取失败", out2)

    def test_skill_synced_with_repo(self):
        user_skill = Path("C:/Users/smith/.workbuddy/skills/substantive-progress-audit/SKILL.md")
        if not user_skill.is_file():
            self.skipTest("用户级 skill 不存在")
        h = lambda p: hashlib.md5(p.read_bytes()).hexdigest()
        self.assertEqual(h(user_skill), h(_ROOT / "workbuddy-mcp" / "SKILL.md"))
        txt = user_skill.read_text(encoding="utf-8")
        self.assertIn("method_map", txt)
        self.assertIn("阶段 × 思维工具谱系", txt)
        self.assertIn("不依赖 8770", txt)


if __name__ == "__main__":
    unittest.main()
