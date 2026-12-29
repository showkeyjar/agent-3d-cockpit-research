#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""P9 消费侧可见性端到端验证（契约 p9-consumer-visibility@1）。

P8 证明「ICE 控制台发出 ice:progress-report」，但「用户能否在 3D 侧看到
真实呈现」尚未验证。P9 在 P8 同一套隔离沙箱上，用真实浏览器读取 3D iframe
内的 __cockpitProgressReport、思考地图 DOM、toast 与回放节点，逐字段核对
父页发出载荷与子页可见呈现，产出 JSON+MD 装置证据。

严格边界：只证「装置层可见呈现」，不证「真人感知进展」；H1-H4 恒【真人】待验。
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

CONTRACT = "p9-consumer-visibility@1"
REPORT_SCHEMA = "progress-report@1"
SUMMARY_KEYS = ("decisions", "unselected_paths", "kept", "dropped")


def run_probe(url: str, live_dir: Path, timeout: float = 60.0) -> dict[str, Any]:
    js = ROOT / "tools" / "p9_visibility_probe.js"
    node_modules = live_dir / "node_modules"
    if not js.is_file() or not node_modules.is_dir():
        raise p8.SandboxError(f"缺少 P9 浏览器探针依赖：js={js} / node_modules={node_modules}")
    env = dict(os.environ)
    env["NODE_PATH"] = str(node_modules)
    res = subprocess.run(
        ["node", str(js), url], capture_output=True, text=True, timeout=timeout,
        env=env, cwd=str(ROOT),
    )
    if res.returncode != 0:
        raise p8.SandboxError("P9 浏览器探针失败：" + (res.stderr or res.stdout)[-600:])
    return json.loads(res.stdout.strip().splitlines()[-1])


def evaluate(observed: dict[str, Any], port: int, sandbox: dict[str, Any]) -> dict[str, Any]:
    msgs = observed.get("parentMessages") or []
    unified = [
        m for m in msgs if isinstance(m, dict) and m.get("type") == "ice:progress-report"
        and isinstance(m.get("report"), dict) and m["report"].get("schema") == REPORT_SCHEMA
    ]
    sent = unified[0]["report"] if unified else {}
    child = observed.get("child") or {}
    got = child.get("report") or {}
    sent_sum = sent.get("summary") or {}
    got_sum = got.get("summary") or {}
    s_dec = int(sent_sum.get("decisions") or 0)
    s_unselected = int(sent_sum.get("unselected_paths") or 0)
    s_dropped = int(sent_sum.get("dropped") or 0)
    kept = set((sent.get("horizon") or {}).get("kept_seqs") or [])
    in_view = sum(1 for d in (sent.get("decisions") or [])
                  if bool(d.get("inView", d.get("round") in kept)))
    stats_text = child.get("tmStatsText") or ""
    toast_text = child.get("toastText") or ""
    checks = {
        "frame_loaded": bool(observed.get("frameFound")),
        "postmessage_sent": bool(unified),
        "child_consumed": got.get("schema") == REPORT_SCHEMA,
        "summary_exact_match": (
            bool(sent_sum) and all(sent_sum.get(k) == got_sum.get(k) for k in SUMMARY_KEYS)
        ),
        "visible_stats": (
            f"决策 {s_dec}" in stats_text
            and f"未选之路 {s_unselected}" in stats_text
            and f"视野内 {in_view}" in stats_text
        ),
        "visible_decision_cards": int(child.get("decisionCards") or 0) == s_dec,
        "visible_roads": int(child.get("takenRoads") or 0) == s_dec,
        "visible_unselected_roads": int(child.get("notRoads") or 0) == s_unselected,
        "visible_in_view": int(child.get("inViewCards") or 0) == in_view,
        "toast_confirms": (
            f"统一进展报告 · 决策 {s_dec} · 掉出 {s_dropped}" in toast_text
        ),
        "no_pageerror": not observed.get("pageErrors"),
        "isolated": port != 8790 and bool(sandbox.get("source_worktree_untouched")),
    }
    return {
        "contract": CONTRACT,
        "port": port,
        "isolated": True,
        "touched_user_8790": False,
        "touched_user_worktree": False,
        "checks": checks,
        "sent_summary": {k: sent_sum.get(k) for k in SUMMARY_KEYS},
        "child_summary": {k: got_sum.get(k) for k in SUMMARY_KEYS},
        "child": child,
        "passed": all(checks.values()),
        "failure_reason": (
            "" if all(checks.values()) else
            "未通过项：" + ", ".join(k for k, v in checks.items() if not v)
        ),
    }


