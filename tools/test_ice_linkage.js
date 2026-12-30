// v0.9.71 · ICE Pi 客户端 ↔ 3D 方法地图联动回归：
// 真实 Pi 对话事件走同一 method-map@1 投影器，3D 内长阶段/工具谱系，零假入口、零混源。
const { chromium } = require('C:/Users/smith/WorkBuddy/2026-11-03-19-18-08/agent-3d-cockpit/node_modules/playwright-core');
const { resolveChromePath } = require('D:/code/ai/agent-3d-cockpit-research/prototype/chrome_helper.js');
const fs = require('fs');

const BASE = 'http://127.0.0.1:8770';
const CONSOLE = 'D:/code/ai/ICE/ice/cockpit_console.py';
const RUNS = [
  { seq: 1, kind: 'intent', context: '为什么这个界面用不起来' },
  { seq: 2, kind: 'tool', context: 'curl -s http://127.0.0.1:8770/api/health' },
  { seq: 3, kind: 'answer', output: '定位到断链' },
  { seq: 4, kind: 'intent', context: '把可视化往思维方法和做事方法上靠' },
  { seq: 5, kind: 'tool', context: 'Edit' },
  { seq: 6, kind: 'intent', context: '操作上一定也要足够简单' },
  { seq: 7, kind: 'tool', context: 'test_space_view.js' },
  { seq: 8, kind: 'intent', context: '3D界面也应有一些互动' },
];
let pass = 0, fail = 0;
function ok(name, cond, extra){
  if (cond){ pass++; console.log('PASS ' + name); }
  else { fail++; console.log('FAIL ' + name + (extra ? ' :: ' + extra : '')); }
}
function post(runs){
  return fetch(BASE + '/api/method-map/runs?tail=6', {
    method: 'POST', headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ runs }),
  }).then(r => r.json());
}

