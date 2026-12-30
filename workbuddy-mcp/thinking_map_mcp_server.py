#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
thinking-map MCP Server — 把 DSH 插件的纯函数能力封装成 WorkBuddy 可调用工具。

与旧 agent-3d-cockpit MCP 的关键区别：
  - 零后端依赖：不需要 uvicorn 8770 / 看门狗 / 35B 单槽 / WebSocket；
  - 零 DOM / 零 Three.js：只做只读投影，输入全部由调用方显式给出；

七个工具（2026-12-30 起）：
  - session_report_auto 【宿主自动入口·零入参】只读 WorkBuddy 当前会话 jsonl，
    一次出决策骨架 + 阶段×思维工具谱系 + 你可能没留意的环节 + P1 证据；
  - method_map        【方法纲领·零入参】只出阶段×工具谱系与客观盲点提醒（兼容 ICE Pi runs）；
  - session_report    【显式账本入口】喂一份账本，一次出审计+视野+脑图+大纲+轨迹；
  - thinking_map_build / digest_horizon / progress_audit  三个原子只读工具（保留，供单用）；
  - ledger_persist   唯一写盘工具（把导出账本落盘）。
  拆分成多个工具曾把参数/倒数据的复杂度转嫁给用户；session_report 收敛为一个入口。

诚实边界（不可回退）：
  - 不写账本、不改会话状态、不新增完成信号；P4 与用户收益标 [真人] 待验。
  - 输入缺证据时明确报错或标不可判定，绝不脑补候选/轮次。

运行：由 WorkBuddy 通过 stdio 拉起（见 ~/.workbuddy/mcp.json），或本地直跑调试：
  D:/tools/Python312/python.exe workbuddy-mcp/thinking_map_mcp_server.py