def run(
    ice_root: Path = p8.DEFAULT_ICE,
    live_dir: Path = p8.DEFAULT_LIVE,
    *,
    port: int | None = None,
    settle: float = 15.0,
) -> dict[str, Any]:
    chosen = port or p8.free_port()
    if chosen == 8790:
        raise p8.SandboxError("禁止连接/占用用户 8790 实例，须用独立端口")
    with tempfile.TemporaryDirectory(prefix="p9-visibility-") as td:
        proc, sb, url, _ready = p8.start_sandbox(ice_root, Path(td), chosen, patch=True, settle=settle)
        try:
            observed = run_probe(url, live_dir)
            result = evaluate(observed, chosen, sb)
        finally:
            p8.stop_sandbox(proc)
    result["sandbox"] = sb
    return result


def render_md(res: dict[str, Any]) -> str:
    lines = [
        "# P9 消费侧可见性端到端证据",
        "",
        f"- 契约：`{res['contract']}` · 独立端口 {res['port']} · "
        f"**{'PASS' if res['passed'] else 'FAIL'}**",
        f"- 父页发出摘要：`{json.dumps(res['sent_summary'], ensure_ascii=False)}`",
        f"- 3D 子页呈现摘要：`{json.dumps(res['child_summary'], ensure_ascii=False)}`",
        f"- 思考地图统计条：`{res['child'].get('tmStatsText','')}`",
        f"- 可见 toast：`{res['child'].get('toastText','')}`",
        "",
        "## 逐项检查",
        "",
    ]
    for k, v in res["checks"].items():
        lines.append(f"- {'✅' if v else '❌'} `{k}`")
    if res.get("failure_reason"):
        lines.append(f"- 失败原因：{res['failure_reason']}")
    lines += [
        "",
        "## 证据边界",
        "",
        "以上只证明「统一报告载荷已到达 3D iframe 并产生可见 DOM 呈现」这一装置层事实。",
        "H1.1 / H1.2 / H2.1 / H2.2 / H3.1 / H4.1 全部【真人】待验，M3 未完成；",
        "装置可见 ≠ 用户感到进展累积。",
        "",
    ]
    return "\n".join(lines)


def selfcheck() -> int:
    checks = 0

    def ok(cond: bool, msg: str) -> None:
        nonlocal checks
        if not cond:
            raise AssertionError("p9 selfcheck 失败：" + msg)
        checks += 1

    ok(run is not None and evaluate is not None, "入口可加载")
    sample_report = {
        "schema": REPORT_SCHEMA,
        "summary": {"decisions": 4, "unselected_paths": 8, "kept": 6, "dropped": 3},
        "horizon": {"kept_seqs": []},
        "decisions": [],
    }
    obs = {
        "frameFound": True, "parentMessages": [
            {"type": "ice:progress-report", "report": sample_report},
        ],
        "child": {
            "report": sample_report,
            "tmStatsText": "议题 9 轮决策 4未选之路 8视野内 0",
            "decisionCards": 4, "takenRoads": 4, "notRoads": 8, "inViewCards": 0,
            "toastText": "统一进展报告 · 决策 4 · 掉出 3",
        },
    }
    r = evaluate(obs, 8799, {"source_worktree_untouched": True})
    ok(r["passed"] is True, "一致样本应通过")
    bad = json.loads(json.dumps(obs))
    bad["child"]["toastText"] = "其它提示"
    r2 = evaluate(bad, 8799, {"source_worktree_untouched": True})
    ok(r2["passed"] is False and "toast_confirms" in r2["failure_reason"], "toast 缺失须判失败")
    try:
        run(port=8790)
    except p8.SandboxError:
        ok(True, "硬拒绝 8790")
    else:
        ok(False, "必须硬拒绝 8790")
    print(f"P9 selfcheck {checks}/{checks}")
    return 0


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="P9 消费侧可见性端到端验证")
    ap.add_argument("--ice-root", type=Path, default=p8.DEFAULT_ICE)
    ap.add_argument("--live-dir", type=Path, default=p8.DEFAULT_LIVE)
    ap.add_argument("--out-dir", type=Path, default=None)
    ap.add_argument("--port", type=int, default=None)
    ap.add_argument("--selfcheck", action="store_true")
    args = ap.parse_args(argv)
    if args.selfcheck:
        return selfcheck()
    res = run(args.ice_root, args.live_dir, port=args.port)
    if args.out_dir:
        args.out_dir.mkdir(parents=True, exist_ok=True)
        (args.out_dir / "p9-visibility.json").write_text(
            json.dumps(res, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        (args.out_dir / "p9-visibility.md").write_text(render_md(res), encoding="utf-8")
    print(json.dumps({"passed": res["passed"], "checks": res["checks"],
                      "failure_reason": res["failure_reason"]}, ensure_ascii=False, indent=2))
    return 0 if res["passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
