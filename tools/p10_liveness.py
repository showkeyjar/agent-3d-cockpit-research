#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
p10_liveness.py — P10 统一报告持续跟随（liveness）与死界面防护验证装置层。

缺口来源：
  P7 补丁只在 iframe load 时调用 pushProgressReport() 一次；真实会话继续推进后，
  3D 思考地图会停在首次快照，成为「死界面」（与历史 v0.9.60 同类风险）。
  P8/P9 只验证了单帧发出与单帧可见，无法检出该类断链。

P10 做什么：
  1. 升级 P7 控制台增量：内容签名去重 + 3s 周期跟随（见 p7_activate.py::HELPER），
     变化才转发、无变化不重绘不重复弹 toast、iframe 重载清签名必重发一次；
  2. 用同一份真实 WorkBuddy 会话 jsonl 的递增前缀切片（按 AskUserQuestion 决策行定位，
     绝不编造）投影出 t1 < t2 < t3 的 progress-report@1，在隔离沙箱 + 真实浏览器里
     驱动多帧 E2E，逐帧核对 3D DOM 与载荷同源、单调不回退、第 4 周期去重。

不可回退的纪律：
  - 隔离沙箱：硬拒 8790，finally 必清子进程，不写用户 ICE 工作树/账本/会话；
  - 注入式时间步是真实会话前缀投影，非伪造决策；
  - 装置层持续跟随 ≠ 用户感到进展；H1-H4 恒【真人】待验，M3 恒未完成。

用法：
  D:/tools/Python312/python.exe tools/p10_liveness.py --out-dir .workbuddy/p10-out
  D:/tools/Python312/python.exe tools/p10_liveness.py --selfcheck
