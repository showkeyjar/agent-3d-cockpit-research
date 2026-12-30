---
name: substantive-progress-audit
description: "进展真实性审计、思考地图与方法地图：零入参只读当前真实会话日志，一次产出决策骨架、未选之路、阶段×思维工具谱系、你可能没留意的环节、tail=6 视野边界与 P1 工具硬证据；也可对显式账本做 P1/P2/P3 假进度审计与 Mermaid 脑图。纯 MCP / 只读投影，不依赖 8770 后端，不强制弹 3D；3D 独立常驻窗口为可选按需回放。全部为只读投影，不写会话、不新增完成信号，P4 可感知性与用户收益标注【真人】待验。"
whenToUse: "用户想审计一次会话是否真有进展、想看哪些轮次已掉出 tail=6 视野、想看散落在多轮里的决策与未选之路、想看自己不自觉用了哪些思维工具与处于什么阶段、想看没留意的环节、或说『跑一次进展审计』『看看哪几轮是假进度』『用真实账本跑 tail=6』『生成思考地图』『方法地图』时使用。触发词：进展审计、真实性审计、假进度、tail=6、视野边界、思考地图、方法地图、阶段工具谱系、没留意的环节、脑图、掉出视野、session_report、session_report_auto、method_map。"
user-invocable: true
agent_created: true
---

# 进展真实性审计、思考地图与方法地图

## 一、默认交付（纯 MCP，不依赖 8770 / 不强制弹 3D）

**首选在宿主对话内直接给出一次只读摘要**：零入参调用 `session_report_auto()`，一次拿到四节——

1. **决策骨架与未选之路**：真实 `AskUserQuestion` 的问题、用户选择、被放弃的候选、决策前真实工具依据；
2. **阶段 × 思维工具谱系**：归因 / 拆解 / 收敛 / 构造 / 验证 / 固化 / 纠偏 / 显影，按真实轮次聚合成阶段，每枚工具带证据轮次；
3. **你可能没留意的环节**：四类客观提醒——已掉出视野、无确认推进、回到旧阶段、未选之路堆积，只报客观存在与证据；
4. **意图主线 + P1 硬证据统计**：工具成功/失败次数与 tail=6 视野边界。

- **不要求用户手工导出 runs.json，也不要求 8770 后端在跑**：`session_report_auto` 零入参直读 `~/.workbuddy/projects/<slug>/<sessionId>.jsonl`，纯 stdlib 投影，约 2 秒。
- **不强制 `present_files` 弹窗**：一次性预览面板关掉即失效，每轮重弹是用户明确否定的「临时补丁」。3D/网页视图仅在用户主动要求看图形，或已开独立常驻窗口时作为按需空间回放。
- 若用户想长期常驻观察，提示其双击桌面 `3D驾驶舱-常驻.cmd`（`tools/open_cockpit.py --standalone`，默认 `outline=1`）。助手无法代为常驻，也不要假装已帮其开启。

## 二、调用路径

thinking-map 是注册在 `~/.workbuddy/mcp.json` 的本地 stdio MCP server（不在连接器管理页卡片列表）。调用分两步：

1. 用 `ToolSearch` 按名称或关键词发现 `session_report_auto` / `method_map` / `session_report`。
2. 用 `DeferExecuteTool` 调用。若本会话搜不到，提示用户重开/刷新连接器（新工具需刷新工具缓存）。

| 工具 | 何时用 | 入参 |
|---|---|---|
| `session_report_auto` | **默认入口**：零入参一次出决策骨架 + 方法地图 + P1 证据 | 全部可选：`session_id`（缺省 `auto`）/ `tail_intents` / `tools_per_intent` |
| `method_map` | 只要「阶段 × 工具谱系 + 没留意的环节」，或 ICE Pi 显式 runs | 全部可选：`session_id` / `tail_intents` / `runs_json` |
| `session_report` | 显式账本入口（浏览器导出的 runs JSON） | `runs_json`（必填）；可选 `question` / `candidates_json` / `groups_json` / `source` / `persist` / `filename` |
| `digest_horizon` | 只要 tail=6 视野边界 | `turns_json` |
| `progress_audit` | 只要原型账本的 P1/P2/P3 审计 | `trace_json` |
| `thinking_map_build` | 只要脑图 + 大纲（需显式候选） | `candidates_json` |
| `ledger_persist` | 把显式账本落盘（唯一写文件工具） | `runs_json` |

