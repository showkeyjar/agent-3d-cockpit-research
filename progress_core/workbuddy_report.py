#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
WorkBuddy 会话 → progress-report@1 统一投影（只读，纯 stdlib）。

被三处复用，确保「同一会话、同一决策数/掉出数」：
  - MCP session_report_auto（宿主内默认摘要）
  - 3D 后端 GET /api/progress-report/{name}（常驻独立窗口 / ?report=1）
  - Node/DSH 侧的一致性回归对照

不套用原型 execution-ledger 的 llm 四态判据：真实会话 source=user/tool/assistant，
audit 用 conversation-stream 域诚实返回 not_applicable，工具成功执行作为 P1 硬证据记账。
"""
from __future__ import annotations

import sys
from pathlib import Path
from typing import Any

_HERE = Path(__file__).resolve().parent

from .report import build_report, render_summary_md
from .profiles import audit_progress_profile, digest_horizon_profile


def build_report_from_projections(
    tm: dict[str, Any],
    stream: dict[str, Any],
    *,
    source: str,
    session_file: str,
    tail_intents: int = 6,
) -> dict[str, Any]:
    """由 thought_map.project 与 session_stream.project 的既有输出组装统一载荷。"""
    topics = tm.get("topics") or []
    runs = stream.get("runs") or []
    horizon = digest_horizon_profile(topics, "conversation-stream", None, tail=tail_intents)
    audit = audit_progress_profile(runs, "conversation-stream", None)
    evidence = [
        {
            "seq": r.get("seq"),
            "kind": r.get("kind"),
            "source": (r.get("exec") or {}).get("source"),
            "ok": (r.get("exec") or {}).get("ok"),
            "context": str(r.get("context") or ""),
            "ts": r.get("ts"),
        }
        for r in runs if r.get("kind") == "tool"
    ]
    return build_report(
        "conversation-stream",
        audit=audit,
        horizon=horizon,
        decisions=tm.get("decisions") or [],
        evidence=evidence,
        runs=runs,
        provenance={
            "host": "workbuddy",
            "source": source,
            "session_file": session_file,
            "contract": "progress-core@1",
            "core_version": "1.0.0",
            "note": "与 3D ?report=1 / ICE 控制台消费同一 progress-report@1 载荷；工具成功执行=P1 硬证据，不冒充 llm。",
        },
    )


def build_workbuddy_report(
    session_id: str = "auto",
    tail_intents: int = 6,
    tools_per_intent: int = 4,
    projects_dir: str | None = None,
    project_slug: str = "d-code-ai-agent-3d-cockpit-research",
) -> dict[str, Any]:
    """只读当前 WorkBuddy 会话 jsonl，产出统一载荷与摘要。"""
    backend_dir = _HERE.parent / "prototype" / "backend"
    if str(backend_dir) not in sys.path:
        sys.path.insert(0, str(backend_dir))
    import session_stream  # noqa: PLC0415
    import thought_map  # noqa: PLC0415

    kwargs = {"project_slug": project_slug}
    if projects_dir:
        kwargs["projects_dir"] = projects_dir
    path = thought_map.resolve_session_path(session_id, **kwargs)
    tm = thought_map.project(path, tail_intents=tail_intents)
    stream = session_stream.project(
        path,
        project_slug=project_slug,
        tail_intents=tail_intents,
        tools_per_intent=tools_per_intent,
    )
    report = build_report_from_projections(
        tm, stream, source=path.name, session_file=str(path), tail_intents=tail_intents,
    )
    return {
        "ok": True,
        "session": session_id,
        "sessionFile": path.stem,
        "report": report,
        "markdown": render_summary_md(report),
        "stats": tm.get("stats") or {},
    }