(async () => {
  // 1) ICE 控制台侧：URL 切到 ?ice=1、iframe onload 重推已有对话、CRLF 保真
  const src = fs.readFileSync(CONSOLE, 'utf8');
  // v0.9.78 · 三处入口收拢到 cockpitUrl()，统一带 ?ice=1 与当前宿主主题
  ok('控制台 iframe 三处入口均带 ?ice=1 与宿主主题',
     (src.match(/\$\("cockpit"\)\.src = cockpitUrl\(\)/g) || []).length === 3
     && /function cockpitUrl\(\)[\s\S]{0,160}\?ice=1&theme=ice-/.test(src)
     && src.includes('host:theme-query'));
  ok('iframe onload 推主题并重推真实对话事件',
     /\$\("cockpit"\)\.onload = \(\) => \{ pushThemeToCockpit\(\); if \(cockpitLoaded\) pushLiveRuns\(true\); \}/.test(src));
  ok('ICE 控制台 CRLF 行尾保真', src.split('\r\n').length === src.split('\n').length);

  // 2) 后端投影路由：与 method_map.project 同源、拒绝非法载荷
  const d = await post(RUNS);
  ok('POST /api/method-map/runs 返回 method-map@1',
     d.ok === true && d.schema === 'agent-3d-cockpit/method-map@1' && d.source === 'ice-pi-runs',
     JSON.stringify(d).slice(0, 180));
  const withoutAnswers = await post(RUNS.filter(r => r.kind !== 'answer'));
  ok('回答文本不冒充用户提问', JSON.stringify(d.stages) === JSON.stringify(withoutAnswers.stages),
     JSON.stringify(d.toolSpectrum.map(t => t.name)));
  ok('Pi 侧无结构化决策不编造未选之路', d.stats.decisions === 0 && d.stats.roadsNotTaken === 0);
  const bad = await fetch(BASE + '/api/method-map/runs', {
    method: 'POST', headers: { 'Content-Type': 'application/json' }, body: '{"runs":"oops"}',
  });
  ok('非法载荷显式拒绝', bad.status === 400);

  // 3) 浏览器端：?ice=1 不轮询 WorkBuddy 会话、无旧视图假入口、Pi 推流驱动 3D 谱系
  const b = await chromium.launch({ executablePath: resolveChromePath(), headless: true, args:['--no-sandbox','--disable-gpu'] });
  const p = await b.newPage({ viewport: { width: 1440, height: 900 } });
  const errs = [];
  p.on('pageerror', e => errs.push(e.message));
  const apiHits = [];
  p.on('request', r => { if (r.url().includes('/api/')) apiHits.push(r.method() + ' ' + r.url()); });
  await p.goto(BASE + '/?ice=1&t=' + Date.now(), { waitUntil: 'domcontentloaded' });
  await p.waitForFunction(() => window.__cockpitMethod && window.__cockpitMethod.source === 'ice-pi-runs',
    null, { timeout: 15000 });
  await p.waitForTimeout(600);
  const init = await p.evaluate(() => ({
    body: document.body.className,
    input: getComputedStyle(document.getElementById('inputBar')).display,
    legend: getComputedStyle(document.getElementById('legend')).display,
    hud: getComputedStyle(document.getElementById('progressHud')).display,
    loadBtn: getComputedStyle(document.getElementById('replayDropBtn') || document.body).display,
    ticks: window.__cockpitMethod.ticks,
  }));
  ok('ICE 嵌入模式不轮询 WorkBuddy 会话流',
     !init.ticks && !apiHits.some(u => u.includes('/api/method-map/auto') || u.includes('/api/session-stream')),
     JSON.stringify({ init, apiHits }));
  ok('方法地图极简：无假输入框/图例/等待胶囊/载入账本',
     init.body === 'method-mode' && init.input === 'none' && init.legend === 'none'
     && init.hud === 'none' && init.loadBtn === 'none', JSON.stringify(init));

  await p.evaluate((runs) => window.postMessage({ type: 'ice:live-runs', runs }, 'http://127.0.0.1:8770'), RUNS);
  await p.waitForFunction(() => window.__cockpitMethod && window.__cockpitMethod.stages > 0,
    null, { timeout: 15000 });
  await p.waitForTimeout(350);
  const m = await p.evaluate(() => window.__cockpitMethod);
  const expected = await post(RUNS);
  ok('3D 阶段与后端投影逐项同源',
     m.stages === expected.stages.length
     && JSON.stringify(m.stageNames) === JSON.stringify(expected.stages.map(s => s.name))
     && JSON.stringify(m.activeTools) === JSON.stringify(expected.activeTools),
     JSON.stringify({ m, expected: expected.stages.map(s => s.name) }));
  ok('3D 图元可点且带真实证据', m.pickables > 0 && apiHits.some(u => u.includes('POST') && u.includes('/api/method-map/runs')));

  const pts = await p.evaluate(() => window.__cockpit.methodPickPoints);
  const stage = pts.find(x => x.type === 'stage');
  await p.mouse.move(stage.x, stage.y);
  await p.waitForTimeout(150);
  ok('hover 点亮阶段', await p.evaluate(() => window.__cockpitMethod.hover === '归因'));
  await p.mouse.click(stage.x, stage.y);
  await p.waitForTimeout(200);
  const card = await p.evaluate(() => ({
    show: document.getElementById('mmDetail').classList.contains('show'),
    title: document.getElementById('mmTitle').textContent,
    body: document.getElementById('mmBody').innerText,
  }));
  ok('点节点展开真实提问与证据轮次',
     card.show && card.title === '归因' && /为什么这个界面用不起来/.test(card.body) && /证据轮次/.test(card.body),
     JSON.stringify(card).slice(0, 220));

  // 4) 增量推流：新增轮次后方法地图继续生长，无变化不重绘
  const before = await p.evaluate(() => window.__cockpitMethod.updates);
  await p.evaluate((runs) => window.postMessage({ type: 'ice:live-runs', runs }, 'http://127.0.0.1:8770'), RUNS);
  await p.waitForTimeout(500);
  ok('相同推流不重绘', await p.evaluate(() => window.__cockpitMethod.updates) === before);
  const more = RUNS.concat([
    { seq: 9, kind: 'intent', context: '该项目的PI客户端工具，是不是也可以联动的优化下' },
    { seq: 10, kind: 'tool', context: 'test_ice_linkage.js' },
  ]);
  await p.evaluate((runs) => window.postMessage({ type: 'ice:live-runs', runs }, 'http://127.0.0.1:8770'), more);
  await p.waitForFunction((n) => window.__cockpitMethod.updates > n, before, { timeout: 15000 });
  ok('新增真实轮次驱动 3D 谱系生长',
     await p.evaluate(() => window.__cockpitMethod.stageNames.length) >= 3);

  ok('无页面异常', errs.length === 0, JSON.stringify(errs));
  await b.close();
  console.log(`\nICE 联动回归 ${pass}/${pass + fail}`);
  process.exit(fail ? 1 : 0);
})().catch(e => { console.error(e); process.exit(1); });
