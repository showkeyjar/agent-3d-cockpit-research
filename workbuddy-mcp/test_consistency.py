#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
一致性 + 冒烟测试：
  ① Node core.js 与 Python thinking_map_core.py 对同一 fixture 输出必须逐字段相等；
  ② MCP server 可被导入、三个工具已注册、无同名遮蔽导致的递归。

运行：D:/tools/Python312/python.exe workbuddy-mcp/test_consistency.py
"""

from __future__ import annotations

import asyncio
import json
import shutil
import subprocess
import sys
import unittest
from pathlib import Path

from thinking_map_core import audit_progress, build_mindmap, digest_horizon

ROOT = Path(__file__).resolve().parent
FIXTURE = ROOT / "fixtures" / "thinking.json"
NODE_EMIT = ROOT / "node_emit.mjs"


def _python_output(fixture: dict) -> dict:
    m = build_mindmap({
        "question": fixture["question"],
        "source": fixture["source"],
        "candidates": fixture["candidates"],
        "groups": fixture["groups"],
        "turns": fixture["turns"],
        "events": fixture["events"],
    })
    return {
        "mindmap": {
            "ok": m["ok"],
            "markdown": "\n".join(m["markdown"].split("\n")[1:]),
            "mermaid": m["mermaid"],
            "counts": m["counts"],
        },
        "horizon": digest_horizon(fixture["turns"]),
        "audit": audit_progress(fixture["trace"]),
    }


class ConsistencyTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.fixture = json.loads(FIXTURE.read_text(encoding="utf-8"))
        node = shutil.which("node")
        if not node:
            raise unittest.SkipTest("node 不在 PATH，跳过跨语言一致性比对")
        proc = subprocess.run(
            [node, str(NODE_EMIT), str(FIXTURE)],
            capture_output=True, text=True, encoding="utf-8",
        )
        if proc.returncode != 0:
            raise AssertionError(f"node_emit 失败：{proc.stderr}")
        cls.node_out = json.loads(proc.stdout)

    def test_01_node_python_mindmap_identical(self):
        py = _python_output(self.fixture)["mindmap"]
        self.assertEqual(py, self.node_out["mindmap"])

    def test_02_node_python_horizon_identical(self):
        py = _python_output(self.fixture)["horizon"]
        self.assertEqual(py, self.node_out["horizon"])

    def test_03_node_python_audit_identical(self):
        py = _python_output(self.fixture)["audit"]
        self.assertEqual(py, self.node_out["audit"])

    def test_04_fixture_exercises_key_branches(self):
        h = self.node_out["horizon"]
        self.assertEqual(h["kept_seqs"], [3, 4, 5, 6, 7, 8])
        self.assertEqual(h["dropped"], [{"seq": 1, "from_seq": 7}, {"seq": 2, "from_seq": 8}])
        self.assertEqual(h["non_real_seqs"], [9, 10])
        codes = {f["code"] for f in self.node_out["audit"]["findings"]}
        self.assertTrue({
            "FAKE_PROGRESS", "P2_MISSING_OUTPUT", "DEMO_RUN",
            "SYNTHESIZED_NOT_FIRSTHAND", "P2_NO_INPUT_DATA",
            "INTERRUPTED_CLAIMED_DONE", "CLARIFY_WITH_OUTPUT",
            "UNKNOWN_SOURCE", "P3_NO_TRACE_ID",
        }.issubset(codes))

    def test_05_mcp_server_registers_three_tools_without_recursion(self):
        import thinking_map_mcp_server as srv

        names = {t.name for t in asyncio.run(srv.server.list_tools())}
        self.assertTrue({"session_report", "thinking_map_build", "digest_horizon",
                         "progress_audit", "ledger_persist"}.issubset(names),
                        f"已注册工具：{sorted(names)}")

        # 同名遮蔽检查：模块级 digest_horizon 必须是工具函数，但内部调用 core 别名，
        # 因此不会递归；直接 await 一次真实工具确认能返回。
        result = asyncio.run(srv.digest_horizon(json.dumps(self.fixture["turns"], ensure_ascii=False)))
        self.assertIn("视野内 seq：3, 4, 5, 6, 7, 8", result)
        self.assertIn("第1轮（第7轮起）", result)


if __name__ == "__main__":
    unittest.main(verbosity=2)
