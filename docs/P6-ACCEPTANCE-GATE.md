# P6 全宿主端到端验收闸门

> 契约 `p6-acceptance-gate@1`。回答一个问题：**这套东西在本地智能体工具与 ICE 体系里到底能不能用起来，断在哪一环，怎么修。**
> 全程只读；不写宿主配置、不写账本、不生成完成信号。

## 1. 一条命令体检

```bash
D:/tools/Python312/python.exe tools/p6_acceptance.py --data-dir <真人导出归集目录> --out-dir <报告目录>
D:/tools/Python312/python.exe tools/p6_acceptance.py --strict        # 装置层 missing 时返回 1（CI 闸门）
D:/tools/Python312/python.exe tools/p6_acceptance.py --selfcheck     # 离线逻辑自检
```

输出 `p6-result.json` + `p6-result.md`。可选 `--live-dir <LIVE副本>` 核对 repo↔LIVE 核心文件 md5；可选 `--home` / `--ice-root` 指向自定义宿主路径。

## 2. 四层分层判定（不可混算）

| 层 | 检查内容 | 门禁意义 |
|---|---|---|
| `L0_CONTRACT` | `progress-report@1` schema、`progress-core@1` 内核、Node 同源镜像、P4/P5/P6 工具齐备；可选 repo↔LIVE md5 | 判据与载荷口径一致 |
| `L1_HOST` | WorkBuddy / Claude Code / Codex 的 `thinking-map`+`ice` 注册、ICE cockpit 指向 8770、DSH 活跃 profile 装载 `dsh-plugin 0.3.0` | 宿主里真的能调到工具 |
| `L2_SERVICE` | 8770 `/api/health`、`/api/progress-report/auto` 产出 `progress-report@1`、3D 前端消费、ICE 桥接与控制台协议、8790 探活 | 协议端到端接通 |
| `L3_HUMAN` | 归集目录里的 M2 / RQ5 导出与 P4 绑定包计数 | **仅记录数据是否到位，绝不判定假设** |

状态集：`ok` / `warn` / `missing` / `pending_human` / `unknown`。`apparatus_gate` 只由 L0–L2 决定：`blocked`（有 missing）→ `partial`（有 warn）→ `ready`。`L3_HUMAN` 无数据时恒为 `pending_human`，**不算装置层失败**。

## 3. 本轮真实体检结果（2026-12-29）

`15 ok · 3 warn · 0 missing · 1 pending_human` → **装置层闸门 `partial`**，逐项证据见 `.workbuddy/p6-out/p6-result.md`。

| 状态 | 项 | 事实 | 修复 |
|---|---|---|---|
| `warn` | `dsh_plugin` | DSH 活跃 `desktop` profile 的 `package.json` 未含 `@xidong-ai/dsh-thinking-map`（0.3.0 仅装在 `web`） | `DSH_HOME=C:/Users/smith/.dsh "D:/tools/Programs/DSH NEXT/DSH NEXT.exe" --expose-internals "D:/tools/Programs/DSH NEXT/resources/app.asar/lib/plugin-cli.js" desktop add ./dsh-plugin`，随后重启 DSH |
| `warn` | `ice_console_protocol` | `ice/cockpit_console.py` 仍走兼容 `ice:live-runs`，未转发 `ice:progress-report` | 见 §4，最小增量接入 |
| `warn` | `ice_console_service` | 8790 未运行 | 按需启动 ICE 控制台即可；**8790 未运行不等于 8770 宕机** |
| `pending_human` | `human_data` | 未采集真人 M2 / RQ5 导出 | 按 [P4-HUMAN-APPARATUS.md](P4-HUMAN-APPARATUS.md) 采集 → [P5-HUMAN-ANALYSIS.md](P5-HUMAN-ANALYSIS.md) 统计 |

已确认接通的项：三宿主 MCP 注册齐备、ICE 配置指向 8770、8770 `/api/progress-report/auto` 返回真实 `progress-report@1`（decisions=4 / dropped=3）、3D 前端与 ICE 桥接处理器就位。WorkBuddy / Codex 的新注册仍需刷新连接器或重开会话才在会话内可见。

## 4. ICE 控制台统一协议最小增量（不碰并发工作树）

ICE 仓新增纯文件 `ice/cockpit_report.py`，提供：

```python
from ice import cockpit_report as cr
cr.iframe_url("http://127.0.0.1:8770")          # http://127.0.0.1:8770/?tail=6&tools=2&report=1
cr.postmessage(cockpit_bridge.progress_report(config))  # {"type":"ice:progress-report","report":...}
cr.console_status()                              # 只读判定控制台是否已切协议
cr.console_patch_snippet()                       # 输出可粘贴的最小 JS 增量
```

控制台稳定后，把 `console_patch_snippet()` 贴入 `ice/cockpit_console.py`、在 `openCockpit()` 里把 iframe URL 改为 `BACKEND + "/?report=1&tail=6&tools=2&t=" + Date.now()`，并在 iframe load 后调用 `pushProgressReport()`。**只转发 8770 已产出的 `progress-report@1`，不另造判据编码器**；旧 `ice:live-runs` 保留兼容。工作树并发未提交期间刻意不改该文件，以免混入他人改动。

> ICE 既有失败测试 `test_pi_client.py::test_console_default_view_is_3d_not_a_slash_command` 归因于并发工作树把 iframe 改为「按需加载」（删了默认 `src="http://127.0.0.1:8770/"`），与 P0–P6 改动无关；须由 ICE 侧同步更新该断言，勿回滚按需加载设计来凑绿。

## 5. 证据边界（不可放松）

- 装置层闸门 `ready` 只证明「契约齐、宿主激活、协议接通、服务可达」，**不证明用户感到进展累积**。
- `H1.1 / H1.2 / H2.1 / H2.2 / H3.1 / H4.1` 恒为【真人】待验；`M3` 恒为「未完成（待真人数据与人工复核）」。
- 即使 `L3_HUMAN` 报 `ok`（仅发现导出文件），也只说明可进入 P5 统计，假设转正仍须人工复核并回填 `M3-ACCEPTANCE.md`。
