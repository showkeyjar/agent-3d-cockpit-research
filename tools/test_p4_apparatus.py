#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""test_p4_apparatus.py — P4 真人装置层绑定器回归（纯 stdlib + 真实宿主快照）。

锁死：
  1. Python ↔ 浏览器 JS 的 canonical_json / fnv1a32 / extract_report_digest 逐字一致；
  2. 只接受合法 progress-report@1，拒绝缺字段/口径不一致/伪造契约；
  3. 主观量表与客观摘要严格分包，客观侧绝不回填任何 s/f/r 分数；
  4. M2 手动组 arm_override、RQ5 ≥7 轮门槛均只标旗不造假；
  5. CLI snapshot / bind / selfcheck 走真实 WorkBuddy 会话只读数据。
"""
from __future__ import annotations

import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
import p4_apparatus as pa  # noqa: E402


def synthetic_report(**overrides) -> dict:
    """测试专用最小合法 progress-report@1 载荷（非真人数据，不导出到仓库）。"""
    rep = {
        "schema": "progress-report@1",
        "profile": "conversation-stream",
        "provenance": {
            "host": "workbuddy", "source": "fixture.jsonl",
            "contract": "progress-core@1", "core_version": "1.0.0", "read_only": True,
        },
        "audit": {"verdict": "not_applicable", "summary": {"fail": 0, "warn": 0}},
        "horizon": {"tail": 6, "kept_seqs": [1, 2, 3, 4, 5, 6], "dropped": [{"seq": 1, "from_seq": 7}]},
        "decisions": [{"seq": 1, "question": "选项?", "rejected": ["乙"]}],
        "unselected_paths": [{"decision_seq": 1, "label": "乙", "description": ""}],
        "evidence": [],
        "runs": [{"seq": 1, "kind": "intent"}],
        "summary": {
            "decisions": 1, "unselected_paths": 1, "kept": 6, "dropped": 1,
            "verdict": "not_applicable", "fail": 0, "warn": 0, "runs": 1,
        },
        "note": "fixture",
    }
    rep.update(overrides)
    return rep


def fake_m2_record(**overrides) -> dict:
    rec = {
        "pid": "PTEST1", "arm": "B", "arm_override": False, "task_type": "draft",
        "s1": 5, "s2": 6, "s3": 4, "s4": 7, "s5": 5, "s6": 6, "s7": 5,
        "f1": 6, "f2": 5, "f3": 4, "fp_noticed": 1,
        "found_product": 1, "named_step": 1, "recited_evidence": 1, "took_result": 1,
        "think_aloud": "", "interview_note": "", "notes": "",
        "prototype_ver": "v0.9.43", "ts": "2026-12-29T00:00:00.000Z",
    }
    rec.update(overrides)
    return rec


def fake_rq5_record(**overrides) -> dict:
    rec = {
        "pid": "RQTEST1", "prototype_ver": "rq5-v1", "proto_url": "http://127.0.0.1:8770/",
        "r1": 6, "r2": 5, "r3": 6, "r4": 5, "r5": 6,
        "rq_anchor_recalled": 1, "rq_thread_used": 0, "rounds_done": 9,
        "rq_think_aloud": "", "rq_interview": "", "rq_notes": "",
        "ts": "2026-12-29T00:00:00.000Z",
    }
    rec.update(overrides)
    return rec


class P4ApparatusTest(unittest.TestCase):
    def test_js_parity_canonical_and_fnv(self):
        samples = [
            {}, {"b": 1, "a": "中文\u2603", "c": [True, None, 3.5]},
            {"nested": {"z": "青鸾计划", "a": {"k": "v"}}, "list": [1, 2]},
        ]
        script = "const b=require(process.argv[1]); const o=JSON.parse(process.argv[2]); " \
                 "const s=b.asciiJson(o); console.log(JSON.stringify({s, fp:b.fnv1a32(s)}));"
        for obj in samples:
            out = subprocess.check_output(
                ["node", "-e", script, str(ROOT / "tools" / "p4-report-bind.js"), json.dumps(obj)],
                text=True,
            )
            js = json.loads(out)
            py_s = pa.canonical_json(obj)
            self.assertEqual(py_s, js["s"])
            self.assertEqual(pa.fnv1a32(py_s), js["fp"])

    def test_real_workbuddy_selfcheck(self):
        r = pa.selfcheck()
        self.assertTrue(r["ok"])
        self.assertEqual(r["evidence_layer"], "apparatus-only")
        self.assertEqual(r["digest"]["report_contract"], "progress-report@1")
        self.assertEqual(len(r["digest"]["report_fp"]), 8)
        self.assertNotIn("s1", r["digest"])

    def test_validate_report_rejects_bad_contracts(self):
        bad = synthetic_report(schema="progress-report@0")
        with self.assertRaises(pa.ApparatusError):
            pa.extract_report_digest(bad)
        bad2 = synthetic_report()
        bad2["provenance"]["read_only"] = False
        with self.assertRaises(pa.ApparatusError):
            pa.extract_report_digest(bad2)
        bad3 = synthetic_report()
        bad3["summary"]["kept"] = 99
        with self.assertRaises(pa.ApparatusError):
            pa.extract_report_digest(bad3)
        with self.assertRaises(pa.ApparatusError):
            pa.validate_report({"schema": "runs@1"})

    def test_unwrap_wrapper(self):
        rep = synthetic_report()
        self.assertEqual(pa.extract_report_digest({"progress_report": rep}),
                         pa.extract_report_digest({"report": rep}))
        self.assertEqual(pa.extract_report_digest(rep), pa.extract_report_digest({"progress_report": rep}))

    def test_bundle_strict_separation_no_score_autofill(self):
        rec = fake_m2_record()
        rep = synthetic_report()
        bundle = pa.make_bundle(rec, rep, "m2")
        self.assertEqual(bundle["bundle_contract"], "p4-human-apparatus@1")
        self.assertEqual(bundle["human"]["s5"], 5)
        self.assertNotIn("report_fp", bundle["human"])
        self.assertTrue(all(k not in bundle["objective"] for k in pa.HUMAN_SCORE_KEYS))
        self.assertEqual(bundle["objective"]["report_dropped"], 1)
        self.assertEqual(bundle["boundary"]["hypothesis_status"], "pending_human")
        self.assertNotIn("unknown", bundle["boundary"]["evidence_layer"])

    def test_m2_manual_arm_requires_override(self):
        with self.assertRaises(pa.ApparatusError):
            pa.make_bundle(fake_m2_record(arm="C", arm_override=False), synthetic_report(), "m2")
        b = pa.make_bundle(fake_m2_record(arm="C", arm_override=True), synthetic_report(), "m2")
        self.assertIn("manual_arm_override_selection_bias", b["flags"])

    def test_rq5_rounds_threshold_flags_only(self):
        short = pa.make_bundle(fake_rq5_record(rounds_done=5), synthetic_report(), "rq5")
        self.assertIn("rounds_below_7_invalid_for_h41", short["flags"])
        self.assertEqual(short["human"]["r5"], 6)
        ok = pa.make_bundle(fake_rq5_record(rounds_done=9), synthetic_report(), "rq5")
        self.assertEqual(ok["flags"], [])

    def test_cli_snapshot_bind_roundtrip(self):
        with tempfile.TemporaryDirectory() as td:
            rep_path = Path(td) / "report.json"
            rec_path = Path(td) / "record.json"
            out_path = Path(td) / "bundle.json"
            code = pa.main(["snapshot", "--host", "workbuddy", "--out", str(rep_path)])
            self.assertEqual(code, 0)
            rep = json.loads(rep_path.read_text(encoding="utf-8"))
            rec_path.write_text(json.dumps(fake_m2_record()), encoding="utf-8")
            code = pa.main(["bind", "--record", str(rec_path), "--report", str(rep_path),
                            "--protocol", "m2", "--out", str(out_path)])
            self.assertEqual(code, 0)
            bundle = json.loads(out_path.read_text(encoding="utf-8"))
            self.assertEqual(bundle["objective"]["report_fp"], pa.fnv1a32(pa.canonical_json(rep)))
            self.assertEqual(bundle["human"]["s1"], 5)
            self.assertEqual(bundle["objective"]["report_decisions"], rep["summary"]["decisions"])


if __name__ == "__main__":
    unittest.main(verbosity=2)
