#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
progress-report@1 三处消费方一致性锁（P3）。

锁死：
  1. schema 契约字段集合与常量；
  2. Node（dsh-plugin/lib/report-contract.js）↔ Python（progress_core/report.py）
     在同一 fixture 上 build_report / render_summary_md 逐字段、逐字相等；
  3. MCP session_report_auto 与 3D 后端 /api/progress-report 同源同计数
     （决策数、未选之路数、视野内、掉出数）；
  4. conversation-stream 视野窗口真实产生 dropped，并反映到 summary；
  5. ICE cockpit_bridge.report / task_runs / progress_report 的 progress_report@1
     与其 audit / horizon / runs 逐字段同源。

证据边界：全绿只证明装置层计数一致，不证明用户感到进展（H1-H4 仍【真人】待验）。
"""
from __future__ import annotations

import asyncio
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
ICE_ROOT = ROOT.parent / "ICE"
for p in (str(ROOT), str(HERE)):
    if p not in sys.path:
        sys.path.insert(0, p)

import progress_core  # noqa: E402
from progress_core.report import build_report, render_summary_md, derive_summary  # noqa: E402
from progress_core.workbuddy_report import build_workbuddy_report  # noqa: E402
from conversation_adapter import build_auto_report  # noqa: E402
from thinking_map_mcp_server import session_report_auto  # noqa: E402

NODE = Path("C:/Users/smith/.dsh/dsh-runtimes/dsh-next-primary-runtime/dependencies/node/bin/node.exe")
NODE_JS = ROOT / "dsh-plugin" / "lib" / "report-contract.js"
SCHEMA = ROOT / "contracts" / "progress-report@1.schema.json"


def _fixture() -> dict:
    return {
        "profile": "conversation-stream",
        "audit": {
            "ok": True, "verdict": "not_applicable", "findings": [],
            "summary": {"turns": 8, "real_turns": 0, "fail": 0, "warn": 0, "info": 0},
            "notes": ["宿主对话流不冒充 llm 执行链。"],
        },
        "horizon": {
            "kept_seqs": [4, 5, 6], "dropped": [{"seq": 1, "from_seq": 4}, {"seq": 2, "from_seq": 5}],
            "non_real_seqs": [], "tail": 3, "note": "意图轮视野",
        },
        "decisions": [
            {
                "seq": 1, "round": 2, "inView": False, "question": "选哪条路？", "header": "方向",
                "options": [
                    {"label": "A 轻量插件", "description": "低侵入", "chosen": True},
                    {"label": "B 独立服务", "description": "重运行时", "chosen": False},
                    {"label": "C 全量重写", "description": "彻底", "chosen": False},
                ],
                "chosen": ["A 轻量插件"], "rejected": ["B 独立服务", "C 全量重写"],
                "freeText": "", "choiceKnown": True, "evidence": [{"name": "Bash", "ok": True}],
            },
            {
                "seq": 2, "round": 5, "inView": True, "question": "下一步？", "header": "推进",
                "options": [
                    {"label": "P3 协议收敛", "description": "统一载荷", "chosen": True},
                    {"label": "暂停", "description": "不改动", "chosen": False},
                ],
                "chosen": ["P3 协议收敛"], "rejected": ["暂停"],
                "freeText": "", "choiceKnown": True, "evidence": [],
            },
        ],
        "evidence": [{"seq": 1, "kind": "tool", "source": "tool", "ok": True, "context": "Bash"}],
        "runs": [{"seq": 1, "kind": "intent"}],
        "provenance": {"host": "workbuddy", "source": "fixture.jsonl"},
    }


class ProgressReportContractTest(unittest.TestCase):
    def test_01_schema_fields_and_constants(self):
        schema = json.loads(SCHEMA.read_text(encoding="utf-8"))
        self.assertEqual(schema["properties"]["schema"]["const"], "progress-report@1")
        self.assertEqual(progress_core.REPORT_SCHEMA, "progress-report@1")
        f = _fixture()
        r = build_report(f.pop("profile"), **f)
        self.assertTrue(set(schema["required"]).issubset(set(r)))
        self.assertTrue(set(r).issubset(set(schema["properties"])))
        self.assertEqual(set(r["summary"]), set(schema["properties"]["summary"]["required"]))
        self.assertEqual(r["summary"]["decisions"], 2)
        self.assertEqual(r["summary"]["unselected_paths"], 3)
        self.assertEqual(r["summary"]["kept"], 3)
        self.assertEqual(r["summary"]["dropped"], 2)
        self.assertEqual(r["unselected_paths"][0]["description"], "重运行时")

    def test_02_node_python_build_and_markdown_parity(self):
        f = _fixture()
        ours = build_report(f["profile"], **{k: v for k, v in f.items() if k != "profile"})
        py_md = render_summary_md(ours)
        with tempfile.TemporaryDirectory() as td:
            inp = Path(td) / "fixture.json"
            out = Path(td) / "node.json"
            inp.write_text(json.dumps(f, ensure_ascii=False), encoding="utf-8")
            script = (
                "import fs from 'node:fs';"
                f"import {{ buildReport, renderSummaryMd }} from '{NODE_JS.as_uri()}';"
                f"const f = JSON.parse(fs.readFileSync('{inp.as_posix()}','utf8'));"
                f"const r = buildReport(f.profile, f);"
                f"fs.writeFileSync('{out.as_posix()}', JSON.stringify({{ report:r, md:renderSummaryMd(r) }}, null, 2));"
            )
            subprocess.run([str(NODE), "--input-type=module", "-e", script], check=True, capture_output=True)
            data = json.loads(out.read_text(encoding="utf-8"))
        self.assertEqual(data["report"], ours, "Node ↔ Python progress-report@1 载荷必须逐字段相等")
        self.assertEqual(data["md"], py_md, "Node ↔ Python 摘要必须逐字相等")

    def test_03_mcp_and_3d_backend_single_projection(self):
        auto = build_auto_report("auto")
        unified = build_workbuddy_report("auto")
        self.assertEqual(auto["progress_report"], unified["report"])
        self.assertEqual(auto["progress_report"]["schema"], "progress-report@1")
        self.assertEqual(
            auto["structured"]["counts"]["tool_ok"],
            sum(1 for e in auto["progress_report"]["evidence"] if e.get("ok")),
        )
        md = asyncio.run(session_report_auto("auto"))
        self.assertTrue(md.startswith(render_summary_md(unified["report"])))

    def test_04_conversation_stream_horizon_dropped_in_summary(self):
        topics = [{"seq": i, "text": "第%d轮" % i} for i in range(1, 10)]
        from progress_core import digest_horizon, audit_progress
        h = digest_horizon(topics, "conversation-stream", tail=6)
        a = audit_progress([], "conversation-stream")
        self.assertEqual(h["kept_seqs"], [4, 5, 6, 7, 8, 9])
        self.assertEqual(len(h["dropped"]), 3)
        r = build_report("conversation-stream", audit=a, horizon=h, decisions=[], provenance={"host": "test"})
        self.assertEqual(r["summary"]["kept"], 6)
        self.assertEqual(r["summary"]["dropped"], 3)
        self.assertEqual(derive_summary(r), r["summary"])

    @unittest.skipUnless((ICE_ROOT / "ice" / "cockpit_bridge.py").is_file(), "ICE 仓库不在同级目录")
    def test_05_ice_bridge_unified_payload(self):
        sys.path.insert(0, str(ICE_ROOT))
        from ice import cockpit_bridge as cb
        from ice.config import IceConfig
        if not (ICE_ROOT / "state" / "ice.db").is_file():
            self.skipTest("没有本地 ICE 账本")
        cfg = IceConfig.load(ICE_ROOT / "config" / "ice.json")
        rep = cb.report(cfg, project="ice", limit=5)
        u = rep["progress_report"]
        self.assertEqual(u["schema"], "progress-report@1")
        self.assertEqual(u["profile"], "ice")
        self.assertEqual(u["audit"], rep["audit"])
        self.assertEqual(u["horizon"], rep["horizon"])
        self.assertEqual(u["summary"]["decisions"], 0, "ICE 账本无候选树，不得编造决策")
        direct = cb.progress_report(cfg, project="ice", limit=5)
        self.assertEqual(direct, u)
        self.assertEqual(cb.progress_report_postmessage(u)["type"], "ice:progress-report")
        t = cb.task_runs(cfg, "T-20261207-4b92c9")
        self.assertEqual(t["progress_report"]["runs"], t["runs"])


if __name__ == "__main__":
    unittest.main(verbosity=2)
