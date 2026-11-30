"""
full_report.py — 一次调用出整份「会话全景报告」的纯编排层

为什么存在（用户 2026-11-30 反馈）：
  四个小工具 thinking_map_build / digest_horizon / progress_audit / ledger_persist
  各自从【同一份账本】分叉出去，调用方要记四个名字、四种参数，还要在工具间手动倒数据
  （落盘 → 读投影 → 喂视野）。这是把复杂度转嫁给用户，不是能力本身需要拆开。
  本模块把它们合到一份报告：喂一份账本，一次拿到审计 + 视野 + 脑图 + 大纲 + 轨迹。

纪律（不可回退）：
  - 纯编排：只调用已由 test_consistency.py 验证过的 core 纯函数，不重算、不改判据；
  - 只读派生：输入全部来自调用方给的账本，不编造候选 / 轮次 / 凭据；
  - 与四个小工具结果同源同值——由 test_full_report.py 交叉验证；
  - 本模块不写盘（落盘是 server 层可选动作），不新增完成信号；
  - P4 与用户收益【真人】待验，报告尾部固定声明。
"""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from ledger_store import project_runs_to_trace, project_runs_to_turns
from thinking_map_core import (
    audit_progress,
    build_mindmap,
    digest_horizon,
    parse_json,
)


def runs_from(payload: Any) -> list:
    """接受 exportRuns('json') 整包（含 runs）或裸 runs 数组，取出原始 runs（不改数据）。"""
    if isinstance(payload, list):
        return payload
    if isinstance(payload, dict) and isinstance(payload.get("runs"), list):
        return payload["runs"]
    raise ValueError("账本必须是 exportRuns('json') 整包对象或 runs 数组")


def format_audit(a: dict) -> str:
    """与 progress_audit 工具同格式的审计文本（单一真相源：core 的 findings）。"""
    return "\n".join(
        ["进展真实性审计：" + a["verdict"],
         "- 轮数 " + str(a["summary"]["turns"])
         + "，真实轮 " + str(a["summary"]["real_turns"])
         + "，fail " + str(a["summary"]["fail"])
         + " / warn " + str(a["summary"]["warn"])
         + " / info " + str(a["summary"]["info"])]
        + [f"- [{f['severity']}] {f['code']}：{f['evidence']}" for f in a["findings"]]
        + ["- 注：" + n for n in a["notes"]]
    )


def format_horizon(h: dict) -> str:
    """与 digest_horizon 工具同格式的视野文本（单一真相源：core 的返回值）。"""
    return "\n".join([
        "- 视野内 seq：" + ", ".join(str(x) for x in h["kept_seqs"]),
        "- 已掉出：" + ("、".join(
            f"第{d['seq']}轮（第{d['from_seq'] or '?'}轮起）" for d in h["dropped"]
        ) if h["dropped"] else "无"),
        "- 不进摘要 seq：" + ", ".join(str(x) for x in h["non_real_seqs"]),
    ])


def _mindmap_section(mm_markdown: str) -> str:
    """把 build_mindmap 的独立文档降为报告内的一节，避免两级标题打架。"""
    lines = mm_markdown.split("\n")
    if lines and lines[0].startswith("# "):
        lines = lines[1:]
    out = []
    for line in lines:
        if line.startswith("## "):
            out.append("###" + line[2:])
        else:
            out.append(line)
    return "\n".join(out).strip()


def build_full_report(
    payload: Any,
    question: str = "",
    candidates_json: str = "",
    groups_json: str = "",
    source: str = "",
) -> dict:
    """从一份账本一次性派生全景报告；candidates 缺省时不脑造，只标「没有候选树」。

    返回：{ok, markdown, structured}；structured 供测试逐字段比对四小工具。
    """
    runs = runs_from(payload)
    turns = project_runs_to_turns(runs)
    trace = project_runs_to_trace(runs)

    horizon = digest_horizon(turns)
    audit = audit_progress(trace)

    candidates = parse_json(candidates_json, "candidates_json") if candidates_json else []
    groups = parse_json(groups_json, "groups_json") if groups_json else []
    if not question:
        question = next(
            (str(r.get("context")) for r in runs
             if isinstance(r, dict) and r.get("context")),
            "本次任务",
        )

    mm = build_mindmap({
        "question": question,
        "candidates": candidates,
        "groups": groups,
        "turns": turns,
        "events": [],
        "source": source,
    })

    today = datetime.now(timezone.utc).date().isoformat()
    head = [
        "# 会话全景报告 · " + today,
        "",
        "- 账本轮数：" + str(len(runs))
        + " · 真实轮 " + str(audit["summary"]["real_turns"])
        + " · 审计结论 " + audit["verdict"],
        "- 视野：tail=6 内 " + str(len(horizon["kept_seqs"]))
        + " 轮 · 已掉出 " + str(len(horizon["dropped"])) + " 轮",
        "- 一次调用整合：进展审计 / 视野边界 / 思考地图 / 大纲 / 轮次轨迹。"
        + "全部是调用方提供账本的**只读投影**，不写会话、不新增完成信号。",
        "",
        "## 一、进展真实性审计（P1 / P2 / P3）",
        "",
        format_audit(audit),
        "",
        "## 二、模型视野边界（tail=6）",
        "",
        format_horizon(horizon),
        "",
        "## 三、思考地图（脑图 + 大纲 + 轨迹）",
        "",
        _mindmap_section(mm["markdown"]) if mm["ok"] else "（无有效输入，未生成地图）",
        "",
        "---",
        "",
        "## 诚实边界（不可回退）",
        "",
        "- 本报告只证明「信息在账本里、投影算对了」，**不证明**用户感到进展或思考更好。",
        "- 候选树未由调用方提供时，脑图不编造候选；候选「已走」标记需要账本 label 与之对应，缺对应关系则不标。",
        "- P4 可感知性与用户收益无法从账本判定，属【真人】待验；测试通过 / 有账本记录 ≠ 假设成立。",
    ]

    return {
        "ok": True,
        "markdown": "\n".join(head),
        "structured": {
            "runs": len(runs),
            "audit": audit,
            "horizon": horizon,
            "mindmap_counts": mm.get("counts", {}),
        },
    }
