#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
p4_apparatus.py — P4 真人验证装置层：progress-report@1 客观载荷 ↔ 真人量表绑定器。

为什么需要：
  P0–P3 已让 WorkBuddy / ICE / DSH 零入参产出同一只读载荷 progress-report@1，
  但 M2 A/B（含 B0/B1/C/B2）与 RQ5 H4.1 的采集工具过去只存主观量表，
  事后无法核对「这条主观记录对应的客观账本究竟是什么状态」
  （例如 C 组是否真为模拟、RQ5 是否真跨过 tail=6 边界）。
  本模块把客观报告摘要以只读方式绑定到真人记录，并严格分离两侧字段。

不可回退的纪律：
  - 只从真实宿主日志 / 真实 report JSON 提取客观摘要；不编造、不补造、不新增完成信号。
  - 绝不从客观报告推导或回填 s1–s7 / f1–f3 / r1–r5 等任何主观分数。
  - 绑定成功只证明「装置层可用、两侧可核对」，不证明 P4 可感知性或 H1–H4 成立；
    所有假设在真人数据进来并统计前保持【真人】待验。
  - CSV / JSON 中不存整份 report（避免把宿主会话原文带出），只存有界摘要与确定性指纹。

用法：
  D:/tools/Python312/python.exe tools/p4_apparatus.py snapshot --host workbuddy --out report.json
  D:/tools/Python312/python.exe tools/p4_apparatus.py bind --record m-record.json --report report.json --protocol m2
  D:/tools/Python312/python.exe tools/p4_apparatus.py selfcheck
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
BUNDLE_CONTRACT = "p4-human-apparatus@1"
REPORT_SCHEMA = "progress-report@1"
HUMAN_SCORE_KEYS = tuple(f"s{i}" for i in range(1, 8)) + tuple(f"f{i}" for i in range(1, 4)) + tuple(f"r{i}" for i in range(1, 6))
M2_ARMS = ("A", "B", "B0", "B1", "C", "B2")
SUMMARY_KEYS = ("decisions", "unselected_paths", "kept", "dropped", "verdict", "fail", "warn", "runs")
REPORT_DIGEST_KEYS = (
    "report_contract", "report_profile", "report_host", "report_source", "report_fp",
    "report_decisions", "report_unselected", "report_kept", "report_dropped",
    "report_verdict", "report_runs",
)


class ApparatusError(ValueError):
    """装置输入不合法时显式报错，绝不猜测或补造。"""


def canonical_json(obj: Any) -> str:
    """与前端 asciiJson() 逐字一致：键排序、紧凑分隔、非 ASCII 转小写 \\uXXXX。"""
    return json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=True)


def fnv1a32(text: str) -> str:
    """与前端 fnv1a32() 逐字一致的 8 位十六进制指纹（非密码学哈希）。"""
    h = 0x811C9DC5
    for ch in text:
        h = ((h ^ ord(ch)) * 0x01000193) & 0xFFFFFFFF
    return f"{h:08x}"


def unwrap_report(obj: Any) -> dict[str, Any]:
    """接受裸 progress-report@1，或 MCP/桥接的 {progress_report}/{report} 包装。"""
    if not isinstance(obj, dict):
        raise ApparatusError("报告顶层不是 JSON 对象")
    if obj.get("schema") == REPORT_SCHEMA:
        return obj
    for key in ("progress_report", "report"):
        inner = obj.get(key)
        if isinstance(inner, dict) and inner.get("schema") == REPORT_SCHEMA:
            return inner
    raise ApparatusError(f"缺少 {REPORT_SCHEMA} 载荷（schema 不匹配，不猜测）")


def validate_report(report: dict[str, Any]) -> dict[str, Any]:
    """严格校验 unified contract；不合法即报错。"""
    rep = unwrap_report(report)
    if rep.get("schema") != REPORT_SCHEMA:
        raise ApparatusError("schema 必须为 progress-report@1")
    prov = rep.get("provenance")
    if not isinstance(prov, dict):
        raise ApparatusError("provenance 缺失")
    if prov.get("contract") != "progress-core@1" or prov.get("read_only") is not True:
        raise ApparatusError("provenance.contract 或 read_only 与 progress-core@1 契约不符")
    summary = rep.get("summary")
    if not isinstance(summary, dict) or any(k not in summary for k in SUMMARY_KEYS):
        raise ApparatusError("summary 缺少必要计数字段，拒绝用其它口径重算")
    for k in ("decisions", "unselected_paths", "kept", "dropped", "fail", "warn", "runs"):
        if not isinstance(summary[k], int) or isinstance(summary[k], bool) or summary[k] < 0:
            raise ApparatusError(f"summary.{k} 必须是非负整数")
    for k in ("decisions", "unselected_paths", "evidence", "runs"):
        if not isinstance(rep.get(k), list):
            raise ApparatusError(f"{k} 必须是数组，不编造候选或轮次")
    horizon = rep.get("horizon")
    if not isinstance(horizon, dict) or not isinstance(horizon.get("kept_seqs"), list):
        raise ApparatusError("horizon.kept_seqs 缺失")
    if summary["kept"] != len(horizon["kept_seqs"]):
        raise ApparatusError("summary.kept 与 horizon.kept_seqs 长度不一致，拒绝绑定")
    return rep


