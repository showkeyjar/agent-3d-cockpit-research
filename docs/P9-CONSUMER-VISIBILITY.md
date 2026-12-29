# P9 消费侧可见性端到端验证（最后一公里）

> 契约 `p9-consumer-visibility@1`。P8 证明「ICE 控制台发出 `ice:progress-report`」，但还没证明「3D 侧用户真的看到了对应呈现」。P9 在 P8 同一套隔离沙箱上用真实浏览器读取 3D iframe 内的 `__cockpitProgressReport`、思考地图 DOM 与 toast，逐字段核对父页发出载荷与子页可见呈现。**只证装置层可见性，不证真人感知进展；H1–H4 恒【真人】待验。**

## 1. 常用命令

```bash
D:/tools/Python312/python.exe tools/p9_visibility.py --out-dir .workbuddy/p9-out
D:/tools/Python312/python.exe tools/p9_visibility.py --selfcheck
D:/tools/Python312/python.exe tools/test_p9_visibility.py               # 5/5
```

`p9_visibility.py` 复用 `p8_sandbox_e2e.start_sandbox()` / `stop_sandbox()`：只在临时副本上打补丁、动态独立端口（硬拒 8790）、`finally` 必清子进程；`tools/p9_visibility_probe.js` 通过只读 spy 与跨 frame 求值观测真实 DOM，不侵入产品代码。

## 2. 12 项检查（全绿才算 PASS）

| 层 | 检查项 | 判据 |
|---|---|---|
| 传输 | `frame_loaded` / `postmessage_sent` / `child_consumed` | 3D iframe 加载；父页发出 `ice:progress-report`；子页 `window.__cockpitProgressReport.schema=progress-report@1` |
| 同源 | `summary_exact_match` | 父子 `summary` 的 `decisions / unselected_paths / kept / dropped` 逐字段相等（不重算、不另造判据） |
| 可见 DOM | `visible_stats` / `visible_decision_cards` / `visible_roads` / `visible_unselected_roads` / `visible_in_view` | `#tmStats` 统计条含决策/未选之路/视野内三个计数；`#tmBody` 的 `.mp-dec`、`.mp-road.taken`、`.mp-road.not`、`.mp-dec.cur` 数量分别与报告逐项相等 |
| 反馈 | `toast_confirms` | `#toast` 显示「统一进展报告 · 决策 N · 掉出 M」 |
| 纪律 | `no_pageerror` / `isolated` | 0 页面异常；独立端口 ≠ 8790 且源 ICE 工作树 md5 未变 |

## 3. 本机实跑读数（`.workbuddy/p9-out/`）

12/12 全绿。真实会话投影读数：

```
父页摘要 = 子页摘要 = {decisions: 4, unselected_paths: 11, kept: 6, dropped: 6}
#tmStats    : 议题 12 轮  决策 4  未选之路 11  视野内 0
#tmBody     : 决策卡 4 / 已选路径 4 / 未选之路 11 / 视野内卡 0
#toast      : 统一进展报告 · 决策 4 · 掉出 6
replayRuns  : 24
```

> 研究注记：`视野内 0` 不是缺陷，而是 tail=6 语义下的真实结果——本会话这 4 个决策均落在模型视野之外，决策与未选之路仍完整留在账本与思考地图中。这正是「进展在账本里累积、在模型语义里衰减」的一处可见装置证据（H4.1 仍【真人】待验）。

本轮未发现 3D 消费侧代码缺陷，`prototype/index.html` 无需改动；P9 的价值在于把「消息发出」升级为「用户可见呈现」的可复跑锁。

## 4. 证据边界

P9 与 P0–P8 一样仅属【装置层】✅：证明统一报告从 ICE 控制台到 3D DOM 的因果链完整、计数同源、可见呈现与账本一致。**装置可见 ≠ 用户感到进展累积**；真人 M2 A/B + RQ5 H4.1 数据未采，H1.1 / H1.2 / H2.1 / H2.2 / H3.1 / H4.1 全部【真人】待验，M3 未完成。
