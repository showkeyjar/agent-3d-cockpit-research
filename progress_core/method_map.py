#!/usr/bin/env python3
"""方法地图投影器：把 WorkBuddy 真实会话日志投影成「思维工具 × 阶段」。

与 thought_map.py / session_stream.py 同数据源、同白名单、同只读纪律。
增益点不是「发生了什么」，而是用户没明说但一直在用的思维动作：
- 归因 / 拆解 / 收敛 / 构造 / 验证 / 固化 / 纠偏 / 显影 等最短工具名；
- 五个阶段按真实轮次聚合，每阶段标出实际用到的工具与证据轮次；
- 未选之路（被否的判据/路径）从对应阶段分叉，与 decisions 同源。

规则全部显式、确定性、可回溯；不调用 LLM，不猜测，不做价值判断。
"""
import bisect
import json
import re
from pathlib import Path

DEFAULT_PROJECTS_DIR = "C:/Users/smith/.workbuddy/projects"
SESSION_NAME_RE = re.compile(r"^[A-Za-z0-9_-]{1,80}$")

# 思维工具规则：(id, 名, 一句话, 提问关键词, 工具名片段, 命令关键词)
# 文本命中记为 text 证据；工具命中记为 call 证据。都带真实轮次。
TOOL_RULES = [
    ("diagnose", "归因", "先定位断链再动手",
     r"原因|为什么|诊断|用不起来|不行|失败|断链|卡在哪",
     (), r"探活|--help|--selfcheck|git status|curl -s"),
    ("decompose", "拆解", "把大问题拆成阶段",
     r"设计|解决思路|方案|阶段|步骤|P0|P1|P\d+",
     (), r""),
    ("converge", "收敛", "在候选中挑最小切口",
     r"先修|先做|先跑|优先", ("AskUserQuestion",), r""),
    ("build", "构造", "把方案落成实现",
     r"改|补上|替换|实现", ("Edit", "Write", "MultiEdit"), r""),
    ("verify", "验证", "用真实运行检验",
     r"单测|回归|跑完|核验|测", ("test_", "verify", "pytest"), r"test_|pytest|verify|py_compile"),
    ("commit", "固化", "提交并推送成果",
     r"提交|推送", (), r"git\s+commit|git\s+push"),
    ("reframe", "纠偏", "推翻判据、夹逼边界",
     r"不要|别把|并不是|不是要|太抽象|看不懂|更不想|连基本展示|入不了眼", (), r""),
    ("reflect", "显影", "把怎么想本身变成对象",
     r"思维|方法|不自觉|是不是把|往.*上靠|感知到", (), r""),
]

STAGE_DEFS = [
    ("diagnose", "归因", "先定位断链，再动手"),
    ("converge", "收敛", "在候选中挑最小切口"),
    ("build", "装置化", "构造 → 验证 → 固化，逐层推进"),
    ("reframe", "纠偏", "推翻判据，用否定夹逼边界"),
    ("reflect", "方法显影", "把「怎么想」本身变成对象"),
]
STAGE_BY_ID = {s[0]: s for s in STAGE_DEFS}

# 阶段判定：按轮次主信号切换；未命中则沿用上一阶段。
# 顺序有意：reflect > reframe > converge(有决策) > diagnose(首轮/重取证) > build(有构造/验证/固化)
_REFLECT_RE = re.compile(r"思维|方法|不自觉|是不是把|往.*上靠|感知到")
_REFRAME_RE = re.compile(r"不要|别把|并不是|不是要|太抽象|看不懂|更不想|连基本展示|入不了眼|还是用不起来|感觉还是用不起来")
_DIAGNOSE_RE = re.compile(r"原因|为什么|诊断|断链|卡在哪|分析原因")
_BUILD_CALL = ("Edit", "Write", "MultiEdit", "test_", "verify", "pytest")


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
    if isinstance(output, dict):
        return str(output.get("text", ""))
    if isinstance(output, str):
        return output
    if isinstance(output, list):
        return "\n".join(str(x.get("text", "")) for x in output
                         if isinstance(x, dict) and x.get("type") in ("text", "output_text"))
    return ""


def parse_choice_text(text):
    out = []
    for line in str(text or "").splitlines():
        if "→" not in line:
            continue
        q, chosen = line.split("→", 1)
        parts = re.split(r"[,，]", chosen)
        out.append((q.strip().lstrip("·").strip(), [p.strip() for p in parts if p.strip()]))
    return out