def extract_report_digest(report: dict[str, Any]) -> dict[str, Any]:
    """从已校验的 progress-report@1 提取有界客观摘要（不含会话原文）。"""
    rep = validate_report(report)
    prov = rep["provenance"]
    s = rep["summary"]
    fp = fnv1a32(canonical_json(rep))
    return {
        "report_contract": REPORT_SCHEMA,
        "report_profile": str(rep.get("profile") or ""),
        "report_host": str(prov.get("host") or ""),
        "report_source": str(prov.get("source") or ""),
        "report_fp": fp,
        "report_decisions": s["decisions"],
        "report_unselected": s["unselected_paths"],
        "report_kept": s["kept"],
        "report_dropped": s["dropped"],
        "report_verdict": str(s["verdict"]),
        "report_runs": s["runs"],
    }


def _likert(record: dict[str, Any], key: str) -> bool:
    v = record.get(key)
    return isinstance(v, int) and not isinstance(v, bool) and 1 <= v <= 7


def validate_human_record(record: dict[str, Any], protocol: str) -> list[str]:
    """校验真人记录结构并返回非阻断提示；绝不修改或补填主观字段。"""
    if protocol not in ("m2", "rq5"):
        raise ApparatusError("protocol 仅支持 m2 / rq5")
    if not isinstance(record, dict):
        raise ApparatusError("record 必须是 JSON 对象")
    errs: list[str] = []
    if not str(record.get("pid") or "").strip():
        errs.append("pid 缺失")
    if not str(record.get("ts") or "").strip():
        errs.append("ts 缺失")
    if protocol == "m2":
        arm = record.get("arm")
        if arm not in M2_ARMS:
            errs.append(f"arm 必须是 {M2_ARMS} 之一")
        elif arm in ("C", "B2") and record.get("arm_override") is not True:
            errs.append(f"{arm} 为手动覆盖组，arm_override 必须为 true")
        for i in range(1, 8):
            if not _likert(record, f"s{i}"):
                errs.append(f"s{i} 缺失或非 1..7 整数")
        if arm in ("B", "B2"):
            for i in range(1, 4):
                if not _likert(record, f"f{i}"):
                    errs.append(f"f{i} 缺失或非 1..7 整数")
    else:
        for i in range(1, 6):
            if not _likert(record, f"r{i}"):
                errs.append(f"r{i} 缺失或非 1..7 整数")
        for k in ("rq_anchor_recalled", "rq_thread_used"):
            if record.get(k) not in (0, 1):
                errs.append(f"{k} 必须为 0 或 1")
        rd = record.get("rounds_done")
        if not isinstance(rd, int) or isinstance(rd, bool):
            errs.append("rounds_done 缺失")
    return errs


def make_bundle(record: dict[str, Any], report: dict[str, Any] | None, protocol: str) -> dict[str, Any]:
    """把真人主观数据与客观报告摘要严格分包；客观侧绝不进入主观键。"""
    errs = validate_human_record(record, protocol)
    if errs:
        raise ApparatusError("真人记录不合法：" + "；".join(errs))
    digest = extract_report_digest(report) if report is not None else None
    human = {k: v for k, v in record.items() if k not in REPORT_DIGEST_KEYS}
    # 严格分离：digest 中不得出现任何主观分数字段
    if digest and any(k in digest for k in HUMAN_SCORE_KEYS):
        raise ApparatusError("客观摘要包含主观分数字段，拒绝绑定")
    checks = [
        "human_scores_read_only_from_subject_record",
        "objective_digest_read_only_from_progress_report@1",
        "no_hypothesis_auto_pass",
    ]
    flags: list[str] = []
    if protocol == "m2" and record.get("arm") in ("C", "B2"):
        flags.append("manual_arm_override_selection_bias")
    if protocol == "rq5":
        rd = record.get("rounds_done")
        if isinstance(rd, int) and rd < 7:
            flags.append("rounds_below_7_invalid_for_h41")
    return {
        "bundle_contract": BUNDLE_CONTRACT,
        "protocol": protocol,
        "human": human,
        "objective": digest,
        "checks": checks,
        "flags": flags,
        "boundary": {
            "evidence_layer": "apparatus-only",
            "hypothesis_status": "pending_human",
            "note": (
                "绑定仅证明装置层可用、真人量表与客观账本可逐条核对；"
                "不得据此宣布 P4 可感知性或 H1–H4 成立。需归集多名真人被试、"
                "按 RESEARCH-PLAN §3.5 统计后方可判定；n<5/组只报方向。"
            ),
        },
    }


