# 本地智能体工具 × ICE 接入失效：归因与解决思路（2026-12-29）

> 命题：`agent-3d-cockpit-research` 的产出（MCP 工具 / DSH 插件 / 3D 驾驶舱 / 进展审计判据）
> 在本机各智能体工具与 ICE 体系里都「用不起来」。本文只做**可复核的事实归因 + 可落地的解决设计**，
> 不把「装置层✅」冒充「用户收益✅」——P4 可感知性与 H1–H4 假设仍【真人】待验。

---

## 0. 一句话结论

不是代码没写，而是**四层同时断链**：

1. **激活断链**：主载体（WorkBuddy MCP、DSH 插件）根本没启用/没安装；
2. **输入契约断链**：已写的工具全部要求调用方先手工导出并序列化 `*_json` 账本，与宿主无自动取数通道；
3. **输出价值断链**：产物是孤立的 Markdown/Mermaid 报告，既不回写宿主、也不在宿主界面里改变用户的行动因果；
4. **ICE 耦合断链**：ICE 没有消费本项目，而是**另起一套平行实现**并通过相对路径动态加载本项目的单个纯函数文件，形成多份判据漂移和重运行时负担。

因此过去几轮「补弹窗 / 加常驻窗口 / 加思考地图」解决的都是第 3 层中的**呈现形态**，
而前两层从未被打通——这正是「窗口弹出来了、信息也在账本里，但就是没用起来」的机制性原因。

---

## 1. 事实盘点（每条可复现）

| 面 | 现状 | 证据 |
|---|---|---|
| WorkBuddy MCP | `thinking-map` 与 `agent-3d-cockpit` 均为 `"disabled": true` | `~/.workbuddy/mcp.json`；本会话工具目录中无 `mcp__thinking-map__*` |
| WorkBuddy 技能 | `substantive-progress-audit` 硬性要求调 MCP 工具 + `present_files` 弹 3D | `~/.workbuddy/skills/substantive-progress-audit/SKILL.md` 第 0/2/3 节 |
| DSH 插件 | `@xidong-ai/dsh-thinking-map@0.2.0` 已写、15/15 单测通过；**已装在 `~/.dsh/profiles/web`（link 到本仓库），但该 profile 不是当前运行的那一个**，宿主加载从未验证 | `~/.dsh/profiles/web/package.json` 含该 bundle 与 link；运行中 DSH NEXT 的 host.js 参数为 `C:\Users\smith\.dsh\profiles\desktop`（无该插件），harness 另用 `AppData\Roaming\dsh-desktop\harness\profiles\web`（仅 rate-limiter）；`dsh-plugin/package.json` 的 `dshWorkshop.evidence.install: null` |
| Claude Code | 无 MCP 注册 | `~/.claude.json` → `mcpServers: []` |
| Codex | 无 thinking-map / cockpit / ICE MCP 注册 | `~/.codex/config.toml` 仅 `node_repl` / `screenpipe` / `xiaozhi` / `ai-scientist` |
| 3D 后端 | 8770 在线、8083 在线；README 已声明「3D 原型冻结为研究证据库，不作为独立产品」 | `curl 127.0.0.1:8770/` = 200；README 顶部「载体方向（2026-11-30）」 |
| ICE 审计侧 | 已有自研 `ice/progress.py` + `ice/progress_cli.py` + `ice/mcp.py::ice_progress`，100 任务实跑 `pass (fail 0 / warn 0)`，视野内 6 / 掉出 59 / 不进摘要 35 | `python -m ice.progress_cli --db state/ice.db --tail 6` |
| ICE 桥接侧 | `ice/cockpit_bridge.py` 动态加载 `../agent-3d-cockpit-research/workbuddy-mcp/thinking_map_core.py`（记录 sha256）；`health` = 200 | `default_home()` / `load_core()`；`python -m ice.cockpit_bridge health` |
| ICE 控制台 | `ice/cockpit_console.py`（154 KB）用 iframe 嵌 8770 + Pi RPC，postMessage 双向联动（`ice:live-runs` / `ice:metrics` / `ice:select-task`）；8790 **当前未运行** | `README.md` 第 88–126 行；`curl 127.0.0.1:8790/` 无响应 |
| ICE 工作树 | 30+ 文件处于未提交修改（含 `cockpit_console.py` / `progress.py` / `cli.py`），并发演进中 | `git status --short` |

**关键反差**：ICE 侧不是「没接」，而是**接得过深且另起炉灶**；本项目侧不是「没写」，而是**没被激活且契约不可用**。

---

## 2. 四层归因（逐条可追到代码）

### 2.1 激活断链：能力存在 ≠ 宿主可调用

- `~/.workbuddy/mcp.json` 里两个自建 MCP 全被禁用。技能 `substantive-progress-audit` 却假设 `mcp__thinking-map__session_report` 必然存在，并要求「只给文字不弹 3D 视为技能执行失败」。于是用户点选技能时，流程在第 1 步就断了。
- README 自己写明「MCP 工具没有手动调用按钮、也不出现在连接器管理页」——把发现权完全交给模型的按需调用，再叠加 `disabled: true`，等于双层隐藏。
- DSH 侧 `dsh-plugin/` 完成了打包与单测，且曾在 `~/.dsh/profiles/web` 以 `link:` 安装；但该 profile 不是当前运行的 DSH NEXT 实例（其 host.js 指向 `~/.dsh/profiles/desktop`），harness 的 web profile 又是另一份目录，因此三个 profile 各说各话，宿主内工具加载始终未验证。
- Claude Code / Codex 根本没有适配器配置。每个宿主一套注册方式，且本仓库没有提供可复制的注册片段。

### 2.2 输入契约断链：工具要求用户「先倒数据」——违反项目自己的核心教训

`workbuddy-mcp/thinking_map_mcp_server.py` 的 5 个工具签名（`session_report` / `thinking_map_build` / `digest_horizon` / `progress_audit` / `ledger_persist`）**全部以 `runs_json` / `trace_json` / `candidates_json` 字符串为必填输入**；`session_report` 的 docstring 写着「喂一份浏览器导出的账本」。DSH 侧 `dsh-plugin/lib/tools.js` 完全同构。

这造成一个死循环：

```
宿主（WorkBuddy / DSH / Claude Code / Codex）没有标准接口把「当前会话账本」交给工具
        ↓
模型要么要求用户手工导出 JSON，要么只能编造一份 runs_json
        ↓
前者 = 把参数与倒数据复杂度转嫁用户（2026-11-30 已明令避免）
后者 = 违反「不伪造轮次/凭据」的诚实边界
        ↓
工具在真实会话中永远不被调用
```

更矛盾的是，本项目其实**已经实现了自动取数**：`prototype/backend/session_stream.py::resolve_session_path('auto')` 与 `thought_map.py::project()` 能直接读 `~/.workbuddy/projects/<slug>/<sessionId>.jsonl`；但这条能力被绑死在 8770 uvicorn + 浏览器轮询链上，而声称「零后端依赖」的 MCP/DSH 工具反而没有复用它。仓库里因此并存**两条互不兼容的数据管线**：

