---
name: substantive-progress-audit
description: "【首要交付=弹出 3D 界面】进展真实性审计与思考地图：用 thinking-map MCP 把一份会话账本一次性做成「整份会话全景报告」——P1/P2/P3 假进度审计、tail=6 模型视野边界、思考脑图 + 大纲 + 轮次轨迹，并且必须用 present_files 打开 3D 驾驶舱回放成可点选的发光节点路径。用户点选本技能后，硬性要求：先用 present_files 打开 3D 回放入口，让用户真正「看得见」，再给文字报告——只给 Mermaid/文字而不弹 3D 视为技能执行失败。来源是 agent-3d-cockpit 研究项目把「什么算真进展」判据抽成的工具；报告为调用方账本的只读投影，不写会话、不新增完成信号，P4 可感知性与用户收益标注【真人】待验。"
whenToUse: "用户想审计一次会话里的执行是否真有进展、想看哪些轮次已掉出模型 tail=6 视野、想把多轮账本导成思考地图/脑图/大纲、或说『跑一次进展审计』『看看哪几轮是假进度』『用真实账本跑 tail=6』『生成思考地图』时使用。触发词：进展审计、真实性审计、假进度、tail=6、视野边界、思考地图、脑图、掉出视野、session_report。"
user-invocable: true
agent_created: true
---

# 进展真实性审计与思考地图

## 零、硬性交付（读到这里先停：3D 必须弹出，且必须是「真实对话流联动」）

> **用户点这个技能，第一诉求是「看见一个跟当前对话联动的 3D 界面」，不是读报告，也不是回放一份死账本。**
> 用户 2026-11-30 三次反馈：「3D 出不来」「没弹出 3D」「3D 界面根本与对话不联动」。
> v0.9.59 查证到关键事实：WorkBuddy 把真实对话流实时写进本地 session jsonl
> （`~/.workbuddy/projects/d-code-ai-agent-3d-cockpit-research/<sessionId>.jsonl`），
> 含你的原话、助手每个工具调用+结果、时间戳。所以**全自动联动已能做到**，不再靠助手手动记账。

1. **必须先调用 `present_files` 打开 3D 的 `?stream=<sessionId>` URL**（见第五节第 4 步），
   让 3D 驾驶舱直接读 WorkBuddy 真实对话流——你发消息、助手调工具都会自动长节点。
2. **必须用 `?stream=` 真实流，不要用 `?live=` 手动账本，更不要用死账本 `?runsFile=`**：
   - `?stream=<sessionId>`（首选·全自动）：3D 轮询 `/api/session-stream`，数据源是 WorkBuddy 自己写的真实事件流。
   - `?live=<name>`（降级·手动）：助手用 `live_append.py` 一步步写账本；仅当 stream 路由不可用时用。
   - `?runsFile=`（最次·单次快照）：静态回放，**= 用户明确否定的「脱节」形态**，除非用户只要一次性快照否则不用。
3. **严禁**只输出 Mermaid/文字报告就结束——那是用户明确否定的失败形态。文字报告只能作为 3D 之后的补充。
4. 只有两种情况允许跳过 3D：① 8770 后端确实没起（要先 curl 确认，不是猜）；② 用户明确说"这次只要文字"。跳过时必须如实说明原因，不得静默省略。
5. 打开顺序：**先**确认 8770 在跑 → `present_files` 打开 `?stream=<sessionId>` → 3D 自动读真实对话流、随对话生长 → **再**在对话里给审计/视野摘要 + 诚实边界。不要反过来。

