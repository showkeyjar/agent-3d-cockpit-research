#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
stdio 冒烟测试：按 MCP 客户端握手顺序拉起真实进程，验证 WorkBuddy 能调用的完整链路。
  initialize → notifications/initialized → tools/list → tools/call

运行：D:/tools/Python312/python.exe workbuddy-mcp/test_stdio_smoke.py
"""

from __future__ import annotations

import json
import subprocess
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent
SERVER = ROOT / "thinking_map_mcp_server.py"
FIXTURE = ROOT / "fixtures" / "thinking.json"


class StdioSmokeTest(unittest.TestCase):
    def test_stdio_handshake_and_tool_call(self):
        proc = subprocess.Popen(
            [sys.executable, str(SERVER)],
            stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
            text=True, encoding="utf-8", cwd=str(ROOT),
        )
        try:
            def send(msg):
                proc.stdin.write(json.dumps(msg, ensure_ascii=False) + "\n")
                proc.stdin.flush()

            def recv():
                line = proc.stdout.readline()
                if not line:
                    err = proc.stderr.read() if proc.stderr else ""
                    raise AssertionError(f"server 提前退出，stderr={err}")
                return json.loads(line)

            send({
                "jsonrpc": "2.0", "id": 1, "method": "initialize",
                "params": {
                    "protocolVersion": "2025-06-18",
                    "capabilities": {},
                    "clientInfo": {"name": "thinking-map-smoke", "version": "1"},
                },
            })
            init = recv()
            self.assertIn("result", init, f"initialize 失败：{init}")
            self.assertEqual(init["result"]["serverInfo"]["name"], "thinking-map")

            send({"jsonrpc": "2.0", "method": "notifications/initialized"})

            send({"jsonrpc": "2.0", "id": 2, "method": "tools/list"})
            listing = recv()
            names = {t["name"] for t in listing["result"]["tools"]}
            self.assertEqual(names, {"session_report_auto", "session_report", "method_map",
                                     "thinking_map_build", "digest_horizon",
                                     "progress_audit", "ledger_persist"})

            turns = json.loads(FIXTURE.read_text(encoding="utf-8"))["turns"]
            send({
                "jsonrpc": "2.0", "id": 3, "method": "tools/call",
                "params": {
                    "name": "digest_horizon",
                    "arguments": {"turns_json": json.dumps(turns, ensure_ascii=False)},
                },
            })
            called = recv()
            text = called["result"]["content"][0]["text"]
            self.assertIn("视野内 seq：3, 4, 5, 6, 7, 8", text)
            self.assertIn("第1轮（第7轮起）", text)
            self.assertIn("【真人】待验", text)

            # 聚合入口：一次调用出全报告（默认 persist=false，不写盘）
            fixture = json.loads(FIXTURE.read_text(encoding="utf-8"))
            runs = fixture["runs"] if isinstance(fixture.get("runs"), list) else [
                {"seq": t["seq"], "status": t["status"], "context": "测试任务",
                 "exec": {"source": t["source"], "tokens": 40, "chain": ["output"]},
                 "output": "真实产出" if t.get("has_output") else "", "tasks": []}
                for t in turns
            ]
            send({
                "jsonrpc": "2.0", "id": 4, "method": "tools/call",
                "params": {
                    "name": "session_report",
                    "arguments": {
                        "runs_json": json.dumps({"runs": runs}, ensure_ascii=False),
                        "question": "冒烟测试任务",
                    },
                },
            })
            report = recv()
            rtext = report["result"]["content"][0]["text"]
            self.assertIn("# 会话全景报告", rtext)
            self.assertIn("## 一、进展真实性审计", rtext)
            self.assertIn("## 二、模型视野边界", rtext)
            self.assertIn("## 三、思考地图", rtext)
            self.assertIn("```mermaid", rtext)
            self.assertNotIn("## 账本已落盘", rtext)  # 默认不写盘

            # method-map@1 已并入 MCP：stdio 协议级验证，不依赖 8770 后端
            pi_runs = [{"seq": 1, "kind": "intent", "context": "分析原因，为什么用不起来"},
                       {"seq": 2, "kind": "tool", "context": "pytest"},
                       {"seq": 3, "kind": "intent", "context": "把思维工具谱系做成 MCP skill"}]
            send({
                "jsonrpc": "2.0", "id": 5, "method": "tools/call",
                "params": {
                    "name": "method_map",
                    "arguments": {"runs_json": json.dumps(pi_runs, ensure_ascii=False)},
                },
            })
            mm = recv()
            mmtext = mm["result"]["content"][0]["text"]
            self.assertIn("agent-3d-cockpit/method-map@1", mmtext)
            self.assertIn("## 阶段 × 思维工具谱系", mmtext)
            self.assertIn("## 你可能没留意的环节", mmtext)
            self.assertIn("【真人】待验", mmtext)
        finally:
            for stream in (proc.stdin, proc.stdout, proc.stderr):
                try:
                    if stream:
                        stream.close()
                except Exception:
                    pass
            proc.terminate()
            try:
                proc.wait(timeout=5)
            except subprocess.TimeoutExpired:
                proc.kill()


if __name__ == "__main__":
    unittest.main(verbosity=2)
