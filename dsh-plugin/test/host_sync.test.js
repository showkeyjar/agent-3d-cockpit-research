import test from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import { projectDshRuns, syncNameForSession, attachSessionSync, SYNC_NAME } from '../lib/host-sync.js';

const EV = (seq, type, data) => ({ seq, type, time: Date.UTC(2026, 11, 30, 0, 0, seq), data });

test('projectDshRuns：只投影真实用户意图/工具/结论，按 seq 排序，不编造决策', () => {
  const events = [
    EV(1, 'user/message', { content: [{ type: 'text', text: '<system-reminder>忽略我</system-reminder>' }] }),
    EV(2, 'user/message', { content: [{ type: 'text', text: '分析原因' }] }),
    EV(3, 'tool/call', { name: 'read', arguments: '{"path":"a.py"}' }),
    EV(4, 'assistant/message', { message: { content: [{ type: 'text', text: '根因在执行层' }] } }),
    EV(5, 'user/message', { content: [{ type: 'text', text: 'Background subagent 通知' }] }),
  ];
  const runs = projectDshRuns(events);
  assert.deepEqual(runs.map(r => r.kind), ['intent', 'tool', 'answer']);
  assert.equal(runs[0].context, '分析原因');
  assert.ok(runs[1].context.startsWith('read '));
  assert.equal(runs[2].output, '根因在执行层');
});

test('syncNameForSession：固定白名单文件名，非法 id 返回 null', () => {
  assert.equal(syncNameForSession('abc-123_XYZ'), 'dsh-abc-123_XYZ');
  assert.equal(syncNameForSession('../evil'), 'dsh-evil');
  assert.equal(syncNameForSession(''), null);
  assert.equal(SYNC_NAME, 'dsh-current');
});

test('attachSessionSync：turn/end 后把真实 DSH 会话投影原子写入 replay/dsh-current.json，disposer 后停写', async () => {
  const tmp = fs.mkdtempSync(path.join(os.tmpdir(), 'dsh-sync-'));
  const replayDir = path.join(tmp, 'replay');
  const sessionsDir = path.join(tmp, 'sessions');
  fs.mkdirSync(replayDir);
  fs.mkdirSync(sessionsDir);
  const sid = 'sess-unit-01';
  const log = [
    EV(1, 'user/message', { content: [{ type: 'text', text: '看方法地图' }] }),
    EV(2, 'tool/call', { name: 'bash', arguments: 'node --test' }),
    EV(3, 'turn/end', { turn: 1, reason: { kind: 'end' } }),
  ].map(o => JSON.stringify(o)).join('\n');
  fs.writeFileSync(path.join(sessionsDir, sid + '.jsonl'), log, 'utf8');
  const prev = process.env.DSH_HOME;
  process.env.DSH_HOME = tmp;
  let handler = null, alive = true;
  const ctx = {
    on: (name, fn) => {
      if (name === 'session/event') handler = (...args) => { if (alive) fn(...args); };
      return () => { alive = false; };
    },
  };
  const synced = [];
  const dispose = attachSessionSync(ctx, { replayDir, latencyMs: 10, onSync: x => synced.push(x) });
  try {
    assert.equal(typeof handler, 'function');
    const emit = handler;
    emit({ id: sid }, { type: 'turn/start' });
    assert.equal(synced.length, 0);
    emit({ id: sid }, { type: 'turn/end' });
    await new Promise(r => setTimeout(r, 60));
    const file = path.join(replayDir, SYNC_NAME + '.json');
    assert.ok(fs.existsSync(file), '应写出 dsh-current.json');
    const runs = JSON.parse(fs.readFileSync(file, 'utf8'));
    assert.deepEqual(runs.map(r => r.kind), ['intent', 'tool']);
    assert.equal(synced.length, 1);
    assert.equal(synced[0].name, SYNC_NAME);
    dispose();
    fs.rmSync(file);
    emit({ id: sid }, { type: 'turn/end' });
    await new Promise(r => setTimeout(r, 60));
    assert.equal(fs.existsSync(file), false, 'disposer 后不应再写');
  } finally {
    if (prev === undefined) delete process.env.DSH_HOME; else process.env.DSH_HOME = prev;
    dispose();
    fs.rmSync(tmp, { recursive: true, force: true });
  }
});

test('attachSessionSync：user/message 也触发（防抖）并输出首个事件日志', async () => {
  const tmp = fs.mkdtempSync(path.join(os.tmpdir(), 'dsh-sync-um-'));
  const replayDir = path.join(tmp, 'replay');
  const sessionsDir = path.join(tmp, 'sessions');
  fs.mkdirSync(replayDir);
  fs.mkdirSync(sessionsDir);
  const sid = 'sess-unit-um';
  fs.writeFileSync(
    path.join(sessionsDir, sid + '.jsonl'),
    JSON.stringify(EV(1, 'user/message', { content: [{ type: 'text', text: '看方法地图' }] })) + '\n',
    'utf8',
  );
  const prev = process.env.DSH_HOME;
  process.env.DSH_HOME = tmp;
  let handler = null;
  const ctx = { on: (name, fn) => { if (name === 'session/event') handler = fn; return () => {}; } };
  const logs = [];
  const dispose = attachSessionSync(ctx, { replayDir, debounceMs: 10, log: m => logs.push(String(m)) });
  try {
    assert.equal(typeof handler, 'function');
    handler({ id: sid }, { type: 'user/message' });
    await new Promise(r => setTimeout(r, 80));
    const file = path.join(replayDir, SYNC_NAME + '.json');
    assert.ok(fs.existsSync(file), 'user/message 也应触发写出');
    assert.ok(logs.some(l => l.includes('首个 session/event')), logs.join(' | '));
    assert.ok(logs.some(l => l.includes('会话桥已就绪')), logs.join(' | '));
  } finally {
    dispose();
    if (prev === undefined) delete process.env.DSH_HOME; else process.env.DSH_HOME = prev;
    fs.rmSync(tmp, { recursive: true, force: true });
  }
});
