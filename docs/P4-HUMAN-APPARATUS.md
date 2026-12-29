# P4 真人验证装置层 · 可执行操作规程（P4-HUMAN-APPARATUS）

> 状态：**装置层 ✅ 已就位（2026-12-29）**；**真人数据 ⬜ 未采集**。
> 上游：[INTEGRATION-DIAGNOSIS-AND-SOLUTION.md](INTEGRATION-DIAGNOSIS-AND-SOLUTION.md) §5 P4、§11 P3；[M-EXPERIMENT.md](M-EXPERIMENT.md)（M2 协议）；[CROSS-TURN-PROGRESS.md](CROSS-TURN-PROGRESS.md) §4d（RQ5 协议）；[M3-ACCEPTANCE.md](M3-ACCEPTANCE.md)（验收尺）。
> **纪律**：本文件交付的是尺子与接线图，不是结论。H1.1 / H1.2 / H2.1 / H2.2 / H3.1 / H4.1 在真人数据进来并按 RESEARCH-PLAN §3.5 统计前，一律保持【真人】待验；P0–P3 与本文的通过均只属【装置层】。

---

## 1. P4 要补的那一段断链

P0–P3 已让三宿主零入参产出同一只读载荷 `progress-report@1`；但原有 `tools/m-instrument.html` 与 `tools/rq5-instrument.html` 只存主观量表，**主观记录与客观账本之间没有绑定键**。事后分析无法核对：

- M2 的 B 组与 C 镜像组是否真的执行一真一假、`decorative` 标记是否落在对应轮次；
- B 与 B2 的账本 `internal_state` 是否一致（单变量是否成立）；
- RQ5 的被试是否真跨过 `tail=6` 边界、早期锚点是否真已掉出模型视野。

P4 装置层补上这根只读绑定键：**每条真人记录可选附一份 `progress-report@1` 的有界客观摘要 + 确定性指纹**，两侧严格分包，不存会话原文、不自动填任何主观分数。

---

## 2. 装置组件（已交付）

| 组件 | 职责 | 位置 |
|---|---|---|
| 客观绑定器 | `snapshot` 从真实宿主只读产出 `progress-report@1`；`bind` 把真人记录与客观摘要分包；`selfcheck` 真实会话自检 | `tools/p4_apparatus.py` |
| 浏览器镜像 | `canonicalJson` / `fnv1a32` / `validateReport` / `extractReportDigest`，与 Python 逐字一致 | `tools/p4-report-bind.js` |
| M2 采集工具 | 量表页新增「客观载荷绑定」卡片（可选），11 个 `report_*` 字段入记录与 CSV | `tools/m-instrument.html` |
| RQ5 采集工具 | 同上，不触碰 r1–r5 与 B1/B2 行为项 | `tools/rq5-instrument.html` |
| 一致性锁 | Python 8/8 + 浏览器 UI 17/17 + 既有 31/31、17/17 | `tools/test_p4_apparatus.py`、`tools/test_p4_apparatus_ui.js` |

**客观摘要字段（11 个，加入两份工具的 JSON 与 CSV）**：
`report_contract`（恒 `progress-report@1`）、`report_profile`、`report_host`、`report_source`、`report_fp`（FNV-1a 32 位指纹，8 位十六进制，非密码学哈希）、`report_decisions`、`report_unselected`、`report_kept`、`report_dropped`、`report_verdict`、`report_runs`。

绑定只接受严格合法载荷：`schema=progress-report@1`、`provenance.contract=progress-core@1`、`read_only=true`、`summary.kept == len(horizon.kept_seqs)`；接受裸载荷或 `{progress_report}` / `{report}` 包装；不合法即报错拒绝，不猜测、不重算、不补造。

---

## 3. M2 A/B（+ B0/B1/C/B2）真人操作规程

### 3.1 前置（与 M-EXPERIMENT §11 一致）
1. `8770` uvicorn + `8083` llama-server（单槽，勿并发）；`curl -s --noproxy '*' -o /dev/null -w "%{http_code}" http://127.0.0.1:8770/` 须为 200。
2. 若使用宿主内零入参工具，确认 `session_report_auto`（WorkBuddy MCP）、`ice_progress`（ICE MCP）、DSH `session_report_auto` 已激活；**本规程不要求被试倒 JSON**，客观快照由实验员在任务结束后采集。
3. 浏览器打开 `tools/m-instrument.html`。

### 3.2 分组与入口（不改动既有操纵）

| 组 | 入口 | 随机池 | 备注 |
|---|---|---|---|
| A 对照 | `?mode=opaque` | 是 | 执行不透明 |
| B 实验 | 默认 `/` | 是 | 执行透明 |
| B0 / B1 | `?mode=transparent-nolink` / 默认 | 否（手动覆盖） | 3D 联动单归因 |
| C 镜像 | `?mode=decorative` | 否（手动覆盖） | deception：知情同意概括告知 + **量表提交后 debrief** |
| B2 指纹环关闭 | `?mode=no-fingerprint` | 否（手动覆盖） | 非 deception；`arm_override=true` |

