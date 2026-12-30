// v0.9.72/74 · 易忽略环节提醒回归：
// 从真实会话确定性推得的盲点（视野外/无确认推进/重复回来/未选之路）在 2D 思维纲领琥珀突出、
// 点一下展开真实证据并联动 3D 所属阶段，零新按钮、零编造；ICE Pi 推流下不虚构决策类提醒。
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
    chips: [...document.querySelectorAll('#mmOutline .mo-spot')].map(el => {
      const r = el.getBoundingClientRect();
      return { text: el.textContent, x: r.x, y: r.y, w: r.width, h: r.height };
    }),
    tmRight: document.getElementById('tmPanel').getBoundingClientRect().right,
    hint: document.getElementById('mmHint').innerText,
    hintVisible: getComputedStyle(document.getElementById('mmHint')).display !== 'none',
    detailBtns: document.querySelectorAll('#mmDetail button').length,
  }));
  const bp = init.chips;
  ok('2D 思维纲领中盲点数量与后端逐项同源',
     bp.length === spots.length && init.m.blindSpots.length === spots.length
     && bp.every((x, i) => x.text.includes(spots[i].label + ' · ' + spots[i].title)),
     JSON.stringify(bp.map(x => x.text)));
  ok('盲点全部落在 2D 纲领区可见可点',
     bp.length > 0 && bp.every(x => x.w > 0 && x.h > 0 && x.x >= 0 && x.x + x.w <= init.tmRight + 2),
     JSON.stringify(bp.map(x => [x.text, Math.round(x.x), Math.round(x.y)])));
  ok('一行极简引导，详情卡零按钮',
     init.hintVisible && /点阶段看证据/.test(init.hint) && /拖动转视角/.test(init.hint)
     && init.detailBtns === 0, init.hint);
  ok('3D 路牌只有阶段名 + 视野起点/此刻（轮次在 2D 侧栏）',
     init.m.labels.length === api.stages.length + 2
     && api.stages.every(s => init.m.labels.includes(s.name))
     && init.m.labels.includes('视野起点') && init.m.labels.includes('此刻'),
     JSON.stringify(init.m.labels));

  // 每条提醒点击展开真实证据，且琥珀高亮、联动 chip 所属 3D 阶段（自洽，不依赖外部两次快照）
  for (let i = 0; i < bp.length; i++) {
    const chip = p.locator('#mmOutline .mo-spot').nth(i);
    const label = bp[i].text.split(' · ')[0];
    const stageIdx = Number(await chip.getAttribute('data-si'));
    await chip.click();
    await p.waitForTimeout(180);
    const d = await p.evaluate(() => ({
      show: document.getElementById('mmDetail').classList.contains('show'),
      tag: document.getElementById('mmTag').textContent,
      title: document.getElementById('mmTitle').textContent,
      body: document.getElementById('mmBody').innerText,
      hot: document.getElementById('mmTag').classList.contains('hot')
        && document.getElementById('mmTitle').classList.contains('hot'),
      v: window.__cockpit.methodVisualState,
      focusStage: window.__cockpitMethod.focusStage,
    }));
    ok('点「' + label + '」展开真实证据并联动阶段',
       d.show && d.hot && d.tag === '提醒 · 易忽略环节' && d.title === label
       && /证据：/.test(d.body) && /关联阶段：/.test(d.body)
       && d.focusStage === stageIdx
       && d.v.orbs.some(o => o.stage === stageIdx && o.scale > 1.1),
       JSON.stringify({ title: d.title, focus: d.focusStage, stageIdx, body: d.body.slice(0, 140) }));
    await p.mouse.click(700, 120);   // 点空白收起（零关闭按钮）
    await p.waitForTimeout(100);
  }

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
