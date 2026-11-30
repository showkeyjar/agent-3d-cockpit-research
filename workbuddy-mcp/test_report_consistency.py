#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""test_report_consistency.py — Node(full-report.js) ↔ Python(full_report.py) 聚合报告逐字段一致。

与 test_consistency.py 同一纪律：core 一致不等于编排一致，聚合层也要锁死防漂移。
"""
from __future__ import annotations

import json
import subprocess
import unittest
from pathlib import Path

from full_report import build_full_report

HERE = Path(__file__).resolve().parent
FIXTURE = HERE / "fixtures" / "runs-for-report.json"
EMIT = HERE / "node_emit_report.mjs"
QUESTION = "分析 12 个风电场的超短期预测"


class ReportConsistencyTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.payload = json.loads(FIXTURE.read_text(encoding="utf-8"))
        cls.py = build_full_report(cls.payload, question=QUESTION)
        raw = subprocess.run(
            ["node", str(EMIT), str(FIXTURE), QUESTION],
            capture_output=True, text=True, encoding="utf-8", check=True, cwd=str(HERE),
        ).stdout
        cls.node = json.loads(raw)

    def test_01_structured_parity(self):
        self.assertEqual(self.py["structured"], self.node["structured"],
                         "Node 与 Python 聚合报告 structured 必须逐字段相等（防漂移）")

    def test_02_horizon_parity(self):
        self.assertEqual(self.py["structured"]["horizon"], self.node["structured"]["horizon"])

    def test_03_audit_parity(self):
        self.assertEqual(self.py["structured"]["audit"], self.node["structured"]["audit"])

    def test_04_markdown_body_parity(self):
        # 两侧日期不同，剥掉首行标题后正文应完全一致
        py_body = "\n".join(self.py["markdown"].split("\n")[1:])
        self.assertEqual(py_body, self.node["markdown"],
                         "报告正文（除日期行）两侧应逐字一致")

    def test_05_expected_fixture_values(self):
        s = self.py["structured"]
        self.assertEqual(s["runs"], 10)
        self.assertEqual(s["audit"]["verdict"], "fail")
        # 真实轮 = [1,2,4,6,7,8]：seq3 decorative / seq5 synthesized / seq9 clarify / seq10 local 均非真实
        self.assertEqual(s["horizon"]["kept_seqs"], [1, 2, 4, 6, 7, 8])
        self.assertEqual(s["audit"]["summary"]["real_turns"], 6)
        self.assertEqual(s["mindmap_counts"]["turns"], 10)


if __name__ == "__main__":
    unittest.main(verbosity=2)
