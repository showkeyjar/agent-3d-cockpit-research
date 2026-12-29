#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
p7_activate.py — P7 可执行激活与独立端口联通验证装置层。

定位：
  P6 只读体检报出 3 项 warn 后，P7 把「能不能替用户做」严格分流：
  - 可安全工程化的：ICE 控制台统一协议最小增量补丁（带并发工作树安全门、
    幂等、可回滚）与独立端口端到端联通验证；
  - 必须由用户执行的：DSH 活跃 profile 安装与重启、8790 控制台启动、
    宿主连接器刷新——本脚本只生成经查证的命令，绝不代执行、绝不伪造 ok。

不可回退的纪律：
  - 默认只读；`--apply` 遇到并发未提交工作树直接拒绝，除非显式 --allow-dirty
    （仅本地应用，不自动 git add/commit）。
  - E2E 验证只用独立端口（默认 8797），绝不连接用户可能正在使用的 8790，
    不写 ICE 账本、不写用户会话；子进程在 finally 中必被清理。
  - 装置层激活 ≠ 真人假设成立；H1–H4 恒【真人】待验，M3 恒未完成。

用法：
  D:/tools/Python312/python.exe tools/p7_activate.py plan
  D:/tools/Python312/python.exe tools/p7_activate.py ice-console-patch --check
  D:/tools/Python312/python.exe tools/p7_activate.py ice-console-patch --emit
  D:/tools/Python312/python.exe tools/p7_activate.py ice-console-patch --apply
  D:/tools/Python312/python.exe tools/p7_activate.py ice-console-patch --revert
  D:/tools/Python312/python.exe tools/p7_activate.py dsh-install-cmd
  D:/tools/Python312/python.exe tools/p7_activate.py verify-isolated
  D:/tools/Python312/python.exe tools/p7_activate.py --selfcheck
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
import p6_acceptance as p6  # noqa: E402

CONTRACT = "p7-host-activation@1"
MARK_BEGIN = "// P6 · 统一协议闭合：只转发 8770 已产出的 progress-report@1，不另造判据"
MARK_END = "// P6 · 统一协议闭合结束"
URL_OLD = '$("cockpit").src = BACKEND + "/?t=" + Date.now();'
URL_NEW = '$("cockpit").src = BACKEND + "/?report=1&tail=6&tools=2&t=" + Date.now();'
# P8 修正：真实 HTML 中 URL_OLD 出现在 refreshHealth/startBackend/openCockpit 三处，
# load 监听必须在顶层一次性注册（不能塞进某个条件分支），所有 iframe src 分支都要带 report=1。
# P10 修正：只取一次会变「死界面」；加内容签名去重 + 周期跟随，签名变化才转发，
# iframe 重载时清签名确保新页面必收到当前报告；无变化不重绘、不重复弹 toast。
SIG_LINE = 'let _p10ReportSig = "";'
SRC_LINE = 'let _p10LoadedSrc = "";'
FLIGHT_LINE = "let _p10InFlight = false;"
LOAD_HOOK = '$("cockpit").addEventListener("load", pushProgressReport);'
POLL_HOOK = "setInterval(pushProgressReport, 3000);"
CALL_HOOK = "  pushProgressReport();\n  if (taskId) {"
HELPER = "\n".join([
    MARK_BEGIN,
    SIG_LINE,
    SRC_LINE,
    FLIGHT_LINE,
    "function pushProgressReport() {",
    "  if (!cockpitLoaded || _p10InFlight) return;",
    "  const src = $(\"cockpit\").src;",
    "  if (src !== _p10LoadedSrc) { _p10LoadedSrc = src; _p10ReportSig = \"\"; }",
    "  _p10InFlight = true;",
    '  fetch(BACKEND + "/api/progress-report/auto?tail=6&tools=2", {cache: "no-store"})',
    "    .then(r => r.ok ? r.json() : null)",
    "    .then(d => {",
    '      if (d && d.report && d.report.schema === "progress-report@1") {',
    "        const sig = JSON.stringify(d.report);",
    "        if (sig === _p10ReportSig) return;",
    "        _p10ReportSig = sig;",
    '        $("cockpit").contentWindow.postMessage(',
    '          { type: "ice:progress-report", report: d.report }, BACKEND);',
    "      }",
    "    }).catch(() => {}).finally(() => { _p10InFlight = false; });",
    "}",
    MARK_END,
    LOAD_HOOK,
    POLL_HOOK,
    "",
])


