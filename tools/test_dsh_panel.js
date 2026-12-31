// v0.9.80 · DSH 常驻右侧栏面板回归：
// 宿主经 postMessage 告知 replay 文件名后，8770 只读轮询真实 runs 投影，
// 走同一 method-map@1 判据渲染 2D 纲领；非法文件名被拒绝，默认 2D 不变量不回退。
const { chromium } = require('C:/Users/smith/WorkBuddy/2026-11-03-19-18-08/agent-3d-cockpit/node_modules/playwright-core');
const { resolveChromePath } = require('D:/code/ai/agent-3d-cockpit-research/prototype/chrome_helper.js');
const fs = require('node:fs');

const BASE = 'http://127.0.0.1:8770';
const REPLAY = 'C:/Users/smith/WorkBuddy/2026-11-03-19-18-08/agent-3d-cockpit/replay/dsh-current.json';
const URL = BASE + '/?stream=auto&outline=1&tail=6&tools=2&standalone=1';
let pass = 0, fail = 0;
function ok(name, cond, extra){
  if (cond){ pass++; console.log('PASS ' + name); }
  else { fail++; console.log('FAIL ' + name + (extra ? ' :: ' + extra : '')); }
}

(async () => {
  const had = fs.existsSync(REPLAY);
  const backup = had ? fs.readFileSync(REPLAY, 'utf8') : null;
  const runs = [
    { seq: 1, kind: 'intent', context: 'DSH_PANEL_TEST_INTENT 分析为什么工具用不起来', output: '' },
    { seq: 2, kind: 'tool', context: 'bash node --test', output: '' },
    { seq: 3, kind: 'answer', context: '', output: '根因在执行层' },
    { seq: 4, kind: 'intent', context: '看方法地图', output: '' },
  ];
  fs.writeFileSync(REPLAY, JSON.stringify(runs), 'utf8');
  const b = await chromium.launch({ executablePath: resolveChromePath(), headless: true, args:['--no-sandbox','--disable-gpu'] });
  try {
    const p = await b.newPage({ viewport: { width: 1440, height: 900 } });
    const errs = [];
    p.on('pageerror', e => errs.push(e.message));
    await p.goto(URL + '&reopen=' + Date.now(), { waitUntil: 'domcontentloaded' });
    await p.waitForFunction(() => window.__cockpitMethod && window.__cockpitMethod.outlineOnly
      && window.__cockpitMethod.stages > 0, null, { timeout: 30000 });

    await p.evaluate(() => window.postMessage({ type: 'thinking-map:runs-file', name: 'dsh-current' }, 'http://127.0.0.1:8770'));
    await p.waitForFunction(() => window.__cockpitMethod && window.__cockpitMethod.source === 'dsh-session-runs'
      && window.__cockpitMethod.stages === 2, null, { timeout: 20000 });
    await p.click('#mmOutline .mo-stage');
    await p.waitForFunction(() => (document.getElementById('mmBody')?.textContent || '').includes('DSH_PANEL_TEST_INTENT'),
      null, { timeout: 10000 });

    const state = await p.evaluate(() => ({
      source: window.__cockpitMethod.source,
      stages: window.__cockpitMethod.stages,
      buttons: [...document.querySelectorAll('button')].filter(e => {
        const r = e.getBoundingClientRect(), s = getComputedStyle(e);
        return r.width > 0 && r.height > 0 && s.display !== 'none' && s.visibility !== 'hidden';
      }).length,
      scene: getComputedStyle(document.getElementById('scene')).display,
      detail: (document.getElementById('mmBody')?.textContent || ''),
    }));
    ok('接收 DSH runs-file 后切到 dsh-session-runs 并渲染', state.source === 'dsh-session-runs' && state.stages === 2, JSON.stringify(state.source));
    ok('DSH 真实提问文本进入阶段证据卡', state.detail.includes('DSH_PANEL_TEST_INTENT'));
    ok('默认 2D 不变量不回退（零按钮、零 3D 画布）', state.buttons === 0 && state.scene === 'none', JSON.stringify([state.buttons, state.scene]));
    ok('无页面异常', errs.length === 0, errs.join(' | '));

    await p.evaluate(() => window.postMessage({ type: 'thinking-map:runs-file', name: '../evil.json' }, 'http://127.0.0.1:8770'));
    await p.waitForFunction(() => window.__cockpitMethod && window.__cockpitMethod.source !== 'dsh-session-runs',
      null, { timeout: 15000 });
    const rejected = await p.evaluate(() => window.__cockpitMethod.source);
    ok('非法文件名被白名单拒绝并回到 WorkBuddy 自动流', rejected === 'workbuddy-session', rejected);

    // v0.9.81 · 投影文件缺失（会话桥未写出 / 404）时不冻结：回退自动流并保留 pending 标记
    if (fs.existsSync(REPLAY)) fs.unlinkSync(REPLAY);
    await p.evaluate(() => window.postMessage({ type: 'thinking-map:runs-file', name: 'dsh-current' }, 'http://127.0.0.1:8770'));
    await p.waitForFunction(() => window.__cockpitMethod && window.__cockpitMethod.pending === true
      && window.__cockpitMethod.source === 'workbuddy-session',
      null, { timeout: 15000 });
    const fb = await p.evaluate(() => ({
      source: window.__cockpitMethod.source,
      stages: window.__cockpitMethod.stages,
      pending: window.__cockpitMethod.pending,
    }));
    ok('投影文件缺失时回退自动流不冻结', fb.source === 'workbuddy-session' && fb.stages > 0 && fb.pending === true, JSON.stringify(fb));
  } finally {
    await b.close();
    if (had) fs.writeFileSync(REPLAY, backup, 'utf8');
    else if (fs.existsSync(REPLAY)) fs.unlinkSync(REPLAY);
  }
  console.log(`\n${pass} passed, ${fail} failed`);
  process.exit(fail ? 1 : 0);
})();
