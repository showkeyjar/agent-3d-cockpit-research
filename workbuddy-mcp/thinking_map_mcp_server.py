#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
thinking-map MCP Server — 把 DSH 插件的三个纯函数工具封装成 WorkBuddy 可调用工具。

与旧 agent-3d-cockpit MCP 的关键区别：
  - 零后端依赖：不需要 uvicorn 8770 / 看门狗 / 35B 单槽 / WebSocket；
  - 零 DOM / 零 Three.js：只做只读投影，输入全部由调用方显式给出；
  - 同工具名同参数形态：thinking_map_build / digest_horizon / progress_audit。

诚实边界（不可回退）：
  - 不写账本、不改会话状态、不新增完成信号；P4 与用户收益标 [真人] 待验。
  - 输入缺证据时明确报错或标不可判定，绝不脑补候选/轮次。

运行：由 WorkBuddy 通过 stdio 拉起（见 ~/.workbuddy/mcp.json），或本地直跑调试：
  D:/tools/Python312/python.exe workbuddy-mcp/thinking_map_mcp_server.py
"""

from __future__ import annotations

from mcp.server.mcpserver import MCPServer

from thinking_map_core import (
    audit_progress,
    build_mindmap,
    digest_horizon as core_digest_horizon,
    parse_json,
)

server = MCPServer(
    name="thinking-map",
    title="思考地图与进展真实性审计",
    instructions=(
        "把语义分叉树、会话事件与轮次账本转成可编辑的思考地图（Mermaid 脑图 + 大纲 + 轨迹），"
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


if __name__ == "__main__":
    server.run(transport="stdio")