def _match_question(question, parsed):
    for q, choices in parsed:
        if q == question or question in q or q in question:
            return choices
    return None


def _chosen_of(option_label, chosen_labels):
    if chosen_labels is None:
        return None
    lab = option_label.strip()
    for c in chosen_labels:
        c = c.strip()
        if c == lab or c in lab or lab in c:
            return True
    return False


def _split_rounds(rows):
    """按真实 user_query 切轮，相邻重复提问去重（与 thought_map.py 一致）。"""
    intents = []
    last_q = None
    for r in rows:
        if r.get("type") == "message" and r.get("role") == "user":
            q = extract_user_query(r.get("content"))
            if q and q != last_q:
                last_q = q
                intents.append({"ts": r.get("timestamp", 0) or 0, "text": q})
    return intents


def _decisions(rows, results, intent_ts):
    """从真实 AskUserQuestion + result 抽决策；chosen 解析不到不猜。"""
    out = []
    for r in rows:
        if r.get("type") != "function_call" or str(r.get("name", "")) != "AskUserQuestion":
            continue
        args = parse_args(r.get("arguments"))
        questions = args.get("questions") or []
        if not isinstance(questions, list):
            continue
        res = results.get(r.get("callId"), {})
        parsed = parse_choice_text(raw_output_text(res.get("output")))
        ts = r.get("timestamp", 0) or 0
        rd = bisect.bisect_right(intent_ts, ts)
        for i, q in enumerate(questions):
            if not isinstance(q, dict):
                continue
            qtext = str(q.get("question", ""))
            chosen = _match_question(qtext, parsed)
            if chosen is None and i < len(parsed):
                chosen = parsed[i][1]
            opts = []
            for o in (q.get("options") or []):
                if not isinstance(o, dict):
                    continue
                lab = str(o.get("label", ""))
                opts.append({"label": lab, "chosen": _chosen_of(lab, chosen)})
            out.append({
                "seq": len(out) + 1, "round": rd, "ts": ts,
                "question": qtext, "header": str(q.get("header", "")),
                "chosen": [o["label"] for o in opts if o["chosen"] is True],
                "rejected": [o["label"] for o in opts if o["chosen"] is False],
            })
    return out


def _signals_for_round(text, calls, decisions):
    """对单轮命中哪些思维工具做确定性判定。文本命中=主信号，工具命中=辅信号。"""
    text_hits, call_hits = [], []
    cmd = " ".join(str(parse_args(c.get("arguments", {})).get(k, ""))
                   for c in calls for k in ("command", "pattern", "query"))
    for tid, _name, _sub, text_re, call_prefixes, cmd_re in TOOL_RULES:
        if text_re and re.search(text_re, text):
            text_hits.append(tid)
        if tid == "converge" and decisions:
            call_hits.append(tid)
        elif call_prefixes and any(str(c.get("name", "")).startswith(call_prefixes) for c in calls):
            call_hits.append(tid)
        elif cmd_re and re.search(cmd_re, cmd):
            call_hits.append(tid)
    return {"text": text_hits, "call": call_hits}


def _stage_for_round(seq, text, calls, decisions, prev_stage):
    if _REFLECT_RE.search(text):
        return "reflect"
    if _REFRAME_RE.search(text):
        return "reframe"
    if decisions:
        return "converge"
    if (seq == 1 or _DIAGNOSE_RE.search(text)) and len(calls) >= 20:
        return "diagnose"
    names = [str(c.get("name", "")) for c in calls]
    if any(any(n.startswith(p) for p in _BUILD_CALL) for n in names):
        return "build"
    return prev_stage