**不要让用户手动在多个工具间倒数据，也不要为了看方法地图去启动 8770。** 无真实账本时不得编造候选/轮次/凭据；显式账本缺省候选树时，脑图不画候选。

## 三、判据域（关键，避免误报）

- `session_report_auto` / `method_map` 面向**宿主真实会话流**（source=user / tool / assistant）：工具成功执行（带真实工具名/参数/结果/时间戳）按 P1 硬证据计入，**不冒充 llm 执行链**，因此**不套用**原型 `audit_progress()` 的 llm 四态判据（否则会把 user/tool 节点误报成 `UNKNOWN_SOURCE` / `P2_MISSING_OUTPUT`）。
- `method_map` 的方法地图判据为 `agent-3d-cockpit/method-map@1`，与 8770 网页视图 `/api/method-map/{name}` 和 ICE Pi `/api/method-map/runs` **共用同一份纯函数**（`progress_core/method_map.py`），不调用 LLM、不做价值判断；ICE Pi runs 无结构化 AskUserQuestion，决策与未选之路恒为空，不编造。
- `progress_audit` / `session_report` 面向**原型自身账本**（source ∈ llm / fast / local / offline），保持原有 P1/P2/P3 判据不变。
- 两域的报告尾部均标注 P4 与用户收益【真人】待验。

## 四、标准执行流程

1. `ToolSearch` → `DeferExecuteTool` 调 `session_report_auto()`（零入参）。
2. 在对话里给出四节摘要：决策骨架（已选 / 未选之路 / 真实工具证据）、阶段 × 工具谱系、你可能没留意的环节、意图主线与视野边界，并附诚实边界。
3. 用户只要方法纲领或提供 ICE Pi runs 时，改调 `method_map()`；用户显式提供了浏览器 runs JSON 时，改走 `session_report`，并默认 `persist=false`（只读）。
4. 仅当 8770 后端在跑（`curl -s --noproxy '*' -o /dev/null -w "%{http_code}" http://127.0.0.1:8770/` = 200）且用户明确要看图形时，才按需打开 `http://127.0.0.1:8770/?stream=auto&outline=1&tail=6&tools=2&reopen=<当前Unix秒>`（默认纯 2D 思维纲领，点右上「空间回放 ↗」才进 3D）；若用户已开独立常驻窗口则不必再弹。

## 五、诚实边界（不可回退）

- 全部为**只读投影**：不写会话、不改执行链、不新增完成信号；`ledger_persist` 只写调用方提供的原始账本且缺省拒绝覆盖。
- 盲点提醒只报告日志中客观存在的四类事实与真实证据轮次，**不判断用户是否真的没留意**；工具与阶段同样只做确定性文本/工具命中，不臆测心理。
- 报告只证明「信息在真实日志/账本里、投影算对了」，**不证明**用户感到进展或思考更好；P4 可感知性与用户收益属【真人】待验。
- `tail=6` 的「掉出」描述的是意图轮/账本序列窗口；跨会话拼接不等于同会话语义遗忘，不得当作 H4.1/RQ5 实证。
- 测试通过 / 有账本记录 ≠ 假设成立。

## 六、实现位置与维护

- 单一真相源：`progress_core/method_map.py`（`method-map@1`，纯 stdlib）；8770 后端 `prototype/backend/method_map.py` 为兼容 re-export。
- MCP：`workbuddy-mcp/thinking_map_mcp_server.py`（7 工具）、`conversation_adapter.py`（零入参自动取数 + 四节文本）、`thinking_map_core.py`（P1/P2/P3 判据）、`full_report.py`（显式账本编排）；只读会话投影器在 `prototype/backend/thought_map.py` 与 `session_stream.py`（纯 stdlib）。
- DSH 插件 `dsh-plugin/`（`@xidong-ai/dsh-thinking-map`）共享同一套工具语义；改动后跑 `workbuddy-mcp/test_*.py`、`prototype/backend/test_method_map.py` 与 `dsh-plugin` 的 `node --test test/*.test.js` 一致性回归。
- 配置：`~/.workbuddy/mcp.json` 的 `thinking-map` 条目（启用），权限信任记录在 `~/.workbuddy/mcp-approvals.json`。
