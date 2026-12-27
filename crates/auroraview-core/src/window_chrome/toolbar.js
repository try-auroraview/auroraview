// Window chrome for trusted standalone documents. The host selects the frame policy.
(function mountAuroraChrome(config) {
  'use strict';
  if (window.top !== window || document.getElementById('auroraview-window-chrome')) return;
  const commands = window.auroraview;
  const hasCommand = commands && typeof commands.command === 'function';
  const hasIpc = window.ipc && typeof window.ipc.postMessage === 'function';
  if (!hasCommand && !hasIpc) return;
  function post(cmd, payload) {
    if (commands && typeof commands.command === 'function') {
      commands.command(cmd, payload || {});
    } else if (window.ipc && typeof window.ipc.postMessage === 'function') {
      window.ipc.postMessage(JSON.stringify({ type: 'command', cmd, payload: payload || {} }));
    }
  }
  const local = /^(about:blank|data:text\/html|file:|auroraview:|https?:\/\/auroraview\.localhost(?::\d+)?(?:\/|$))/.test(location.href);
  if (!local) {
    post('window.chrome_native');
    return;
  }
  function mount() {
    if (document.querySelector('meta[name="auroraview-window"][content="native"]')) {
      post('window.chrome_native');
      return;
    }
    if (!document.body || document.getElementById('auroraview-window-chrome')) return;
    const zh = /^zh(?:-|$)/i.test(document.documentElement.lang || navigator.language || '');
    const names = zh ? ['窗口', '最小化', '最大化', '还原', '关闭'] : ['Window', 'Minimize', 'Maximize', 'Restore', 'Close'];
    const host = document.createElement('div');
    host.id = 'auroraview-window-chrome';
    host.setAttribute('role', 'group');
    host.setAttribute('aria-label', names[0]);
    const shadow = host.attachShadow({ mode: 'open' });
    const style = document.createElement('style');
    style.textContent = __AURORA_FRAME_STYLE__;
    shadow.appendChild(style);
    const bar = document.createElement('header');
    bar.className = 'bar';
    const drag = document.createElement('div');
    drag.className = 'drag';
    const title = document.createElement('span');
    title.className = 'title';
    title.textContent = config.title || document.title || 'AuroraView';
    drag.appendChild(title);
    bar.appendChild(drag);
    function send(name, payload) { post('window.' + name, payload); }
    function button(label, name, glyph) {
      const control = document.createElement('button');
      control.setAttribute('type', 'button');
      control.className = name;
      control.setAttribute('aria-label', label);
      control.title = label;
      control.addEventListener('click', () => send(name));
      const icon = document.createElementNS('http://www.w3.org/2000/svg', 'svg');
      icon.setAttribute('viewBox', '0 0 16 16');
      icon.setAttribute('aria-hidden','true');
      const path = document.createElementNS(icon.namespaceURI,'path');
      path.setAttribute('d', glyph);
      icon.appendChild(path);
      control.appendChild(icon);
      bar.appendChild(control);
      return control;
    }
    button(names[1], 'minimize', 'M3 8h10');
    const toggle = config.resizable
      ? button(names[2], 'toggle_maximize', 'M4 3.5h8a.5.5 0 0 1 .5.5v8a.5.5 0 0 1-.5.5H4a.5.5 0 0 1-.5-.5V4a.5.5 0 0 1 .5-.5Z')
      : null;
    button(names[4], 'close', 'M3.5 3.5l9 9m-9 0l9-9');
    drag.addEventListener('mousedown', event => {
      if (event.button !== 0) return;
      event.preventDefault();
      if (event.detail === 2 && config.resizable) send('toggle_maximize');
      else if (event.detail < 2) send('start_drag');
    });
    shadow.appendChild(bar);
    if (config.resizable) {
      for (const dir of ['n','e','s','w','ne','se','sw','nw']) {
        const edge = document.createElement('div');
        edge.className = 'edge ' + dir;
        edge.setAttribute('aria-hidden', 'true');
        edge.addEventListener('mousedown', event => {
          if (event.button === 0) {
            event.preventDefault();
            send('start_resize', { direction: dir });
          }
        });
        shadow.appendChild(edge);
      }
    }
    document.body.before(host);
    if (getComputedStyle(host).position !== 'fixed' || bar.getBoundingClientRect().height < 36) {
      host.remove();
      send('chrome_native');
      return;
    }
    // Keep the application root and native hit regions separate. Never wrap or reparent user content.
    const layout = document.createElement('style');
    layout.textContent = 'html[data-auroraview-chrome="glass"] { --av-titlebar-height: 44px; scroll-padding-top: 44px; }' +
      'html[data-auroraview-chrome="glass"] > body { box-sizing: border-box; padding-top: calc(44px + var(--av-page-inset, 0px)); }';
    document.head.appendChild(layout);
    document.documentElement.setAttribute('data-auroraview-chrome', 'glass');
    if (commands && typeof commands.on === 'function') {
      commands.on('window:chrome', state => {
        if (!state) return;
        host.toggleAttribute('data-maximized', !!state.maximized);
        if (toggle) {
          const label = state.maximized ? names[3] : names[2];
          toggle.setAttribute('aria-label', label);
          toggle.title = label;
        }
        if (typeof state.title === 'string') title.textContent = state.title;
      });
    }
    send('chrome_ready');
  }
  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', mount, { once: true });
  else mount();
})(__AURORA_FRAME_CONFIG__);
