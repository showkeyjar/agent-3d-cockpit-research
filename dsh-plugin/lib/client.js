/**
 * client.js — DSH 浏览器侧常驻「方法地图」面板（dual-face 插件的 client 半身）。
 *
 * 通过 DSH 公开的右侧栏扩展路径注册页面 tab：
 *   ctx.sidebarRightTabs.register(...)  +  ctx.slots.register('sidebar.right.pane.tab', Body)
 * 并在屏幕上的会话挂载后自动 ctx.sidebarRight.openTab 一次，
 * 之后面板常驻、随会话切换保持挂载（keepMounted: true），iframe 自 1.5s 跟随真实会话流。
 *
 * 与宿主主题契约一致（v0.9.78）：初始 URL 带 theme=ice-<明暗>，
 * 并响应 iframe 的 host:theme-query / 定时推送 host:theme token，由宿主 token 决定配色。
 * 与 host 半身的会话桥：接收 {type:'thinking-map:runs-file', name} 或
 * {type:'thinking-map:url', url}，幂等推给 iframe，不写会话、不改账本。
 */
window.__ModuleLoader__.load({
  id: `@xidong-ai/dsh-thinking-map`,
  factory: require => {
    const module = { exports: {} };
    const exports = module.exports;
    const React = require('react');

    const TAB_ID = '@xidong-ai/dsh-thinking-map/method-map';
    const TAB_KIND = 'method-map';
    const BACKEND = 'http://127.0.0.1:8770';
    const RUNS_FILE = 'dsh-current';
    const DEFAULT_QUERY = 'stream=auto&outline=1&tail=6&tools=2&standalone=1';
    const TOKEN_KEYS = ['--bg', '--panel', '--text', '--cyan', '--green', '--hot', '--border', '--muted'];

    function hostThemePreset(doc = typeof document === 'undefined' ? null : document, win = typeof window === 'undefined' ? null : window) {
      try {
        const root = doc?.documentElement;
        const attr = String(root?.dataset?.theme || root?.getAttribute?.('data-theme') || '').toLowerCase();
        if (attr.includes('light')) return 'ice-light';
        if (attr.includes('amber')) return 'ice-amber';
        if (attr.includes('dark')) return 'ice-dark';
        if (root?.classList?.contains('light')) return 'ice-light';
        if (win?.matchMedia?.('(prefers-color-scheme: light)').matches) return 'ice-light';
      } catch { /* 探测失败退回默认深色 */ }
      return 'ice-dark';
    }

    function hostTokens(doc = typeof document === 'undefined' ? null : document) {
      try {
        const style = doc?.defaultView?.getComputedStyle?.(doc.documentElement);
        const tokens = {};
        if (style) {
          for (const k of TOKEN_KEYS) {
            const v = style.getPropertyValue(k).trim();
            if (v) tokens[k] = v;
          }
        }
        return tokens;
      } catch { return {}; }
    }

    function cockpitUrl(preset = hostThemePreset()) {
      return `${BACKEND}/?${DEFAULT_QUERY}&theme=${encodeURIComponent(preset)}`;
    }

    function pushTheme(frame, preset = hostThemePreset(), tokens = hostTokens()) {
      try { frame?.contentWindow?.postMessage({ type: 'host:theme', preset, tokens }, BACKEND); }
      catch { /* 跨域/未就绪时静默，下一次心跳重试 */ }
    }

    function pushSource(frame, source) {
      if (!source) return;
      try { frame?.contentWindow?.postMessage(source, BACKEND); }
      catch { /* 同上 */ }
    }

    function MethodMapBody() {
      const frameRef = React.useRef(null);
      const sourceRef = React.useRef({ type: 'thinking-map:runs-file', name: RUNS_FILE });
      const [src] = React.useState(() => cockpitUrl());

      React.useEffect(() => {
        const onMessage = ev => {
          const d = ev?.data;
          if (!d || typeof d !== 'object') return;
          if (d.type === 'thinking-map:runs-file' || d.type === 'thinking-map:url') {
            sourceRef.current = d;
            pushSource(frameRef.current, d);
          } else if (d.type === 'host:theme-query') {
            pushTheme(frameRef.current);
          }
        };
        window.addEventListener('message', onMessage);
        const timer = setInterval(() => {
          pushTheme(frameRef.current);
          pushSource(frameRef.current, sourceRef.current);
        }, 2500);
        return () => {
          window.removeEventListener('message', onMessage);
          clearInterval(timer);
        };
      }, []);

      const onLoad = () => {
        pushTheme(frameRef.current);
        pushSource(frameRef.current, sourceRef.current);
      };

      return React.createElement('iframe', {
        ref: frameRef,
        src,
        title: '方法地图 · 思维纲领',
        onLoad,
        style: { width: '100%', height: '100%', border: '0', display: 'block', background: 'transparent' },
      });
    }

    function apply(ctx) {
      ctx.effect(() => ctx.sidebarRightTabs.register({
        id: TAB_ID,
        kind: TAB_KIND,
        title: () => '方法地图',
        keepMounted: true,
      }), 'thinking-map: tab type');

      const registerBody = () => ctx.slots.register(
        { name: 'sidebar.right.pane.tab', key: TAB_ID }, MethodMapBody,
      );
      ctx.effect(() => ctx.slots.inject
        ? ctx.slots.inject('sidebar.right.pane.tab', registerBody)
        : registerBody(), 'thinking-map: tab body');

      // 会话挂载后自动打开一次；store 尚未就绪时 openTab 会抛，等下一次 mounted 通知重试。
      ctx.effect(() => {
        const sr = ctx.sidebarRight;
        const mounted = sr?.mounted;
        if (!mounted) return () => {};
        const opened = new Set();
        const tryOpen = () => {
          const sid = mounted.getSnapshot?.();
          if (!sid || opened.has(sid)) return;
          try {
            sr.openTab(TAB_KIND);
            opened.add(sid);
          } catch { /* 等待会话 store 就绪 */ }
        };
        const unsub = mounted.subscribe?.(tryOpen);
        tryOpen();
        return () => {
          if (typeof unsub === 'function') unsub();
          opened.clear();
        };
      }, 'thinking-map: auto open');
    }

    exports.inject = ['slots', 'sidebarRightTabs', 'sidebarRight'];
    exports.apply = apply;
    exports.__test = {
      TAB_ID, TAB_KIND, BACKEND, RUNS_FILE, DEFAULT_QUERY, TOKEN_KEYS,
      hostThemePreset, hostTokens, cockpitUrl, pushTheme, pushSource, MethodMapBody,
    };
    return module.exports;
  },
});
