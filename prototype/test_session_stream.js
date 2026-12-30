// v0.9.59 · 真实对话流联动测试
// 证明因果：会话 jsonl 多一条事件 → 3D stream 页面自动长一个节点；无变化不重绘、机位不跳。
// 用独立测试会话，不碰真实会话日志。
const { chromium } = require('playwright-core');
const fs = require('fs');
const path = require('path');

const PROJECTS = 'C:/Users/smith/.workbuddy/projects';
const SLUG = 'd-code-ai-agent-3d-cockpit-research';
const NAME = 'test-stream-fixture-' + Date.now();
const DIR = path.join(PROJECTS, SLUG);
const FP = path.join(DIR, NAME + '.jsonl');

let pass = 0, fail = 0;
let T = Date.now();          // 严格递增时间戳，避免随机抖动造成事件乱序
function tick() { return ++T; }
function ok(name, cond, extra) {
  if (cond) { pass++; console.log('PASS ' + name); }
  else { fail++; console.log('FAIL ' + name + (extra ? ' :: ' + extra : '')); }
}
function row(type, obj) {
  return JSON.stringify(Object.assign({ type, id: 'x' + Math.random().toString(36).slice(2, 7),
    sessionId: NAME, timestamp: tick(), cwd: DIR }, obj));
}
function userMsg(q) {
  return row('message', { role: 'user', content: [{ type: 'input_text', text: '<user_query>' + q + '</user_query>' }] });
}
function assistantMsg(t) {
  return row('message', { role: 'assistant', content: [{ type: 'text', text: t }] });
}
function toolPair(name, args, output) {
  const callId = 'call-' + Math.random().toString(36).slice(2, 8);
  return [row('function_call', { name, arguments: JSON.stringify(args), callId }),
          row('function_call_result', { name, callId, status: 'completed',
            output: { type: 'text', text: output } })];
}

(async () => {
  if (!fs.existsSync(DIR)) { console.error('projects dir missing: ' + DIR); process.exit(2); }
  // 初始：1 个意图轮（提问 + 2 工具 + 回答）
  let lines = [userMsg('第一轮：测试真实流'), ...toolPair('Bash', { command: 'echo one' }, 'Stdout: one'),
               ...toolPair('Read', { file_path: 'a.js' }, 'file content'), assistantMsg('第一轮结论')];
  fs.writeFileSync(FP, lines.join('\n') + '\n', 'utf8');

  const browser = await chromium.launch({ headless: true, channel: 'chrome' });
  const page = await browser.newPage({ viewport: { width: 1440, height: 900 } });
  const errs = [];
  page.on('pageerror', e => errs.push(e.message));
  // v0.9.69 · 方法地图模式默认展示决策骨架；显式 map=0 测试旧流水账面板徽标
  const url = 'http://127.0.0.1:8770/?stream=' + NAME + '&tail=6&tools=4&test=1&map=0';
  await page.goto(url, { waitUntil: 'domcontentloaded', timeout: 30000 });
  await page.waitForFunction(() => window.__cockpitLive && window.__cockpitLive.state.runs >= 4,
    null, { timeout: 20000 });

  const s1 = await page.evaluate(() => ({
    live: window.__cockpitLive.state,
    runs: window.__cockpitReplay.state.runs.slice(0, 6).map(r => ({ seq: r.seq, kind: r.kind, src: r.exec.source })),
    camPos: window.__cockpit.camPos.slice(),
    badges: document.querySelectorAll('#rpBody .rp-tag').length,
  }));
  ok('初始载入 4 节点(提问+2工具+回答)', s1.live.runs === 4, 'runs=' + s1.live.runs);
  ok('stream 标记为真', s1.live.stream === true);
  ok('节点类型正确', s1.runs[0].kind === 'intent' && s1.runs[1].kind === 'tool'
    && s1.runs[3].kind === 'answer', JSON.stringify(s1.runs));
  ok('source 不冒充 llm', s1.runs.every(r => r.src !== 'llm'), JSON.stringify(s1.runs.map(r => r.src)));
  ok('面板有类型徽标', s1.badges >= 4, 'badges=' + s1.badges);

  // 追加第二轮真实事件：对话推进
  lines = lines.concat([userMsg('第二轮：新的问题'), ...toolPair('WebFetch', { url: 'http://x' }, 'fetched'),
                        assistantMsg('第二轮结论')]);
  fs.writeFileSync(FP, lines.join('\n') + '\n', 'utf8');
  await page.waitForFunction((before) => window.__cockpitLive
      && window.__cockpitLive.state.runs > before, s1.live.runs, { timeout: 15000 });
  await page.waitForTimeout(600);

  const s2 = await page.evaluate(() => ({
    live: window.__cockpitLive.state,
    camPos: window.__cockpit.camPos.slice(),
    lastKind: window.__cockpitReplay.state.runs.slice(-1)[0].kind,
  }));
  ok('对话推进后自动长出新节点', s2.live.runs > s1.live.runs,
    s1.live.runs + '->' + s2.live.runs);
  ok('轮询次数增长', s2.live.ticks > s1.live.ticks, s1.live.ticks + '->' + s2.live.ticks);
  ok('末节点是回答', s2.lastKind === 'answer', s2.lastKind);
  // 机位：stream 增量 keepCamera，机位应基本不变（允许极小浮点差）
  const dc = Math.hypot(s2.camPos[0] - s1.camPos[0], s2.camPos[2] - s1.camPos[2]);
  ok('增量刷新机位不跳', dc < 0.5, 'delta=' + dc.toFixed(3));
  ok('无页面错误', errs.length === 0, errs.join(';'));

  await page.screenshot({ path: path.join(__dirname, '_stream_test.png') });
  await browser.close();
  try { fs.unlinkSync(FP); } catch (e) {}

  console.log('\n结果: ' + pass + '/' + (pass + fail) + ' PASS');
  process.exit(fail ? 1 : 0);
})().catch(e => { console.error(e); try { fs.unlinkSync(FP); } catch (_) {} process.exit(2); });
