import { readFileSync } from 'node:fs';
import { createContext, runInContext } from 'node:vm';
import { describe, expect, it } from 'vitest';

const assets = '../../../crates/auroraview-core/src/assets/js/core/';
const bridge = readFileSync(new URL(assets + 'event_bridge.js', import.meta.url), 'utf8');
const stub = readFileSync(new URL(assets + 'bridge_stub.js', import.meta.url), 'utf8');

describe.each([false, true])('generated host events (startup queue: %s)', queued => {
  it('preserves falsy JSON payloads and defaults only omitted data', () => {
    const messages: Array<{ event: string; detail: unknown }> = [];
    const window = {
      auroraview: undefined as { send_event(event: string, detail?: unknown): void } | undefined,
      location: { href: 'https://payload.invalid/' },
      addEventListener() {}, removeEventListener() {}, dispatchEvent() {},
      ipc: { postMessage(raw: string) { messages.push(JSON.parse(raw)); } },
    };
    const context = createContext({ window,
      document: { readyState: 'complete', addEventListener() {} },
      console: { log() {}, warn() {}, error() {}, debug() {} },
      setTimeout() { return 0; }, clearTimeout() {}, setInterval() { return 0; }, clearInterval() {},
    });
    runInContext(queued ? stub : bridge, context);
    const values = [false, 0, '', null, [], { false_value: false, zero: 0 }];
    values.forEach(value => window.auroraview!.send_event('payload.value', value));
    window.auroraview!.send_event('payload.omitted');
    if (queued) runInContext(bridge, context);
    expect(messages.filter(message => message.event === 'payload.value').map(message => message.detail)).toEqual(values);
    expect(messages.find(message => message.event === 'payload.omitted')!.detail).toEqual({});
  });
});
