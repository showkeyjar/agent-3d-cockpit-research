#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
p6_acceptance.py — P6 全宿主端到端验收闸门（只读装置层）。

定位：
  P0 激活修复 → P1 内核收敛 → P2 零入参取数 → P3 协议收敛 →
  P4 真人装置层绑定 → P5 真人数据归集与统计 →
  P6 一键体检「到底能不能用起来、断在哪一环、怎么修」（本模块）。

不可回退的纪律：
  - 全程只读：不写宿主配置、不写账本、不改服务、不生成任何完成信号。
  - 分层判定：L0 契约 / L1 宿主激活 / L2 服务与协议 / L3 真人数据。
  - 装置层通过 ≠ 真人假设成立；H1.1 / H1.2 / H2.1 / H2.2 / H3.1 / H4.1
    恒为【真人】待验，M3 恒为「未完成（待真人数据与人工复核）」。
  - 缺失项只报事实与具体修复指令，绝不猜测或补造状态。

用法：
  D:/tools/Python312/python.exe tools/p6_acceptance.py
  D:/tools/Python312/python.exe tools/p6_acceptance.py --data-dir D:/path/to/exports --out-dir D:/path/to/out
  D:/tools/Python312/python.exe tools/p6_acceptance.py --selfcheck
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import sys
import tomllib
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any, Callable

ROOT = Path(__file__).resolve().parents[1]
GATE_CONTRACT = "p6-acceptance-gate@1"
REPORT_SCHEMA = "progress-report@1"
CORE_CONTRACT = "progress-core@1"

STATUS_ORDER = {"ok": 0, "warn": 1, "missing": 2, "pending_human": 3, "unknown": 4}
HYPOTHESES = ("H1.1", "H1.2", "H2.1", "H2.2", "H3.1", "H4.1")

DSH_INSTALL_HINT = (
    'DSH_HOME=<home> "<DSH NEXT.exe>" --expose-internals '
    '"<DSH NEXT/resources/app.asar/lib/plugin-cli.js>" desktop add ./dsh-plugin'
)


class ProbeResult(dict):
    """HTTP 探测结果；status=None 表示连接失败。"""


def default_probe(url: str, timeout: float = 8.0) -> ProbeResult:
    """绕过系统代理探活本机 HTTP（本机 HTTP_PROXY 会把 127.0.0.1 误转发出去）。

    8770 在推理忙时单次 /api/health 可超过 4 秒，超时/连接错误重试一次，避免瞬时抖动误判宕机。
    """
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    last = ProbeResult(status=None, body="", error="unknown")
    for _ in range(2):
        try:
            with opener.open(url, timeout=timeout) as resp:
                return ProbeResult(status=resp.status, body=resp.read(65536).decode("utf-8", "replace"), error=None)
        except urllib.error.HTTPError as e:
            return ProbeResult(status=e.code, body=e.read(65536).decode("utf-8", "replace"), error=None)
        except Exception as e:  # noqa: BLE001 - 只读体检须把任何连接异常转成事实
            last = ProbeResult(status=None, body="", error=str(e))
    return last


def _item(layer: str, ident: str, title: str, status: str, evidence: str, fix: str = "") -> dict[str, str]:
    return {"layer": layer, "id": ident, "title": title, "status": status, "evidence": evidence, "fix": fix}


def _contains(path: Path, needle: str) -> bool:
    try:
        return needle in path.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return False


def _md5(path: Path) -> str | None:
    try:
        return hashlib.md5(path.read_bytes()).hexdigest()
    except OSError:
        return None


def _json_load(path: Path) -> dict[str, Any] | None:
    try:
        obj = json.loads(path.read_text(encoding="utf-8-sig"))
        return obj if isinstance(obj, dict) else None
    except (OSError, ValueError):
        return None