**P0 实跑还暴露了第三层隐蔽契约冲突——判据域不匹配**：若把 `session_stream.project()` 的真实会话 runs 直接喂给 `build_full_report()` / `audit_progress()`，会因判据要求 `source ∈ {llm, fast, local, offline}` 而把 user/tool/assistant 节点全量误报为 `UNKNOWN_SOURCE`，并对提问/工具轮误报 6 条 `P2_MISSING_OUTPUT`（真实会话 16 轮、真实轮 0、结论 fail）。也就是说「P1–P4 判据」原本只适用于本项目原型的 LLM 执行链账本，不能原样搬到宿主对话流；L0 内核必须显式区分 `execution-ledger` 与 `conversation-stream` 两个判据域。

| 管线 | 数据源 | 运行条件 | 归属 |
|---|---|---|---|
| A：离线工具 | 调用方传入 `*_json` 字符串 | 无后端，但要人工倒数据 | `workbuddy-mcp/`、`dsh-plugin/` |
| B：在线 3D | WorkBuddy 会话 jsonl → 8770 HTTP → 浏览器 | 8770 + 看门狗 + 8083 模型槽 | `prototype/backend/`、`index.html` |

### 2.3 输出价值断链：有报告、无因果、且有形态冲突

- `session_report` 产出 Markdown/Mermaid 后即结束：不回写宿主任务状态、不触发宿主界面变化、不产生「用户行动 → 可见因果变化」。而项目自己的 v0.9.58/v0.9.59 反复验证过：**用户能否看到自己行动产生因果变化，是「用起来了」的必要条件**。
- `substantive-progress-audit/SKILL.md` 的「必须 `present_files` 弹 3D」与用户 2026-11-30 定稿的**独立常驻窗口**方案冲突；每轮重弹正是用户明确否定的「临时补丁」。
- 证据语义天花板：审计结论 `pass (fail 0 / warn 0)` 只证明「信息在账本里、形式合规」，不能证明用户感到进展；ICE 侧「tail=6 掉出」也只是账本序列位置推算，ICE 设计文档已明确标注「掉出视野 = 模型真忘了 ❌ 不成立」。

### 2.4 ICE 体系断链：平行实现 + 硬路径耦合 + 协议代差

1. **不消费工具，只借一个文件**：`ice/cockpit_bridge.py::load_core()` 用 `importlib.util.spec_from_file_location` 从 `config.cockpit.home`（默认 `../agent-3d-cockpit-research`）动态加载 `thinking_map_core.py`，并记录 sha256。没有包版本、没有依赖声明——研究仓库一移动或核心签名一变，ICE 的 `cockpit_report` 直接报 `CockpitError`。
2. **多份判据并行演进**：`workbuddy-mcp/thinking_map_core.py`（Python）、`dsh-plugin/lib/core.js`（JS，靠一致性测试对齐）、`ice/progress.py`（独立的 P1/P2/P3 + 8 条 ICE 特有规则）三处各自维护「什么算真进展」。前两者有 5/5 逐字段一致性锁，ICE 那份**不在锁内**，语义漂移只是时间问题。
3. **3D 协议代差**：`ice/cockpit_bridge.py::task_runs()` 生成 `agent-3d-cockpit/runs@1` 快照包，走 `?task_id=...&runs=<urlencoded>` 旧回放路径；而 3D 前端的一等公民已是 `?stream=auto&map=1`（真实对话流 + 决策骨架）与独立 `--app` 窗口。ICE 控制台另造 `ice:live-runs` postMessage 投影（`cockpit_console.py:656`），等于为同一个概念写了第三套编码器。
4. **运行时面过重**：走通 ICE 的 3D 主视图需要 `uvicorn 8770` + 看门狗 + `8083` 本地模型 + `pi-coding-agent` 全局 npm 包 + `8790` 控制台 + `--approve` 信任本地 `.pi`。对「只读账本报告」而言，这与「太重没人用」的既有结论正面冲突。
5. **注册表不一致**：`ice/mcp.py` 实际暴露 10 个工具（含 `ice_progress`），README 写 9 个；且 ICE MCP 本身未注册进 WorkBuddy / Codex / Claude Code 任何一个宿主，`python -m ice mcp` 需要手工启用。

---

## 3. 为什么前几轮修复没生效

| 轮次 | 做了什么 | 解决了哪一层 | 为什么仍「用不起来」 |
|---|---|---|---|
| v0.9.57–59 | 3D 账本回放 → live 联动 → 真实会话流 | 第 3 层（可见性） | 主载体未激活、无自动取数契约 |
| v0.9.60–61 | 独立常驻窗口 + 思考地图 | 第 3 层（增益） | 仍强依赖 8770 + WorkBuddy jsonl，其他宿主不适用 |
| 2026-11-30 | 抽 DSH 插件 + WorkBuddy MCP | 第 2 层（雏形） | 没安装/没启用；且沿用 `*_json` 手工入参 |
| 2026-12-02 | 移植判据进 ICE | ICE 自研 | 复制而非复用，产生第三份判据 |

**规律**：一直在「入口与呈现」上加码，没有动「激活 + 输入契约 + 单一内核」。

---

## 4. 解决思路：确定性内核 + 宿主适配器 + 按需可视化

### 4.1 三条不可回退的设计原则

1. **单一真相源**：P1–P4 判据、tail=6 视野、决策骨架只有一份规范与一套黄金样例；JS / Python / ICE 都是它的发行形态。
2. **零倒数据**：工具默认从宿主自身事件源只读取数；`*_json` 降级为可选覆盖参数，绝不作必填。
3. **按需可视化**：默认输出是宿主界面内的一段「决策骨架」文本/卡片；3D 只在用户主动打开常驻窗口或 ICE 控制台时作为回放载体，不作为技能硬性交付。

### 4.2 目标架构

```
                ┌────────────────────────────────────────────┐
                │  L0  progress-core（纯函数 · 版本化 · 零依赖）│
                │  事件/trace schema · P1–P4 判据 · tail=6     │
                │  决策骨架 · 黄金样例一致性测试                │
                └──────┬───────────┬───────────┬─────────────┘
                       │           │           │
        ┌──────────────▼──┐ ┌──────▼──────┐ ┌──▼──────────────┐
        │ L1 WorkBuddy    │ │ L1 DSH      │ │ L1 ICE / Codex  │
        │ 适配器：jsonl   │ │ 适配器：    │ │ 适配器：Store /  │
        │ session_report │ │ session dir │ │ rollout jsonl   │
        │ _auto()         │ │             │ │                 │
        └────────┬────────┘ └──────┬──────┘ └───────┬─────────┘
                 │                 │                │
                 └────────┬────────┴────────────────┘
                          ▼
        ┌─────────────────────────────────────────────────────┐
        │ L2  宿主内统一输出：progress-report@1（决策骨架）      │
        │   · 默认：宿主界面内 Markdown/卡片，无弹窗             │
        │   · 可选：常驻 3D 窗口 / ICE 控制台（同一份载荷回放）  │
        └─────────────────────────────────────────────────────┘
```

### 4.3 各宿主的具体接法

