/**
 * core.js — 从 agent-3d-cockpit v0.9.56 移植的纯逻辑（零 DOM / 零 Three.js / 零网络）
 *
 * 移植的三块能力：
 *   ① digestKeptSeqs / digestDropSeq → digestHorizon()：tail=6 语义视野边界
 *   ② buildMindmapText()           → buildMindmap()：语义树 + 账本 → Mermaid + Markdown 大纲
 *   ③ P1–P4 与假进度判据           → auditProgress()：进展真实性审计
 *
 * 纪律（不可回退）：
 *   - 全部是【只读投影】：输入由调用方给出，不读会话状态、不写账本、不伪造完成信号。
 *   - "账本里有 / 文件里有" ≠ "用户感到进展"；P4 与用户收益一律标 [真人] 待验。
 *   - 本文件不依赖 DSH 宿主，可在 node --test 下独立验证。
 */

/** 版本化契约：与 workbuddy-mcp/thinking_map_core.py 同名常量保持一致。 */
export const CONTRACT = 'progress-core@1';
export const CORE_VERSION = '1.0.0';

export const TAIL = 6;

/** 真实轮判据：与 prototype/index.html 的 digestRealRuns() 同源 */
export function isRealTurn(t){
  return !!(t && t.status === 'done' && t.source === 'llm'
    && !t.decorative && !t.synthesized
    && (t.has_output === true || (typeof t.has_output !== 'boolean' && !!t.output)));
}

const toArray = v => Array.isArray(v) ? v : [];

/** 截止到（含）第 index 条轮次时，语义摘要视野内的真实轮 seq */
export function keptSeqsThrough(turns, index){
  const real = toArray(turns).slice(0, index + 1).filter(isRealTurn);
  return real.slice(-TAIL).map(t => t.seq);
}

/**
 * 语义视野边界：当前视野内 seq、已掉出及从哪一轮起掉出、不进摘要的轮次。
 * 对应浏览器版 digestKeptSeqs() + digestDropSeq()，但完全由传入 turns 派生。
 */
export function digestHorizon(turnsInput){
  const turns = toArray(turnsInput);
  const real = turns.filter(isRealTurn);
  const keptNow = real.slice(-TAIL).map(t => t.seq);
  const kept = new Set(keptNow);
  const dropped = [];
  for (const t of real){
    if (kept.has(t.seq)) continue;
    let from_seq = null;
    for (let i = 0; i < turns.length; i++){
      if (turns[i].seq <= t.seq) continue;
      const k = keptSeqsThrough(turns, i);
      if (!k.includes(t.seq)){ from_seq = turns[i].seq; break; }
    }
    dropped.push({ seq: t.seq, from_seq });
  }
  return {
    kept_seqs: keptNow,
    dropped,
    non_real_seqs: turns.filter(t => !isRealTurn(t)).map(t => t.seq ?? null),
    tail: TAIL,
  };
}