class ActivationError(RuntimeError):
    """安全门或锚点不满足时显式拒绝，绝不盲改文件。"""


def ice_console_path(ice_root: Path) -> Path:
    return ice_root / "ice" / "cockpit_console.py"


def git_dirty_status(path: Path) -> str:
    """只读判定目标文件相对 HEAD 是否有未提交改动；非 git 仓库返回 unknown。"""
    try:
        res = subprocess.run(
            ["git", "-C", str(path.parent.parent), "status", "--porcelain", "--", str(path)],
            capture_output=True, text=True, timeout=10, check=False,
        )
        if res.returncode != 0:
            return "unknown"
        return "dirty" if res.stdout.strip() else "clean"
    except (OSError, subprocess.SubprocessError):
        return "unknown"


def ice_console_patch(text: str) -> tuple[str, dict[str, Any]]:
    """纯函数：对控制台 JS 施加最小增量。缺锚点或已应用则不改并如实报告。"""
    if MARK_BEGIN in text or "pushProgressReport()" in text:
        return text, {"applied": False, "already": True, "reason": "统一协议增量已存在"}
    if URL_OLD not in text:
        raise ActivationError("找不到 openCockpit 的 iframe src 锚点，拒绝盲改")
    anchor = "function pushLiveRuns() {"
    if anchor not in text:
        raise ActivationError("找不到 pushLiveRuns 锚点，拒绝盲改")
    if "function openCockpit(taskId) {" not in text:
        raise ActivationError("找不到 openCockpit 函数，拒绝盲改")
    # 全部 iframe 重载分支（恢复连接/启动后端/openCockpit）都须带 report=1，
    # 否则某条恢复路径会把统一报告参数冲掉；P8 沙箱 E2E 锁死此行为。
    url_count = text.count(URL_OLD)
    out = text.replace(URL_OLD, URL_NEW)
    # CALL_HOOK 必须落在 openCockpit 函数体内，绝不做全文首次替换以免污染别处
    fn_start = out.find("function openCockpit(taskId) {")
    if fn_start < 0:
        raise ActivationError("openCockpit 定位失败")
    fn_end = out.find("\n}\n", fn_start)
    if fn_end < 0:
        raise ActivationError("openCockpit 结尾定位失败")
    body = out[fn_start:fn_end]
    if "pushProgressReport();" not in body:
        body = body.replace("  if (taskId) {", CALL_HOOK.rstrip("\n"), 1)
        out = out[:fn_start] + body + out[fn_end:]
    out = out.replace(anchor, HELPER + anchor, 1)
    return out, {"applied": True, "already": False, "url_replacements": url_count,
                 "markers": [MARK_BEGIN, URL_NEW, LOAD_HOOK, POLL_HOOK, "pushProgressReport();"]}


def revert_ice_console_patch(text: str) -> tuple[str, dict[str, Any]]:
    """纯函数：只撤销带标记的 P6/P7/P10 增量，不动并发工作树的其它改动。"""
    changed = False
    start = text.find(MARK_BEGIN)
    end = text.find(MARK_END)
    if start >= 0 and end > start:
        tail = text[end + len(MARK_END):].lstrip("\r\n")
        # 只清理紧随 MARK_END 的自身 hook 行，不误删并发工作树的其它代码
        for _ in range(2):
            first_nl = tail.find("\n")
            line = tail[:first_nl].strip() if first_nl >= 0 else tail.strip()
            if line in (LOAD_HOOK, POLL_HOOK):
                tail = tail[first_nl + 1:] if first_nl >= 0 else ""
            else:
                break
        text = text[:start] + tail
        changed = True
    if URL_NEW in text:
        text = text.replace(URL_NEW, URL_OLD)
        changed = True
    if CALL_HOOK in text:
        text = text.replace(CALL_HOOK, "  if (taskId) {", 1)
        changed = True
    text = text.replace("  pushProgressReport();\n", "", 1)
    return text, {"reverted": changed, "already_clean": not changed}


