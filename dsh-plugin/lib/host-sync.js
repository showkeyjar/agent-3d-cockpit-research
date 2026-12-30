/**
 * host-sync.js — DSH host 半身的会话事件桥（只写一份只读投影 JSON，不改会话/账本）。
 *
 * 订阅 DSH 原生 `session/event`，在每轮 `turn/end` 后把当前会话日志投影为
 * agent-3d-cockpit/runs@1 形态的 runs 数组，原子写入 8770 的 replay/ 目录
 * （经 /api/replay-runs/<name> 只读暴露），由右侧栏常驻面板的 iframe 轮询渲染。
 *
 * 诚实边界：
 *   - 数据源是真实 DSH 会话事件，kind 原样为 intent / tool / answer，source 不冒充 llm；
 *   - 没有结构化 AskUserQuestion 时不编造决策与未选之路；
 *   - 失败一律静默降级为「面板继续显示 WorkBuddy 自动流」，绝不打断 agent 轮次。
 */
import fs from 'node:fs';
import path from 'node:path';
import { findLatestSession, readSessionEvents, projectDshEvents, isUserIntent } from './auto_adapter.js';

const NAME_RE = /^[A-Za-z0-9_-]{1,80}$/;
/** 右侧栏常驻面板跟随的固定投影名（对应 /api/replay-runs/dsh-current）。 */
export const SYNC_NAME = 'dsh-current';

function textOf(content) {
  if (!Array.isArray(content)) return '';
  return content
    .filter(c => c && c.type === 'text' && typeof c.text === 'string')
    .map(c => c.text)
    .join(' ')
    .replace(/\s+/g, ' ')
    .trim();
}

/** DSH 会话事件 → runs@1 数组（与 progress_core.method_map.project_runs 契约一致）。 */
export function projectDshRuns(events) {
  const runs = [];
  let seq = 0;
  for (const e of events || []) {
    const d = e.data || {};
    const t = e.type;
    const base = Number.isFinite(e.seq) ? e.seq : ++seq;
    if (t === 'user/message') {
      const text = textOf(d.content);
      if (!isUserIntent(text)) continue;
      runs.push({ seq: base, kind: 'intent', context: text, output: '' });
    } else if (t === 'tool/call') {
      const name = String(d.name || 'tool');
      const args = typeof d.arguments === 'string' ? d.arguments.slice(0, 160) : '';
      runs.push({ seq: base, kind: 'tool', context: args ? `${name} ${args}` : name, output: '' });
    } else if (t === 'assistant/message') {
      const text = textOf(d.message?.content);
      if (text) runs.push({ seq: base, kind: 'answer', context: '', output: text.slice(0, 400) });
    }
  }
  runs.sort((a, b) => a.seq - b.seq);
  return runs;
}

/** 会话 id → 8770 /api/replay-runs/<name> 白名单文件名。 */
export function syncNameForSession(id) {
  const clean = String(id || '').replace(/[^A-Za-z0-9_-]+/g, '-').replace(/^-+|-+$/g, '').slice(0, 60);
  if (!clean) return null;
  return NAME_RE.test('dsh-' + clean) ? 'dsh-' + clean : null;
}

function atomicWriteJson(file, data) {
  const tmp = file + '.tmp';
  fs.writeFileSync(tmp, JSON.stringify(data), 'utf8');
  fs.renameSync(tmp, file);
}

/**
 * 挂载会话事件桥；返回 disposer。
 * @param ctx DSH host Cordis Context
 * @param opts.replayDir 8770 的 PROJECT_DIR/replay 绝对路径；不存在则 no-op
 * @param opts.latencyMs 等待日志落盘的延迟（默认 250ms）
 * @param opts.onSync 同步成功后的回调（供测试/调试，可记录 name）
 */
export function attachSessionSync(ctx, { replayDir, latencyMs = 250, onSync = null } = {}) {
  if (!ctx || typeof ctx.on !== 'function' || !replayDir || !fs.existsSync(replayDir)) {
    return () => {};
  }
  const timers = new Set();
  const stop = ctx.on('session/event', (session, event) => {
    if (!event || event.type !== 'turn/end') return;
    const timer = setTimeout(() => {
      timers.delete(timer);
      try {
        const found = findLatestSession({ sessionId: session?.id });
        if (!found.file) return;
        const events = readSessionEvents(found.file);
        const runs = projectDshRuns(events);
        atomicWriteJson(path.join(replayDir, SYNC_NAME + '.json'), runs);
        if (typeof onSync === 'function') onSync({ name: SYNC_NAME, count: runs.length, file: found.file });
      } catch { /* 日志未落盘/解压失败时静默，下一轮再试 */ }
    }, latencyMs);
    timers.add(timer);
  });
  return () => {
    for (const t of timers) clearTimeout(t);
    timers.clear();
    if (typeof stop === 'function') stop();
  };
}
