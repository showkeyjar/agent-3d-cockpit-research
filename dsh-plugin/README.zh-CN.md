# @xidong-ai/dsh-thinking-map

把 `agent-3d-cockpit` 研究原型里**真正可携带**的能力做成 DSH 工具插件，而不是继续维护一个没人会装的独立 3D 应用。

原型中的万行 Three.js 场景、uvicorn 8770、WebSocket 流式、看门狗与 35B 单槽依赖**不带过来**。带过来的是纯函数能力：研究结论"什么算真进展"，以及让用户看见思考结构的导出。

## 五个工具（一个零入参入口 + 一个显式账本入口 + 三个原子）

**零入参优先**：`session_report_auto` 直接只读当前 DSH 会话日志（`session.v*.jsonl.zstd`，用 DSH 自带 Node 24 的原生 `node:zlib.zstdDecompressSync` 解压），一次输出意图主线、tail=6 视野、真实工具 P1 硬证据与诚实边界，无需导出或粘贴任何 JSON。需要显式账本时用 `session_report`；三个原子工具保留供单用。

| 工具 | 作用 | 输入 |
|---|---|---|
| **`session_report_auto`** | **【推荐·零入参】**当前 DSH 会话 → 意图主线 + tail=6 视野 + P1 工具硬证据 + 诚实边界 | 全部可选：`session_id` / `cwd` / `tail_intents` |
| **`session_report`** | 显式账本 → P1/P2/P3 审计 + tail=6 视野 + Mermaid 脑图 + 大纲 + 轮次轨迹 | `runs_json`（必填，整包或裸数组）、可选 `question` / `candidates_json` / `groups_json` / `source` |
| `thinking_map_build` | 语义分叉树 + 轮次账本 → Mermaid 脑图 + 可编辑 Markdown 大纲 + 轮次轨迹（含视野边界） | `candidates_json`（必填）、可选 `question` / `groups_json` / `turns_json` / `events_json` / `source` |
| `digest_horizon` | 按 tail=6 计算哪些真实轮仍在模型摘要视野内、哪些轮从哪一轮起掉出、哪些不进摘要 | `turns_json`（必填） |
| `progress_audit` | 按 P1/P2/P3 审计执行轮，标出假进度（无 ack 且无真实 token 却声称完成）、演示模拟、综合终版、无输入数据分析 | `trace_json`（必填） |

输入中的结构化数据统一用 **JSON 数组字符串**传入，避免依赖宿主 schema DSL 的嵌套语法；格式见各工具 `description`。`session_report` 的 `runs_json` 即原型时间线「导出 runs .json」的内容。DSH 侧没有落盘工具（那是 WorkBuddy 侧的缺口），故 `session_report` 只展示不写盘。

## 安装（本地开发）

在能调用 `dsh` CLI 的终端，从仓库根目录执行：

```bash
dsh plugin --profile web add ./dsh-plugin
dsh --profile web --dump-config        # 确认 thinking-map 这一行真的加载了
```

然后重启 profile 使插件生效。卸载：

```bash
dsh plugin --profile web remove @xidong-ai/dsh-thinking-map
```

> 实际活跃 profile 是 `~/.dsh/profiles/desktop`（不是 `web`）；`dsh` 不在 PATH，官方 CLI入口为
> `DSH_HOME=C:/Users/smith/.dsh "D:/tools/Programs/DSH NEXT/DSH NEXT.exe" --expose-internals "D:/tools/Programs/DSH NEXT/resources/app.asar/lib/plugin-cli.js" desktop add ./dsh-plugin`，装完重启 profile 生效。
> 登记是 effect-based 的：插件 fiber 卸载时五个工具自动撤销，不写用户状态、不改 profile 之外的任何文件。

## 验证

```bash
cd dsh-plugin
node --test test/*.test.js
```

测试完全脱离 DSH 宿主运行（用恒等函数代替 `defineTool`），覆盖视野边界、思考地图净化、审计判据、`session_report` 聚合、DSH 会话自动投影与 `exec.signal` 取消契约（22/22，Node 22 与 DSH 自带 Node 24 均通过）。

另外，`workbuddy-mcp/test_report_consistency.py` 会比对 DSH 侧 `full-report.js` 与 WorkBuddy 侧 `full_report.py` 对同一账本的输出——structured 逐字段、正文逐字相等（5/5），防止两个宿主的编排层漂移。

## 纪律与边界

- 五个工具都是**只读投影**：不写文件、不写账本、不改会话状态、不新增完成信号。
- `session_report_auto` 的事实直接来自 DSH 会话日志（用户提问 / tool/call / tool/result / assistant/message），过滤 `<system-reminder>` 与后台通知，source 原样标 user/tool/assistant，不冒充 llm；其余工具的输入由调用方提供（真实候选、真实轮次），不编造执行证据。
- "账本里有 / 文件里有" ≠ "用户感到进展"。P4 可感知性与用户收益在输出中被明确标为**【真人】待验**。
- 本项目历史上的四轮呈现层迭代无效、以及"测试通过 ≠ 效果成立"，是本插件设计的直接依据。

## 来源

逻辑移植自 `prototype/index.html` v0.9.56 的 `buildMindmapText()` / `digestKeptSeqs()` / `digestDropSeq()` 与 P1–P4 判据，改为零 DOM、零网络、可独立测试的纯函数。

研究背书见仓库根目录 `docs/RESEARCH-STATEMENT.zh.md` 的「定位补记（2026-11-24）」与 `docs/CROSS-TURN-PROGRESS.md` §7 Q-b。
