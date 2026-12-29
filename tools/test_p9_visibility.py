#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""P9 消费侧可见性回归：父子逐字段一致、DOM 可见物、失败检测与证据分层。"""
from __future__ import annotations

import json
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import p9_visibility as p9  # noqa: E402


def sample_obs() -> dict:
    rep = {
        "schema": p9.REPORT_SCHEMA,
        "summary": {"decisions": 4, "unselected_paths": 11, "kept": 6, "dropped": 6},
        "horizon": {"kept_seqs": [2, 9, 10, 11, 12, 13]},
        "decisions": [{"seq": i, "round": i, "inView": i == 2} for i in range(1, 5)],
    }
    return {
        "frameFound": True,
        "parentMessages": [{"type": "ice:progress-report", "report": rep}],
        "child": {
            "report": json.loads(json.dumps(rep)),
            "tmStatsText": "议题 12 轮决策 4未选之路 11视野内 1",
            "decisionCards": 4, "takenRoads": 4, "notRoads": 11, "inViewCards": 1,
            "toastText": "统一进展报告 · 决策 4 · 掉出 6",
        },
    }


class TestP9Visibility(unittest.TestCase):
    def test_selfcheck(self):
        self.assertEqual(p9.selfcheck(), 0)

    def test_all_visible_checks_pass_on_consistent_observation(self):
        r = p9.evaluate(sample_obs(), 8799, {"source_worktree_untouched": True})
        self.assertTrue(r["passed"], r["failure_reason"])
        self.assertEqual(len(r["checks"]), 12)
        self.assertTrue(r["isolated"] and not r["touched_user_8790"])

    def test_detects_each_broken_visibility_layer(self):
        cases = {
            "postmessage_sent": lambda o: o.update(parentMessages=[]),
            "child_consumed": lambda o: o["child"]["report"].update(schema="other@1"),
            "summary_exact_match": lambda o: o["child"]["report"]["summary"].update(decisions=3),
            "visible_stats": lambda o: o["child"].update(tmStatsText="空"),
            "visible_decision_cards": lambda o: o["child"].update(decisionCards=2),
            "visible_roads": lambda o: o["child"].update(takenRoads=1),
            "visible_unselected_roads": lambda o: o["child"].update(notRoads=0),
            "visible_in_view": lambda o: o["child"].update(inViewCards=0),
            "toast_confirms": lambda o: o["child"].update(toastText="其它提示"),
            "no_pageerror": lambda o: o.update(pageErrors=["boom"]),
        }
        for key, mutate in cases.items():
            obs = sample_obs()
            mutate(obs)
            r = p9.evaluate(obs, 8799, {"source_worktree_untouched": True})
            self.assertFalse(r["checks"][key], f"应检出 {key} 失败")
            self.assertFalse(r["passed"], f"{key} 失败时总体不得通过")

    def test_render_md_keeps_human_boundary(self):
        r = p9.evaluate(sample_obs(), 8799, {"source_worktree_untouched": True})
        md = p9.render_md(r)
        self.assertIn("【真人】待验", md)
        self.assertIn("M3 未完成", md)
        self.assertIn("装置层", md)
        self.assertIn("统一进展报告 · 决策 4 · 掉出 6", md)

    def test_never_touches_user_8790(self):
        with self.assertRaises(p9.p8.SandboxError):
            p9.run(port=8790)


if __name__ == "__main__":
    unittest.main(verbosity=2)