/* ── 文本净化：Mermaid 脑图块对标点敏感，必须净化后再输出 ───────────── */
export function mmSafe(s, max = 26){
  return String(s ?? '').replace(/[\r\n]+/g, ' ')
    .replace(/[\[\]{}()<>"'`|:;,*#_\\]/g, '')
    .replace(/\s+/g, ' ').trim().slice(0, max) || '未命名';
}
export function mdOne(s){
  return String(s ?? '').replace(/[\r\n]+/g, ' ').replace(/\s+/g, ' ').trim();
}

/**
 * 思考地图：语义分叉树（候选 + clusters）+ 会话事件 + 轮次账本
 *   → Mermaid 脑图 + 可编辑 Markdown 大纲 + 轮次轨迹（含视野投影）。
 * 对应浏览器版 buildMindmapText()，输入改为显式传参。
 */
export function buildMindmap(input = {}){
  const candidates = toArray(input.candidates);
  const turns = toArray(input.turns);
  const events = toArray(input.events);
  const question = mdOne(input.question || (turns[0] && turns[0].question) || (events[0] && events[0].text) || '本次任务');
  const source = mdOne(input.source || '—');
  if (!candidates.length && !turns.length && !events.length){
    return { ok:false, error:'没有候选树、轮次或会话事件，拒绝生成空地图', markdown:'', mermaid:'', counts:{} };
  }
  const horizon = digestHorizon(turns);
  const kept = new Set(horizon.kept_seqs);
  const real = new Set(turns.filter(isRealTurn).map(t => t.seq));
  const walked = label => {
    const name = String(label || '').trim();
    return !!name && turns.some(t => String(t.branch_label || t.label || '').includes(name));
  };
  // 与 v0.9.38 3D 分叉同源：后端 clusters 优先，未覆盖候选各自成簇
  const groups = [], seen = new Set();
  for (const g of toArray(input.groups)){
    const members = toArray(g).filter(i => Number.isInteger(i) && i >= 0 && i < candidates.length && !seen.has(i));
    if (members.length){ members.forEach(i => seen.add(i)); groups.push(members); }
  }
  for (let i = 0; i < candidates.length; i++) if (!seen.has(i)) groups.push([i]);

  const mermaid = [
    'mindmap',
    '  root((' + mmSafe(question, 30) + '))',
    ...groups.flatMap((g, gi) => [
      '    ' + mmSafe('簇 ' + (gi + 1), 18),
      ...g.map(i => '      ' + mmSafe(String(candidates[i]?.label || '方向 ' + (i + 1))
        + (walked(candidates[i]?.label) ? ' 已走' : ''), 34)),
    ]),
  ].join('\n');

  const lines = [
    '# 思考地图 · ' + new Date().toISOString().slice(0, 10),
    '',
    '- 候选 / 簇：' + candidates.length + ' / ' + groups.length,
    '- 轮次：' + turns.length + '（语义视野内 ' + horizon.kept_seqs.length + ' 轮，tail=' + TAIL + '）',
    '- 说明：本文件是调用方提供数据的**只读投影**；候选来源 ' + source
      + '。不新增完成信号，"用户思考是否更好"属【真人】待验。',
    '',
    '## 脑图（Mermaid）', '', '```mermaid', mermaid, '```',
    '', '## 大纲（可编辑）', '',
    '- 本次任务：' + question,
  ];
  events.forEach(e => {
    if (e.kind === 'question') lines.push('  - 提问：' + mdOne(e.text));
    else if (e.kind === 'supplement') lines.push('  - 补充：' + mdOne(e.text));
  });
  if (!candidates.length) lines.push('  - （没有候选树）');
  groups.forEach((g, gi) => {
    lines.push('  - 簇 ' + (gi + 1));
    g.forEach(i => {
      const c = candidates[i] || {};
      lines.push('    - ' + mdOne(c.label || ('方向 ' + (i + 1)))
        + (walked(c.label) ? '（已走）' : '') + ' · 来源 ' + source);
      if (c.rationale) lines.push('      - 理由：' + mdOne(c.rationale));
      if (Array.isArray(c.steps) && c.steps.length)
        lines.push('      - 做法：' + c.steps.map(mdOne).join(' / '));
    });
  });
  lines.push('', '## 轮次轨迹（账本投影）', '');
  if (!turns.length) lines.push('- （没有执行轮）');
  turns.forEach(t => {
    const vis = !real.has(t.seq) ? '不进入摘要'
      : (kept.has(t.seq) ? '视野内'
        : '已掉出（第' + (horizon.dropped.find(d => d.seq === t.seq)?.from_seq || '?') + '轮起）');
    lines.push('- 第 ' + t.seq + ' 轮 · ' + mdOne(t.status || '—')
      + ' · ' + mdOne(t.completion || '—') + ' · 来源 ' + mdOne(t.source || '—') + ' · ' + vis);
    if (t.conclusion) lines.push('  - 结论：' + mdOne(t.conclusion));
  });
  lines.push('', '---', '',
    '视野边界按 tail=6 真实轮只读投影；"模型忘了什么"在此可追溯，但不代表用户已感知。');
  return {
    ok: true,
    markdown: lines.join('\n'),
    mermaid,
    counts: { candidates:candidates.length, groups:groups.length, turns:turns.length,
               kept:horizon.kept_seqs.length, dropped:horizon.dropped.length },
  };
}

/**
 * 进展真实性审计：对一轮/多轮 trace 按 P1–P4 的可判定部分给结论。
 * 只依据调用方给出的结构化事实；没有证据就标"不可判定"，绝不脑补。
 */
export function auditProgress(traceInput){
  const trace = toArray(traceInput);
  const findings = [];
  const add = (code, severity, evidence) => findings.push({ code, severity, evidence });
  for (const t of trace){
    const seq = t.seq ?? '?';
    if (t.seq == null) add('P3_NO_TRACE_ID', 'warn', '某轮没有 seq，无法定位是哪一步带来的改变');
    if (t.status === 'done'){
      if (!t.has_output) add('P2_MISSING_OUTPUT', 'fail', `第${seq}轮 status=done 但没有产出，用户无法核对`);
      if (t.source === 'llm' && t.has_output && (t.token_count == null || t.token_count === 0) && !t.ack)
        add('FAKE_PROGRESS', 'fail', `第${seq}轮声称完成，但既无 execute_ack 也无真实 token 流`);
      if (t.decorative)
        add('DEMO_RUN', 'info', `第${seq}轮是演示模拟（decorative），不可作为真实执行证据`);
      if (t.synthesized)
        add('SYNTHESIZED_NOT_FIRSTHAND', 'info', `第${seq}轮是综合终版（已改写），不是首次执行证据`);
      if (t.question_kind === 'analysis' && !t.has_input_data)
        add('P2_NO_INPUT_DATA', 'fail', `第${seq}轮是数据分析但无输入数据，P2 不成立（可能生成无依据数字）`);
      if (t.source !== 'llm' && t.source !== 'local' && t.source !== 'fast' && t.source !== 'offline')
        add('UNKNOWN_SOURCE', 'warn', `第${seq}轮来源 ${t.source} 不在四态内，凭据不可核对`);
    }
    if (t.status === 'interrupted' && t.claimed_completed)
      add('INTERRUPTED_CLAIMED_DONE', 'fail', `第${seq}轮已中断却声称完成`);
    if (t.status === 'clarify' && t.has_output)
      add('CLARIFY_WITH_OUTPUT', 'warn', `第${seq}轮在索要输入却有产出，需核对是否伪造完成`);
  }
  const fails = findings.filter(f => f.severity === 'fail').length;
  const warns = findings.filter(f => f.severity === 'warn').length;
  return {
    ok: true,
    verdict: fails ? 'fail' : (warns ? 'partial' : 'pass'),
    findings,
    summary: {
      turns: trace.length,
      real_turns: trace.filter(isRealTurn).length,
      fail: fails, warn: warns,
      info: findings.filter(f => f.severity === 'info').length,
    },
    notes: [
      '本审计只判 P1/P2/P3 的可判定部分；P4 可感知性无法从 trace 判定，属【真人】待验。',
      '测试通过 / 账本有记录 ≠ 用户感到进展，不得据本结果宣布假设成立。',
    ],
  };
}

/** 工具内部统一解析 JSON 字符串输入，失败返回可判定的错误对象 */
export function parseJson(text, label){
  if (Array.isArray(text) || (text && typeof text === 'object')) return text;
  try {
    const v = JSON.parse(String(text || '[]'));
    if (!Array.isArray(v)) throw new Error('顶层必须是数组');
    return v;
  } catch (e){
    throw new Error(`${label} 必须是 JSON 数组字符串：${e.message}`);
  }
}
