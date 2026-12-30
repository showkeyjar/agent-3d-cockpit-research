import test from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import vm from 'node:vm';

const CODE = fs.readFileSync(new URL('../lib/client.js', import.meta.url), 'utf8');
const PKG = JSON.parse(fs.readFileSync(new URL('../package.json', import.meta.url), 'utf8'));

function loadClient({ theme = 'light', react = null } = {}) {
  let loaded = null;
  const sandbox = {
    window: {
      __ModuleLoader__: { load: rec => { loaded = rec; } },
      addEventListener() {}, removeEventListener() {},
      matchMedia: () => ({ matches: theme === 'light' }),
    },
    document: { documentElement: { dataset: { theme } } },
    setInterval: () => 1,
    clearInterval() {},
    console,
  };
  vm.runInNewContext(CODE, sandbox);
  assert.ok(loaded, 'client.js 必须调用 window.__ModuleLoader__.load');
  const reactStub = react || {
    createElement: (tag, props) => ({ tag, props }),
    useRef: v => ({ current: v }),
    useState: f => [typeof f === 'function' ? f() : f, () => {}],
    useEffect() {},
  };
  const exports = loaded.factory(name => {
    if (name === 'react') return reactStub;
    throw new Error('unexpected require: ' + name);
  });
  return { loaded, exports };
}

function makeCtx({ ready = true } = {}) {
  const registrations = [], effects = [];
  const opened = [];
  let listener = null, current = null;
  return {
    registrations, effects, opened,
    sidebarRightTabs: { register: def => { registrations.push(def); return () => {}; } },
    slots: {
      register: (def, body) => { registrations.push({ slot: def.name, key: def.key, body }); return () => {}; },
      inject: (seat, fn) => { registrations.push({ inject: seat }); return fn(); },
    },
    sidebarRight: {
      mounted: {
        getSnapshot: () => current,
        subscribe: fn => { listener = fn; return () => { listener = null; }; },
      },
      openTab: kind => {
        if (!ready) throw new Error('no session surface is mounted');
        opened.push(kind);
      },
    },
    effect(fn, label) { effects.push(label); fn(); return () => {}; },
    emit(sid) { current = sid; if (listener) listener(); },
  };
}

test('client bundle id 与 package.json 的 ./client 入口一致', () => {
  const { loaded, exports } = loadClient();
  assert.equal(loaded.id, PKG.name);
  assert.equal(PKG.exports['./client'], './lib/client.js');
  assert.equal(PKG.dsh.client.platform, 'web');
  assert.deepEqual(Array.from(exports.inject), ['slots', 'sidebarRightTabs', 'sidebarRight']);
  assert.equal(typeof exports.apply, 'function');
});

test('apply 注册右侧栏 tab 定义与正文 slot，并设置 keepMounted', () => {
  const { exports } = loadClient();
  const ctx = makeCtx();
  exports.apply(ctx);
  const tab = ctx.registrations.find(r => r.id === exports.__test.TAB_ID);
  const body = ctx.registrations.find(r => r.slot === 'sidebar.right.pane.tab');
  assert.ok(tab, '必须注册 tab 定义');
  assert.equal(tab.kind, 'method-map');
  assert.equal(tab.keepMounted, true);
  assert.equal(tab.title(), '方法地图');
  assert.equal(body.key, exports.__test.TAB_ID);
  assert.equal(typeof body.body, 'function');
});

test('会话挂载后自动打开一次，同一会话不重复打开', () => {
  const { exports } = loadClient();
  const ctx = makeCtx();
  exports.apply(ctx);
  ctx.emit('session-a');
  ctx.emit('session-a');
  ctx.emit('session-b');
  assert.deepEqual(ctx.opened, ['method-map', 'method-map']);
});

test('会话 store 未就绪时 openTab 失败不标记已打开，下一次通知重试', () => {
  const { exports } = loadClient();
  const ctx = makeCtx({ ready: false });
  exports.apply(ctx);
  ctx.emit('session-a');
  assert.deepEqual(ctx.opened, []);
  ctx.sidebarRight.openTab = kind => ctx.opened.push(kind);
  ctx.emit('session-a');
  assert.deepEqual(ctx.opened, ['method-map']);
});

test('宿主主题探测与 iframe URL 契约（2D 纲领 + 自动跟随 + 主题）', () => {
  const { exports } = loadClient({ theme: 'light' });
  const t = exports.__test;
  assert.equal(t.hostThemePreset(), 'ice-light');
  const url = t.cockpitUrl();
  assert.ok(url.startsWith('http://127.0.0.1:8770/?'));
  assert.ok(url.includes('stream=auto') && url.includes('outline=1') && url.includes('theme=ice-light'));
  assert.equal(loadClient({ theme: 'dark' }).exports.__test.hostThemePreset(), 'ice-dark');
});

test('DSH 会话投影源以 postMessage 幂等推给 iframe', () => {
  const sent = [];
  const frame = { contentWindow: { postMessage: (msg, origin) => sent.push({ msg, origin }) } };
  const { exports } = loadClient();
  exports.__test.pushSource(frame, { type: 'thinking-map:runs-file', name: exports.__test.RUNS_FILE });
  exports.__test.pushTheme(frame, 'ice-light', { '--bg': '#fff' });
  assert.equal(sent.length, 2);
  assert.equal(sent[0].msg.name, 'dsh-current');
  assert.equal(sent[0].origin, 'http://127.0.0.1:8770');
  assert.equal(sent[1].msg.type, 'host:theme');
  assert.equal(sent[1].msg.tokens['--bg'], '#fff');
});