def check_contract_layer(root: Path, live_dir: Path | None = None) -> list[dict[str, str]]:
    """L0：契约版本与跨语言镜像是否齐备。"""
    out: list[dict[str, str]] = []
    schema = root / "contracts" / "progress-report@1.schema.json"
    obj = _json_load(schema)
    props = obj.get("properties", {}) if isinstance(obj, dict) else {}
    declared = props.get("schema", {}).get("const") if isinstance(props.get("schema"), dict) else None
    ok = bool(obj and declared == REPORT_SCHEMA)
    out.append(_item(
        "L0_CONTRACT", "report_schema", "progress-report@1 契约文件",
        "ok" if ok else "missing",
        f"{schema.relative_to(root)} · properties.schema.const={declared or '缺失'}",
        "" if ok else "恢复 contracts/progress-report@1.schema.json",
    ))

    core = root / "progress_core" / "__init__.py"
    ok = _contains(core, CORE_CONTRACT)
    out.append(_item(
        "L0_CONTRACT", "core_contract", "progress-core@1 单一判据内核",
        "ok" if ok else "missing",
        f"progress_core/__init__.py · {CORE_CONTRACT if ok else '找不到契约标记'}",
        "" if ok else "恢复 progress_core 包",
    ))

    node_mirror = root / "dsh-plugin" / "lib" / "report-contract.js"
    ok = _contains(node_mirror, REPORT_SCHEMA)
    out.append(_item(
        "L0_CONTRACT", "node_mirror", "Node/浏览器同源报告镜像",
        "ok" if ok else "missing",
        f"dsh-plugin/lib/report-contract.js · {REPORT_SCHEMA if ok else '找不到契约标记'}",
        "" if ok else "恢复 dsh-plugin/lib/report-contract.js",
    ))

    for ident, rel in (
        ("p4_python", "tools/p4_apparatus.py"),
        ("p4_browser", "tools/p4-report-bind.js"),
        ("p5_analysis", "tools/p5_analysis.py"),
        ("p6_gate", "tools/p6_acceptance.py"),
    ):
        p = root / rel
        out.append(_item(
            "L0_CONTRACT", ident, rel,
            "ok" if p.is_file() else "missing",
            f"存在={p.is_file()}",
            "" if p.is_file() else f"恢复 {rel}",
        ))

    if live_dir is not None:
        pairs = [("index.html", "prototype/index.html", "index.html"),
                 ("backend/server.py", "prototype/backend/server.py", "server.py"),
                 ("workbuddy-mcp/thinking_map_core.py", "workbuddy-mcp/thinking_map_core.py",
                  "thinking_map_core.py")]
        bad = [label for live_rel, rel, label in pairs
               if _md5(root / rel) != _md5(live_dir / live_rel)]
        out.append(_item(
            "L0_CONTRACT", "repo_live_sync", "repo ↔ LIVE 核心文件一致",
            "ok" if not bad else "warn",
            f"live_dir={live_dir} · 不一致={bad or '无'}",
            "" if not bad else "同步上述文件到 LIVE 并重启 uvicorn",
        ))
    return out


def _mcp_servers(path: Path) -> dict[str, Any]:
    obj = _json_load(path)
    servers = (obj or {}).get("mcpServers")
    return servers if isinstance(servers, dict) else {}


def check_host_layer(home: Path, root: Path, ice_root: Path) -> list[dict[str, str]]:
    """L1：本地智能体工具与 ICE 的宿主激活状态。"""
    out: list[dict[str, str]] = []
    hosts = (
        ("workbuddy_mcp", "WorkBuddy MCP", home / ".workbuddy" / "mcp.json"),
        ("claude_code_mcp", "Claude Code MCP", root / ".mcp.json"),
    )
    for ident, title, path in hosts:
        servers = _mcp_servers(path)
        missing = [k for k in ("thinking-map", "ice") if k not in servers]
        out.append(_item(
            "L1_HOST", ident, title + " 注册",
            "ok" if not missing else "missing",
            f"{path} · 已注册={sorted(servers)} · 缺={missing or '无'}",
            "" if not missing else "刷新连接器/重开会话；按诊断文档 P0 补齐注册",
        ))

    codex = home / ".codex" / "config.toml"
    try:
        toml = tomllib.loads(codex.read_text(encoding="utf-8")) if codex.is_file() else {}
        servers = toml.get("mcp_servers", {})
        missing = [k for k in ("thinking-map", "ice") if k not in servers]
        status = "ok" if not missing else "missing"
        ev = f"{codex} · 已注册={sorted(servers)} · 缺={missing or '无'}"
    except (OSError, ValueError) as e:
        status, ev = "warn", f"{codex} · 解析失败：{e}"
    out.append(_item(
        "L1_HOST", "codex_mcp", "Codex MCP 注册", status, ev,
        "" if status == "ok" else "修复 config.toml 并重启 Codex",
    ))

    ice_cfg = ice_root / "config" / "ice.json"
    cfg = _json_load(ice_cfg)
    cockpit = (cfg or {}).get("cockpit", {}) if isinstance(cfg, dict) else {}
    ok = bool(cfg and cockpit.get("backend") == "http://127.0.0.1:8770")
    out.append(_item(
        "L1_HOST", "ice_config", "ICE cockpit 配置指向 8770",
        "ok" if ok else "missing",
        f"{ice_cfg} · backend={cockpit.get('backend')} · console_port={cockpit.get('console_port')}",
        "" if ok else "恢复 config/ice.json 的 cockpit.backend",
    ))

    dsh_home = Path(os.environ.get("DSH_HOME", str(home / ".dsh")))
    active = os.environ.get("DSH_PROFILE", "desktop")
    pkg = dsh_home / "profiles" / active / "package.json"
    dsh_pkg = _json_load(pkg) or {}
    deps = dsh_pkg.get("dependencies", {}) if isinstance(dsh_pkg.get("dependencies"), dict) else {}
    plugin_pkg = _json_load(root / "dsh-plugin" / "package.json") or {}
    plugin_ver = plugin_pkg.get("version", "?")
    installed = any("dsh-thinking-map" in str(k) or "dsh-plugin" in str(k) for k in deps)
    out.append(_item(
        "L1_HOST", "dsh_plugin", f"DSH 活跃 profile ({active}) 装载 dsh-plugin {plugin_ver}",
        "ok" if installed else "warn",
        f"{pkg} · dependencies 命中={sorted(k for k in deps if 'thinking-map' in k or 'dsh-plugin' in k) or '无'}",
        "" if installed else DSH_INSTALL_HINT,
    ))
    return out


