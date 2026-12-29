import test from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import {
  slugForCwd, isUserIntent, projectDshEvents, buildAutoReport, findLatestSession,
} from '../lib/auto_adapter.js';
import { createTools } from '../lib/tools.js';

const identity = def => def;

function sampleEvents(){
  return [
    { type: 'session', version: 4, id: 's1', cwd: 'D:\\code\\demo' },
    { type: 'user/message', seq: 1, time: 1000, data: { content: [{ type: 'text', text: '分析 12 个风电场' }] } },
    { type: 'user/message', seq: 2, time: 1010, data: { content: [{ type: 'text', text: '<system-reminder> injected </system-reminder>' }] } },
    { type: 'tool/call', seq: 3, time: 1100, data: { callId: 'c1', name: 'read', arguments: '{"file":"a.py"}' } },
    { type: 'tool/result', seq: 4, time: 1200, data: { message: { toolCallId: 'c1', isError: false, content: [{ type: 'text', text: 'OK' }] } } },
    { type: 'tool/call', seq: 5, time: 1300, data: { callId: 'c2', name: 'glob', arguments: '{}' } },
    { type: 'tool/result', seq: 6, time: 1400, data: { message: { toolCallId: 'c2', isError: true, content: [] } } },
    { type: 'assistant/message', seq: 7, time: 1500, data: { turn: 1, message: { content: [
      { type: 'reasoning', text: 'internal only' },
      { type: 'text', text: '已完成核对' },
    ] } } },
  ];
}

test('slugForCwd：Windows 路径映射为 DSH 会话目录名', () => {
  assert.equal(slugForCwd('D:\\code\\ai\\agent-3d-cockpit-research'),
    '--D-code-ai-agent-3d-cockpit-research--');
});

test('isUserIntent：过滤系统注入与后台通知，不伪造成用户提问', () => {
  assert.equal(isUserIntent('分析 12 个风电场'), true);
  assert.equal(isUserIntent('<system-reminder> x'), false);
  assert.equal(isUserIntent('Background subagent auditor finished'), false);
  assert.equal(isUserIntent('Time sampled while preparing turn 1'), false);
  assert.equal(isUserIntent(''), false);
});

test('projectDshEvents：工具调用/结果配对，诚实计数与 tail=6 视野', () => {
  const p = projectDshEvents(sampleEvents(), { tailIntents: 6 });
  assert.equal(p.counts.intents, 1);
  assert.equal(p.counts.system_injections, 1);
  assert.equal(p.counts.tool_calls, 2);
  assert.equal(p.counts.tool_ok, 1);
  assert.equal(p.counts.tool_failed, 1);
  assert.equal(p.counts.conclusions, 1);
  assert.deepEqual(p.keptSeqs, [1]);
  assert.equal(p.tools[0].name, 'read');
  assert.equal(p.tools[0].ok, true);
  assert.equal(p.tools[1].ok, false);
});

test('buildAutoReport：注入事件零入参投影，含 P1 硬证据与诚实边界', () => {
  const r = buildAutoReport({ events: sampleEvents() });
  assert.equal(r.ok, true);
  assert.ok(r.markdown.includes('P1 硬证据（全会话）：工具成功执行 1 次'));
  assert.ok(r.markdown.includes('已过滤系统注入/后台通知 1 条'));
  assert.ok(r.markdown.includes('已完成核对'));
  assert.ok(!r.markdown.includes('internal only'));
  assert.ok(r.markdown.includes('不编造决策或未选之路'));
  assert.ok(r.markdown.includes('【真人】待验'));
});

test('buildAutoReport：无会话目录时给可判定降级，不编造数据', () => {
  const missing = path.join(os.tmpdir(), 'progress-core-no-such-dsh-sessions-' + Date.now());
  assert.equal(findLatestSession({ sessionsDir: missing }).file, null);
  const r = buildAutoReport({ sessionsDir: missing });
  assert.equal(r.ok, false);
  assert.ok(r.error.includes('找不到 DSH 会话目录'));
});

test('session_report_auto：零必填参数、尊重 exec.signal、失败可判定', async () => {
  const t = createTools(identity).find(x => x.name === 'session_report_auto');
  assert.ok(t);
  assert.deepEqual(Object.keys(t.parameters).sort(), ['cwd', 'session_id', 'tail_intents']);
  assert.ok(Object.values(t.parameters).every(p => !p.required), '必须零必填参数');
  const out = await t.execute({ session_id: 'no-such-session-' + Date.now() }, {});
  assert.ok(out.includes('无法生成自动报告') && out.includes('未找到包含 sessionId'));
  await assert.rejects(() => t.execute({}, { signal: { aborted: true, reason: new Error('aborted') } }), /aborted/);
});

test('真实 DSH zstd 会话：本地存在时可零依赖解压并统计真实工具证据', () => {
  const sessionsDir = path.join(os.homedir(), '.dsh', 'sessions');
  if (!fs.existsSync(sessionsDir)) return;
  const found = findLatestSession({
    sessionsDir,
    cwd: 'D:\\code\\ai\\agent-3d-cockpit-research',
  });
  if (!found.file) return;
  const r = buildAutoReport({ sessionsDir, cwd: 'D:\\code\\ai\\agent-3d-cockpit-research' });
  if (!r.ok){
    // DSH 宿主用 Node 24 原生 zstd；旧 Node 上必须诚实降级而非返回 0 条假装成功。
    assert.ok(r.error.includes('zstd') || r.error.includes('Node'), r.error);
    return;
  }
  assert.ok(r.structured.counts.tool_ok > 0, '真实会话应有成功工具执行证据');
  assert.ok(r.markdown.includes('不冒充 llm 执行链'));
});