> **诚实边界（不可越）**：`?stream=` 读的是本地会话日志的**只读投影**，不写会话、不改执行链、不新增完成信号。
> 节点类型：Q=你的提问(source:user)、T=真实工具调用+结果(source:tool)、A=助手回答(source:assistant)，
> **一律不冒充 llm 执行链**。工具成功执行按 P1 硬证据计入「真实」（比 llm 自证更硬，因为带真实工具名/参数/结果/时间戳），但 source 原样显示。
> 节点位置是按轮序的确定性示意布局（非真实轨迹），思考过程不画。P4 可感知性仍【真人】待验。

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
4. **【不可跳过·本次调用的核心交付】用 `present_files` 打开联动的 3D（真实流优先）**：
   - 这是硬动作，不是"默认呈现"的可选项。做完第 3 步后先完成本步再写文字报告。禁止跳过、禁止只给文字兜底（除非 8770 没起，见末条）。
   - 先确认 8770 后端在跑：`curl -s --noproxy '*' -o /dev/null -w "%{http_code}" http://127.0.0.1:8770/` 返回 200 即可（**绕过代理**；不要等 /api/health，它探 8083 忙时慢 4s，但页面 7ms 秒开与该延迟无关）。
   - **★ 真实对话流方案（首选·全自动，v0.9.59）**：
     1. 当前会话 ID 就是本会话 `<sessionId>`（本环境为 `5988fb64-c0f6-4f57-a7c9-70c84440e93c`；也可从 `~/.workbuddy/projects/d-code-ai-agent-3d-cockpit-research/` 下找最新修改的 `.jsonl` 文件名）。
     2. **立即**调用 `present_files`，`files` 传 `http://127.0.0.1:8770/?stream=<sessionId>&tail=6&tools=2`，`cwd` 传 `D:/code/ai/agent-3d-cockpit-research`。
     3. 3D 每 1.5s 轮询 `/api/session-stream`，直接读 WorkBuddy 会话日志——**你发消息、助手调工具、出结果都自动长节点**，无需手动写账本。Q=你的提问(蓝)、T=真实工具(绿✓/红✗)、A=助手回答(青)，每轮按 tail=6 标视野内/掉出。验证：`curl -s --noproxy '*' "http://127.0.0.1:8770/api/session-stream/<sessionId>?tail=6&tools=2"` 返回 `{"ok":true,"runs":[...]}`。
   - **live 手动账本方案（降级，v0.9.58）**：仅当 `/api/session-stream` 不可用时使用：
     1. 生成一个 live 会话名，如 `live-<任务关键词>-<MMDD>`（白名单 `^[A-Za-z0-9_-]{1,80}$`）。
     2. 用写入通道 push 第 1 步（诊断/起点，必须带真实凭据）：
        `D:/tools/Python312/python.exe D:/code/ai/agent-3d-cockpit-research/workbuddy-mcp/live_append.py --name <name> --context "<这步做了什么>" --output "<真实凭据：文件/测试/工具结果>"`
     3. **立即**调用 `present_files`，`files` 传 `http://127.0.0.1:8770/?live=<name>`，`cwd` 传 `D:/code/ai/agent-3d-cockpit-research`。
     4. 之后**每完成一个实质步骤**就再调一次 `live_append.py` 追加一步——3D 每 1.5s 轮询，账本多一条就长一个节点，顶部提示「对话推进：第 N 步已上屏」。这就是用户要的因果联动。
     5. 只做单次快照审计、不需要联动时，才降级用静态 `?runsFile=/api/replay-runs/<name>`（把账本放 `LIVE/replay/<name>.json`）——但记住用户已明确说死账本回放=脱节，能 live 就 live。
   - 长链接（极简一次性）：`http://127.0.0.1:8770/?runs=<encodeURIComponent(JSON.stringify(runs))>`，账本全在 URL。
   - stream/live/回放都不依赖 WS/8083/执行链；模型忙也能看。诚实边界：stream 只读本地会话日志的投影，节点 source=user/tool/assistant 一律不冒充 llm；工具成功执行按 P1 硬证据计入"真实"（带真实工具名/参数/结果/时间戳）但 source 原样显示；节点位置是示意布局非真实轨迹；不写会话、不新增完成信号。
   - 若 8770 没起（curl 非 200）：如实告诉用户"3D 后端未启动，本次无法弹出"，给出启动方式，文字报告兜底——但仍不得声称已打开 3D。
5. 文字报告作为补充：先给审计结论与视野边界摘要，再展开脑图/大纲/轨迹。**不要再只输出 Mermaid 文本就当作"可视化"交付**——用户已明确反馈那样效果很糟。
6. 附诚实边界声明（见下），不可省略。

## 五·附 · 3D 回放入口（v0.9.57 静态回放 / v0.9.58 live 联动）

驾驶舱 `prototype/index.html` 有两种投影模式：
- **live 联动（v0.9.58，默认）**：`?live=<name>` 短轮询 `LIVE/replay/<name>.json`，账本每一步都在 3D 长成节点；`workbuddy-mcp/live_append.py` 是写入通道（原子写、source=assistant、不冒充 llm）。测试 `prototype/test_live_replay.js` 9/9。
- **静态回放（v0.9.57）**：`?runs=` / `?runsFile=` 一次性注入账本 → 确定性扇形布局的发光节点 + 序号牌 + 会话全景面板。

关键事实：
- 节点位置是**按轮序的确定性示意布局，不是真实行驶轨迹**——面板已明说，回答里也要带一句。
- 每轮来源/token/达成度严格照账本原样显示，缺字段标「—」不补造；视野边界按 tail=6 算，与 `digest_horizon` 同源。
- live 联动写的是**助手在对话里完成的、带凭据的一步**（source=assistant），不是模型执行链自证；做不到「用户打字→3D 自动变」的全自动联动（WorkBuddy 对话流不开放给本地页面），只做「助手写入→3D 长节点」的反向因果联动。
- 不写会话、不改执行链、不新增完成信号；P4 可感知性仍【真人】待验。
- 回放入口测试：`prototype/test_replay.js`（17/17）、`prototype/test_live_replay.js`（9/9）；3D 不变量回归 `test_rail_camera`/`test_calm_motion`/`test_view_horizon`/`test_mindmap_export` 全绿。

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
- **live 联动**（v0.9.58）：前端 `prototype/index.html` 的 `startLiveReplay()`（`?live=<name>`，1.5s 短轮询，增量静默重绘、保持机位、测试钩子 `window.__cockpitLive`）；写入通道 `workbuddy-mcp/live_append.py`（原子写、自动 seq、source=assistant）；测试 `prototype/test_live_replay.js` 9/9（验证 2→3 节点实时生长、机位不跳、无变化不重绘）。写入的账本与静态回放共用 `LIVE/replay/<name>.json` 与同一只读路由。
