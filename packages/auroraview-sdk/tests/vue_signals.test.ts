import { afterEach, beforeEach, expect, it, vi } from 'vitest';
import { createRenderer, h, nextTick } from 'vue';
import { useAuroraSignal, useAuroraView } from '../src/adapters/vue';
import { createAuroraView, _resetClientInstance } from '../src/core/bridge';
import { getGlobalEmitter } from '../src/core/events';

// Vue's in-memory renderer exercises actual component mount/unmount hooks.
const renderer = createRenderer<object, { children: object[] }>({
  patchProp() {},
  insert(child, parent) { parent.children.push(child); },
  remove() {},
  createElement() { return { children: [] }; },
  createText() { return {}; },
  createComment() { return {}; },
  setText() {},
  setElementText() {},
  parentNode() { return null; },
  nextSibling() { return null; },
});

beforeEach(() => {
  vi.useFakeTimers();
  _resetClientInstance();
  getGlobalEmitter().clear();
  vi.stubGlobal('window', {
    addEventListener: vi.fn(),
    auroraview: { _ready: true, trigger: vi.fn(), send_event: vi.fn() },
  });
});

afterEach(() => {
  getGlobalEmitter().clear();
  vi.clearAllTimers();
  vi.useRealTimers();
  vi.unstubAllGlobals();
});

it('connects a Vue component on mount and disconnects its slots on unmount', () => {
  const slot = vi.fn();
  const other = vi.fn();
  const app = renderer.createApp({
    setup() {
      useAuroraSignal('selection', slot);
      return () => h('panel');
    },
  });
  app.mount({ children: [] });
  const independent = createAuroraView().signal('selection');
  independent.connect(other);
  window.auroraview!.trigger('selection', 'cube');
  app.unmount();
  window.auroraview!.trigger('selection', 'sphere');
  expect(slot).toHaveBeenCalledExactlyOnceWith('cube');
  expect(other.mock.calls).toEqual([['cube'], ['sphere']]);
  independent.disconnect();
  expect(getGlobalEmitter().handlerCount('selection')).toBe(0);
});

it('exposes a native readiness error without falsely marking the Vue view ready', async () => {
  const error = new Error('Native initialization failed');
  window.auroraview = { whenReady: () => Promise.reject(error) } as typeof window.auroraview;
  let state!: ReturnType<typeof useAuroraView>;
  const app = renderer.createApp({ setup() { state = useAuroraView(); return () => h('panel'); } });
  app.mount({ children: [] });
  await vi.advanceTimersByTimeAsync(1);
  await nextTick();
  expect(state.isReady.value).toBe(false);
  expect(state.error.value).toBe(error);
  app.unmount();
});

it('aborts an unfinished Vue bridge wait on unmount', async () => {
  window.auroraview = { whenReady: () => new Promise(() => {}) } as typeof window.auroraview;
  let state!: ReturnType<typeof useAuroraView>;
  const app = renderer.createApp({ setup() { state = useAuroraView(); return () => h('panel'); } });
  app.mount({ children: [] });
  app.unmount();
  await vi.advanceTimersByTimeAsync(30001);
  expect(state.isReady.value).toBe(false);
  expect(state.error.value).toBeNull();
});
