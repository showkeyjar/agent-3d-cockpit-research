#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
p5_analysis.py — P5 真人数据归集、假设统计与 M3 回填装置层。

定位：
  P0 激活修复 → P1 内核收敛 → P2 零入参取数 → P3 协议收敛 →
  P4 真人装置层（量表 ↔ progress-report@1 客观摘要绑定）→
  P5 真人数据进来后的一键归集 / 统计 / M3 清单回填（本模块）。

不可回退的纪律：
  - 本模块不含任何真人数据；无数据时所有结论保持「待填【真人】」。
  - n<5/组 只报方向，不做显著性声明；即使 p<0.05 也标 insufficient_sample。
  - C / B2 手动覆盖组单列，标注选择偏倚；C 组另标 deception，不与随机 A/B 混池。
  - 客观 report_* 只作有效性核对（join / 掉出 / 指纹一致），绝不参与主观分数计算。
  - 只产出 M3 回填草稿，不自动把 H1–H4 假设转正；转正须人工复核并回填 M3-ACCEPTANCE.md。

用法：
  D:/tools/Python312/python.exe tools/p5_analysis.py --empty-check
  D:/tools/Python312/python.exe tools/p5_analysis.py --m2 m-records-all.csv \
      --rq5 rq5-records.csv --bundle p4-m2-bundle-*.json --out p5-result.json --md p5-result.md
