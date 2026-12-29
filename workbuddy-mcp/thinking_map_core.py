"""
thinking_map_core.py — 从 dsh-plugin/lib/core.js 逐行移植的纯逻辑（零 I/O / 零宿主依赖）

移植的三块能力（与 DSH 插件同工具名、同参数形态、同输出语义）：
  ① digest_horizon()  → tail=6 语义视野边界
  ② build_mindmap()   → 语义树 + 账本 → Mermaid 脑图 + Markdown 大纲 + 轮次轨迹
  ③ audit_progress()  → P1/P2/P3 与假进度判据

纪律（不可回退）：
  - 全部是【只读投影】：输入由调用方给出，不读会话状态、不写账本、不伪造完成信号。
  - "账本里有 / 文件里有" ≠ "用户感到进展"；P4 与用户收益一律标 [真人] 待验。
  - 与 core.js 保持行为一致；由 test_consistency.py 用固定 fixture 双向比对防漂移。
"""

from __future__ import annotations

import json
import re
from datetime import datetime, timezone
from typing import Any

# 版本化契约：progress-core@1 的单一真相源（Node 侧对应 dsh-plugin/lib/core.js 的同名常量）。
# 新增/修改判据必须同步升 CORE_VERSION 并通过跨语言一致性锁；不得复制本文件。
CONTRACT = "progress-core@1"
CORE_VERSION = "1.0.0"

TAIL = 6

_RE_NEWLINES = re.compile(r"[\r\n]+")
_RE_SPACES = re.compile(r"\s+")
_RE_MM_UNSAFE = re.compile(r"[\[\]{}()<>\"'`|:;,*#_\\]")


def to_array(v: Any) -> list:
    """对应 JS toArray：只有数组才透传，其余一律空数组。"""
    return v if isinstance(v, list) else []


def is_real_turn(t: Any) -> bool:
    """真实轮判据：与 prototype/index.html digestRealRuns() / core.js 同源。"""
    if not isinstance(t, dict):
        return False
    if t.get("status") != "done" or t.get("source") != "llm":
        return False
    if t.get("decorative") or t.get("synthesized"):
        return False
    has_output = t.get("has_output")
    if isinstance(has_output, bool):
        return has_output
    return bool(t.get("output"))


def _seq_le(a: Any, b: Any) -> bool:
    """JS 里 undefined <= x 为 false；这里显式保留该语义。"""
    av, bv = (a or {}).get("seq"), (b or {}).get("seq")
    if av is None or bv is None:
        return False
    return av <= bv


def kept_seqs_through(turns: Any, index: int) -> list:
    """截止到（含）第 index 条轮次时，语义摘要视野内的真实轮 seq。"""
    real = [t for t in to_array(turns)[: index + 1] if is_real_turn(t)]
    return [t.get("seq") for t in real[-TAIL:]]


def digest_horizon(turns_input: Any) -> dict:
    """语义视野边界：当前视野内 seq、已掉出及从哪一轮起掉出、不进摘要的轮次。"""
    turns = to_array(turns_input)
    real = [t for t in turns if is_real_turn(t)]
    kept_now = [t.get("seq") for t in real[-TAIL:]]
    kept = set(kept_now)
    dropped = []
    for t in real:
        if t.get("seq") in kept:
            continue
        from_seq = None
        for i, later in enumerate(turns):
            if _seq_le(later, t):
                continue
            if t.get("seq") not in kept_seqs_through(turns, i):
                from_seq = later.get("seq")
                break
        dropped.append({"seq": t.get("seq"), "from_seq": from_seq})
    return {
        "kept_seqs": kept_now,
        "dropped": dropped,
        "non_real_seqs": [t.get("seq") if t.get("seq") is not None else None
                          for t in turns if not is_real_turn(t)],
        "tail": TAIL,
    }


def mm_safe(s: Any, max_len: int = 26) -> str:
    """Mermaid 脑图块对标点敏感，必须净化后再输出。"""
    text = _RE_NEWLINES.sub(" ", str(s if s is not None else ""))
    text = _RE_MM_UNSAFE.sub("", text)
    text = _RE_SPACES.sub(" ", text).strip()
    return text[:max_len] or "未命名"


def md_one(s: Any) -> str:
    """Markdown 行内文本：压成单行，避免破坏大纲结构。"""
    return _RE_SPACES.sub(" ", _RE_NEWLINES.sub(" ", str(s if s is not None else ""))).strip()