"""

from __future__ import annotations

import json

from mcp.server.mcpserver import MCPServer

from thinking_map_core import (
    audit_progress,
    build_mindmap,
    digest_horizon as core_digest_horizon,
    parse_json,
)
from ledger_store import LedgerError, persist_ledger
from full_report import build_full_report
from conversation_adapter import build_auto_report, format_method_map
from progress_core.method_map import (
    project as project_method_map,
    project_runs as project_method_runs,
    resolve_session_path as resolve_method_session_path,
)

server = MCPServer(
    name="thinking-map",
    title="思考地图、方法地图与进展真实性审计",
    instructions=(
        "把语义分叉树、会话事件与轮次账本转成可编辑的思考地图（Mermaid 脑图 + 大纲 + 轨迹），"
        "或零入参只读宿主真实会话日志，产出决策骨架、阶段×思维工具谱系与「你可能没留意的环节」，"
        "计算 tail=6 模型视野边界，并按 P1/P2/P3 审计执行轮是否真有进展。"
        "所有工具都是只读投影：输入必须由调用方提供真实数据，不得编造候选或轮次；"
        "P4 可感知性与用户收益无法从账本判定，一律标【真人】待验。"
    ),
)


@server.tool()
async def thinking_map_build(
    candidates_json: str,
    question: str = "",
    groups_json: str = "",
    turns_json: str = "",
    events_json: str = "",
    source: str = "",
) -> str:
    """把语义分叉树与轮次账本转成一份可编辑的「思考地图」Markdown。

    输出 = Mermaid 脑图（按后端 clusters 分组）+ 可编辑 Markdown 大纲 + 轮次轨迹（含 tail=6 视野边界）。

    Args:
        candidates_json: 必填，JSON 数组字符串：[{label,rationale?,steps?,cluster?}]，来自真实推演候选，不要编造。
        question: 本轮任务/用户问题，作为脑图根节点。
        groups_json: 可选，簇分组 JSON 二维数组 [[0,1],[2]]；不传则每个候选独立成簇。
        turns_json: 可选，轮次 JSON 数组：[{seq,status,source,has_output,completion?,conclusion?,decorative?,synthesized?}]。
        events_json: 可选，会话事件 JSON 数组：[{kind:"question"|"supplement",text}]。
        source: 候选来源标注（llm/fast/local/offline），缺省为 —。

    只读投影：不写文件、不修改会话、不新增完成信号。三处输入全空时拒绝生成空地图。
    """
    try:
        r = build_mindmap({
            "question": question,
            "candidates": parse_json(candidates_json, "candidates_json"),
            "groups": parse_json(groups_json, "groups_json") if groups_json else [],
            "turns": parse_json(turns_json, "turns_json") if turns_json else [],
            "events": parse_json(events_json, "events_json") if events_json else [],
            "source": source,
        })
        return r["markdown"] if r["ok"] else f"thinking_map_build 输入错误：{r['error']}"
    except Exception as e:
        return f"thinking_map_build 输入错误：{e}"


@server.tool()
async def digest_horizon(turns_json: str) -> str:
    """计算哪些真实轮仍在模型会话摘要视野内（tail=6）、哪些从哪一轮起掉出。

    Args:
        turns_json: 必填，JSON 数组字符串：[{seq,status,source,has_output?,decorative?,synthesized?}]；status/source 必须真实。

    只读派生自调用方给出的轮次事实；"模型忘了什么"可追溯，但不代表用户已感知。
    """
    try:
        r = core_digest_horizon(parse_json(turns_json, "turns_json"))
        return "\n".join([
            "模型视野边界（只读投影，tail=" + str(r["tail"]) + "）",
            "- 视野内 seq：" + ", ".join(str(x) for x in r["kept_seqs"]),
            "- 已掉出：" + ("、".join(
                f"第{d['seq']}轮（第{d['from_seq'] or '?'}轮起）" for d in r["dropped"]
            ) if r["dropped"] else "无"),
            "- 不进摘要 seq：" + ", ".join(str(x) for x in r["non_real_seqs"]),
            "- 边界不代表用户已感知；用户侧属【真人】待验。",
        ])
    except Exception as e:
        return f"digest_horizon 输入错误：{e}"


@server.tool()
async def progress_audit(trace_json: str) -> str:
    """按 P1 真实性 / P2 可核对 / P3 可追溯审计执行轮，标出假进度与演示模拟。

    检测项：status=done 但无产出、无 execute_ack 且无真实 token 却声称完成、
    decorative 演示模拟、synthesized 综合终版、数据分析无输入数据、
    中断却声称完成、索要输入却有产出、来源不在四态内。

    Args:
        trace_json: 必填，JSON 数组字符串：[{seq,status,source,has_output,ack?,token_count?,decorative?,
                    synthesized?,completion?,question_kind?,has_input_data?,claimed_completed?}]。

    P4 可感知性无法从 trace 判定，会明确标为待验；本工具不宣称用户效果成立。
    """
    try:
        r = audit_progress(parse_json(trace_json, "trace_json"))
        return "\n".join(
            ["进展真实性审计：" + r["verdict"],
             "- 轮数 " + str(r["summary"]["turns"])
             + "，真实轮 " + str(r["summary"]["real_turns"])
             + "，fail " + str(r["summary"]["fail"])
             + " / warn " + str(r["summary"]["warn"])
             + " / info " + str(r["summary"]["info"])]
            + [f"- [{f['severity']}] {f['code']}：{f['evidence']}" for f in r["findings"]]
            + ["- 注：" + n for n in r["notes"]]
        )
    except Exception as e:
        return f"progress_audit 输入错误：{e}"


@server.tool()
async def ledger_persist(
    runs_json: str,
    filename: str = "",
    directory: str = "",
    allow_overwrite: bool = False,
) -> str:
    """把浏览器「导出 runs .json」的账本落盘，并附可直接消费的投影（解决页面关闭即丢账本）。

    这是本 server 唯一写文件的工具，但它只写【调用方提供的原始账本】：
    不伪造轮次、不补造凭据、不修改来源数据。投影（turns/trace）是纯只读派生。

    Args:
        runs_json: 必填，浏览器导出内容——exportRuns('json') 整包对象或裸 runs 数组，JSON 字符串。
        filename: 可选，落盘文件名（不含扩展名）；缺省用 UTC 时间戳。
        directory: 可选，目录；缺省为 workbuddy-mcp/ledger/。
        allow_overwrite: 默认 False——文件已存在会报错；确需覆盖才传 True。

    返回落盘路径、轮数、以及 digest_horizon 可直接消费的视野摘要。
    落盘只保证「数据还在」，不保证用户感到进展；P4/用户收益仍【真人】待验。
    """
    try:
        payload = json.loads(runs_json)
        r = persist_ledger(payload, filename, directory, allow_overwrite)
        return "\n".join([
            "账本已落盘：" + r["path"],
            "- 轮数 " + str(r["runs"]) + "，视野内真实轮 " + str(r["real_turns"])
            + "，已掉出 " + str(r["dropped_count"]) + "，非真实轮 " + str(r["non_real_count"]),
            "- 视野内 seq：" + ", ".join(str(x) for x in r["kept_seqs"]),
            "- 文件内含 projections：turns_for_digest_horizon / trace_for_progress_audit，可直接取用。",
            "- 注意：本工具不伪造轮次；落盘 ≠ 用户感到进展，P4/用户收益【真人】待验。",
        ])
    except (LedgerError, ValueError) as e:
        return f"ledger_persist 输入错误：{e}"
    except OSError as e:
        return f"ledger_persist 写盘失败：{e}"


@server.tool()
async def session_report(
    runs_json: str,
    question: str = "",
    candidates_json: str = "",
    groups_json: str = "",
    source: str = "",
    persist: bool = False,
    filename: str = "",
) -> str:
    """【推荐入口】喂一份浏览器导出的账本，一次拿到整份会话全景报告。

    一次调用整合四件事（原来要记 4 个工具名+4 种参数+手动倒数据）：
      ① P1/P2/P3 进展真实性审计  ② tail=6 模型视野边界
      ③ Mermaid 思考地图 + 可编辑大纲 + 轮次轨迹

    Args:
        runs_json: 必填，浏览器「导出 runs .json」内容——exportRuns('json') 整包或裸数组。
        question: 可选，本轮任务；缺省取账本第一条 context。
        candidates_json: 可选，真实推演候选 [{label,rationale?,steps?}]；不提供则不编造候选树。
        groups_json: 可选，簇分组二维数组 [[0,1],[2]]。
        source: 候选来源标注（llm/fast/local/offline）。
        persist: 默认 False（只读展示）；True 时把账本落盘并把路径附在报告末尾。
        filename: persist=True 时的落盘文件名（不含扩展名）。

    只读派生自调用方账本：不伪造轮次/候选/凭据。报告固定标注 P4【真人】待验。
    """
    try:
        payload = json.loads(runs_json)
    except Exception as e:
        return f"session_report 输入错误：runs_json 不是合法 JSON：{e}"
    try:
        r = build_full_report(payload, question, candidates_json, groups_json, source)
    except Exception as e:
        return f"session_report 输入错误：{e}"
    out = r["markdown"]
    if persist:
        try:
            p = persist_ledger(payload, filename, "", False)
            out += "\n\n---\n\n## 账本已落盘\n"
            out += "- 路径：" + p["path"] + "\n"
            out += "- 轮数 " + str(p["runs"]) + "，视野内 " + str(len(p["kept_seqs"])) + "，已掉出 " + str(p["dropped_count"]) + "\n"
            out += "- 落盘只保证数据还在，不代表用户感到进展。"
        except (LedgerError, OSError) as e:
            out += "\n\n---\n\n## 落盘失败（报告本身仍有效）\n- " + str(e)
    return out


@server.tool()
async def method_map(
    session_id: str = "auto",
    tail_intents: int = 6,
    runs_json: str = "",
) -> str:
    """【方法纲领·零入参】只读当前真实会话，出「阶段 × 思维工具谱系」与「你可能没留意的环节」。

    与 8770 网页视图的 method-map@1 共用同一套确定性纯函数判据，不依赖后端服务。
    思维工具（归因/拆解/收敛/构造/验证/固化/纠偏/显影）与阶段全部由真实提问文本、
    真实工具名/命令与真实 AskUserQuestion 决策推导，每枚工具带证据轮次；
    盲点提醒只报四类客观事实（视野外 / 无确认推进 / 回到旧阶段 / 未选之路堆积），
    不判断用户是否真的没留意，不做价值判断。

    Args:
        session_id: 缺省 "auto" 自动锁定最近活跃的会话 jsonl（白名单校验）。
        tail_intents: 语义视野窗口（意图轮数），缺省 6。
        runs_json: 可选，ICE Pi 推来的 runs 账本（整包或裸数组）；提供时优先用它，
            此时没有结构化 AskUserQuestion，不编造决策与未选之路。

    只读投影：不写会话、不调 LLM、不新增完成信号；P4 与用户收益【真人】待验。
    """
    if runs_json:
        try:
            payload = json.loads(runs_json)
            runs = payload.get("runs") if isinstance(payload, dict) else payload
            mm = project_method_runs(runs, tail_intents=tail_intents)
            src = "ICE Pi runs（显式账本）"
        except Exception as e:
            return f"method_map 输入错误：{e}"
    else:
        try:
            fp = resolve_method_session_path(session_id)
            mm = project_method_map(fp, tail_intents=tail_intents)
            src = fp.name
        except Exception as e:
            return (f"method_map 读取失败（请确认宿主会话日志存在，"
                    f"或改用 runs_json 显式提供账本）：{e}")

    return "\n".join([
        "# 方法地图 · 阶段 × 思维工具谱系",
        "",
        f"- 数据源：`{src}`（只读） · 契约：`{mm['schema']}` · tail={mm['tailIntents']}",
        "",
        *format_method_map(mm),
        "---",
        "",
        "## 诚实边界（不可回退）",
        "",
        "- 规则确定性投影，不调用 LLM、不猜测、不做价值判断；只报客观存在与真实证据轮次。",
        "- 本报告只证明「信息在真实日志里、投影算对了」，**不证明**用户感到进展或思考更好；"
        "P4 可感知性与用户收益属【真人】待验。",
    ])


@server.tool()
async def session_report_auto(
    session_id: str = "auto",
    tail_intents: int = 6,
    tools_per_intent: int = 4,
) -> str:
    """【宿主自动入口·零入参】直接只读 WorkBuddy 当前会话日志，一次出决策骨架 + 阶段×工具谱系 + 没留意的环节 + P1 证据。

    不需要手工导出 runs.json，也不启动 8770 / uvicorn / 模型端点。
    决策骨架来自真实 AskUserQuestion 事件与用户选择；阶段 × 思维工具谱系与四类客观盲点提醒
    与 `method_map` / 8770 网页视图共用同一套 method-map@1 判据；
    工具成功执行按 P1 硬证据计入，source 原样为 user / tool / assistant，
    不冒充 llm 执行链，也不套用 llm 四态审计判据。

    Args:
        session_id: 缺省 "auto" 自动锁定最近活跃的会话 jsonl；也可传明确 sessionId（白名单校验）。
        tail_intents: 语义视野窗口（意图轮数），缺省 6。
        tools_per_intent: 每轮工具采样上限，缺省 4。

    只读投影：不写会话、不改执行链、不新增完成信号；P4 可感知性【真人】待验。
    """
    try:
        r = build_auto_report(session_id, tail_intents, tools_per_intent)
        from progress_core.report import render_summary_md
        return render_summary_md(r["progress_report"]) + "\n\n" + r["markdown"]
    except Exception as e:
        return f"session_report_auto 读取失败（请确认宿主会话日志存在，或改用 session_report 并显式提供账本）：{e}"


if __name__ == "__main__":
    server.run(transport="stdio")