def check_service_layer(
    root: Path,
    ice_root: Path,
    probe: Callable[[str], ProbeResult] = default_probe,
) -> list[dict[str, str]]:
    """L2：8770 服务、统一载荷与 ICE 控制台协议衔接。"""
    out: list[dict[str, str]] = []
    health = probe("http://127.0.0.1:8770/api/health")
    ok = health.get("status") == 200
    out.append(_item(
        "L2_SERVICE", "backend_health", "3D 后端 8770 探活",
        "ok" if ok else "missing",
        f"HTTP {health.get('status')}" + (f" · {health.get('error')}" if health.get("error") else ""),
        "" if ok else "python tools/open_cockpit.py（或双击桌面独立常驻启动器）",
    ))

    rep = probe("http://127.0.0.1:8770/api/progress-report/auto?tail=6&tools=2")
    payload = None
    try:
        payload = json.loads(rep.get("body") or "{}")
    except ValueError:
        pass
    rep_obj = (payload or {}).get("report") if isinstance(payload, dict) else None
    schema_ok = isinstance(rep_obj, dict) and rep_obj.get("schema") == REPORT_SCHEMA
    summary = (rep_obj or {}).get("summary", {}) if isinstance(rep_obj, dict) else {}
    out.append(_item(
        "L2_SERVICE", "unified_report", "GET /api/progress-report/auto 产出统一只读载荷",
        "ok" if schema_ok else "missing",
        (f"HTTP {rep.get('status')} · schema={rep_obj.get('schema') if isinstance(rep_obj, dict) else None}"
         f" · decisions={summary.get('decisions')} · dropped={summary.get('dropped')}"
         if schema_ok else f"HTTP {rep.get('status')} · 非 {REPORT_SCHEMA} 载荷"),
        "" if schema_ok else "同步 progress_core 与 backend/server.py 到 LIVE 并重启 uvicorn",
    ))

    index = root / "prototype" / "index.html"
    has = _contains(index, "ice:progress-report") and _contains(index, "applyProgressReport")
    out.append(_item(
        "L2_SERVICE", "three_d_consumer", "3D 前端消费 ice:progress-report",
        "ok" if has else "missing",
        f"prototype/index.html · 处理器={'在' if has else '缺'}",
        "" if has else "同步 prototype/index.html 到 LIVE",
    ))

    bridge = ice_root / "ice" / "cockpit_bridge.py"
    has = _contains(bridge, "def progress_report_postmessage")
    out.append(_item(
        "L2_SERVICE", "ice_bridge", "ICE 桥接产出 progress-report@1 postMessage",
        "ok" if has else "missing",
        f"ice/cockpit_bridge.py · progress_report_postmessage={'在' if has else '缺'}",
        "" if has else "同步 ICE 仓 16294b1",
    ))

    console = ice_root / "ice" / "cockpit_console.py"
    has = _contains(console, "ice:progress-report")
    out.append(_item(
        "L2_SERVICE", "ice_console_protocol", "ICE 控制台转发统一协议",
        "ok" if has else "warn",
        f"ice/cockpit_console.py · ice:progress-report={'在' if has else '缺（仍走兼容 ice:live-runs）'}",
        "" if has else "工作树稳定后用 ice/cockpit_report.py::console_patch_snippet() 最小增量接入",
    ))

    console_http = probe("http://127.0.0.1:8790/")
    ok = console_http.get("status") == 200
    out.append(_item(
        "L2_SERVICE", "ice_console_service", "ICE 控制台 8790 探活",
        "ok" if ok else "warn",
        f"HTTP {console_http.get('status')}" + (f" · {console_http.get('error')}" if console_http.get("error") else ""),
        "" if ok else "按需启动 ICE 控制台（8790 未运行不是 8770 宕机）",
    ))
    return out