| 宿主 | 适配器读什么 | 工具/入口 | 需要改什么 |
|---|---|---|---|
| WorkBuddy | `~/.workbuddy/projects/<slug>/<sessionId>.jsonl`（复用 `session_stream.py` / `thought_map.py`，已是真源） | `session_report_auto(session_id="auto")`，`runs_json` 改可选 | `~/.workbuddy/mcp.json` 的 `thinking-map.disabled=false`；`SKILL.md` 删除「必须弹 3D」硬约束，与独立常驻窗口对齐 |
| DSH | DSH 会话目录/日志（`defineTool` 工厂已就绪） | `session_report` 增加自动会话路径 | 执行 `dsh plugin --profile web add ./dsh-plugin`，重启 profile 验证宿主加载；补 `evidence.install` |
| Claude Code / Codex | 各自 transcript / rollout jsonl | 同一 stdio MCP server | 仓库提供 `.mcp.json` 与 `[mcp_servers.thinking-map]` 注册片段；解析失败显式报「需传 session_path」，不编造 |
| ICE | `ice.store.Store` + `TaskCard` + `ReadOnlyLedger`（已具备） | `ice/mcp.py` 补 `ice_progress_report`（完整报告，区别于摘要 `ice_progress`） | `cockpit_bridge.load_core()` 改为 import 版本化 `thinking-map-core`；`ice/progress.py` 的 8 条 ICE 规则声明为 `profile="ice"` 扩展并纳入一致性测试；`task_runs()` 改发 `progress-report@1`，废弃第三套 runs 编码器 |

### 4.4 内核收敛的关键动作

- 把 `thinking_map_core.py` 与 `dsh-plugin/lib/core.js` 抽成带版本的 `thinking-map-core`（Python 包 + npm 包，共享 `contracts/progress-report@1.schema.json` 与 golden fixtures）。
- 扩展现有 `test_report_consistency.py`（当前 Node↔Python 5/5）到 **ICE 用例**：同一份账本喂给三端，断言审计 code、视野 seq、决策骨架逐字段相等。ICE 特有规则单独跑，不得覆盖通用判据。
- 删除 `load_core()` 的 `spec_from_file_location` 相对路径 hack；`ICE_COCKPIT_HOME` 保留为开发覆盖项而非生产依赖。

### 4.5 可视化协议收敛

定义一份只读载荷 `progress-report@1`（含 `audit` / `horizon` / `decisions` / `unselected_paths` / `evidence` / `provenance`），三处消费方共用：
- 常驻独立窗口（`?stream=auto&map=1`）：由后端从同一内核投影；
- ICE 控制台 iframe：由 `cockpit_bridge` 从 ICE 账本投影，不再维护独立 `ice:live-runs` 编码器；
- 宿主内默认输出：直接渲染同一载荷的决策骨架摘要。

---

## 5. 分阶段路线与验收判据

| 阶段 | 动作 | 验收（可复现） | 证据层 |
|---|---|---|---|
| **P0 激活修复** | `thinking-map.disabled=false`；装 DSH 插件；修订 `SKILL.md` 去掉「必须弹 3D」与 `runs_json` 必填假设；补 Codex/Claude 注册片段 | ToolSearch 可见 `session_report_auto`；DSH 工具列表含 `session_report`；`dsh plugin list` 见 `@xidong-ai/dsh-thinking-map` | 机制✅ |
| **P1 内核收敛** | `thinking-map-core` 版本化发行；ICE 改 import；ICE 特有规则列为扩展并纳入 golden fixtures | `test_report_consistency` 从 5/5 扩到三端全绿；ICE 移走/改名研究仓后 `cockpit_report` 仍可用 | 机制✅ |
| **P2 自动取数** | 四宿主适配器；`session_report_auto` 零参数跑通真实会话；ICE MCP 补 `ice_progress_report` | WorkBuddy 当前会话、ICE `state/ice.db`、DSH 会话、Codex rollout 各出一份非编造报告；无 `*_json` 必填项 | 机制✅ |
| **P3 协议收敛** | `progress-report@1` 统一三处可视化消费；ICE 控制台与常驻窗口读同一协议 | 同一账本下，报告摘要、常驻窗口、ICE 控制台的决策数与掉出数一致 | 机制✅ |
| **P4 真人验证** | 用上述真正被激活的工具跑 M2 A/B + RQ5 H4.1 | 真人数据进来后才允许讨论 H1–H4 是否成立 | 假设⬜【真人】 |

**纪律**：P0–P3 全绿仍只升级「装置层」，不得据此宣布「用户感到进展」或 M3 完成；ICE 当前 30+ 未提交文件处于并发修改，落地时只新增文件/工具注册，避免触碰 `ice/cli.py` 等高冲突面。

---

## 6. 风险与边界

- **不能把「启用 MCP」当成终点**：P0 只解决可见性；若 P2 未做，用户仍会被要求倒 JSON，结果仍是「用不起来」。
- **不能把 3D 抬回硬性交付**：与 2026-11-30「太重没人用」和独立常驻窗口定稿冲突。
- **自动取数只读**：适配器绝不动宿主会话/账本、不新增完成信号；解析失败显式报错，不猜、不补造。
- **ICE 语义限制如实标注**：`tail=6` 在 ICE 是序列位置推算而非模型真实遗忘；`task_runs()` 输出是 TaskCard 投影而非模型原文。
- **证据分层**：本文所有「现状」均为静态/运行时实测；假设层维持【真人】待验。

---

## 7. 相关文件索引

- 本项目：`workbuddy-mcp/thinking_map_mcp_server.py`、`workbuddy-mcp/thinking_map_core.py`、`workbuddy-mcp/test_report_consistency.py`、`dsh-plugin/lib/tools.js`、`prototype/backend/session_stream.py`、`prototype/backend/thought_map.py`、`prototype/backend/server.py`、`prototype/index.html`、`README.md`、`~/.workbuddy/skills/substantive-progress-audit/SKILL.md`
- ICE：`ice/progress.py`、`ice/progress_cli.py`、`ice/mcp.py`、`ice/cockpit_bridge.py`、`ice/cockpit_console.py`、`config/ice.json`、`docs/ICE_进展真实性审计集成设计.md`、`README.md`

---

## 8. P0 激活修复执行记录（2026-12-29）

已落地并验证（装置层 ✅）：

| 项 | 变更 | 验证 |
|---|---|---|
| WorkBuddy MCP | `~/.workbuddy/mcp.json` → `thinking-map.disabled = false`（旧 `agent-3d-cockpit` 保持 disabled，重依赖已判反证） | JSON 合法；新工具需刷新连接器后在当前会话可见 |
| 零入参自动取数 | 新增 `workbuddy-mcp/conversation_adapter.py` + `session_report_auto` 工具；只读 `prototype/backend/thought_map.py` 与 `session_stream.py`（纯 stdlib，零 8770 依赖）；按 `conversation-stream` 判据域诚实统计 P1 工具硬证据 | `test_session_report_auto.py` 3/3；`test_stdio_smoke.py` 1/1；其余 4 个单测全绿；无 `UNKNOWN_SOURCE`/`P2_MISSING_OUTPUT` 误报 |
| 技能校正 | 用户级与仓库级 `substantive-progress-audit/SKILL.md` 同步改写：默认宿主内决策骨架、去掉「必须弹 3D」与 `runs_json` 必填假设、记录两判据域 | 两份 md5 一致 `5a54b20b546f9d9e4a8c26878d4f8f07` |
| Claude Code / Codex | 新增项目级 `.mcp.json`；`~/.codex/config.toml` 追加 `[mcp_servers.thinking-map]` | `tomllib` 解析通过 |

