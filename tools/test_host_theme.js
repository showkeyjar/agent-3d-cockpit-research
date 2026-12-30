// v0.9.78 · 宿主自适应配色回归：
// 配色自动跟随调用它的智能体框架（ICE Pi dark/light/amber、宿主自定义 token、
// 跨域握手、系统明暗），无宿主信号时保持 cockpit 深蓝青；零按钮、结构不回归。
const http = require('http');
const { chromium } = require('C:/Users/smith/WorkBuddy/2026-11-03-19-18-08/agent-3d-cockpit/node_modules/playwright-core');
const { resolveChromePath } = require('D:/code/ai/agent-3d-cockpit-research/prototype/chrome_helper.js');

const BASE = 'http://127.0.0.1:8770';
let pass = 0, fail = 0;
function ok(name, cond, extra){
  if (cond){ pass++; console.log('PASS ' + name); }
  else { fail++; console.log('FAIL ' + name + (extra ? ' :: ' + extra : '')); }
}
async function openTheme(browser, suffix, opts = {}){
  const p = await browser.newPage(Object.assign({ viewport: { width: 1440, height: 900 } }, opts));
  const errs = [];
  p.on('pageerror', e => errs.push(e.message));
  await p.goto(BASE + '/?stream=auto&outline=1&tail=6&tools=2&reopen=' + Date.now() + suffix,
               { waitUntil: 'domcontentloaded' });
  await p.waitForFunction(() => window.__cockpitMethod && window.__cockpitMethod.stages > 0,
                          null, { timeout: 30000 });
  await p.waitForTimeout(300);
  return { p, errs };
}
const visibleButtons = p => p.evaluate(() => [...document.querySelectorAll('button')].filter(e => {
  const r = e.getBoundingClientRect(), s = getComputedStyle(e);
  return r.width > 0 && r.height > 0 && s.display !== 'none' && s.visibility !== 'hidden';
}).length);