def _blind_spots(rounds, stages, decisions, tail_intents):
    """从真实轮次确定性抽「易忽略环节」：视野外 / 无确认推进 / 重复回来 / 未选之路。

    只报告客观存在与真实证据，不判断用户是否真的没注意到，不编造。
    """
    out = []
    total = len(rounds)
    in_view_from = max(1, total - tail_intents + 1) if total else 1
    stage_idx_of = {}
    for s in stages:
        for k in range(s["seqFrom"], s["seqTo"] + 1):
            stage_idx_of[k] = s["index"]

    # 1) 视野外：tail 之外仍有真实轮次与决策（进展在账本里累积、在模型语义里衰减）
    outside = [r for r in rounds if not r["inView"]]
    if outside:
        out_dec = [d for d in decisions if d["round"] < in_view_from]
        out_roads = sum(len(d["rejected"]) for d in out_dec)
        last_out = outside[-1]["seq"]
        out.append({
            "id": "out-of-view",
            "label": "已掉出视野",
            "title": "模型视野之外的环节",
            "hint": ("模型当前只从第 %d 轮起读对话；前 %d 轮（含 %d 次决策、%d 条未选之路）"
                     "已不在摘要里，但仍在账本中。" % (in_view_from, len(outside), len(out_dec), out_roads)),
            "evidence": "真实第 1–%d 轮 · tail=%d 视野起点=第 %d 轮"
                        % (last_out, tail_intents, in_view_from),
            "stageIndex": stage_idx_of.get(last_out, 1),
            "roundFrom": outside[0]["seq"], "roundTo": last_out,
            "metric": len(outside),
        })

    # 2) 无确认推进：连续 >=3 轮无 AskUserQuestion 且工具调用 >=5 次
    best, cur = [], []
    for r in rounds:
        if r["decisions"]:
            if len(cur) > len(best):
                best = cur
            cur = []
        else:
            cur.append(r)
    if len(cur) > len(best):
        best = cur
    if len(best) >= 3:
        calls_n = sum(r["toolCount"] for r in best)
        if calls_n >= 5:
            a, b = best[0]["seq"], best[-1]["seq"]
            sname = STAGE_BY_ID[best[-1]["stage"]][1]
            out.append({
                "id": "silent-run",
                "label": "无确认推进",
                "title": "这段路没有问过你",
                "hint": ("第 %d–%d 轮共 %d 轮、%d 次真实工具调用，期间没有一次 AskUserQuestion 确认，"
                         "直接推进到了「%s」。" % (a, b, len(best), calls_n, sname)),
                "evidence": "真实第 %d–%d 轮 · 工具调用 %d 次 · 决策 0 次" % (a, b, calls_n),
                "stageIndex": stage_idx_of.get(b, 1),
                "roundFrom": a, "roundTo": b, "metric": len(best),
            })

    # 3) 重复回来：同一阶段 id 出现 >=2 段（直线视图里不容易看出往返）
    seen = {}
    for s in stages:
        seen.setdefault(s["id"], []).append(s)
    for sid, ss in seen.items():
        if len(ss) >= 2:
            name = STAGE_BY_ID[sid][1]
            nums = "、".join(str(s["index"]) for s in ss)
            between = " → ".join(STAGE_BY_ID[s["id"]][1]
                                 for s in stages[ss[0]["index"]:ss[-1]["index"] - 1])
            last_s = ss[-1]
            out.append({
                "id": "repeated-stage",
                "label": "回到旧阶段",
                "title": "「%s」回来了" % name,
                "hint": ("「%s」出现在第 %s 阶段，中间经过 %s；这种往返在一条直线上不容易看出来。"
                         % (name, nums, between or "直接相连")),
                "evidence": "阶段 #%s · 真实第 %s 轮"
                            % (nums, "、".join("%d–%d" % (s["seqFrom"], s["seqTo"]) for s in ss)),
                "stageIndex": last_s["index"],
                "roundFrom": ss[0]["seqFrom"], "roundTo": last_s["seqTo"],
                "metric": len(ss),
            })

    # 4) 未选之路堆积：被放弃的候选（含反复被放弃的同一条）
    rejected = {}
    for d in decisions:
        for rej in d["rejected"]:
            rejected[rej] = rejected.get(rej, 0) + 1
    n_roads = sum(rejected.values())
    if n_roads >= 3:
        top, cnt = sorted(rejected.items(), key=lambda kv: (-kv[1], kv[0]))[0]
        most_stage = max(stages, key=lambda s: len(s["crossroads"])) if stages else None
        dec_rounds = [d["round"] for d in decisions if d["rejected"]]
        out.append({
            "id": "roads-not-taken",
            "label": "未选之路 ×%d" % n_roads,
            "title": "被放弃的候选",
            "hint": ("一共 %d 条候选被放弃；「%s」被放弃 %d 次。点灰分叉可看当时的问题与最终选了什么。"
                     % (n_roads, top, cnt)),
            "evidence": "决策 %d 次 · 未选之路 %d 条 · 重复放弃「%s」%d 次"
                        % (len(decisions), n_roads, top, cnt),
            "stageIndex": most_stage["index"] if most_stage else 1,
            "roundFrom": min(dec_rounds) if dec_rounds else 1,
            "roundTo": max(dec_rounds) if dec_rounds else 1,
            "metric": n_roads,
        })
    return out


