#!/usr/bin/env python3
"""方法地图投影器单测：锁死「确定性、可回溯、不编造」的真实性约束。"""
import json
import os
import tempfile
import unittest
from pathlib import Path

import method_map as mm


def make_jsonl(rows):
    f = tempfile.NamedTemporaryFile("w", suffix=".jsonl", delete=False, encoding="utf-8")
    for r in rows:
        f.write(json.dumps(r, ensure_ascii=False) + "\n")
    f.close()
    return f.name


def msg_user(text, ts):
    return {"type": "message", "role": "user", "timestamp": ts,
            "content": [{"type": "input_text", "text": "<user_query>%s</user_query>" % text}]}


def tool_call(cid, name, ts, args=None):
    return {"type": "function_call", "name": name, "callId": cid, "timestamp": ts,
            "arguments": json.dumps(args or {}, ensure_ascii=False)}


def tool_result(cid, text, ts):
    return {"type": "function_call_result", "callId": cid, "timestamp": ts,
            "status": "completed", "output": {"type": "text", "text": text}}


def ask(cid, questions, ts):
    return {"type": "function_call", "name": "AskUserQuestion", "callId": cid,
            "timestamp": ts, "arguments": json.dumps({"questions": questions}, ensure_ascii=False)}


OPT = lambda label: {"label": label, "description": ""}