**未代做（需用户操作，原因已查证）**：DSH 活跃 profile 是 `~/.dsh/profiles/desktop`，其官方安装入口为 `DSH_HOME=C:/Users/smith/.dsh "D:/tools/Programs/DSH NEXT/DSH NEXT.exe" --expose-internals "D:/tools/Programs/DSH NEXT/resources/app.asar/lib/plugin-cli.js" desktop add ./dsh-plugin`，装完需重启 DSH profile 才能验证宿主加载。因当前 DSH 正在运行且挂载着用户任务，未擅自改动活跃 profile。

**证据边界**：P0 只打通「激活 + WorkBuddy 零入参取数」，H1–H4 / P4 仍【真人】待验；P1 见第 9 节。

---

## 9. P1 内核收敛与 ICE 解耦执行记录（2026-12-29）

把「三份判据并行演进」收敛成**一份真相源 + 声明式 profile 差异**，不再复制整套审计逻辑，也不把外部实现绑定死在单个文件路径上。

| 项 | 变更 | 验证 |
|---|---|---|
| 版本化契约 | `workbuddy-mcp/thinking_map_core.py` 与 `dsh-plugin/lib/core.js` 增 `CONTRACT='progress-core@1'`、`CORE_VERSION='1.0.0'`；纯常量，不动判据 | `test_progress_core_contract.py` 三端版本一致；原 `test_consistency.py` 5/5、`test_report_consistency.py` 5/5 全绿 |
| 单一真相源门面 | 新增 `progress_core/__init__.py` + `progress_core/profiles.py`：共有判据 re-export 单一真相源；声明三个判据域 `execution-ledger` / `conversation-stream` / `ice`。ICE 差异精确登记为 **5 条规则覆盖 + 8 条特有扩展 + 1 条共有复用**（`INTERRUPTED_CLAIMED_DONE` 从 base findings 按轮次取证），另含 `is_real_turn`（额外要求 ack）与 `digest_horizon`（附 ICE note）的 profile 变体 | `test_progress_core_contract.py` 8/8；ICE profile 与 `ice/progress.py::audit_progress`、`digest_horizon` 在覆盖全部 13 条规则的 19 轮 fixture 上 **逐字段、逐条顺序、逐字文案完全相等** |
| ICE 桥接解耦 | `ice/cockpit_bridge.py::load_core` 优先按版本契约加载 `progress_core/__init__.py` 并校验 `CONTRACT`/`CORE_VERSION`，旧单文件 `thinking_map_core.py` 仅兼容回退；`tests/test_pi_client.py` 同步放宽路径断言 | `python -m ice.cockpit_bridge report --project ice --limit 5` 实跑返回 `progress_core/__init__.py`；`tests/test_progress.py` 29/29 全绿；`test_pi_client.py` 桥接相关用例全绿 |
| 三端一致性锁 | 新增 `workbuddy-mcp/test_progress_core_contract.py`（8 用例），与既有 Node↔Python `test_consistency.py`、`test_report_consistency.py` 共同锁住三端 | 本仓库 MCP 7 个测试文件全绿 + DSH Node 15/15 全绿 |

**刻意未触碰**：ICE 工作树有 30+ 文件处于并发未提交状态，`ice/progress.py` / `ice/cockpit_console.py` / `tests/test_progress.py` 均在改动列表中。因此本阶段不改 `ice/progress.py` 的实现，只以声明式 profile 锁死其行为并让桥接改依赖契约；待 ICE 工作树稳定后，可把 `ice/progress.py::audit_progress` 直接替换为 `progress_core.audit_progress(trace, profile="ice")`（已有逐字段等价测试作安全网）。

**已知并发既有失败（与本次改动无关）**：`ICE/tests/test_pi_client.py::test_console_default_view_is_3d_not_a_slash_command` 失败，原因是并发工作树中的 `ice/cockpit_console.py` 相对 HEAD 有 +258/-1 行改动；本阶段未碰该文件，用 HEAD 基线差异核对确认。

**证据边界**：P1 全部为装置层（判据契约、加载路径、一致性锁）✅，不动宿主激活状态、不改变 H1–H4 / P4【真人】待验结论。P2（ICE/DSH 零入参自动取数）、P3（`runs@1` → `progress-report@1` 协议收敛）尚未做。

---

## 10. P2 零入参自动取数执行记录（2026-12-29）

目标：消除「宿主没有把自身账本交给工具的通道 → 用户被迫倒 JSON」这一输入契约断链，覆盖 WorkBuddy / DSH / ICE 三个本地宿主。

| 宿主 | 落地 | 实跑证据（真实本地数据） |
|---|---|---|
| WorkBuddy（P0 已完成） | MCP `session_report_auto()` 零入参，只读当前会话 jsonl | `build_auto_report()` → 5 意图轮 / 12 工具成功 / 2 决策 |
| ICE | `ice_progress` 本身已是零必填参数，真正缺口是**从未注册到任何宿主**；现已注册到 `~/.workbuddy/mcp.json`、仓库 `.mcp.json`、`~/.codex/config.toml`（显式 `--config D:/code/ai/ICE/config/ice.json` + `PYTHONPATH`，不依赖 cwd） | stdio JSON-RPC 冒烟：9 工具、`ice_progress {}` 返回真实账本 `verdict=pass`、视野内 `[94,95,96,97,99,100]`；`tests/test_mcp.py` + `test_progress.py` 36/36 |
| DSH | 新增 `dsh-plugin/lib/auto_adapter.js`（纯 Node 标准库）+ 第 5 个工具 `session_report_auto`（零必填参数）；用 DSH 自带 Node 24 的原生 `node:zlib.zstdDecompressSync` 直接解压 `session.v*.jsonl.zstd`，确定性投影 `user/message` / `tool/call` / `tool/result` / `assistant/message`，过滤 `<system-reminder>` 与后台通知；插件升 0.3.0，中英文 README 同步 | 真实会话 `session-87ede9d3…/session.v4.jsonl.zstd`：4 真实意图轮 + 10 条系统注入过滤 / 194 工具调用（192✓ 2✗）/ 96 结论；DSH Node 24 与 Node 22 均 22/22 单测通过 |

**DSH 关键工程发现（不可回退）**
- DSH 会话以 `session.v4.jsonl.zstd` 存放；DSH NEXT 自带 Node 24.22.3 支持 `zlib.zstdDecompressSync`，因此零第三方依赖即可自动读真实会话。
- Node 22.23.4 的同名 API 只解出多帧 zstd 的第一帧（1 条 session 头），静默返回 0 工具证据。适配器显式检测「zstd 文件 >4KB 却无任何 tool/call 或 assistant/message」并**诚实降级报错**，绝不把截断数据当空会话报告；测试双 Node 版本均通过。
- DSH 把 `<system-reminder>` 和 `Background subagent` 通知也写进 `user/message`，必须过滤后才是真实用户意图；source 原样标 user/tool/assistant，不冒充 llm，也无候选树时不编造决策/未选之路。

