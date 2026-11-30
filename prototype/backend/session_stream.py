#!/usr/bin/env python3
"""真实对话流投影器：把 WorkBuddy 会话 jsonl 转成 3D 驾驶舱可消费的账本 runs。

数据源是 WorkBuddy 自己写的本地会话日志（真实事件流），不是助手手动编的账本。
投影是只读的：不写会话、不改执行链、不新增完成信号。

诚实标注（不冒充模型执行链）：
- 用户提问 -> kind=intent, source=user  （你发起的真实输入，不算 P1 执行证据）
- 工具调用+结果 -> kind=tool, source=tool （真实工具名/参数/结果/时间戳，P1 硬证据）
- 助手回答 -> kind=answer, source=assistant （助手结论）
- reasoning 思考过程不画（非可核对的进展事件）

窗口：默认只Projection最近 tail_intents 个意图轮及其后的工具/结论节点，
早期意图轮不画线（避免几百节点爆屏），与 tail=6 视野语义对齐。
"""
import json
import re
from pathlib import Path

DEFAULT_PROJECTS_DIR = "C:/Users/smith/.workbuddy/projects"
SESSION_NAME_RE = re.compile(r"^[A-Za-z0-9_-]{1,80}$")


def extract_user_query(content):
    """从 message.content 里取出 <user_query> 原话；无标签返回 None。"""
    parts = []
    if isinstance(content, list):
        for x in content:
            if isinstance(x, dict) and x.get("type") in ("input_text", "text"):
                parts.append(x.get("text", ""))
    elif isinstance(content, str):
        parts = [content]
    s = "\n".join(parts)
    m = re.findall(r"<user_query>(.*?)</user_query>", s, flags=re.S)
    return m[-1].strip() if m else None


def _text_of(content, limit=240):
    """取 message/output 的可读文本，压成一行、截断。"""
    s = ""
    if isinstance(content, list):
        for x in content:
            if isinstance(x, dict) and x.get("type") in ("input_text", "text", "output_text"):
                s += x.get("text", "") + " "
    elif isinstance(content, str):
        s = content
    elif isinstance(content, dict):
        s = content.get("text", "")
    s = " ".join(str(s).split())
    return s[:limit]


def _short_arguments(arguments, limit=120):
    """工具参数摘要：保留命令/路径等关键信息，压成一行。"""
    if not arguments:
        return ""
    if isinstance(arguments, dict):
        s = " ".join("%s=%s" % (k, str(v)[:60]) for k, v in arguments.items())
    else:
        s = str(arguments)
        try:
            d = json.loads(s)
            if isinstance(d, dict):
                s = " ".join("%s=%s" % (k, str(v)[:60]) for k, v in d.items())
        except Exception:
            pass
    s = " ".join(s.split())
    return s[:limit]


def load_rows(jsonl_path):
    rows = []
    with open(jsonl_path, encoding="utf-8") as fh:
        for line in fh:
            line = line.strip()
            if not line:
                continue
            try:
                rows.append(json.loads(line))
            except Exception:
                continue
    return rows


def _sample(items, limit):
    """均匀采样保留头尾：工具太多时不挤掉意图节点、也不只留最近一段。"""
    if len(items) <= limit:
        return items
    if limit <= 1:
        return items[-1:]
    idx = [round(i * (len(items) - 1) / (limit - 1)) for i in range(limit)]
    return [items[i] for i in idx]


