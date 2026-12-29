#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
progress-report@1 — 三处消费方共用的统一只读载荷构造器。

设计约束（不可回退）：
  - 载荷契约见 contracts/progress-report@1.schema.json；
  - `decisions` 由宿主确定性投影提供，无候选树的宿主必须给 []，不得编造；
  - `unselected_paths` 与 `summary` 只能由本模块（及其 Node 镜像
    dsh-plugin/lib/report-contract.js）从同一份输入派生，禁止各消费方自行重算；
  - 三处消费方（宿主内摘要 / 常驻 3D 窗口 / ICE 控制台 iframe）共用同一载荷，
    因此「决策数、掉出数」天然一致；
  - 证据边界：本模块只证明信息在账本里、投影算对，P4 / H1-H4 属【真人】待验。
"""
from __future__ import annotations

from typing import Any

REPORT_SCHEMA = "progress-report@1"


def _int(value: Any, default: int = 0) -> int:
    try:
        return int(value)
    except (TypeError, ValueError):
        return default


def derive_unselected_paths(decisions: Any) -> list[dict[str, Any]]:
    """把 decisions[].rejected 展平成可比较的「未选之路」清单。"""
    out: list[dict[str, Any]] = []
    if not isinstance(decisions, list):
        return out
    for d in decisions:
        if not isinstance(d, dict):
            continue
        rejected = d.get("rejected")
        if not isinstance(rejected, list):
            continue
        options = d.get("options") if isinstance(d.get("options"), list) else []
        desc_by_label = {}
        for o in options:
            if isinstance(o, dict) and o.get("label") is not None:
                desc_by_label[str(o["label"])] = str(o.get("description") or "")
        for label in rejected:
            lab = str(label)
            out.append({
                "decision_seq": d.get("seq"),
                "round": d.get("round"),
                "question": str(d.get("question") or ""),
                "label": lab,
                "description": desc_by_label.get(lab, ""),
            })
    return out


def derive_summary(report: dict[str, Any]) -> dict[str, Any]:
    """唯一计数口径：任一消费方都不得重算决策数/掉出数。"""
    audit = report.get("audit") if isinstance(report.get("audit"), dict) else {}
    horizon = report.get("horizon") if isinstance(report.get("horizon"), dict) else {}
    audit_summary = audit.get("summary") if isinstance(audit.get("summary"), dict) else {}
    kept = horizon.get("kept_seqs")
    dropped = horizon.get("dropped")
    decisions = report.get("decisions")
    unselected = report.get("unselected_paths")
    runs = report.get("runs")
    return {
        "decisions": len(decisions) if isinstance(decisions, list) else 0,
        "unselected_paths": len(unselected) if isinstance(unselected, list) else 0,
        "kept": len(kept) if isinstance(kept, list) else 0,
        "dropped": len(dropped) if isinstance(dropped, list) else 0,
        "verdict": str(audit.get("verdict") or "unknown"),
        "fail": _int(audit_summary.get("fail")),
        "warn": _int(audit_summary.get("warn")),
        "runs": len(runs) if isinstance(runs, list) else 0,
    }


def build_report(
    profile: str,
    *,
    audit: dict[str, Any],
    horizon: dict[str, Any],
    provenance: dict[str, Any],
    decisions: Any = None,
    evidence: Any = None,
    runs: Any = None,
    note: str | None = None,
) -> dict[str, Any]:
    """构造 progress-report@1 载荷（纯函数，零 IO）。"""
    dec_list = decisions if isinstance(decisions, list) else []
    ev_list = evidence if isinstance(evidence, list) else []
    run_list = runs if isinstance(runs, list) else []
    prov = dict(provenance or {})
    prov.setdefault("contract", "progress-core@1")
    prov.setdefault("core_version", "1.0.0")
    prov["read_only"] = True

    report: dict[str, Any] = {
        "schema": REPORT_SCHEMA,
        "profile": str(profile),
        "provenance": prov,
        "audit": audit if isinstance(audit, dict) else {},
        "horizon": horizon if isinstance(horizon, dict) else {},
        "decisions": dec_list,
        "unselected_paths": derive_unselected_paths(dec_list),
        "evidence": ev_list,
        "runs": run_list,
        "summary": {},
        "note": note or (
            "统一只读进展报告：宿主内摘要、常驻 3D 窗口与 ICE 控制台共用同一载荷与同一计数口径；"
            "只证明信息在账本里、投影算对，P4 可感知性与 H1-H4 属【真人】待验。"
        ),
    }
    report["summary"] = derive_summary(report)
    return report


def render_summary_md(report: dict[str, Any]) -> str:
    """宿主内默认输出的决策骨架摘要；与 Node 镜像逐字一致。"""
    s = report.get("summary") or derive_summary(report)
    prov = report.get("provenance") or {}
    return "\n".join([
        "# 进展报告 · " + str(prov.get("host") or "?") + " · " + str(report.get("profile") or "?"),
        "- 决策 " + str(s["decisions"]) + " · 未选之路 " + str(s["unselected_paths"])
        + " · 视野内 " + str(s["kept"]) + " · 已掉出 " + str(s["dropped"]),
        "- 审计 " + str(s["verdict"]) + "（fail " + str(s["fail"]) + " / warn " + str(s["warn"]) + "）"
        + " · 3D 节点 " + str(s["runs"]),
        "- 数据源：" + str(prov.get("source") or "?") + "（只读投影，不新增完成信号；P4 属【真人】待验）",
    ])


def postmessage_payload(report: dict[str, Any]) -> dict[str, Any]:
    """ICE 控制台 → 3D iframe 的标准消息：原样转发同一载荷。"""
    return {"type": "ice:progress-report", "report": report}