def build_mindmap(input_data: Any = None) -> dict:
    """思考地图：语义分叉树 + 会话事件 + 轮次账本 → Mermaid + 大纲 + 轨迹。"""
    inp = input_data if isinstance(input_data, dict) else {}
    candidates = to_array(inp.get("candidates"))
    turns = to_array(inp.get("turns"))
    events = to_array(inp.get("events"))
    first_turn = turns[0] if turns and isinstance(turns[0], dict) else {}
    first_event = events[0] if events and isinstance(events[0], dict) else {}
    question = md_one(inp.get("question") or first_turn.get("question")
                      or first_event.get("text") or "本次任务")
    source = md_one(inp.get("source") or "—")
    if not candidates and not turns and not events:
        return {"ok": False, "error": "没有候选树、轮次或会话事件，拒绝生成空地图",
                "markdown": "", "mermaid": "", "counts": {}}

    horizon = digest_horizon(turns)
    kept = set(horizon["kept_seqs"])
    real = {t.get("seq") for t in turns if is_real_turn(t)}

    def walked(label: Any) -> bool:
        name = str(label or "").strip()
        return bool(name) and any(
            name in str(t.get("branch_label") or t.get("label") or "")
            for t in turns if isinstance(t, dict)
        )

    # 与 v0.9.38 3D 分叉同源：后端 clusters 优先，未覆盖候选各自成簇
    groups: list[list[int]] = []
    seen: set[int] = set()
    for g in to_array(inp.get("groups")):
        members = [i for i in to_array(g)
                   if isinstance(i, int) and not isinstance(i, bool)
                   and 0 <= i < len(candidates) and i not in seen]
        if members:
            for i in members:
                seen.add(i)
            groups.append(members)
    for i in range(len(candidates)):
        if i not in seen:
            groups.append([i])

    mermaid = "\n".join(
        ["mindmap", "  root((" + mm_safe(question, 30) + "))"]
        + [
            line
            for gi, g in enumerate(groups)
            for line in (
                ["    " + mm_safe("簇 " + str(gi + 1), 18)]
                + [
                    "      " + mm_safe(
                        str((candidates[i] or {}).get("label") or "方向 " + str(i + 1))
                        + (" 已走" if walked((candidates[i] or {}).get("label")) else ""),
                        34,
                    )
                    for i in g
                ]
            )
        ]
    )

    lines = [
        "# 思考地图 · " + datetime.now(timezone.utc).date().isoformat(),
        "",
        "- 候选 / 簇：" + str(len(candidates)) + " / " + str(len(groups)),
        "- 轮次：" + str(len(turns))
        + "（语义视野内 " + str(len(horizon["kept_seqs"])) + " 轮，tail=" + str(TAIL) + "）",
        "- 说明：本文件是调用方提供数据的**只读投影**；候选来源 " + source
        + "。不新增完成信号，\"用户思考是否更好\"属【真人】待验。",
        "",
        "## 脑图（Mermaid）", "", "```mermaid", mermaid, "```",
        "", "## 大纲（可编辑）", "",
        "- 本次任务：" + question,
    ]
    for e in events:
        if not isinstance(e, dict):
            continue
        if e.get("kind") == "question":
            lines.append("  - 提问：" + md_one(e.get("text")))
        elif e.get("kind") == "supplement":
            lines.append("  - 补充：" + md_one(e.get("text")))
    if not candidates:
        lines.append("  - （没有候选树）")
    for gi, g in enumerate(groups):
        lines.append("  - 簇 " + str(gi + 1))
        for i in g:
            c = candidates[i] or {}
            lines.append("    - " + md_one(c.get("label") or "方向 " + str(i + 1))
                         + ("（已走）" if walked(c.get("label")) else "")
                         + " · 来源 " + source)
            if c.get("rationale"):
                lines.append("      - 理由：" + md_one(c["rationale"]))
            if isinstance(c.get("steps"), list) and c["steps"]:
                lines.append("      - 做法：" + " / ".join(md_one(x) for x in c["steps"]))
    lines.extend(["", "## 轮次轨迹（账本投影）", ""])
    if not turns:
        lines.append("- （没有执行轮）")
    for t in turns:
        if not isinstance(t, dict):
            continue
        vis = ("不进入摘要" if t.get("seq") not in real else
               ("视野内" if t.get("seq") in kept else
                "已掉出（第" + str(next(
                    (d["from_seq"] for d in horizon["dropped"] if d["seq"] == t.get("seq")), "?"
                )) + "轮起）"))
        lines.append("- 第 " + str(t.get("seq")) + " 轮 · " + md_one(t.get("status") or "—")
                     + " · " + md_one(t.get("completion") or "—")
                     + " · 来源 " + md_one(t.get("source") or "—") + " · " + vis)
        if t.get("conclusion"):
            lines.append("  - 结论：" + md_one(t["conclusion"]))
    lines.extend(["", "---", "",
                  "视野边界按 tail=6 真实轮只读投影；\"模型忘了什么\"在此可追溯，但不代表用户已感知。"])
    return {
        "ok": True,
        "markdown": "\n".join(lines),
        "mermaid": mermaid,
        "counts": {"candidates": len(candidates), "groups": len(groups),
                   "turns": len(turns), "kept": len(horizon["kept_seqs"]),
                   "dropped": len(horizon["dropped"])},
    }


