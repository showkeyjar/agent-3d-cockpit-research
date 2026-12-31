/**
 * host-sync.js — DSH host 半身的会话事件桥（只写一份只读投影 JSON，不改会话/账本）。
 *
 * 订阅 DSH 原生 `session/event`，在轮次结束/用户提问后把当前会话日志投影为
 * agent-3d-cockpit/runs@1 形态的 runs 数组，原子写入 8770 的 replay/ 目录
 * （经 /api/replay-runs/<name> 只读暴露），由右侧栏常驻面板的 iframe 轮询渲染。
 *
 * 诚实边界：
 *   - 数据源是真实 DSH 会话事件，kind 原样为 intent / tool / answer，source 不冒充 llm；
 *   - 没有结构化 AskUserQuestion 时不编造决策与未选之路；
 *   - 失败不再完全静默：经 log 回调输出节流后的原因（便于宿主日志定位），也不打断 agent 轮次。
 */
import fs from 'node:fs';
import path from 'node:path';
import { findLatestSession, readSessionEvents, projectDshEvents, isUserIntent } from './auto_adapter.js';

const NAME_RE = /^[A-Za-z0-9_-]{1,80}$/;
/** 右侧栏常驻面板跟随的固定投影名（对应 /api/replay-runs/dsh-current）。 */
export const SYNC_NAME = 'dsh-current';
/** 触发同步的会话事件：轮次结束（立即）、用户新提问与助手消息（防抖）。 */
export const WATCH_TYPES = ['turn/end', 'user/message', 'assistant/message'];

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
 * @param opts.latencyMs turn/end 后等待日志落盘的延迟（默认 300ms）
 * @param opts.debounceMs 用户提问/助手消息的防抖间隔（默认 1200ms）
 * @param opts.retryMs 读取失败后的重试间隔（默认 1500ms）
 * @param opts.onSync 同步成功后的回调（供测试/调试）
 * @param opts.log 诊断日志回调（节流后调用；供宿主日志定位）
 */
export function attachSessionSync(ctx, {
  replayDir, latencyMs = 300, debounceMs = 1200, retryMs = 1500, onSync = null, log = null,
} = {}) {
  const note = (msg) => { if (typeof log !== 'function') return; try { log(msg); } catch { /* ignore */ } };
  if (!ctx || typeof ctx.on !== 'function') {
    note('[thinking-map] ctx.on 不可用，会话桥未挂载');
    return () => {};
  }
  if (!replayDir || !fs.existsSync(replayDir)) {
    note('[thinking-map] replay 目录不存在，会话桥停用：' + String(replayDir));
    return () => {};
  }

  let latestSessionId = '';
  let timer = null;
  let retryTimer = null;
  let disposed = false;
  let inflight = false;
  let pending = false;
  let lastSig = '';
  let failCount = 0;
  let okCount = 0;
  let eventSeen = 0;

  const clearTimer = () => { if (timer) { clearTimeout(timer); timer = null; } };

  function flush() {
    timer = null;
    if (disposed) return;
    if (inflight) { pending = true; return; }
    inflight = true;
    try {
      let found = findLatestSession({ sessionId: latestSessionId });
      if (!found.file) found = findLatestSession({});
      if (!found.file) throw new Error(found.reason || '找不到 DSH 会话日志');
      const events = readSessionEvents(found.file);
      const runs = projectDshRuns(events);
      if (!runs.length) throw new Error('会话日志里没有可投影的意图/工具/结论');
      const tail = runs[runs.length - 1] || {};
      const sig = runs.length + ':' + (tail.seq ?? '');
      if (sig !== lastSig) {
        atomicWriteJson(path.join(replayDir, SYNC_NAME + '.json'), runs);
        lastSig = sig;
      }
      failCount = 0;
      okCount += 1;
      if (okCount === 1) {
        note('[thinking-map] 会话桥已就绪：' + runs.length + ' 条 runs → replay/' + SYNC_NAME + '.json');
      } else if (okCount % 25 === 0) {
        note('[thinking-map] 会话桥 #' + okCount + ' 次同步：' + runs.length + ' 条 runs');
      }
      if (typeof onSync === 'function') onSync({ name: SYNC_NAME, count: runs.length, file: found.file });
    } catch (e) {
      failCount += 1;
      if (failCount === 1 || failCount % 10 === 0) {
        note('[thinking-map] 会话桥同步失败#' + failCount + '：' + ((e && e.message) || e)
          + '（session=' + (latestSessionId || '?') + '）');
      }
      if (!retryTimer && !disposed) {
        retryTimer = setTimeout(() => { retryTimer = null; if (!disposed) schedule(0, true); }, retryMs);
      }
    } finally {
      inflight = false;
      if (pending && !disposed) {
        pending = false;
        schedule(0, true);
      }
    }
  }

  function schedule(delay, force) {
    if (disposed) return;
    if (timer) {
      if (!force) return;
      clearTimer();
    }
    timer = setTimeout(flush, delay);
  }

  const stop = ctx.on('session/event', (session, event) => {
    const type = String((event && event.type) || '');
    if (session && session.id) latestSessionId = String(session.id);
    eventSeen += 1;
    if (eventSeen === 1) {
      note('[thinking-map] 已收到首个 session/event：type=' + type + ' session=' + (latestSessionId || '?'));
    }
    if (!WATCH_TYPES.includes(type)) return;
    if (type === 'turn/end') schedule(latencyMs, true);
    else schedule(debounceMs, false);
  });

  return () => {
    disposed = true;
    clearTimer();
    if (retryTimer) { clearTimeout(retryTimer); retryTimer = null; }
    if (typeof stop === 'function') stop();
  };
}
