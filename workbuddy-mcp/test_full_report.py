#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""test_full_report.py — 聚合报告与四小工具同源 + 章节齐全 + 诚实边界。"""
from __future__ import annotations

import json
import unittest
from pathlib import Path

from full_report import build_full_report, format_audit, format_horizon, runs_from
from ledger_store import project_runs_to_trace, project_runs_to_turns
from thinking_map_core import audit_progress, build_mindmap, digest_horizon

HERE = Path(__file__).resolve().parent
REAL = HERE.parent / ".workbuddy" / "scratch" / "real-ledger-9.json"

RUNS = [
    {"run_id": "r1", "seq": 1, "status": "done", "context": "起草一份说明",
     "exec": {"source": "llm", "ok": True, "tokens": 42, "chain": ["output"], "completion": "achieved"},
     "output": "真实产出", "tasks": []},
    {"run_id": "r2", "seq": 2, "status": "done", "context": "起草一份说明",
     "exec": {"source": "llm", "ok": True, "tokens": 0, "chain": [], "completion": "achieved"},
     "output": "无ack无token", "tasks": []},
    {"run_id": "r3", "seq": 3, "status": "done", "context": "分析数据",
     "exec": {"source": "llm", "ok": True, "tokens": 30, "chain": ["output"], "completion": "partial"},
     "output": "部分结果", "tasks": []},
]


class FullReportTest(unittest.TestCase):
    def test_01_runs_from_both_shapes(self):
        self.assertEqual(len(runs_from(RUNS)), 3)
        self.assertEqual(len(runs_from({"runs": RUNS, "summary": {"total": 3}})), 3)
        with self.assertRaises(ValueError):
            runs_from({"no_runs": 1})

    def test_02_report_sections_present(self):
        r = build_full_report(RUNS, question="起草说明")
        self.assertTrue(r["ok"])
        md = r["markdown"]
        for marker in ["# 会话全景报告", "## 一、进展真实性审计", "## 二、模型视野边界",
                       "## 三、思考地图", "```mermaid", "## 诚实边界", "【真人】待验"]:
            self.assertIn(marker, md, f"报告缺少章节：{marker}")

    def test_03_audit_matches_atomic_tool(self):
        r = build_full_report(RUNS)
        atomic = audit_progress(project_runs_to_trace(RUNS))
        self.assertEqual(r["structured"]["audit"], atomic)
        self.assertEqual(format_audit(atomic), format_audit(r["structured"]["audit"]))

    def test_04_horizon_matches_atomic_tool(self):
        r = build_full_report(RUNS)
        atomic = digest_horizon(project_runs_to_turns(RUNS))
        self.assertEqual(r["structured"]["horizon"], atomic)
        self.assertEqual(format_horizon(atomic), format_horizon(r["structured"]["horizon"]))

    def test_05_mindmap_counts_match_atomic_tool(self):
        r = build_full_report(RUNS, question="起草说明")
        turns = project_runs_to_turns(RUNS)
        mm = build_mindmap({"question": "起草说明", "turns": turns, "events": [], "candidates": []})
        self.assertEqual(r["structured"]["mindmap_counts"], mm["counts"])

    def test_06_no_candidates_not_fabricated(self):
        r = build_full_report(RUNS)
        self.assertIn("没有候选树", r["markdown"])
        self.assertEqual(r["structured"]["mindmap_counts"]["candidates"], 0)

    def test_07_fake_progress_still_detected(self):
        # 第2轮无 ack 无 token 却 done → FAKE_PROGRESS 仍在聚合报告里出现
        r = build_full_report(RUNS)
        self.assertIn("FAKE_PROGRESS", r["markdown"])

    def test_08_real_ledger_full_report(self):
        if not REAL.exists():
            self.skipTest("真实账本临时文件不在（CI 可跳过）")
        payload = json.loads(REAL.read_text(encoding="utf-8"))
        r = build_full_report(payload)
        s = r["structured"]
        self.assertEqual(s["runs"], 9)
        self.assertEqual(s["horizon"]["kept_seqs"], [4, 5, 6, 7, 8, 9])
        self.assertEqual(len(s["horizon"]["dropped"]), 3)

    def test_09_honest_boundary(self):
        r = build_full_report(RUNS)
        md = r["markdown"]
        self.assertIn("不证明", md)          # 只证信息在、算法对
        self.assertIn("真人】待验", md)       # P4 不转正
        self.assertIn("不编造候选", md)       # 候选缺失不脑补


if __name__ == "__main__":
    unittest.main(verbosity=2)