**未代做（需用户操作）**：DSH 活跃 profile 是 `~/.dsh/profiles/desktop`，`session_report_auto` 要等用户按 P0 记录的官方 CLI 把 0.3.0 插件装进 `desktop` profile 并重启后才能在该宿主内调用；三宿主 MCP 均需刷新连接器/重开会话才可见新注册。

**证据边界**：P2 全绿仍是装置层 ✅（数据自动取到、投影算对、不倒数据不编造），H1–H4 / P4 保持【真人】待验；P3（`runs@1` → `progress-report@1` 协议收敛）未做。

---

## 11. P3 统一协议收敛执行记录（2026-12-29）

把「宿主内摘要 / 常驻 3D 窗口 / ICE 控制台 iframe」三处消费方收敛到同一只读载荷 `progress-report@1`，消除 `runs@1` 与 `ice:live-runs` 各自编码、各自计数的代差。

| 项 | 变更 | 验证 |
|---|---|---|
| 载荷契约 | 新增 `contracts/progress-report@1.schema.json`；`progress_core/report.py` 与 Node 镜像 `dsh-plugin/lib/report-contract.js` 提供唯一 `build_report` / `derive_summary` / `render_summary_md` / `postmessage_payload`。字段 `audit` / `horizon` / `decisions` / `unselected_paths` / `evidence` / `runs` / `provenance` / `summary`，`summary.decisions` 与 `summary.dropped` 由单一算法派生 | `test_progress_report_contract.py` 5/5；Node↔Python 同 fixture 载荷逐字段、摘要逐字相等 |
| WorkBuddy 同源投影 | 新增 `progress_core/workbuddy_report.py`，复用 `thought_map.project` + `session_stream.project`；`conversation_adapter.build_auto_report` 与 MCP `session_report_auto` 直接挂同一载荷与 `render_summary_md` 摘要；`conversation-stream` horizon 按真实意图轮计算，不套 llm 四态 | 真实会话：决策 4 / 未选之路 11 / 视野内 6 / 掉出 0 / 28 节点；MCP 与 3D 后端投影完全相等 |
| 3D 后端与常驻窗口 | `prototype/backend/server.py` 新增只读路由 `GET /api/progress-report/{name}`；`prototype/index.html` 新增 `?report=1` 消费入口、`applyProgressReport()` 与 `ice:progress-report` postMessage 处理器（保留 `ice:live-runs` 兼容） | `test_progress_report_ui.js` 13/13：三处决策数=8、未选之路=16、视野内=6、掉出=2，逐字段一致；既有 UI 回归 14/14 + 10/10 + 19/19 |
| ICE 桥接统一 | `ice/cockpit_bridge.py` 抽出唯一 `_run_of_task` 编码器（runs@1 与统一载荷共用），新增 `progress_report()` / `progress_report_postmessage()`；`report()` 与 `task_runs()` 均附 `progress_report`，且 `report()` 的 audit/horizon 改用 `profile="ice"` 与统一载荷逐字段同源；旧单文件内核保留兼容分支 | `ICE/tests/test_pi_client.py` 新增统一载荷测试；`test_mcp.py` + `test_progress.py` + `test_pi_client.py` 80 passed / 1 failed（既有并发 `cockpit_console.py` 失败，与本次无关） |

**ICE 控制台 iframe 的落地边界（诚实记录）**：`ice/cockpit_console.py` 处于 ICE 并发未提交工作树中（相对 HEAD +258/-1 行），本阶段刻意不修改该文件，以免把并发改动混入提交。控制台目前仍走兼容 `ice:live-runs`；3D 侧已原生支持 `ice:progress-report`，且 `cockpit_bridge.progress_report()` + `progress_report_postmessage()` 已备好标准转发入口。待 ICE 工作树稳定后，控制台只需把 `pushLiveRuns()` 改为转发 `/api/progress-report` 返回的载荷即可完全切到统一协议（约 10 行，无判据重算）。

**证据边界**：P3 全绿只升级装置层 ✅（同一账本下三处计数一致、不倒数据不编造）；H1–H4 / P4 仍【真人】待验。P0–P3 全部装置层完成，P4 需真人数据。

---

## 12. P4 真人装置层执行记录（2026-12-29）

目标：把「M2 A/B（+B0/B1/C/B2）+ RQ5 H4.1 的真人采集」接到 P0–P3 真正被激活的零入参工具上，使每条主观量表可核对当时的客观账本状态；**不代做真人、不伪造结论**。操作规程见 [P4-HUMAN-APPARATUS.md](P4-HUMAN-APPARATUS.md)。

| 项 | 变更 | 验证 |
|---|---|---|
| 客观只读绑定器 | 新增 `tools/p4_apparatus.py`：`snapshot`（WorkBuddy 零入参 `build_auto_report` / ICE `cockpit_bridge.progress_report`）、`bind`（真人记录与客观摘要严格分包）、`selfcheck`；仅提取 11 个有界字段 + `fnv1a32` 确定性指纹，不存会话原文、不回填任何 s/f/r 分数 | `selfcheck` 真实会话通过（决策 4 / 未选之路 11 / 视野内 6 / 掉出 1 / 28 节点）；Python 8/8 |
| 浏览器同源镜像 | 新增 `tools/p4-report-bind.js`（Node/浏览器通用）：`asciiJson` / `fnv1a32` / `validateReport` / `extractReportDigest`，与 Python 逐字一致；拒绝非 `progress-report@1`、非 `read_only`、summary 与 horizon 不一致的载荷 | 真实快照 + 中文/嵌套样例跨语言逐字段同指纹 |
| 采集工具接线 | `tools/m-instrument.html` 与 `tools/rq5-instrument.html` 量表页增「客观载荷绑定」卡片（可选），11 个 `report_*` 字段入 JSON 与 CSV；绑定后主观量表零自动填分；「下一位被试」清空绑定；新增 `tools/chrome_helper.js` 复用原型浏览器路径解析 | UI 17/17 + 既有 M2 31/31、RQ5 17/17；MCP 8 文件全绿、DSH 22/22、3D `test_progress_report_ui.js` 13/13 |
| 可执行协议 | 新增 `docs/P4-HUMAN-APPARATUS.md`：分组入口、零入参快照命令、绑定与 join 键、`n<5` 与 C/B2/`arm_override`、RQ5 ≥7 轮 + `report_dropped>=1` 有效性门槛 | 全链路只读写盘快照与本地浏览器 localStorage，不改宿主会话、不新增完成信号 |

**证据边界**：P4 装置层全部完成 ✅ —— 证明「真实宿主账本可取、主观↔客观可逐条核对、两侧不混淆、不倒数据不编造」。**真人 M2 A/B + RQ5 H4.1 数据仍未采集；H1.1 / H1.2 / H2.1 / H2.2 / H3.1 / H4.1 全部保持【真人】待验，M3 不得宣布完成。**

---

## 13. P5 真人数据归集与 M3 回填装置层（2026-12-29）

> P5 定义：续 P4「真人装置层」之后，补齐**真人数据进来后的一键归集 / 去污 / 假设统计 / M3 回填草稿**。操作规程见 [P5-HUMAN-ANALYSIS.md](P5-HUMAN-ANALYSIS.md)。

