# P10 统一报告持续跟随与死界面防护（最后一公里的 durative 闭环）

> 契约 `p10-report-liveness@1`。P7/P8/P9 证明了「补丁可用 → 消息发出 → 3D DOM 可见」，但都只看**单帧**。P10 补齐真实会话持续推进时「变化必更新、无变化不重绘」的因果闭环，并把 P7 控制台增量升级为持续跟随版。**仍只属【装置层】，不代做真人、不转正假设。**

## 1. 缺口是怎么被发现的

P7 补丁只在 iframe `load` 时调用 `pushProgressReport()` 一次；真实 ICE 控制台有 `setInterval` 周期推送 `ice:live-runs` / 指标，但统一报告不跟随。会话继续增长、用户做了新决策时，3D 思考地图会停在首次快照——与历史 v0.9.60「滑动窗口签名恒定 → 误判无变化 → 死界面」同类。

P10 用**同一份真实 WorkBuddy 会话 jsonl 的递增前缀切片**（按 `AskUserQuestion` 决策行定位，绝不编造）投影出 t1 < t2 < t3 的 `progress-report@1`，在 P8 隔离沙箱上做真实浏览器多帧 E2E，检出并修掉了三处真实断链：

1. **无周期跟随**：P7 补丁只在 load 取一次 → 加 `setInterval(pushProgressReport, 3000)`。
2. **在途请求竞态**：iframe `load` 监听与 `openCockpit()` 内主动调用几乎同时触发两次 fetch，造成同帧重复转发与跳帧 → 加 `_p10InFlight` 锁。
3. **签名去重 × iframe 重载**：无脑清签名会使同帧重复弹 toast，永远不清则 iframe 恢复重载后新页面收不到报告 → 以 `src` 变化（`?t=` 时间戳更新）作为重载信号，清签名并必重发一次；同帧不重复转发。

## 2. 常用命令

```bash
D:/tools/Python312/python.exe tools/test_p10_liveness.py               # 7/7
D:/tools/Python312/python.exe tools/p10_liveness.py --selfcheck        # 8/8
D:/tools/Python312/python.exe tools/p10_liveness.py --out-dir .workbuddy/p10-out
```

`p10_liveness.py` 复用 `p8_sandbox_e2e.start_sandbox/stop_sandbox`：只在临时副本上打补丁、动态独立端口（硬拒 8790）、`finally` 必清子进程；不写用户 ICE 工作树、账本或会话。`p10_liveness_probe.js` 通过 Playwright 路由层按发起 frame 区分父页周期请求与 3D 子页 `?report=1` 初始化请求，时间步仅在「上一帧 DOM 已确认」后推进，排除并发与时钟抖动。

## 3. 9 项检查（全绿才算 PASS）

| 层 | 检查项 | 判据 |
|---|---|---|
| 传输 | `frame_loaded` / `iframe_report_param` | 3D iframe 加载且带 `report=1` |
| 跟随 | `three_snapshots_delivered` / `summary_monotonic` | 恰好转发 t1/t2/t3 三条 `ice:progress-report`，逐帧与真实前缀报告 summary 相等且单调不降 |
| 可见 | `dom_follows_each_snapshot` / `toast_on_updates` | 每帧 `#tmStats`、决策卡、已选/未选路径、视野内决策与当步报告逐项一致；t2/t3 有「统一进展报告 · 决策 N · 掉出 D」提示（首帧由 `?report=1` silent 自取，不弹 toast） |
| 去重 | `dedup_no_change` / `distinct_real_steps` | 父页 ≥4 次受控 fetch 但仅 3 条消息（第 4 周期同报告被内容签名去重）；3 帧真实前缀互不相同 |
| 纪律 | `no_pageerror` | 0 页面异常；独立端口 ≠ 8790 且源工作树 md5 未变 |

## 4. 本机实跑读数（`.workbuddy/p10-out/`）

9/9 全绿。真实会话 2815 行，按 `AskUserQuestion` 决策行切为 855 / 1111 / 2815 行前缀：

| 帧 | 日志行数 | 决策 | 未选之路 | 视野内 | 掉出 | 3D 节点 | 3D DOM（卡/已选/未选/视野内） |
|---|---:|---:|---:|---:|---:|---:|---|
| t1 | 855 | 2 | 3 | 5 | 0 | 22 | 2 / 1 / 3 / 2 |
| t2 | 1111 | 3 | 9 | 5 | 0 | 22 | 3 / 3 / 9 / 3 |
| t3 | 2815 | 4 | 11 | 6 | 7 | 36 | 4 / 4 / 11 / 0 |

父页 6 次受控 fetch，仅发出 3 条 `ice:progress-report`（后续同报告被内容签名去重）；t2/t3 toast 分别为「统一进展报告 · 决策 3 · 掉出 0」与「决策 4 · 掉出 7」。已选路径数按 `options[].chosen === true` 推导——t1 第二个决策为自由输入、无 chosen 选项，故 1 条已选路径而非 2 条，与 P9 口径一致。

## 5. 证据边界

P10 与 P0–P9 一样仅属【装置层】✅：证明「真实会话推进时统一报告持续跟随、DOM 逐帧同源、无变化不重绘」。**装置持续更新 ≠ 用户感到进展累积**；DSH `desktop` 插件装载、ICE 控制台并发工作树合并、8790 启动仍需用户/ICE 侧执行；真人 M2 A/B + RQ5 H4.1 数据未采，H1–H4 恒【真人】待验，M3 未完成。
