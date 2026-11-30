---
name: substantive-progress-audit
description: "进展真实性审计与思考地图：用 thinking-map MCP 把一份会话账本一次性做成「整份会话全景报告」——P1/P2/P3 假进度审计、tail=6 模型视野边界、Mermaid 思考脑图 + 可编辑大纲 + 轮次轨迹，并在 3D 驾驶舱里回放成可点选的发光节点路径。来源是 agent-3d-cockpit 研究项目把「什么算真进展」的判据抽成的工具。用户点选本技能后，按本文件流程调用 thinking-map 工具完成分析，并默认用 present_files 打开 3D 回放入口让用户真正「看得见」；报告为调用方账本的只读投影，不写会话、不新增完成信号，P4 可感知性与用户收益标注【真人】待验。"
whenToUse: "用户想审计一次会话里的执行是否真有进展、想看哪些轮次已掉出模型 tail=6 视野、想把多轮账本导成思考地图/脑图/大纲、或说『跑一次进展审计』『看看哪几轮是假进度』『用真实账本跑 tail=6』『生成思考地图』时使用。触发词：进展审计、真实性审计、假进度、tail=6、视野边界、思考地图、脑图、掉出视野、session_report。"
user-invocable: true
agent_created: true
---

# 进展真实性审计与思考地图

## 一、这个技能解决什么

把一份会话账本（浏览器导出的 `runs` JSON）转换成三件可读的东西：

- **进展真实性审计（P1/P2/P3）**：标出「声称完成但无 ack 也无真实 token」的假进度、演示模拟、综合终版、无输入数据分析、中断却声称完成等。
- **模型视野边界（tail=6）**：哪些真实轮仍在模型摘要视野内、哪些从哪一轮起掉出、哪些不进摘要。
- **思考地图**：Mermaid 脑图 + 可编辑 Markdown 大纲 + 轮次轨迹。

来源是 `agent-3d-cockpit` 研究项目的结论「什么算真进展」，只抽纯逻辑，不带 Three.js / uvicorn / WebSocket / 35B 单槽。

## 二、调用路径（关键：MCP 工具是按需调用，无手动入口）

thinking-map 是注册在 `~/.workbuddy/mcp.json` 的**自定义 MCP server**，不在左下角「连接器」管理页的卡片列表里——这是设计如此，不是故障。它提供 5 个工具，全部以 `mcp__thinking-map__` 为前缀。调用分两步：

1. 用 `ToolSearch` 按名称或关键词发现工具（如 `session_report`、`进展审计`）。
2. 用 `DeferExecuteTool` 传入工具名与参数调用。

**优先只用 `session_report` 单一入口**：它一次输出审计 + 视野 + 脑图 + 大纲 + 轨迹。除非用户明确只要某一项，才用下面的原子工具。不要让用户手动在多个工具间倒数据。

## 三、五个工具

| 工具 | 何时用 | 必填参数 |
|---|---|---|
| `session_report` | **默认入口**，一次出整份报告 | `runs_json`；可选 `question` / `candidates_json` / `groups_json` / `source` / `persist` / `filename` |
| `digest_horizon` | 只要 tail=6 视野边界 | `turns_json` |
| `progress_audit` | 只要 P1/P2/P3 审计 | `trace_json` |
| `thinking_map_build` | 只要脑图 + 大纲（需显式候选） | `candidates_json`；可选 `question` / `groups_json` / `turns_json` / `events_json` / `source` |
| `ledger_persist` | 把账本落盘（唯一写文件工具） | `runs_json`；可选 `filename` / `directory` / `allow_overwrite` |

## 四、账本从哪来（常见卡点）

- 原型账本 `_runs` 只存在浏览器页面内存、**从不落盘**。要真实同会话账本，让用户在驾驶舱连续提问若干轮后点「导出 runs .json」，把内容贴进对话或存成文件再读。
- `runs_json` 接受两种形态：`exportRuns('json')` 的整包对象（`{"schema":"agent-3d-cockpit/runs@1","runs":[...]}`），或裸 runs 数组。
- 没有真实账本时也能用构造数据演示算法，但**必须明确标注这是构造数据**，不得当作真实会话证据。
- `candidates_json` 缺省时脑图不含候选树——这是「不编造候选」的纪律，不要替用户补候选。

## 五、标准执行流程

