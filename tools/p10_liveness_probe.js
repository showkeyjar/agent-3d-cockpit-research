// P10 持续跟随探针：在 P8 隔离沙箱里用真实会话前缀切片驱动多帧统一报告，
// 观测 ICE 控制台周期转发 → 3D iframe DOM 随之更新，以及「无变化不重绘」去重。
// 只读观测 + 路由层注入式受控 fetch；绝不修改产品代码，禁止连接用户 8790。
const { chromium } = require('playwright-core');

const url = process.argv[2];
const stepsPath = process.argv[3];
if (!url || url.includes(':8790') || !stepsPath) {
  console.error('P10 纪律：须提供独立端口控制台 URL 与真实报告序列文件，禁止连接用户 8790');
  process.exit(2);
}
const payload = JSON.parse(require('fs').readFileSync(stepsPath, 'utf8'));
if (!Array.isArray(payload.steps) || payload.steps.length < 3) {
  console.error('P10 纪律：至少需要 3 帧真实会话前缀报告');
  process.exit(2);
}

const waitFor = (ms) => new Promise(r => setTimeout(r, ms));

(async () => {
  const exe = process.env.P8_CHROME || 'C:/Program Files/Google/Chrome/Application/chrome.exe';
  const browser = await chromium.launch({
    headless: true, executablePath: exe, args: ['--no-sandbox', '--disable-gpu'],
  });
  try {
    const page = await browser.newPage();
    let cursor = 0;
    let published = payload.steps[0];
    const fetches = [];
    // ?report=1 的 3D 子页初始化 fetch 与父页 P10 周期 fetch 都指向
    // /api/progress-report/auto?tail=...，故必须按发起 frame 区分：
    // 主 frame（ICE 控制台）推进真实会话前缀时间步；子 frame 首取只取当前已发布帧，
    // 既不向前跳、也不回退覆盖，此后由父页 postMessage 驱动。
    await page.route('**/api/progress-report/**', async route => {
      const fromParent = route.request().frame() === page.mainFrame();
      let idx = 0;
      idx = Math.min(cursor, payload.steps.length - 1);
      published = payload.steps[idx];
      // cursor 只由下方「上一帧 DOM 已确认」推进，避免并发/时钟抖动跳过中间帧
      fetches.push({ at: Date.now(), step: idx, parent: fromParent });
      await route.fulfill({
        status: 200, contentType: 'application/json',
        body: JSON.stringify({ ok: true, report: published }),
      });
    });
    await page.addInitScript(() => {
      window.__p10Messages = [];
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
                  if (args[0] && args[0].type === 'ice:progress-report') {
                    window.__p10Messages.push({ at: Date.now(), report: args[0].report });
                  }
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
    await page.waitForFunction(() => document.querySelector('#cockpit')?.src?.includes('report=1'),
      null, { timeout: 10000 }).catch(() => {});

    const getChild = () => page.frames().find(f => f.url().includes('127.0.0.1:8770'));
    const readDom = async () => {
      const f = getChild();
      if (!f) return null;
      return f.evaluate(() => {
        const r = window.__cockpitProgressReport || null;
        const stats = document.getElementById('tmStats');
        const toast = document.getElementById('toast');
        return {
          report: r,
          tmStatsText: stats ? (stats.textContent || '').trim() : '',
          decisionCards: document.querySelectorAll('#tmBody .mp-dec[data-dec]').length,
          takenRoads: document.querySelectorAll('#tmBody .mp-road.taken').length,
          notRoads: document.querySelectorAll('#tmBody .mp-road.not').length,
          inViewCards: document.querySelectorAll('#tmBody .mp-dec.cur').length,
          toastText: toast ? (toast.textContent || '').trim() : '',
        };
      });
    };
    // 与 P9 口径一致：DOM 期望由报告内容推导，不把「已选路径数」错当成决策数
    // （自由输入决策没有 chosen 选项，不生成 .mp-road.taken）。
    const matches = (dom, rep) => {
      if (!dom || !dom.report) return false;
      const s = rep.summary;
      const decs = rep.decisions || [];
      const kept = new Set((rep.horizon && rep.horizon.kept_seqs) || []);
      const taken = decs.reduce((n, d) => n + ((d.options || []).filter(o => o.chosen === true).length), 0);
      const inView = decs.filter(d => d.inView === undefined ? kept.has(d.round) : !!d.inView).length;
      return dom.report.summary.decisions === s.decisions
        && dom.report.summary.unselected_paths === s.unselected_paths
        && dom.report.summary.kept === s.kept
        && dom.report.summary.dropped === s.dropped
        && dom.decisionCards === s.decisions
        && dom.takenRoads === taken
        && dom.notRoads === s.unselected_paths
        && dom.inViewCards === inView
        && dom.tmStatsText.indexOf('决策 ' + s.decisions) >= 0
        && dom.tmStatsText.indexOf('未选之路 ' + s.unselected_paths) >= 0
        && dom.tmStatsText.indexOf('视野内 ' + inView) >= 0;
    };

    // 依次等待 3 帧报告送达且 3D DOM 同步完成（P10 补丁周期 3s + 余量）
    const frames = [];
    const trace = [];
    const t0 = Date.now();
    for (let i = 0; i < 3; i++) {
      const deadline = Date.now() + 15000;
      let dom = null;
      while (Date.now() < deadline) {
        const msgs = await page.evaluate(() => window.__p10Messages || []);
        dom = await readDom();
        trace.push({ t: Date.now() - t0, msgs: msgs.length,
                     domDec: dom && dom.report && dom.report.summary.decisions,
                     cards: dom && dom.decisionCards });
        if (msgs.length > i && matches(dom, payload.steps[i])) break;
        await waitFor(200);
      }
      const matched = matches(dom, payload.steps[i]);
      frames.push({ step: i, dom, matched });
      if (!matched) break;
      cursor = i + 1; // 上一帧已可见，才允许下一帧被周期轮询取走
    }
    // 第 4 个周期：返回相同报告，验证内容签名去重（不产生第 4 条 postMessage）
    await waitFor(4200);
    const final = await page.evaluate(() => ({
      messages: (window.__p10Messages || []).map(m => ({ at: m.at, summary: m.report && m.report.summary })),
      iframeSrc: document.querySelector('#cockpit')?.src || '',
    }));
    console.log(JSON.stringify({
      frameFound: !!getChild(),
      stepSummaries: payload.steps.map(s => s.summary),
      frames, trace,
      final: Object.assign(final, { fetches }),
      pageErrors,
    }));
  } finally {
    await browser.close();
  }
})().catch(e => {
  console.error(String(e));
  process.exit(2);
});
