// v0.9.60 · 回归：tail=6 滑动窗口滚动时，节点数/kind 序列都不变，
// 但内容已换（新一轮进、旧轮出）→ 必须重绘 + 状态条必须显示"活的"。
// 这是用户反馈"智能体输出文字，3D 界面毫无反应"的根因锁死测试。
const { chromium } = require('playwright-core');
const fs = require('fs');
const path = require('path');

const PROJECTS = 'C:/Users/smith/.workbuddy/projects';
const SLUG = 'd-code-ai-agent-3d-cockpit-research';
const NAME = 'test-rolling-' + Date.now();
const DIR = path.join(PROJECTS, SLUG);
const FP = path.join(DIR, NAME + '.jsonl');

let pass = 0, fail = 0, T = Date.now();
const tick = () => ++T;
function ok(name, cond, extra){
  if (cond){ pass++; console.log('PASS ' + name); }
  else { fail++; console.log('FAIL ' + name + (extra ? ' :: ' + extra : '')); }
}
function row(type, obj){
  return JSON.stringify(Object.assign({ type, id:'x'+Math.random().toString(36).slice(2,7),
    sessionId:NAME, timestamp:tick(), cwd:DIR }, obj));
}
function userMsg(q){
  return row('message', { role:'user', content:[{ type:'input_text', text:'<user_query>'+q+'</user_query>' }] });
}
function toolPair(name, args, output){
  const callId = 'call-' + Math.random().toString(36).slice(2,8);
  return [ row('function_call', { name, arguments:JSON.stringify(args), callId }),
           row('function_call_result', { name, callId, status:'completed',
             output:{ type:'text', text:output } }) ];
}
function assistantMsg(t){
  return row('message', { role:'assistant', content:[{ type:'text', text:t }] });
}
// 每轮固定结构：1 intent + 1 tool + 1 answer = 3 节点（长度与 kind 序列恒定）
function makeTurn(i){
  return [ userMsg('第'+i+'轮提问'), ...toolPair('Bash', { command:'echo '+i }, 'out '+i),
           assistantMsg('第'+i+'轮结论') ];
}

(async () => {
  if (!fs.existsSync(DIR)){ console.error('projects dir missing: '+DIR); process.exit(2); }
  // 8 轮，tail=6 → 窗口只显示最后 6 轮（18 节点）；前 2 轮被挤出
  let lines = [];
  for (let i=1;i<=8;i++) lines = lines.concat(makeTurn(i));
  fs.writeFileSync(FP, lines.join('\n')+'\n', 'utf8');

  const browser = await chromium.launch({ headless:true, channel:'chrome' });
  const page = await browser.newPage({ viewport:{ width:1440, height:900 } });
  const errs = [];
  page.on('pageerror', e => errs.push(e.message));
  await page.goto('http://127.0.0.1:8770/?stream='+NAME+'&tail=6&tools=2&test=1',
    { waitUntil:'domcontentloaded', timeout:30000 });
  await page.waitForFunction(() => window.__cockpitLive && window.__cockpitLive.state.runs >= 18,
    null, { timeout:20000 });

  const s1 = await page.evaluate(() => ({
    live: window.__cockpitLive.state,
    ctxs: window.__cockpitReplay.state.runs.map(r => r.context),
  }));
  ok('tail=6 窗口 18 节点', s1.live.runs === 18, 'runs='+s1.live.runs);
  ok('状态条显示联动中', /联动中/.test(s1.live.chip), s1.live.chip.slice(0,80));
  ok('窗口含第3轮不含第1轮', s1.ctxs.some(c => c === '第3轮提问') && !s1.ctxs.some(c => c === '第1轮提问'),
    'first='+s1.ctxs[0]+' has1='+s1.ctxs.some(c=>c==='第1轮提问'));
  const changed1 = s1.live.changed;

  // ★ 关键：追加第 9 轮 → 第3轮被挤出、第9轮进窗，节点数/kind 序列完全不变
  lines = lines.concat(makeTurn(9));
  fs.writeFileSync(FP, lines.join('\n')+'\n', 'utf8');
  await page.waitForFunction((before) => window.__cockpitLive
      && window.__cockpitLive.state.changed > before, changed1, { timeout:15000 });
  await page.waitForTimeout(400);

  const s2 = await page.evaluate(() => ({
    live: window.__cockpitLive.state,
    ctxs: window.__cockpitReplay.state.runs.map(r => r.context),
  }));
  ok('窗口滚动后节点数不变（构造前提成立）', s2.live.runs === 18, 'runs='+s2.live.runs);
  ok('★ 窗口滚动触发了重绘（changed 增长）', s2.live.changed > changed1,
    changed1+'->'+s2.live.changed);
  ok('★ 第9轮已上屏', s2.ctxs.some(c => c === '第9轮提问'), 'tail='+s2.ctxs.slice(-3).join('|'));
  ok('第3轮已挤出窗口', !s2.ctxs.some(c => c === '第3轮提问'));
  ok('状态条最新事件更新为第9轮', /第9轮/.test(s2.live.chip), s2.live.chip.slice(0,120));
  ok('轮询持续增长', s2.live.ticks > s1.live.ticks, s1.live.ticks+'->'+s2.live.ticks);
  ok('无页面错误', errs.length === 0, errs.join(';'));

  await browser.close();
  try { fs.unlinkSync(FP); } catch(e){}
  console.log('\n结果: '+pass+'/'+(pass+fail)+' PASS');
  process.exit(fail ? 1 : 0);
})().catch(e => { console.error(e); try { fs.unlinkSync(FP); } catch(_){} process.exit(2); });
