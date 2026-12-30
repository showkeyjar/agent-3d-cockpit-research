// v0.9.77 · 默认纯 2D 思维纲领 + 3D 按需回放回归：
// 常驻窗口默认零 3D 画布/零按钮，2D 纲领与后端同源且一眼扫完；
// 一处文字链接进出 3D 空间回放，3D 主干层次/方向/拖拽不回归。
const { chromium } = require('C:/Users/smith/WorkBuddy/2026-11-03-19-18-08/agent-3d-cockpit/node_modules/playwright-core');
const { resolveChromePath } = require('D:/code/ai/agent-3d-cockpit-research/prototype/chrome_helper.js');

const BASE = 'http://127.0.0.1:8770';
const OUTLINE = BASE + '/?stream=auto&outline=1&standalone=1';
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

  await p.goto(OUTLINE + '&reopen=' + Date.now(), { waitUntil: 'domcontentloaded' });
  await p.waitForFunction(() => window.__cockpitMethod && window.__cockpitMethod.outlineOnly
    && window.__cockpitMethod.stages > 0
    && document.getElementById('tmPanel').classList.contains('show')
    && document.getElementById('tmPanel').getBoundingClientRect().height > 0,
    null, { timeout: 30000 });
  await p.waitForTimeout(500);

  const init = await p.evaluate(() => ({
    body: document.body.className,
    scene: getComputedStyle(document.getElementById('scene')).display,
    buttons: [...document.querySelectorAll('button')].filter(e => {
      const r = e.getBoundingClientRect(), s = getComputedStyle(e);
      return r.width > 0 && r.height > 0 && s.display !== 'none' && s.visibility !== 'hidden';
    }).length,
    links: [...document.querySelectorAll('a')].filter(e => {
      const r = e.getBoundingClientRect(), s = getComputedStyle(e);
      return r.width > 0 && r.height > 0 && s.display !== 'none' && s.visibility !== 'hidden';
    }).map(e => ({ id: e.id, text: e.textContent, href: e.getAttribute('href') })),
    m: window.__cockpitMethod,
    hint: getComputedStyle(document.getElementById('mmHint')).display,
    stages: [...document.querySelectorAll('#mmOutline .mo-stage')].map(x => ({
      name: x.querySelector('.mo-st span:nth-child(2)').textContent,
      top: Math.round(x.getBoundingClientRect().top),
      bottom: Math.round(x.getBoundingClientRect().bottom),
    })),
    spots: [...document.querySelectorAll('#mmOutline .mo-spot')].map(x => x.textContent),
    toolChips: document.querySelectorAll('#mmOutline .mo-chip:not(.not)').length,
    notChips: document.querySelectorAll('#mmOutline .mo-chip.not').length,
  }));

  ok('默认纯 2D：画布隐藏、零按钮、零 3D 拖拽提示',
     init.body.includes('outline-mode') && init.scene === 'none'
     && init.buttons === 0 && init.hint === 'none',
     JSON.stringify([init.body, init.scene, init.buttons, init.hint]));
  ok('纯 2D 投影契约：outlineOnly、零 3D 图元与路牌',
     init.m.outlineOnly === true && init.m.pickables === 0 && init.m.labels.length === 0,
     JSON.stringify([init.m.outlineOnly, init.m.pickables, init.m.labels.length]));
  ok('2D 阶段与后端逐项同源',
     JSON.stringify(init.stages.map(s => s.name)) === JSON.stringify(api.stages.map(s => s.name)),
     JSON.stringify(init.stages.map(s => s.name)));
  ok('2D 工具/未选之路/盲点数量与后端同源',
     init.toolChips === api.stages.reduce((n, s) =>
       n + (s.tools || []).filter(t => (s.primaryTools || []).includes(t.name)).slice(0, 4).length, 0)
     && init.notChips === api.stages.filter(s => (s.crossroads || []).length > 0).length
     && init.spots.length === (api.blindSpots || []).length,
     JSON.stringify([init.toolChips, init.notChips, init.spots.length]));
  ok('全部阶段一眼扫完（无需滚动）',
     init.stages.length > 0 && init.stages.every(s => s.top > 0 && s.bottom < 900),
     JSON.stringify(init.stages.map(s => [s.name, s.top, s.bottom])));
  ok('仅一处文字入口「空间回放 ↗」，零按钮阵列',
     init.links.length === 1 && init.links[0].id === 'viewSwitch'
     && init.links[0].text.includes('空间回放') && init.links[0].href.includes('map=1'),
     JSON.stringify(init.links));

  // 2D 行点击展开真实证据 + 点空白收起
  await p.locator('#mmOutline .mo-stage').first().click();
  await p.waitForTimeout(180);
  const d1 = await p.evaluate(() => ({
    show: document.getElementById('mmDetail').classList.contains('show'),
    title: document.getElementById('mmTitle').textContent,
    body: document.getElementById('mmBody').innerText,
  }));
  ok('点 2D 阶段行展开真实证据卡',
     d1.show && d1.title === api.stages[0].name && /第\s*\d+/.test(d1.body),
     JSON.stringify(d1).slice(0, 220));
  await p.mouse.click(60, 400);
  await p.waitForTimeout(150);
  ok('点空白收起证据卡', !(await p.evaluate(() =>
     document.getElementById('mmDetail').classList.contains('show'))));

  if (init.notChips > 0){
    await p.locator('#mmOutline .mo-chip.not').first().click();
    await p.waitForTimeout(180);
    const d2 = await p.evaluate(() => ({
      show: document.getElementById('mmDetail').classList.contains('show'),
      body: document.getElementById('mmBody').innerText,
    }));
    ok('点「未选 ×N」看到当时问题与最终选择',
       d2.show && /当时的问题/.test(d2.body) && /最终选了/.test(d2.body),
       JSON.stringify(d2).slice(0, 220));
    await p.mouse.click(60, 400);
    await p.waitForTimeout(120);
  } else {
    ok('点「未选 ×N」看到当时问题与最终选择', true, '本会话无未选之路，跳过');
  }

  // 轮询心跳：ticks 增长、无变化不重绘
  const t0 = await p.evaluate(() => ({ ticks: window.__cockpitMethod.ticks,
    updates: window.__cockpitMethod.updates, lastSync: window.__cockpitMethod.lastSync }));
  await p.waitForFunction(t => window.__cockpitMethod && window.__cockpitMethod.ticks > t,
                          t0.ticks, { timeout: 12000 });
  const t1 = await p.evaluate(() => ({ ticks: window.__cockpitMethod.ticks,
    updates: window.__cockpitMethod.updates, lastSync: window.__cockpitMethod.lastSync }));
  ok('纯 2D 保持 1.5s 心跳且更新数不超过轮询数',
     t1.ticks > t0.ticks && t1.lastSync > t0.lastSync && t1.updates <= t1.ticks,
     JSON.stringify([t0, t1]));

  // 按需切入 3D 空间回放
  await p.click('#viewSwitch');
  await p.waitForFunction(() => window.__cockpitMethod && !window.__cockpitMethod.outlineOnly
    && window.__cockpitMethod.stages > 0, null, { timeout: 30000 });
  await p.waitForTimeout(500);
  const replay = await p.evaluate(() => ({
    body: document.body.className,
    scene: getComputedStyle(document.getElementById('scene')).display,
    m: window.__cockpitMethod,
    sw: document.getElementById('viewSwitch').textContent,
    buttons: [...document.querySelectorAll('button')].filter(e => {
      const r = e.getBoundingClientRect(), s = getComputedStyle(e);
      return r.width > 0 && r.height > 0 && s.display !== 'none' && s.visibility !== 'hidden';
    }).length,
  }));
  ok('点「空间回放 ↗」进入 3D 主干，按钮仍为 0',
     !replay.body.includes('outline-mode') && replay.scene !== 'none'
     && replay.m.pickables === api.stages.length && replay.buttons === 0,
     JSON.stringify([replay.body, replay.scene, replay.m.pickables, replay.buttons]));
  ok('3D 主干层次与方向不变量（台阶/立柱/箭头/门槛）',
     replay.m.structure && replay.m.structure.steps > 0 && replay.m.structure.posts > 0
     && replay.m.structure.arrows > 0 && replay.m.structure.gates > 0,
     JSON.stringify(replay.m.structure));
  const anchors = new Set(['视野起点', '此刻']);
  const stageNames = new Set(api.stages.map(s => s.name));
  ok('3D 路牌只有阶段名 + 视野起点/此刻两块极短路牌',
     api.stages.every(s => replay.m.labels.includes(s.name))
     && replay.m.labels.every(l => stageNames.has(l) || anchors.has(l)),
     JSON.stringify(replay.m.labels));
  const v0 = await p.evaluate(() => window.__cockpit.methodVisualState.orbitYaw);
  await p.mouse.move(1000, 450);
  await p.mouse.down();
  await p.mouse.move(820, 380, { steps: 8 });
  await p.mouse.up();
  await p.waitForTimeout(450);
  const v1 = await p.evaluate(() => window.__cockpit.methodVisualState.orbitYaw);
  ok('3D 回放内拖拽改变环绕视角', Math.abs(v1 - v0) > 0.15,
     JSON.stringify([v0, v1]));

  // 3D → 纯 2D 回切
  ok('3D 视图中入口切为「纯 2D 纲领 ↗」', replay.sw.includes('纯 2D 纲领'), replay.sw);
  await p.click('#viewSwitch');
  await p.waitForFunction(() => window.__cockpitMethod && window.__cockpitMethod.outlineOnly
    && window.__cockpitMethod.stages > 0, null, { timeout: 30000 });
  await p.waitForTimeout(300);
  const back = await p.evaluate(() => ({
    scene: getComputedStyle(document.getElementById('scene')).display,
    outlineOnly: window.__cockpitMethod.outlineOnly,
    stages: document.querySelectorAll('#mmOutline .mo-stage').length,
  }));
  ok('双向切换回纯 2D 纲领', back.outlineOnly === true && back.scene === 'none'
     && back.stages === api.stages.length, JSON.stringify(back));

  ok('全程零页面异常', errs.length === 0, JSON.stringify(errs));
  console.log(`RESULT ${pass} passed, ${fail} failed`);
  await b.close();
  process.exit(fail ? 1 : 0);
})();