(async () => {
  const api = await fetch(BASE + '/api/method-map/auto?tail=6').then(r => r.json());
  const b = await chromium.launch({ executablePath: resolveChromePath(), headless: true,
                                    args: ['--no-sandbox', '--disable-gpu'] });

  // 1) 无宿主信号：保持默认 cockpit 深蓝青，零按钮
  {
    const { p, errs } = await openTheme(b, '');
    const s = await p.evaluate(() => ({
      t: window.__cockpitHostTheme,
      m: window.__cockpitMethod,
      bg: getComputedStyle(document.body).backgroundColor,
      cyan: getComputedStyle(document.documentElement).getPropertyValue('--cyan').trim(),
    }));
    ok('无宿主信号保持 cockpit 深蓝青', s.t.name === 'cockpit' && s.t.source === 'default'
       && s.bg === 'rgb(2, 3, 10)' && s.cyan.toLowerCase() === '#5ee0ff',
       JSON.stringify(s.t));
    ok('默认态零按钮且阶段同源', await visibleButtons(p) === 0
       && s.m.stages === api.stages.length, JSON.stringify([s.m.stages, api.stages.length]));
    ok('默认态零页面异常', errs.length === 0, JSON.stringify(errs));
    await p.close();
  }

  // 2) ICE Pi 三套主题：背景、主轨色、提醒色均与 ICE 控制台同源
  const presets = {
    'ice-dark':  { bg: 'rgb(13, 15, 16)', cyan: '#8FB4BF', hot: '#C6A15B' },
    'ice-light': { bg: 'rgb(243, 241, 236)', cyan: '#2F6E7E', hot: '#7F6023' },
    'ice-amber': { bg: 'rgb(18, 16, 12)', cyan: '#C6A15B', hot: '#D9A65A' },
  };
  for (const [name, want] of Object.entries(presets)){
    const { p, errs } = await openTheme(b, '&theme=' + name);
    const s = await p.evaluate(() => {
      const cs = getComputedStyle(document.documentElement);
      return {
        t: window.__cockpitHostTheme,
        m: window.__cockpitMethod,
        bg: getComputedStyle(document.body).backgroundColor,
        cyan: cs.getPropertyValue('--cyan').trim().toLowerCase(),
        hot: cs.getPropertyValue('--hot').trim().toLowerCase(),
        spot: document.querySelector('#mmOutline .mo-spot')
          ? getComputedStyle(document.querySelector('#mmOutline .mo-spot')).color : null,
        chip: document.querySelector('#mmOutline .mo-chip:not(.not)')
          ? getComputedStyle(document.querySelector('#mmOutline .mo-chip:not(.not)')).color : null,
        loaderBg: getComputedStyle(document.getElementById('loader')).backgroundColor,
      };
    });
    ok('ICE ' + name + ' 主题与控制台 token 一致',
       s.t.name === name && s.bg === want.bg && s.cyan === want.cyan.toLowerCase()
       && s.hot === want.hot.toLowerCase() && s.loaderBg === want.bg,
       JSON.stringify(s));
    ok('ICE ' + name + ' 2D 纲领与遮罩色同步、零按钮',
       await visibleButtons(p) === 0 && !!s.spot && !!s.chip && errs.length === 0,
       JSON.stringify([s.spot, s.chip, errs]));
    await p.close();
  }

  // 3) 宿主通过 postMessage 实时推送自定义 token（无需刷新）
  {
    const { p, errs } = await openTheme(b, '');
    await p.evaluate(() => window.postMessage({
      type: 'host:theme', preset: 'host-light',
      tokens: { '--bg': '#FFF7ED', '--accent': '#E11D48', '--ok': '#0F766E', '--warn': '#B45309' },
    }, 'http://127.0.0.1:8770'));
    await p.waitForTimeout(200);
    const s = await p.evaluate(() => {
      const cs = getComputedStyle(document.documentElement);
      return {
        t: window.__cockpitHostTheme,
        bg: getComputedStyle(document.body).backgroundColor,
        cyan: cs.getPropertyValue('--cyan').trim().toLowerCase(),
        green: cs.getPropertyValue('--green').trim().toLowerCase(),
        hot: cs.getPropertyValue('--hot').trim().toLowerCase(),
        solid: cs.getPropertyValue('--bg-solid').trim().toLowerCase(),
        chip: document.querySelector('#mmOutline .mo-chip:not(.not)')
          ? getComputedStyle(document.querySelector('#mmOutline .mo-chip:not(.not)')).color : null,
      };
    });
    ok('宿主推送 token 实时改背景与主轨色', s.t.name === 'host-light'
       && s.t.source === 'postMessage' && s.bg === 'rgb(255, 247, 237)'
       && s.solid === '#fff7ed' && s.cyan === '#e11d48'
       && s.green === '#0f766e' && s.hot === '#b45309', JSON.stringify(s));
    ok('宿主 token 透传到 2D 纲领 chip', s.chip && s.chip !== 'rgb(168, 216, 236)',
       String(s.chip));
    ok('推送后零异常、零按钮', errs.length === 0 && await visibleButtons(p) === 0,
       JSON.stringify(errs));
    await p.close();
  }

  // 4) 2D 纲领 ↔ 3D 空间回放切换时带走宿主主题，3D 结构/配色不回归
  {
    const { p, errs } = await openTheme(b, '&theme=ice-light');
    await p.click('#viewSwitch');
    await p.waitForFunction(() => window.__cockpitMethod && !window.__cockpitMethod.outlineOnly
      && window.__cockpitMethod.stages > 0, null, { timeout: 30000 });
    await p.waitForTimeout(300);
    const s = await p.evaluate(() => ({
      m: window.__cockpitMethod,
      t: window.__cockpitHostTheme,
      bg: getComputedStyle(document.body).backgroundColor,
      labels: window.__cockpit.spaceLabels,
      url: location.search,
    }));
    ok('切换 3D 回放保留宿主主题', s.t.name === 'ice-light'
       && s.m.theme === 'ice-light' && s.url.includes('theme=ice-light')
       && s.bg === 'rgb(243, 241, 236)', JSON.stringify(s.t));
    ok('3D 主干层次与方向结构不回归',
       s.m.structure && s.m.structure.steps === api.stages.length - 1
       && s.m.structure.arrows === api.stages.length - 1
       && s.m.structure.posts === api.stages.length && s.m.structure.gates >= 1
       && s.labels.includes('视野起点') && s.labels.includes('此刻'),
       JSON.stringify(s.m.structure));
    ok('3D 回放零异常、零按钮', errs.length === 0 && await visibleButtons(p) === 0,
       JSON.stringify(errs));
    await p.close();
  }

  // 5) 独立常驻窗口跟随系统明暗（浅色 → host-light）
  {
    const { p, errs } = await openTheme(b, '&standalone=1', { colorScheme: 'light' });
    const s = await p.evaluate(() => ({ t: window.__cockpitHostTheme,
      bg: getComputedStyle(document.body).backgroundColor }));
    ok('常驻窗口浅色系统自动切 host-light',
       s.t.name === 'host-light' && s.t.source === 'system'
       && s.bg === 'rgb(247, 248, 251)', JSON.stringify(s));
    ok('系统主题零异常', errs.length === 0, JSON.stringify(errs));
    await p.close();
  }

  // 6) 跨域宿主握手：宿主收到 host:theme-query 后回推自身主题 token
  let srv;
  await new Promise(resolve => {
    srv = http.createServer((req, res) => {
      res.writeHead(200, { 'Content-Type': 'text/html; charset=utf-8' });
      res.end(`<!doctype html><html><body style="margin:0;background:#F3F1EC">
        <iframe id="f" src="${BASE}/?stream=auto&outline=1&tail=6&tools=2" style="width:100vw;height:100vh;border:0"></iframe>
        <script>
          window.__themeApplied = null;
          window.addEventListener('message', e => {
            if (e.data && e.data.type === 'host:theme-applied') window.__themeApplied = e.data;
            if (e.data && e.data.type === 'host:theme-query') {
              document.getElementById('f').contentWindow.postMessage({
                type: 'host:theme', preset: 'ice-light',
                tokens: { '--bg': '#F3F1EC', '--accent': '#2F6E7E', '--ok': '#45744F', '--warn': '#7F6023' }
              }, '${BASE}');
            }
          });
        </script></body></html>`);
    });
    srv.listen(0, '127.0.0.1', resolve);
  });
  {
    const hostPort = srv.address().port;
    const p = await b.newPage({ viewport: { width: 1440, height: 900 } });
    const errs = []; p.on('pageerror', e => errs.push(e.message));
    await p.goto('http://127.0.0.1:' + hostPort + '/', { waitUntil: 'domcontentloaded' });
    const f = p.frameLocator('#f');
    await f.locator('#mmOutline .mo-stage').first().waitFor({ timeout: 30000 });
    await p.waitForFunction(() => window.__themeApplied
      && window.__themeApplied.source === 'postMessage', null, { timeout: 15000 });
    const s = await p.evaluate(() => window.__themeApplied);
    ok('跨域宿主握手自动适配配色', s.name === 'ice-light'
       && s.source === 'postMessage', JSON.stringify(s));
    ok('握手链路零异常', errs.length === 0, JSON.stringify(errs));
    await p.close();
  }
  await new Promise(resolve => srv.close(resolve));
  await b.close();
  console.log(`RESULT ${pass} passed, ${fail} failed`);
  process.exit(fail ? 1 : 0);
})().catch(e => { console.error(e); process.exit(1); });