"""
from __future__ import annotations

import argparse
import csv
import json
import statistics
import sys
from collections import defaultdict
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
from p4_apparatus import BUNDLE_CONTRACT, M2_ARMS, REPORT_DIGEST_KEYS, fnv1a32, canonical_json  # noqa: E402

P5_CONTRACT = "p5-human-analysis@1"
MIN_N = 5

M2_SCORE_KEYS = [f"s{i}" for i in range(1, 8)] + [f"f{i}" for i in range(1, 4)]
M2_BEHAVIOR_KEYS = ["found_product", "named_step", "recited_evidence", "took_result", "fp_noticed"]
RQ5_SCORE_KEYS = [f"r{i}" for i in range(1, 6)]
RQ5_BEHAVIOR_KEYS = ["rq_anchor_recalled", "rq_thread_used", "rounds_done"]

CONTRASTS: list[dict[str, Any]] = [
    {"id": "H2.1", "name": "B−A（执行透明呈现效应）", "protocol": "m2", "arms": ("B", "A"),
     "keys": ["s5", "s1", "s2", "s3", "s4", "s6", "s7"] + M2_BEHAVIOR_KEYS,
     "note": "A/B 为随机池；s5 为主指标，s1–s4 为机制指标，s6/s7+P0 行为正交。"},
    {"id": "H2.2", "name": "B−C（真实执行必要性，镜像组）", "protocol": "m2", "arms": ("B", "C"),
     "keys": ["s5", "s1", "s2", "s3", "s4"],
     "note": "C 为 deception + arm_override=true 手动组，单列分析；量表须在 debrief 前采集。"},
    {"id": "H1.1", "name": "B1−B0（3D 联动单归因）", "protocol": "m2", "arms": ("B1", "B0"),
     "keys": ["s5", "s4", "s3"],
     "note": "手动覆盖组，标注选择偏倚；B0/B1 唯一差异为 3D 到达节点联动。"},
    {"id": "H1.2", "name": "B−B2（内部状态指纹环单变量）", "protocol": "m2", "arms": ("B", "B2"),
     "keys": ["f1", "f2", "f3", "fp_noticed", "s1", "s2", "s3", "s4", "s5"],
     "note": "B2 非 deception 但 arm_override=true；f1–f3 为正交专项，不与主量表混算。"},
]
RQ5_CONTRAST = {"id": "H4.1", "name": "RQ5 跨轮累积感知（≥7 轮且跨 tail=6）",
                "keys": RQ5_SCORE_KEYS + ["rq_anchor_recalled", "rq_thread_used"]}


class AnalysisError(ValueError):
    """输入数据不合法时显式报错，不猜测、不补填。"""


def _parse_bool(v: Any) -> Any:
    if isinstance(v, bool):
        return v
    if isinstance(v, str):
        low = v.strip().lower()
        if low in ("true", "1", "yes"):
            return True
        if low in ("false", "0", "no"):
            return False
    return None


def _parse_num(v: Any) -> Any:
    if v is None or v == "":
        return None
    if isinstance(v, bool):
        return None
    if isinstance(v, (int, float)):
        return v
    try:
        s = str(v).strip()
        return int(s) if s.lstrip("-").isdigit() else float(s)
    except ValueError:
        return None


def _coerce_record(rec: dict[str, Any], protocol: str) -> dict[str, Any]:
    out = dict(rec)
    if "arm_override" in out:
        out["arm_override"] = _parse_bool(out["arm_override"])
    if "human" in out:
        out["human"] = _parse_bool(out["human"])
    keys = (M2_SCORE_KEYS + M2_BEHAVIOR_KEYS) if protocol == "m2" else (RQ5_SCORE_KEYS + RQ5_BEHAVIOR_KEYS)
    for k in keys:
        if k in out:
            out[k] = _parse_num(out[k])
    for k in ("report_decisions", "report_unselected", "report_kept", "report_dropped", "report_runs"):
        if k in out:
            out[k] = _parse_num(out[k])
    return out


def load_records(path: str | Path, protocol: str) -> list[dict[str, Any]]:
    """读 CSV（BOM/RFC 转义）或 JSON（单条 / 数组 / {records:[...]}）；不改字段值只做类型归一。"""
    p = Path(path)
    if p.suffix.lower() == ".csv":
        with p.open("r", encoding="utf-8-sig", newline="") as f:
            rows = list(csv.DictReader(f))
    else:
        raw = json.loads(p.read_text(encoding="utf-8"))
        if isinstance(raw, dict):
            rows = raw.get("records") or raw.get("human") or [raw]
        elif isinstance(raw, list):
            rows = raw
        else:
            raise AnalysisError(f"{p.name}: 无法识别的记录结构")
    return [_coerce_record(r, protocol) for r in rows if isinstance(r, dict)]


def load_bundles(paths: list[str]) -> list[dict[str, Any]]:
    out = []
    for p in paths:
        obj = json.loads(Path(p).read_text(encoding="utf-8"))
        if not isinstance(obj, dict) or obj.get("bundle_contract") != BUNDLE_CONTRACT:
            raise AnalysisError(f"{p}: 不是 {BUNDLE_CONTRACT} 绑定包")
        out.append(obj)
    return out


def _dedupe(records: list[dict[str, Any]]) -> tuple[list[dict[str, Any]], int]:
    seen: set[tuple] = set()
    kept: list[dict[str, Any]] = []
    dropped = 0
    for r in records:
        key = (str(r.get("pid") or ""), str(r.get("ts") or ""), str(r.get("report_fp") or ""))
        if not key[0] or key in seen:
            dropped += 1
            continue
        seen.add(key)
        kept.append(r)
    return kept, dropped


def _is_proxy(rec: dict[str, Any]) -> bool:
    return rec.get("human") is False or str(rec.get("arm") or "") == "proxy-agent"


def _is_valid_arm(rec: dict[str, Any], protocol: str) -> bool:
    if protocol == "m2":
        if rec.get("arm") not in M2_ARMS:
            return False
        if rec.get("arm") in ("C", "B2") and rec.get("arm_override") is not True:
            return False
        return True
    return True


def ingest(m2: list[dict[str, Any]], rq5: list[dict[str, Any]], bundles: list[dict[str, Any]] | None = None) -> dict[str, Any]:
    """归集、去重、剔除代理被试，并用 P4 绑定包核对客观侧（绝不覆盖主观分数）。"""
    bundles = bundles or []
    by_pid: dict[str, dict[str, Any]] = {}
    for b in bundles:
        pid = str((b.get("human") or {}).get("pid") or "")
        if pid:
            by_pid[pid] = b

    flags: list[str] = []
    clean: dict[str, list[dict[str, Any]]] = {"m2": [], "rq5": []}
    stats: dict[str, Any] = {}
    for protocol, raw in (("m2", m2), ("rq5", rq5)):
        ded, dup = _dedupe(raw)
        proxy = [r for r in ded if _is_proxy(r)]
        bad_arm = [r for r in ded if not _is_proxy(r) and not _is_valid_arm(r, protocol)]
        valid = [r for r in ded if not _is_proxy(r) and _is_valid_arm(r, protocol)]
        for r in valid:
            obj = dict(r)
            b = by_pid.get(str(obj.get("pid") or ""))
            if b:
                bound = b.get("objective") or {}
                if obj.get("report_fp") and bound.get("report_fp") and obj["report_fp"] != bound["report_fp"]:
                    flags.append(f"{protocol}/{obj.get('pid')}: report_fp 与绑定包不一致")
                # 客观侧只做核对标记，绝不回填或覆盖任何主观字段
                obj["_objective_verified"] = True
                obj["_objective_dropped"] = bound.get("report_dropped")
            clean[protocol].append(obj)
        stats[protocol] = {"raw": len(raw), "duplicates": dup, "proxy_excluded": len(proxy),
                           "invalid_arm_excluded": len(bad_arm), "human_valid": len(valid)}
    if not m2 and not rq5:
        flags.append("无真人数据：所有 M3 结论保持待填【真人】")
    return {"dataset": clean, "ingest": stats, "bundle_count": len(bundles), "flags": flags}


def _stats_for(vals: list[float]) -> dict[str, Any]:
    return {"n": len(vals), "mean": round(statistics.mean(vals), 3),
            "median": round(statistics.median(vals), 3)} if vals else {"n": 0, "mean": None, "median": None}


def compare_arms(rows_a: list[dict[str, Any]], rows_b: list[dict[str, Any]], keys: list[str],
                 sufficient: bool = True) -> dict[str, Any]:
    """两独立样本比较：Mann–Whitney U + Welch t + 效应量；n<5 一律不作显著性声明。"""
    try:
        from scipy import stats as sp  # noqa: E402
    except ImportError as e:
        raise AnalysisError("假设统计需要 scipy（D:/tools/Python312/python.exe 已具备）：" + str(e)) from e
    out: dict[str, Any] = {}
    for k in keys:
        a = [float(r[k]) for r in rows_a if isinstance(r.get(k), (int, float)) and not isinstance(r.get(k), bool)]
        b = [float(r[k]) for r in rows_b if isinstance(r.get(k), (int, float)) and not isinstance(r.get(k), bool)]
        entry: dict[str, Any] = {"a": _stats_for(a), "b": _stats_for(b), "delta_b_minus_a": None}
        if a and b:
            entry["delta_b_minus_a"] = round(statistics.mean(b) - statistics.mean(a), 3)
            entry["direction"] = "B>A" if entry["delta_b_minus_a"] > 0 else ("B<A" if entry["delta_b_minus_a"] < 0 else "equal")
            if len(a) >= 2 and len(b) >= 2:
                try:
                    u = sp.mannwhitneyu(b, a, alternative="two-sided", method="asymptotic")
                    n1, n2 = len(b), len(a)
                    entry["mann_whitney_p"] = round(float(u.pvalue), 5)
                    entry["rank_biserial"] = round(float(1 - 2 * u.statistic / (n1 * n2)), 3)
                    sd1, sd2 = statistics.stdev(b), statistics.stdev(a)
                    pooled = ((n1 - 1) * sd1 * sd1 + (n2 - 1) * sd2 * sd2) / (n1 + n2 - 2)
                    if pooled > 0:
                        entry["welch_p"] = round(float(sp.ttest_ind(b, a, equal_var=False).pvalue), 5)
                        entry["cohens_d"] = round(entry["delta_b_minus_a"] / (pooled ** 0.5), 3)
                except ValueError:
                    pass
        entry["sufficient_sample"] = bool(sufficient and len(a) >= MIN_N and len(b) >= MIN_N)
        entry["significance_claim"] = (
            "significant(p<0.05)" if entry["sufficient_sample"] and entry.get("mann_whitney_p", 1) < 0.05
            else ("direction_only_insufficient_sample" if not entry["sufficient_sample"] else "no_significant_difference")
        )
        out[k] = entry
    return out


def analyze(dataset: dict[str, list[dict[str, Any]]]) -> dict[str, Any]:
    m2 = dataset.get("m2", [])
    rq5 = dataset.get("rq5", [])
    contrasts = []
    for c in CONTRASTS:
        a = [r for r in m2 if r.get("arm") == c["arms"][1]]
        b = [r for r in m2 if r.get("arm") == c["arms"][0]]
        rows = compare_arms(a, b, c["keys"])
        sufficient = len(a) >= MIN_N and len(b) >= MIN_N
        contrasts.append({
            "id": c["id"], "name": c["name"], "note": c["note"],
            "n_a": len(a), "n_b": len(b), "arm_a": c["arms"][1], "arm_b": c["arms"][0],
            "sufficient_sample": sufficient,
            "verdict": "可做组间统计" if sufficient else "样本不足：只报方向，不做显著性声明",
            "manual_override_bias": c["arms"][0] in ("C", "B2", "B0", "B1") or c["arms"][1] in ("C", "B2", "B0", "B1"),
            "metrics": rows,
        })

    # 精确筛选：轮数≥7；若已绑定客观摘要，还须确实掉出 tail=6
    valid_rq5 = [r for r in rq5
                 if isinstance(r.get("rounds_done"), (int, float)) and r["rounds_done"] >= 7
                 and (r.get("_objective_dropped") is None or
                      (isinstance(r.get("_objective_dropped"), (int, float)) and r["_objective_dropped"] >= 1))]
    invalid_rq5 = [r for r in rq5 if r not in valid_rq5]
    rq5_metrics = {k: _stats_for([float(r[k]) for r in valid_rq5
                                  if isinstance(r.get(k), (int, float)) and not isinstance(r.get(k), bool)])
                   for k in RQ5_CONTRAST["keys"]}
    h41 = {
        "id": RQ5_CONTRAST["id"], "name": RQ5_CONTRAST["name"],
        "n_valid": len(valid_rq5), "n_excluded": len(invalid_rq5),
        "criterion": "rounds_done>=7 且（已绑定时）report_dropped>=1",
        "sufficient_sample": len(valid_rq5) >= MIN_N,
        "verdict": "可做描述/单组统计" if len(valid_rq5) >= MIN_N else "样本不足：只报描述，不做 H4.1 判定",
        "metrics": rq5_metrics,
    }
    return {"contrasts": contrasts, "rq5": h41}


def m3_draft(analysis: dict[str, Any]) -> list[dict[str, str]]:
    """由真人数据生成 M3 清单回填草稿；永远不自动把假设写成“已验证”。"""
    by_id = {c["id"]: c for c in analysis["contrasts"]}
    def row(item: str, criterion: str, cid: str, key: str) -> dict[str, str]:
        c = by_id.get(cid)
        if not c or not c["sufficient_sample"]:
            return {"item": item, "criterion": criterion, "evidence": "待填【真人】", "status": "待验"}
        m = c["metrics"].get(key, {})
        return {"item": item, "criterion": criterion,
                "evidence": f"n={c['n_b']}/{c['n_a']} {key}: Δ={m.get('delta_b_minus_a')} "
                            f"U_p={m.get('mann_whitney_p')} {m.get('significance_claim')}",
                "status": "实测草稿·须人工复核"}
    rq5 = analysis["rq5"]
    return [
        row("路线 B 单步真实 LLM + token 流式", "P1 真实性", "H2.1", "s1"),
        row("结果卡 + 执行凭据", "P2 可核对", "H2.1", "s2"),
        row("时间线回看 / 分叉重走 / 导出", "P3 可追溯", "H2.1", "s3"),
        row("3D 到达节点 + 风景来源联动", "P4 可感知", "H1.1", "s4"),
        row("透明呈现叠加真实执行", "总体实质进展感", "H2.1", "s5"),
        row("复制/导出 + 展开完整成果 + 达成度", "P0 可用性", "H2.1", "s6"),
        row("H2.2 镜像组 C（只呈现不真执行）", "P1 守门", "H2.2", "s5"),
        row("内部状态指纹环（B/B2 单变量）", "P4/P1/P3-内部线索", "H1.2", "f1"),
        {"item": "RQ5 跨轮累积感知", "criterion": "H4.1",
         "evidence": (f"n_valid={rq5['n_valid']}（门槛 {rq5['criterion']}）"
                      if rq5["sufficient_sample"] else "待填【真人】"),
         "status": "实测草稿·须人工复核" if rq5["sufficient_sample"] else "待验"},
    ]


def render_md(result: dict[str, Any]) -> str:
    lines = [
        "# P5 真人数据归集与假设统计草稿",
        "",
        f"- 契约：`{P5_CONTRACT}` · 证据层：**apparatus-only（统计装置层）**",
        "- 本文件由真实采集数据自动派生，**不自动把 H1–H4 假设转正**；须人工复核后回填 `M3-ACCEPTANCE.md`。",
        "- n<5/组只报方向，不做显著性声明；C/B2/B0/B1 手动组标注选择偏倚，不与随机 A/B 混池。",
        "",
        "## 归集",
        "",
    ]
    for k, v in result["ingest"].items():
        lines.append(f"- {k}: 原始 {v['raw']} / 去重剔除 {v['duplicates']} / 代理剔除 {v['proxy_excluded']} "
                     f"/ 分组非法剔除 {v['invalid_arm_excluded']} / 真人有效 {v['human_valid']}")
    for f in result["flags"]:
        lines.append(f"- ⚠️ {f}")
    lines.extend(["", "## 对照统计", ""])
    for c in result["analysis"]["contrasts"]:
        lines.append(f"### {c['id']} · {c['name']}（B={c['n_b']} / A={c['n_a']}）")
        lines.append(f"- {c['verdict']}" + ("；⚠️ 含手动覆盖组，存在选择偏倚" if c["manual_override_bias"] else ""))
        lines.append("- " + c["note"])
        for k, m in c["metrics"].items():
            lines.append(f"  - `{k}` Δ={m.get('delta_b_minus_a')} · U_p={m.get('mann_whitney_p')} · "
                         f"Welch_p={m.get('welch_p')} · d={m.get('cohens_d')} · {m.get('significance_claim')}")
        lines.append("")
    rq5 = result["analysis"]["rq5"]
    lines.extend([f"### {rq5['id']} · {rq5['name']}",
                  f"- 有效 {rq5['n_valid']} / 排除 {rq5['n_excluded']} · {rq5['verdict']}",
                  f"- 门槛：{rq5['criterion']}", ""])
    lines.extend(["## M3 回填草稿", "", "| 原型特性 | 判据 | 实验证据 | 状态 |", "|---|---|---|---|"])
    for r in result["m3_draft"]:
        lines.append(f"| {r['item']} | {r['criterion']} | {r['evidence']} | {r['status']} |")
    lines.extend(["", "**证据边界**：统计装置层 ✅；真人假设是否成立以人工复核后的 M3-ACCEPTANCE.md 为准。"])
    return "\n".join(lines) + "\n"


def run(m2: list[dict[str, Any]] | None = None, rq5: list[dict[str, Any]] | None = None,
        bundles: list[dict[str, Any]] | None = None) -> dict[str, Any]:
    ing = ingest(m2 or [], rq5 or [], bundles)
    ana = analyze(ing["dataset"])
    return {"contract": P5_CONTRACT, "evidence_layer": "apparatus-only",
            "ingest": ing["ingest"], "bundle_count": ing["bundle_count"], "flags": ing["flags"],
            "analysis": ana, "m3_draft": m3_draft(ana),
            "boundary": "统计装置层；不自动转正 H1–H4，M3 须人工复核后回填。"}


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="P5 真人数据归集、假设统计与 M3 回填草稿")
    ap.add_argument("--dir", default="", help="批量归集目录：自动发现 m-record-*/m-records-all.*、rq5-record-*/rq5-records.*、p4-*-bundle-*.json（非递归）")
    ap.add_argument("--m2", action="append", default=[], help="M2 采集 CSV/JSON，可多次")
    ap.add_argument("--rq5", action="append", default=[], help="RQ5 采集 CSV/JSON，可多次")
    ap.add_argument("--bundle", action="append", default=[], help="P4 绑定包 JSON，可多次")
    ap.add_argument("--out", default="", help="结果 JSON 输出路径")
    ap.add_argument("--md", default="", help="结果 Markdown 输出路径")
    ap.add_argument("--empty-check", action="store_true", help="无数据自检：所有 M3 行必须待填")
    args = ap.parse_args(argv)
    m2_paths = list(args.m2)
    rq5_paths = list(args.rq5)
    bundle_paths = list(args.bundle)
    if args.dir:
        d = Path(args.dir)
        if not d.is_dir():
            print("归集目录不存在：" + args.dir, file=sys.stderr)
            return 2
        m2_paths += sorted(str(p) for p in d.iterdir()
                           if p.is_file() and (p.name.startswith("m-record-") or p.name.startswith("m-records-all"))
                           and p.suffix.lower() in (".json", ".csv"))
        rq5_paths += sorted(str(p) for p in d.iterdir()
                            if p.is_file() and (p.name.startswith("rq5-record-") or p.name.startswith("rq5-records"))
                            and p.suffix.lower() in (".json", ".csv"))
        bundle_paths += sorted(str(p) for p in d.iterdir()
                               if p.is_file() and p.name.startswith("p4-") and "bundle" in p.name
                               and p.suffix.lower() == ".json")
    try:
        m2 = [r for p in m2_paths for r in load_records(p, "m2")]
        rq5 = [r for p in rq5_paths for r in load_records(p, "rq5")]
        bundles = load_bundles(bundle_paths)
        res = run(m2, rq5, bundles)
    except (AnalysisError, OSError, json.JSONDecodeError) as e:
        print("P5 分析失败：" + str(e), file=sys.stderr)
        return 2
    if args.empty_check:
        assert all(r["status"] == "待验" and r["evidence"] == "待填【真人】" for r in res["m3_draft"])
        assert res["analysis"]["rq5"]["n_valid"] == 0
        print("empty-check OK：无真人数据时全部 M3 行保持待填【真人】")
        return 0
    text = json.dumps(res, ensure_ascii=False, indent=2)
    if args.out:
        Path(args.out).write_text(text + "\n", encoding="utf-8")
    else:
        print(text)
    if args.md:
        Path(args.md).write_text(render_md(res), encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
