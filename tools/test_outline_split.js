// v0.9.74/75 · 载体分工回归：2D 思维纲领承载阶段×工具/未选之路/易忽略环节，
// 3D 只留干净主干（阶段站台 + 阶段名 + 视野起点绿线 + 当前绿环），全程零按钮；
// 双向联动、同源可点、拖拽不回归。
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
  const b = await chromium.launch({ executablePath: resolveChromePath(), headless: true, args:['--no-sandbox','--disable-gpu'] });
  const p = await b.newPage({ viewport: { width: 1440, height: 900 } });
  const errs = [];
  p.on('pageerror', e => errs.push(e.message));
  await p.goto(BASE + '/?stream=auto', { waitUntil: 'domcontentloaded' });
  await p.waitForFunction(() => window.__cockpitMethod && window.__cockpitMethod.stages > 0
    && document.querySelectorAll('#mmOutline .mo-stage').length > 0, null, { timeout: 15000 });
  await p.waitForTimeout(500);

  // 1) 2D 纲领区承载全部思维纲领语义，且与后端逐项同源
  const twoD = await p.evaluate(() => {
    const box = document.getElementById('mmOutline');
    return {
      display: getComputedStyle(box).display,
      stages: [...box.querySelectorAll('.mo-stage')].map(x => x.querySelector('.mo-st span:nth-child(2)').textContent),
      toolChips: box.querySelectorAll('.mo-chip:not(.not)').length,
      notChips: box.querySelectorAll('.mo-chip.not').length,
      spots: [...box.querySelectorAll('.mo-spot')].map(x => x.textContent),
      noteHidden: getComputedStyle(document.getElementById('tmNote')).display === 'none',
    };
  });
  ok('2D 纲领区可见且决策轨迹说明已收起', twoD.display === 'block' && twoD.noteHidden,
     JSON.stringify([twoD.display, twoD.noteHidden]));
  ok('2D 阶段与后端逐项同源', JSON.stringify(twoD.stages) === JSON.stringify(api.stages.map(s => s.name)),
     JSON.stringify(twoD.stages));
  ok('2D 工具谱系与后端同源', twoD.toolChips === api.stages.reduce((n, s) =>
     n + (s.tools || []).filter(t => (s.primaryTools || []).includes(t.name)).slice(0,4).length, 0),
     String(twoD.toolChips));
  ok('2D 未选之路汇总与后端同源', twoD.notChips === api.stages.filter(s => (s.crossroads || []).length).length,
     String(twoD.notChips));
  ok('2D 易忽略环节与后端逐项同源', twoD.spots.length === (api.blindSpots || []).length
     && api.blindSpots.every(x => twoD.spots.some(t => t.includes(x.label + ' · ' + x.title))),
     JSON.stringify(twoD.spots));

  // 2) 3D 降噪：只留主干路径，不叠 6 类语义
  const threeD = await p.evaluate(() => ({
    m: window.__cockpitMethod,
    pts: window.__cockpit.methodPickPoints,
    labels: window.__cockpit.spaceLabels || [],
  }));
  const stageNames = new Set(api.stages.map(s => s.name));
  const spotLabels = new Set((api.blindSpots || []).map(b => b.label));
  const anchors = new Set(['视野起点', '此刻']);
  const extra = threeD.labels.filter(l => !anchors.has(l)
    && (!stageNames.has(l) || spotLabels.has(l)));
  ok('3D 可点图元只剩阶段站台', threeD.m.pickables === api.stages.length
     && threeD.pts.length === threeD.m.pickables
     && threeD.pts.every(x => x.type === 'stage'),
     JSON.stringify({ pickables: threeD.m.pickables, types: [...new Set(threeD.pts.map(x => x.type))] }));
  ok('3D 路牌只有阶段名 + 两块方向锚点', extra.length === 0
     && threeD.labels.length === api.stages.length + 2
     && [...anchors].every(a => threeD.labels.includes(a)),
     JSON.stringify({ extra, labels: threeD.labels }));
  const gateWant = api.stages.findIndex(s => s.inView !== false) > 0 ? 1 : 0;
  ok('3D 台阶/立柱/方向箭头/视野门槛齐备', threeD.m.structure
     && threeD.m.structure.steps === api.stages.length - 1
     && threeD.m.structure.arrows === api.stages.length - 1
     && threeD.m.structure.posts === api.stages.length
     && threeD.m.structure.gates === gateWant,
     JSON.stringify(threeD.m.structure));
  ok('方法模式零可见按钮', await p.evaluate(() =>
    [...document.querySelectorAll('button')].filter(e => {
      const r = e.getBoundingClientRect(), s = getComputedStyle(e);
      return r.width > 0 && r.height > 0 && s.display !== 'none' && s.visibility !== 'hidden';
    }).length === 0));
  ok('3D 站台全部落在侧栏右侧可见可点区', threeD.pts.every(x =>
     x.x > 456 && x.x < 1430 && x.y > 60 && x.y < 840),
     JSON.stringify(threeD.pts.map(x => [x.label, Math.round(x.x), Math.round(x.y)])));

  // 3) 点 2D 盲点 chip → 琥珀真实证据卡 + 联动 3D 所属阶段聚焦
  const b0 = api.blindSpots[0];
  await p.locator('#mmOutline .mo-spot').first().click();
  await p.waitForTimeout(220);
  const bd = await p.evaluate(() => ({
    show: document.getElementById('mmDetail').classList.contains('show'),
    hot: document.getElementById('mmTag').classList.contains('hot'),
    title: document.getElementById('mmTitle').textContent,
    body: document.getElementById('mmBody').innerText,
    v: window.__cockpit.methodVisualState,
  }));
  ok('2D 盲点展开真实证据并联动 3D 阶段',
     bd.show && bd.hot && bd.title === b0.label
     && bd.body.includes(esc(b0.hint)) && bd.body.includes(esc(b0.evidence))
     && bd.v.orbs.some(o => o.stage === Math.max(0, Math.min(api.stages.length-1, b0.stageIndex-1)) && o.scale > 1.1),
     JSON.stringify({ title: bd.title, body: bd.body.slice(0, 160) }));
  await p.mouse.click(700, 120);   // 点空白收起（零关闭按钮）

  // 4) 点 2D 工具 chip → 证据轮次 / 主辅信号 / 出现阶段
  const si = api.stages.findIndex(s => (s.tools || []).some(t =>
    (s.primaryTools || []).includes(t.name) && (t.evidenceSeqs || []).length));
  const tool = api.stages[si].tools.find(t =>
    (api.stages[si].primaryTools || []).includes(t.name) && (t.evidenceSeqs || []).length);
  await p.locator('#mmOutline .mo-chip[data-mo="tool"]').nth(
    api.stages.slice(0, si).reduce((n, s) => n + (s.tools || []).filter(t =>
      (s.primaryTools || []).includes(t.name)).slice(0,4).length, 0)
  ).click();
  await p.waitForTimeout(200);
  const td = await p.evaluate(() => ({
    show: document.getElementById('mmDetail').classList.contains('show'),
    title: document.getElementById('mmTitle').textContent,
    body: document.getElementById('mmBody').innerText,
  }));
  ok('2D 工具 chip 展开证据轮次与真实来源', td.show && td.title === tool.name
     && /证据轮次/.test(td.body) && /证据来源/.test(td.body),
     JSON.stringify(td).slice(0, 220));
  await p.mouse.click(700, 120);   // 点空白收起（零关闭按钮）

  // 5) 点 2D「未选 ×N」→ 该阶段全部放弃的路 + 当时问题 + 最终选择
  await p.locator('#mmOutline .mo-chip.not').first().click();
  await p.waitForTimeout(200);
  const nd = await p.evaluate(() => ({
    show: document.getElementById('mmDetail').classList.contains('show'),
    title: document.getElementById('mmTitle').textContent,
    body: document.getElementById('mmBody').innerText,
  }));
  const nCount = Number((nd.title.match(/×(\d+)/) || [])[1] || 0);
  const shown = (nd.body.match(/放弃的路：/g) || []).length;
  ok('2D 未选之路展开当时问题与最终选择', nd.show && /未选之路 ×\d+/.test(nd.title)
     && nCount > 0 && shown === nCount
     && /当时的问题/.test(nd.body) && /最终选了/.test(nd.body),
     JSON.stringify({ title: nd.title, shown, nCount, body: nd.body.slice(0, 160) }));
  await p.mouse.click(700, 120);   // 点空白收起（零关闭按钮）

  // 6) 点 2D 阶段行 + 点 3D 阶段站台：双向都展开同源证据
  await p.locator('#mmOutline .mo-stage').first().click();
  await p.waitForTimeout(200);
  const sd = await p.evaluate(() => ({
    show: document.getElementById('mmDetail').classList.contains('show'),
    title: document.getElementById('mmTitle').textContent,
    body: document.getElementById('mmBody').innerText,
  }));
  ok('2D 阶段行展开真实轮次与工具证据', sd.show && sd.title === api.stages[0].name
     && /真实第/.test(sd.body) && /实际用到的思维工具/.test(sd.body),
     JSON.stringify(sd).slice(0, 220));
  await p.mouse.click(700, 120);   // 点空白收起（零关闭按钮）

  const pt = threeD.pts[0];
  await p.mouse.click(pt.x, pt.y);
  await p.waitForTimeout(200);
  const d3 = await p.evaluate(() => ({
    show: document.getElementById('mmDetail').classList.contains('show'),
    title: document.getElementById('mmTitle').textContent,
  }));
  ok('3D 阶段站台仍可点开同一证据卡', d3.show && d3.title === pt.label, JSON.stringify(d3));

  ok('无页面异常', errs.length === 0, JSON.stringify(errs));
  await b.close();
  console.log(`\nRESULT ${pass}/${pass + fail} passed`);
  process.exit(fail ? 1 : 0);
})().catch(e => { console.error(e); process.exit(1); });