class MethodMapTest(unittest.TestCase):
    def setUp(self):
        self.files = []

    def tearDown(self):
        for f in self.files:
            try:
                os.unlink(f)
            except OSError:
                pass

    def project(self, rows, tail=6):
        fp = make_jsonl(rows)
        self.files.append(fp)
        return mm.project(fp, tail_intents=tail)

    def test_empty_log_no_fabricated_stage_or_tool(self):
        d = self.project([])
        self.assertEqual(d["schema"], "agent-3d-cockpit/method-map@1")
        self.assertEqual(d["stages"], [])
        self.assertEqual(d["activeStage"], 0)
        self.assertEqual(d["activeTools"], [])
        self.assertEqual(d["toolSpectrum"], [])

    def test_diagnose_stage_has_evidence_round(self):
        calls = [tool_call("c%d" % i, "Bash", 100 + i, {"command": "git status"}) for i in range(25)]
        d = self.project([msg_user("为什么用不起来，分析原因", 100)] + calls)
        self.assertEqual(len(d["stages"]), 1)
        s = d["stages"][0]
        self.assertEqual(s["name"], "归因")
        self.assertEqual(s["seqFrom"], 1)
        self.assertEqual(s["seqTo"], 1)
        diag = next(t for t in s["tools"] if t["id"] == "diagnose")
        self.assertEqual(diag["evidenceSeqs"], [1])
        self.assertEqual(diag["evidenceKind"], "text")
        self.assertIn("归因", d["activeTools"])

    def test_converge_from_real_decision_and_rejected_roads(self):
        rows = [
            msg_user("先修激活", 100),
            ask("a1", [{"question": "下一步？", "header": "下一步",
                        "options": [OPT("P0 先修激活"), OPT("全部暂停")]}], 110),
            tool_result("a1", "· 下一步？ → P0 先修激活", 120),
        ]
        d = self.project(rows)
        s = d["stages"][0]
        self.assertEqual(s["name"], "收敛")
        self.assertEqual(len(s["crossroads"]), 1)
        self.assertEqual(s["crossroads"][0]["label"], "全部暂停")
        self.assertEqual(s["crossroads"][0]["round"], 1)
        self.assertEqual(s["crossroads"][0]["question"], "下一步？")
        self.assertEqual(s["crossroads"][0]["chosen"], ["P0 先修激活"])
        self.assertIn("converge", [t["id"] for t in s["tools"]])

    def test_build_stage_aggregates_construct_verify_commit(self):
        rows = [msg_user("继续，P3 跑完直接提交", 100),
                tool_call("c1", "Edit", 110, {"file_path": "a.py"}),
                tool_call("c2", "test_p3.py", 120, {}),
                tool_call("c3", "Bash", 130, {"command": "git commit -m x"})]
        d = self.project(rows)
        s = d["stages"][0]
        self.assertEqual(s["name"], "装置化")
        ids = {t["id"] for t in s["tools"]}
        self.assertTrue({"build", "verify", "commit"} <= ids)
        for t in s["tools"]:
            self.assertEqual(t["evidenceSeqs"], [1])

    def test_reframe_and_reflect_split_stages(self):
        rows = [
            msg_user("不要用验收作为分析标准", 100),
            msg_user("是不是把可视化往思维方法上靠", 200),
        ]
        d = self.project(rows)
        self.assertEqual([s["name"] for s in d["stages"]], ["纠偏", "方法显影"])
        self.assertEqual(d["activeStage"], 2)
        self.assertIn("显影", d["activeTools"])
        self.assertNotIn("纠偏", d["activeTools"])

    def test_deterministic_same_input_same_output(self):
        rows = [msg_user("分析原因", 100), tool_call("c1", "Edit", 110, {})]
        a = self.project(rows)
        b = self.project(rows)
        self.assertEqual(a, b)

    def test_readonly_does_not_modify_session(self):
        fp = make_jsonl([msg_user("分析原因", 100)])
        self.files.append(fp)
        before = Path(fp).read_bytes()
        mtime = Path(fp).stat().st_mtime_ns
        mm.project(fp)
        self.assertEqual(Path(fp).read_bytes(), before)
        self.assertEqual(Path(fp).stat().st_mtime_ns, mtime)

    def test_session_name_whitelist_and_auto(self):
        with self.assertRaises(ValueError):
            mm.resolve_session_path("../secret")
        with self.assertRaises(ValueError):
            mm.resolve_session_path("a/b")
        with self.assertRaises(ValueError):
            mm.resolve_session_path("")
        with tempfile.TemporaryDirectory() as td:
            base = Path(td) / "d-code-ai-agent-3d-cockpit-research"
            base.mkdir(parents=True)
            (base / "a.jsonl").write_text("", encoding="utf-8")
            (base / "b.jsonl").write_text("", encoding="utf-8")
            os.utime(base / "a.jsonl", (1000, 1000))
            os.utime(base / "b.jsonl", (2000, 2000))
            self.assertEqual(mm.resolve_session_path("auto", projects_dir=td).name, "b.jsonl")

    def test_tail_changes_visibility_not_stages(self):
        rows = [msg_user("分析原因 第%d轮" % i, 100 + i * 10) for i in range(4)]
        f1 = make_jsonl(rows)
        f2 = make_jsonl(rows)
        self.files.extend([f1, f2])
        a = mm.project(f1, tail_intents=2)
        b = mm.project(f2, tail_intents=6)
        self.assertEqual([s["name"] for s in a["stages"]], [s["name"] for s in b["stages"]])
        self.assertEqual(a["stats"]["inViewFrom"], 3)
        self.assertEqual(b["stats"]["inViewFrom"], 1)

    def test_real_session_five_stages_with_traceable_evidence(self):
        fp = mm.resolve_session_path("auto")
        d = mm.project(fp, tail_intents=6)
        self.assertGreaterEqual(d["stats"]["intentRounds"], 22)
        self.assertGreaterEqual(len(d["stages"]), 5)
        self.assertEqual([s["name"] for s in d["stages"]][:5],
                         ["归因", "收敛", "装置化", "纠偏", "方法显影"])
        # 末阶段随真实会话推进自然变化，只锁「合法阶段 + activeTools 与末阶段自洽」
        self.assertIn(d["stages"][-1]["name"], [s[1] for s in mm.STAGE_DEFS])
        self.assertEqual(d["activeStage"], len(d["stages"]))
        self.assertTrue(set(d["activeTools"]) <= set(d["stages"][-1]["primaryTools"]))
        total_seqs = set(range(1, d["stats"]["intentRounds"] + 1))
        for s in d["stages"]:
            self.assertGreaterEqual(s["seqFrom"], 1)
            self.assertLessEqual(s["seqTo"], d["stats"]["intentRounds"])
            self.assertTrue(set(s["primaryTools"]))
            for t in s["tools"]:
                self.assertTrue(t["evidenceSeqs"])
                self.assertTrue(set(t["evidenceSeqs"]) <= total_seqs)
        self.assertGreater(d["stats"]["roadsNotTaken"], 0)
        self.assertTrue(any(s["crossroads"] for s in d["stages"]))

    def test_pi_runs_use_same_projector_without_fabrication(self):
        """v0.9.71 · ICE Pi 推流与 WorkBuddy 会话共用同一判据，不冒充回答文本、不编造决策。"""
        runs = [
            {"seq": 1, "kind": "intent", "context": "为什么这个界面用不起来"},
            {"seq": 2, "kind": "tool", "context": "curl -s http://127.0.0.1:8770/api/health"},
            {"seq": 3, "kind": "answer", "output": "把可视化往思维方法和做事方法上靠"},
            {"seq": 4, "kind": "intent", "context": "操作上一定也要足够简单"},
            {"seq": 5, "kind": "tool", "context": "test_space_view.js"},
        ]
        d = mm.project_runs(runs, tail_intents=6)
        self.assertEqual(d["schema"], "agent-3d-cockpit/method-map@1")
        self.assertEqual(d["source"], "ice-pi-runs")
        self.assertEqual(d["stats"]["intentRounds"], 2)
        self.assertEqual(d["stats"]["toolCalls"], 2)
        self.assertEqual(d["stats"]["decisions"], 0)
        self.assertEqual(d["stats"]["roadsNotTaken"], 0)
        # 回答文本不冒充用户提问（否则会凭空多出「方法显影」工具）
        self.assertNotIn("显影", [t["name"] for t in d["toolSpectrum"]])
        self.assertIn("归因", [t["name"] for t in d["toolSpectrum"]])
        self.assertIn("验证", [t["name"] for t in d["toolSpectrum"]])
        for s in d["stages"]:
            for t in s["tools"]:
                self.assertTrue(set(t["evidenceSeqs"]) <= {1, 2})
        # 与 WorkBuddy 投影同构：同一套阶段定义与字段
        wb = self.project([msg_user("为什么这个界面用不起来", 1)])
        self.assertEqual(set(d["stages"][0]), set(wb["stages"][0]))

    def test_pi_runs_empty_or_qta_aliases(self):
        d0 = mm.project_runs([], tail_intents=6)
        self.assertEqual(d0["stages"], [])
        self.assertEqual(d0["activeStage"], 0)
        d = mm.project_runs([
            {"seq": 1, "kind": "Q", "context": "归因：为什么用不起来"},
            {"seq": 2, "kind": "T", "context": "test_space_view.js"},
            {"seq": 3, "kind": "A", "output": "已完成"},
        ])
        self.assertEqual(d["stats"]["toolCalls"], 1)
        self.assertEqual(d["stats"]["intentRounds"], 1)
        self.assertTrue(d["stages"])


    def test_blind_spots_synthetic_four_kinds_with_real_evidence(self):
        """v0.9.72 · 易忽略环节四类均从真实轮次确定性推出，数字与证据自洽。"""
        rows = [msg_user("为什么用不起来，分析原因", 100)]
        rows += [tool_call("c%d" % i, "Bash", 100 + i, {"command": "git status"}) for i in range(25)]
        for k in (2, 3, 4):
            ts = 100 + k * 100
            rows += [msg_user("先修第%d项" % k, ts),
                     ask("a%d" % k, [{"question": "选哪个", "options": [OPT("A"), OPT("B")]}], ts + 10),
                     tool_result("a%d" % k, "选哪个 → A", ts + 12)]
        for k in range(5, 10):
            ts = 100 + k * 100
            rows.append(msg_user("不要这样太抽象" if k == 7 else "继续第%d轮" % k, ts))
            rows += [tool_call("t%d_%d" % (k, j), "test_x", ts + j, {"command": "test_x"}) for j in range(3)]
        d = self.project(rows, tail=2)
        spots = {b["id"]: b for b in d["blindSpots"]}
        self.assertEqual(set(spots), {"out-of-view", "silent-run", "repeated-stage", "roads-not-taken"})
        self.assertEqual(d["stats"]["outOfViewRounds"], 7)
        self.assertEqual(d["stats"]["blindSpots"], 4)
        self.assertIn("7 轮", spots["out-of-view"]["hint"])
        self.assertIn("3 次决策", spots["out-of-view"]["hint"])
        self.assertEqual(spots["silent-run"]["roundFrom"], 5)
        self.assertEqual(spots["silent-run"]["roundTo"], 9)
        self.assertIn("15 次", spots["silent-run"]["hint"])
        self.assertIn("装置化", spots["repeated-stage"]["hint"])
        self.assertEqual(spots["roads-not-taken"]["metric"], 3)
        self.assertIn("B", spots["roads-not-taken"]["hint"])
        for b in spots.values():
            self.assertTrue(b["title"] and b["hint"] and b["evidence"])
            self.assertTrue(1 <= b["stageIndex"] <= len(d["stages"]))
            self.assertLessEqual(b["roundFrom"], b["roundTo"])

    def test_real_session_blind_spots_are_traceable(self):
        d = mm.project(mm.resolve_session_path("auto"), tail_intents=6)
        spots = {b["id"]: b for b in d["blindSpots"]}
        self.assertIn("out-of-view", spots)
        self.assertEqual(spots["out-of-view"]["metric"], d["stats"]["outOfViewRounds"])
        self.assertIn("silent-run", spots)
        self.assertIn("roads-not-taken", spots)
        self.assertEqual(spots["roads-not-taken"]["metric"], d["stats"]["roadsNotTaken"])
        for b in d["blindSpots"]:
            self.assertTrue(b["title"] and b["hint"] and b["evidence"])
            self.assertTrue(1 <= b["stageIndex"] <= len(d["stages"]))
            self.assertLessEqual(b["roundFrom"], b["roundTo"])
            self.assertLessEqual(b["roundTo"], d["stats"]["intentRounds"])

    def test_pi_runs_do_not_fabricate_blind_spots(self):
        runs = [
            {"seq": 1, "kind": "intent", "context": "为什么这个界面用不起来"},
            {"seq": 2, "kind": "tool", "context": "curl -s http://127.0.0.1:8770/api/health"},
            {"seq": 3, "kind": "intent", "context": "操作上一定也要足够简单"},
            {"seq": 4, "kind": "tool", "context": "test_space_view.js"},
        ]
        d = mm.project_runs(runs, tail_intents=6)
        self.assertEqual([b["id"] for b in d["blindSpots"]], [])
        self.assertEqual(d["stats"]["blindSpots"], 0)


if __name__ == "__main__":
    unittest.main(verbosity=2)
