/**
 * full-report.js — 一次调用出整份「会话全景报告」的纯编排层
 *
 * 与 WorkBuddy 侧 workbuddy-mcp/full_report.py 同源：
 *   喂一份账本 → 一次输出 P1/P2/P3 审计 + tail=6 视野 + Mermaid 脑图 + 大纲 + 轮次轨迹。
 *
 * 为什么存在（用户 2026-11-30 反馈）：
 *   三个原子工具各自从同一份账本分叉，调用方要记多个名字/多种参数。拆开只是把复杂度
 *   转嫁给用户。本编排层只调用 core.js 已验证的纯函数，不重算、不改判据。
 *
 * 纪律（不可回退）：
 *   - 只读派生：输入全部来自调用方账本，不编造候选 / 轮次 / 凭据；
 *   - DSH 侧无落盘缺口（那是 WorkBuddy 侧的 ledger_persist），故无 persist 参数；
 *   - 报告固定标注 P4 / 用户收益【真人】待验，不新增完成信号。
 */
import { buildMindmap, digestHorizon, auditProgress, parseJson } from './core.js';

/** 接受 exportRuns('json') 整包（含 runs）或裸 runs 数组，取出原始 runs（不改数据）。 */
export function runsFrom(payload){
  if (Array.isArray(payload)) return payload;
  if (payload && typeof payload === 'object' && Array.isArray(payload.runs)) return payload.runs;
  throw new Error('账本必须是 exportRuns(\'json\') 整包对象或 runs 数组');
}

/** 与 progress_audit 工具同格式（单一真相源：core 的 findings）。 */
export function formatAudit(a){
  return [
    '进展真实性审计：' + a.verdict,
    '- 轮数 ' + a.summary.turns + '，真实轮 ' + a.summary.real_turns
      + '，fail ' + a.summary.fail + ' / warn ' + a.summary.warn + ' / info ' + a.summary.info,
    ...a.findings.map(f => `- [${f.severity}] ${f.code}：${f.evidence}`),
    ...a.notes.map(n => '- 注：' + n),
  ].join('\n');
}

/** 与 digest_horizon 工具同格式（单一真相源：core 返回值）。 */
export function formatHorizon(h){
  return [
    '- 视野内 seq：' + h.kept_seqs.join(', '),
    '- 已掉出：' + (h.dropped.length
      ? h.dropped.map(d => `第${d.seq}轮（第${d.from_seq ?? '?'}轮起）`).join('、')
      : '无'),
    '- 不进摘要 seq：' + h.non_real_seqs.join(', '),
  ].join('\n');
}

/** 把 buildMindmap 的独立文档降为报告内的一节，避免两级标题打架。 */
function mindmapSection(md){
  const lines = md.split('\n');
  if (lines[0]?.startsWith('# ')) lines.shift();
  return lines.map(l => l.startsWith('## ') ? '###' + l.slice(2) : l).join('\n').trim();
}

/**
 * 从一份账本一次性派生全景报告。candidates 缺省不脑造，只标「没有候选树」。
 * 返回 { ok, markdown, structured }；structured 供测试逐字段比对原子工具。
 */
export function buildFullReport(payload, opts = {}){
  const runs = runsFrom(payload);
  const turns = runs.map(r => ({
    seq: r.seq,
    status: r.status,
    source: r.exec?.source,
    has_output: !!r.output,
    decorative: !!r.exec?.decorative,
    synthesized: !!r.exec?.synthesized,
  }));
  const trace = runs.map(r => {
    const ex = r.exec ?? {};
    const chain = Array.isArray(ex.chain) ? ex.chain : [];
    return {
      seq: r.seq, status: r.status, source: ex.source,
      has_output: !!r.output,
      ack: chain.some(c => String(c).startsWith('output')),
      token_count: ex.tokens,
      decorative: !!ex.decorative, synthesized: !!ex.synthesized,
      completion: ex.completion,
    };
  });

  const horizon = digestHorizon(turns);
  const audit = auditProgress(trace);
  const candidates = opts.candidates_json ? parseJson(opts.candidates_json, 'candidates_json') : [];
  const groups = opts.groups_json ? parseJson(opts.groups_json, 'groups_json') : [];
  const question = opts.question
    || runs.find(r => r.context)?.context
    || '本次任务';

  const mm = buildMindmap({
    question, candidates, groups, turns, events: [], source: opts.source || '',
  });

  const today = new Date().toISOString().slice(0, 10);
  const head = [
    '# 会话全景报告 · ' + today,
    '',
    '- 账本轮数：' + runs.length
      + ' · 真实轮 ' + audit.summary.real_turns
      + ' · 审计结论 ' + audit.verdict,
    '- 视野：tail=6 内 ' + horizon.kept_seqs.length
      + ' 轮 · 已掉出 ' + horizon.dropped.length + ' 轮',
    '- 一次调用整合：进展审计 / 视野边界 / 思考地图 / 大纲 / 轮次轨迹。'
      + '全部是调用方提供账本的**只读投影**，不写会话、不新增完成信号。',
    '',
    '## 一、进展真实性审计（P1 / P2 / P3）',
    '',
    formatAudit(audit),
    '',
    '## 二、模型视野边界（tail=6）',
    '',
    formatHorizon(horizon),
    '',
    '## 三、思考地图（脑图 + 大纲 + 轨迹）',
    '',
    mm.ok ? mindmapSection(mm.markdown) : '（无有效输入，未生成地图）',
    '',
    '---',
    '',
    '## 诚实边界（不可回退）',
    '',
    '- 本报告只证明「信息在账本里、投影算对了」，**不证明**用户感到进展或思考更好。',
    '- 候选树未由调用方提供时，脑图不编造候选；候选「已走」标记需要账本 label 与之对应，缺对应关系则不标。',
    '- P4 可感知性与用户收益无法从账本判定，属【真人】待验；测试通过 / 有账本记录 ≠ 假设成立。',
  ];

  return {
    ok: true,
    markdown: head.join('\n'),
    structured: {
      runs: runs.length,
      audit,
      horizon,
      mindmap_counts: mm.counts,
    },
  };
}