1. 确认输入：拿到 `runs_json`。没有就先向用户索取导出的账本，或用明确的构造数据并声明。
2. `ToolSearch` 发现 `mcp__thinking-map__session_report`（本会话若搜不到，提示用户重开连接器刷新工具缓存——新工具在信任时缓存）。
3. `DeferExecuteTool` 调用 `session_report`，传入 `runs_json` 与可选的 `question`。默认 `persist=false`（只读）；用户要留存才传 `persist=true` 并给 `filename`。
4. **默认呈现 3D 回放**（用户 2026-11-30 明确要「看得见的思考辅助」，不再只要文本/Mermaid）：
   - 先确认 8770 后端在跑：`curl -s --noproxy '*' -o /dev/null -w "%{http_code}" http://127.0.0.1:8770/` 返回 200 即可（**绕过代理**；不要等 /api/health，它探 8083 忙时慢 4s，但页面 7ms 秒开与该延迟无关）。
   - **短链接方案（推荐）**：把账本 json 存到 `LIVE/replay/<name>.json`，用 `http://127.0.0.1:8770/?runsFile=/api/replay-runs/<name>`。后端有只读白名单路由，只服务 `replay/` 下 `^[A-Za-z0-9_-]{1,80}$。json`，防目录穿越。例：`?runsFile=/api/replay-runs/real-journey-9`。
   - **长链接方案（无需写文件）**：`http://127.0.0.1:8770/?runs=<encodeURIComponent(JSON.stringify(runs整包或数组))>`，账本全在 URL，纯前端 7ms 秒开（12KB URL 也能用，只是不便分享）。
   - 用 `present_files` 传该 URL 在内置浏览器打开——用户能看到发光节点（绿=视野内 ✓、琥珀=掉出 ↓）、点节点看该轮来源/token/达成度。
   - 回放不依赖 WS/8083/执行链；即使模型忙也能看。它只做只读投影，不写会话、不新增完成信号。
   - 若 8770 没起：提示用户，不要伪造链接；仍可用文字报告兜底。
5. 文字报告作为补充：先给审计结论与视野边界摘要，再展开脑图/大纲/轨迹。**不要再只输出 Mermaid 文本就当作"可视化"交付**——用户已明确反馈那样效果很糟。
6. 附诚实边界声明（见下），不可省略。

## 五·附 · 3D 回放入口（v0.9.57）

驾驶舱 `prototype/index.html` 新增只读回放模式：`?runs=` 注入账本 → 确定性扇形布局的发光节点 + 序号牌 + 会话全景面板。关键事实：
- 节点位置是**按轮序的确定性示意布局，不是真实行驶轨迹**——面板已明说，回答里也要带一句。
- 每轮来源/token/达成度严格照账本原样显示，缺字段标「—」不补造；视野边界按 tail=6 算，与 `digest_horizon` 同源。
- 不写会话、不改执行链、不新增完成信号；P4 可感知性仍【真人】待验。
- 回放入口测试：`prototype/test_replay.js`（17/17）；3D 不变量回归 `test_rail_camera`/`test_calm_motion`/`test_view_horizon`/`test_mindmap_export` 全绿。

## 六、诚实边界（不可回退）

- 所有工具都是**只读投影**：输入全部由调用方给出，不读会话、不伪造轮次/候选/凭据、不新增完成信号。`ledger_persist` 是唯一写文件工具，也只写调用方提供的原始账本，缺省拒绝覆盖。
- 报告只证明「信息在账本里、投影算对了」，**不证明**用户感到进展或思考更好。P4 可感知性与用户收益属【真人】待验。
- tail=6 的「掉出」描述的是账本序列位置；跨会话拼接的字段序列不等于同会话语义遗忘，不得当作 H4.1/RQ5 实证。
- 测试通过 / 有账本记录 ≠ 假设成立。

## 七、实现位置与维护

- 源码：`D:/code/ai/agent-3d-cockpit-research/workbuddy-mcp/`（`thinking_map_core.py` 纯逻辑、`thinking_map_mcp_server.py` server、`full_report.py` 聚合编排）。
- 与 DSH 插件 `dsh-plugin/`（`@xidong-ai/dsh-thinking-map`）共享同一套工具语义；两侧 core 与聚合报告各有跨语言一致性测试（`test_consistency.py` / `test_report_consistency.py`），改任一侧都要重跑。
- 配置：`~/.workbuddy/mcp.json` 中的 `thinking-map` 条目；信任记录在 `~/.workbuddy/mcp-approvals.json`。
- **3D 回放**（v0.9.57）：前端 `prototype/index.html` 的 `REPLAY` 模块（`?runs=` / `?runsFile=` / 顶栏「载入账本」粘贴）；后端 `prototype/backend/server.py` 的 `/api/replay-runs/{name}` 只读白名单路由；账本静态文件放 `LIVE/replay/<name>.json`。改动必须 repo↔LIVE 双向同步 + md5 校验，后端改动要重启 uvicorn 才生效。回放入口测试 `prototype/test_replay.js` 17/17。
