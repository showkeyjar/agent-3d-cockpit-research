#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
conversation_adapter.py — 宿主会话日志的零入参只读适配器（WorkBuddy 首发）。

为什么需要：
  thinking_map_mcp_server 原有的 5 个工具全部要求调用方传 `*_json` 字符串，
  而宿主并没有把自身账本交给工具的通道 —— 用户被迫手工倒数据，工具因此常年闲置。
  本模块复用 prototype/backend 里已验证的两个纯函数投影器（零 uvicorn / 零 Three.js），
  直接只读宿主的真实会话 jsonl，产出「决策骨架 + 阶段×思维工具谱系 +
  你可能没留意的环节 + 诚实 P1 证据统计」报告。

判据域隔离（不可回退）：
  `thinking_map_core.audit_progress()` 是为本项目原型的 LLM 执行链定义的，
  要求 source ∈ {llm, fast, local, offline}；真实宿主会话流的 source 是
  user / tool / assistant（v0.9.59 诚实边界：绝不冒充 llm）。
  因此**不得**把会话流直接喂给该审计器，否则会产生大量假 UNKNOWN_SOURCE / P2_MISSING_OUTPUT。
  本适配器用会话流专用口径：工具成功执行（带真实工具名/参数/结果/时间戳）= P1 硬证据，
  source 原样标注为 tool；用户提问不是执行证据；助手回答标 assistant，不冒充 llm。

