/**
 * auto_adapter.js — DSH 真实会话日志的零入参只读投影（纯 Node 标准库，零第三方依赖）。
 *
 * 为什么需要：
 *   原来的 4 个工具全部要求调用方传 `*_json` 字符串，宿主没有把自身账本交给工具的通道，
 *   用户被迫手工倒数据，工具因此闲置。DSH 的会话以 `session.v*.jsonl.zstd` 存放，
 *   而 DSH NEXT 自带 Node 24 原生 `node:zlib.zstdDecompressSync`，因此可零重依赖直接读取。
 *
 * 诚实边界（不可回退）：
 *   - 只读投影：不写会话、不新增完成信号、不编造候选或未选之路；
 *   - DSH 会话事件含 user/message、tool/call、tool/result、assistant/message，
 *     source 原样标 tool / assistant，绝不冒充 llm 执行链；
 *   - 成功工具执行（带真实 name / callId / 时间戳 / 结果）= P1 硬证据；
 *   - 本报告只证明「信息在会话日志里、投影算对了」，用户是否感到进展属【真人】待验。
 */
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import zlib from 'node:zlib';

export const TAIL_INTENTS = 6;

/** 与 DSH 实际目录命名一致：D:\code\ai\foo → --D-code-ai-foo-- */
export function slugForCwd(cwd){
  return '--' + String(cwd || '').replace(/[\\/:]+/g, '-').replace(/^-+|-+$/g, '') + '--';
}

export function resolveSessionsDir(env = process.env, home = os.homedir()){
  const raw = env.DSH_HOME;
  if (!raw) return path.join(home, '.dsh', 'sessions');
  const base = raw === '~' ? home : path.resolve(raw);
  return path.join(base, 'sessions');
}

function walkFiles(dir, files = []){
  let entries;
  try { entries = fs.readdirSync(dir, { withFileTypes: true }); }
  catch { return files; }
  for (const e of entries){
    const full = path.join(dir, e.name);
    if (e.isDirectory()) walkFiles(full, files);
    else if (e.isFile() && (e.name.endsWith('.jsonl.zstd') || e.name.endsWith('.jsonl'))) files.push(full);
  }
  return files;
}

/** 找当前 cwd 最近活跃的会话文件；可显式传 sessionId 定位。 */
export function findLatestSession({ sessionsDir, cwd = process.cwd(), sessionId = '' } = {}){
  const root = sessionsDir || resolveSessionsDir();
  if (!fs.existsSync(root)) return { file: null, reason: `找不到 DSH 会话目录：${root}` };
  const all = walkFiles(root);
  if (!all.length) return { file: null, reason: `DSH 会话目录下没有会话日志：${root}` };
  const id = String(sessionId || '').trim();
  let pool = all;
  if (id){
    pool = all.filter(f => f.includes(id));
    if (!pool.length) return { file: null, reason: `未找到包含 sessionId=${id} 的会话日志` };
  } else {
    const slugDir = path.join(root, slugForCwd(cwd));
    const inCwd = walkFiles(slugDir);
    if (inCwd.length) pool = inCwd;
  }
  const sorted = pool
    .map(f => ({ f, mtime: fs.statSync(f).mtimeMs }))
    .sort((a, b) => b.mtime - a.mtime);
  return { file: sorted[0].f, reason: null, candidates: sorted.length };
}

/** 读取会话事件；.zstd 走 Node 24 原生 zlib 解压，失败给可判定错误而非空数据。 */
export function readSessionEvents(file){
  const buf = fs.readFileSync(file);
  let raw;
  if (file.endsWith('.zstd')){
    if (typeof zlib.zstdDecompressSync !== 'function'){
      throw new Error('当前 Node 不支持原生 zstd 解压（需 Node 24+ 或 DSH NEXT 自带运行时）');
    }
    raw = zlib.zstdDecompressSync(buf).toString('utf8');
  } else {
    raw = buf.toString('utf8');
  }
  const events = [];
  for (const line of raw.split(/\r?\n/)){
    if (!line.trim()) continue;
    try { const o = JSON.parse(line); if (o && typeof o === 'object') events.push(o); }
    catch { /* 跳过损坏行，不猜内容 */ }
  }
  if (file.endsWith('.zstd') && buf.length > 4096
      && !events.some(e => e.type === 'tool/call' || e.type === 'assistant/message')){
    throw new Error('zstd 多帧解压不完整（仅得 ' + events.length + ' 条事件），需 DSH NEXT 自带 Node 24+');
  }
  if (!events.length && buf.length){
    throw new Error('会话日志解析后为空（Node 版本不足或 zstd 帧不支持，需 DSH NEXT 自带 Node 24+）');
  }
  return events;
}

function textOf(content){
  if (!Array.isArray(content)) return '';
  return content
    .filter(c => c && c.type === 'text' && typeof c.text === 'string')
    .map(c => c.text)
    .join(' ')
    .replace(/\s+/g, ' ')
    .trim();
}

function oneLine(s, max = 140){
  const t = String(s || '').replace(/\s+/g, ' ').trim();
  return t.length > max ? t.slice(0, max - 1) + '…' : t;
}

/** DSH 会把系统提示与后台子 agent 通知也写成 user/message，不能当真实用户意图。 */
export function isUserIntent(text){
  const t = String(text || '').trim();
  if (!t) return false;
  return !(
    t.startsWith('<system-reminder>')
    || t.startsWith('Background subagent ')
    || t.startsWith('Time sampled while preparing turn')
    || t.startsWith('<command-name>')
  );
}