| 项 | 变更 | 验证 |
|---|---|---|
| 一键归集 | 新增 `tools/p5_analysis.py`（契约 `p5-human-analysis@1`）：`--dir` 自动发现 M2/RQ5 导出与 P4 绑定包；CSV（BOM/RFC）与 JSON 均可；按 `(pid,ts,report_fp)` 去重、剔除代理被试与非法分组、核对 `report_fp` 与绑定包一致（绝不覆盖主观分数） | `--empty-check` 通过；9/9 单测（含目录发现与 CSV/JSON 往返） |
| 假设统计 | M2 四组对照（H2.1 B−A、H2.2 B−C、H1.1 B1−B0、H1.2 B−B2）+ H4.1/RQ5 有效集；Mann–Whitney U / Welch t / Cohen's d / rank-biserial；`n<5/组` 一律只报方向、禁显著性声明；C/B2/B0/B1 手动组标选择偏倚；RQ5 要求 `rounds_done>=7` 且已绑定时客观 `report_dropped>=1` | 测试合成数据锁死 n<5 门控、n≥5 统计正确、代理/重复/缺 override 剔除、门槛过滤 |
| M3 回填草稿 | 生成 `p5-result.json` + `p5-result.md`，逐行对照 `M3-ACCEPTANCE.md` §1；**只输出「实测草稿·须人工复核」，不自动转正任何假设**；无数据时全部「待填【真人】」 | `test_p5_analysis.py` 9/9；M2/RQ5 既有 UI 回归 31/31、17/17 与 P4 8/8、17/17 全绿 |

**证据边界**：P0–P5 全部装置层完成 ✅（判据契约、零入参取数、统一协议、真人绑定、统计回填链路均已就位）。**真人 M2 A/B + RQ5 H4.1 数据仍未采集，H1–H4 全部【真人】待验；M3 尺子已交付、数据待填，不得宣布完成。**

---

## 14. P6 全宿主端到端验收闸门与 ICE 控制台协议入口（2026-12-29）

> P6 定义：续 P5「统计回填」之后，补齐**一键只读体检「到底能不能用起来、断在哪一环、怎么修」**，并为 P3 遗留的 ICE 控制台协议边界提供不碰并发工作树的干净落地入口。操作规程见 [P6-ACCEPTANCE-GATE.md](P6-ACCEPTANCE-GATE.md)。

| 项 | 变更 | 验证 |
|---|---|---|
| 全链路验收闸门 | 新增 `tools/p6_acceptance.py`（契约 `p6-acceptance-gate@1`）：L0 契约 / L1 宿主激活 / L2 服务协议 / L3 真人数据四层只读体检，逐项给事实证据与可执行修复指令；`--strict` 供 CI 门禁、`--out-dir` 输出 JSON+MD；分层汇总保证装置层与真人层绝不混算 | 本仓 `test_p6_acceptance.py` 7/7 + `selfcheck` 10/10；实跑 `15 ok · 3 warn · 0 missing · 1 pending_human` → 装置层闸门 `partial` |
| ICE 统一协议入口 | ICE 仓新增纯文件 `ice/cockpit_report.py` + `tests/test_cockpit_report.py`：`iframe_url()`（仅本机后端、带 `?report=1`）、`validate_report()` / `postmessage()`（与 `cockpit_bridge.progress_report_postmessage` 同构）、`console_status()`、`console_patch_snippet()`；不碰并发的 `cockpit_console.py` | `pytest tests/test_cockpit_report.py` 10/10，`--selfcheck` 11/11（真实 ICE 账本可用） |
| 实跑体检结论 | 三宿主 MCP 注册齐备、ICE 配置指向 8770、8770 `/api/progress-report/auto` 产出真实 `progress-report@1`（decisions=4 / dropped=3）、3D 前端与 ICE 桥接处理器就位；3 个 `warn`：DSH 活跃 `desktop` profile 未装 0.3.0、ICE 控制台仍走兼容 `ice:live-runs`、8790 未运行 | 证据落盘 `.workbuddy/p6-out/p6-result.json` / `.md`；修复命令见 `P6-ACCEPTANCE-GATE.md` §3–§4 |

**ICE 既有失败归因（不混淆）**：`tests/test_pi_client.py::test_console_default_view_is_3d_not_a_slash_command` 失败源于并发工作树把 iframe 由默认加载改为按需加载（删了 `src="http://127.0.0.1:8770/"`），与 P0–P6 改动无关；应由 ICE 侧更新断言，勿回滚按需加载凑绿。

**证据边界**：P0–P6 全部装置层 ✅ —— 从激活到全链路体检闸门均已就位，但当前仍有 3 项需用户/ICE 侧操作（`warn`），且**真人 M2 A/B + RQ5 H4.1 数据仍未采集，H1.1 / H1.2 / H2.1 / H2.2 / H3.1 / H4.1 全部【真人】待验，M3 不得宣布完成**。

---

## 15. P7 可执行激活与独立端口联通验证（2026-12-29）

> P7 定义：把 P6 的 3 项 `warn` 按「可安全工程化 / 必须用户执行」严格分流，提供带安全门的可执行落地器与独立端口 E2E 验证。操作规程见 [P7-ACTIVATION-RUNBOOK.md](P7-ACTIVATION-RUNBOOK.md)。

| 项 | 变更 | 验证 |
|---|---|---|
| 分流与命令生成 | 新增 `tools/p7_activate.py`（`p7-host-activation@1`）：`plan` 把非 ok 项分为 `auto_safe` / `user_required` / `human_layer`（真人层独立不混算）；`dsh-install-cmd` 与 `console-launch` 只生成经查证的命令，绝不代执行或伪造 ok | `test_p7_activate.py` 9/9 + `--selfcheck` 11/11；实跑 `plan=partial`，`auto_safe=1 / user_required=2 / human_layer=1` |
| ICE 控制台增量安全门 | `ice-console-patch --check/--emit/--apply/--revert`：`git status` 脏工作树默认拒绝 `--apply`（除非显式 `--allow-dirty` 仅本地应用，绝不自动提交）；缺锚点拒绝盲改、幂等、`--revert` 只撤销带标记的最小块 | 临时干净 git 仓库 apply→revert 逐字还原；真实 ICE 并发工作树拒绝且不改字节；全文仅改 `openCockpit` 函数体 |
| 独立端口 E2E | `verify-isolated --port 8797` 在临时副本**先打 P7/P10 补丁（保留原 CRLF）再启动**，以 `--config` 指向副本配置，绝不碰真实工作树与 8790，finally 必清子进程与临时目录；`--no-patch` 可跑基线；**发现 `/api/health` 在 Pi RPC 未就绪时阻塞超时而 `/` 已 200**，故以静态页面为就绪判据并如实记录 health | 实跑 `patched=true, has_unified_protocol=true, has_report_param=true, has_legacy_compat=true, source_worktree_untouched=true, passed=true`；基线 `--no-patch` 两项 false；`--port 8790` 被硬拒绝 |

**证据边界**：P0–P7 全部装置层 ✅。DSH `desktop` 插件装载、ICE 控制台并发工作树合并、8790 启动仍需用户/ICE 侧执行；**真人 M2 A/B + RQ5 H4.1 未采，H1–H4 全部【真人】待验，M3 未完成**。

---