def project(jsonl_path, project_slug="d-code-ai-agent-3d-cockpit-research",
            tail_intents=6, tools_per_intent=4):
    """把会话 jsonl 投影成 {schema, note, runs:[...]}。

    按「意图轮」分段：每轮 = 你的提问(1) + 该轮真实工具调用(采样≤tools_per_intent) + 结论(1)。
    tail_intents: 保留最近 N 个意图轮（相邻重复提问已去重），与 tail=6 视野语义对齐。
    这样工具再密也不会挤掉意图节点，结构始终可读：提问→执行→结论。
    """
    rows = load_rows(jsonl_path)
    # 按 callId 配对工具结果
    results = {}
    for r in rows:
        if r.get("type") == "function_call_result" and r.get("callId"):
            results[r["callId"]] = r

    # 抽取有序事件：intent / call / answer
    events = []
    last_q = None
    for r in rows:
        ty = r.get("type")
        ts = r.get("timestamp", 0) or 0
        if ty == "message" and r.get("role") == "user":
            q = extract_user_query(r.get("content"))
            if q and q != last_q:          # 相邻重复（系统重放）去重
                last_q = q
                events.append({"ts": ts, "kind": "intent", "text": q})
        elif ty == "function_call":
            events.append({"ts": ts, "kind": "call", "row": r})
        elif ty == "message" and r.get("role") == "assistant":
            txt = _text_of(r.get("content"))
            if txt.strip():
                events.append({"ts": ts, "kind": "answer", "text": txt})

    # 按 intent 边界切段；第一个 intent 之前的事件丢弃（无归属）
    segments = []
    cur = None
    for e in events:
        if e["kind"] == "intent":
            if cur:
                segments.append(cur)
            cur = {"intent": e, "calls": [], "answers": []}
        elif cur is not None:
            if e["kind"] == "call":
                cur["calls"].append(e)
            elif e["kind"] == "answer":
                cur["answers"].append(e)
    if cur:
        segments.append(cur)
    segments = segments[-tail_intents:]

    def tool_run(e):
        r = e["row"]
        res = results.get(r.get("callId"), {})
        status = str(res.get("status", ""))
        out = _text_of(res.get("output"), limit=200)
        ok = status in ("completed", "ok", "success", "") and "error" not in out.lower()[:80]
        args = _short_arguments(r.get("arguments"))
        name = str(r.get("name", "tool"))
        return {
            "kind": "tool", "ts": e["ts"],
            "context": name + (" · " + args if args else ""),
            "output": out, "status": "done" if ok else "failed",
            "exec": {"source": "tool", "ok": ok, "tokens": None,
                     "completion": "achieved" if ok else "partial",
                     "decorative": False, "synthesized": False},
        }

    # 每段组装：intent + 采样工具 + 末尾结论（不冒充 llm）
    runs = []
    for seg in segments:
        ie = seg["intent"]
        runs.append({
            "kind": "intent", "ts": ie["ts"], "context": ie["text"],
            "output": "", "status": "done",
            "exec": {"source": "user", "ok": True, "tokens": None,
                     "completion": "", "decorative": False, "synthesized": False},
        })
        for e in _sample(seg["calls"], tools_per_intent):
            runs.append(tool_run(e))
        if seg["answers"]:
            ae = seg["answers"][-1]      # 该轮最后一条助手文本=结论
            runs.append({
                "kind": "answer", "ts": ae["ts"], "context": ae["text"][:60],
                "output": ae["text"], "status": "done",
                "exec": {"source": "assistant", "ok": True, "tokens": None,
                         "completion": "achieved", "decorative": False, "synthesized": False},
            })

    # 重新编号 seq 1..N（3D 按 seq 布局）
    for i, r in enumerate(runs):
        r["seq"] = i + 1
        r["run_id"] = "s%d" % (i + 1)

    return {
        "schema": "agent-3d-cockpit/session-stream@1",
        "note": ("WorkBuddy 真实对话流只读投影：intent=你的提问(蓝)、tool=真实工具调用+结果(绿/琥珀)、"
                 "answer=助手回答。工具/用户节点不冒充 llm 执行链。思考过程不画。"
                 "按意图轮分段，每轮工具采样≤%d，窗口=最近 %d 轮。"
                 % (tools_per_intent, tail_intents)),
        "projectSlug": project_slug,
        "runs": runs,
    }


def resolve_session_path(name, projects_dir=DEFAULT_PROJECTS_DIR,
                         project_slug="d-code-ai-agent-3d-cockpit-research"):
    """按白名单 name 定位会话 jsonl，杜绝目录穿越。

    name='auto' → 取该 slug 下最近修改的 .jsonl（当前活跃会话），
    免去手填 sessionId —— 填错/填旧 ID 是"看不到联动"的常见来源。
    """
    if not SESSION_NAME_RE.match(name):
        raise ValueError("invalid session name")
    base = (Path(projects_dir) / project_slug).resolve()
    if name == "auto":
        candidates = [p for p in base.glob("*.jsonl") if p.is_file()]
        if not candidates:
            raise ValueError("no session jsonl found for auto")
        return max(candidates, key=lambda p: p.stat().st_mtime_ns).resolve()
    fp = (base / (name + ".jsonl")).resolve()
    if base not in fp.parents:
        raise ValueError("path traversal blocked")
    return fp


if __name__ == "__main__":
    import sys
    if len(sys.argv) < 2:
        print("usage: session_stream.py <session-name-or-path> [tail_intents]", file=sys.stderr)
        sys.exit(2)
    arg = sys.argv[1]
    tail = int(sys.argv[2]) if len(sys.argv) > 2 else 8
    fp = Path(arg) if arg.endswith(".jsonl") else resolve_session_path(arg)
    d = project(fp, tail_intents=tail)
    print(json.dumps(d, ensure_ascii=False, indent=1))
