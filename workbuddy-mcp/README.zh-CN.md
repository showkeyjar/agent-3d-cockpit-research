# thinking-map · WorkBuddy MCP Server

把 DSH 插件 `@xidong-ai/dsh-thinking-map` 的纯函数能力封装成 **WorkBuddy 可直接调用的 MCP 工具**。

## 为什么存在

旧 `agent-3d-cockpit` MCP 依赖 uvicorn 8770 + 看门狗 + 35B 单槽，已在 `~/.workbuddy/mcp.json` 中禁用——重型独立驾驶舱在 WorkBuddy 里同样没人用。这里只搬**只读投影**能力，零后端、零 Three.js、零 DOM。

**只需记一个入口**：`session_report` 喂一份账本，一次输出整份报告（审计 + 视野边界 + 脑图 + 大纲 + 轨迹）。四个原子工具保留，仅供只想单用某一项的场合——它们本就是从同一份账本分叉出去的，拆开调用只是把参数和倒数据的复杂度转嫁给用户。

| 工具 | 作用 |
| --- | --- |
| **`session_report`** | **【推荐·单一入口】**一份账本 → P1/P2/P3 审计 + tail=6 视野 + Mermaid 脑图 + 大纲 + 轮次轨迹；`persist=true` 可顺带落盘 |
| `thinking_map_build` | 语义分叉树 + 会话事件 + 轮次账本 → Mermaid 脑图 + 大纲 + 轨迹（单用） |
| `digest_horizon` | 哪些真实轮仍在模型摘要视野内、哪些从哪一轮起掉出（单用） |
| `progress_audit` | 按 P1/P2/P3 审计假进度、演示模拟、综合终版等（单用） |
| `ledger_persist` | 把浏览器「导出 runs .json」落盘（唯一写盘工具）；只想存档不展示时用 |

## 与 DSH 插件的关系

- 原子工具名、参数形态、输出语义**完全一致**；`thinking_map_core.py` 是 `../dsh-plugin/lib/core.js` 的逐行移植。
- `test_consistency.py` 用同一份 fixture 双向比对两侧输出（脑图 / 视野 / 审计逐字段相等），防止两份实现漂移。
- `session_report` 是 WorkBuddy 侧新增的编排层（`full_report.py`）：只调用上述已验证的 core 函数拼装报告，**不重算、不改判据**；`test_full_report.py` 逐字段验证它与四个原子工具同源同值。
- DSH 那侧需要装进 DSH profile 并重启；WorkBuddy 这侧只需在 `~/.workbuddy/mcp.json` 注册一次。

## 安装（WorkBuddy）

已在 `~/.workbuddy/mcp.json` 中注册：

```json
"thinking-map": {
  "type": "stdio",
  "command": "D:/tools/Python312/python.exe",
  "args": ["D:/code/ai/agent-3d-cockpit-research/workbuddy-mcp/thinking_map_mcp_server.py"],
  "description": "思考地图与进展真实性审计（只读投影，零后端依赖）",
  "disabled": false
}
```

写完配置**不会自动激活**：到 WorkBuddy 连接器管理页右上角的自定义连接器入口，对新 server 点「信任」后才生效。无需重启任何 8770 服务。

卸载：把该条目从 `mcp.json` 删掉即可（或在连接器页禁用）。

## 验证

```bash
cd D:/code/ai/agent-3d-cockpit-research/workbuddy-mcp
D:/tools/Python312/python.exe test_full_report.py    # 9/9：聚合报告与四小工具同源 + 章节齐全 + 诚实边界
D:/tools/Python312/python.exe test_consistency.py     # 5/5：Node↔Python 逐字段一致 + 工具注册
D:/tools/Python312/python.exe test_stdio_smoke.py     # 1/1：真实 stdio 握手 + 5 工具注册 + session_report 真调
D:/tools/Python312/python.exe test_ledger_persist.py  # 6/6：投影正确性 + 覆盖保护 + 原始账本不被篡改
```

### 用法：一次出全报告（推荐）

1. 在驾驶舱页面连续提问若干轮，点时间线的「导出 runs .json」；
2. 调 `session_report`，`runs_json` 传导出的 JSON 字符串（整包或裸数组都行），
   `question` 可省略（自动取账本第一条 context），`candidates_json` 有真实推演候选才传；
3. 一次拿到：审计结论 + 视野边界 + Mermaid 脑图 + 大纲 + 轮次轨迹。
   想顺带存档就加 `persist: true`、`filename` 给会话名（默认不写盘）。

### 只想落盘、不展示

调 `ledger_persist`（`runs_json` 传导出内容，`filename` 给会话名），写入 `workbuddy-mcp/ledger/<会话名>.json`。缺省拒绝覆盖同名文件；确需覆盖传 `allow_overwrite: true`。落盘文件附 `projections`，仍可直接喂原子工具。

## 诚实边界（不可回退）

- `session_report` 与三个原子工具是**只读投影**：输入全部由调用方显式给出，不读会话、不写账本、不新增完成信号（除非显式 `persist: true`）。
- `ledger_persist`（及 `session_report` 的 `persist` 选项）会写文件，但只写**调用方提供的原始账本**：不伪造轮次、不补造凭据、不自动合并；投影为纯只读派生。
- 落盘只解决「数据还在」；不保证「用户感到进展」，也不把跨会话拼接的账本说成同会话语义遗忘。
- 调用方不得编造候选、轮次或凭据；缺证据时工具会报错或标不可判定。
- P4「可感知性」与用户收益无法从账本判定，一律标 **【真人】待验**。测试通过 ≠ 用户思考因此更好；六个研究假设在真人数据进来前不得转正。
