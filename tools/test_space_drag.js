// v0.9.73 · 3D 方法地图自由拖拽回归：环绕 / 平移 / 缩放 / 不被轮询弹回 /
// 双击空白回全景 / 旅程轨道相机不变量零改动。
const { chromium } = require('C:/Users/smith/WorkBuddy/2026-11-03-19-18-08/agent-3d-cockpit/node_modules/playwright-core');
const { resolveChromePath } = require('D:/code/ai/agent-3d-cockpit-research/prototype/chrome_helper.js');

const BASE = 'http://127.0.0.1:8770';
const SPACE = BASE + '/?stream=auto&tail=6&tools=2&space=1';
let pass = 0, fail = 0;
function ok(name, cond, extra){
  if (cond){ pass++; console.log('PASS ' + name); }
  else { fail++; console.log('FAIL ' + name + (extra ? ' :: ' + extra : '')); }
}
const state = p => p.evaluate(() => ({
  v: window.__cockpit.methodVisualState,
  m: window.__cockpitMethod,
  anchor: window.__cockpit.camAnchorYaw,
}));

(async () => {
  const b = await chromium.launch({ executablePath: resolveChromePath(), headless: true, args:['--no-sandbox','--disable-gpu'] });
  const p = await b.newPage({ viewport: { width: 1440, height: 900 } });
  const errs = [];
  p.on('pageerror', e => errs.push(e.message));
  await p.goto(SPACE, { waitUntil: 'domcontentloaded' });
  await p.waitForFunction(() => window.__cockpitMethod && window.__cockpitMethod.stages > 0, null, { timeout: 30000 });
  await p.waitForTimeout(400);

  // 1) 默认全景：机位与旧版一致，轨道不变量仍在
  const s0 = await state(p);
  ok('默认全景姿态不变', Math.abs(s0.v.orbitYaw - Math.PI/2) < 0.02
     && Math.abs(s0.v.yaw + Math.PI/2) < 0.02 && Math.abs(s0.v.dist - 25.66) < 0.5,
     JSON.stringify({ yaw: s0.v.yaw, orbitYaw: s0.v.orbitYaw, dist: s0.v.dist }));
  ok('默认机位与旧全景一致', Math.abs(s0.v.cameraPos[0]) < 0.3
     && Math.abs(s0.v.cameraPos[1] - 1.35) < 0.3 && Math.abs(s0.v.cameraPos[2] - 11.5) < 0.5,
     JSON.stringify(s0.v.cameraPos));
  ok('轨道不变量未破', Math.abs(s0.anchor + Math.PI/2) < 1e-6, String(s0.anchor));

  // 2) 左键拖拽 = 自由环绕：机位真正绕中心移动，不只是转头
  await p.mouse.move(900, 450);
  await p.mouse.down();
  await p.mouse.move(700, 380, { steps: 10 });
  await p.mouse.up();
  await p.waitForTimeout(450);
  const s1 = await state(p);
  const moved = Math.hypot(s1.v.cameraPos[0] - s0.v.cameraPos[0], s1.v.cameraPos[2] - s0.v.cameraPos[2]);
  ok('左键拖动可环绕 3D 空间', moved > 5 && Math.abs(s1.v.orbitYaw - s0.v.orbitYaw) > 0.4,
     JSON.stringify({ moved, yaw0: s0.v.orbitYaw, yaw1: s1.v.orbitYaw }));
  ok('上下拖动改变俯仰且不钻入地面', Math.abs(s1.v.orbitPitch - s0.v.orbitPitch) > 0.15
     && s1.v.cameraPos[1] > 0.8,
     JSON.stringify({ p0: s0.v.orbitPitch, p1: s1.v.orbitPitch, y: s1.v.cameraPos[1] }));

  // 3) 轮询重绘不弹回手动视角
  await p.waitForTimeout(2200);
  const s2 = await state(p);
  ok('手动视角不被重绘弹回', Math.abs(s2.v.orbitYaw - s1.v.orbitYaw) < 0.05
     && Math.hypot(s2.v.cameraPos[0] - s1.v.cameraPos[0], s2.v.cameraPos[2] - s1.v.cameraPos[2]) < 0.5,
     JSON.stringify([s1.v.orbitYaw, s2.v.orbitYaw]));

  // 4) 右键拖拽 = 平移观察中心
  const tBefore = s2.v.target.slice();
  await p.mouse.move(760, 460);
  await p.mouse.down({ button: 'right' });
  await p.mouse.move(630, 410, { steps: 8 });
  await p.mouse.up({ button: 'right' });
  await p.waitForTimeout(450);
  const s3 = await state(p);
  const targetMoved = Math.hypot(s3.v.target[0] - tBefore[0], s3.v.target[1] - tBefore[1]);
  ok('右键拖动可平移空间', targetMoved > 1.5 && Math.abs(s3.v.orbitYaw - s2.v.orbitYaw) < 0.05,
     JSON.stringify({ targetMoved, before: tBefore, after: s3.v.target }));

  // 5) 滚轮 = 缩放
  const dBefore = s3.v.dist;
  await p.mouse.move(720, 450);
  await p.mouse.wheel(0, -300);
  await p.waitForTimeout(450);
  const s4 = await state(p);
  ok('滚轮可缩放 3D 空间', s4.v.dist < dBefore - 1, JSON.stringify([dBefore, s4.v.dist]));

  // 6) 双击空白回全景
  const resetBefore = s4.m.viewReset || 0;
  await p.mouse.dblclick(700, 110);
  await p.waitForTimeout(450);
  const s5 = await state(p);
  ok('双击空白回默认全景', (s5.m.viewReset || 0) > resetBefore
     && Math.abs(s5.v.orbitYaw - Math.PI/2) < 0.03 && Math.abs(s5.v.dist - 25.66) < 0.5
     && Math.hypot(s5.v.target[0], s5.v.target[1] - 4.2, s5.v.target[2] + 14) < 0.3,
     JSON.stringify({ reset: s5.m.viewReset, yaw: s5.v.orbitYaw, dist: s5.v.dist, target: s5.v.target }));

  // 7) 默认主视图（带思考地图侧栏）同样可拖
  await p.goto(BASE + '/?stream=auto&tail=6&tools=2&map=1', { waitUntil: 'domcontentloaded' });
  await p.waitForFunction(() => window.__cockpitMethod && window.__cockpitMethod.stages > 0, null, { timeout: 30000 });
  await p.waitForTimeout(300);
  const m0 = await state(p);
  await p.mouse.move(1000, 450);
  await p.mouse.down();
  await p.mouse.move(860, 450, { steps: 8 });
  await p.mouse.up();
  await p.waitForTimeout(450);
  const m1 = await state(p);
  ok('默认主视图 3D 也可拖动', Math.abs(m1.v.orbitYaw - m0.v.orbitYaw) > 0.4
     && Math.abs(m1.anchor + Math.PI/2) < 1e-6,
     JSON.stringify([m0.v.orbitYaw, m1.v.orbitYaw, m1.anchor]));

  ok('无页面异常', errs.length === 0, JSON.stringify(errs));
  await b.close();
  console.log(`\nRESULT ${pass}/${pass + fail} passed`);
  process.exit(fail ? 1 : 0);
})().catch(e => { console.error(e); process.exit(1); });
