// P9 消费侧可见性探针：在 P8 沙箱控制台中观测 3D iframe 内真实 DOM 呈现。
// 只读观测，绝不修改产品代码；仅作用于临时隔离实例，禁止连接用户 8790。
const { chromium } = require('playwright-core');

const url = process.argv[2];
if (!url || url.includes(':8790')) {
  console.error('P9 纪律：须提供独立端口控制台 URL，禁止连接用户 8790');
  process.exit(2);
}

(async () => {
  const exe = process.env.P8_CHROME || 'C:/Program Files/Google/Chrome/Application/chrome.exe';
  const browser = await chromium.launch({
    headless: true, executablePath: exe, args: ['--no-sandbox', '--disable-gpu'],
  });
  try {
    const page = await browser.newPage();
    await page.addInitScript(() => {
      window.__p8Messages = [];
      const desc = Object.getOwnPropertyDescriptor(HTMLIFrameElement.prototype, 'contentWindow');
      if (!desc || !desc.get) return;
      Object.defineProperty(HTMLIFrameElement.prototype, 'contentWindow', {
        configurable: true,
        get() {
          const w = desc.get.call(this);
          if (!w || this.id !== 'cockpit') return w;
          return new Proxy(w, {
            get(target, prop) {
              if (prop === 'postMessage') {
                return (...args) => {
                  window.__p8Messages.push(args[0]);
                  return target.postMessage.apply(target, args);
                };
              }
              return Reflect.get(target, prop);
            },
          });
        },
      });
    });
    const pageErrors = [];
    page.on('pageerror', e => pageErrors.push(String(e)));

    await page.goto(url, { waitUntil: 'domcontentloaded', timeout: 20000 });
    await page.waitForSelector('#open-3d', { state: 'visible', timeout: 10000 });
    await page.click('#open-3d');
    await page.waitForFunction(
      () => {
        const f = document.querySelector('#cockpit');
        return !!(f && f.src && f.src.includes('report=1'));
      }, null, { timeout: 10000 },
    ).catch(() => {});
    await page.waitForFunction(
      () => Array.isArray(window.__p8Messages) &&
        window.__p8Messages.some(m => m && m.type === 'ice:progress-report'),
      null, { timeout: 12000 },
    ).catch(() => {});
    const parentMessages = await page.evaluate(() => window.__p8Messages || []);
    const frame = page.frames().find(f => f.url().includes('127.0.0.1:8770'));
    if (!frame) {
      console.log(JSON.stringify({ frameFound: false, parentMessages, pageErrors }));
      return;
    }
    await frame.waitForFunction(() => !!window.__cockpitProgressReport, null, { timeout: 12000 }).catch(() => {});
    const child = await frame.evaluate(() => {
      const r = window.__cockpitProgressReport || null;
      const stats = document.getElementById('tmStats');
      const body = document.getElementById('tmBody');
      const toast = document.getElementById('toast');
      return {
        report: r,
        tmStatsText: stats ? (stats.textContent || '').trim() : '',
        tmBodyLen: body ? (body.textContent || '').trim().length : 0,
        takenRoads: document.querySelectorAll('#tmBody .mp-road.taken').length,
        notRoads: document.querySelectorAll('#tmBody .mp-road.not').length,
        decisionCards: document.querySelectorAll('#tmBody .mp-dec[data-dec]').length,
        inViewCards: document.querySelectorAll('#tmBody .mp-dec.cur').length,
        boundaryLines: document.querySelectorAll('#tmBody .mp-boundary').length,
        toastText: toast ? (toast.textContent || '').trim() : '',
        replayRuns: window.__cockpitReplay ? window.__cockpitReplay.state.runs.length : null,
      };
    });
    console.log(JSON.stringify({
      frameFound: true, frameUrl: frame.url(), parentMessages, child, pageErrors,
    }));
  } finally {
    await browser.close();
  }
})().catch(e => {
  console.error(String(e));
  process.exit(2);
});
