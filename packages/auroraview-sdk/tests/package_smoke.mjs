import assert from 'node:assert/strict';
import { createRequire } from 'node:module';

const listeners = new EventTarget();
const sent = [];
globalThis.window = {
  addEventListener: listeners.addEventListener.bind(listeners),
  auroraview: { _ready: true, trigger() {}, send_event: (...args) => sent.push(args) },
};

const esm = await import('../dist/index.js');
const cjs = createRequire(import.meta.url)('../dist/index.cjs');
const first = esm.createAuroraView();
const second = cjs.createAuroraView();
assert.equal(first, second, 'ESM and CJS consumers must share the same client');
assert.equal(esm.getGlobalEmitter(), cjs.getGlobalEmitter());
const values = [];
const one = first.signal('package.signal');
const two = second.signal('package.signal');
one.connect(value => values.push(['esm', value]));
two.connect(value => values.push(['cjs', value]));
window.auroraview.trigger('package.signal', 42);
one.disconnect();
window.auroraview.trigger('package.signal', 43);
await two.emit({ value: 44 });
two.disconnect();
assert.deepEqual(values, [['esm', 42], ['cjs', 42], ['cjs', 43]]);
assert.deepEqual(sent, [['package.signal', { value: 44 }]]);
assert.equal(esm.getGlobalEmitter().handlerCount('package.signal'), 0);
console.log('Built ESM/CJS client and signal ownership contracts passed');
