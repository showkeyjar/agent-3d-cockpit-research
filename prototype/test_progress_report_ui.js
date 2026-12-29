// P3 · progress-report@1 UI 端到端一致性锁：
// 同一账本下，宿主内摘要（/api/progress-report）、常驻窗口（?report=1）、
// ICE 控制台消息（ice:progress-report）的决策数/掉出数必须完全一致。
const { chromium } = require('playwright-core');
const fs = require('fs');
const path = require('path');

const PROJECTS = 'C:/Users/smith/.workbuddy/projects';
const SLUG = 'd-code-ai-agent-3d-cockpit-research';
const NAME = 'test-pr3-' + Date.now();
const DIR = path.join(PROJECTS, SLUG);
const FP = path.join(DIR, NAME + '.jsonl');
const BACKEND = 'http://127.0.0.1:8770';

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
function ask(cid, questions){
  return row('function_call', { name:'AskUserQuestion', callId:cid,
    arguments:JSON.stringify({ questions }) });
}
function askResult(cid, text){
  return row('function_call_result', { callId:cid, status:'completed',
    output:{ type:'text', text } });
}

(async () => {
  if (!fs.existsSync(DIR)){ console.error('projects dir missing: '+DIR); process.exit(2); }
  let lines = [];
  for (let i=1;i<=8;i++){
    lines.push(userMsg('第'+i+'轮提问'));
    lines = lines.concat(toolPair('Bash', { command:'echo '+i }, 'out '+i));
    const opt = (label, desc) => ({ label, description:desc });
    lines.push(ask('ask'+i, [{ question:'第'+i+'轮选哪条路?', header:'方向',
      options:[opt('轻量','低侵入'), opt('独立','重运行时'), opt('重写','彻底')] }]));
    lines.push(askResult('ask'+i, ' · 第'+i+'轮选哪条路? → 轻量'));
    lines.push(row('message', { role:'assistant', content:[{ type:'text', text:'第'+i+'轮结论' }] }));
  }
  fs.writeFileSync(FP, lines.join('\n')+'\n', 'utf8');

  const browser = await chromium.launch({ headless:true, channel:'chrome' });
  const page = await browser.newPage({ viewport:{ width:1440, height:900 } });
  const errs = [];
  page.on('pageerror', e => errs.push(e.message));
  try {
    const api = await (await fetch(BACKEND + '/api/progress-report/' + NAME + '?tail=6&tools=4')).json();
    ok('后端返回 progress-report@1', api.ok && api.schema === 'progress-report@1', api.error);
    const s = api.report.summary;
    ok('同一账本下决策数=8', s.decisions === 8, JSON.stringify(s));
    ok('同一账本下未选之路=16', s.unselected_paths === 16, JSON.stringify(s));
    ok('tail=6 视野内=6 / 掉出=2', s.kept === 6 && s.dropped === 2, JSON.stringify(s));
    ok('宿主内摘要逐字来自同一 summary',
      api.markdown.includes('决策 8 · 未选之路 16 · 视野内 6 · 已掉出 2'), api.markdown);

    await page.goto(BACKEND + '/?stream=' + NAME + '&map=1&report=1&tail=6',
      { waitUntil:'domcontentloaded', timeout:30000 });
    await page.waitForFunction(() => !!window.__cockpitProgressReport, null, { timeout:20000 });
    const hud = await page.evaluate(() => window.__cockpitProgressReport);
    ok('常驻窗口消费同一 progress-report@1', hud.schema === 'progress-report@1' && hud.profile === 'conversation-stream');
    ok('常驻窗口决策/未选之路/掉出与摘要逐字段一致',
      JSON.stringify(hud.summary) === JSON.stringify(s), JSON.stringify(hud.summary));
    ok('决策骨架面板显示', await page.evaluate(() => document.getElementById('tmPanel').classList.contains('show')));
    const cards = await page.evaluate(() => document.querySelectorAll('#tmBody .mp-dec').length);
    ok('决策卡片数=决策数', cards === s.decisions, 'cards='+cards);
    const boundary = await page.evaluate(() => document.querySelectorAll('#tmBody .mp-boundary').length);
    ok('视野边界分隔线存在（早期决策掉出）', boundary === 1, 'boundary='+boundary);

    // 模拟 ICE 控制台转发的 progress-report@1 消息（同源 loopback）
    const modified = JSON.parse(JSON.stringify(api.report));
    modified.summary.decisions = 2;
    modified.summary.unselected_paths = 4;
    modified.decisions = modified.decisions.slice(0, 2);
    await page.evaluate((rep) => {
      const ev = new MessageEvent('message', { data: { type:'ice:progress-report', report:rep },
        origin:'http://127.0.0.1:8770' });
      Object.defineProperty(ev, 'source', { value: window.parent });
      window.dispatchEvent(ev);
    }, modified);
    await page.waitForFunction(() => window.__cockpitProgressReport && window.__cockpitProgressReport.summary.decisions === 2,
      null, { timeout:10000 });
    const after = await page.evaluate(() => window.__cockpitProgressReport.summary);
    ok('ICE 控制台消息与摘要同源同口径',
      after.decisions === 2 && after.unselected_paths === 4 && after.dropped === s.dropped,
      JSON.stringify(after));
    const cards2 = await page.evaluate(() => document.querySelectorAll('#tmBody .mp-dec').length);
    ok('消息到达后决策卡片数同步=2', cards2 === 2, 'cards='+cards2);
    ok('无页面运行时异常', errs.length === 0, errs.join(' | '));
  } finally {
    await browser.close();
    try { fs.unlinkSync(FP); } catch (e) {}
  }
  console.log('PASS '+pass+' / FAIL '+fail);
  process.exit(fail ? 1 : 0);
})().catch(e => { console.error(e); process.exit(2); });
