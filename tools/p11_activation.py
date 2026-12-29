#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
p11_activation.py — P11 宿主落地收口装置层。

定位：
  P7/P8/P9/P10 证明了「控制台补丁可用 → 发出统一报告 → 3D DOM 可见 → 持续跟随」，
  但落地仍卡在三件需用户/ICE 侧执行的事：ICE 并发工作树合并、DSH 活跃 profile
  装载、8790 启动。P11 不碰任何用户工作树/账本/会话，把这些收口成：

  1. status       —— 只读落地核验：P6 体检 + P10 跟随四要素 + 锚点漂移诊断 +
                     DSH 三 profile 核对 + 精确命令清单；
  2. emit-patch   —— 自包含、保留原文件 CRLF 行尾的 unified diff 交付包
                     （git apply 可直接应用，附反向补丁与 sha256 清单），并在
                     临时副本上实测 git apply 逐字等价与逐字回滚；
  3. verify-patch —— 对已产出的交付包重做「应用→逐字节等于 P7 输出→回滚→逐字还原」；
  4. seal         —— 一键封存 P0–P11 装置层证据与剩余人工动作清单。

P11 的关键工程发现：
  真实 ICE `ice/cockpit_console.py` 为 CRLF（3151 行）。P7 的 Path.read_text()
  会做 universal-newline 归一，若直接 apply 会把全文件 3151 行行尾改成 LF，
  造成与最小增量完全不符的全文件 diff。P11 按原文件 EOL 生成补丁，
  使 `git apply` 只改目标行，应用后逐字节等于期望文本。

不可回退的纪律：
  - 全程只读用户工作树；补丁只写到 --out-dir；绝不代表用户执行安装/启动/合并；
  - 装置层激活 ≠ 用户感到进展；H1–H4 恒【真人】待验，M3 恒未完成。

用法：
  D:/tools/Python312/python.exe tools/p11_activation.py status
  D:/tools/Python312/python.exe tools/p11_activation.py emit-patch --out-dir .workbuddy/p11-out
  D:/tools/Python312/python.exe tools/p11_activation.py verify-patch --package .workbuddy/p11-out
  D:/tools/Python312/python.exe tools/p11_activation.py seal --out-dir .workbuddy/p11-out
  D:/tools/Python312/python.exe tools/p11_activation.py --selfcheck
