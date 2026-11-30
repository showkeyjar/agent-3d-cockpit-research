# thinking-map · WorkBuddy MCP Server

把 DSH 插件 `@xidong-ai/dsh-thinking-map` 的三个纯函数工具封装成 **WorkBuddy 可直接调用的 MCP 工具**。

## 为什么存在

旧 `agent-3d-cockpit` MCP 依赖 uvicorn 8770 + 看门狗 + 35B 单槽，已在 `~/.workbuddy/mcp.json` 中禁用——重型独立驾驶舱在 WorkBuddy 里同样没人用。这里只搬三块**只读投影**能力，零后端、零 Three.js、零 DOM：

| 工具 | 作用 |
| --- | --- |
| `thinking_map_build` | 语义分叉树 + 会话事件 + 轮次账本 → Mermaid 脑图 + 可编辑 Markdown 大纲 + 轮次轨迹（含 tail=6 视野边界） |
| `digest_horizon` | 哪些真实轮仍在模型摘要视野内、哪些从哪一轮起掉出、哪些不进摘要 |
| `progress_audit` | 按 P1/P2/P3 审计假进度、演示模拟、综合终版、无输入数据分析、来源四态 |

## 与 DSH 插件的关系

- 工具名、参数形态、输出语义**完全一致**；`thinking_map_core.py` 是 `../dsh-plugin/lib/core.js` 的逐行移植。
- `test_consistency.py` 用同一份 fixture 双向比对两侧输出（脑图 / 视野 / 审计逐字段相等），防止两份实现漂移。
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
D:/tools/Python312/python.exe test_consistency.py   # 5/5：Node↔Python 逐字段一致 + 工具注册
D:/tools/Python312/python.exe test_stdio_smoke.py   # 1/1：真实 stdio 握手 + tools/call
```

## 诚实边界（不可回退）

- 三个工具都是**只读投影**：输入全部由调用方显式给出，不读会话、不写账本、不新增完成信号。
- 调用方不得编造候选、轮次或凭据；缺证据时工具会报错或标不可判定。
- P4「可感知性」与用户收益无法从账本判定，一律标 **【真人】待验**。测试通过 ≠ 用户思考因此更好；六个研究假设在真人数据进来前不得转正。