"""
from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
import p8_sandbox_e2e as p8  # noqa: E402
import p7_activate as p7  # noqa: E402

CONTRACT = "p10-report-liveness@1"
REPORT_SCHEMA = "progress-report@1"
SUMMARY_KEYS = ("decisions", "unselected_paths", "kept", "dropped", "runs")
NODE = Path("C:/Users/smith/.dsh/dsh-runtimes/dsh-next-primary-runtime/dependencies/node/bin/node.exe")


class LivenessError(RuntimeError):
    """真实语料不足或沙箱/探针异常时显式失败，不猜测不补造。"""


def _load_projectors():
    for p in (ROOT, ROOT / "prototype" / "backend"):
        if str(p) not in sys.path:
            sys.path.insert(0, str(p))
    import session_stream  # noqa: PLC0415
    import thought_map  # noqa: PLC0415
    from progress_core.workbuddy_report import build_report_from_projections  # noqa: PLC0415
    return thought_map, session_stream, build_report_from_projections


def _is_decision_line(line: str) -> bool:
    try:
        o = json.loads(line)
    except (ValueError, TypeError):
        return "AskUserQuestion" in line
    return isinstance(o, dict) and o.get("name") == "AskUserQuestion"


def prefix_reports(
    session_path: Path,
    *,
    project_slug: str = "d-code-ai-agent-3d-cockpit-research",
) -> dict[str, Any]:
    """从真实会话 jsonl 取 3 个递增前缀，逐段投影为真实 progress-report@1。"""
    if not session_path.is_file():
        raise LivenessError(f"找不到真实会话日志：{session_path}")
    lines = [ln for ln in session_path.read_text(encoding="utf-8", errors="replace").splitlines() if ln.strip()]
    if len(lines) < 6:
        raise LivenessError("会话行数过少，无法构造递增前缀")
    dec_idx = [i for i, ln in enumerate(lines) if _is_decision_line(ln)]
    if len(dec_idx) >= 3:
        cut = [dec_idx[len(dec_idx) // 3] + 1, dec_idx[(2 * len(dec_idx)) // 3] + 1, len(lines)]
        by = "AskUserQuestion 决策行"
    else:
        cut = [max(1, int(len(lines) * 0.3)), max(2, int(len(lines) * 0.6)), len(lines)]
        by = "会话行比例（决策调用不足 3 次，诚实降级）"
    cut = sorted(set(min(n, len(lines)) for n in cut))
    if len(cut) < 3:
        raise LivenessError("无法从真实会话切出 3 个不同前缀")

    thought_map, session_stream, build = _load_projectors()
    steps: list[dict[str, Any]] = []
    meta: list[dict[str, Any]] = []
    with tempfile.TemporaryDirectory(prefix="p10-prefix-") as td:
        for i, n in enumerate(cut, 1):
            part = Path(td) / f"prefix-{i}.jsonl"
            part.write_text("\n".join(lines[:n]) + "\n", encoding="utf-8")
            tm = thought_map.project(part, tail_intents=6)
            stream = session_stream.project(
                part, project_slug=project_slug, tail_intents=6, tools_per_intent=4,
            )
            rep = build(tm, stream, source=f"prefix-{i}/{len(lines)}", session_file=session_path.name)
            steps.append(rep)
            meta.append({"step": i, "lines": n, "decisions": len(rep.get("decisions") or []),
                         "summary": rep["summary"]})
    return {
        "session_file": str(session_path),
        "total_lines": len(lines),
        "decision_calls": len(dec_idx),
        "cut_by": by,
        "cut_lines": cut,
        "steps": steps,
        "meta": meta,
    }


def evaluate(observed: dict[str, Any], steps: list[dict[str, Any]]) -> dict[str, Any]:
    """把浏览器观测转成逐项判据；任何一项 False 都必须如实报失败。"""
    final = observed.get("final") or {}
    msgs = final.get("messages") or []
    frames = observed.get("frames") or []
    sigs = [json.dumps(s, ensure_ascii=False, sort_keys=True) for s in steps]
    unique_sigs = len(set(sigs))
    ms_summaries = [m.get("summary") for m in msgs]
    step_summaries = [s.get("summary") for s in steps]

    monotonic = all(
        all(ms_summaries[i].get(k, 0) >= ms_summaries[i - 1].get(k, 0) for k in SUMMARY_KEYS)
        for i in range(1, min(len(ms_summaries), len(step_summaries)))
    ) if len(ms_summaries) >= len(step_summaries) else False

    parent_fetches = [f for f in (final.get("fetches") or []) if f.get("parent")]

    def _dom_matches(dom: dict[str, Any] | None, rep: dict[str, Any]) -> bool:
        if not isinstance(dom, dict):
            return False
        got = ((dom.get("report") or {}).get("summary") or {})
        s = rep.get("summary") or {}
        return (
            all(got.get(k) == s.get(k) for k in SUMMARY_KEYS)
            and int(dom.get("decisionCards") or 0) == int(s.get("decisions") or 0)
            and int(dom.get("notRoads") or 0) == int(s.get("unselected_paths") or 0)
        )

    checks = {
        "frame_loaded": bool(observed.get("frameFound")),
        "iframe_report_param": "report=1" in (final.get("iframeSrc") or ""),
        "three_snapshots_delivered": len(msgs) == 3 and all(
            ms_summaries[i] == step_summaries[i] for i in range(3)
        ),
        "dom_follows_each_snapshot": len(frames) >= 3 and all(
            f.get("matched") and _dom_matches(f.get("dom"), steps[i]) for i, f in enumerate(frames[:3])
        ),
        # 首帧可由 ?report=1 自取（silent 不弹 toast）；后续帧须由父页转发并明确提示
        "toast_on_updates": len(frames) >= 3 and all(
            f"决策 {steps[i]['summary']['decisions']} · 掉出 {steps[i]['summary']['dropped']}"
            in ((frames[i].get("dom") or {}).get("toastText") or "")
            for i in (1, 2)
        ),
        "summary_monotonic": monotonic,
        "dedup_no_change": len(msgs) == 3 and len(parent_fetches) >= 4,
        "distinct_real_steps": unique_sigs == 3,
        "no_pageerror": not observed.get("pageErrors"),
    }
    return {"checks": checks, "passed": all(checks.values()),
            "sent_messages": len(msgs), "fetches": len(final.get("fetches") or [])}


def run_liveness(
    ice_root: Path = p8.DEFAULT_ICE,
    live_dir: Path = p8.DEFAULT_LIVE,
    *,
    session_path: Path | None = None,
    out_dir: Path | None = None,
    port: int | None = None,
    probe: Any = None,
) -> dict[str, Any]:
    """隔离沙箱 + 真实浏览器多帧 E2E；finally 必清子进程与临时文件。"""
    chosen = port or p8.free_port()
    if chosen == 8790:
        raise LivenessError("禁止连接/占用用户 8790 实例")
    if session_path is None:
        thought_map, _, _ = _load_projectors()
        session_path = thought_map.resolve_session_path("auto")

    result: dict[str, Any] = {
        "contract": CONTRACT, "port": chosen, "isolated": True,
        "touched_user_8790": False, "touched_user_worktree": False,
        "passed": False,
    }
    with tempfile.TemporaryDirectory(prefix="p10-live-") as td:
        tmp = Path(td)
        prefix = prefix_reports(session_path)
        result.update({k: prefix[k] for k in ("session_file", "total_lines", "decision_calls", "cut_by", "cut_lines", "meta")})
        steps_file = tmp / "p10-steps.json"
        steps_file.write_text(json.dumps({"steps": prefix["steps"]}, ensure_ascii=False), encoding="utf-8")
        try:
            proc, sb, url, ready = p8.start_sandbox(ice_root, tmp, chosen, patch=True)
        except p8.SandboxError as exc:
            result["error"] = str(exc)
            return result
        result["sandbox"] = sb
        result["ready"] = ready
        try:
            obs = probe(url, steps_file) if probe is not None else _run_probe(url, steps_file, live_dir)
            result["browser"] = obs
            ev = evaluate(obs, prefix["steps"])
            result.update(ev)
            result["failure_reason"] = "" if ev["passed"] else "未通过项：" + ", ".join(
                k for k, v in ev["checks"].items() if not v)
            return result
        finally:
            p8.stop_sandbox(proc)


def _run_probe(url: str, steps_file: Path, live_dir: Path) -> dict[str, Any]:
    script = ROOT / "tools" / "p10_liveness_probe.js"
    env = dict(os.environ)
    node_modules = live_dir / "node_modules"
    env["NODE_PATH"] = str(node_modules) + (os.pathsep + env["NODE_PATH"] if env.get("NODE_PATH") else "")
    proc = subprocess.run([str(NODE), str(script), url, str(steps_file)],
                          capture_output=True, text=True, env=env, timeout=90, check=False)
    if proc.returncode != 0:
        raise LivenessError("P10 浏览器探针失败：" + (proc.stderr or proc.stdout)[-800:])
    return json.loads(proc.stdout)


def render_md(res: dict[str, Any]) -> str:
    checks = res.get("checks") or {}
    lines = [
        "# P10 统一报告持续跟随验证",
        "",
        f"- 契约：`{res['contract']}` · 结论：**{'PASS' if res['passed'] else 'FAIL'}**"
        f" · 独立端口 {res.get('port')}（未碰 8790）",
        f"- 真实会话：`{res.get('session_file')}`（共 {res.get('total_lines')} 行，"
        f"{res.get('decision_calls')} 次决策调用），切片依据：{res.get('cut_by')}",
        "- 真实前缀序列（由同一会话投影，非编造）：",
        "",
        "| 帧 | 日志行数 | 决策 | 未选之路 | 视野内 | 掉出 | 3D 节点 |",
        "|---|---:|---:|---:|---:|---:|---:|",
    ]
    for m in res.get("meta") or []:
        s = m["summary"]
        lines.append(f"| t{m['step']} | {m['lines']} | {s['decisions']} | {s['unselected_paths']} | "
                     f"{s['kept']} | {s['dropped']} | {s['runs']} |")
    lines += ["", "## 逐项检查", ""]
    for k, v in checks.items():
        lines.append(f"- {'✅' if v else '❌'} `{k}`")
    lines += [
        "",
        f"- 父页转发 {res.get('sent_messages', 0)} 条 / 受控 fetch {res.get('fetches', 0)} 次"
        f"（第 4 周期同报告应去重）。",
        f"- 失败原因：{res.get('failure_reason') or '无'}",
        "",
        "## 证据边界",
        "",
        "P10 只证明「统一报告持续跟随、变化必更新、无变化不重绘」，仍属【装置层】。"
        "装置持续更新 ≠ 用户感到进展；真人 M2 A/B + RQ5 H4.1 未采，H1–H4 恒【真人】待验，M3 未完成。",
        "",
    ]
    return "\n".join(lines)


def selfcheck() -> int:
    checks = 0

    def ok(cond: bool, msg: str) -> None:
        nonlocal checks
        if not cond:
            raise AssertionError("P10 selfcheck 失败：" + msg)
        checks += 1

    helper = p7.HELPER
    ok("setInterval(pushProgressReport, 3000);" in helper, "补丁须含周期跟随")
    ok("if (sig === _p10ReportSig) return;" in helper, "补丁须含内容签名去重")
    ok(p7.FLIGHT_LINE in helper and "if (!cockpitLoaded || _p10InFlight) return;" in helper,
       "补丁须含在途请求锁，避免 load/openCockpit 并发重复转发")
    ok(p7.SRC_LINE in helper and "if (src !== _p10LoadedSrc) { _p10LoadedSrc = src; _p10ReportSig = \"\"; }" in helper,
       "iframe src 变化（重载）须清签名，同帧不重复转发")
    sample = (
        "<html><script>\nconst BACKEND = \"__BACKEND__\";\nlet cockpitLoaded = false;\n"
        "function openCockpit(taskId) {\n  $(\"cockpit\").src = BACKEND + \"/?t=\" + Date.now();\n"
        "  if (taskId) { post(taskId); }\n}\n"
        "function pushLiveRuns() { postMessage({type:'ice:live-runs'}); }\n</script></html>\n"
    )
    patched, _ = p7.ice_console_patch(sample)
    reverted, _ = p7.revert_ice_console_patch(patched)
    ok(reverted == sample, "升级后回滚仍须逐字还原")

    steps = [
        {"summary": {"decisions": 1, "unselected_paths": 2, "kept": 3, "dropped": 0, "runs": 4}},
        {"summary": {"decisions": 2, "unselected_paths": 4, "kept": 3, "dropped": 0, "runs": 8}},
        {"summary": {"decisions": 3, "unselected_paths": 6, "kept": 3, "dropped": 1, "runs": 12}},
    ]
    good_frames = []
    for i, s in enumerate(steps):
        good_frames.append({
            "matched": True,
            "dom": {
                "report": {"summary": s["summary"]},
                "decisionCards": s["summary"]["decisions"],
                "notRoads": s["summary"]["unselected_paths"],
                "toastText": "" if i == 0 else
                    f"统一进展报告 · 决策 {s['summary']['decisions']} · 掉出 {s['summary']['dropped']}",
            },
        })
    good_obs = {
        "frameFound": True,
        "frames": good_frames,
        "final": {"iframeSrc": "http://127.0.0.1:8770/?report=1",
                  "fetches": [{"step": i, "parent": True} for i in range(4)],
                  "messages": [{"summary": s["summary"]} for s in steps]},
        "pageErrors": [],
    }
    ok(evaluate(good_obs, steps)["passed"], "正常多帧序列须通过")
    stale = json.loads(json.dumps(good_obs))
    stale["final"]["messages"] = [{"summary": steps[0]["summary"]}] * 3
    ok(not evaluate(stale, steps)["passed"], "死界面（不随账本更新）必须被检出")
    dup = json.loads(json.dumps(good_obs))
    dup["final"]["messages"].append({"summary": steps[2]["summary"]})
    ok(not evaluate(dup, steps)["checks"]["dedup_no_change"], "无变化重复转发必须被检出")
    print(f"P10 selfcheck {checks}/{checks}")
    return 0


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="P10 统一报告持续跟随与死界面防护验证")
    ap.add_argument("--out-dir", type=Path, default=None)
    ap.add_argument("--ice-root", type=Path, default=p8.DEFAULT_ICE)
    ap.add_argument("--live-dir", type=Path, default=p8.DEFAULT_LIVE)
    ap.add_argument("--session", type=Path, default=None, help="可选：指定真实会话 jsonl")
    ap.add_argument("--port", type=int, default=None)
    ap.add_argument("--selfcheck", action="store_true")
    args = ap.parse_args(argv)
    if args.selfcheck:
        return selfcheck()
    res = run_liveness(args.ice_root, args.live_dir, session_path=args.session,
                       out_dir=args.out_dir, port=args.port)
    if args.out_dir:
        args.out_dir.mkdir(parents=True, exist_ok=True)
        (args.out_dir / "p10-liveness.json").write_text(
            json.dumps(res, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        (args.out_dir / "p10-liveness.md").write_text(render_md(res), encoding="utf-8")
    print(json.dumps({
        "passed": res["passed"], "port": res.get("port"),
        "checks": res.get("checks"), "failure_reason": res.get("failure_reason"),
        "error": res.get("error"),
    }, ensure_ascii=False, indent=2))
    return 0 if res["passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