## 16. P8 控制台补丁沙箱端到端验证与装置层封存（2026-12-29）

> P8 定义：P7 补丁此前只过字符串单测，无法证明在真实 ICE 控制台上生效。P8 用临时隔离副本 + 独立端口 + 真实无头浏览器验证整条因果链，并一键封存 P0–P8 装置层证据。操作规程见 [P8-SANDBOX-E2E.md](P8-SANDBOX-E2E.md)。

| 项 | 变更 | 验证 |
|---|---|---|
| 沙箱 E2E 与封存 | 新增 `tools/p8_sandbox_e2e.py`（`p8-sandbox-e2e@1`）+ `tools/p8_iframe_probe.js`：`build_sandbox` 只复制 `ice/*.py` 与 `config/ice.json` 到临时目录并应用 P7 补丁；独立端口启动、`finally` 必清子进程，硬拒绝 8790；浏览器只读 spy 验证 iframe URL、`/api/progress-report/auto` 请求与 `ice:progress-report` 载荷；`seal` 一键封存 JSON+MD，严格分离装置层/真人层 | `test_p8_sandbox_e2e.py` 5/5 + `--selfcheck` 8/8；实跑 6/6 全绿，载荷 `progress-report@1 / conversation-stream / progress-core@1`，0 页面异常，旧协议保留 |
| 真实 E2E 暴露并修正 P7 锚点 | 真实 HTML 有 3 处相同的 iframe src 锚点；P7 `replace(..., 1)` 只改了 `refreshHealth` 分支并把 load 监听塞进条件分支，`openCockpit` 仍加载 `/?t=`。修正为全文替换所有重载分支、顶层一次性注册 load 监听、`openCockpit` 内精确调用，回滚逐字还原 | 修正前 `iframe_report_param=false, unified_postmessage=false`；修正后全绿；`test_p8_sandbox_e2e.py::test_real_html_multi_anchor_patch_and_exact_revert` 锁死 |
| 8770 回环 CORS 放行 | P7 从 8790/独立端口跨域 fetch 8770 被 `CORSMiddleware` 默认白名单（仅 8770/8899）拦截且被 `.catch(()=>{})` 静默吞掉；仅对回环主机开放 `allow_origin_regex=r"^https?://(localhost|127\.0\.0\.1)(:\d+)?$"`，`COCKPIT_CORS_ORIGINS` 仍可显式收紧 | 同步 LIVE 并重启 uvicorn；`curl -H "Origin: http://127.0.0.1:<任意端口>"` 返回 `access-control-allow-origin`；3D report UI 13/13 |
| 顺带修正 P6 同步判据 | `repo_live_sync` 的 LIVE 路径映射（`index.html` 在根目录、`server.py` 在 `backend/`、`thinking_map_core.py` 在 `workbuddy-mcp/`）导致假 warn | `test_p6_acceptance.py` 10/10；实跑 warn 恢复为真实 3 项 |

**证据边界**：P0–P8 全部装置层 ✅。P8 证明「P7 补丁在真实浏览器 + 真实 8770 报告下端到端可用」，不等于补丁已装进用户 ICE 工作树；DSH `desktop` 装载、ICE 控制台并发工作树合并、8790 启动仍需用户/ICE 侧执行；**真人 M2 A/B + RQ5 H4.1 未采，H1–H4 全部【真人】待验，M3 未完成**。

---

## 17. P9 消费侧可见性端到端验证（2026-12-29）

> P9 定义：P8 只证到「ICE 控制台发出 `ice:progress-report`」，P9 补齐最后一公里——在 3D iframe 内验证「用户可见的 DOM 呈现」与发出载荷逐字段一致。操作规程见 [P9-CONSUMER-VISIBILITY.md](P9-CONSUMER-VISIBILITY.md)。

| 项 | 变更 | 验证 |
|---|---|---|
| 消费侧可见性验证 | 新增 `tools/p9_visibility.py`（`p9-consumer-visibility@1`）+ `tools/p9_visibility_probe.js`；复用 `p8_sandbox_e2e.start_sandbox/stop_sandbox`，12 项检查覆盖父子 `summary` 逐字段一致、`#tmStats`、`#tmBody` 决策卡/已选/未选/视野内 DOM 计数、toast 与 0 页面异常，硬拒 8790 | `test_p9_visibility.py` 5/5 + `--selfcheck` 4/4；实跑 12/12 全绿，读数 `decisions=4 / unselected_paths=11 / kept=6 / dropped=6`，DOM 4 卡 / 4 已选 / 11 未选 / 0 视野内，toast 一致 |
| 研究注记 | 真实会话 `视野内 0` 是 tail=6 语义下的真实结果（4 个决策均落在模型视野外，仍完整留在账本与思考地图），不是缺陷；3D 消费侧无需改动 | 装置层可见证据，H4.1 仍【真人】待验 |

**证据边界**：P0–P9 全部装置层 ✅。P9 证明「统一报告从 ICE 控制台到 3D DOM 的因果链完整、计数同源、可见呈现与账本一致」，**装置可见 ≠ 用户感到进展累积**；DSH `desktop` 装载、ICE 控制台并发工作树合并、8790 启动仍需用户/ICE 侧执行；真人 M2 A/B + RQ5 H4.1 未采，H1–H4 全部【真人】待验，M3 未完成。

---

## 18. P10 统一报告持续跟随与死界面防护（2026-12-29）

> P10 定义：P7/P8/P9 都只验单帧；真实会话继续推进时，P7 补丁仅在 iframe `load` 取一次报告会导致 3D 思考地图停在首次快照（与历史 v0.9.60 同类死界面）。P10 补齐「变化必更新、无变化不重绘」的持续跟随闭环。操作规程见 [P10-REPORT-LIVENESS.md](P10-REPORT-LIVENESS.md)。

| 项 | 变更 | 验证 |
|---|---|---|
| P7 控制台增量升级 | `tools/p7_activate.py::HELPER` 加 3s 周期跟随、内容签名去重、在途请求锁与 `src` 变化触发重载清签名；并发安全门、幂等与逐字回滚不变 | `test_p7_activate.py` 9/9；P8 沙箱 E2E 6/6、P9 可见性 12/12 仍全绿 |
| 持续跟随 E2E | 新增 `tools/p10_liveness.py`（`p10-report-liveness@1`）+ `p10_liveness_probe.js`：真实会话 jsonl 按 `AskUserQuestion` 决策行切 t1/t2/t3 前缀投影，路由层按 frame 区分父页周期与子页 `?report=1` 自取，时间步在上一帧 DOM 确认后推进；9 项检查含逐帧 DOM 同源、单调、toast 与第 4 周期去重 | `test_p10_liveness.py` 7/7 + `--selfcheck` 8/8；实跑 9/9 全绿：真实 2→3→4 决策 / 3→9→11 未选之路 / 22→22→36 节点，父页 5 次 fetch 仅 3 条消息 |

**证据边界**：P0–P10 全部装置层 ✅。P10 证明「统一报告持续跟随、DOM 逐帧同源、无变化不重绘」，补丁端到端可用仍不等于已装入用户 ICE 工作树；DSH `desktop` 装载、ICE 控制台并发工作树合并、8790 启动仍需用户/ICE 侧执行；真人 M2 A/B + RQ5 H4.1 未采，H1–H4 全部【真人】待验，M3 未完成。

