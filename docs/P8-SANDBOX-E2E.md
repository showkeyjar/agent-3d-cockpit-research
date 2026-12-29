# P8 控制台补丁沙箱端到端验证与装置层封存

> 契约 `p8-sandbox-e2e@1`。P7 的补丁只过了字符串单测；真实 ICE 控制台存在多处相同的 iframe src 锚点，且工作树并发未提交不能直接改。P8 把 P7 补丁应用到**临时隔离副本**，在独立端口上用真实无头浏览器验证「打开 3D → iframe 带 `report=1` → 拉取 8770 `progress-report@1` → 向 iframe 转发 `ice:progress-report`」整条因果链；并一键封存 P0–P8 装置层证据。**绝不触碰用户工作树或用户 8790 实例，绝不转正假设。**

## 1. 常用命令

```bash
D:/tools/Python312/python.exe tools/p8_sandbox_e2e.py e2e --out-dir .workbuddy/p8-out
D:/tools/Python312/python.exe tools/p8_sandbox_e2e.py e2e --no-patch      # 未打补丁基线对照
D:/tools/Python312/python.exe tools/p8_sandbox_e2e.py seal --out-dir .workbuddy/p8-out
D:/tools/Python312/python.exe tools/p8_sandbox_e2e.py --selfcheck
D:/tools/Python312/python.exe tools/test_p8_sandbox_e2e.py               # 5/5
```

`e2e` 返回的 6 项检查全绿才算 PASS：`iframe_report_param` / `report_fetch` / `unified_postmessage` / `legacy_compat` / `no_pageerror` / `isolated`。`seal` 产出 `p8-seal.json` + `p8-seal.md`，把 `装置层` 与 `真人层` 严格分包。

## 2. 真实 E2E 抓到的两处断链（勿回退）

### 2.1 P7 补丁锚点错配
真实 `ice/cockpit_console.py` 中 `$("cockpit").src = BACKEND + "/?t=" + Date.now();` 出现于 `refreshHealth`（后端恢复重连）、`startBackend`、`openCockpit` 三处。P7 的 `str.replace(..., 1)` 只改了第一处，并把 `load` 监听塞进了 `refreshHealth` 条件分支；`openCockpit` 实际加载的 iframe 仍无 `report=1`。

**P8 修正**（保持 P7 契约、CLI、幂等与回滚不变）：
- 全文替换所有 iframe 重载分支为 `URL_NEW`，避免任何恢复路径把 `report=1` 冲掉；
- `CALL_HOOK` 仍只落在 `openCockpit` 函数体内；
- `$("cockpit").addEventListener("load", pushProgressReport);` 在顶层一次性注册，不嵌在条件分支里；
- `revert_ice_console_patch` 按标记块精确撤销，逐字还原真实 HTML；`test_p8_sandbox_e2e.py` 锁死多锚点行为。

基线失败读数：`iframe_report_param=false, unified_postmessage=false`；修正后全绿。

### 2.2 8770 CORS 白名单不含 ICE 控制台端口
P7 补丁用 `fetch("http://127.0.0.1:8770/api/progress-report/auto")` 从父页跨域取报告，但 `prototype/backend/server.py` 的 `CORSMiddleware` 默认只放行 `8770` 与 `8899`，`8790`（ICE 控制台）及 P8 的独立随机端口均被浏览器 CORS 拦截（请求发得出、响应拿不到，`.catch(()=>{})` 静默吞掉）。

**P8 修正**：仅对回环主机放宽 `allow_origin_regex=r"^https?://(localhost|127\.0\.0\.1)(:\d+)?$"`，`COCKPIT_CORS_ORIGINS` 仍可显式收紧，不向非回环主机开放。已同步 LIVE 并重启 uvicorn（看门狗拉起），`curl -H "Origin: http://127.0.0.1:<任意端口>"` 回 `access-control-allow-origin`。

> 仅凭 P6 静态体检和 P7 字符串单测都发现不了这两处；必须真实浏览器端到端跑一次。

## 3. 隔离与清理纪律
- `build_sandbox` 只把 `ice/*.py` 与 `config/ice.json` 复制到临时目录，在副本上调用 `p7.ice_console_patch()`，不调用 `apply_patch()`，因此不触碰真实 ICE 工作树（源控制台 md5 前后一致）。
- 端口由 `free_port()` 动态分配，硬拒绝 `8790`；`finally` 必 `terminate()` 子进程并关闭 `stderr`，`TemporaryDirectory` 自动清理。
- `tools/p8_iframe_probe.js` 通过父页 `HTMLIFrameElement.prototype.contentWindow` 上的只读 spy 记录 `postMessage` 载荷，并 hook `fetch` 记录响应 `schema`，不侵入产品代码。

## 4. 本机实跑读数

- 沙箱 E2E（独立端口 53958）：6/6 全绿；实际转发载荷 `schema=progress-report@1, profile=conversation-stream, provenance.host=workbuddy, contract=progress-core@1`；旧协议 `ice:live-runs` 保留兼容，0 页面异常。
- `seal`：P0–P2 激活、P3 统一协议、P4/P5 真人装置、P8 E2E 均 true；P6/P7 闸门 `partial`（3 项 `warn` 见下）；真人数据 `false`，H1.1/H1.2/H2.1/H2.2/H3.1/H4.1 全部【真人】待验，M3 未完成。
- 顺带修正 P6 `repo_live_sync` 的 LIVE 路径映射（`index.html` 在根目录、`server.py` 在 `backend/`、`thinking_map_core.py` 在 `workbuddy-mcp/`），避免假 warn。

## 5. 仍需用户/ICE 侧执行与证据边界

与 P7 相同，3 项 `warn` 不由脚本代做：DSH `desktop` profile 装载 0.3.0 并重启；ICE 控制台并发工作树合并 `--emit` 增量（或 `--apply --allow-dirty` 仅本地生效）；按需启动 8790。

**证据边界**：P8 证明的是「P7 补丁在真实浏览器与真实 8770 报告下端到端可用」这一装置层事实，**不等于** P7 补丁已装进用户的 ICE 工作树，更不等于用户感到进展累积。真人 M2 A/B + RQ5 H4.1 数据未采，H1–H4 全部【真人】待验，M3 未完成。
