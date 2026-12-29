# P7 可执行激活与独立端口联通验证

> 契约 `p7-host-activation@1`。P6 只做只读体检报出 3 项 `warn`；P7 把「哪些可以安全工程化、哪些必须用户执行」严格分流，并提供带安全门的可执行落地器与独立端口联通验证。**绝不代做宿主安装/重启，绝不伪造 ok。**

## 1. 分流计划与常用命令

```bash
D:/tools/Python312/python.exe tools/p7_activate.py plan                   # 只读分流：auto_safe / user_required / human_layer
D:/tools/Python312/python.exe tools/p7_activate.py ice-console-patch --check   # 控制台协议状态 + git 并发状态
D:/tools/Python312/python.exe tools/p7_activate.py ice-console-patch --emit    # 输出最小增量供手动合并
D:/tools/Python312/python.exe tools/p7_activate.py dsh-install-cmd        # 生成 DSH 官方安装命令
D:/tools/Python312/python.exe tools/p7_activate.py console-launch         # 生成 8790 入口 + 独立端口验证命令
D:/tools/Python312/python.exe tools/p7_activate.py verify-isolated        # 独立端口 8797 联通验证（绝不碰 8790）
D:/tools/Python312/python.exe tools/p7_activate.py --selfcheck            # 离线逻辑自检
```

本轮实跑 `plan=partial`：`auto_safe=1`（`ice_console_protocol`）、`user_required=2`（`dsh_plugin`、`ice_console_service`）、`human_layer=1`（`pending_human`）。`H1–H4` 全部保持【真人】待验，M3 未完成。

## 2. ICE 控制台统一协议最小增量（带并发安全门）

`ice-console-patch --apply` 对 `ICE/ice/cockpit_console.py` 施加约 12 行 JS 增量：iframe URL 加 `?report=1&tail=6&tools=2`，iframe load 后调用 `pushProgressReport()` 从 `8770/api/progress-report/auto` 取已产出的 `progress-report@1` 并转发 `ice:progress-report`；旧 `ice:live-runs` 保留兼容，**不另造判据编码器**。

安全门（不可回退）：
- `--apply` 前检查目标文件 `git status --porcelain`：存在并发未提交改动或无法判定时**直接拒绝**，提示手动合并 `--emit` 输出；只有显式 `--allow-dirty` 才允许仅本地应用，**绝不自动 `git add` / `commit`**。
- 缺锚点拒绝盲改；重复应用幂等；`--revert` 只撤销带 `// P6 · 统一协议闭合` 标记的最小块，不碰并发工作树其它内容。

> 当前 ICE 工作树中 `cockpit_console.py` 有并发未提交改动（+258/-1 行，iframe 按需加载），因此默认安全门会拒绝自动应用。用户确认后可自行合并 `--emit` 片段，或以 `--apply --allow-dirty` 仅本地生效，待 ICE 工作树稳定后再一并提交。

## 3. 独立端口端到端联通验证（遵守 ICE E2E 纪律）

ICE 文档明确要求「E2E 不得连接用户可能正在使用的 8790 实例；一律独立端口 + 临时目录」。默认 `verify-isolated --port 8797` **先把 `ice/*.py` 与 `config/ice.json` 复制到临时目录，在副本上应用 P7/P10 补丁（保留原 CRLF 行尾）**，再以 `--config <副本>/config/ice.json` 启动 `python -m ice.cockpit_console --no-open --no-start-cockpit --port 8797`，只读检查 `/` 页面中的 `id="cockpit"`、`ice:progress-report`、`report=1`、`ice:live-runs`；`finally` 中必清理子进程与临时目录，拒绝 `--port 8790`。加 `--no-patch` 可跑未打补丁的基线对照。

**实测发现（勿踩坑）**：`/api/health` 在 Pi RPC 未就绪时会持续阻塞超时，但 `/` 页面已经 200 正常服务。因此就绪判据取静态页面而非 health，health 超时如实记 `health_note`，不阻断协议验证。默认（先补补丁）读数：

```json
{"ready": true, "patched": true, "patch_reason": "p7-apply-on-sandbox",
 "has_unified_protocol": true, "has_report_param": true,
 "has_legacy_compat": true, "source_worktree_untouched": true,
 "passed": true, "health": null,
 "health_note": "pi RPC 未就绪时 health 超时属预期，不阻断静态协议验证"}
```

`--no-patch` 基线对照为 `has_unified_protocol=false / has_report_param=false`。补丁后 `passed=true` 不是假设转正，只是协议接通的装置证据；真实并发工作树仍未合并（见 `p11_activation.py status`）。Windows 上子进程退出后 cwd 句柄可能短暂占用，故 `TemporaryDirectory(..., ignore_cleanup_errors=True)` 避免清理异常掩盖验证结果。

> **P8 补充（2026-12-29）**：真实控制台 HTML 存在 3 处相同的 iframe src 锚点，P7 初版 `replace(...,1)` 与条件分支内的 load 监听在真实页面上不生效，且 8770 CORS 白名单不含 8790；两处已由 P8 沙箱 E2E 抓到并修正（见 [P8-SANDBOX-E2E.md](P8-SANDBOX-E2E.md)），建议直接以 P8 修正后的 `p7_activate.py` 生成 `--emit` 增量。

> **P10 补充（2026-12-29）**：P7 初版只在 iframe `load` 取一次报告，会话继续推进时 3D 思考地图会停在首次快照。现增量已升级为「3s 周期跟随 + 内容签名去重 + 在途请求锁 + iframe `src` 变化才清签名」，由 P10 真实会话多帧 E2E 9/9 锁死（见 [P10-REPORT-LIVENESS.md](P10-REPORT-LIVENESS.md)）。请使用最新 `p7_activate.py` 生成 `--emit` 增量；同帧不重复弹 toast，新帧必更新。

## 4. 仍需用户执行的三项（脚本只给命令）

1. **DSH 活跃 `desktop` profile 装载插件 0.3.0**：执行 `dsh-install-cmd` 输出的 `DSH_HOME=... "DSH NEXT.exe" --expose-internals ".../app.asar/lib/plugin-cli.js" desktop add ./dsh-plugin`，完成后重启 DSH profile；再跑 `p6_acceptance.py --strict` 复查。
2. **ICE 控制台 8790 启动**：执行 `console-launch` 输出的 `scripts/ice-pi.ps1`；若只想验证协议，用 `verify-isolated` 不碰 8790。
3. **宿主连接器刷新 / 真人数据采集**：WorkBuddy、Codex 重开会话后新注册工具可见；真人 M2 A/B + RQ5 H4.1 按 [P4-HUMAN-APPARATUS.md](P4-HUMAN-APPARATUS.md) 采集、[P5-HUMAN-ANALYSIS.md](P5-HUMAN-ANALYSIS.md) 统计。

## 5. 证据边界

P7 只升级装置层：补丁安全门、幂等回滚、命令生成与独立端口验证均已实测。**DSH 插件未装入活跃 profile、8790 未运行、ICE 控制台并发工作树未合并、真人 M2/RQ5 未采**；H1.1 / H1.2 / H2.1 / H2.2 / H3.1 / H4.1 全部【真人】待验，M3 未完成。
