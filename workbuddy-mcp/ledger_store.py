"""
ledger_store.py — 账本落盘与投影（解决「关掉页面账本就没了」的真实缺口）

背景：原型 _runs 只存在浏览器内存、从不落盘；一旦页面关闭，真实同会话多轮账本即丢失。
本模块提供一个受控的落盘点：把浏览器「导出 runs .json」的内容写进指定文件，
并把 run 结构投影成 digest_horizon / progress_audit 能直接消费的扁平 turns / trace。

纪律（不可回退）：
  - 落盘的是【调用方提供的原始账本】，工具不伪造、不补造任何轮次或凭据；
  - 投影是纯派生（只读），不修改原始账本、不新增完成信号；
  - 不自动合并、不去重、不覆盖已有文件（除非显式 allow_overwrite）；
  - P4 与用户收益仍 [真人] 待验——落盘只保证「数据还在」，不保证「用户感到进展」。
"""

from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from thinking_map_core import digest_horizon

DEFAULT_DIR = Path(__file__).resolve().parent / "ledger"


class LedgerError(Exception):
    """账本落盘的可判定错误（输入/路径/覆盖策略）。"""


def _safe_name(s: str) -> str:
    keep = [c if c.isalnum() or c in "-_" else "-" for c in str(s or "")]
    out = "".join(keep).strip("-")[:80]
    return out or "ledger"


def project_runs_to_turns(runs: Any) -> list[dict]:
    """把浏览器导出的 run 对象投影成 digest_horizon 的 turns（只读派生）。

    字段映射（依据 index.html:6277 的真实 run 结构）：
      seq ← run.seq；status ← run.status
      source ← run.exec.source；has_output ← bool(run.output)
      decorative ← run.exec.decorative；synthesized ← run.exec.synthesized
    """
    if not isinstance(runs, list):
        raise LedgerError("runs 必须是 JSON 数组")
    turns = []
    for r in runs:
        if not isinstance(r, dict):
            raise LedgerError("runs 里每一项必须是对象")
        ex = r.get("exec") if isinstance(r.get("exec"), dict) else {}
        turns.append({
            "seq": r.get("seq"),
            "status": r.get("status"),
            "source": ex.get("source"),
            "has_output": bool(r.get("output")),
            "decorative": bool(ex.get("decorative")),
            "synthesized": bool(ex.get("synthesized")),
        })
    return turns


def project_runs_to_trace(runs: Any) -> list[dict]:
    """把 run 投影成 progress_audit 的 trace（只读派生）。

    凭据字段取自真实 run：ack ← exec.chain 是否含 'output'；
    token_count ← exec.tokens；has_input_data/question_kind 缺省不可判定，不脑补。
    """
    if not isinstance(runs, list):
        raise LedgerError("runs 必须是 JSON 数组")
    trace = []
    for r in runs:
        if not isinstance(r, dict):
            raise LedgerError("runs 里每一项必须是对象")
        ex = r.get("exec") if isinstance(r.get("exec"), dict) else {}
        chain = ex.get("chain") if isinstance(ex.get("chain"), list) else []
        trace.append({
            "seq": r.get("seq"),
            "status": r.get("status"),
            "source": ex.get("source"),
            "has_output": bool(r.get("output")),
            "ack": any(str(c).startswith("output") for c in chain),
            "token_count": ex.get("tokens"),
            "decorative": bool(ex.get("decorative")),
            "synthesized": bool(ex.get("synthesized")),
            "completion": ex.get("completion"),
        })
    return trace


def _parse_export(payload: Any) -> dict:
    """接受两种形态：exportRuns('json') 的整包（含 runs/summary），或裸 runs 数组。"""
    if isinstance(payload, list):
        return {"schema": "agent-3d-cockpit/runs@1 (bare-array)", "runs": payload}
    if isinstance(payload, dict) and isinstance(payload.get("runs"), list):
        return payload
    raise LedgerError("输入必须是 exportRuns('json') 的整包对象或 runs 数组")


def persist_ledger(
    payload: Any,
    filename: str = "",
    directory: str = "",
    allow_overwrite: bool = False,
) -> dict:
    """把原始账本整包落盘；返回路径、投影 turns/trace 与视野摘要。"""
    doc = _parse_export(payload)
    runs = doc["runs"]

    base = Path(directory).expanduser() if directory else DEFAULT_DIR
    base.mkdir(parents=True, exist_ok=True)
    name = _safe_name(filename) or ("ledger-" + datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S"))
    path = base / (name + ".json")
    already_exists = path.exists()
    if already_exists and not allow_overwrite:
        raise LedgerError(f"账本文件已存在：{path}（如确需覆盖，显式 allow_overwrite=true）")

    turns = project_runs_to_turns(runs)
    trace = project_runs_to_trace(runs)
    horizon = digest_horizon(turns)

    envelope = {
        "schema": doc.get("schema", "agent-3d-cockpit/runs@1"),
        "persisted_at": datetime.now(timezone.utc).isoformat(),
        "note": "原始账本由调用方提供，工具不伪造、不补造；投影为只读派生，不新增完成信号。P4/用户收益【真人】待验。",
        "source_summary": doc.get("summary"),
        "exported_at": doc.get("exported_at"),
        "session_started_at": doc.get("session_started_at"),
        "runs": runs,
        "projections": {
            "turns_for_digest_horizon": turns,
            "trace_for_progress_audit": trace,
            "horizon_preview": horizon,
        },
    }
    path.write_text(json.dumps(envelope, ensure_ascii=False, indent=2), encoding="utf-8")

    return {
        "ok": True,
        "path": str(path.resolve()),
        "runs": len(runs),
        "real_turns": horizon["tail"] and len(horizon["kept_seqs"]),
        "kept_seqs": horizon["kept_seqs"],
        "dropped_count": len(horizon["dropped"]),
        "non_real_count": len(horizon["non_real_seqs"]),
        "overwritten": already_exists and allow_overwrite,
    }