def apply_patch(ice_root: Path, *, allow_dirty: bool = False, revert: bool = False) -> dict[str, Any]:
    """带并发安全门的落地器；默认拒绝脏工作树，且绝不自动提交。"""
    path = ice_console_path(ice_root)
    if not path.is_file():
        raise ActivationError(f"找不到 ICE 控制台：{path}")
    orig = path.read_text(encoding="utf-8")
    git_state = git_dirty_status(path)
    # 回滚只撤销带自身标记的最小块，允许在已打补丁的 dirty 文件上执行；应用则严格门控
    own_revert = bool(revert and MARK_BEGIN in orig)
    if git_state != "clean" and not (allow_dirty or own_revert):
        raise ActivationError(
            f"目标文件 git 状态={git_state}（并发未提交/无法判定）；为免混入他人改动，"
            "默认拒绝自动应用。可先手动合并 --emit 输出，或确认仅本地应用后加 --allow-dirty（不自动提交）。"
        )
    new, info = revert_ice_console_patch(orig) if revert else ice_console_patch(orig)
    info.update({"file": str(path), "git_state": git_state, "allow_dirty": allow_dirty, "own_revert": own_revert,
                 "auto_committed": False, "requires_restart": info.get("applied") or info.get("reverted", False)})
    if new != orig:
        tmp = path.with_suffix(path.suffix + ".p7tmp")
        tmp.write_text(new, encoding="utf-8", newline="")
        tmp.replace(path)
    return info


def dsh_install_cmd(root: Path = ROOT, home: Path | None = None) -> dict[str, Any]:
    """生成经查证的 DSH 官方插件 CLI 命令；不代执行（安装后须重启 profile）。"""
    home = home or Path.home()
    dsh_home = Path(os.environ.get("DSH_HOME", str(home / ".dsh")))
    exe = Path(os.environ.get("DSH_EXE", r"D:/tools/Programs/DSH NEXT/DSH NEXT.exe"))
    cli = exe.parent / "resources" / "app.asar" / "lib" / "plugin-cli.js"
    profile = os.environ.get("DSH_PROFILE", "desktop")
    pkg = root / "dsh-plugin"
    ver = (p6._json_load(pkg / "package.json") or {}).get("version", "?")
    cmd = (f'DSH_HOME={dsh_home.as_posix()} "{exe.as_posix()}" --expose-internals '
           f'"{cli.as_posix()}" {profile} add "{pkg.as_posix()}"')
    return {
        "requires_user_action": True,
        "plugin_version": ver,
        "profile": profile,
        "exe_exists": exe.is_file(),
        "command": cmd,
        "verify_after": "重启 DSH profile 后执行 python tools/p6_acceptance.py --strict",
    }


def console_launch_cmd(ice_root: Path) -> dict[str, Any]:
    """生成 8790 入口与独立端口验证命令；不代启动用户 8790。"""
    ps1 = ice_root / "scripts" / "ice-pi.ps1"
    return {
        "requires_user_action": True,
        "port_8790": f'powershell -NoProfile -ExecutionPolicy Bypass -File "{ps1.as_posix()}"',
        "isolated_verify": (
            f'D:/tools/Python312/python.exe "{ROOT.as_posix()}/tools/p7_activate.py" verify-isolated'
        ),
        "e2e_discipline": "E2E 不得连接用户可能正在使用的 8790，一律独立端口 + 临时项目目录",
    }


