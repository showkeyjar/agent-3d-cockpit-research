// v0.9.64/65 · 3D 空间视图回归：3D 为主、零文字面板、3D 内嵌最少语义锚点、
// 真实流联动、未选之路分叉同源、机位不变量、旧视图与 brief 视图不受影响。
const { chromium } = require('C:/Users/smith/WorkBuddy/2026-11-03-19-18-08/agent-3d-cockpit/node_modules/playwright-core');
const { resolveChromePath } = require('D:/code/ai/agent-3d-cockpit-research/prototype/chrome_helper.js');

const BASE = 'http://127.0.0.1:8770';
const SPACE = BASE + '/?stream=auto&tail=6&tools=2&space=1';
let pass = 0, fail = 0;
function ok(name, cond, extra){
  if (cond){ pass++; console.log('PASS ' + name); }
  else { fail++; console.log('FAIL ' + name + (extra ? ' :: ' + extra : '')); }
}

(async () => {
  const b = await chromium.launch({ executablePath: resolveChromePath(), headless: true, args:['--no-sandbox','--disable-gpu'] });
  const p = await b.newPage({ viewport: { width: 1440, height: 900 } });
  const errs = [];
  p.on('pageerror', e => errs.push(e.message));
  const map = await (await fetch(BASE + '/api/thought-map/auto?tail=6')).json();

  await p.goto(SPACE, { waitUntil: 'domcontentloaded' });
  await p.waitForFunction(() => window.__cockpitSpace && window.__cockpitSpace.branches > 0, null, { timeout: 15000 });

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

  // 3) 真实流联动 + 未选之路分叉同源
  const state = await p.evaluate(() => ({
    runs: window.__cockpitReplay.state.runs.length,
    branches: window.__cockpitSpace.branches,
    anchor: window.__cockpit.camAnchorYaw,
  }));
  ok('真实流节点已上屏', state.runs > 0, JSON.stringify(state));
  // 3D 只画可见意图轮，侧枝取最近 N 个决策按时间对齐，期望值按同一窗口计算
  const intentCount = await p.evaluate(() => window.__cockpitReplay.state.runs.filter(r => r.kind === 'intent').length);
  const expectedNot = (map.decisions || []).slice(-intentCount)
    .reduce((s,d) => s + Math.min(3, (d.options||[]).filter(o => o.chosen === false).length), 0);
  ok('未选之路侧枝与真实决策同源', state.branches === expectedNot && expectedNot > 0,
     state.branches + ' vs ' + expectedNot + ' (window=' + intentCount + ')');
  ok('机位仍守轨道不变量', Math.abs(state.anchor + Math.PI/2) < 1e-6, String(state.anchor));

  // 3b) v0.9.65 · 3D 内嵌最少可读锚点（无侧栏文字面板），「此刻」与真实提问同源
  const labels = await p.evaluate(() => window.__cockpit.spaceLabels || []);
  const need = ['提问', '工具', '回答', '视野起点', '未选之路'];
  ok('3D 语义锚点齐备', need.every(x => labels.includes(x)), JSON.stringify(labels));
  const lastQ = await p.evaluate(() => {
    const rs = window.__cockpitReplay.state.runs;
    const q = rs.slice().reverse().find(r => r.kind === 'intent');
    return q && q.context ? String(q.context).replace(/\s+/g, ' ').slice(0, 12) : '';
  });
  ok('此刻锚点与真实提问同源', labels.some(t => t.startsWith('此刻') && (!lastQ || t.includes(lastQ))),
     JSON.stringify({ labels, lastQ }));

  // 4) 旧视图与 brief 视图不受影响
  await p.goto(BASE + '/?stream=auto&map=1&tail=6&tools=2&brief=0', { waitUntil: 'domcontentloaded' });
  await p.waitForTimeout(1200);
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

  ok('无页面异常', errs.length === 0, JSON.stringify(errs));
  await b.close();
  console.log(`\nRESULT ${pass}/${pass + fail} passed`);
  process.exit(fail ? 1 : 0);
})().catch(e => { console.error(e); process.exit(1); });
