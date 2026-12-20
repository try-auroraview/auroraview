import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { test } from 'node:test';
import { runInNewContext } from 'node:vm';

const source = readFileSync(new URL('../../crates/auroraview-core/src/assets/js/core/event_bridge.js', import.meta.url), 'utf8');

test('missing method rejects before expiry and registration never replays it', async () => {
  const timers = new Map();
  const sent = [];
  let nextTimer = 0;
  const window = {
    addEventListener() {},
    location: { href: 'about:blank' },
    ipc: { postMessage(raw) { sent.push(JSON.parse(raw)); } },
  };
  const document = { readyState: 'loading', addEventListener() {} };
  runInNewContext(source, {
    window, document, console,
    setTimeout(callback) { const id = ++nextTimer; timers.set(id, callback); return id; },
    clearTimeout(id) { timers.delete(id); },
    setInterval() { throw new Error('unexpected heartbeat timer'); },
    clearInterval() {},
  });
  const bridge = window.auroraview;
  const calls = () => sent.filter(message => message.type === 'call');
  const pending = bridge.call('probe.neverBound', {}, { timeout: 1000 });
  const rejected = assert.rejects(pending, {
    name: 'MethodNotFound', code: 'METHOD_NOT_FOUND',
    message: 'No handler registered for event: probe.neverBound',
  });
  assert.equal(calls().length, 1);
  assert.equal(timers.size, 1);
  bridge.trigger('__auroraview_call_result', {
    type: 'call_result', id: calls()[0].id, ok: false,
    error: {
      name: 'MethodNotFound', code: 'METHOD_NOT_FOUND',
      message: 'No handler registered for event: probe.neverBound',
    },
  });
  await rejected;
  assert.equal(timers.size, 0, 'rejection clears the timeout without advancing time');

  bridge._registerApiMethods('probe', ['neverBound']);
  assert.equal(calls().length, 1, 'publishing a binding cannot replay the rejected call');
  const retry = bridge.call('probe.neverBound', {});
  assert.equal(calls().length, 2);
  assert.notEqual(calls()[1].id, calls()[0].id);
  bridge.trigger('__auroraview_call_result', { id: calls()[1].id, ok: true, result: 'pong' });
  assert.equal(await retry, 'pong');
  assert.equal(timers.size, 0);
});