def _assemble(rounds, decisions, tail_intents):
    """把已按真实轮次切好的 rounds 装配成 method-map@1（唯一装配核心，不编造）。"""
    total = len(rounds)
    in_view_from = max(1, total - tail_intents + 1) if total else 1
    for rd in rounds:
        rd["inView"] = rd["seq"] >= in_view_from

    # 合并相邻同阶段成连续阶段段落
    groups = []
    for rd in rounds:
        if groups and groups[-1]["stage"] == rd["stage"]:
            groups[-1]["rounds"].append(rd)
        else:
            groups.append({"stage": rd["stage"], "rounds": [rd]})

    stages = []
    tool_index = {}
    for idx, g in enumerate(groups, start=1):
        sid, name, subtitle = STAGE_BY_ID[g["stage"]]
        seqs = [r["seq"] for r in g["rounds"]]
        used = {}
        for r in g["rounds"]:
            for kind in ("text", "call"):
                for tid in r["signals"][kind]:
                    rec = used.setdefault(tid, {"kinds": set(), "seqs": []})
                    rec["kinds"].add(kind)
                    rec["seqs"].append(r["seq"])
        tools = []
        for tid, info in used.items():
            tname = next((t[1] for t in TOOL_RULES if t[0] == tid), tid)
            tsub = next((t[2] for t in TOOL_RULES if t[0] == tid), "")
            ev_seqs = sorted(set(info["seqs"]))
            tools.append({"id": tid, "name": tname, "subtitle": tsub,
                          "evidenceKind": "text" if "text" in info["kinds"] else "call",
                          "evidenceSeqs": ev_seqs})
            ti = tool_index.setdefault(tid, {"id": tid, "name": tname, "subtitle": tsub,
                                             "stages": [], "evidenceSeqs": []})
            if idx not in ti["stages"]:
                ti["stages"].append(idx)
            ti["evidenceSeqs"] = sorted(set(ti["evidenceSeqs"] + ev_seqs))
        primary = [t["name"] for t in tools if t["evidenceKind"] == "text"]
        if not primary:
            primary = [t["name"] for t in tools][:2]
        crossroads = []
        for r in g["rounds"]:
            for d in r["decisions"]:
                for rej in d["rejected"]:
                    crossroads.append({"round": r["seq"], "decisionSeq": d["seq"], "label": rej,
                                       "question": d["question"], "chosen": d["chosen"]})
        stages.append({
            "id": sid, "index": idx, "name": name, "subtitle": subtitle,
            "seqFrom": seqs[0], "seqTo": seqs[-1], "rounds": len(seqs),
            "inView": any(r["inView"] for r in g["rounds"]),
            "tools": tools, "primaryTools": primary, "crossroads": crossroads,
            "focusText": g["rounds"][-1]["text"][:60],
        })

    active = stages[-1] if stages else None
    blind_spots = _blind_spots(rounds, stages, decisions, tail_intents)
    return {
        "schema": "agent-3d-cockpit/method-map@1",
        "note": ("方法地图：从真实会话日志确定性抽取的思维工具与阶段。每枚工具与阶段都带真实证据轮次，"
                 "未选之路来自 decisions.rejected；blindSpots=从真实轮次推得的易忽略环节"
                 "（视野外/无确认推进/重复回来/未选之路），只报客观存在与证据，不判断用户是否真的未留意。"
                 "规则显式、只读投影，不调用 LLM、不猜测、不做价值判断。"),
        "tailIntents": tail_intents,
        "stages": stages,
        "toolSpectrum": [tool_index[k] for k in tool_index],
        "blindSpots": blind_spots,
        "activeStage": active["index"] if active else 0,
        "activeTools": active["primaryTools"] if active else [],
        "stats": {
            "intentRounds": total,
            "stages": len(stages),
            "decisions": len(decisions),
            "roadsNotTaken": sum(len(d["rejected"]) for d in decisions),
            "toolCalls": sum(len(r["calls"]) for r in rounds),
            "inViewFrom": in_view_from,
            "outOfViewRounds": sum(1 for r in rounds if not r["inView"]),
            "blindSpots": len(blind_spots),
        },
    }