def plan(root: Path = ROOT, home: Path | None = None, ice_root: Path | None = None) -> dict[str, Any]:
    """把 P6 的非 ok 项按可执行性严格分流，不伪造已完成。"""
    home = home or Path.home()
    ice_root = ice_root or (root.parent / "ICE")
    gate = p6.run(root, home, ice_root)
    auto_safe, user_required, human_layer = [], [], []
    for it in gate["items"]:
        if it["status"] == "ok":
            continue
        ident = it["id"]
        if it["layer"] == "L3_HUMAN":
            human_layer.append({"id": ident, "status": it["status"], "action": it["fix"]})
        elif ident == "ice_console_protocol":
            auto_safe.append({"id": ident, "action": "ice-console-patch --apply（并发工作树会触发安全门）"})
        elif ident == "dsh_plugin":
            user_required.append({"id": ident, "action": "dsh-install-cmd 生成的命令 + 重启 DSH"})
        elif ident == "ice_console_service":
            user_required.append({"id": ident, "action": "console-launch 生成的 8790 启动命令"})
        else:
            user_required.append({"id": ident, "action": it["fix"] or "人工核查"})
    return {
        "contract": CONTRACT,
        "p6_apparatus_gate": gate["apparatus_gate"],
        "auto_safe": auto_safe,
        "user_required": user_required,
        "human_layer": human_layer,
        "human_data": gate["human_data_present"],
        "hypotheses": gate["hypotheses"],
        "m3_status": gate["m3_status"],
    }


def _short_probe(url: str, timeout: float = 1.5) -> tuple[int | None, str, str | None]:
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    try:
        with opener.open(url, timeout=timeout) as resp:
            return resp.status, resp.read(262144).decode("utf-8", "replace"), None
    except urllib.error.HTTPError as e:
        return e.code, e.read(262144).decode("utf-8", "replace"), None
    except Exception as e:  # noqa: BLE001
        return None, "", str(e)


def _build_isolated_copy(ice_root: Path, tmp: Path, *, patch: bool = True) -> dict[str, Any]:
    """把 ICE 控制台依赖复制到临时目录，在副本上先打 P7/P10 补丁；绝不写真实 ICE。"""
    src_pkg = ice_root / "ice"
    src_cfg = ice_root / "config" / "ice.json"
    src_console = src_pkg / "cockpit_console.py"
    if not src_console.is_file() or not src_cfg.is_file():
        raise ActivationError(f"找不到 ICE 控制台或配置：{src_console} / {src_cfg}")
    dst = tmp / "ICE"
    (dst / "ice").mkdir(parents=True, exist_ok=True)
    (dst / "config").mkdir(parents=True, exist_ok=True)
    for p in src_pkg.rglob("*.py"):
        if "__pycache__" in p.parts:
            continue
        target = dst / "ice" / p.relative_to(src_pkg)
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(p, target)
    shutil.copy2(src_cfg, dst / "config" / "ice.json")
    console = dst / "ice" / "cockpit_console.py"
    src_md5 = hashlib.md5(src_console.read_bytes()).hexdigest()
    applied = False
    reason = "baseline(no-patch)"
    if patch:
        raw = console.read_bytes()
        text = raw.decode("utf-8")
        eol = "\r\n" if "\r\n" in text else "\n"
        norm = text.replace("\r\n", "\n")
        patched, info = ice_console_patch(norm)
        if info.get("applied"):
            # 保留原 EOL，仅写副本，避免行尾全文件改写
            console.write_bytes(patched.replace("\n", eol).encode("utf-8"))
            applied = True
            reason = "p7-apply-on-sandbox"
        else:
            reason = "p7-already-present-on-source"
    return {
        "sandbox_root": str(dst), "patched": applied, "patch_reason": reason,
        "source_console_md5": src_md5,
        "sandbox_console_md5": hashlib.md5(console.read_bytes()).hexdigest(),
        "source_worktree_untouched": True,
    }