def check_human_layer(data_dir: Path | None) -> list[dict[str, str]]:
    """L3：真人数据是否到位；绝不把装置就绪写成假设成立。"""
    if data_dir is None or not data_dir.is_dir():
        return [_item(
            "L3_HUMAN", "human_data", "真人 M2 / RQ5 数据",
            "pending_human",
            "未提供归集目录或未采集；H1–H4 全部保持【真人】待验",
            "按 docs/P4-HUMAN-APPARATUS.md 采集，再跑 python tools/p5_analysis.py --dir <归集目录>",
        )]
    files = [p for p in data_dir.rglob("*")
             if p.is_file() and p.suffix.lower() in (".csv", ".json")]
    bundle = [p for p in files if p.suffix.lower() == ".json" and "bundle" in p.name.lower()]
    rq5 = [p for p in files if p not in bundle and "rq5" in p.name.lower()]
    m2 = [p for p in files if p not in bundle and p not in rq5
          and ("m-" in p.name.lower() or "m2" in p.name.lower())]
    total = len(m2) + len(rq5) + len(bundle)
    return [_item(
        "L3_HUMAN", "human_data", "真人 M2 / RQ5 数据归集",
        "pending_human" if total == 0 else "ok",
        (f"目录={data_dir} · M2={len(m2)} · RQ5={len(rq5)} · P4绑定包={len(bundle)}"
         + ("；未采到真人记录" if total == 0 else "；仅代表文件存在，须跑 P5 统计与人工复核")),
        "" if total else "按 docs/P4-HUMAN-APPARATUS.md 采集，再跑 python tools/p5_analysis.py --dir <归集目录>",
    )]


def evaluate(items: list[dict[str, str]]) -> dict[str, Any]:
    """严格分层汇总：装置层与真人假设层绝不混算。"""
    by_status = {k: sum(1 for it in items if it["status"] == k) for k in STATUS_ORDER}
    apparatus = [it for it in items if it["layer"] != "L3_HUMAN"]
    blockers = [it["id"] for it in apparatus if it["status"] == "missing"]
    warnings = [it["id"] for it in apparatus if it["status"] == "warn"]
    gate = "blocked" if blockers else ("partial" if warnings else "ready")
    human = [it for it in items if it["layer"] == "L3_HUMAN"]
    human_ready = bool(human) and all(it["status"] == "ok" for it in human)
    return {
        "contract": GATE_CONTRACT,
        "apparatus_gate": gate,
        "apparatus_counts": by_status,
        "blockers": blockers,
        "warnings": warnings,
        "human_data_present": human_ready,
        "hypotheses": {h: "【真人】待验" for h in HYPOTHESES},
        "m3_status": "未完成（待真人数据与人工复核）",
        "items": items,
    }


def render_md(report: dict[str, Any]) -> str:
    """输出可读体检报告；结论固定保留证据边界。"""
    lines = [
        "# P6 全宿主端到端验收报告",
        "",
        f"- 契约：`{report['contract']}`",
        f"- 装置层闸门：**{report['apparatus_gate']}**"
        f"（missing={report['apparatus_counts']['missing']}, warn={report['apparatus_counts']['warn']}, "
        f"ok={report['apparatus_counts']['ok']}）",
        f"- 真人数据：`{'已发现导出文件（待 P5 统计与人工复核）' if report['human_data_present'] else '未采集'}`",
        "",
        "## 逐项体检",
        "",
        "| 层 | 项 | 状态 | 证据 | 修复指引 |",
        "|---|---|---|---|---|",
    ]
    for it in report["items"]:
        lines.append(f"| {it['layer']} | {it['title']} | {it['status']} | {it['evidence']} | {it['fix'] or '—'} |")
    lines += [
        "",
        "## 证据边界（不可放松）",
        "",
        f"- 装置层闸门只回答「工具链/协议/服务是否接通」，不回答「用户是否感到进展」。",
        f"- 假设状态：" + " / ".join(f"{k} {v}" for k, v in report["hypotheses"].items()),
        f"- M3：**{report['m3_status']}**。",
        "",
    ]
    return "\n".join(lines)


