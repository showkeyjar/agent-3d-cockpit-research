# P11 宿主落地收口：自包含补丁交付 + 只读落地核验（最后一公里的落地摩擦）

> 契约 `p11-host-activation@1`。P7/P8/P9/P10 已证明「补丁可用 → 消息发出 → 3D DOM 可见 → 持续跟随」，
> 但仍把三件事留给用户/ICE 侧：并发工作树合并、DSH `desktop` 装载、8790 启动，且操作说明散落在四份文档。
> P11 把它们收口为**一条可验真的补丁交付 + 一份实时只读落地核验**。**仍只属【装置层】，不代做真人、不转正假设。**

## 1. 本阶段发现的真实工程坑（已锁进测试）

真实 ICE `ice/cockpit_console.py` 为 **CRLF（3151/3151 行）**。P7 的 `apply_patch()` 用
`Path.read_text()`（universal-newline 归一到 LF）+ `write_text(..., newline="")`，
真应用时会把**整份 3151 行文件的行尾从 CRLF 改成 LF**，产生与「最小增量」完全不符的全文件 diff，
在并发工作树上几乎无法审阅与合并。

此外 Windows 上 Git 默认 `core.autocrlf=true`，`git apply` 会把 LF 补丁写成 CRLF，
使 LF 源文件的反向补丁无法逐字还原。

P11 的处理：

- 按源文件原始 EOL 生成 `difflib.unified_diff`，补丁行尾与源文件一致，真实 ICE 产出仅 **55 行 / 3 个 hunk** 的最小补丁；
- 在临时目录真实执行 `git -c core.autocrlf=false -c core.eol=lf apply`，验证「应用后逐字节等于 P7 期望输出 → 反向补丁逐字节还原」；
- 生成正向 + 反向补丁与 sha256 清单，ICE 侧一行 `git apply` 即可落地、一行即可回滚，**不需要本仓在场**。

## 2. 常用命令

```bash
D:/tools/Python312/python.exe tools/test_p11_activation.py               # 7/7
D:/tools/Python312/python.exe tools/p11_activation.py --selfcheck        # 14/14
D:/tools/Python312/python.exe tools/p11_activation.py status             # 只读落地核验
D:/tools/Python312/python.exe tools/p11_activation.py emit-patch --out-dir .workbuddy/p11-out
D:/tools/Python312/python.exe tools/p11_activation.py verify-patch --package .workbuddy/p11-out
D:/tools/Python312/python.exe tools/p11_activation.py seal --out-dir .workbuddy/p11-out
```

`status` / `diagnose_console` / `seal` 全程只读用户工作树、账本与会话；`emit-patch` 只写 `--out-dir`。

## 3. 落地核验四阶段（只读诊断）

| `stage` | 含义 | 后续动作 |
|---|---|---|
| `applicable` | 锚点完整，保留 EOL 的最小补丁已通过 `git apply` 与逐字回滚验真 | 用 `emit-patch` 产出交付包，ICE 侧 `git apply` |
| `already_applied` | 统一协议增量已在，并核对 P10 六要素齐备 | 重启 8790 后跑 `p6_acceptance.py --strict` |
| `anchor_drift` | 并发工作树改掉了 `pushLiveRuns`/`openCockpit`/iframe src 锚点 | 拒绝盲改，需 ICE 侧人工合并 P7 `HELPER` |
| `apply_unverified` | 补丁无法逐字节应用或回滚 | 拒绝产出交付包，如实报原因 |

`status` 同时核对：P6 四层体检、P10 跟随要素（`sig_dedup` / `src_change_reset` / `inflight_lock` / `load_hook` / `periodic_poll` / `unified_postmessage`）、DSH 三处 profile（`desktop` / `web` / `harness_web`）插件装载，并按「ICE 侧 / 用户 / 用户+ICE 侧」输出有序命令清单。

## 4. 本机实跑读数（`.workbuddy/p11-out/`）

- `status`：P6 装置层闸门 `partial`（ok=15, warn=3, missing=0, pending_human=1）；控制台 `stage=applicable`（CRLF, git=dirty, url_old=2, url_new=0）；DSH `desktop` 装载=False；剩余 3 项人工动作（ICE 补丁 / DSH 安装 / 8790 启动）。
- `emit-patch`：`source_sha256=7de2d230…` / `patched_sha256=5764b3bd…`，`eol_preserved=CRLF`，补丁 **55 行 / 3 hunk**，含 P10 全部要素，`verified_in_temp=true`。
- `verify-patch`：7/7 检查全绿（正/反 sha256、源一致、正向应用、patched sha256、反向应用、逐字还原）。
- `seal`：`device_layer_complete=false`（3 项人工动作未做），真人层 `data_present=false`，H1.1/H1.2/H2.1/H2.2/H3.1/H4.1 全【真人】待验，M3 未完成。

## 5. 给 ICE / 用户的最短落地步骤（不代执行）

```bash
# ① ICE 侧：一条命令应用自包含补丁（在真实 ICE 工作树上执行，不自动提交）
cd D:/code/ai/ICE
git -c core.autocrlf=false apply --check D:/code/ai/agent-3d-cockpit-research/.workbuddy/p11-out/ice-cockpit-console.p11.patch
git -c core.autocrlf=false apply D:/code/ai/agent-3d-cockpit-research/.workbuddy/p11-out/ice-cockpit-console.p11.patch

# ② 用户：DSH 活跃 desktop profile 安装 0.3.0 并重启 DSH
DSH_HOME=C:/Users/smith/.dsh "D:/tools/Programs/DSH NEXT/DSH NEXT.exe" --expose-internals "D:/tools/Programs/DSH NEXT/resources/app.asar/lib/plugin-cli.js" desktop add "D:/code/ai/agent-3d-cockpit-research/dsh-plugin"

# ③ 用户/ICE 侧：按需启动 8790 控制台
powershell -NoProfile -ExecutionPolicy Bypass -File "D:/code/ai/ICE/scripts/ice-pi.ps1"

# ④ 复核
D:/tools/Python312/python.exe tools/p11_activation.py status
D:/tools/Python312/python.exe tools/p6_acceptance.py --strict
```

若需要撤销 ①：`git -c core.autocrlf=false apply <同目录>/ice-cockpit-console.p11.reverse.patch`（逐字还原，不触碰并发工作树的其他改动）。

## 6. 证据边界

P0–P11 全部【装置层】✅：P11 证明「补丁可自包含交付、行尾无损、应用与回滚逐字验真、落地状态可只读实时核验」。
**装置落地 ≠ 用户感到进展累积**；三项人工落地动作未代执行；真人 M2 A/B + RQ5 H4.1 未采，H1–H4 恒【真人】待验，M3 未完成。
