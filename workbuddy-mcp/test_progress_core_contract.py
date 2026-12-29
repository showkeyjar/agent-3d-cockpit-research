#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
test_progress_core_contract.py — 三端一致性锁（Node core.js ↔ Python 单一真相源 ↔ ICE profile）。

P1 内核收敛的回归护栏：
  1. CONTRACT / CORE_VERSION 三端一致，防版本漂移；
  2. execution-ledger profile 与单一真相源逐字段相等（不因引入门面改变旧行为）；
  3. conversation-stream 域诚实返回 not_applicable，绝不套 llm 四态制造假 finding；
  4. ICE profile 的 5 条覆盖 + 8 条扩展 + 1 条共有，与 ice/progress.py 逐字段（含顺序、文案、
     severity、summary、notes）完全相等；digest_horizon 亦逐字段相等；
  5. ICE cockpit_bridge.load_core 按版本化契约加载 progress_core，而非绑定单文件。

运行：D:/tools/Python312/python.exe -m unittest -v test_progress_core_contract.py
"""
from __future__ import annotations

import json
import re
import sys
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
ICE_ROOT = ROOT.parent / "ICE"
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import progress_core  # noqa: E402
from thinking_map_core import audit_progress as base_audit, digest_horizon as base_horizon  # noqa: E402


def _ice_trace_cases() -> list[dict]:
    """覆盖 ICE 8 条扩展 + 5 条覆盖 + 1 条共有的确定性 trace。"""
    base = {
        "seq": 1, "task_id": "T-1", "status": "done", "source": "llm",
        "has_output": True, "ack": True, "token_count": 12, "verified": True,
        "acceptance": "explicit", "completion": "achieved",
        "output_basis": "inference.receipt.completion_tokens",
    }
    return [
        dict(base, seq=1),
        dict(base, seq=11, status="interrupted", claimed_completed=True),
        dict(base, seq=2, ack=False, token_count=0),
        dict(base, seq=3, acceptance="defaulted", verified=False, structure_only=True),
        dict(base, seq=4, verified=False),
        dict(base, seq=5, reason_card_required=True),
        dict(base, seq=6, route="L0", risk="high", reason_codes=["risk_floor"], tier_on_l0=True),
        dict(base, seq=7, blocked_reason="cloud_unavailable"),
        dict(base, seq=8, has_output=False, output_basis="none"),
        dict(base, seq=9, source="mystery"),
        dict(base, seq=10, question_kind="data_analysis", has_input_data=False),
        dict(base, seq=15, task_id=None),
        # 7 条干净真实轮，触发 tail=6 dropped 分支
        *[dict(base, seq=100 + i, task_id=f"T-{100 + i}") for i in range(7)],
    ]


class ProgressCoreContractTest(unittest.TestCase):
    def test_01_version_contract_three_way_parity(self):
        js = (ROOT / "dsh-plugin" / "lib" / "core.js").read_text(encoding="utf-8")
        self.assertIn("export const CONTRACT = 'progress-core@1';", js)
        self.assertIn("export const CORE_VERSION = '1.0.0';", js)
        self.assertEqual(progress_core.CONTRACT, "progress-core@1")
        self.assertEqual(progress_core.CORE_VERSION, "1.0.0")
        self.assertEqual(progress_core.BASE.CONTRACT, progress_core.CONTRACT)
        self.assertEqual(progress_core.BASE.CORE_VERSION, progress_core.CORE_VERSION)
        self.assertEqual(progress_core.core_contract()["tail"], 6)

    def test_02_execution_ledger_matches_base(self):
        fixture = json.loads((HERE / "fixtures" / "thinking.json").read_text(encoding="utf-8"))
        turns, trace = fixture["turns"], fixture["trace"]
        self.assertEqual(progress_core.audit_progress(trace, "execution-ledger"), base_audit(trace))
        self.assertEqual(progress_core.digest_horizon(turns, "execution-ledger"), base_horizon(turns))
        self.assertTrue(progress_core.is_real_turn(turns[2], "execution-ledger"))

    def test_03_conversation_stream_is_honest(self):
        trace = [{"seq": 1, "source": "tool", "kind": "tool", "status": "done"}]
        r = progress_core.audit_progress(trace, "conversation-stream")
        self.assertEqual(r["verdict"], "not_applicable")
        self.assertEqual(r["findings"], [])
        self.assertIn("不冒充 llm", "".join(r["notes"]))
        self.assertFalse(progress_core.is_real_turn(trace[0], "conversation-stream"))

    def test_04_ice_profile_extension_registry(self):
        self.assertEqual(len(progress_core.ICE_EXTENSION_RULES), 8)
        self.assertEqual(len(progress_core.ICE_OVERRIDDEN_CODES), 5)
        self.assertEqual(set(progress_core.PROFILES), {"execution-ledger", "conversation-stream", "ice"})
        with self.assertRaises(ValueError):
            progress_core.audit_progress([], "unknown-profile")

    @unittest.skipUnless((ICE_ROOT / "ice" / "progress.py").is_file(), "ICE 仓库不在同级目录")
    def test_05_ice_profile_audit_parity(self):
        sys.path.insert(0, str(ICE_ROOT))
        from ice import progress as ice_p

        cases = _ice_trace_cases()
        self.assertEqual(
            progress_core.audit_progress(cases, "ice"),
            ice_p.audit_progress(cases),
            "ICE profile 审计必须与 ice/progress.py 逐字段、逐条顺序一致",
        )

    @unittest.skipUnless((ICE_ROOT / "ice" / "progress.py").is_file(), "ICE 仓库不在同级目录")
    def test_06_ice_profile_horizon_parity(self):
        sys.path.insert(0, str(ICE_ROOT))
        from ice import progress as ice_p

        cases = _ice_trace_cases()
        self.assertEqual(
            progress_core.digest_horizon(cases, "ice"),
            ice_p.digest_horizon(cases),
            "ICE profile 视野必须与 ice/progress.py 逐字段一致",
        )

    @unittest.skipUnless((ICE_ROOT / "ice" / "progress.py").is_file(), "ICE 仓库不在同级目录")
    def test_07_ice_extension_codes_cover_source(self):
        src = (ICE_ROOT / "ice" / "progress.py").read_text(encoding="utf-8")
        codes_in_ice = set(re.findall(r'"([A-Z][A-Z0-9_]{4,})"', src))
        declared = set(progress_core.ICE_EXTENSION_RULES) | set(progress_core.ICE_OVERRIDDEN_CODES) | {
            "INTERRUPTED_CLAIMED_DONE", "DEMO_RUN", "SYNTHESIZED_NOT_FIRSTHAND", "CLARIFY_WITH_OUTPUT",
        }
        self.assertTrue(declared.issuperset(codes_in_ice & {
            "FAKE_PROGRESS", "P1_NO_EXECUTION_EVIDENCE", "P2_DEFAULTED_ACCEPTANCE",
            "P2_MISSING_OUTPUT", "P2_NO_INPUT_DATA", "P2_STRUCTURE_ONLY", "P2_UNVERIFIED_DONE",
            "P3_BLOCKED_CLAIMED_DONE", "P3_CLARIFICATION_SKIPPED", "P3_NO_TRACE_ID",
            "P3_RISK_FLOOR_BYPASS", "P3_TIER_ON_L0", "UNKNOWN_SOURCE", "INTERRUPTED_CLAIMED_DONE",
        }))

    @unittest.skipUnless((ICE_ROOT / "ice" / "cockpit_bridge.py").is_file(), "ICE 仓库不在同级目录")
    def test_08_ice_bridge_loads_versioned_contract(self):
        sys.path.insert(0, str(ICE_ROOT))
        from ice import cockpit_bridge

        module, path = cockpit_bridge.load_core(ROOT)
        self.assertEqual(path.name, "__init__.py")
        self.assertIn("progress_core", path.parts)
        self.assertEqual(module.CONTRACT, cockpit_bridge.CORE_CONTRACT)
        self.assertTrue(hasattr(module, "audit_progress") and hasattr(module, "digest_horizon"))
        self.assertEqual(module.audit_progress(_ice_trace_cases()), base_audit(_ice_trace_cases()))

        with self.assertRaises(cockpit_bridge.CockpitError):
            cockpit_bridge.load_core(HERE / "fixtures")


if __name__ == "__main__":
    unittest.main(verbosity=2)
