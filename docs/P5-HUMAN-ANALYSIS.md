# P5 真人数据归集、假设统计与 M3 回填装置层（P5-HUMAN-ANALYSIS）

> 状态：**统计装置层 ✅ 已就位（2026-12-29）**；**真人数据 ⬜ 未采集**。
> 上游：[INTEGRATION-DIAGNOSIS-AND-SOLUTION.md](INTEGRATION-DIAGNOSIS-AND-SOLUTION.md) §12 P4、§13 P5；[P4-HUMAN-APPARATUS.md](P4-HUMAN-APPARATUS.md)（采集与客观绑定）；[M3-ACCEPTANCE.md](M3-ACCEPTANCE.md)（验收尺本体）。
> **纪律**：本文件与 `tools/p5_analysis.py` 不含任何真人数据，不自动把 H1–H4 假设转正；M3 仍为「尺子已交付，数据待填」。

---

## 1. P5 补的最后一公里

P4 解决了「主观量表 ↔ `progress-report@1` 客观摘要」逐条绑定；P5 解决**一批真人被试采集完之后**的三件事：

1. **归集与去污**：读 `m-instrument.html` / `rq5-instrument.html` 导出的 CSV（BOM/RFC 转义）或 JSON，按 `(pid, ts, report_fp)` 去重、剔除代理走查（`human=false` / `arm=proxy-agent`）、核对 C/B2 手动覆盖标记、用 P4 绑定包核对 `report_fp` 一致性（**绝不覆盖主观分数**）。
2. **假设统计**：对 M2 四组对照 + RQ5 有效样本出 Mann–Whitney U、Welch t、Cohen's d / rank-biserial，带样本门槛与偏倚标注。
3. **M3 回填草稿**：自动产出逐行证据草稿与 Markdown 报告；**只有真人数据够了也只写「实测草稿·须人工复核」**，人工复核后才允许回填 `M3-ACCEPTANCE.md` 与 `PROBLEM.md` 假设状态。

---

## 2. 一键运行（无需手工倒多条路径）

把一批被试导出的 `m-record-*.json` / `m-records-all.csv`、`rq5-record-*.json` / `rq5-records.csv`、`p4-*-bundle-*.json` 放在同一目录（非递归），然后：

```bash
D:/tools/Python312/python.exe tools/p5_analysis.py --dir <归集目录> \
    --out p5-result.json --md p5-result.md
```

也可显式指定路径：`--m2 <csv|json>`、`--rq5 <csv|json>`、`--bundle <json>` 均可重复。
无数据时先跑安全自检：

```bash
D:/tools/Python312/python.exe tools/p5_analysis.py --empty-check
# empty-check OK：无真人数据时全部 M3 行保持待填【真人】
```

统计依赖：`scipy`（本机 `D:/tools/Python312/python.exe` 已具备；缺依赖时显式报错，不退回近似估算）。

---

## 3. 对照与判据映射

| 假设 | 对照 | 主指标 / 机制指标 | 纪律 |
|---|---|---|---|
| **H2.1** | B − A（随机池） | s5 主；s1–s4 机制；s6/s7 + P0 行为正交 | 唯一随机对照，主效应证据 |
| **H2.2** | B − C（镜像组） | s5、s1–s4 | C 为 deception + `arm_override=true`，量表须在 debrief 前采集，单列分析 |
| **H1.1** | B1 − B0 | s5、s4、s3 | 手动覆盖组，标注选择偏倚 |
| **H1.2** | B − B2 | f1–f3、`fp_noticed`；s1–s5 应无系统差异 | B2 非 deception 但 `arm_override=true`；f 题不与主量表混算 |
| **H4.1 / RQ5** | 跨轮单组描述 | r1–r5、`rq_anchor_recalled`、`rq_thread_used` | 仅 `rounds_done>=7` 且（已绑定时）客观 `report_dropped>=1` 进有效集 |

- **样本门槛**：`n<5/组` 只报方向与描述，不做显著性声明；即使 p<0.05 也标 `direction_only_insufficient_sample`。
- **客观侧定位**：`report_*` 与 `_objective_dropped` 仅用于有效性核对与 join，绝不参与 s/f/r 计算；`report_fp` 与绑定包不一致时显式标旗。
- **代理隔离**：`M-EXPERIMENT.md` §12 的 `proxy-agent` 走查数据在 `ingest` 阶段自动剔除，不与真人混算。

---

## 4. 输出结构

`p5-result.json`（契约 `p5-human-analysis@1`）含：
`ingest`（raw / duplicates / proxy_excluded / invalid_arm_excluded / human_valid）、`flags`、`analysis`（4 个 M2 对照 + RQ5 有效集，逐指标均值/中位数/Δ/U_p/Welch_p/d/样本门槛/显著性声明）、`m3_draft`（9 行回填草稿）、`boundary`。

`p5-result.md` 为同内容的可读版，直接对照 `M3-ACCEPTANCE.md` §1 逐行复核。

---

## 5. 装置验证与证据边界

```bash
D:/tools/Python312/python.exe tools/test_p5_analysis.py   # 9/9（全为测试合成数据）
```

锁死：空数据全部待填、n<5 不显著、n≥5 统计正确、代理/重复/C-B2 缺 override 剔除、RQ5 轮数与掉出门槛、指纹不一致标旗且不覆盖主观分数、`--dir` 批量发现、CSV/JSON 往返。

**证据边界**：P5 统计装置层 ✅ —— 证明「真人数据进来后可一键归集、去污、统计并生成 M3 草稿」。**真人 M2 A/B + RQ5 H4.1 数据仍未采集；H1–H4 全部【真人】待验，M3 未完成。**