/** 确定性投影：DSH 事件 → 意图轮 / 工具硬证据 / 结论 / tail=6 视野。 */
export function projectDshEvents(events, { tailIntents = TAIL_INTENTS } = {}){
  const intents = [];
  const calls = new Map();
  const tools = [];
  const conclusions = [];
  let system_injections = 0;

  for (const e of events){
    const d = e.data || {};
    const t = e.type;
    if (t === 'user/message'){
      const text = textOf(d.content);
      if (!text) continue;
      if (!isUserIntent(text)){ system_injections++; continue; }
      intents.push({ seq: intents.length + 1, eventSeq: e.seq ?? null, time: e.time ?? null, text });
    } else if (t === 'tool/call'){
      const rec = {
        callId: d.callId ?? null, name: d.name || 'tool',
        time: e.time ?? null, eventSeq: e.seq ?? null,
        ok: null, args: oneLine(d.arguments, 80),
      };
      calls.set(rec.callId, rec);
      tools.push(rec);
    } else if (t === 'tool/result'){
      const callId = d.message?.toolCallId ?? d.message?.source?.callId ?? null;
      const rec = calls.get(callId);
      const ok = d.message?.isError === false || d.message?.isError === undefined;
      if (rec) rec.ok = ok;
      else tools.push({ callId, name: 'tool', time: e.time ?? null, eventSeq: e.seq ?? null, ok, args: '' });
    } else if (t === 'assistant/message'){
      const text = textOf(d.message?.content);
      if (text) conclusions.push({ turn: d.turn ?? null, eventSeq: e.seq ?? null, time: e.time ?? null, text });
    }
  }

  const keptSeqs = intents.slice(-tailIntents).map(x => x.seq);
  return {
    intents, tools, conclusions,
    keptSeqs,
    tailIntents,
    counts: {
      intents: intents.length,
      system_injections,
      tool_calls: tools.length,
      tool_ok: tools.filter(x => x.ok === true).length,
      tool_failed: tools.filter(x => x.ok === false).length,
      tool_pending: tools.filter(x => x.ok === null).length,
      conclusions: conclusions.length,
    },
  };
}

/** 零入参报告入口；不依赖 8770 / WorkBuddy / 任何模型端点。 */
export function buildAutoReport({
  sessionsDir, cwd = process.cwd(), sessionId = '',
  tailIntents = TAIL_INTENTS, events = null,
} = {}){
  let file = null;
  let sourceEvents = events;
  if (!sourceEvents){
    const found = findLatestSession({ sessionsDir, cwd, sessionId });
    if (found.reason){
      return { ok: false, error: found.reason, markdown: `无法生成自动报告：${found.reason}` };
    }
    file = found.file;
    try { sourceEvents = readSessionEvents(file); }
    catch (e){ return { ok: false, error: e.message, markdown: `无法读取会话日志：${e.message}` }; }
  }
  const p = projectDshEvents(sourceEvents, { tailIntents });
  const today = new Date().toISOString().slice(0, 10);
  const lines = [
    '# DSH 会话思考地图（零入参自动只读投影） · ' + today,
    '',
    '- 数据源：' + (file ? `\`${path.basename(path.dirname(file))}/${path.basename(file)}\`` : '调用方注入的只读事件'),
    '- 意图轮 ' + p.counts.intents + ' · 结论 ' + p.counts.conclusions
      + ' · 视野内意图轮 ' + p.keptSeqs.length + '（tail=' + tailIntents + '）'
      + ' · 已过滤系统注入/后台通知 ' + p.counts.system_injections + ' 条',
    '- P1 硬证据（全会话）：工具成功执行 ' + p.counts.tool_ok + ' 次'
      + ' · 失败 ' + p.counts.tool_failed + ' 次 · 未配对 ' + p.counts.tool_pending
      + ' 次（真实 name / callId / 时间戳，source=tool）',
    '',
    '## 一、决策骨架与未选之路',
    '',
    '- （DSH 会话日志不含候选树与 AskUserQuestion 选择结构，不编造决策或未选之路）',
    '',
    '## 二、意图主线与工具依据',
    '',
  ];
  for (let i = 0; i < p.intents.length; i++){
    const it = p.intents[i];
    const nextTime = p.intents[i + 1]?.time ?? null;
    const mark = p.keptSeqs.includes(it.seq) ? '视野内' : '已掉出 tail=' + tailIntents;
    const ev = p.tools.filter(t => t.time != null && it.time != null && t.time >= it.time
      && (nextTime == null || t.time < nextTime));
    lines.push(`- ${it.seq}. [${mark}] ${oneLine(it.text)}`);
    if (ev.length){
      const summary = ev.slice(0, 4).map(t => `${t.name}${t.ok === true ? '✓' : t.ok === false ? '✗' : '·'}`).join('、');
      lines.push('  - 该轮真实工具：' + summary);
    }
  }
  if (!p.intents.length) lines.push('- （没有可解析的用户提问）');
  lines.push('', '## 三、最近结论（只读投影）', '');
  const recent = p.conclusions.slice(-3);
  if (!recent.length) lines.push('- （没有可解析的助手结论）');
  for (const c of recent) lines.push('- 第' + (c.turn ?? '?') + '轮：' + oneLine(c.text, 220));
  lines.push(
    '', '---', '', '## 诚实边界（不可回退）', '',
    '- 本流是 DSH 对话事件投影，source 为 user / tool / assistant，**不冒充 llm 执行链**；'
    + '不套用原型 `auditProgress()` 的 llm 四态判据，避免误报假进度。',
    '- 决策与未选之路全部来自真实结构化选择事件；DSH 日志无此结构时如实标注，不编造。',
    '- 本报告只证明「信息在宿主日志里、投影算对了」，**不证明**用户感到进展或思考更好；'
    + 'P4 可感知性与用户收益属【真人】待验。',
  );
  return {
    ok: true,
    file,
    markdown: lines.join('\n'),
    structured: p,
  };
}