def run(
    root: Path = ROOT,
    home: Path | None = None,
    ice_root: Path | None = None,
    data_dir: Path | None = None,
    live_dir: Path | None = None,
    probe: Callable[[str], ProbeResult] = default_probe,
) -> dict[str, Any]:
    home = home or Path.home()
    ice_root = ice_root or (root.parent / "ICE")
    items = (
        check_contract_layer(root, live_dir)
        + check_host_layer(home, root, ice_root)
        + check_service_layer(root, ice_root, probe)
        + check_human_layer(data_dir)
    )
    return evaluate(items)


def selfcheck() -> int:
    """离线自检：纯函数分层判定 + 不编造假设 + 真实环境只读体检可用。"""
    checks = 0

    def ok(cond: bool, msg: str) -> None:
        nonlocal checks
        if not cond:
            raise AssertionError("selfcheck 失败：" + msg)
        checks += 1

    # 全 ok 装置层 + 无真人数据
    base = [_item("L0_CONTRACT", "a", "a", "ok", "e"), _item("L2_SERVICE", "b", "b", "ok", "e")]
    r = evaluate(base + check_human_layer(None))
    ok(r["apparatus_gate"] == "ready", "全 ok 应 ready")
    ok(r["human_data_present"] is False, "无数据不得报真人就绪")
    ok(all(v == "【真人】待验" for v in r["hypotheses"].values()), "装置通过不得转正假设")
    ok("未完成" in r["m3_status"], "M3 不得完成")
    ok("【真人】待验" in render_md(r), "报告须含证据边界")

    # warn / missing 分层
    r2 = evaluate([_item("L2_SERVICE", "x", "x", "warn", "e"), _item("L1_HOST", "y", "y", "missing", "e")]
                  + check_human_layer(None))
    ok(r2["apparatus_gate"] == "blocked" and r2["blockers"] == ["y"] and r2["warnings"] == ["x"], "缺项须阻断")
    ok(r2["human_data_present"] is False, "缺项不影响真人层独立判定")

    # 真人层 ok 也绝不转正假设
    r3 = evaluate(base + [_item("L3_HUMAN", "human_data", "h", "ok", "e")])
    ok(r3["human_data_present"] is True and all(v == "【真人】待验" for v in r3["hypotheses"].values()),
       "有真人文件也不得自动转正假设")

    # 真实环境只读 smoke（允许任何装置状态，只要求结构完整、可渲染）
    live = run()
    ok(live["contract"] == GATE_CONTRACT and len(live["items"]) >= 12, "真实体检结构完整")
    ok("未完成" in live["m3_status"], "真实体检 M3 不得完成")
    print(f"P6 selfcheck {checks}/{checks} · 实跑装置闸门={live['apparatus_gate']} "
          f"(missing={len(live['blockers'])}, warn={len(live['warnings'])})")
    return 0


def main(argv: list[str] | None = None, probe: Callable[[str], ProbeResult] | None = None) -> int:
    ap = argparse.ArgumentParser(description="P6 全宿主端到端只读验收闸门")
    ap.add_argument("--root", type=Path, default=ROOT)
    ap.add_argument("--home", type=Path, default=Path.home())
    ap.add_argument("--ice-root", type=Path, default=None)
    ap.add_argument("--live-dir", type=Path, default=None, help="可选：核对 repo↔LIVE 核心文件 md5")
    ap.add_argument("--data-dir", type=Path, default=None, help="可选：真人导出归集目录")
    ap.add_argument("--out-dir", type=Path, default=None, help="输出 p6-result.json / p6-result.md")
    ap.add_argument("--strict", action="store_true", help="装置层存在 missing 时返回非零")
    ap.add_argument("--selfcheck", action="store_true")
    args = ap.parse_args(argv)
    if args.selfcheck:
        return selfcheck()
    report = run(args.root, args.home, args.ice_root, args.data_dir, args.live_dir,
                 probe or default_probe)
    md = render_md(report)
    if args.out_dir:
        args.out_dir.mkdir(parents=True, exist_ok=True)
        (args.out_dir / "p6-result.json").write_text(
            json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        (args.out_dir / "p6-result.md").write_text(md, encoding="utf-8")
    print(md)
    return 1 if (args.strict and report["apparatus_gate"] == "blocked") else 0


if __name__ == "__main__":
    sys.exit(main())
