// v0.9.72 · 易忽略环节提醒回归：
// 从真实会话确定性推得的盲点（视野外/无确认推进/重复回来/未选之路）在 3D 内琥珀突出、
// 点一下展开真实证据，零新按钮、零编造；ICE Pi 推流下不虚构决策类提醒。
const { chromium } = require('C:/Users/smith/WorkBuddy/2026-11-03-19-18-08/agent-3d-cockpit/node_modules/playwright-core');
const { resolveChromePath } = require('D:/code/ai/agent-3d-cockpit-research/prototype/chrome_helper.js');

const BASE = 'http://127.0.0.1:8770';
let pass = 0, fail = 0;
function ok(name, cond, extra){
  if (cond){ pass++; console.log('PASS ' + name); }
  else { fail++; console.log('FAIL ' + name + (extra ? ' :: ' + extra : '')); }
}
const esc = s => String(s || '').replace(/[&<>"']/g, c => ({
  '&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'
}[c]));

(async () => {
  const api = await fetch(BASE + '/api/method-map/auto?tail=6').then(r => r.json());
  const spots = api.blindSpots || [];
  const byId = Object.fromEntries(spots.map(b => [b.id, b]));
  ok('后端产出四类易忽略环节且与 stats 自洽',
     ['out-of-view','silent-run','repeated-stage','roads-not-taken'].every(k => byId[k])
     && byId['out-of-view'].metric === api.stats.outOfViewRounds
     && byId['roads-not-taken'].metric === api.stats.roadsNotTaken
     && api.stats.blindSpots === spots.length,
     JSON.stringify(spots.map(b => b.id)));
  ok('每条提醒带真实证据与关联阶段',
     spots.every(b => b.title && b.hint && b.evidence
       && b.roundFrom <= b.roundTo <= api.stats.intentRounds
       && 1 <= b.stageIndex <= api.stages.length));

  const browser = await chromium.launch({
    executablePath: resolveChromePath(), headless: true, args: ['--no-sandbox', '--disable-gpu'],
  });
  const p = await browser.newPage({ viewport: { width: 1440, height: 900 } });
  const errs = [];
  p.on('pageerror', e => errs.push(e.message));
  await p.goto(BASE + '/?stream=auto', { waitUntil: 'domcontentloaded' });
  await p.waitForFunction(() => window.__cockpitMethod && window.__cockpitMethod.stages > 0,
    null, { timeout: 15000 });
  await p.waitForTimeout(1000);

  const init = await p.evaluate(() => ({
    m: window.__cockpitMethod,
    pts: window.__cockpit.methodPickPoints,
    tmRight: document.getElementById('tmPanel').getBoundingClientRect().right,
    hint: document.getElementById('mmHint').innerText,
    hintVisible: getComputedStyle(document.getElementById('mmHint')).display !== 'none',
    detailBtns: document.querySelectorAll('#mmDetail button').length,
  }));
  const bp = init.pts.filter(x => x.type === 'blind');
  ok('3D 中盲点数量与后端逐项同源',
     bp.length === spots.length && init.m.blindSpots.length === spots.length
     && bp.every(x => spots.some(b => b.label === x.label)),
     JSON.stringify(bp.map(x => x.label)));
  ok('盲点全部落在侧栏右侧可见可点区',
     bp.length > 0 && bp.every(x => x.x > init.tmRight + 10 && x.x < 1430
       && x.y > 60 && x.y < 860),
     JSON.stringify(bp.map(x => [x.label, Math.round(x.x), Math.round(x.y)])));
  ok('一行提示说明琥珀色含义，零新按钮阵列',
     init.hintVisible && /琥珀色/.test(init.hint) && init.detailBtns === 1, init.hint);
  ok('视野起点标注真实轮次',
     init.m.labels.some(l => l === '视野起点 · 第 ' + api.stats.inViewFrom + ' 轮'),
     JSON.stringify(init.m.labels.slice(0, 6)));

  // 三类核心提醒点击展开真实证据，且琥珀高亮
  for (const id of ['out-of-view', 'silent-run', 'repeated-stage', 'roads-not-taken']) {
    const b = byId[id];
    const pt = bp.find(x => x.label === b.label);
    await p.mouse.click(pt.x, pt.y);
    await p.waitForTimeout(180);
    const d = await p.evaluate(() => ({
      show: document.getElementById('mmDetail').classList.contains('show'),
      tag: document.getElementById('mmTag').textContent,
      title: document.getElementById('mmTitle').textContent,
      body: document.getElementById('mmBody').innerText,
      hot: document.getElementById('mmTag').classList.contains('hot')
        && document.getElementById('mmTitle').classList.contains('hot'),
    }));
    ok('点「' + b.label + '」展开真实证据',
       d.show && d.hot && d.tag === '提醒 · 易忽略环节' && d.title === b.label
       && d.body.includes(esc(b.hint)) && d.body.includes(esc(b.evidence)),
       JSON.stringify(d).slice(0, 240));
    await p.mouse.click(pt.x, pt.y);  // 再点收起
    await p.waitForTimeout(120);
  }

  // hover 盲点点亮所属阶段并淡化其余
  const hp = bp[0];
  await p.mouse.move(hp.x, hp.y);
  await p.waitForTimeout(180);
  const hv = await p.evaluate(() => ({ m: window.__cockpitMethod, v: window.__cockpit.methodVisualState }));
  ok('hover 盲点点亮所属阶段', hv.m.hover === hp.label && hv.m.focusStage >= 0
     && hv.v.orbs.some(o => o.stage === hv.m.focusStage && o.scale > 1.1),
     JSON.stringify({ hover: hv.m.hover, focus: hv.m.focusStage }));
  await p.mouse.move(700, 120);

  // ICE Pi 推流：不虚构决策类盲点
  await p.goto(BASE + '/?ice=1', { waitUntil: 'domcontentloaded' });
  await p.waitForFunction(() => window.__cockpitMethod && window.__cockpitMethod.source === 'ice-pi-runs',
    null, { timeout: 15000 });
  const runs = [
    { seq: 1, kind: 'intent', context: '为什么这个界面用不起来' },
    { seq: 2, kind: 'tool', context: 'curl -s http://127.0.0.1:8770/api/health' },
    { seq: 3, kind: 'intent', context: '操作上一定也要足够简单' },
    { seq: 4, kind: 'tool', context: 'test_space_view.js' },
  ];
  const pi = await fetch(BASE + '/api/method-map/runs?tail=6', {
    method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ runs }),
  }).then(r => r.json());
  ok('Pi 推流不编造决策/视野外提醒', pi.stats.blindSpots === 0 && pi.blindSpots.length === 0);

  ok('无页面异常', errs.length === 0, JSON.stringify(errs));
  await browser.close();
  console.log('\n结果：' + pass + ' PASS / ' + fail + ' FAIL');
  process.exit(fail ? 1 : 0);
})().catch(e => { console.error(e); process.exit(1); });