def verify_isolated(ice_root: Path, port: int = 8797, settle: float = 15.0,
                    *, patch: bool = True) -> dict[str, Any]:
    """独立端口启动 ICE 控制台副本（默认先打补丁），只读验证页面与协议；绝不碰 8790。

    就绪判据取静态页面 `/` 200，而不是 `/api/health`：Pi RPC 未就绪时 health 会阻塞超时，
    但页面已正常服务，协议补丁验证不依赖 Pi RPC。补丁只施加在临时副本上，
    finally 必清子进程与临时目录；`patch=False` 可跑未打补丁的基线对照。
    """
    if port == 8790:
        raise ActivationError("禁止连接/占用用户 8790 实例，须用独立端口")
    with tempfile.TemporaryDirectory(prefix="p7-verify-", ignore_cleanup_errors=True) as td:
        sb = _build_isolated_copy(ice_root, Path(td), patch=patch)
        sandbox = Path(sb["sandbox_root"])
        cmd = [sys.executable, "-m", "ice.cockpit_console",
               "--config", str(sandbox / "config" / "ice.json"),
               "--no-open", "--no-start-cockpit", "--port", str(port)]
        env = dict(os.environ)
        env["PYTHONPATH"] = str(sandbox) + (os.pathsep + env["PYTHONPATH"] if env.get("PYTHONPATH") else "")
        proc = subprocess.Popen(cmd, cwd=str(sandbox), env=env,
                                stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, text=True)
        result: dict[str, Any] = {
            "contract": CONTRACT, "port": port, "isolated": True,
            "touched_user_8790": False, "ready": False,
            "patch": patch, "patched": sb["patched"], "patch_reason": sb["patch_reason"],
            "source_console_md5": sb["source_console_md5"],
            "sandbox_console_md5": sb["sandbox_console_md5"],
            "source_worktree_untouched": True, "passed": False,
        }
        try:
            deadline = time.time() + settle
            while time.time() < deadline:
                if proc.poll() is not None:
                    err = (proc.stderr.read() if proc.stderr else "")[-600:]
                    result["error"] = "子进程提前退出：" + err
                    return result
                hcode, html, _ = _short_probe(f"http://127.0.0.1:{port}/")
                if hcode == 200 and 'id="cockpit"' in html:
                    health_code, _, health_err = _short_probe(f"http://127.0.0.1:{port}/api/health", timeout=1.0)
                    unified = "ice:progress-report" in html
                    report_param = "report=1" in html
                    result.update({
                        "ready": True, "html_status": hcode,
                        "health": health_code,
                        "health_note": "pi RPC 未就绪时 health 超时属预期，不阻断静态协议验证"
                        if health_code is None else "ok",
                        "has_cockpit": True,
                        "has_unified_protocol": unified,
                        "has_report_param": report_param,
                        "has_legacy_compat": "ice:live-runs" in html,
                    })
                    result["passed"] = bool(
                        not patch or (sb["patched"] or sb["patch_reason"] == "p7-already-present-on-source")
                        and unified and report_param and result["has_legacy_compat"]
                    )
                    if patch and not result["passed"]:
                        result["error"] = "补丁后独立端口未呈现统一协议或 report=1 参数"
                    return result
                time.sleep(0.4)
            result["error"] = "独立实例在限定时间内未就绪"
            return result
        finally:
            if proc.poll() is None:
                proc.terminate()
                try:
                    proc.wait(timeout=4)
                except subprocess.TimeoutExpired:
                    proc.kill()
                    proc.wait(timeout=2)
            if proc.stderr:
                proc.stderr.close()


