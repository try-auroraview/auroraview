import assert from 'node:assert/strict';
import { once } from 'node:events';
import { fileURLToPath } from 'node:url';
import { Worker } from 'node:worker_threads';
import test from 'node:test';
import { createClient } from '../index.js';

const windows = process.platform === 'win32';
const assets = fileURLToPath(new URL('../../../examples/native_client/', import.meta.url));

test('invalid configuration rejects without leaving a native client', { skip: !windows }, async () => {
  await assert.rejects(createClient({ content: { kind: 'html', value: '' }, width: 0 }), { code: 'AV_1' });
});

test('static assets round-trip RPC, rejection and events without Python', { skip: !windows, timeout: 60000 }, async t => {
  const client = await createClient({
    content: { kind: 'assets', value: assets }, visible: false,
    events: ['client.result', 'client.error', 'client.notice'],
    bindings: {
      'api.echo': async params => ({ ...params, host: 'node' }),
      'api.fail': () => { const error = new Error('test rejection'); error.code = 'EXPECTED'; throw error; },
    },
  });
  t.after(() => client.close());
  const result = once(client, 'client.result', { signal: AbortSignal.timeout(30000) });
  const rejected = once(client, 'client.error', { signal: AbortSignal.timeout(30000) });
  assert.deepEqual((await result)[0], { text: 'native round trip', value: 7, host: 'node' });
  assert.equal((await rejected)[0].code, 'EXPECTED');
  const notice = once(client, 'client.notice', { signal: AbortSignal.timeout(30000) });
  await client.setSize(640, 480);
  await client.send('host.notice', { seen: true });
  assert.deepEqual((await notice)[0], { seen: true });
  await client.bind('api.late', params => params);
  await client.unbind('api.late');
  let closes = 0;
  client.on('close', () => closes++);
  await Promise.all([client.close(), client.close()]);
  assert.equal(client.closed, true);
  assert.equal(closes, 1);
  await assert.rejects(client.send('late'), /closed/);
});

test('worker termination shuts down its native owner', { skip: !windows, timeout: 60000 }, async () => {
  const worker = new Worker(new URL('./worker.js', import.meta.url));
  await once(worker, 'message', { signal: AbortSignal.timeout(30000) });
  assert.equal(await worker.terminate(), 1);
});

test('non-Error handler failures reject the frontend call', { skip: !windows, timeout: 30000 }, async t => {
  const client = await createClient({
    content: { kind: 'html', value: `<script>window.auroraview.whenReady().then(async () => {
      try { await window.auroraview.call('api.fail', {}); }
      catch (error) { window.auroraview.send_event('failure', {code:error.code, message:error.message}); }
    });</script>` },
    visible: false, events: ['failure'], bindings: { 'api.fail': () => { throw null; } },
  });
  t.after(() => client.close());
  const [error] = await once(client, 'failure', { signal: AbortSignal.timeout(15000) });
  assert.deepEqual(error, { code: 'HANDLER_ERROR', message: 'null' });
});
