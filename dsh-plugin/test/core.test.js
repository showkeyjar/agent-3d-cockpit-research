import test from 'node:test';
import assert from 'node:assert/strict';
import {
  TAIL, isRealTurn, digestHorizon, keptSeqsThrough,
  buildMindmap, auditProgress, mmSafe,
} from '../lib/core.js';

const realTurn = (seq, extra = {}) => ({
  seq, status: 'done', source: 'llm', has_output: true, completion: 'achieved',
  conclusion: `第${seq}轮真实结论`, ...extra,
});

test('真实轮判据：只认 done + llm + 有产出 + 非演示/综合', () => {
  assert.equal(isRealTurn(realTurn(1)), true);
  assert.equal(isRealTurn(realTurn(2, { decorative: true })), false);
  assert.equal(isRealTurn(realTurn(3, { synthesized: true })), false);
  assert.equal(isRealTurn(realTurn(4, { source: 'local' })), false);
  assert.equal(isRealTurn({ ...realTurn(5), status: 'failed' }), false);
  assert.equal(isRealTurn({ ...realTurn(6), has_output: false }), false);
});

test('tail=6：9 轮账本视野内 4–9，1–3 掉出且时点 7/8/9', () => {
  const turns = Array.from({ length: 9 }, (_, i) => realTurn(i + 1));
  const h = digestHorizon(turns);
  assert.equal(TAIL, 6);
  assert.deepEqual(h.kept_seqs, [4, 5, 6, 7, 8, 9]);
  assert.deepEqual(h.dropped, [
    { seq: 1, from_seq: 7 }, { seq: 2, from_seq: 8 }, { seq: 3, from_seq: 9 },
  ]);
  assert.deepEqual(h.non_real_seqs, []);
  assert.deepEqual(keptSeqsThrough(turns, 5), [1, 2, 3, 4, 5, 6]);   // 前 6 轮
  assert.deepEqual(keptSeqsThrough(turns, 6), [2, 3, 4, 5, 6, 7]);   // 前 7 轮，最老一轮已出视野
});

test('视野边界：非真实轮不进摘要、不冒充视野内', () => {
  const turns = [
    ...Array.from({ length: 6 }, (_, i) => realTurn(i + 1)),
    realTurn(7, { decorative: true }),
    realTurn(8, { synthesized: true }),
    { ...realTurn(9), status: 'failed', has_output: false },
  ];
  const h = digestHorizon(turns);
  assert.deepEqual(h.kept_seqs, [1, 2, 3, 4, 5, 6]);
  assert.deepEqual(h.non_real_seqs, [7, 8, 9]);
  assert.equal(h.dropped.length, 0);
});

test('思考地图：簇分组进 Mermaid，大纲/轨迹/诚实边界齐全', () => {
  const candidates = ['检索资料', '拆解误差', '对照方案', '核算载量', '落地建议']
    .map((label, i) => ({ label, rationale: `理由${i}`, steps: ['先取数', '再比对'] }));
  const r = buildMindmap({
    question: '风电预测深入方向',
    candidates,
    groups: [[0, 1], [2], [3, 4]],
    source: 'llm',
    turns: Array.from({ length: 8 }, (_, i) => realTurn(i + 1)),
    events: [{ kind: 'question', text: '帮我分析' }, { kind: 'supplement', text: '只看2024年' }],
  });
  assert.equal(r.ok, true);
  assert.equal((r.mermaid.match(/簇 /g) || []).length, 3);
  for (const l of ['检索资料', '拆解误差', '对照方案', '核算载量', '落地建议'])
    assert.ok(r.mermaid.includes(l), l);
  // 括号是 mindmap/root 的语法，不属于标签净化范围；只查方括号与引号。
  assert.ok(!/[\[\]"']/.test(r.mermaid), 'Mermaid 标签必须净化');
  assert.ok(r.markdown.includes('```mermaid') && r.markdown.includes('## 大纲（可编辑）'));
  assert.ok(r.markdown.includes('## 轮次轨迹（账本投影）'));
  assert.ok(r.markdown.includes('已掉出（第'), '8 轮时前 2 轮应标掉出');
  assert.ok(r.markdown.includes('只看2024年'));
  assert.ok(r.markdown.includes('【真人】待验') && r.markdown.includes('只读投影'));
  assert.deepEqual(r.counts, { candidates: 5, groups: 3, turns: 8, kept: 6, dropped: 2 });
});

test('思考地图：空输入拒绝生成，特殊字符被净化', () => {
  assert.equal(buildMindmap({}).ok, false);
  const mm = mmSafe('含[括号]与"引号"的[方向]');
  assert.equal(mm, '含括号与引号的方向');
  const r = buildMindmap({ candidates: [{ label: '含[括号]与"引号"的方向' }] });
  assert.ok(r.mermaid.includes('含括号与引号的方向'));
  assert.ok(!/[\[\]"']/.test(r.mermaid));
});

test('进展审计：真轮 pass，假进度 / 无输入数据分析 / 中断冒充 fail', () => {
  const clean = auditProgress([realTurn(1, { ack: true, token_count: 120 })]);
  assert.equal(clean.verdict, 'pass');
  assert.ok(clean.notes.some(n => n.includes('P4') && n.includes('真人')));

  const fake = auditProgress([
    realTurn(1),                                            // 无 ack / 无 token
    realTurn(2, { decorative: true, ack: true, token_count: 5 }),
    realTurn(3, { synthesized: true, ack: true, token_count: 5 }),
    realTurn(4, { question_kind: 'analysis', has_input_data: false, ack: true, token_count: 5 }),
    { ...realTurn(5), status: 'interrupted', claimed_completed: true },
  ]);
  assert.equal(fake.verdict, 'fail');
  const codes = fake.findings.map(f => f.code);
  for (const code of ['FAKE_PROGRESS', 'DEMO_RUN', 'SYNTHESIZED_NOT_FIRSTHAND',
                      'P2_NO_INPUT_DATA', 'INTERRUPTED_CLAIMED_DONE'])
    assert.ok(codes.includes(code), code);
  assert.equal(fake.summary.fail >= 3, true);   // 假进度 / 无输入数据分析 / 中断冒充
});

test('进展审计：缺产出 / 澄清轮有产出 / 无 trace id 都能标出', () => {
  const r = auditProgress([
    { ...realTurn(1), has_output: false },
    { ...realTurn(2), status: 'clarify' },
    { status: 'done', source: 'llm', has_output: true, ack: true, token_count: 3 },
  ]);
  assert.equal(r.verdict, 'fail');
  const codes = r.findings.map(f => f.code);
  assert.ok(codes.includes('P2_MISSING_OUTPUT'));
  assert.ok(codes.includes('CLARIFY_WITH_OUTPUT'));
  assert.ok(codes.includes('P3_NO_TRACE_ID'));
});
