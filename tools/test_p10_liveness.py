#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""P10 持续跟随装置回归：补丁并发/去重/回滚、真实会话前缀、死界面检出、隔离纪律。"""
from __future__ import annotations

import json
import sys
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
for p in (str(HERE), str(HERE.parent)):
    if p not in sys.path:
        sys.path.insert(0, p)
import p10_liveness as p10  # noqa: E402
import p7_activate as p7  # noqa: E402

SAMPLE = (
    "<html><script>\nconst BACKEND = \"__BACKEND__\";\nlet cockpitLoaded = false;\n"
    "function openCockpit(taskId) {\n  $(\"cockpit\").src = BACKEND + \"/?t=\" + Date.now();\n"
    "  if (taskId) { post(taskId); }\n}\n"
    "function pushLiveRuns() { postMessage({type:'ice:live-runs'}); }\n</script></html>\n"
)


def _steps():
    return [
        {"summary": {"decisions": 1, "unselected_paths": 2, "kept": 3, "dropped": 0, "runs": 4}},
        {"summary": {"decisions": 2, "unselected_paths": 4, "kept": 3, "dropped": 0, "runs": 8}},
        {"summary": {"decisions": 3, "unselected_paths": 6, "kept": 3, "dropped": 1, "runs": 12}},
    ]


def _obs():
    steps = _steps()
    frames = []
    for i, s in enumerate(steps):
        frames.append({
            "matched": True,
            "dom": {
                "report": {"summary": s["summary"]},
                "decisionCards": s["summary"]["decisions"],
                "notRoads": s["summary"]["unselected_paths"],
                "toastText": "" if i == 0 else
                    f"统一进展报告 · 决策 {s['summary']['decisions']} · 掉出 {s['summary']['dropped']}",
            },
        })
    return {
        "frameFound": True,
        "frames": frames,
        "final": {
            "iframeSrc": "http://127.0.0.1:8770/?report=1",
            "fetches": [{"step": i, "parent": True} for i in range(5)],
            "messages": [{"summary": s["summary"]} for s in steps],
        },
        "pageErrors": [],
    }


class TestP10Liveness(unittest.TestCase):
    def test_selfcheck(self):
        self.assertEqual(p10.selfcheck(), 0)

    def test_patch_liveness_helpers_and_exact_revert(self):
        patched, info = p7.ice_console_patch(SAMPLE)
        self.assertTrue(info["applied"])
        self.assertIn(p7.POLL_HOOK, patched)
        self.assertIn(p7.SIG_LINE, patched)
        self.assertIn(p7.SRC_LINE, patched)
        self.assertIn(p7.FLIGHT_LINE, patched)
        self.assertIn("if (sig === _p10ReportSig) return;", patched)
        self.assertIn("if (src !== _p10LoadedSrc)", patched)
        self.assertIn("if (!cockpitLoaded || _p10InFlight) return;", patched)
        self.assertIn(".finally(() => { _p10InFlight = false; })", patched)
        again, info2 = p7.ice_console_patch(patched)
        self.assertEqual(again, patched)
        self.assertTrue(info2["already"])
        reverted, rinfo = p7.revert_ice_console_patch(patched)
        self.assertTrue(rinfo["reverted"])
        self.assertEqual(reverted, SAMPLE)

    def test_real_session_prefix_steps(self):
        from progress_core.workbuddy_report import build_workbuddy_report  # noqa: PLC0415
        full = build_workbuddy_report("auto")["report"]
        session = Path(full["provenance"]["session_file"])
        res = p10.prefix_reports(session)
        steps = res["steps"]
        self.assertEqual(len(steps), 3)
        for s in steps:
            self.assertEqual(s["schema"], p10.REPORT_SCHEMA)
            self.assertTrue(s["provenance"]["read_only"])
        for i in range(1, 3):
            a, b = steps[i - 1]["summary"], steps[i]["summary"]
            for k in ("decisions", "unselected_paths", "runs"):
                self.assertGreaterEqual(b[k], a[k])
        self.assertGreater(steps[2]["summary"]["decisions"], steps[0]["summary"]["decisions"])

    def test_evaluate_accepts_live_and_rejects_dead_interface(self):
        steps = _steps()
        self.assertTrue(p10.evaluate(_obs(), steps)["passed"])
        stale = _obs()
        stale["final"]["messages"] = [{"summary": steps[0]["summary"]}] * 3
        stale["frames"] = [stale["frames"][0]] * 3
        ev = p10.evaluate(stale, steps)
        self.assertFalse(ev["passed"])
        self.assertFalse(ev["checks"]["three_snapshots_delivered"])
        self.assertFalse(ev["checks"]["dom_follows_each_snapshot"])
        self.assertFalse(ev["checks"]["toast_on_updates"])

    def test_evaluate_rejects_dup_and_dom_stall(self):
        steps = _steps()
        dup = _obs()
        dup["final"]["messages"].append({"summary": steps[2]["summary"]})
        self.assertFalse(p10.evaluate(dup, steps)["checks"]["dedup_no_change"])
        dom_stall = _obs()
        dom_stall["frames"][1]["matched"] = False
        self.assertFalse(p10.evaluate(dom_stall, steps)["checks"]["dom_follows_each_snapshot"])

    def test_isolated_discipline(self):
        with self.assertRaises(p10.LivenessError):
            p10.run_liveness(port=8790)
        md = p10.render_md({"contract": p10.CONTRACT, "passed": True, "port": 8799,
                            "session_file": "x.jsonl", "total_lines": 100, "decision_calls": 3,
                            "cut_by": "AskUserQuestion 决策行", "meta": [], "checks": {"frame_loaded": True},
                            "sent_messages": 3, "fetches": 5, "failure_reason": ""})
        self.assertIn("【真人】待验", md)
        self.assertIn("M3 未完成", md)

    def test_probe_derives_dom_expectations_from_report(self):
        src = (Path(__file__).resolve().parent / "p10_liveness_probe.js").read_text(encoding="utf-8")
        self.assertIn("o.chosen === true", src, "已选路径数须按 chosen 选项推导，不能等同决策数")
        self.assertIn("frame() === page.mainFrame()", src, "父页/子页 fetch 须按 frame 区分")
        self.assertIn("cursor = i + 1", src, "时间步须在上一帧 DOM 确认后推进")
        self.assertIn(":8790", src)


if __name__ == "__main__":
    unittest.main(verbosity=2)