def audit_progress(trace_input: Any) -> dict:
    """进展真实性审计：只依据调用方给出的结构化事实；没有证据就标不可判定。"""
    trace = to_array(trace_input)
    findings = []

    def add(code: str, severity: str, evidence: str) -> None:
        findings.append({"code": code, "severity": severity, "evidence": evidence})

    for t in trace:
        if not isinstance(t, dict):
            continue
        seq = t.get("seq", "?")
        if t.get("seq") is None:
            add("P3_NO_TRACE_ID", "warn", "某轮没有 seq，无法定位是哪一步带来的改变")
        if t.get("status") == "done":
            if not t.get("has_output"):
                add("P2_MISSING_OUTPUT", "fail", f"第{seq}轮 status=done 但没有产出，用户无法核对")
            token_count = t.get("token_count")
            if (t.get("source") == "llm" and t.get("has_output")
                    and (token_count is None or token_count == 0)
                    and not t.get("ack")):
                add("FAKE_PROGRESS", "fail", f"第{seq}轮声称完成，但既无 execute_ack 也无真实 token 流")
            if t.get("decorative"):
                add("DEMO_RUN", "info", f"第{seq}轮是演示模拟（decorative），不可作为真实执行证据")
            if t.get("synthesized"):
                add("SYNTHESIZED_NOT_FIRSTHAND", "info", f"第{seq}轮是综合终版（已改写），不是首次执行证据")
            if t.get("question_kind") == "analysis" and not t.get("has_input_data"):
                add("P2_NO_INPUT_DATA", "fail", f"第{seq}轮是数据分析但无输入数据，P2 不成立（可能生成无依据数字）")
            if t.get("source") not in ("llm", "local", "fast", "offline"):
                add("UNKNOWN_SOURCE", "warn", f"第{seq}轮来源 {t.get('source')} 不在四态内，凭据不可核对")
        if t.get("status") == "interrupted" and t.get("claimed_completed"):
            add("INTERRUPTED_CLAIMED_DONE", "fail", f"第{seq}轮已中断却声称完成")
        if t.get("status") == "clarify" and t.get("has_output"):
            add("CLARIFY_WITH_OUTPUT", "warn", f"第{seq}轮在索要输入却有产出，需核对是否伪造完成")

    fails = sum(1 for f in findings if f["severity"] == "fail")
    warns = sum(1 for f in findings if f["severity"] == "warn")
    return {
        "ok": True,
        "verdict": "fail" if fails else ("partial" if warns else "pass"),
        "findings": findings,
        "summary": {
            "turns": len(trace),
            "real_turns": sum(1 for t in trace if is_real_turn(t)),
            "fail": fails, "warn": warns,
            "info": sum(1 for f in findings if f["severity"] == "info"),
        },
        "notes": [
            "本审计只判 P1/P2/P3 的可判定部分；P4 可感知性无法从 trace 判定，属【真人】待验。",
            "测试通过 / 账本有记录 ≠ 用户感到进展，不得据本结果宣布假设成立。",
        ],
    }


def parse_json(text: Any, label: str) -> list:
    """工具内部统一解析 JSON 字符串输入，失败返回可判定的错误。"""
    if isinstance(text, (list, dict)):
        return text
    try:
        v = json.loads(str(text or "[]"))
        if not isinstance(v, list):
            raise ValueError("顶层必须是数组")
        return v
    except Exception as e:
        raise ValueError(f"{label} 必须是 JSON 数组字符串：{e}")
