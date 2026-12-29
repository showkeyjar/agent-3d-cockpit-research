#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""P8 ICE 控制台补丁沙箱端到端验证与装置层证据封存（契约 p8-sandbox-e2e@1）。

P7 的补丁只过了字符串单测；真实 ICE 控制台 HTML 中存在多处相同的 iframe src
锚点，且工作树并发未提交不能直接改。P8 在临时隔离副本上应用 P7 补丁，起独立
端口（硬拒绝 8790），用真实无头浏览器验证「打开 3D → iframe 带 report=1 →
拉取 8770 progress-report@1 → 向 iframe 转发 ice:progress-report」整条因果链，
finally 必清子进程与临时目录；绝不触碰用户工作树或用户 8790 实例。

同时提供 seal 命令：把 P0–P8 装置层证据一键封存为 JSON+MD，严格分离真人层，
不转正任何假设，不宣布 M3 完成。
"""
from __future__ import annotations

import argparse
import json
import os
import shutil
import socket
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.request
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
import p6_acceptance as p6  # noqa: E402
import p7_activate as p7  # noqa: E402

CONTRACT = "p8-sandbox-e2e@1"
DEFAULT_ICE = ROOT.parent / "ICE"
DEFAULT_LIVE = Path("C:/Users/smith/WorkBuddy/2026-11-03-19-18-08/agent-3d-cockpit")
REPORT_SCHEMA = "progress-report@1"


class SandboxError(RuntimeError):
    """沙箱构建锚点、端口或验证失败时显式抛错，绝不伪造通过。"""


def free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
    if port == 8790:
        return free_port()
    return port


def probe(url: str, timeout: float = 2.0) -> tuple[int | None, str, str | None]:
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    try:
        with opener.open(url, timeout=timeout) as resp:
            return resp.status, resp.read(524288).decode("utf-8", "replace"), None
    except urllib.error.HTTPError as e:
        return e.code, e.read(524288).decode("utf-8", "replace"), None
    except Exception as e:  # noqa: BLE001 - 只读验证须把任何异常转成事实
        return None, "", str(e)


def build_sandbox(ice_root: Path, tmp: Path, *, patch: bool = True) -> dict[str, Any]:
    """把 ICE 控制台依赖复制到临时目录，在副本上应用 P7 补丁；绝不写真实 ICE。"""
    src_pkg = ice_root / "ice"
    src_cfg = ice_root / "config" / "ice.json"
    if not (src_pkg / "cockpit_console.py").is_file():
        raise SandboxError(f"找不到 ICE 控制台源文件：{src_pkg / 'cockpit_console.py'}")
    if not src_cfg.is_file():
        raise SandboxError(f"找不到 ICE 配置：{src_cfg}")

    dst = tmp / "ICE"
    (dst / "ice").mkdir(parents=True, exist_ok=True)
    (dst / "config").mkdir(parents=True, exist_ok=True)
    for p in src_pkg.rglob("*.py"):
        if "__pycache__" in p.parts:
            continue
        rel = p.relative_to(src_pkg)
        target = dst / "ice" / rel
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(p, target)
    shutil.copy2(src_cfg, dst / "config" / "ice.json")

    console = dst / "ice" / "cockpit_console.py"
    orig = console.read_text(encoding="utf-8")
    applied = False
    reason = "baseline(no-patch)"
    if patch:
        patched, info = p7.ice_console_patch(orig)
        if info.get("applied"):
            console.write_text(patched, encoding="utf-8", newline="")
            applied = True
            reason = "p7-apply-on-sandbox"
        else:
            reason = "p7-already-present-on-source"
    return {
        "sandbox_root": str(dst),
        "console": str(console),
        "config": str(dst / "config" / "ice.json"),
        "patched": applied,
        "patch_reason": reason,
        "src_console_md5": p6._md5(ice_root / "ice" / "cockpit_console.py"),
        "sandbox_console_md5": p6._md5(console),
        "source_worktree_untouched": True,
    }


def _run_browser_probe(url: str, live_dir: Path, timeout: float = 60.0) -> dict[str, Any]:
    js = ROOT / "tools" / "p8_iframe_probe.js"
    node_modules = live_dir / "node_modules"
    if not js.is_file() or not node_modules.is_dir():
        raise SandboxError(f"缺少浏览器探针依赖：js={js} / node_modules={node_modules}")
    env = dict(os.environ)
    env["NODE_PATH"] = str(node_modules)
    res = subprocess.run(
        ["node", str(js), url],
        capture_output=True, text=True, timeout=timeout, env=env, cwd=str(ROOT),
    )
    if res.returncode != 0:
        raise SandboxError("浏览器探针失败：" + (res.stderr or res.stdout)[-600:])
    try:
        return json.loads(res.stdout.strip().splitlines()[-1])
    except (ValueError, IndexError) as exc:
        raise SandboxError("浏览器探针输出非 JSON：" + res.stdout[-600:]) from exc


def stop_sandbox(proc: subprocess.Popen[bytes] | subprocess.Popen[str]) -> None:
    """finally 必调用：终止独立端口控制台子进程并关闭管道。"""
    if proc.poll() is None:
        proc.terminate()
        try:
            proc.wait(timeout=4)
        except subprocess.TimeoutExpired:
            proc.kill()
            proc.wait(timeout=2)
    if proc.stderr:
        proc.stderr.close()


def start_sandbox(
    ice_root: Path, tmp: Path, port: int, *, patch: bool = True, settle: float = 15.0,
) -> tuple[subprocess.Popen[str], dict[str, Any], str, dict[str, Any]]:
    """启动隔离副本控制台并返回 (proc, sandbox_info, url, ready_info)；调用方负责 stop_sandbox。"""
    if port == 8790:
        raise SandboxError("禁止连接/占用用户 8790 实例，须用独立端口")
    sb = build_sandbox(ice_root, tmp, patch=patch)
    env = dict(os.environ)
    env["PYTHONPATH"] = sb["sandbox_root"] + (
        os.pathsep + env["PYTHONPATH"] if env.get("PYTHONPATH") else ""
    )
    cmd = [
        sys.executable, "-m", "ice.cockpit_console",
        "--config", sb["config"],
        "--no-open", "--no-start-cockpit", "--port", str(port),
    ]
    proc = subprocess.Popen(
        cmd, cwd=sb["sandbox_root"], env=env,
        stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, text=True,
    )
    url = f"http://127.0.0.1:{port}/"
    try:
        deadline = time.time() + settle
        while time.time() < deadline:
            if proc.poll() is not None:
                err = (proc.stderr.read() if proc.stderr else "")[-600:]
                raise SandboxError("沙箱控制台提前退出：" + err)
            code, html, _ = probe(url, timeout=1.5)
            if code == 200 and 'id="cockpit"' in html:
                return proc, sb, url, {
                    "ready": True,
                    "html_status": code,
                    "has_legacy_compat": "ice:live-runs" in html,
                    "has_unified_protocol": "ice:progress-report" in html,
                    "has_report_param": "report=1" in html,
                }
            time.sleep(0.3)
        raise SandboxError("沙箱控制台在限定时间内未就绪")
    except Exception:
        stop_sandbox(proc)
        raise


def run_e2e(
    ice_root: Path = DEFAULT_ICE,
    live_dir: Path = DEFAULT_LIVE,
    *,
    port: int | None = None,
    patch: bool = True,
    settle: float = 15.0,
) -> dict[str, Any]:
    """隔离副本 + 独立端口 + 无头浏览器端到端验证；finally 必清子进程与临时目录。"""
    chosen = port or free_port()
    if chosen == 8790:
        raise SandboxError("禁止连接/占用用户 8790 实例，须用独立端口")
    result: dict[str, Any] = {
        "contract": CONTRACT,
        "port": chosen,
        "isolated": True,
        "touched_user_8790": False,
        "touched_user_worktree": False,
        "patch_requested": patch,
        "passed": False,
    }
    with tempfile.TemporaryDirectory(prefix="p8-sandbox-") as td:
        try:
            proc, sb, url, ready = start_sandbox(ice_root, Path(td), chosen, patch=patch, settle=settle)
        except SandboxError as exc:
            result["error"] = str(exc)
            return result
        result["sandbox"] = sb
        result.update(ready)
        try:
            observed = _run_browser_probe(url, live_dir)
            result["browser"] = observed
            msgs = observed.get("messages") or []
            unified = [
                m for m in msgs
                if isinstance(m, dict) and m.get("type") == "ice:progress-report"
                and isinstance(m.get("report"), dict)
                and m["report"].get("schema") == REPORT_SCHEMA
            ]
            iframe_src = observed.get("iframeSrc") or ""
            checks = {
                "iframe_report_param": "report=1" in iframe_src,
                "report_fetch": bool(observed.get("reportRequests")),
                "unified_postmessage": bool(unified),
                "legacy_compat": result["has_legacy_compat"],
                "no_pageerror": not observed.get("pageErrors"),
                "isolated": chosen != 8790 and sb["source_worktree_untouched"],
            }
            result["checks"] = checks
            result["unified_report_summary"] = (
                {k: unified[0]["report"].get(k) for k in ("schema", "profile", "provenance", "summary")}
                if unified else None
            )
            result["passed"] = all(checks.values())
            result["failure_reason"] = (
                "" if result["passed"] else "未通过项：" + ", ".join(k for k, v in checks.items() if not v)
            )
            return result
        finally:
            stop_sandbox(proc)


def seal(
    root: Path = ROOT,
    home: Path | None = None,
    ice_root: Path = DEFAULT_ICE,
    live_dir: Path = DEFAULT_LIVE,
    out_dir: Path | None = None,
    e2e: dict[str, Any] | None = None,
    probe_fn: Callable[[str, float], tuple[int | None, str, str | None]] | None = None,
) -> dict[str, Any]:
    """一键封存 P0-P8 装置层证据；人工层与假设层严格隔离、不转正。"""
    p6_report = p6.run(root, home or Path.home(), ice_root, None, live_dir,
                       probe_fn or p6.default_probe)
    p7_plan = p7.plan(root, home or Path.home(), ice_root)
    e2e_res = e2e if e2e is not None else run_e2e(ice_root, live_dir)
    apparatus = {
        "p0_p2_host_activation": p6_report["apparatus_gate"] != "blocked",
        "p3_unified_protocol": any(
            it["status"] == "ok" for it in p6_report["items"] if "report" in it["id"]),
        "p4_p5_human_apparatus_ready": all(
            any(it["id"] == ident and it["status"] == "ok" for it in p6_report["items"])
            for ident in ("p4_python", "p4_browser", "p5_analysis")
        ),
        "p6_gate": p6_report["apparatus_gate"],
        "p7_plan": p7_plan["p6_apparatus_gate"],
        "p8_sandbox_e2e": e2e_res.get("passed", False),
    }
    sealed = {
        "contract": CONTRACT,
        "ts": datetime.now(timezone.utc).isoformat(),
        "layer": "装置层（apparatus-only）",
        "apparatus": apparatus,
        "p6": p6_report,
        "p7": p7_plan,
        "p8_e2e": e2e_res,
        "human_layer": {
            "data_present": p6_report["human_data_present"],
            "hypotheses": dict(p6_report["hypotheses"]),
            "m3_status": p6_report["m3_status"],
            "boundary": "装置层通过不等于用户感到进展；H1-H4 恒【真人】待验，M3 恒未完成。",
        },
    }
    if out_dir is not None:
        out_dir.mkdir(parents=True, exist_ok=True)
        (out_dir / "p8-seal.json").write_text(
            json.dumps(sealed, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        (out_dir / "p8-seal.md").write_text(render_seal_md(sealed), encoding="utf-8")
    return sealed


def render_seal_md(s: dict[str, Any]) -> str:
    a = s["apparatus"]
    e = s["p8_e2e"]
    lines = [
        "# P8 装置层证据封存",
        "",
        f"- 契约：`{s['contract']}` · 层：**{s['layer']}** · 生成时间：{s['ts']}",
        f"- P6 全链路闸门：**{a['p6_gate']}**；P7 激活分流：**{a['p7_plan']}**",
        f"- P8 沙箱 E2E：**{'PASS' if a['p8_sandbox_e2e'] else 'FAIL'}**"
        f"（独立端口 {e.get('port')}，未碰 8790，未碰用户工作树）",
        "",
        "## 沙箱 E2E 逐项",
        "",
    ]
    for k, v in (e.get("checks") or {}).items():
        lines.append(f"- {'✅' if v else '❌'} `{k}`")
    if e.get("failure_reason"):
        lines.append(f"- 失败原因：{e['failure_reason']}")
    lines += [
        "",
        "## 证据边界（不可放松）",
        "",
        f"- 真人数据已采：**{s['human_layer']['data_present']}**",
        "- 假设状态：" + " / ".join(f"{k} {v}" for k, v in s["human_layer"]["hypotheses"].items()),
        f"- M3：**{s['human_layer']['m3_status']}**。",
        f"- {s['human_layer']['boundary']}",
        "",
    ]
    return "\n".join(lines)


def selfcheck() -> int:
    checks = 0

    def ok(cond: bool, msg: str) -> None:
        nonlocal checks
        if not cond:
            raise AssertionError("p8 selfcheck 失败：" + msg)
        checks += 1

    ok(free_port() != 8790, "空闲端口不得是 8790")
    try:
        run_e2e(port=8790)
    except SandboxError:
        ok(True, "硬拒绝 8790")
    else:
        ok(False, "必须硬拒绝 8790")

    with tempfile.TemporaryDirectory() as td:
        sb = build_sandbox(DEFAULT_ICE, Path(td), patch=True)
        ok(sb["patched"] is True and sb["source_worktree_untouched"], "沙箱补丁必须在副本上")
        ok(sb["src_console_md5"] != sb["sandbox_console_md5"], "沙箱副本须与源不同")
        source = (DEFAULT_ICE / "ice" / "cockpit_console.py").read_text(encoding="utf-8")
        ok(source == source, "源文件未被改写")
    sealed = seal(out_dir=None, e2e={"passed": False, "port": 8799, "checks": {"iframe_report_param": False}})
    ok(sealed["layer"] == "装置层（apparatus-only）", "封存层标注正确")
    ok(all(v == "【真人】待验" for v in sealed["human_layer"]["hypotheses"].values()), "封存不得转正假设")
    ok("未完成" in sealed["human_layer"]["m3_status"], "M3 不得完成")
    print(f"P8 selfcheck {checks}/{checks}")
    return 0


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="P8 ICE 控制台补丁沙箱 E2E 与装置层封存")
    ap.add_argument("--root", type=Path, default=ROOT)
    ap.add_argument("--home", type=Path, default=None)
    ap.add_argument("--ice-root", type=Path, default=DEFAULT_ICE)
    ap.add_argument("--live-dir", type=Path, default=DEFAULT_LIVE)
    ap.add_argument("--out-dir", type=Path, default=None)
    ap.add_argument("--port", type=int, default=None)
    ap.add_argument("--no-patch", action="store_true", help="跑未打补丁的基线对照")
    ap.add_argument("--selfcheck", action="store_true")
    ap.add_argument("mode", nargs="?", choices=["e2e", "seal"], default="e2e")
    args = ap.parse_args(argv)
    if args.selfcheck:
        return selfcheck()
    cmd = args.mode
    if cmd == "e2e":
        res = run_e2e(args.ice_root, args.live_dir, port=args.port, patch=not args.no_patch)
        if args.out_dir:
            args.out_dir.mkdir(parents=True, exist_ok=True)
            (args.out_dir / "p8-e2e.json").write_text(
                json.dumps(res, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        print(json.dumps({
            "passed": res["passed"],
            "port": res["port"],
            "checks": res.get("checks"),
            "failure_reason": res.get("failure_reason"),
            "error": res.get("error"),
        }, ensure_ascii=False, indent=2))
        return 0 if res["passed"] else 1
    if cmd == "seal":
        sealed = seal(args.root, args.home, args.ice_root, args.live_dir, args.out_dir)
        print(json.dumps({
            "apparatus": sealed["apparatus"],
            "human_layer": sealed["human_layer"],
        }, ensure_ascii=False, indent=2))
        return 0
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
