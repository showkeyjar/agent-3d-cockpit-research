#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
账本落盘测试：投影正确性、覆盖保护、原始账本不被篡改、投影可直接喂视野/审计工具。

运行：D:/tools/Python312/python.exe workbuddy-mcp/test_ledger_persist.py
"""

from __future__ import annotations

import json
import shutil
import tempfile
import unittest
from pathlib import Path

from thinking_map_core import audit_progress, digest_horizon, parse_json
from ledger_store import LedgerError, persist_ledger, project_runs_to_trace, project_runs_to_turns


def real_run(seq: int, *, status="done", source="llm", output="真实输出",
             decorative=False, synthesized=False, tokens=42) -> dict:
    """按 prototype/index.html:6277 的真实 run 结构构造。"""
    return {
        "run_id": f"r{seq}", "seq": seq, "ts": "2026-11-30T10:00:00.000Z",
        "status": status, "context": "测试任务", "label": "查资料",
        "forecast": {"kind": "llm", "source": "llm"},
        "exec": {
            "source": source, "ok": status == "done", "elapsed_ms": 1000,
            "tokens": tokens, "chain": ["output"], "completion": "achieved",
            "decorative": decorative, "synthesized": synthesized,
        },
        "output": output,
        "tasks": [], "note": "", "digest_kept_seqs": [],
    }


RUNS = [
    real_run(1, output="第一轮"),
    real_run(2, output="第二轮"),
    real_run(3, output="第三轮"),
    real_run(4, status="clarify", output="", source="llm"),
    real_run(5, output="第五轮", decorative=True),
    real_run(6, output="第六轮", synthesized=True),
    real_run(7, output="第七轮"),
    real_run(8, output="第八轮"),
    real_run(9, output="第九轮"),
]


class LedgerPersistTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="wb-ledger-test-")
        self.addCleanup(lambda: shutil.rmtree(self.tmp, ignore_errors=True))

    def test_01_projection_maps_real_run_fields(self):
        turns = project_runs_to_turns(RUNS)
        self.assertEqual(len(turns), 9)
        self.assertEqual(turns[0], {"seq": 1, "status": "done", "source": "llm",
                                    "has_output": True, "decorative": False, "synthesized": False})
        self.assertFalse(turns[3]["has_output"], "clarify 无 output 应为 False")
        self.assertTrue(turns[4]["decorative"])
        self.assertTrue(turns[5]["synthesized"])

    def test_02_projection_feeds_digest_horizon(self):
        turns = project_runs_to_turns(RUNS)
        h = digest_horizon(turns)
        # 真实轮只有 1,2,3,7,8,9（4=clarify、5=decorative、6=synthesized），共 6 轮，全在 tail=6 内
        self.assertEqual(h["kept_seqs"], [1, 2, 3, 7, 8, 9])
        self.assertEqual(h["dropped"], [])
        self.assertEqual(h["non_real_seqs"], [4, 5, 6])

    def test_03_projection_feeds_progress_audit(self):
        trace = project_runs_to_trace(RUNS)
        r = audit_progress(trace)
        codes = {f["code"] for f in r["findings"]}
        self.assertIn("DEMO_RUN", codes)
        self.assertIn("SYNTHESIZED_NOT_FIRSTHAND", codes)

    def test_04_persist_writes_raw_and_projections(self):
        payload = {"schema": "agent-3d-cockpit/runs@1", "summary": {"total": 9}, "runs": RUNS}
        result = persist_ledger(payload, filename="session-a", directory=self.tmp)
        self.assertTrue(result["ok"])
        path = Path(result["path"])
        self.assertTrue(path.exists())
        doc = json.loads(path.read_text(encoding="utf-8"))
        self.assertEqual(doc["runs"], RUNS, "原始账本必须逐字保留，不被投影改写")
        self.assertEqual(len(doc["projections"]["turns_for_digest_horizon"]), 9)
        self.assertEqual(doc["projections"]["horizon_preview"]["kept_seqs"], [1, 2, 3, 7, 8, 9])
        self.assertIn("不伪造", doc["note"])

    def test_05_bare_array_and_overwrite_guard(self):
        r1 = persist_ledger(RUNS, filename="bare", directory=self.tmp)
        self.assertTrue(Path(r1["path"]).exists())
        with self.assertRaises(LedgerError):
            persist_ledger(RUNS, filename="bare", directory=self.tmp)
        r2 = persist_ledger(RUNS, filename="bare", directory=self.tmp, allow_overwrite=True)
        self.assertTrue(r2["overwritten"])

    def test_06_malformed_input_rejected(self):
        with self.assertRaises(LedgerError):
            persist_ledger({"runs": "not-array"}, directory=self.tmp)
        with self.assertRaises(LedgerError):
            project_runs_to_turns([None])


if __name__ == "__main__":
    unittest.main(verbosity=2)
