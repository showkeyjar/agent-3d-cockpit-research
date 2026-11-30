#!/usr/bin/env python3
"""思考地图投影器单测：锁死「确定性抽取、不编造」的真实性约束。"""
import json
import tempfile
import unittest
from pathlib import Path

import thought_map as tm


def make_jsonl(rows):
    f = tempfile.NamedTemporaryFile("w", suffix=".jsonl", delete=False, encoding="utf-8")
    for r in rows:
        f.write(json.dumps(r, ensure_ascii=False) + "\n")
    f.close()
    return f.name


def msg_user(text, ts):
    return {"type": "message", "role": "user", "timestamp": ts,
            "content": [{"type": "input_text", "text": "<user_query>%s</user_query>" % text}]}


def ask(cid, questions, ts):
    return {"type": "function_call", "name": "AskUserQuestion", "callId": cid,
            "timestamp": ts, "arguments": json.dumps({"questions": questions}, ensure_ascii=False)}


def ask_result(cid, text, ts):
    return {"type": "function_call_result", "callId": cid, "timestamp": ts,
            "status": "completed", "output": {"type": "text", "text": text}}


def tool_call(cid, name, ts, args=None):
    return {"type": "function_call", "name": name, "callId": cid, "timestamp": ts,
            "arguments": json.dumps(args or {}, ensure_ascii=False)}


OPT = lambda label, desc="": {"label": label, "description": desc}


class ThoughtMapTest(unittest.TestCase):
    def test_single_decision_chosen_and_rejected(self):
        rows = [
            msg_user("帮我定个方向", 100),
            ask("c1", [{"question": "选哪个?", "header": "方向",
                        "options": [OPT("A"), OPT("B"), OPT("C")]}], 110),
            ask_result("c1", " · 选哪个? → B", 120),
        ]
        d = tm.project(Path(make_jsonl(rows)), tail_intents=6)
        self.assertEqual(len(d["decisions"]), 1)
        dec = d["decisions"][0]
        self.assertEqual(dec["chosen"], ["B"])
        self.assertEqual(dec["rejected"], ["A", "C"])
        self.assertEqual(dec["freeText"], "")
        self.assertTrue(dec["choiceKnown"])

    def test_multi_subquestions_each_parsed(self):
        """一次 AskUserQuestion 含 2 个 question，result 两行——都要解析到。"""
        rows = [
            msg_user("两个问题", 100),
            ask("c1", [
                {"question": "Q1?", "header": "h1", "options": [OPT("A1"), OPT("B1")]},
                {"question": "Q2?", "header": "h2", "options": [OPT("A2"), OPT("B2")]},
            ], 110),
            ask_result("c1", " · Q1? → A1\n · Q2? → B2", 120),
        ]
        d = tm.project(Path(make_jsonl(rows)), tail_intents=6)
        self.assertEqual(len(d["decisions"]), 2)
        self.assertEqual(d["decisions"][0]["chosen"], ["A1"])
        self.assertEqual(d["decisions"][1]["chosen"], ["B2"])

    def test_free_text_not_marked_as_all_rejected(self):
        """用户自由输入答案（不在候选里）→ 标 freeText，rejected 必须为空。"""
        rows = [
            msg_user("选一下", 100),
            ask("c1", [{"question": "哪一个?", "header": "h", "options": [OPT("A"), OPT("B")]}], 110),
            ask_result("c1", " · 哪一个? → 我自己写的答案", 120),
        ]
        d = tm.project(Path(make_jsonl(rows)), tail_intents=6)
        dec = d["decisions"][0]
        self.assertEqual(dec["chosen"], [])
        self.assertEqual(dec["rejected"], [])
        self.assertEqual(dec["freeText"], "我自己写的答案")
        self.assertTrue(dec["choiceKnown"])

    def test_unknown_choice_not_guessed(self):
        """result 缺失 → choiceKnown=False，绝不猜 chosen/rejected。"""
        rows = [
            msg_user("选一下", 100),
            ask("c1", [{"question": "哪一个?", "header": "h", "options": [OPT("A"), OPT("B")]}], 110),
        ]
        d = tm.project(Path(make_jsonl(rows)), tail_intents=6)
        dec = d["decisions"][0]
        self.assertFalse(dec["choiceKnown"])
        self.assertEqual(dec["chosen"], [])

    def test_multiselect_chosen(self):
        rows = [
            msg_user("多选", 100),
            ask("c1", [{"question": "选?", "header": "h", "multiSelect": True,
                        "options": [OPT("A"), OPT("B"), OPT("C")]}], 110),
            ask_result("c1", " · 选? → A, C", 120),
        ]
        d = tm.project(Path(make_jsonl(rows)), tail_intents=6)
        self.assertEqual(d["decisions"][0]["chosen"], ["A", "C"])
        self.assertEqual(d["decisions"][0]["rejected"], ["B"])

    def test_evidence_is_real_tool_before_decision(self):
        rows = [
            msg_user("查一下再定", 100),
            tool_call("t1", "Bash", 105, {"command": "ls -la"}),
            ask("c1", [{"question": "定?", "header": "h", "options": [OPT("A"), OPT("B")]}], 110),
            ask_result("c1", " · 定? → A", 120),
            tool_call("t2", "Write", 130),  # 决策之后的工具，不应进 evidence
        ]
        d = tm.project(Path(make_jsonl(rows)), tail_intents=6)
        ev = d["decisions"][0]["evidence"]
        names = [e["name"] for e in ev]
        self.assertIn("Bash", names)
        self.assertNotIn("Write", names)

    def test_view_boundary_tail(self):
        """8 个意图轮、tail=3 → 前 5 轮决策掉出，后 3 轮视野内。"""
        rows = []
        ts = 100
        for i in range(8):
            rows.append(msg_user("问题%d" % i, ts))
            cid = "c%d" % i
            rows.append(ask(cid, [{"question": "定%d?" % i, "header": "h",
                                   "options": [OPT("A"), OPT("B")]}], ts + 5))
            rows.append(ask_result(cid, " · 定%d? → A" % i, ts + 8))
            ts += 20
        d = tm.project(Path(make_jsonl(rows)), tail_intents=3)
        self.assertEqual(d["stats"]["inViewFrom"], 6)
        inview = [x["seq"] for x in d["decisions"] if x["inView"]]
        outview = [x["seq"] for x in d["decisions"] if not x["inView"]]
        self.assertEqual(len(inview), 3)
        self.assertEqual(len(outview), 5)

    def test_stats_counts(self):
        rows = [
            msg_user("a", 100),
            ask("c1", [{"question": "q1?", "header": "h", "options": [OPT("A"), OPT("B"), OPT("C")]}], 110),
            ask_result("c1", " · q1? → A", 120),
        ]
        d = tm.project(Path(make_jsonl(rows)), tail_intents=6)
        self.assertEqual(d["stats"]["decisions"], 1)
        self.assertEqual(d["stats"]["roadsTaken"], 1)
        self.assertEqual(d["stats"]["roadsNotTaken"], 2)

    def test_no_decisions_is_ok(self):
        rows = [msg_user("只是聊天", 100)]
        d = tm.project(Path(make_jsonl(rows)), tail_intents=6)
        self.assertEqual(d["decisions"], [])
        self.assertEqual(d["stats"]["decisions"], 0)


if __name__ == "__main__":
    unittest.main(verbosity=2)
