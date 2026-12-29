// P8 沙箱 E2E 浏览器探针：只读观测 ICE 控制台 iframe URL 与 postMessage 载荷。
// 仅作用于 P8 自建的临时隔离实例，绝不连接用户 8790 或修改产品代码。
const { chromium } = require('playwright-core');

const url = process.argv[2];
if (!url) {
  console.error('usage: node p8_iframe_probe.js <console-url>');
  process.exit(2);
}
if (url.includes(':8790')) {
  console.error('P8 纪律：禁止连接用户 8790 实例');
  process.exit(2);
}

(async () => {
  const exe = process.env.P8_CHROME || 'C:/Program Files/Google/Chrome/Application/chrome.exe';
  const browser = await chromium.launch({
    headless: true,
    executablePath: exe,
    args: ['--no-sandbox', '--disable-gpu'],
  });
  try {
    const page = await browser.newPage();
    // 在父窗口原型上挂 spy，记录 contentWindow.postMessage 的真实调用参数；
    // 跨源无法直接读子窗口事件，这是不侵入产品代码的最小观测点。
    await page.addInitScript(() => {
      window.__p8Messages = [];
      window.__p8Fetch = [];
      window.__p8Rejections = [];
      window.addEventListener('unhandledrejection', e => window.__p8Rejections.push(String(e.reason)));
      const origFetch = window.fetch ? window.fetch.bind(window) : null;
      if (origFetch) {
        window.fetch = (...args) => origFetch(...args).then(async resp => {
          const u = String((args[0] && args[0].url) || args[0] || '');
          if (u.includes('/api/progress-report/auto')) {
            try {
              const d = await resp.clone().json();
              window.__p8Fetch.push({ url: u, status: resp.status,
                ok: d && d.ok, schema: d && d.schema, reportSchema: d && d.report && d.report.schema });
            } catch (e) { window.__p8Fetch.push({ url: u, status: resp.status, err: String(e) }); }
          }
          return resp;
        });
      }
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
    const reportRequests = [];
    const pageErrors = [];
    page.on('request', r => {
      if (r.url().includes('/api/progress-report/auto')) reportRequests.push(r.url());
    });
    page.on('pageerror', e => pageErrors.push(String(e)));

    await page.goto(url, { waitUntil: 'domcontentloaded', timeout: 20000 });
    await page.waitForSelector('#open-3d', { state: 'visible', timeout: 10000 });
    await page.click('#open-3d');
    await page.waitForFunction(
      () => {
        const f = document.querySelector('#cockpit');
        return !!(f && f.src && f.src.includes('report=1'));
      },
      null,
      { timeout: 10000 },
    ).catch(() => {});
    await page.waitForFunction(
      () => Array.isArray(window.__p8Messages) &&
        window.__p8Messages.some(m => m && m.type === 'ice:progress-report'),
      null,
      { timeout: 12000 },
    ).catch(() => {});
    const out = await page.evaluate(() => {
      const f = document.querySelector('#cockpit');
      return {
        iframeSrc: f ? f.src : null,
        messages: window.__p8Messages || [],
        reportFetches: window.__p8Fetch || [],
        rejections: window.__p8Rejections || [],
        helperType: typeof pushProgressReport,
        cockpitLoaded: typeof cockpitLoaded === 'undefined' ? null : cockpitLoaded,
        helperSrc: typeof pushProgressReport === 'function' ? pushProgressReport.toString().slice(0, 500) : null,
        openCockpitSrc: typeof openCockpit === 'function' ? openCockpit.toString().slice(0, 500) : null,
      };
    });
    console.log(JSON.stringify({
      ...out,
      reportRequests,
      pageErrors,
    }));
  } finally {
    await browser.close();
  }
})().catch(e => {
  console.error(String(e));
  process.exit(2);
});