def project(jsonl_path, tail_intents=6):
    """WorkBuddy 真实会话日志 → method-map@1（与 ICE/Pi 推流同源同判据）。"""
    rows = load_rows(jsonl_path)
    results = {}
    calls = []
    for r in rows:
        if r.get("type") == "function_call_result" and r.get("callId"):
            results[r["callId"]] = r
        if r.get("type") == "function_call" and str(r.get("name", "")) != "AskUserQuestion":
            calls.append({"ts": r.get("timestamp", 0) or 0, "name": str(r.get("name", "")),
                          "arguments": r.get("arguments", {})})

    intents = _split_rounds(rows)
    intent_ts = [it["ts"] for it in intents]
    decisions = _decisions(rows, results, intent_ts)

    rounds = []
    prev_stage = "diagnose"
    for k, it in enumerate(intents, start=1):
        t0 = it["ts"]
        t1 = intent_ts[k] if k < len(intent_ts) else float("inf")
        rd_calls = [c for c in calls if t0 <= c["ts"] < t1]
        rd_decs = [d for d in decisions if d["round"] == k]
        stage = _stage_for_round(k, it["text"], rd_calls, rd_decs, prev_stage)
        prev_stage = stage
        rounds.append({
            "seq": k, "ts": t0, "text": it["text"], "inView": True,
            "stage": stage, "calls": rd_calls, "decisions": rd_decs,
            "signals": _signals_for_round(it["text"], rd_calls, rd_decs),
            "toolCount": len(rd_calls),
        })
    return _assemble(rounds, decisions, tail_intents)


def project_runs(runs, tail_intents=6):
    """ICE Pi 客户端推来的真实对话事件 → 同一 method-map@1。

    输入为 agent-3d-cockpit/runs@1 形态的 runs 列表（kind=intent/tool/answer 或 Q/T/A）：
    - 用户提问文本 = 主信号；工具名/命令 = 辅信号；助手回答不冒充用户提问；
    - 逐轮按 seq 排序切分，与 project() 共用 _stage_for_round / _signals_for_round / _assemble；
    - Pi 侧没有结构化 AskUserQuestion 结果，因此 decisions / crossroads 恒为空（不编造）。
    """
    if not isinstance(runs, list):
        return _assemble([], [], tail_intents)
    norm = []
    for i, r in enumerate(runs):
        if not isinstance(r, dict):
            continue
        kind = str(r.get("kind") or "").lower()
        if kind in ("q", "intent"):
            kind = "intent"
        elif kind in ("t", "tool"):
            kind = "tool"
        elif kind in ("a", "answer"):
            kind = "answer"
        else:
            continue
        try:
            seq = int(r.get("seq", i + 1))
        except (TypeError, ValueError):
            seq = i + 1
        ctx = str(r.get("context") or "").strip()
        out = raw_output_text(r.get("output"))
        norm.append({"seq": seq, "kind": kind, "text": ctx, "output": out})
    norm.sort(key=lambda x: x["seq"])

    intents = [r for r in norm if r["kind"] == "intent"]
    intent_ts = [r["seq"] for r in intents]
    calls = [{"ts": r["seq"], "name": r["text"] or "tool",
              "arguments": {"command": r["text"]}} for r in norm if r["kind"] == "tool"]
    decisions = []

    rounds = []
    prev_stage = "diagnose"
    for k, it in enumerate(intents, start=1):
        t0, t1 = it["seq"], (intent_ts[k] if k < len(intent_ts) else float("inf"))
        rd_calls = [c for c in calls if t0 <= c["ts"] < t1]
        stage = _stage_for_round(k, it["text"], rd_calls, decisions, prev_stage)
        prev_stage = stage
        rounds.append({
            "seq": k, "ts": t0, "text": it["text"], "inView": True,
            "stage": stage, "calls": rd_calls, "decisions": [],
            "signals": _signals_for_round(it["text"], rd_calls, decisions),
            "toolCount": len(rd_calls),
        })
    d = _assemble(rounds, decisions, tail_intents)
    d["source"] = "ice-pi-runs"
    return d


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


METHOD_MAP_SCHEMA = "agent-3d-cockpit/method-map@1"


def main():
    import sys
    if len(sys.argv) < 2:
        print("usage: method_map.py <session-name-or-path> [tail_intents]", file=sys.stderr)
        sys.exit(2)
    arg = sys.argv[1]
    tail = int(sys.argv[2]) if len(sys.argv) > 2 else 6
    fp = Path(arg) if arg.endswith(".jsonl") else resolve_session_path(arg)
    print(json.dumps(project(fp, tail_intents=tail), ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
