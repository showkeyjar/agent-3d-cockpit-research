// v0.9.58 live 联动回归：证明「对话推进一步 → 3D 长出一个节点」的因果。
// 前置：LIVE 后端在跑，replay/live-session-demo.json 存在（1 轮）。
// 测试自己往账本追加第 2、3 轮，验证 __cockpitLive 轮询后节点数增长、机位不跳、无报错。
const { chromium } = require('playwright-core');
const fs = require('fs');
const path = require('path');

const LIVE = process.env.LIVE_DIR || 'C:/Users/smith/WorkBuddy/2026-11-03-19-18-08/agent-3d-cockpit';
const LEDGER = path.join(LIVE, 'replay', 'live-session-demo.json');
const URL = 'http://127.0.0.1:8770/?live=live-session-demo&test=1';

let pass = 0, fail = 0;
function ok(name, cond, extra) {
  if (cond) { pass++; console.log('  PASS ' + name); }
  else { fail++; console.log('  FAIL ' + name + (extra ? ' :: ' + JSON.stringify(extra) : '')); }
}
const wait = ms => new Promise(r => setTimeout(r, ms));

function writeRuns(n) {
  const runs = [];
  for (let i = 1; i <= n; i++) {
    runs.push({
      run_id: 'live' + i, seq: i, status: 'done',
      context: '本场对话第' + i + '步',
      exec: { source: 'assistant', ok: true, tokens: null, completion: 'achieved', decorative: false, synthesized: false },
      output: '第' + i + '步真实凭据：文件改动/测试通过（联动演示）',
    });
  }
  fs.writeFileSync(LEDGER, JSON.stringify({ schema: 'agent-3d-cockpit/live@1', runs }, null, 1), 'utf-8');
}

(async () => {
  writeRuns(1);
  const browser = await chromium.launch({ headless: true, channel: 'chrome' });
  const page = await browser.newPage({ viewport: { width: 1440, height: 900 } });
  const errors = [];
  page.on('pageerror', e => errors.push(e.message));

  console.log('== live 联动测试 ==');
  await page.goto(URL, { waitUntil: 'domcontentloaded', timeout: 30000 });
  await page.waitForFunction(() => window.__cockpitLive && window.__cockpitLive.state.runs >= 1, null, { timeout: 15000 });
  let st = await page.evaluate(() => window.__cockpitLive.state);
  ok('首次载入 1 节点', st.runs === 1 && st.active, st);
  ok('live 钩子就绪', await page.evaluate(() => typeof window.__cockpitLive.refresh === 'function'));

  const camBefore = await page.evaluate(() => ({ yaw: window.__cockpit.camYaw, dist: window.__cockpit.camDist }));

  // 对话推进：追加第 2 步
  writeRuns(2);
  await page.waitForFunction(() => window.__cockpitLive.state.runs >= 2, null, { timeout: 12000 });
  st = await page.evaluate(() => window.__cockpitLive.state);
  ok('追加第2步 → 长成 2 节点', st.runs === 2, st);
  ok('轮询确实发生', st.ticks >= 2, st);

  // 追加第 3 步
  writeRuns(3);
  await page.waitForFunction(() => window.__cockpitLive.state.runs >= 3, null, { timeout: 12000 });
  st = await page.evaluate(() => window.__cockpitLive.state);
  ok('追加第3步 → 长成 3 节点', st.runs === 3, st);

  const camAfter = await page.evaluate(() => ({ yaw: window.__cockpit.camYaw, dist: window.__cockpit.camDist }));
  ok('增量刷新保持机位不跳', Math.abs(camAfter.yaw - camBefore.yaw) < 1e-6 && Math.abs(camAfter.dist - camBefore.dist) < 1e-6,
    { camBefore, camAfter });

  // 无变化不应重绘（tick 增长但 sig 不变）——再刷一次确认稳定
  const ticksA = (await page.evaluate(() => window.__cockpitLive.state)).ticks;
  await wait(3500);
  const ticksB = (await page.evaluate(() => window.__cockpitLive.state)).ticks;
  ok('持续轮询不停', ticksB > ticksA, { ticksA, ticksB });
  ok('无变化不报错', errors.length === 0, errors);

  // 面板标注为 live 实时联动
  const note = await page.evaluate(() => document.getElementById('rpNote')?.textContent || '');
  ok('面板标注实时联动', note.includes('实时联动'), { note: note.slice(0, 60) });

  await page.screenshot({ path: path.join(LIVE, '_live_replay_final.png') });
  await browser.close();
  writeRuns(1); // 复位为 1 轮，留作演示起点

  console.log(`\n结果: ${pass} PASS / ${fail} FAIL`);
  process.exit(fail ? 1 : 0);
})().catch(e => { console.error(e); process.exit(2); });
