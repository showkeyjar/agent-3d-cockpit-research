#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""test_p5_analysis.py — P5 真人数据统计装置回归（全为测试合成数据，非真人结果）。

锁死纪律：
  - 空数据 → 所有 M3 行待填，不宣称任何假设；
  - n<5/组 → 即使完全分离也不得出现显著性声明；
  - n>=5/组 → 方向、U/Welch p、效应量正确；
  - 代理被试、重复记录、C/B2 缺 arm_override 一律剔除；
  - RQ5 轮数<7 或已绑定掉出=0 一律不进 H4.1 有效集；
  - 客观绑定只核对 report_fp，绝不覆盖主观分数；M3 草稿不自动转正假设。
"""
from __future__ import annotations

import csv
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
import p5_analysis as pa  # noqa: E402


def m2rec(pid, arm, s5, **over):
    r = {
        "pid": pid, "arm": arm, "arm_override": arm in ("C", "B2", "B0", "B1"),
        "task_type": "draft", "s1": 5, "s2": 5, "s3": 5, "s4": 5, "s5": s5,
        "s6": 5, "s7": 5, "f1": 5, "f2": 5, "f3": 5, "fp_noticed": 1,
        "found_product": 1, "named_step": 1, "recited_evidence": 1, "took_result": 1,
        "ts": "2026-12-29T00:00:00.000Z", "prototype_ver": "v0.9.43",
    }
    r.update(over)
    return r


def rq5rec(pid, rounds=9, r5=6, **over):
    r = {
        "pid": pid, "r1": r5, "r2": r5, "r3": r5, "r4": r5, "r5": r5,
        "rq_anchor_recalled": 1, "rq_thread_used": 1, "rounds_done": rounds,
        "prototype_ver": "rq5-v1", "ts": "2026-12-29T00:00:00.000Z",
    }
    r.update(over)
    return r


def bundle(pid, fp, dropped=1):
    return {
        "bundle_contract": "p4-human-apparatus@1", "protocol": "m2",
        "human": {"pid": pid}, "objective": {"report_fp": fp, "report_dropped": dropped},
        "checks": [], "flags": [], "boundary": {},
    }


class P5AnalysisTest(unittest.TestCase):
    def test_empty_dataset_all_pending(self):
        res = pa.run([], [], [])
        self.assertEqual(res["evidence_layer"], "apparatus-only")
        self.assertTrue(all(r["status"] == "待验" and r["evidence"] == "待填【真人】" for r in res["m3_draft"]))
        self.assertEqual(res["analysis"]["rq5"]["n_valid"], 0)

    def test_n_below_5_direction_only(self):
        m2 = [m2rec(f"A{i}", "A", 2) for i in range(4)] + [m2rec(f"B{i}", "B", 7) for i in range(4)]
        c = pa.analyze(pa.ingest(m2, [])["dataset"])["contrasts"][0]
        self.assertEqual(c["id"], "H2.1")
        self.assertFalse(c["sufficient_sample"])
        self.assertEqual(c["metrics"]["s5"]["direction"], "B>A")
        self.assertEqual(c["metrics"]["s5"]["significance_claim"], "direction_only_insufficient_sample")

    def test_n_5_significant_and_effect(self):
        m2 = [m2rec(f"A{i}", "A", 2) for i in range(6)] + [m2rec(f"B{i}", "B", 7) for i in range(6)]
        c = pa.analyze(pa.ingest(m2, [])["dataset"])["contrasts"][0]
        self.assertTrue(c["sufficient_sample"])
        self.assertEqual(c["metrics"]["s5"]["delta_b_minus_a"], 5.0)
        self.assertLess(c["metrics"]["s5"]["mann_whitney_p"], 0.05)
        self.assertEqual(c["metrics"]["s5"]["significance_claim"], "significant(p<0.05)")
        draft = pa.m3_draft(pa.analyze(pa.ingest(m2, [])["dataset"]))
        self.assertEqual(draft[4]["status"], "实测草稿·须人工复核")

    def test_proxy_dedupe_and_arm_override_rules(self):
        rows = [
            m2rec("P1", "B", 6), m2rec("P1", "B", 6),  # 重复
            m2rec("PR", "B", 6, human=False),           # 代理走查
            dict(m2rec("PC", "B", 6), arm="proxy-agent"),  # 代理 arm
            m2rec("BADC", "C", 6, arm_override=False),  # deception 缺 override
            m2rec("GOODC", "C", 6, arm_override=True),
        ]
        ing = pa.ingest(rows, [])
        self.assertEqual(ing["ingest"]["m2"],
                         {"raw": 6, "duplicates": 1, "proxy_excluded": 2, "invalid_arm_excluded": 1, "human_valid": 2})
        self.assertEqual([r["pid"] for r in ing["dataset"]["m2"]], ["P1", "GOODC"])

    def test_rq5_validity_filter_and_bundle_join(self):
        rq5 = [rq5rec("R1", rounds=9), rq5rec("R2", rounds=9),
               rq5rec("R3", rounds=4), rq5rec("R4", rounds=9)]
        bundles = [bundle("R1", "abcd1234", dropped=2), bundle("R4", "abcd1234", dropped=0)]
        tied = [dict(r, report_fp="abcd1234") for r in rq5]
        res = pa.run([], tied, bundles)
        self.assertEqual(res["analysis"]["rq5"]["n_valid"], 2)  # R1(dropped=2) + R2(未绑定，无客观否决)
        self.assertEqual(res["analysis"]["rq5"]["n_excluded"], 2)
        self.assertFalse(any("report_fp 与绑定包不一致" in f for f in res["flags"]))
        self.assertEqual(res["m3_draft"][-1]["status"], "待验")

    def test_bundle_fp_mismatch_does_not_overwrite_scores(self):
        m2 = [m2rec("P1", "B", 7, report_fp="aaaa1111")]
        bundles = [bundle("P1", "bbbb2222", dropped=1)]
        res = pa.run(m2, [], bundles)
        self.assertTrue(any("report_fp 与绑定包不一致" in f for f in res["flags"]))
        # 主观分数原样保留，M3 草稿仍待验（n<5）
        self.assertEqual(res["m3_draft"][4]["status"], "待验")

    def test_csv_bom_and_json_io(self):
        with tempfile.TemporaryDirectory() as td:
            csvp = Path(td) / "m.csv"
            with csvp.open("w", encoding="utf-8-sig", newline="") as f:
                w = csv.DictWriter(f, fieldnames=list(m2rec("P1", "B", 6).keys()))
                w.writeheader(); w.writerow(m2rec("P1", "B", 6, arm_override="true"))
            rows = pa.load_records(csvp, "m2")
            self.assertEqual(len(rows), 1)
            self.assertIs(rows[0]["arm_override"], True)
            self.assertEqual(rows[0]["s5"], 6)
            out, md = Path(td) / "out.json", Path(td) / "out.md"
            code = pa.main(["--m2", str(csvp), "--out", str(out), "--md", str(md)])
            self.assertEqual(code, 0)
            self.assertEqual(json.loads(out.read_text(encoding="utf-8"))["contract"], "p5-human-analysis@1")
            self.assertIn("待填【真人】", md.read_text(encoding="utf-8"))

    def test_dir_batch_discovery(self):
        with tempfile.TemporaryDirectory() as td:
            d = Path(td)
            (d / "m-record-PA.json").write_text(json.dumps(m2rec("PA", "A", 3)), encoding="utf-8")
            (d / "m-records-all.csv").write_text("", encoding="utf-8")
            (d / "rq5-record-RQ1.json").write_text(json.dumps(rq5rec("RQ1")), encoding="utf-8")
            (d / "p4-m2-bundle-PA.json").write_text(json.dumps(bundle("PA", "deadbeef", 1)), encoding="utf-8")
            out = d / "p5-result.json"
            code = pa.main(["--dir", str(d), "--out", str(out), "--md", str(d / "p5-result.md")])
            self.assertEqual(code, 0)
            res = json.loads(out.read_text(encoding="utf-8"))
            self.assertEqual(res["ingest"]["m2"]["human_valid"], 1)
            self.assertEqual(res["ingest"]["rq5"]["human_valid"], 1)
            self.assertEqual(res["bundle_count"], 1)

    def test_cli_empty_check(self):
        code = subprocess.call([sys.executable, str(ROOT / "tools" / "p5_analysis.py"), "--empty-check"])
        self.assertEqual(code, 0)


if __name__ == "__main__":
    unittest.main(verbosity=2)