"""
from __future__ import annotations

import argparse
import difflib
import hashlib
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
import p6_acceptance as p6  # noqa: E402
import p7_activate as p7  # noqa: E402

CONTRACT = "p11-host-activation@1"
REL_CONSOLE = "ice/cockpit_console.py"
PLUGIN_NAME = "@xidong-ai/dsh-thinking-map"
FORWARD_NAME = "ice-cockpit-console.p11.patch"
REVERSE_NAME = "ice-cockpit-console.p11.reverse.patch"
MANIFEST_NAME = "p11-patch-manifest.json"
P10_ELEMENTS = {
    "sig_dedup": p7.SIG_LINE,
    "src_change_reset": p7.SRC_LINE,
    "inflight_lock": p7.FLIGHT_LINE,
    "load_hook": p7.LOAD_HOOK,
    "periodic_poll": p7.POLL_HOOK,
    "unified_postmessage": '"ice:progress-report"',
}


class DeliveryError(RuntimeError):
    """锚点漂移、补丁验真失败或安全门不满足时显式拒绝，绝不产出误导交付物。"""


def sha256_text(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def read_with_eol(path: Path) -> tuple[str, str]:
    """只读文本并保留原换行符；不做 universal-newline 隐式改写。"""
    raw = path.read_bytes()
    text = raw.decode("utf-8")
    eol = "\r\n" if "\r\n" in text else "\n"
    return text, eol


def normalize_eol(text: str) -> str:
    return text.replace("\r\n", "\n")


def to_eol(text: str, eol: str) -> str:
    return normalize_eol(text).replace("\n", eol)


def build_unified_patch(before: str, after: str, *, rel_path: str = REL_CONSOLE) -> str:
    """按 before 原有行尾生成标准 unified diff（git apply 可消费）。"""
    eol = "\r\n" if "\r\n" in before else "\n"
    a = to_eol(before, eol).splitlines(keepends=True)
    b = to_eol(after, eol).splitlines(keepends=True)
    lines = difflib.unified_diff(
        a, b,
        fromfile="a/" + rel_path, tofile="b/" + rel_path,
        n=3, lineterm=eol,
    )
    return "".join(lines)


def git_apply_in_temp(source_bytes: bytes, patch_text: str, rel_path: str = REL_CONSOLE) -> tuple[bool, bytes | None, str]:
    """在临时目录真实执行 git apply；绝不触碰源文件。返回 (ok, 结果字节, stderr)。"""
    with tempfile.TemporaryDirectory(prefix="p11-verify-") as td:
        base = Path(td)
        target = base / rel_path
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(source_bytes)
        pf = base / "delivery.patch"
        pf.write_bytes(patch_text.encode("utf-8"))
        # Windows 上 core.autocrlf=true 会让 git apply 把 LF 补丁写成 CRLF，
        # 禁用自动换行转换，确保补丁行尾逐字节决定产物行尾（跨平台可复现）。
        res = subprocess.run(
            ["git", "-c", "core.autocrlf=false", "-c", "core.eol=lf",
             "apply", "delivery.patch"], cwd=str(base),
            capture_output=True, text=True, timeout=20, check=False,
        )
        if res.returncode != 0:
            return False, None, (res.stderr or res.stdout).strip()
        return True, target.read_bytes(), ""


def diagnose_console(ice_root: Path) -> dict[str, Any]:
    """只读诊断 ICE 控制台：落地阶段、P10 四要素、EOL、锚点可应用性。"""
    path = p7.ice_console_path(ice_root)
    out: dict[str, Any] = {
        "file": str(path), "exists": path.is_file(), "eol": None,
        "git_state": "unknown", "stage": "missing", "p10_elements": {},
        "anchors": {}, "applicable": False, "already_applied": False, "reason": "",
    }
    if not path.is_file():
        out["reason"] = "目标文件不存在"
        return out
    raw = path.read_bytes()
    text, eol = read_with_eol(path)
    norm = normalize_eol(text)
    out.update({
        "eol": "CRLF" if eol == "\r\n" else "LF",
        "crlf_lines": text.count("\r\n"),
        "total_lines": norm.count("\n"),
        "git_state": p7.git_dirty_status(path),
        "sha256_source": hashlib.sha256(raw).hexdigest(),
        "p10_elements": {k: (v in norm) for k, v in P10_ELEMENTS.items()},
        "anchors": {
            "url_old": norm.count(p7.URL_OLD),
            "url_new": norm.count(p7.URL_NEW),
            "push_live_runs": "function pushLiveRuns() {" in norm,
            "open_cockpit": "function openCockpit(taskId) {" in norm,
        },
    })
    try:
        patched, info = p7.ice_console_patch(norm)
    except p7.ActivationError as e:
        out.update({"stage": "anchor_drift", "applicable": False, "reason": str(e)})
        return out
    if info.get("already"):
        out.update({"stage": "already_applied", "already_applied": True,
                    "reason": info.get("reason", "统一协议增量已存在"),
                    "p10_complete": all(out["p10_elements"].values())})
        return out
    expected = to_eol(patched, eol).encode("utf-8")
    fwd = build_unified_patch(text, to_eol(patched, eol))
    rev = build_unified_patch(to_eol(patched, eol), text)
    ok, got, err = git_apply_in_temp(raw, fwd)
    ok_rev = False
    if ok and got == expected:
        ok_r, reverted, _ = git_apply_in_temp(expected, rev)
        ok_rev = ok_r and reverted == raw
    out.update({
        "stage": "applicable" if (ok and got == expected and ok_rev) else "apply_unverified",
        "applicable": bool(ok and got == expected and ok_rev),
        "url_replacements": info.get("url_replacements"),
        "reason": err if not ok else ("反向回滚不逐字还原" if not ok_rev else "保留原 EOL 的最小增量可 git apply 并逐字回滚"),
    })
    return out


def emit_package(ice_root: Path, out_dir: Path) -> dict[str, Any]:
    """产出自包含补丁交付包（仅写 out_dir，源文件绝不改）。"""
    diag = diagnose_console(ice_root)
    if not diag["exists"]:
        raise DeliveryError("找不到 ICE 控制台：" + diag["file"])
    if diag["already_applied"]:
        raise DeliveryError("目标已存在统一协议增量；无需再生成补丁（" + diag["reason"] + "）")
    if not diag["applicable"]:
        raise DeliveryError("补丁不可用：" + diag["reason"])
    path = p7.ice_console_path(ice_root)
    raw = path.read_bytes()
    before, eol = read_with_eol(path)
    norm = normalize_eol(before)
    patched_norm, _ = p7.ice_console_patch(norm)
    after = to_eol(patched_norm, eol)
    fwd = build_unified_patch(before, after)
    rev = build_unified_patch(after, before)

    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / FORWARD_NAME).write_bytes(fwd.encode("utf-8"))
    (out_dir / REVERSE_NAME).write_bytes(rev.encode("utf-8"))
    dsh = dsh_install_cmd_hint()
    manifest = {
        "contract": CONTRACT,
        "target_rel": REL_CONSOLE,
        "source_sha256": hashlib.sha256(raw).hexdigest(),
        "patched_sha256": hashlib.sha256(after.encode("utf-8")).hexdigest(),
        "forward_sha256": sha256_text(fwd),
        "reverse_sha256": sha256_text(rev),
        "eol_preserved": diag["eol"],
        "git_state_of_source_at_emit": diag["git_state"],
        "url_replacements": diag["url_replacements"],
        "p10_elements_in_patch": {k: True for k in P10_ELEMENTS},
        "verified_in_temp": True,
        "files": {"forward": FORWARD_NAME, "reverse": REVERSE_NAME},
        "commands": {
            "check": f"cd <ICE_ROOT> && git -c core.autocrlf=false apply --check <{out_dir.resolve().as_posix()}/{FORWARD_NAME}>",
            "apply": f"cd <ICE_ROOT> && git -c core.autocrlf=false apply <{out_dir.resolve().as_posix()}/{FORWARD_NAME}>",
            "revert": f"cd <ICE_ROOT> && git -c core.autocrlf=false apply <{out_dir.resolve().as_posix()}/{REVERSE_NAME}>",
            "verify": f"D:/tools/Python312/python.exe {ROOT.as_posix()}/tools/p11_activation.py verify-patch --package {out_dir.resolve().as_posix()}",
            "after": "重启 8790 控制台，再跑 python tools/p6_acceptance.py --strict",
        },
        "dsh_user_command": dsh["command"],
        "evidence_layer": "装置层（非真人假设结论）",
        "human_boundary": "H1–H4【真人】待验；M3 未完成",
    }
    (out_dir / MANIFEST_NAME).write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    manifest["diagnosis"] = diag
    return manifest


def verify_package(package_dir: Path, ice_root: Path,
                   source_bytes: bytes | None = None) -> dict[str, Any]:
    """对交付包重做真实 git apply + 逐字相等 + 逐字回滚验真。"""
    mf_path = package_dir / MANIFEST_NAME
    if not mf_path.is_file():
        raise DeliveryError("找不到交付清单：" + str(mf_path))
    mf = json.loads(mf_path.read_text(encoding="utf-8"))
    # 补丁文件为 CRLF 时必须按字节读，read_text 的 universal-newline 会改写哈希
    fwd = (package_dir / mf["files"]["forward"]).read_bytes().decode("utf-8")
    rev = (package_dir / mf["files"]["reverse"]).read_bytes().decode("utf-8")
    source = source_bytes if source_bytes is not None else p7.ice_console_path(ice_root).read_bytes()
    checks: dict[str, bool] = {
        "forward_sha256": sha256_text(fwd) == mf["forward_sha256"],
        "reverse_sha256": sha256_text(rev) == mf["reverse_sha256"],
        "source_matches_emit": hashlib.sha256(source).hexdigest() == mf["source_sha256"],
    }
    ok, patched, err = git_apply_in_temp(source, fwd, mf["target_rel"])
    checks["forward_applies"] = bool(ok)
    checks["patched_sha256"] = bool(ok and patched is not None
                                    and hashlib.sha256(patched).hexdigest() == mf["patched_sha256"])
    ok_r, reverted, rev_err = git_apply_in_temp(patched, rev, mf["target_rel"]) if patched else (False, None, "")
    checks["reverse_applies"] = bool(ok_r)
    checks["byte_exact_revert"] = bool(ok_r and reverted == source)
    return {
        "contract": CONTRACT, "package": str(package_dir), "checks": checks,
        "pass": all(checks.values()), "errors": [e for e in (err, rev_err) if e],
    }


def dsh_install_cmd_hint(root: Path = ROOT, home: Path | None = None) -> dict[str, Any]:
    return p7.dsh_install_cmd(root, home)


def inspect_dsh_profiles(home: Path) -> dict[str, Any]:
    """只读核对三处 DSH profile 是否装载插件；绝不代执行安装。"""
    dsh_home = Path(os.environ.get("DSH_HOME", str(home / ".dsh")))
    profiles = {
        "desktop": dsh_home / "profiles" / "desktop" / "package.json",
        "web": dsh_home / "profiles" / "web" / "package.json",
        "harness_web": home / "AppData" / "Roaming" / "dsh-desktop" / "harness" / "profiles" / "web" / "package.json",
    }
    out: dict[str, Any] = {}
    for name, path in profiles.items():
        obj = p6._json_load(path) if path.is_file() else None
        deps = {}
        if isinstance(obj, dict):
            for key in ("dependencies", "devDependencies"):
                d = obj.get(key)
                if isinstance(d, dict):
                    deps.update(d)
        hit = {k: v for k, v in deps.items() if PLUGIN_NAME in k}
        out[name] = {"path": str(path), "exists": path.is_file(),
                     "plugin": hit or None, "loaded": bool(hit)}
    return {"profiles": out, "active_profile": "desktop",
            "active_loaded": out["desktop"]["loaded"],
            "requires_user_action": not out["desktop"]["loaded"]}


def status(root: Path = ROOT, home: Path | None = None, ice_root: Path | None = None,
           live_dir: Path | None = None, probe: Any = None) -> dict[str, Any]:
    """只读落地核验：装置层各环 + 用户/ICE 必做动作 + 真人层边界。"""
    home = home or Path.home()
    ice_root = ice_root or (root.parent / "ICE")
    gate = p6.run(root, home, ice_root, None, live_dir, probe or p6.default_probe)
    diag = diagnose_console(ice_root)
    dsh = inspect_dsh_profiles(home)
    cmd = p7.dsh_install_cmd(root, home)
    launch = p7.console_launch_cmd(ice_root)
    blocking: list[dict[str, str]] = []
    if not diag["already_applied"]:
        blocking.append({
            "owner": "ICE 侧", "id": "ice_console_patch",
            "state": diag["stage"],
            "command": f"D:/tools/Python312/python.exe {ROOT.as_posix()}/tools/p11_activation.py emit-patch --out-dir <OUT> && cd <ICE_ROOT> && git -c core.autocrlf=false apply --check <OUT>/{FORWARD_NAME} && git -c core.autocrlf=false apply <OUT>/{FORWARD_NAME}",
        })
    if not dsh["active_loaded"]:
        blocking.append({"owner": "用户", "id": "dsh_desktop_plugin",
                         "state": "not_installed", "command": cmd["command"]})
    console_ok = next((it["status"] == "ok" for it in gate["items"] if it["id"] == "ice_console_service"), False)
    if not console_ok:
        blocking.append({"owner": "用户/ICE 侧", "id": "ice_console_8790",
                         "state": "not_running", "command": launch["port_8790"]})
    return {
        "contract": CONTRACT,
        "p6_gate": gate["apparatus_gate"],
        "p6_counts": {"ok": sum(i["status"] == "ok" for i in gate["items"]),
                      "warn": sum(i["status"] == "warn" for i in gate["items"]),
                      "missing": sum(i["status"] == "missing" for i in gate["items"]),
                      "pending_human": sum(i["status"] == "pending_human" for i in gate["items"])},
        "console": diag, "dsh": dsh, "blocking_actions": blocking,
        "human_data": gate["human_data_present"],
        "hypotheses": gate["hypotheses"], "m3_status": gate["m3_status"],
        "evidence_layer": "装置层（落地核验）；不回答用户是否感到进展",
    }


def render_status_md(st: dict[str, Any]) -> str:
    c = st["console"]
    lines = [
        "# P11 宿主落地核验报告", "",
        f"- 契约：`{st['contract']}`",
        f"- P6 装置层闸门：**{st['p6_gate']}** "
        f"(ok={st['p6_counts']['ok']}, warn={st['p6_counts']['warn']}, missing={st['p6_counts']['missing']}, "
        f"pending_human={st['p6_counts']['pending_human']})",
        f"- ICE 控制台补丁阶段：**{c['stage']}**（EOL={c['eol']}, git={c['git_state']}, "
        f"url_old={c['anchors'].get('url_old')}, url_new={c['anchors'].get('url_new')}）",
        f"- DSH 活跃 profile `{st['dsh']['active_profile']}` 装载：**{st['dsh']['active_loaded']}**",
        "", "## 剩余落地动作（只读判定，绝不代执行）", "",
        "| 归属 | 项 | 状态 | 命令 |", "|---|---|---|---|",
    ]
    for b in st["blocking_actions"]:
        lines.append(f"| {b['owner']} | `{b['id']}` | {b['state']} | `{b['command']}` |")
    lines += ["", "## 证据边界（不可放松）", "",
              "- 以上全属【装置层】，只回答「工具链/协议/服务是否落地」，不回答「用户是否感到进展」。",
              "- 假设：" + " / ".join(f"{k} {v}" for k, v in st["hypotheses"].items()),
              f"- M3：**{st['m3_status']}**。", ""]
    return "\n".join(lines)


def seal(root: Path = ROOT, home: Path | None = None, ice_root: Path | None = None,
         out_dir: Path | None = None, live_dir: Path | None = None) -> dict[str, Any]:
    st = status(root, home, ice_root, live_dir)
    artifact = {
        "contract": CONTRACT, "stage": "P11_DEVICE_LAYER_SEAL",
        "status": st,
        "apparatus_verified": [
            "P0 宿主配置激活", "P1 单一内核与 ICE 解耦", "P2 零入参自动取数",
            "P3 统一协议 progress-report@1", "P4 真人装置层与绑定",
            "P5 归集/统计/M3 回填草稿", "P6 全宿主只读闸门与 ICE 协议入口",
            "P7 可执行激活与独立端口验证", "P8 沙箱 E2E 与 8770 回环 CORS",
            "P9 消费侧 DOM 可见性", "P10 持续跟随与死界面防护",
            "P11 保留 EOL 的自包含补丁交付 + 只读落地核验",
        ],
        "device_layer_complete": not st["blocking_actions"],
        "remaining_user_actions": st["blocking_actions"],
        "human_layer": {
            "data_present": st["human_data"],
            "hypotheses": st["hypotheses"], "m3_status": st["m3_status"],
            "decision": "真人 M2 A/B + RQ5 H4.1 未采；不得宣布 M3 完成或任何 H1–H4 成立",
        },
    }
    if out_dir:
        out_dir.mkdir(parents=True, exist_ok=True)
        (out_dir / "p11-result.json").write_text(
            json.dumps(artifact, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        (out_dir / "p11-result.md").write_text(render_status_md(st), encoding="utf-8")
    return artifact


def selfcheck() -> int:
    checks = 0

    def ok(cond: bool, msg: str) -> None:
        nonlocal checks
        if not cond:
            raise AssertionError("p11 selfcheck 失败：" + msg)
        checks += 1

    sample = (
        "# ruff: noqa: E501\r\n"
        'const BACKEND = "http://127.0.0.1:8770";\r\n'
        "let cockpitLoaded = false;\r\n"
        "function openCockpit(taskId) {\r\n"
        '  $("cockpit").src = BACKEND + "/?t=" + Date.now();\r\n'
        "  if (taskId) { post(taskId); }\r\n"
        "}\r\n"
        "function pushLiveRuns() { postMessage({type:'ice:live-runs'}); }\r\n"
    ).encode("utf-8")

    with tempfile.TemporaryDirectory(prefix="p11-sc-") as td:
        base = Path(td)
        ice = base / "ICE"
        (ice / "ice").mkdir(parents=True)
        src = ice / "ice" / "cockpit_console.py"
        src.write_bytes(sample)
        out = base / "out"
        mf = emit_package(ice, out)
        ok(mf["eol_preserved"] == "CRLF", "CRLF 行尾须保留")
        ok(mf["verified_in_temp"] is True, "交付包须经临时 git apply 验真")
        ok("apply" in mf["commands"]["apply"] and "core.autocrlf=false" in mf["commands"]["apply"]
           and "8790" not in mf["commands"]["check"],
           "命令须自包含、禁用 autocrlf 且不碰用户 8790")
        ok(src.read_bytes() == sample, "emit-patch 绝不修改源文件")
        v = verify_package(out, ice, source_bytes=sample)
        ok(v["pass"] and all(v["checks"].values()), "交付包应用/回滚须逐字验真")
        diag = diagnose_console(ice)
        ok(diag["stage"] == "applicable" and diag["applicable"], "未应用时诊断 applicable")
        ok(all(P10_ELEMENTS[k] in (out / FORWARD_NAME).read_text(encoding="utf-8") for k in P10_ELEMENTS),
           "补丁须含 P10 四要素")
        # 应用后诊断 already_applied
        applied, applied_bytes, err = git_apply_in_temp(sample, (out / FORWARD_NAME).read_bytes().decode("utf-8"))
        ok(applied and applied_bytes is not None, "临时应用成功：" + err)
        src.write_bytes(applied_bytes)
        diag2 = diagnose_console(ice)
        ok(diag2["stage"] == "already_applied" and diag2["p10_complete"], "应用后诊断 already_applied")
        rejected = False
        try:
            emit_package(ice, out)
        except DeliveryError:
            rejected = True
        ok(rejected, "已应用时拒绝重复生成补丁")
        # 锚点漂移拒绝
        src.write_bytes(sample.replace(b"function pushLiveRuns() {", b"// drifted"))
        diag3 = diagnose_console(ice)
        ok(diag3["stage"] == "anchor_drift" and not diag3["applicable"], "锚点漂移须拒绝")

    dsh = inspect_dsh_profiles(Path.home())
    ok(isinstance(dsh["profiles"], dict) and len(dsh["profiles"]) == 3, "DSH 三 profile 只读核对")
    sealed = seal(ROOT, Path.home(), ROOT.parent / "ICE")
    ok(all(v == "【真人】待验" for v in sealed["human_layer"]["hypotheses"].values())
       and "未完成" in sealed["human_layer"]["m3_status"], "封存不得转正假设")
    ok(sealed["contract"] == CONTRACT, "封存契约正确")
    print(f"P11 selfcheck {checks}/{checks} · 装置层封存={sealed['device_layer_complete']} "
          f"· 剩余人工动作={len(sealed['remaining_user_actions'])}")
    return 0


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="P11 宿主落地收口：自包含补丁交付 + 只读落地核验")
    ap.add_argument("--root", type=Path, default=ROOT)
    ap.add_argument("--home", type=Path, default=Path.home())
    ap.add_argument("--ice-root", type=Path, default=None)
    ap.add_argument("--live-dir", type=Path, default=None)
    ap.add_argument("--selfcheck", action="store_true")
    sub = ap.add_subparsers(dest="cmd")
    sub.add_parser("status")
    p = sub.add_parser("emit-patch")
    p.add_argument("--out-dir", type=Path, default=ROOT / ".workbuddy" / "p11-out")
    p = sub.add_parser("verify-patch")
    p.add_argument("--package", type=Path, default=ROOT / ".workbuddy" / "p11-out")
    p = sub.add_parser("seal")
    p.add_argument("--out-dir", type=Path, default=ROOT / ".workbuddy" / "p11-out")
    args = ap.parse_args(argv)
    if args.selfcheck:
        return selfcheck()
    ice_root = args.ice_root or (args.root.parent / "ICE")
    try:
        if args.cmd == "status":
            print(render_status_md(status(args.root, args.home, ice_root, args.live_dir)))
            return 0
        if args.cmd == "emit-patch":
            print(json.dumps(emit_package(ice_root, args.out_dir), ensure_ascii=False, indent=2))
            return 0
        if args.cmd == "verify-patch":
            v = verify_package(args.package, ice_root)
            print(json.dumps(v, ensure_ascii=False, indent=2))
            return 0 if v["pass"] else 2
        if args.cmd == "seal":
            s = seal(args.root, args.home, ice_root, args.out_dir, args.live_dir)
            print(json.dumps({"contract": s["contract"], "device_layer_complete": s["device_layer_complete"],
                              "remaining_user_actions": len(s["remaining_user_actions"]),
                              "human_layer": s["human_layer"]}, ensure_ascii=False, indent=2))
            return 0
    except DeliveryError as e:
        print("交付拒绝：" + str(e), file=sys.stderr)
        return 2
    ap.print_help()
    return 0


if __name__ == "__main__":
    sys.exit(main())
