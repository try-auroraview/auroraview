(() => {
  'use strict';
  const client = window.AuroraViewSDK.createAuroraView();
  const byId = id => document.getElementById(id);
  const button = byId('read');
  const lifetime = new AbortController();
  window.addEventListener('pagehide', () => lifetime.abort(), { once: true });

  function failure() {
    byId('nodes').replaceChildren();
    byId('count').textContent = '';
    byId('file').textContent = '场景不可用';
    byId('empty').hidden = false;
    byId('empty').textContent = '请检查 Godot 连接，再重新读取。';
    byId('status').textContent = '未能确认当前场景，已清除旧数据。';
    byId('status').className = 'error';
    button.textContent = '重试';
  }

  async function read() {
    button.disabled = true;
    byId('status').className = '';
    byId('status').textContent = '正在读取场景节点…';
    try {
      const result = await client.call('scene.tree', {});
      if (lifetime.signal.aborted) return;
      const rows = result.nodes.map(node => {
        const row = document.createElement('li');
        row.style.setProperty('--indent', Math.min(node.depth, 10) * 16 + 'px');
        const type = document.createElement('small');
        type.textContent = node.type;
        row.append(document.createTextNode(node.name), type);
        return row;
      });
      byId('file').textContent = result.scene;
      byId('count').textContent = rows.length + (result.truncated ? '+ 个节点' : ' 个节点');
      byId('nodes').replaceChildren(...rows);
      byId('empty').hidden = true;
      byId('status').textContent = '读取于 ' + new Date().toLocaleTimeString('zh-CN') + ' · 只读';
      button.textContent = '刷新场景';
    } catch {
      if (!lifetime.signal.aborted) failure();
    } finally {
      button.disabled = lifetime.signal.aborted;
    }
  }

  button.addEventListener('click', read, { signal: lifetime.signal });
  client.whenReady({ timeoutMs: 8000, signal: lifetime.signal })
    .then(() => client.call('host.context', {}))
    .then(context => {
      if (lifetime.signal.aborted) return;
      byId('version').textContent = 'Godot ' + context.version.split('-')[0];
      byId('file').textContent = context.scene;
      byId('empty').textContent = '读取当前场景，查看节点层级和类型。';
      byId('status').textContent = '已连接 · 只读访问';
      button.disabled = false;
    }).catch(() => {
      if (lifetime.signal.aborted) return;
      failure();
      button.disabled = false;
    });
})();