---

## 19. P11 宿主落地收口：自包含补丁交付与只读核验（2026-12-29）

> P11 定义：P7–P10 已证明补丁端到端可用，但落地仍被「ICE 并发工作树合并 / DSH `desktop` 装载 / 8790 启动」三项人工动作与散落在四份文档的操作摩擦阻塞。P11 不碰用户工作树，把落地收口成**自包含补丁交付包 + 实时只读核验 + 一键证据封存**。操作规程见 [P11-HOST-ACTIVATION.md](P11-HOST-ACTIVATION.md)。

| 项 | 变更 | 验证 |
|---|---|---|
| 检出并修正 CRLF 全文件 diff 隐患 | 真实 `ice/cockpit_console.py` 为 CRLF（3151/3151 行）；P7 `read_text()` 归一后直接 apply 会把全文件行尾改成 LF。P11 按原 EOL 生成 unified diff，并用 `git -c core.autocrlf=false apply` 在临时目录实测「应用逐字节等于 P7 输出 → 反向逐字还原」，真实补丁仅 **55 行 / 3 hunk** | `test_p11_activation.py` 7/7（含 LF/CRLF 双行尾、篡改检出、真实工作树只读）+ `selfcheck` 14/14 |
| 自包含补丁交付 | 新增 `tools/p11_activation.py`（`p11-host-activation@1`）：`emit-patch` 产出 forward/reverse patch + sha256 清单 + 精确 check/apply/revert/verify 命令，ICE 侧 `git apply` 一行落地、一行回滚，无需本仓在场；锚点漂移或已应用时拒绝产出误导补丁 | `verify-patch` 7/7 检查全绿；源工作树应用前后 sha256 一致 |
| 只读落地核验与封存 | `status` 汇总 P6 体检 + P10 跟随六要素 + 锚点四阶段诊断（`applicable`/`already_applied`/`anchor_drift`/`apply_unverified`）+ DSH 三 profile 装载 + 按归属排序的人工动作；`seal` 输出 `p11-result.json|md` | 实跑 `partial`（ok=15/warn=3/missing=0/pending_human=1）、控制台 `applicable`、DSH `desktop` 未装载、剩余人工动作 3；真人层未转正 |

**证据边界**：P0–P11 全部装置层 ✅。P11 证明「补丁可自包含交付、行尾无损、应用/回滚逐字验真、落地状态可只读实时核验」，**不等于三项人工动作已执行，更不等于用户感到进展累积**；DSH `desktop` 装载、ICE 控制台合并、8790 启动仍需用户/ICE 侧执行；真人 M2 A/B + RQ5 H4.1 未采，H1–H4 全部【真人】待验，M3 未完成。

---

## 20. 展示与载体收口：从「3D 驾驶舱」到「宿主内 MCP / skill」（2026-12-30，v0.9.63–v0.9.79）

> P0–P11 解决的是「协议通不通、账本在不在、补丁能不能落地」；本节记录随后 17 个版本由用户连续纠偏给出的**载体答案**：关系型思维纲领不该由 3D 承载，最终能力沉淀为零入参 MCP + skill 文本交付，网页视图退为按需空间回放。

### 20.1 纠偏链（每次否定都收窄了载体边界）

| 用户原话要点 | 结论 | 落地版本 |
|---|---|---|
| 「不要用验收作为分析标准，不验收就意味着连基本展示都不入眼」 | 第一眼可用性优先于装置验收 | v0.9.63–65 |
| 「不要满屏文字」「太抽象完全看不懂」→「往思维方法和做事方法靠」 | 主视图改「阶段 × 思维工具谱系」，3D 降噪 | v0.9.66–70 |
| 「基本没什么互动」「操作足够简单」「3D 空间应可拖动」 | 自由轨道相机 `spaceCam`；可见 `<button>` 归零 | v0.9.73–75 |
| 「3D 组织杂乱」「主干再精简」「过简看不出层次方向」→「3D 必要性更小」 | 恢复台阶/立柱/箭头/视野门槛层次，同时承认关系型内容归 2D | v0.9.76 |
| 「默认纯 2D，3D 按需回放」 | `?outline=1` 默认 2D 纲领，仅一处文字入口「空间回放 ↗」进 3D | v0.9.77 |
| 「配色风格做成自动适应调用它的智能体框架」 | 宿主主题 token 契约（`host:theme` / 预设 / 明暗降级），ICE 三套主题实时同步 | v0.9.78 |
| 「既然简化到这个地步，是不是可以做成 mcp 或 skill 的形式？」 | 把最后一块锁在 8770 的 `method-map@1` 与盲点提醒并入 MCP + skill | v0.9.79 |

### 20.2 最终形态与单一真相源

| 层 | 实现 | 依赖 |
|---|---|---|
| 确定性判据 | `progress_core/method_map.py`（`method-map@1`，纯 stdlib）；`progress-core@1` / `progress-report@1` 沿用 `workbuddy-mcp/thinking_map_core.py` | 零后端、零 LLM |
| 宿主入口 | `thinking-map` 本地 stdio MCP 7 工具：`session_report_auto` 零入参一次出四节（决策骨架与未选之路 / 阶段×工具谱系 / 你可能没留意的环节 / 意图主线 + P1 证据），`method_map` 单取方法纲领并兼容 ICE Pi runs，`session_report` 等 5 工具保留 | 只读宿主真实会话 jsonl，约 2 s |
| 技能交付 | `substantive-progress-audit`（用户级 ↔ `workbuddy-mcp/SKILL.md` md5 一致）：默认宿主对话内四节文本摘要，不强制弹 3D、不要求手工倒数据 | 不依赖 8770 |
| 按需可视化 | `http://127.0.0.1:8770/?stream=auto&outline=1...` 纯 2D 纲领；「空间回放 ↗」进 3D 主干路径；桌面 `3D驾驶舱-常驻.cmd` 独立窗口常驻 | 仅用户主动要看图形时；后端缓存按 `(mtime_ns, size)` 命中约 0.13 s |

8770 后端 `prototype/backend/method_map.py` 已改为对 `progress_core/method_map.py` 的兼容转出口，网页视图、MCP 与 ICE Pi 推流共用同一套确定性规则，不产生判据漂移。

### 20.3 证据边界（与 P0–P11 一致，不可回退）

- 方法地图的思维工具、阶段与四类客观提醒（已掉出视野 / 无确认推进 / 回到旧阶段 / 未选之路堆积）全部由真实提问文本、工具名/命令与 `AskUserQuestion` 事件确定性推导，每枚工具带证据轮次；**只报客观存在与证据，不判断用户是否真的未留意，不做价值判断**。
- MCP 48/48、后端 `test_method_map.py` 15/15、stdio 协议级 `session_report_auto` 零入参与 `method_map` 显式账本调用全绿；repo↔LIVE 与用户级↔repo skill md5 一致，提交 `e6cf018`。
- 上述全部属**装置层 ✅**：证明「信息在真实日志里、投影算对、宿主内零依赖可取」，**不证明**用户感到进展累积或思考更好；P4 可感知性与用户收益、M2 真人 A/B + RQ5 H4.1 均【真人】待验，M3 未完成。
