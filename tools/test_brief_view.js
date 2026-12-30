// v0.9.63 · 一屏「此刻」展示回归：假状态/假入口全清、内容与真实会话逐字同源、
// 判断非复述且不以验收为口径、抽屉/3D 回放可切、旧视图不受影响。
const { chromium } = require('C:/Users/smith/WorkBuddy/2026-11-03-19-18-08/agent-3d-cockpit/node_modules/playwright-core');
const { resolveChromePath } = require('D:/code/ai/agent-3d-cockpit-research/prototype/chrome_helper.js');

const BASE = 'http://127.0.0.1:8770';
const BRIEF = BASE + '/?stream=auto&map=1&tail=6&tools=2&brief=1';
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
  const data = await (await fetch(BASE + '/api/thought-map/auto?tail=6')).json();
  const topics = (data.topics || []).slice().sort((a,b) => a.seq - b.seq);

  await p.goto(BRIEF, { waitUntil: 'domcontentloaded' });
  await p.waitForFunction(() => window.__cockpitBrief && window.__cockpitBrief.state.changed >= 1, null, { timeout: 15000 });

  // 1) 假状态与假入口全清
  const hidden = await p.evaluate(() => {
    const ids = ['headbar','progressHud','cameraHud','loader','inputBar','legend','nowBar','replayPanel','tmPanel'];
    return ids.map(id => { const e = document.getElementById(id); return [id, e ? getComputedStyle(e).display : 'missing']; });
  });
  ok('假状态/假入口全隐藏', hidden.every(([,d]) => d === 'none'), JSON.stringify(hidden));

  // 2) 此刻 = 真实最后一条提问，逐字一致
  const say = await p.textContent('#brSay');
  const last = topics[topics.length - 1];
  ok('此刻与真实提问逐字一致', !!last && say === String(last.text), say + ' vs ' + (last && last.text));

  // 3) 最近变化 3 条与真实 topics 倒数 3 条同源
  const recent = await p.evaluate(() => [...document.querySelectorAll('#brRecent .br-row')].map(r => ({
    seq: r.querySelector('.br-seq').textContent.trim(),
    text: r.querySelector('.br-text').textContent.trim(),
  })));
  const want = topics.slice(-3).reverse();
  ok('最近变化 3 条同源', recent.length === want.length && recent.every((r,i) =>
    r.seq === '#' + want[i].seq && r.text === String(want[i].text)), JSON.stringify(recent));

  // 4) 一句判断：非空、带依据、不以验收为口径、不是选项复述
  const judge = await p.textContent('#brJudge');
  const basis = await p.textContent('#brBasis');
  ok('判断非空且带依据', judge.length > 15 && basis.startsWith('依据：'), judge + ' / ' + basis);
  ok('判断不以验收为口径', !/验收|applicable|真人待验|pending_human|M3/.test(judge), judge);
  ok('判断不是选项复述', !/先修激活|零入参自动取数|P3 统一协议收敛/.test(judge), judge);

  // 5) 可见心跳（活着本身是进展感证据）
  const live = await p.textContent('#brLive');
  ok('可见同步心跳', /跟随 .* · 同步 \d\d:\d\d:\d\d · 轮询 \d+ · 更新 \d+/.test(live), live);

  // 6) 决策链抽屉开合
  await p.click('#brDrawerBtn');
  await p.waitForTimeout(300);
  const opened = await p.evaluate(() => getComputedStyle(document.getElementById('tmPanel')).display);
  await p.click('#brDrawerBtn');
  await p.waitForTimeout(200);
  const closed = await p.evaluate(() => getComputedStyle(document.getElementById('tmPanel')).display);
  ok('决策链抽屉可开合', opened === 'flex' && closed === 'none', opened + ' -> ' + closed);

  // 7) 3D 回放按钮回到完整视图
  await p.click('#br3dBtn');
  await p.waitForURL(/brief=0/);
  await p.waitForTimeout(600);
  const oldView = await p.evaluate(() => ({
    headbar: getComputedStyle(document.getElementById('headbar')).display,
    brief: getComputedStyle(document.getElementById('briefView')).display,
  }));
  ok('3D 回放切回旧视图', oldView.headbar !== 'none' && oldView.brief === 'none', JSON.stringify(oldView));

  ok('无页面异常', errs.length === 0, JSON.stringify(errs));
  await b.close();
  console.log(`\nRESULT ${pass}/${pass + fail} passed`);
  process.exit(fail ? 1 : 0);
})().catch(e => { console.error(e); process.exit(1); });