只读保证：只 open(..., encoding='utf-8') 读；不写会话、不新增完成信号。
"""

from __future__ import annotations

import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

_ROOT = Path(__file__).resolve().parents[1]
_BACKEND_DIR = _ROOT / "prototype" / "backend"
for _p in (str(_ROOT), str(_BACKEND_DIR)):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import session_stream  # noqa: E402
import thought_map  # noqa: E402
from progress_core.method_map import project as project_method_map  # noqa: E402
from progress_core.workbuddy_report import build_report_from_projections  # noqa: E402


def _evidence_counts(runs: list[dict]) -> dict[str, int]:
    counts = {"intent": 0, "tool": 0, "tool_ok": 0, "tool_failed": 0, "answer": 0}
    for r in runs:
        kind = str(r.get("kind") or "")
        if kind in counts:
            counts[kind] += 1
        if kind == "tool":
            ex = r.get("exec") or {}
            if ex.get("ok"):
                counts["tool_ok"] += 1
            else:
                counts["tool_failed"] += 1
    return counts


def _format_decisions(tm: dict) -> list[str]:
    lines: list[str] = []
    decisions = tm.get("decisions") or []
    if not decisions:
        lines.append("- （本次窗口内没有 AskUserQuestion 决策；不编造候选或未选之路）")
        return lines
    for d in decisions:
        mark = "视野内" if d.get("inView") else "已掉出 tail=6"
        lines.append(
            f"### 决策 #{d['seq']}（意图轮 {d.get('round', '?')} · {mark}）"
        )
        lines.append(f"- 问题：{d.get('question', '')}")
        chosen = d.get("chosen") or []
        if d.get("freeText"):
            lines.append(f"- 自由输入：{d['freeText']}")
        elif chosen:
            lines.append("- 已选：" + "、".join(str(x) for x in chosen))
        else:
            lines.append("- 已选：未知（result 无法解析，不猜）")
        rejected = d.get("rejected") or []
        if rejected:
            lines.append("- 未选之路：" + "、".join(str(x) for x in rejected))
        ev = d.get("evidence") or []
        if ev:
            names = []
            for item in ev[:3]:
                name = str(item.get("name") or "tool")
                ok = "✓" if item.get("ok") else "✗"
                names.append(f"{name}{ok}")
            lines.append("- 决策前真实工具：" + "、".join(names))
        lines.append("")
    return lines


def format_method_map(mm: dict, stage_no: str = "", blind_no: str = "") -> list[str]:
    """把 method-map@1 转成可直接阅读的两节文本：阶段×工具谱系 + 没留意的环节。"""
    lines: list[str] = []
    stats = mm.get("stats") or {}
    lines.extend([
        f"## {stage_no}阶段 × 思维工具谱系",
        "",
        "- 意图轮 " + str(stats.get("intentRounds", 0))
        + " · 阶段 " + str(stats.get("stages", 0))
        + " · 工具谱系 " + str(len(mm.get("toolSpectrum") or []))
        + " · 当前阶段 #" + str(mm.get("activeStage", 0))
        + "（" + "、".join(mm.get("activeTools") or []) + "）",
        "",
    ])
    for s in mm.get("stages") or []:
        mark = "视野内" if s.get("inView") else "视野外"
        tools = s.get("tools") or []
        tool_names = "、".join(str(t.get("name", "")) for t in tools)
        text_seqs = sorted({seq for t in tools if t.get("evidenceKind") == "text"
                            for seq in (t.get("evidenceSeqs") or [])})
        cross = len(s.get("crossroads") or [])
        lines.append(
            f"### 阶段 #{s.get('index')} {s.get('name')}（第 {s.get('seqFrom')}–{s.get('seqTo')} 轮 · {mark}）"
        )
        lines.append("- 用到的思维工具：" + (tool_names or "（无确定性命中，不编造）"))
        lines.append("- 文本证据轮次：" + ("、".join(f"第 {k} 轮" for k in text_seqs[:6])
                                    if text_seqs else "仅工具调用证据"))
        lines.append("- 未选之路：" + str(cross) + " 条")
        if s.get("focusText"):
            lines.append("- 末轮原话：" + str(s["focusText"]))
        lines.append("")
    spectrum = mm.get("toolSpectrum") or []
    if spectrum:
        lines.append("工具谱系（跨阶段复用）：" + "、".join(
            f"{t.get('name')}（阶段 {'/'.join(str(x) for x in (t.get('stages') or []))}）"
            for t in spectrum
        ))
        lines.append("")

    lines.extend([f"## {blind_no}你可能没留意的环节", ""])
    blind = mm.get("blindSpots") or []
    if not blind:
        lines.append("- （本次窗口内没有可溯源的客观提醒；不编造）")
    for b in blind:
        lines.append(f"### {b.get('label', '')}：{b.get('title', '')}")
        lines.append("- " + str(b.get("hint", "")))
        lines.append("- 客观证据：" + str(b.get("evidence", "")))
        lines.append("")
    lines.append("> 只报告日志中客观存在的事实与证据，不判断你是否真的没留意，也不做价值判断。")
    lines.append("")
    return lines


def build_auto_report(
    session_id: str = "auto",
    tail_intents: int = 6,
    tools_per_intent: int = 4,
    projects_dir: str | None = None,
    project_slug: str = "d-code-ai-agent-3d-cockpit-research",
) -> dict[str, Any]:
    """从真实会话 jsonl 生成「决策骨架 + 阶段×工具谱系 + 没留意的环节 + P1 证据」只读报告。

    session_id='auto' 取该 slug 下最近修改的 .jsonl；也可传明确的文件名（不含 .jsonl），
    由 thought_map.resolve_session_path 白名单校验，杜绝目录穿越。
    """
    kwargs = {"project_slug": project_slug}
    if projects_dir:
        kwargs["projects_dir"] = projects_dir
    path = thought_map.resolve_session_path(session_id, **kwargs)

    tm = thought_map.project(path, tail_intents=tail_intents)
    mm = project_method_map(path, tail_intents=tail_intents)
    stream = session_stream.project(
        path,
        project_slug=project_slug,
        tail_intents=tail_intents,
        tools_per_intent=tools_per_intent,
    )
    counts = _evidence_counts(stream["runs"])
    stats = tm.get("stats") or {}
    today = datetime.now(timezone.utc).date().isoformat()

    head = [
        "# 宿主会话思考地图（自动只读投影） · " + today,
        "",
        "- 数据源：`" + path.name + "`（宿主自己写的真实会话日志，只读）",
        "- 意图轮 " + str(stats.get("intentRounds", 0))
        + " · 决策 " + str(stats.get("decisions", 0))
        + " · 已选 " + str(stats.get("roadsTaken", 0))
        + " · 未选之路 " + str(stats.get("roadsNotTaken", 0)),
        "- P1 硬证据（窗口内采样）：工具成功执行 " + str(counts["tool_ok"])
        + " 次 · 失败 " + str(counts["tool_failed"])
        + " 次（带真实工具名/参数/结果/时间戳，source=tool）",
        "- 视野：最近 tail=" + str(tm.get("tailIntents", tail_intents))
        + " 个意图轮；更早决策淡化，标「已掉出 tail=6」。",
        "",
        "## 一、决策骨架与未选之路",
        "",
        *_format_decisions(tm),
        *format_method_map(mm, stage_no="二、", blind_no="三、"),
        "## 四、意图主线",
        "",
    ]
    for topic in tm.get("topics") or []:
        mark = "视野内" if topic.get("inView") else "视野外"
        head.append(
            f"- {topic.get('seq')}. [{mark}] {topic.get('text', '')}"
            f" · 工具 {topic.get('toolCount', 0)} 次"
        )

    head.extend([
        "",
        "---",
        "",
        "## 诚实边界（不可回退）",
        "",
        "- 本流是宿主对话事件投影，source 为 user / tool / assistant，**不冒充 llm 执行链**；"
        "因此不套用原型 `audit_progress()` 的 llm 四态判据，避免误报假进度。",
        "- 决策与未选之路全部从真实 AskUserQuestion 事件与 result 解析；解析不到标未知，不编造。",
        "- 本报告只证明「信息在宿主日志里、投影算对了」，**不证明**用户感到进展或思考更好；"
        "P4 可感知性与用户收益属【真人】待验。",
    ])

    progress_report = build_report_from_projections(
        tm, stream, source=path.name, session_file=str(path), tail_intents=tail_intents,
    )
    return {
        "ok": True,
        "session_file": str(path),
        "markdown": "\n".join(head),
        "structured": {
            "stats": stats,
            "counts": counts,
            "decisions": tm.get("decisions") or [],
            "topics": tm.get("topics") or [],
            "method_map": mm,
            "tail_intents": tm.get("tailIntents", tail_intents),
        },
        "progress_report": progress_report,
    }
