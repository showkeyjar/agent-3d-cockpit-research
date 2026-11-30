import test from 'node:test';
import assert from 'node:assert/strict';
import { createTools } from '../lib/tools.js';

// 宿主在运行时提供 defineTool；本地测试用恒等函数验证定义与 execute 契约。
const identity = def => def;
const tools = createTools(identity);
const byName = n => tools.find(t => t.name === n);

test('注册三个工具，名称与 inject 契约稳定', () => {
  assert.deepEqual(tools.map(t => t.name), ['thinking_map_build', 'digest_horizon', 'progress_audit']);
  for (const t of tools){
    assert.equal(typeof t.description, 'string');
    assert.ok(t.description.length > 20);
    assert.ok(t.parameters && typeof t.parameters === 'object');
    assert.equal(t.output.schema.type, 'string');
    assert.equal(typeof t.output.render, 'function');
    assert.equal(typeof t.execute, 'function');
  }
});

test('thinking_map_build：JSON 字符串输入 → Markdown，render 产出文本块', async () => {
  const t = byName('thinking_map_build');
  const md = await t.execute({
    candidates_json: JSON.stringify([{ label: '检索资料', rationale: '先摸底' }, { label: '拆解误差' }]),
    groups_json: JSON.stringify([[0], [1]]),
    question: '风电预测',
    turns_json: JSON.stringify([
      { seq: 1, status: 'done', source: 'llm', has_output: true, completion: 'achieved' },
    ]),
  }, {});
  assert.ok(md.includes('# 思考地图'));
  assert.ok(md.includes('mindmap') && md.includes('检索资料'));
  assert.equal(t.output.render({}, md)[0].type, 'text');
  assert.equal(t.output.render({}, md)[0].text, md);
});

test('thinking_map_build：坏 JSON 返回可判定的输入错误，不抛异常', async () => {
  const md = await byName('thinking_map_build').execute({ candidates_json: '{bad' }, {});
  assert.ok(md.includes('输入错误'));
  assert.ok(md.includes('candidates_json'));
});

test('digest_horizon：9 轮输出视野内、掉出时点与不进摘要', async () => {
  const turns = Array.from({ length: 9 }, (_, i) => ({
    seq: i + 1, status: 'done', source: 'llm', has_output: true,
  }));
  turns.push({ seq: 10, status: 'done', source: 'llm', has_output: true, decorative: true });
  const out = await byName('digest_horizon').execute({ turns_json: JSON.stringify(turns) }, {});
  assert.ok(out.includes('视野内 seq：4, 5, 6, 7, 8, 9'));
  assert.ok(out.includes('第1轮（第7轮起）'));
  assert.ok(out.includes('不进摘要 seq：10'));
  assert.ok(out.includes('【真人】待验'));
});

test('progress_audit：审计结论与证据上屏', async () => {
  const out = await byName('progress_audit').execute({
    trace_json: JSON.stringify([
      { seq: 1, status: 'done', source: 'llm', has_output: true },
      { seq: 2, status: 'done', source: 'llm', has_output: true, ack: true, token_count: 42 },
      { seq: 3, status: 'done', source: 'llm', has_output: true, ack: true, token_count: 42, decorative: true },
    ]),
  }, {});
  assert.ok(out.includes('进展真实性审计：fail'));
  assert.ok(out.includes('FAKE_PROGRESS'));
  assert.ok(out.includes('[info]'));
});

test('三个工具都遵守 exec.signal 取消契约', async () => {
  const aborted = { signal: { aborted: true, reason: new Error('cancelled') } };
  for (const t of tools){
    const payload = {};
    for (const [k, v] of Object.entries(t.parameters))
      if (v.required) payload[k] = '[]';
    await assert.rejects(() => t.execute(payload, aborted), /cancelled/);
  }
});
