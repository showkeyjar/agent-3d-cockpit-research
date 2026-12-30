#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
progress-core — progress-core@1 版本化判据内核门面（单一真相源入口）。

宿主/ICE 应依赖本包的 CONTRACT 与 CORE_VERSION，而不是复制判据或绑定某一实现文件路径：

    import progress_core
    assert progress_core.CONTRACT == "progress-core@1"
    report = progress_core.audit_progress(trace, profile="execution-ledger")
    ice_report = progress_core.audit_progress(trace, profile="ice")

实现归属（不可回退）：
  - 共有判据（Node ↔ Python 逐字段锁死）：dsh-plugin/lib/core.js 与
    workbuddy-mcp/thinking_map_core.py；本包只是版本化入口，**不复制判据**。
  - 判据域差异：profiles.py 以声明式注册表表达（5 条 ICE 覆盖 + 8 条 ICE 扩展、
    conversation-stream 诚实域），ICE 共有判据直接复用单一真相源的 findings。
  - P4 与用户收益一律【真人】待验；账本有记录 ≠ 用户感到进展。
"""
from __future__ import annotations

import importlib.util
from pathlib import Path
from typing import Any

_HERE = Path(__file__).resolve().parent
_BASE_PATH = _HERE.parent / "workbuddy-mcp" / "thinking_map_core.py"
_PROFILES_PATH = _HERE / "profiles.py"
_REPORT_PATH = _HERE / "report.py"


def _load_module(name: str, path: Path) -> Any:
    spec = importlib.util.spec_from_file_location(name, path)
    if spec is None or spec.loader is None:
        raise ImportError(f"无法加载 progress-core 模块：{path}")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


BASE = _load_module("_progress_core_base", _BASE_PATH)
PROFILES_IMPL = _load_module("_progress_core_profiles", _PROFILES_PATH)
REPORT_IMPL = _load_module("_progress_core_report", _REPORT_PATH)

CONTRACT: str = BASE.CONTRACT
CORE_VERSION: str = BASE.CORE_VERSION
TAIL: int = BASE.TAIL
REPORT_SCHEMA: str = REPORT_IMPL.REPORT_SCHEMA

PROFILES: dict[str, dict[str, Any]] = PROFILES_IMPL.PROFILES
ICE_OVERRIDDEN_CODES: tuple[str, ...] = PROFILES_IMPL.ICE_OVERRIDDEN_CODES
ICE_EXTENSION_RULES: dict[str, dict[str, str]] = PROFILES_IMPL.ICE_EXTENSION_RULES
ICE_NOTES: list[str] = PROFILES_IMPL.ICE_NOTES
ICE_HORIZON_NOTE: str = PROFILES_IMPL.ICE_HORIZON_NOTE

# 单一真相源的公共纯函数（原样 re-export）
is_base_real_turn = BASE.is_real_turn
kept_seqs_through = BASE.kept_seqs_through
build_mindmap = BASE.build_mindmap
parse_json = BASE.parse_json
md_one = BASE.md_one
mm_safe = BASE.mm_safe
to_array = BASE.to_array
_base_audit_progress = BASE.audit_progress
_base_digest_horizon = BASE.digest_horizon


def core_contract() -> dict[str, Any]:
    """给宿主/ICE 的版本与 profile 自描述，用于加载前契约校验。"""
    return {
        "contract": CONTRACT,
        "core_version": CORE_VERSION,
        "tail": TAIL,
        "profiles": sorted(PROFILES),
        "ice_extension_codes": sorted(ICE_EXTENSION_RULES),
        "source_of_truth": str(_BASE_PATH),
    }


def require_profile(profile: str) -> str:
    return PROFILES_IMPL.require_profile(profile)


def is_real_turn(t: Any, profile: str = "execution-ledger") -> bool:
    return PROFILES_IMPL.is_real_turn_profile(t, require_profile(profile), BASE)


def digest_horizon(turns_input: Any, profile: str = "execution-ledger", *, tail: int | None = None) -> dict:
    return PROFILES_IMPL.digest_horizon_profile(turns_input, require_profile(profile), BASE, tail=tail)


def audit_progress(trace_input: Any, profile: str = "execution-ledger") -> dict:
    return PROFILES_IMPL.audit_progress_profile(trace_input, require_profile(profile), BASE)


# progress-report@1 统一载荷构造器（三处消费方共用）
build_report = REPORT_IMPL.build_report
derive_summary = REPORT_IMPL.derive_summary
derive_unselected_paths = REPORT_IMPL.derive_unselected_paths
render_summary_md = REPORT_IMPL.render_summary_md
postmessage_payload = REPORT_IMPL.postmessage_payload

# method-map@1 确定性投影（宿主 MCP / skill / 8770 网页视图共用同一真相源）
METHOD_MAP_IMPL = _load_module("_progress_core_method_map", _HERE / "method_map.py")
METHOD_MAP_SCHEMA = METHOD_MAP_IMPL.METHOD_MAP_SCHEMA
project_method_map = METHOD_MAP_IMPL.project
project_method_runs = METHOD_MAP_IMPL.project_runs
resolve_method_session_path = METHOD_MAP_IMPL.resolve_session_path


__all__ = [
    "CONTRACT", "CORE_VERSION", "TAIL", "REPORT_SCHEMA", "PROFILES",
    "ICE_OVERRIDDEN_CODES", "ICE_EXTENSION_RULES", "ICE_NOTES", "ICE_HORIZON_NOTE",
    "BASE", "PROFILES_IMPL", "core_contract", "require_profile",
    "is_base_real_turn", "kept_seqs_through", "build_mindmap", "parse_json",
    "md_one", "mm_safe", "to_array",
    "is_real_turn", "digest_horizon", "audit_progress",
    "build_report", "derive_summary", "derive_unselected_paths",
    "render_summary_md", "postmessage_payload",
    "METHOD_MAP_SCHEMA", "project_method_map", "project_method_runs",
    "resolve_method_session_path",
]
