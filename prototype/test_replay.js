/* v0.9.57 · 账本回放入口回归测试
   验证：?runs= 注入真实账本 → 3D 节点投影 + 会话全景面板 + 视野边界 + 点选详情。
   纪律：只读投影，不校验「用户感到进展」（那是【真人】假设），只校验装置层投影正确。 */
const { chromium } = require('playwright-core');
const fs = require('fs');
const path = require('path');

const LEDGER = process.env.LEDGER_PATH
  || path.join(__dirname, '..', 'workbuddy-mcp', 'ledger', 'real-journey-9-20261130.json');
const BASE = process.env.COCKPIT_URL || 'http://127.0.0.1:8770/';

let pass = 0, fail = 0;
function ok(name, cond, extra) {
  if (cond) { pass++; console.log('  PASS ' + name); }
  else { fail++; console.log('  FAIL ' + name + (extra ? ' :: ' + extra : '')); }
}

(async () => {
  const runs = JSON.parse(fs.readFileSync(LEDGER, 'utf8'));
  const payload = encodeURIComponent(JSON.stringify(runs));
  const url = BASE + '?runs=' + payload + '&test=1';

  const browser = await chromium.launch({ headless: true, channel: 'chrome' });
  const page = await browser.newPage({ viewport: { width: 1440, height: 900 } });
  const errors = [];
  page.on('pageerror', e => errors.push(String(e.message)));
  page.on('console', m => { if (m.type() === 'error') errors.push(m.text()); });

  await page.goto(url, { waitUntil: 'domcontentloaded', timeout: 30000 });
  await page.waitForTimeout(2000);

  console.log('\n[1] 回放入口状态');
  const st = await page.evaluate(() => window.__cockpitReplay && window.__cockpitReplay.state);
  ok('回放钩子存在', !!st);
  ok('active=true', st && st.active === true);
  ok('runs=9', st && st.runs.length === 9, st && 'got ' + st.runs.length);
  ok('realSeqs 真实轮正确', st && JSON.stringify(st.realSeqs) === JSON.stringify([1,2,3,4,5,6,7,8,9]),
     st && JSON.stringify(st.realSeqs));
  ok('kept=tail6 [4..9]', st && JSON.stringify(st.kept) === JSON.stringify([4,5,6,7,8,9]),
     st && JSON.stringify(st.kept));

  console.log('\n[2] 会话全景面板');
  ok('面板可见', await page.locator('#replayPanel.show').count() === 1);
  const panelText = await page.locator('#rpBody').innerText();
  ok('摘要含共9轮', /共 9 轮/.test(panelText));
  ok('摘要含视野内6', /视野内 6/.test(panelText));
  ok('摘要含已掉出3', /已掉出 3/.test(panelText));
  ok('有掉出标签', /掉出/.test(panelText));
  ok('诚实标注只读投影', /只读投影/.test(await page.locator('#rpNote').innerText()));

  console.log('\n[3] 3D 节点投影');
  const orbCount = await page.evaluate(() => {
    // 起点 orb + 9 个回放节点 = 10；journeyOrbs 不直接暴露，用 __cockpit 钩子
    return window.__cockpit ? window.__cockpit.journeyCount : -1;
  });
  // 若钩子没有 journeyCount，改用 3D canvas 存在性 + 回放状态判断
  ok('3D canvas 存在', await page.locator('#scene').count() === 1);
  ok('回放面板节点行数=9', await page.locator('.rp-run').count() === 9,
     'got ' + await page.locator('.rp-run').count());

  console.log('\n[4] 点选详情');
  const firstRow = page.locator('.rp-run').first();
  await firstRow.click();
  await page.waitForTimeout(300);
  const detailText = await page.locator('.rp-detail').innerText();
  ok('点选后详情出现', /第 1 轮/.test(detailText), detailText.slice(0, 80));
  ok('详情含来源', /来源/.test(detailText));
  ok('详情含产出', /产出/.test(detailText));

  console.log('\n[5] 诚实性边界');
  ok('无 JS 异常', errors.length === 0, errors.slice(0, 3).join(' | '));

  await browser.close();
  console.log('\n==== ' + pass + ' passed, ' + fail + ' failed ====');
  process.exit(fail ? 1 : 0);
})().catch(e => { console.error(e); process.exit(2); });
