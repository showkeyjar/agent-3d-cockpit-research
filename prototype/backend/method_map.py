#!/usr/bin/env python3
"""方法地图投影器的 HTTP 后端兼容入口。

权威实现已上移到 `progress_core/method_map.py`（与 thinking_map_core.py 同属
progress-core@1 纯函数层），使宿主 MCP、skill 与 8770 网页视图共用同一套确定性判据，
不产生规则漂移。保留本文件是为了 server.py 与 test_method_map.py 的既有导入路径。
"""
import sys
from pathlib import Path

_HERE = Path(__file__).resolve()
_CANDIDATES = (
    _HERE.parents[2],                                    # repo: <root>/prototype/backend/
    _HERE.parents[1],                                    # LIVE: <live>/backend/
    _HERE.parents[1].parent / "agent-3d-cockpit-research",
)
_ROOT = next((p for p in _CANDIDATES if (p / "progress_core" / "method_map.py").is_file()), _CANDIDATES[0])
if str(_ROOT) not in sys.path:
    sys.path.insert(0, str(_ROOT))

from progress_core.method_map import (  # noqa: E402,F401
    DEFAULT_PROJECTS_DIR,
    SESSION_NAME_RE,
    STAGE_BY_ID,
    STAGE_DEFS,
    TOOL_RULES,
    _assemble,
    _blind_spots,
    _chosen_of,
    _decisions,
    _match_question,
    _signals_for_round,
    _split_rounds,
    _stage_for_round,
    METHOD_MAP_SCHEMA,
    extract_user_query,
    load_rows,
    parse_args,
    parse_choice_text,
    project,
    project_runs,
    raw_output_text,
    resolve_session_path,
)

if __name__ == "__main__":
    from progress_core import method_map as _impl
    _impl.main()
