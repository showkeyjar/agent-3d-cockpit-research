// v0.9.66 · 3D 方法地图回归：思维工具 × 阶段、真实会话同源、零侧栏文字面板、
// 机位不变量、心跳、旧视图与 brief 视图不受影响。
const { chromium } = require('C:/Users/smith/WorkBuddy/2026-11-03-19-18-08/agent-3d-cockpit/node_modules/playwright-core');
const { resolveChromePath } = require('D:/code/ai/agent-3d-cockpit-research/prototype/chrome_helper.js');

const BASE = 'http://127.0.0.1:8770';
const SPACE = BASE + '/?stream=auto&tail=6&tools=2&space=1';
let pass = 0, fail = 0;
function ok(name, cond, extra){
  if (cond){ pass++; console.log('PASS ' + name); }
  else { fail++; console.log('FAIL ' + name + (extra ? ' :: ' + extra : '')); }
}
async function waitRuns(page, timeoutMs){
  const t0 = Date.now();
  while (Date.now() - t0 < timeoutMs){
    const n = await page.evaluate(() => window.__cockpitReplay ? window.__cockpitReplay.state.runs.length : 0);
    if (n > 0) return n;
    await page.waitForTimeout(400);
  }
  return 0;
}

(async () => {
  const b = await chromium.launch({ executablePath: resolveChromePath(), headless: true, args:['--no-sandbox','--disable-gpu'] });
  const p = await b.newPage({ viewport: { width: 1440, height: 900 } });
  const errs = [];
  p.on('pageerror', e => errs.push(e.message));
  const map = await (await fetch(BASE + '/api/method-map/auto?tail=6')).json();
  ok('后端方法地图可用', map.ok === true && map.schema === 'agent-3d-cockpit/method-map@1'
     && Array.isArray(map.stages) && map.stages.length > 0);

  await p.goto(SPACE, { waitUntil: 'domcontentloaded' });
  await p.waitForFunction(() => window.__cockpitMethod && window.__cockpitMethod.stages > 0, null, { timeout: 15000 });

  // 1) 零可见文字：满屏只留 3D 图形与一个静默联动点
  const text = (await p.evaluate(() => document.body.innerText)).trim();
  ok('零可见文字', text === '', JSON.stringify(text.slice(0, 120)));
  const hidden = await p.evaluate(() => {
    const ids = ['headbar','tmPanel','replayPanel','progressHud','cameraHud','loader',
                 'inputBar','legend','nowBar','briefView','proofBar','cardContainer'];
    return ids.map(id => { const e = document.getElementById(id); return [id, e ? getComputedStyle(e).display : 'missing']; });
  });
  ok('文字面板全隐藏', hidden.every(([,d]) => d === 'none'), JSON.stringify(hidden));

  // 2) 3D canvas 可见 + 静默联动点
  const vis = await p.evaluate(() => ({
    scene: getComputedStyle(document.getElementById('scene')).visibility,
    dot: getComputedStyle(document.getElementById('spaceDot')).display,
    bodyClass: document.body.className,
  }));
  ok('3D 主舞台可见', vis.scene !== 'hidden' && vis.dot === 'block' && vis.bodyClass.includes('space-mode'), JSON.stringify(vis));

  // 3) 阶段与思维工具与后端逐项同源（不编造、不重算）
  const st = await p.evaluate(() => ({
    method: window.__cockpitMethod,
    labels: window.__cockpit.spaceLabels || [],
    anchor: window.__cockpit.camAnchorYaw,
    runs: window.__cockpitReplay.state.runs.length,
  }));
  ok('真实流已载入', st.runs > 0, String(st.runs));
  ok('阶段顺序与后端一致', JSON.stringify(st.method.stageNames) === JSON.stringify(map.stages.map(s => s.name)),
     JSON.stringify(st.method.stageNames));
  ok('阶段数/当前阶段与后端一致', st.method.stages === map.stages.length && st.method.activeStage === map.activeStage,
     JSON.stringify([st.method.stages, st.method.activeStage, map.stages.length, map.activeStage]));
  ok('当前思维工具与后端一致', JSON.stringify(st.method.activeTools) === JSON.stringify(map.activeTools),
     JSON.stringify([st.method.activeTools, map.activeTools]));
  ok('未选之路数与真实决策同源', st.method.branches === map.stats.roadsNotTaken && map.stats.roadsNotTaken > 0,
     st.method.branches + ' vs ' + map.stats.roadsNotTaken);
  ok('机位仍守轨道不变量', Math.abs(st.anchor + Math.PI/2) < 1e-6, String(st.anchor));

  // 4) v0.9.76 · 3D 路牌 = 阶段名 + 视野起点/此刻两块方向锚点；层次靠台阶/立柱/箭头
  const need = map.stages.map(s => s.name).concat(['视野起点', '此刻']);
  ok('3D 主干路牌与阶段/方向锚点同源', need.every(x => st.labels.includes(x))
     && st.labels.length === need.length,
     JSON.stringify(st.labels));
  const spotLabels = new Set((map.blindSpots || []).map(b => b.label));
  ok('3D 路牌已降噪（无工具/盲点/未选之路标签）',
     st.labels.every(l => need.includes(l)) && !st.labels.some(l => spotLabels.has(l) || l === '未选之路'),
     JSON.stringify(st.labels));
  const gateWant = map.stages.findIndex(s => s.inView !== false) > 0 ? 1 : 0;
  ok('3D 层次与方向结构齐备（台阶/立柱/箭头/视野门槛）',
     st.method.structure && st.method.structure.steps === map.stages.length - 1
     && st.method.structure.arrows === map.stages.length - 1
     && st.method.structure.posts === map.stages.length
     && st.method.structure.gates === gateWant,
     JSON.stringify(st.method.structure));

  // 5) 持续跟随心跳：轮询计数递增，无变化时不重绘
  const t0 = st.method.ticks || 0, u0 = st.method.updates || 0;
  await p.waitForTimeout(2000);
  const st2 = await p.evaluate(() => window.__cockpitMethod);
  ok('持续跟随心跳有效', (st2.ticks || 0) > t0, JSON.stringify([t0, st2.ticks]));
  ok('无变化不重绘', (st2.updates || 0) === u0, JSON.stringify([u0, st2.updates]));

  // 6) v0.9.67 · 默认主视图（无 space 参数）3D 已是同一阶段 × 工具谱系，
  //    ?method=0 可回退旧 Q/T/A 事件球带；思考地图侧栏与零文字模式分离。
  await p.goto(BASE + '/?stream=auto&tail=6&tools=2&map=1', { waitUntil: 'domcontentloaded' });
  for (let i = 0; i < 40; i++){
    const ready = await p.evaluate(() => window.__cockpitMethod && window.__cockpitMethod.stages > 0
      && document.getElementById('tmPanel').classList.contains('show'));
    if (ready) break;
    await p.waitForTimeout(400);
  }
  const main = await p.evaluate(() => ({
    method: window.__cockpitMethod,
    labels: window.__cockpit.spaceLabels || [],
    tm: getComputedStyle(document.getElementById('tmPanel')).display,
    space: getComputedStyle(document.getElementById('spaceDot')).display,
    anchor: window.__cockpit.camAnchorYaw,
  }));
  ok('默认主视图已是阶段 × 工具谱系', main.method.stages === map.stages.length
     && JSON.stringify(main.method.stageNames) === JSON.stringify(map.stages.map(s => s.name)),
     JSON.stringify(main.method.stageNames));
  ok('默认主视图 3D 路牌同源', need.every(x => main.labels.includes(x))
     && main.labels.every(l => need.includes(l)), JSON.stringify(main.labels));
  ok('思考地图侧栏与零文字模式分离', main.tm === 'flex' && main.space === 'none',
     JSON.stringify([main.tm, main.space]));
  ok('默认主视图仍守轨道不变量', Math.abs(main.anchor + Math.PI/2) < 1e-6, String(main.anchor));

  await p.goto(BASE + '/?stream=auto&tail=6&tools=2&map=1&method=0', { waitUntil: 'domcontentloaded' });
  await waitRuns(p, 25000);   // 当前会话 jsonl 已 29MB，后端全量读取约 5s/次
  const legacy3d = await p.evaluate(() => ({
    runs: window.__cockpitReplay ? window.__cockpitReplay.state.runs.length : 0,
    method: window.__cockpitMethod,
    labels: window.__cockpit.spaceLabels || [],
  }));
  ok('method=0 回退旧事件球带', legacy3d.runs > 0 && !legacy3d.method && legacy3d.labels.length === 0,
     JSON.stringify(legacy3d));

  // 7) 旧视图与 brief 视图不受影响
  await p.goto(BASE + '/?stream=auto&map=1&tail=6&tools=2&brief=0', { waitUntil: 'domcontentloaded' });
  for (let i = 0; i < 60; i++){
    const disp = await p.evaluate(() => getComputedStyle(document.getElementById('tmPanel')).display);
    if (disp === 'flex') break;
    await p.waitForTimeout(400);
  }
  const legacy = await p.evaluate(() => ({
    headbar: getComputedStyle(document.getElementById('headbar')).display,
    tm: getComputedStyle(document.getElementById('tmPanel')).display,
    space: getComputedStyle(document.getElementById('spaceDot')).display,
  }));
  ok('旧视图不受影响', legacy.headbar !== 'none' && legacy.tm === 'flex' && legacy.space === 'none', JSON.stringify(legacy));

  await p.goto(BASE + '/?stream=auto&map=1&tail=6&tools=2&brief=1', { waitUntil: 'domcontentloaded' });
  await p.waitForTimeout(1200);
  const briefOk = await p.evaluate(() => getComputedStyle(document.getElementById('briefView')).display !== 'none');
  ok('brief 视图保留', briefOk);

  // 8) v0.9.68/69 · 方法地图交互：点一下看证据、再点/点×/点空白收起；零快捷键与按钮阵列
  await p.goto(BASE + '/?stream=auto', { waitUntil: 'domcontentloaded' });
  await p.waitForFunction(() => window.__cockpitMethod && window.__cockpitMethod.stages > 0
    && document.getElementById('tmPanel').classList.contains('show'), null, { timeout: 15000 });
  await p.waitForTimeout(1200);
  const ix = await p.evaluate(() => ({
    tmRight: document.getElementById('tmPanel').getBoundingClientRect().right,
    pts: window.__cockpit.methodPickPoints,
    pickables: window.__cockpitMethod.pickables,
    mode: document.body.className,
    hint: document.getElementById('mmHint').innerText,
    hintShown: getComputedStyle(document.getElementById('mmHint')).display === 'block',
    chromeHidden: ['progressHud','cameraHud','emptyState','replayDropBtn'].every(id => {
      const e = document.getElementById(id); return !e || getComputedStyle(e).display === 'none';
    }),
    oldButtonsHidden: ['histBtn','timelineBtn','decisionBtn','modelBtn','dock3dBtn'].every(id =>
      getComputedStyle(document.getElementById(id)).display === 'none'),
  }));
  ok('最简 URL 无需 map=1 即出决策轨迹', ix.mode === 'method-mode'
     && ix.tmRight > 0 && ix.chromeHidden && ix.oldButtonsHidden,
     JSON.stringify({ mode: ix.mode, chromeHidden: ix.chromeHidden, oldButtonsHidden: ix.oldButtonsHidden }));
  ok('一行极简引导', ix.hintShown && /点阶段看证据/.test(ix.hint) && /拖动转视角/.test(ix.hint),
     JSON.stringify([ix.hintShown, ix.hint]));
  ok('3D 图元只有阶段站台且未被侧栏遮挡', ix.pickables === map.stages.length
     && ix.pts.length === ix.pickables
     && ix.pts.every(x => x.x > ix.tmRight + 10 && x.x < 1430 && x.y > 60 && x.y < 840),
     JSON.stringify({ tmRight: ix.tmRight, pickables: ix.pickables,
       bad: ix.pts.filter(x => x.x <= ix.tmRight + 10 || x.x >= 1430).slice(0, 4) }));
  const stagePt = ix.pts.find(x => x.type === 'stage');
  await p.mouse.click(stagePt.x, stagePt.y);
  await p.waitForTimeout(250);
  const d1 = await p.evaluate(() => ({
    show: document.getElementById('mmDetail').classList.contains('show'),
    title: document.getElementById('mmTitle').textContent,
    body: document.getElementById('mmBody').innerText,
    selected: window.__cockpitMethod.selected,
  }));
  ok('点阶段站台展开真实证据卡', d1.show && d1.title === stagePt.label
     && /真实第/.test(d1.body) && d1.selected === stagePt.label, JSON.stringify(d1).slice(0, 220));
  ok('详情卡零按钮与快捷键提示', await p.evaluate(() =>
    document.querySelectorAll('#mmDetail button').length === 0
    && !document.querySelector('#mmDetail .mm-df')));
  ok('方法模式全程零可见按钮', await p.evaluate(() =>
    [...document.querySelectorAll('button')].filter(e => {
      const r = e.getBoundingClientRect(), s = getComputedStyle(e);
      return r.width > 0 && r.height > 0 && s.display !== 'none' && s.visibility !== 'hidden';
    }).length === 0));
  ok('引导点过一次即隐去', await p.evaluate(() =>
    document.getElementById('mmHint').classList.contains('seen')));

  await p.mouse.click(700, 120);   // 点空白收起
  await p.waitForTimeout(200);
  ok('点空白收起详情卡', !(await p.evaluate(() => document.getElementById('mmDetail').classList.contains('show'))));

  await p.mouse.click(stagePt.x, stagePt.y);
  await p.waitForTimeout(200);
  await p.mouse.click(stagePt.x, stagePt.y);
  await p.waitForTimeout(200);
  ok('再点同一图元收起', !(await p.evaluate(() => document.getElementById('mmDetail').classList.contains('show'))));

  // v0.9.74 · 工具谱系与未选之路已移入 2D 思维纲领，点击同样展开同源证据卡
  await p.locator('#mmOutline .mo-chip[data-mo="tool"]').first().click();
  await p.waitForTimeout(200);
  const d2 = await p.evaluate(() => ({
    show: document.getElementById('mmDetail').classList.contains('show'),
    title: document.getElementById('mmTitle').textContent,
    body: document.getElementById('mmBody').innerText,
  }));
  ok('2D 点思维工具展开证据轮次', d2.show && /证据轮次/.test(d2.body)
     && /证据来源/.test(d2.body), JSON.stringify(d2).slice(0, 220));

  await p.mouse.click(700, 120);   // 点空白收起
  await p.waitForTimeout(200);
  ok('点空白收起详情卡', !(await p.evaluate(() => document.getElementById('mmDetail').classList.contains('show'))));

  await p.locator('#mmOutline .mo-chip.not').first().click();
  await p.waitForTimeout(200);
  const d3 = await p.evaluate(() => ({
    show: document.getElementById('mmDetail').classList.contains('show'),
    title: document.getElementById('mmTitle').textContent,
    body: document.getElementById('mmBody').innerText,
  }));
  ok('2D 点未选之路看到当时问题与最终选择', d3.show && /未选之路 ×\d+/.test(d3.title)
     && /当时的问题/.test(d3.body) && /最终选了/.test(d3.body), JSON.stringify(d3).slice(0, 260));

  // 9) v0.9.70 · 3D 场景内互动：hover 点亮、点选阶段聚焦、拖拽视角不被重绘弹回、双击空白回全景
  await p.mouse.click(700, 120);
  await p.mouse.move(700, 120);
  await p.waitForTimeout(200);
  const vs0 = await p.evaluate(() => window.__cockpit.methodVisualState);
  const baseOpacity = vs0.orbs.map(o => o.opacity);
  const restored = (orbs) => orbs.length === baseOpacity.length
    && orbs.every((o, k) => o.scale === 1 && Math.abs(o.opacity - baseOpacity[k]) < 0.01);
  ok('默认全景无淡化', vs0.orbs.length === ix.pickables && restored(vs0.orbs),
     JSON.stringify(vs0.orbs.slice(0, 3)));

  const hp = ix.pts.find(x => x.type === 'stage' && x.label === '归因');
  await p.mouse.move(hp.x, hp.y);
  await p.waitForTimeout(150);
  const vh = await p.evaluate(() => ({ v: window.__cockpit.methodVisualState, m: window.__cockpitMethod }));
  ok('hover 点亮同阶段并淡化其余', vh.m.hover === hp.label && vh.m.focusStage === 0
     && vh.v.orbs.some((o, k) => o.stage === 0 && o.scale > 1.1 && Math.abs(o.opacity - baseOpacity[k]) < 0.01)
     && vh.v.orbs.every((o, k) => o.stage === 0 || o.opacity < baseOpacity[k] * 0.5),
     JSON.stringify({ hover: vh.m.hover, focus: vh.m.focusStage, orbs: vh.v.orbs.slice(0, 4) }));

  await p.mouse.move(700, 120);
  await p.waitForTimeout(150);
  const vhOff = await p.evaluate(() => ({ v: window.__cockpit.methodVisualState, m: window.__cockpitMethod }));
  ok('鼠标移开恢复全景', vhOff.m.hover === null && vhOff.m.focusStage === -1
     && restored(vhOff.v.orbs));

  await p.mouse.click(hp.x, hp.y);
  await p.waitForTimeout(200);
  const vsSel = await p.evaluate(() => ({ v: window.__cockpit.methodVisualState, m: window.__cockpitMethod }));
  ok('点选在 3D 内聚焦该阶段', vsSel.m.focusStage === 0
     && vsSel.v.orbs.some(o => o.stage === 0 && o.scale >= 1.44)
     && vsSel.v.orbs.every((o, k) => o.stage === 0 || o.opacity < baseOpacity[k] * 0.5),
     JSON.stringify({ focus: vsSel.m.focusStage, orbs: vsSel.v.orbs.slice(0, 4) }));

  await p.mouse.move(900, 450);
  await p.mouse.down();
  await p.mouse.move(820, 450, { steps: 6 });
  await p.mouse.up();
  await p.waitForTimeout(300);
  const yaw1 = await p.evaluate(() => window.__cockpit.methodVisualState.yaw);
  await p.waitForTimeout(2000);
  const yaw2 = await p.evaluate(() => window.__cockpit.methodVisualState.yaw);
  ok('拖拽视角不被重绘弹回', Math.abs(yaw1 + Math.PI/2) > 0.05 && Math.abs(yaw2 - yaw1) < 0.05,
     JSON.stringify([yaw1, yaw2]));

  await p.mouse.dblclick(700, 120);
  await p.waitForTimeout(250);
  const vr = await p.evaluate(() => ({ v: window.__cockpit.methodVisualState, m: window.__cockpitMethod }));
  ok('双击空白回全景', vr.m.viewReset >= 1 && vr.m.selected === null
     && Math.abs(vr.v.yaw + Math.PI/2) < 0.05 && restored(vr.v.orbs),
     JSON.stringify({ reset: vr.m.viewReset, yaw: vr.v.yaw }));

  ok('无页面异常', errs.length === 0, JSON.stringify(errs));
  await b.close();
  console.log(`\nRESULT ${pass}/${pass + fail} passed`);
  process.exit(fail ? 1 : 0);
})().catch(e => { console.error(e); process.exit(1); });