### 3.3 每名被试流程
1. 知情同意 → 自动随机 A/B → 展示任务脚本（T1/T2/T3）→ 出声思维执行。
2. 任务结束，**实验员只读抓取一份客观快照**（不写入宿主会话）：
   ```bash
   D:/tools/Python312/python.exe tools/p4_apparatus.py snapshot --host workbuddy --out p4-m2-<pid>.json
   # 若该批被试在 ICE 账本下跑：
   D:/tools/Python312/python.exe tools/p4_apparatus.py snapshot --host ice --out p4-m2-<pid>.json
   ```
   DSH 侧可由插件 `session_report_auto` 输出取 `progress_report` 字段，或把 JSON 存为同名文件。
3. 被试填 s1–s7（B/B2 加 f1–f3 与 `fp_noticed`）、行为结果、定性备注。
4. 在「客观载荷绑定」卡片粘贴上一步的 JSON → 点「绑定客观摘要」（可选；未绑定则 `objective=null`，记录仍有效）→ 提交。
5. **校验与归集**（纯只读，不会回填量表）：
   ```bash
   D:/tools/Python312/python.exe tools/p4_apparatus.py bind --record <m-record-Pxxx.json> \
     --report p4-m2-<pid>.json --protocol m2 --out p4-m2-bundle-<pid>.json
   ```
   批量统计用工具导出的 `m-records-all.csv`，其中 `report_fp` 可作主观↔客观 join 键。

---

## 4. RQ5 / H4.1 真人操作规程（跨 tail=6 边界）

1. 按 [CROSS-TURN-PROGRESS.md](CROSS-TURN-PROGRESS.md) §4d 埋锚点 → 回收范式执行 **≥7 轮**（R1「青鸾计划」锚点 → R2–R6 追加约束 → R8–R9 回收）。
2. 结束后同样只读抓取客观快照并绑定到 `tools/rq5-instrument.html`：
   ```bash
   D:/tools/Python312/python.exe tools/p4_apparatus.py snapshot --host workbuddy --out p4-rq5-<pid>.json
   D:/tools/Python312/python.exe tools/p4_apparatus.py bind --record <rq5-record-RQxxx.json> \
     --report p4-rq5-<pid>.json --protocol rq5 --out p4-rq5-bundle-<pid>.json
   ```
3. 绑定器核对 `report_dropped > 0` 与 `rounds_done >= 7` 是否真实同时成立；`rounds_done < 7` 只打 `rounds_below_7_invalid_for_h41` 旗标，**不拦截、不伪造**。

---

## 5. 分析纪律（不可放松）

- `report_*` 只做**客观协变量 / 有效性核对**，绝不参与 s1–s7 / f1–f3 / r1–r5 的计算或填补；`make_bundle()` 对两侧键做严格分离。
- `n<5/组`：不做显著性声明，只报方向并明确「样本不足」。
- C 组单列（deception + `arm_override=true`）；B2 单列（手动覆盖，标注选择偏倚）；均不与随机 A/B 混池做主效应检验。
- RQ5 仅统计 `rounds_done>=7` 且客观 `report_dropped>=1` 的样本；不满足者单独列出，不混入 H4.1 判定。
- 代理走查数据（`human=false`）不得与真人数据混用；M3 清单在真人列填满前保持「待验」。

---

## 6. 装置层验证记录（2026-12-29）

```bash
D:/tools/Python312/python.exe tools/p4_apparatus.py selfcheck
D:/tools/Python312/python.exe tools/test_p4_apparatus.py
NODE_PATH="C:/Users/smith/WorkBuddy/2026-11-03-19-18-08/agent-3d-cockpit/node_modules" node tools/test_p4_apparatus_ui.js
NODE_PATH="..." node tools/test_m_instrument_m2.js
NODE_PATH="..." node tools/test_rq5_instrument.js
```

结果：selfcheck 真实会话只读快照通过（决策 4 / 未选之路 11 / 视野内 6 / 掉出 1 / 28 节点，随会话推进而变）；Python 8/8、UI 17/17、M2 31/31、RQ5 17/17；MCP 8 文件全绿、DSH 22/22、3D `test_progress_report_ui.js` 13/13。

**证据边界**：以上全部为【装置层】✅ —— 证明「客观账本可取、摘要可绑定、两侧不混淆、不自动填分」。**真人 M2 A/B + RQ5 H4.1 数据仍未采集，H1–H4 保持【真人】待验，M3 未完成。**

归集一批真人数据后的统计与 M3 回填草稿见 [P5-HUMAN-ANALYSIS.md](P5-HUMAN-ANALYSIS.md)（`tools/p5_analysis.py --dir <归集目录>`）。
