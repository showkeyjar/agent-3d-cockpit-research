#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
profiles.py — progress-core@1 的判据域 / profile 扩展注册表。

设计目的（P1 内核收敛）：
  过去同一个判据在三处并行演进：本仓库 core.js ↔ thinking_map_core.py（已被
  test_consistency.py 锁死）、ICE 自己复制改造的 ice/progress.py、以及 ICE
  cockpit_bridge.py 动态加载本仓库单文件的第三条链。本模块把「差异」显式登记为
  profile，**共有判据一律调用单一真相源 thinking_map_core.py**，不再复制整套审计。

三个判据域（不可混用）：
  - execution-ledger   : 原型 LLM 执行链（source ∈ llm/fast/local/offline），与 Node core.js 逐字段一致。
  - conversation-stream: 宿主真实对话流（source ∈ user/tool/assistant），工具成功执行=P1 硬证据，
                         不套 llm 四态判据，verdict=not_applicable 而非伪造 pass。
  - ice                : ICE 事件账本；在 base 之上以 5 条覆盖 + 8 条扩展 + 1 条共有复用
                         表达差异，verdict/findings 顺序逐字对齐 ice/progress.py::audit_progress。

纪律：只读投影；P4 与用户收益一律【真人】待验。
"""
from __future__ import annotations

import copy
from typing import Any, Callable

PROFILES: dict[str, dict[str, Any]] = {
    "execution-ledger": {
        "domain": "execution-ledger",
        "sources": ("llm", "local", "fast", "offline"),
        "extends": "none",
        "description": "原型 LLM 执行链；单一真相源，与 dsh-plugin/lib/core.js 逐字段一致。",
    },
    "conversation-stream": {
        "domain": "conversation-stream",
        "sources": ("user", "tool", "assistant"),
        "extends": "none",
        "description": "宿主会话日志投影；工具成功执行=P1 硬证据，不冒充 llm，不做假进度判定。",
    },
    "ice": {
        "domain": "ice",
        "sources": ("llm", "tool", "local", "fast", "offline"),
        "extends": "execution-ledger",
        "description": "ICE 事件账本；5 条规则覆盖 + 8 条 ICE 特有扩展，对齐 ice/progress.py。",
    },
}

# ICE 相对 base 覆盖的 5 条共有规则（条件/文案不同，由 ICE 声明实现）
ICE_OVERRIDDEN_CODES = (
    "P3_NO_TRACE_ID",
    "P2_MISSING_OUTPUT",
    "FAKE_PROGRESS",
    "P2_NO_INPUT_DATA",
    "UNKNOWN_SOURCE",
)

# ICE 特有 8 条扩展规则：声明式登记，供测试与 ICE 迁移核对
ICE_EXTENSION_RULES: dict[str, dict[str, str]] = {
    "P1_NO_EXECUTION_EVIDENCE": {
        "severity": "fail",
        "trigger": "status=done 且无成功推理回执/成功工具执行（ack 缺失）",
    },
    "P2_DEFAULTED_ACCEPTANCE": {
        "severity": "warn",
        "trigger": "status=done 且 acceptance=defaulted（默认验收，不可当能力画像样本）",
    },
    "P2_UNVERIFIED_DONE": {
        "severity": "fail",
        "trigger": "status=done 且非 defaulted 但 verified 未通过",
    },
    "P2_STRUCTURE_ONLY": {
        "severity": "warn",
        "trigger": "status=done 且验收全靠 reason_tier 结构门禁",
    },
    "P3_CLARIFICATION_SKIPPED": {
        "severity": "fail",
        "trigger": "触发过信号冲突（reason_card_required）却最终 done",
    },
    "P3_RISK_FLOOR_BYPASS": {
        "severity": "fail",
        "trigger": "route=L0 且 risk=high 且 reason_codes 含 risk_floor（历史账本缺陷）",
    },
    "P3_TIER_ON_L0": {
        "severity": "warn",
        "trigger": "L0 带推理档位（旧记录可能无法 resume）",
    },
    "P3_BLOCKED_CLAIMED_DONE": {
        "severity": "fail",
        "trigger": "blocked_reason=cloud_unavailable 却记为 done",
    },
}

ICE_NOTES = [
    "本审计只判 P1/P2/P3 的可判定部分；P4 可感知性无法从账本判定，属【真人】待验。",
    "账本没有输出正文；有凭据只说明'证据链在账本里'，不等于用户感到进展。",
    "测试通过 / 账本有记录 ≠ 假设成立，不得据本结果宣布假设成立。",
]

ICE_HORIZON_NOTE = "按任务在账本中的顺序位置推算；ICE 尚无跨任务语义摘要，掉出不等于真实遗忘。"


def _obj(v: Any) -> dict:
    return v if isinstance(v, dict) else {}


def _ice_seq(t: dict) -> Any:
    raw = t.get("seq")
    return raw if isinstance(raw, int) and not isinstance(raw, bool) else "?"


def _ice_is_real_turn(t: Any, base: Any) -> bool:
    return bool(base.is_real_turn(t) and _obj(t).get("ack"))


def _ice_seq_le(a: Any, b: Any) -> bool:
    av, bv = _obj(a).get("seq"), _obj(b).get("seq")
    if not isinstance(av, int) or not isinstance(bv, int) or isinstance(av, bool) or isinstance(bv, bool):
        return False
    return av <= bv


def _ice_digest_horizon(turns_input: Any, base: Any, *, tail: int | None = None) -> dict:
    """ICE profile 的视野边界：与 base 同算法，但真实轮额外要求 ack，并附 ICE 说明。"""
    turns = turns_input if isinstance(turns_input, list) else []
    tail = base.TAIL if tail is None else tail

    def kept_through(idx: int) -> list:
        real = [t for t in turns[: idx + 1] if isinstance(t, dict) and _ice_is_real_turn(t, base)]
        return [t.get("seq") for t in real[-tail:]]

    real = [t for t in turns if isinstance(t, dict) and _ice_is_real_turn(t, base)]
    kept_now = [t.get("seq") for t in real[-tail:]]
    kept = set(kept_now)
    dropped = []
    for t in real:
        if t.get("seq") in kept:
            continue
        from_seq = None
        for i, later in enumerate(turns):
            if _ice_seq_le(later, t):
                continue
            if t.get("seq") not in kept_through(i):
                from_seq = later.get("seq")
                break
        dropped.append({"seq": t.get("seq"), "from_seq": from_seq})
    return {
        "kept_seqs": kept_now,
        "dropped": dropped,
        "non_real_seqs": [
            t.get("seq") if t.get("seq") is not None else None
            for t in turns if isinstance(t, dict) and not _ice_is_real_turn(t, base)
        ],
        "tail": tail,
        "note": ICE_HORIZON_NOTE,
    }


def _ice_rule(code: str, t: dict, seq: Any) -> dict | None:
    """单条 ICE 覆盖/扩展规则；命中返回 finding，否则 None。"""
    status = t.get("status")
    add: Callable[[str, str], dict] = lambda sev, ev: {"code": code, "severity": sev, "evidence": ev}

    if code == "P3_NO_TRACE_ID":
        return None if t.get("task_id") else add("warn", f"第{seq}轮没有 task_id，无法定位是哪一步带来的改变")
    if status != "done" and code not in (
        "P3_RISK_FLOOR_BYPASS", "P3_TIER_ON_L0", "P3_BLOCKED_CLAIMED_DONE"
    ):
        return None
    if code == "P2_MISSING_OUTPUT" and status == "done" and not t.get("has_output"):
        return add("fail", f"第{seq}轮 status=done 但没有产出凭据（{t.get('output_basis')}）")
    if code == "P1_NO_EXECUTION_EVIDENCE" and status == "done" and not t.get("ack"):
        return add("fail", f"第{seq}轮声称完成，但既无成功推理回执也无成功工具执行")
    if (code == "FAKE_PROGRESS" and status == "done" and t.get("source") == "llm"
            and t.get("has_output") and not t.get("token_count") and not t.get("ack")):
        return add("fail", f"第{seq}轮声称完成，但既无 execute_ack 也无真实 token 流")
    if code == "P2_DEFAULTED_ACCEPTANCE" and status == "done" and t.get("acceptance") == "defaulted":
        return add("warn", f"第{seq}轮只有默认验收（输出非空），不得当作已验收经验或能力画像样本")
    if (code == "P2_UNVERIFIED_DONE" and status == "done"
            and t.get("acceptance") != "defaulted" and not t.get("verified")):
        return add("fail", f"第{seq}轮显式验收未通过却记为 done")
    if code == "P2_STRUCTURE_ONLY" and status == "done" and t.get("structure_only"):
        return add("warn", f"第{seq}轮验收全靠 reason_tier 结构门禁；形式合规不等于结论正确")
    if (code == "P2_NO_INPUT_DATA" and status == "done"
            and t.get("question_kind") in ("analysis", "data_analysis")
            and t.get("has_input_data") is False):
        return add("fail", f"第{seq}轮是数据分析但无输入数据，P2 不成立")
    if (code == "UNKNOWN_SOURCE" and status == "done"
            and t.get("source") not in ("llm", "tool", "local", "fast", "offline")):
        return add("warn", f"第{seq}轮来源 {t.get('source')} 不在已知来源内，凭据不可核对")
    if code == "P3_CLARIFICATION_SKIPPED" and status == "done" and t.get("reason_card_required"):
        return add("fail", f"第{seq}轮触发过信号冲突却最终 done，需人工核对")
    reason_codes = [str(c) for c in (t.get("reason_codes") or [])]
    if (code == "P3_RISK_FLOOR_BYPASS" and str(t.get("route")) == "L0"
            and str(t.get("risk")) == "high" and "risk_floor" in reason_codes):
        return add("fail", f"第{seq}轮 risk=high 且带 risk_floor，却落 L0；安全标签与事实相反（历史账本缺陷）")
    if code == "P3_TIER_ON_L0" and t.get("tier_on_l0"):
        return add("warn", f"第{seq}轮 L0 带推理档位；旧记录可能无法 resume（历史账本缺陷）")
    if (code == "P3_BLOCKED_CLAIMED_DONE" and t.get("blocked_reason") == "cloud_unavailable"
            and str(status) == "done"):
        return add("fail", f"第{seq}轮标记云端不可用却记为 done")
    return None


# ICE 每轮 findings 的生成顺序（与 ice/progress.py::audit_progress 逐条对齐）
_ICE_ORDER = (
    "P3_NO_TRACE_ID",
    "P2_MISSING_OUTPUT", "P1_NO_EXECUTION_EVIDENCE", "FAKE_PROGRESS",
    "P2_DEFAULTED_ACCEPTANCE", "P2_UNVERIFIED_DONE", "P2_STRUCTURE_ONLY",
    "P2_NO_INPUT_DATA", "UNKNOWN_SOURCE",
    "INTERRUPTED_CLAIMED_DONE", "P3_CLARIFICATION_SKIPPED",
    "P3_RISK_FLOOR_BYPASS", "P3_TIER_ON_L0", "P3_BLOCKED_CLAIMED_DONE",
)
# 直接复用 base 判据（文案与条件由单一真相源负责）的 1 条；
# ICE 账本不含 decorative / synthesized / clarify 字段，故不套用 base 的另 3 条规则。
_SHARED_WITH_BASE = ("INTERRUPTED_CLAIMED_DONE",)


def _ice_audit_progress(trace_input: Any, base: Any) -> dict:
    trace = trace_input if isinstance(trace_input, list) else []
    base_result = base.audit_progress(trace)
    by_code: dict[str, list[dict]] = {}
    for f in base_result["findings"]:
        by_code.setdefault(f["code"], []).append(copy.deepcopy(f))

    def take_base(code: str, seq: Any) -> dict | None:
        """按轮次匹配 base finding，保证 ICE findings 顺序与证据文案不漂移。"""
        arr = by_code.get(code) or []
        prefix = f"第{seq}轮"
        for i, f in enumerate(arr):
            if f["evidence"].startswith(prefix):
                return arr.pop(i)
        return None

    findings: list[dict] = []
    for item in trace:
        if not isinstance(item, dict):
            continue
        seq = _ice_seq(item)
        for code in _ICE_ORDER:
            if code in _SHARED_WITH_BASE:
                f = take_base(code, seq) or (
                    {"code": code, "severity": "fail", "evidence": f"第{seq}轮已中断却声称完成"}
                    if code == "INTERRUPTED_CLAIMED_DONE"
                    and item.get("status") == "interrupted" and item.get("claimed_completed")
                    else None
                )
                if f:
                    findings.append(f)
            else:
                f = _ice_rule(code, item, seq)
                if f:
                    findings.append(f)
    fails = sum(1 for f in findings if f["severity"] == "fail")
    warns = sum(1 for f in findings if f["severity"] == "warn")
    return {
        "ok": True,
        "verdict": "fail" if fails else ("partial" if warns else "pass"),
        "findings": findings,
        "summary": {
            "turns": len(trace),
            "real_turns": sum(1 for t in trace if isinstance(t, dict) and _ice_is_real_turn(t, base)),
            "fail": fails,
            "warn": warns,
            "info": sum(1 for f in findings if f["severity"] == "info"),
        },
        "notes": list(ICE_NOTES),
    }


def _conversation_stream_audit(trace_input: Any) -> dict:
    """宿主对话流：诚实标不可判定，绝不套用 llm 四态判据制造假 finding。"""
    trace = trace_input if isinstance(trace_input, list) else []
    return {
        "ok": True,
        "domain": "conversation-stream",
        "verdict": "not_applicable",
        "findings": [],
        "summary": {"turns": len(trace), "real_turns": 0, "fail": 0, "warn": 0, "info": 0},
        "notes": [
            "宿主对话流 source ∈ {user, tool, assistant}，不冒充 llm 执行链，故不适用 P1–P4 假进度判据。",
            "工具成功执行（带工具名/参数/结果/时间戳）= P1 硬证据；用户提问不是执行证据。",
            "本报告只证明信息在日志里，P4 可感知性与用户收益属【真人】待验。",
        ],
    }


def is_real_turn_profile(t: Any, profile: str, base: Any) -> bool:
    if profile == "ice":
        return _ice_is_real_turn(t, base)
    if profile == "conversation-stream":
        return False
    return base.is_real_turn(t)


def _conversation_stream_digest_horizon(turns_input: Any, *, tail: int | None = None) -> dict:
    """宿主对话流的视野边界：按意图轮 seq 计，不套 llm 真实轮判据。"""
    turns = [t for t in (turns_input if isinstance(turns_input, list) else []) if isinstance(t, dict)]
    window = tail if tail is not None else 6
    real = [t for t in turns if t.get("seq") is not None]
    kept_now = [t.get("seq") for t in real[-window:]]
    kept = set(kept_now)

    def kept_through(idx: int) -> list:
        return [t.get("seq") for t in real[: idx + 1][-window:]]

    dropped = []
    for t in real:
        if t.get("seq") in kept:
            continue
        from_seq = None
        for i, later in enumerate(turns):
            if later.get("seq") is None or later["seq"] <= t["seq"]:
                continue
            if t.get("seq") not in kept_through(i):
                from_seq = later.get("seq")
                break
        dropped.append({"seq": t.get("seq"), "from_seq": from_seq})
    return {
        "kept_seqs": kept_now,
        "dropped": dropped,
        "non_real_seqs": [t.get("seq") for t in turns if t.get("seq") is None],
        "tail": window,
        "note": "视野按宿主真实意图轮 seq 计算（tail=%d），不是 llm 执行轮；掉出不等于模型真忘了。" % window,
    }


def digest_horizon_profile(turns_input: Any, profile: str, base: Any, *, tail: int | None = None) -> dict:
    if profile == "ice":
        return _ice_digest_horizon(turns_input, base, tail=tail)
    if profile == "conversation-stream":
        return _conversation_stream_digest_horizon(turns_input, tail=tail)
    return base.digest_horizon(turns_input)


def audit_progress_profile(trace_input: Any, profile: str, base: Any) -> dict:
    if profile == "ice":
        return _ice_audit_progress(trace_input, base)
    if profile == "conversation-stream":
        return _conversation_stream_audit(trace_input)
    return base.audit_progress(trace_input)


def require_profile(profile: str) -> str:
    if profile not in PROFILES:
        raise ValueError(f"未知判据 profile：{profile}；可选 {sorted(PROFILES)}")
    return profile
