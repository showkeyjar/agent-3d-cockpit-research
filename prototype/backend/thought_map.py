#!/usr/bin/env python3
"""思考地图投影器：把 WorkBuddy 会话 jsonl 投影成「决策骨架」而非对话流水账。

增益点（对话文字里看不到、但日志里真实存在）：
- 决策骨架：每次 AskUserQuestion 的 问题 + 全部候选选项；
- 未选之路：没被选中的选项（散落在几十轮日志里，此处并列呈现）；
- 决策依据：该决策前后的真实工具调用；
- 视野边界：决策发生在第几个意图轮，是否已在 tail=6 之外。

只读投影：不写会话、不改执行链、不编造。chosen 只从真实 result 解析，
解析不到标 unknown，绝不猜。API 与 session_stream.py 同风格。
"""
import json
import re
from pathlib import Path

DEFAULT_PROJECTS_DIR = "C:/Users/smith/.workbuddy/projects"
SESSION_NAME_RE = re.compile(r"^[A-Za-z0-9_-]{1,80}$")


def extract_user_query(content):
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


def _text_of(content, limit=500):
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


def parse_args(raw):
    """arguments 可能是 dict 或 JSON 字符串。"""
    if isinstance(raw, dict):
        return raw
    if isinstance(raw, str):
        try:
            d = json.loads(raw)
            return d if isinstance(d, dict) else {}
        except Exception:
            return {}
    return {}


def raw_output_text(output):
    """取 result 原文文本，保留换行（多子问题.each 一行），不压扁。"""
    if isinstance(output, dict):
        return str(output.get("text", ""))
    if isinstance(output, str):
        return output
    if isinstance(output, list):
        parts = []
        for x in output:
            if isinstance(x, dict) and x.get("type") in ("text", "output_text"):
                parts.append(str(x.get("text", "")))
        return "\n".join(parts)
    return ""


def parse_choice_text(text):
    """从 result 文本里解析 `· 问题 → 选项A, 选项B`，返回 [(question, [chosen...])]。
    保留原始换行：一次 AskUserQuestion 可含多个 question，每个一行。"""
    out = []
    for line in str(text or "").splitlines():
        if "→" not in line:
            continue
        q, chosen = line.split("→", 1)
        q = q.strip().lstrip("·").strip()
        parts = re.split(r"[,，]", chosen)
        choices = [p.strip() for p in parts if p.strip()]
        out.append((q, choices))
    return out


def _match_question(question, parsed):
    """把 question 精确匹配到 result 行；失败按顺序兜底，仍失败返回 None。"""
    if not parsed:
        return None
    for q, choices in parsed:
        if q == question or question in q or q in question:
            return choices
    return None


def _chosen_of(option_label, chosen_labels):
    """选项是否被选中：精确或包含匹配（label 常带 '（推荐）' 后缀）。"""
    if chosen_labels is None:
        return None  # unknown，不猜
    lab = option_label.strip()
    for c in chosen_labels:
        c = c.strip()
        if c == lab or c in lab or lab in c:
            return True
    return False


def _tool_summary(r, results, limit=90):
    res = results.get(r.get("callId"), {})
    status = str(res.get("status", ""))
    ok = status in ("completed", "ok", "success", "") and "error" not in _text_of(res.get("output"), 80).lower()
    name = str(r.get("name", "tool"))
    args = parse_args(r.get("arguments"))
    # 取第一个有意义的参数值做摘要（command/question/file_path 等）
    detail = ""
    for k in ("question", "command", "file_path", "url", "name", "pattern", "query"):
        if k in args and str(args[k]).strip():
            detail = "%s=%s" % (k, str(args[k]).strip()[:limit])
            break
    return {"name": name, "ok": ok, "detail": detail}