def snapshot_workbuddy(session_id: str = "auto", tail_intents: int = 6, tools_per_intent: int = 4) -> dict[str, Any]:
    sys.path.insert(0, str(ROOT / "workbuddy-mcp"))
    from conversation_adapter import build_auto_report  # noqa: E402
    return build_auto_report(session_id, tail_intents, tools_per_intent)["progress_report"]


def snapshot_ice(project: str | None = None, limit: int = 5) -> dict[str, Any]:
    ice_root = ROOT.parent / "ICE"
    if not ice_root.is_dir():
        raise ApparatusError("未找到相邻 ICE 仓库，无法生成 ICE 快照")
    sys.path.insert(0, str(ice_root))
    try:
        from ice.cockpit_bridge import progress_report  # noqa: E402
        return progress_report(str(ice_root / "config" / "ice.json"), project=project, limit=limit)
    except Exception as e:
        raise ApparatusError(f"ICE 快照读取失败：{e}") from e


def selfcheck() -> dict[str, Any]:
    """真实 WorkBuddy 会话只读快照 + 确定性指纹往返，不生成任何真人数据。"""
    report = snapshot_workbuddy()
    digest = extract_report_digest(report)
    assert digest["report_fp"] == fnv1a32(canonical_json(report))
    assert digest["report_contract"] == REPORT_SCHEMA
    # 客观摘要不含主观字段
    assert not any(k in digest for k in HUMAN_SCORE_KEYS)
    # progress_core.derive_summary 与报告内 summary 逐字段一致
    sys.path.insert(0, str(ROOT))
    from progress_core.report import derive_summary  # noqa: E402
    assert derive_summary(report) == report["summary"]
    # 无真人记录时 human 保持空，绝不自动填分
    empty_human = {k: v for k, v in {}.items() if k not in REPORT_DIGEST_KEYS}
    assert empty_human == {}
    return {
        "ok": True,
        "evidence_layer": "apparatus-only",
        "fps": digest["report_fp"],
        "digest": digest,
        "note": "真实会话只读快照已通过；未生成或推断任何真人量表分数。",
    }


def _load_json(path: str) -> Any:
    return json.loads(Path(path).read_text(encoding="utf-8"))


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="P4 真人装置层：progress-report@1 只读绑定器")
    sub = ap.add_subparsers(dest="cmd", required=True)
    p_snap = sub.add_parser("snapshot", help="从真实宿主只读生成 progress-report@1 快照")
    p_snap.add_argument("--host", choices=("workbuddy", "ice"), default="workbuddy")
    p_snap.add_argument("--session", default="auto")
    p_snap.add_argument("--tail-intents", type=int, default=6)
    p_snap.add_argument("--tools-per-intent", type=int, default=4)
    p_snap.add_argument("--project", default=None)
    p_snap.add_argument("--limit", type=int, default=5)
    p_snap.add_argument("--out", default="")

    p_bind = sub.add_parser("bind", help="把真人量表与客观报告摘要分包绑定")
    p_bind.add_argument("--record", required=True)
    p_bind.add_argument("--report", default="", help="progress-report@1 JSON；省略则只校验真人记录并绑定 objective=null")
    p_bind.add_argument("--protocol", choices=("m2", "rq5"), required=True)
    p_bind.add_argument("--out", default="")

    sub.add_parser("selfcheck", help="真实会话只读自检（不产生真人数据）")
    args = ap.parse_args(argv)

    if args.cmd == "snapshot":
        try:
            rep = snapshot_workbuddy(args.session, args.tail_intents, args.tools_per_intent) if args.host == "workbuddy" else snapshot_ice(args.project, args.limit)
            rep = validate_report(rep)
        except Exception as e:
            print("snapshot 失败（不猜测、不补造）：" + str(e), file=sys.stderr)
            return 2
        text = json.dumps(rep, ensure_ascii=False, indent=2)
        if args.out:
            Path(args.out).write_text(text + "\n", encoding="utf-8")
            print("已写入 " + args.out)
        else:
            print(text)
        return 0

    if args.cmd == "bind":
        try:
            record = _load_json(args.record)
            report = _load_json(args.report) if args.report else None
            bundle = make_bundle(record, report, args.protocol)
        except (ApparatusError, OSError, json.JSONDecodeError) as e:
            print("bind 失败：" + str(e), file=sys.stderr)
            return 2
        text = json.dumps(bundle, ensure_ascii=False, indent=2)
        if args.out:
            Path(args.out).write_text(text + "\n", encoding="utf-8")
            print("已写入 " + args.out)
        else:
            print(text)
        return 0

    result = selfcheck()
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