def selfcheck() -> int:
    checks = 0

    def ok(cond: bool, msg: str) -> None:
        nonlocal checks
        if not cond:
            raise AssertionError("p7 selfcheck 失败：" + msg)
        checks += 1

    sample = (
        "<html><script>\n"
        'const BACKEND = "__BACKEND__";\n'
        "let cockpitLoaded = false;\n"
        "function openCockpit(taskId) {\n"
        '  $("cockpit").src = BACKEND + "/?t=" + Date.now();\n'
        "  if (taskId) { post(taskId); }\n"
        "}\n"
        "function pushLiveRuns() { postMessage({type:'ice:live-runs'}); }\n"
        "</script></html>\n"
    )
    patched, info = ice_console_patch(sample)
    ok(info["applied"] is True, "增量应可应用")
    ok(URL_NEW in patched and "pushProgressReport()" in patched and "ice:progress-report" in patched,
       "增量应含统一协议转发")
    ok("ice:live-runs" in patched, "旧协议须保留兼容")
    patched2, info2 = ice_console_patch(patched)
    ok(patched2 == patched and info2["already"] is True, "重复应用须幂等")
    reverted, rinfo = revert_ice_console_patch(patched)
    ok(rinfo["reverted"] is True and reverted == sample, "回滚须逐字还原")
    clean, cinfo = revert_ice_console_patch(sample)
    ok(clean == sample and cinfo["already_clean"] is True, "干净文本回滚不改动")

    broken = sample.replace(URL_OLD, "// no iframe")
    rejected = False
    try:
        ice_console_patch(broken)
    except ActivationError:
        rejected = True
    ok(rejected, "缺锚点须拒绝盲改")

    p = plan()
    ok(p["contract"] == CONTRACT and p["human_data"] is False, "plan 分层结构正确")
    ok(all(v == "【真人】待验" for v in p["hypotheses"].values()) and "未完成" in p["m3_status"],
       "激活计划不得转正假设")
    dsh = dsh_install_cmd()
    ok(dsh["requires_user_action"] and "plugin-cli.js" in dsh["command"] and dsh["exe_exists"],
       "DSH 命令须真实且不代执行")
    cl = console_launch_cmd(ROOT.parent / "ICE")
    ok("8790" not in cl["isolated_verify"], "独立验证命令不得指向 8790")
    print(f"P7 selfcheck {checks}/{checks} · plan={p['p6_apparatus_gate']} "
          f"(auto_safe={len(p['auto_safe'])}, user_required={len(p['user_required'])})")
    return 0


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="P7 可执行激活与独立端口联通验证")
    ap.add_argument("--root", type=Path, default=ROOT)
    ap.add_argument("--home", type=Path, default=Path.home())
    ap.add_argument("--ice-root", type=Path, default=None)
    ap.add_argument("--selfcheck", action="store_true")
    sub = ap.add_subparsers(dest="cmd")
    sub.add_parser("plan")
    p = sub.add_parser("ice-console-patch")
    p.add_argument("--check", action="store_true")
    p.add_argument("--emit", action="store_true")
    p.add_argument("--apply", action="store_true")
    p.add_argument("--revert", action="store_true")
    p.add_argument("--allow-dirty", action="store_true", help="允许仅本地应用到并发工作树（绝不自动提交）")
    sub.add_parser("dsh-install-cmd")
    sub.add_parser("console-launch")
    p = sub.add_parser("verify-isolated")
    p.add_argument("--port", type=int, default=8797)
    p.add_argument("--no-patch", action="store_true", help="跑未打补丁的基线对照（默认先在临时副本打补丁）")
    args = ap.parse_args(argv)
    if args.selfcheck:
        return selfcheck()
    ice_root = args.ice_root or (args.root.parent / "ICE")
    if args.cmd == "plan":
        print(json.dumps(plan(args.root, args.home, ice_root), ensure_ascii=False, indent=2))
        return 0
    if args.cmd == "dsh-install-cmd":
        print(json.dumps(dsh_install_cmd(args.root, args.home), ensure_ascii=False, indent=2))
        return 0
    if args.cmd == "console-launch":
        print(json.dumps(console_launch_cmd(ice_root), ensure_ascii=False, indent=2))
        return 0
    if args.cmd == "verify-isolated":
        try:
            v = verify_isolated(ice_root, args.port, patch=not args.no_patch)
            print(json.dumps(v, ensure_ascii=False, indent=2))
            return 0 if v.get("passed") else 2
        except ActivationError as e:
            print(str(e), file=sys.stderr)
            return 2
    if args.cmd == "ice-console-patch":
        path = ice_console_path(ice_root)
        if args.emit:
            print(HELPER + "\n// 在 openCockpit() 中：\n" + URL_NEW + "\n  pushProgressReport();")
            return 0
        if args.check:
            print(json.dumps({"file": str(path), "git_state": git_dirty_status(path),
                              "applied": "ice:progress-report" in path.read_text(encoding="utf-8", errors="replace")},
                             ensure_ascii=False, indent=2))
            return 0
        if args.apply or args.revert:
            try:
                print(json.dumps(apply_patch(ice_root, allow_dirty=args.allow_dirty, revert=args.revert),
                                 ensure_ascii=False, indent=2))
                return 0
            except ActivationError as e:
                print("安全门拒绝：" + str(e), file=sys.stderr)
                return 2
    ap.print_help()
    return 0


if __name__ == "__main__":
    sys.exit(main())