def project(jsonl_path, tail_intents=6, evidence_per_decision=3):
    """投影成思考地图：{schema, note, stats, topics, decisions}。"""
    rows = load_rows(jsonl_path)
    results = {}
    for r in rows:
        if r.get("type") == "function_call_result" and r.get("callId"):
            results[r["callId"]] = r

    # 抽意图轮（用户提问，相邻去重）与事件时间轴
    intents = []
    last_q = None
    for r in rows:
        if r.get("type") == "message" and r.get("role") == "user":
            q = extract_user_query(r.get("content"))
            if q and q != last_q:
                last_q = q
                intents.append({"ts": r.get("timestamp", 0) or 0, "text": q})

    # 意图轮序号：给每个事件打上"发生在第几个意图轮"标记
    # 用二分：事件 ts 落在第 k 个意图轮 = 已出现的 intent 数
    intent_ts = [it["ts"] for it in intents]

    def round_of(ts):
        # 已开始且 ts >= intent_ts[k] 的最大 k+1
        import bisect
        return bisect.bisect_right(intent_ts, ts)

    total_rounds = len(intents)
    in_view_from = max(1, total_rounds - tail_intents + 1) if total_rounds else 1

    # 决策点：AskUserQuestion 调用 + 其 result
    decisions = []
    for r in rows:
        if r.get("type") != "function_call":
            continue
        name = str(r.get("name", ""))
        if name != "AskUserQuestion":
            continue
        args = parse_args(r.get("arguments"))
        questions = args.get("questions") or []
        if not isinstance(questions, list):
            continue
        res = results.get(r.get("callId"), {})
        parsed = parse_choice_text(raw_output_text(res.get("output")))
        ts = r.get("timestamp", 0) or 0
        rd = round_of(ts)
        for i, q in enumerate(questions):
            if not isinstance(q, dict):
                continue
            qtext = str(q.get("question", ""))
            header = str(q.get("header", ""))
            opts_raw = q.get("options") or []
            options = []
            for o in opts_raw:
                if not isinstance(o, dict):
                    continue
                options.append({
                    "label": str(o.get("label", "")),
                    "desc": str(o.get("description", "")),
                })
            # result 行匹配：优先按 question 文本，其次按第 i 行
            chosen = _match_question(qtext, parsed)
            if chosen is None and i < len(parsed):
                chosen = parsed[i][1]
            chosen_labels = chosen  # None=解析不到
            for o in options:
                o["chosen"] = _chosen_of(o["label"], chosen_labels)
            chosen_list = [o["label"] for o in options if o["chosen"] is True]
            # 自由输入：用户填了答案但没有任何候选匹配上（如"3d界面根本不联动"）。
            # 不标成"全否"——那是误导；标成自由输入并记下原文，rejected 置空。
            free_text = ""
            if chosen_labels and options and not chosen_list:
                free_text = "、".join(chosen_labels)
                rejected = []
            else:
                rejected = [o["label"] for o in options if o["chosen"] is False]
            unknown = chosen_labels is None
            decisions.append({
                "seq": len(decisions) + 1,
                "ts": ts,
                "round": rd,
                "inView": rd >= in_view_from,
                "question": qtext,
                "header": header,
                "options": options,
                "chosen": chosen_list,
                "rejected": rejected,
                "freeText": free_text,
                "choiceKnown": not unknown,
            })

    # 每个决策的依据：其 ts 之前最近的真实工具调用（排除 AskUserQuestion 自身）
    tools = []
    for r in rows:
        if r.get("type") == "function_call" and str(r.get("name", "")) != "AskUserQuestion":
            tools.append({
                "ts": r.get("timestamp", 0) or 0,
                "callId": r.get("callId"),
                "raw": r,
            })
    for d in decisions:
        prior = [t for t in tools if t["ts"] <= d["ts"]]
        near = prior[-evidence_per_decision:]
        d["evidence"] = [_tool_summary(t["raw"], results) for t in near]

    # 议题主线：意图轮 + 该轮内的决策数 + 该轮工具数
    topics = []
    for k, it in enumerate(intents, start=1):
        rd_tools = [t for t in tools if it["ts"] <= t["ts"] < (intent_ts[k] if k < len(intent_ts) else float("inf"))]
        rd_dec = [d for d in decisions if d["round"] == k]
        topics.append({
            "seq": k,
            "ts": it["ts"],
            "text": it["text"],
            "inView": k >= in_view_from,
            "decisionSeqs": [d["seq"] for d in rd_dec],
            "toolCount": len(rd_tools),
        })

    roads_taken = sum(len(d["chosen"]) for d in decisions)
    roads_not_taken = sum(len(d["rejected"]) for d in decisions)
    return {
        "schema": "agent-3d-cockpit/thought-map@1",
        "note": ("思考地图：从真实会话日志确定性抽取的决策骨架。decisions=每次 AskUserQuestion 的"
                 "问题+候选，chosen 从 result 解析(unknown=解析不到不猜)，rejected=未选之路；"
                 "evidence=决策前的真实工具调用；topics=意图轮主线；inView=是否 tail=%d 视野内。"
                 "只读投影，不写会话、不编造。" % tail_intents),
        "tailIntents": tail_intents,
        "stats": {
            "intentRounds": total_rounds,
            "decisions": len(decisions),
            "roadsTaken": roads_taken,
            "roadsNotTaken": roads_not_taken,
            "tools": len(tools),
            "inViewFrom": in_view_from,
        },
        "topics": topics,
        "decisions": decisions,
    }


def resolve_session_path(name, projects_dir=DEFAULT_PROJECTS_DIR,
                         project_slug="d-code-ai-agent-3d-cockpit-research"):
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
        print("usage: thought_map.py <session-name-or-path> [tail_intents]", file=sys.stderr)
        sys.exit(2)
    arg = sys.argv[1]
    tail = int(sys.argv[2]) if len(sys.argv) > 2 else 6
    fp = Path(arg) if arg.endswith(".jsonl") else resolve_session_path(arg)
    print(json.dumps(project(fp, tail_intents=tail), ensure_ascii=False, indent=1))
