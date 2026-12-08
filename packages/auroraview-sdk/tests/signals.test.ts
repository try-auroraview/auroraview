import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { createAuroraView, _resetClientInstance } from '../src/core/bridge';
import { getGlobalEmitter } from '../src/core/events';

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
  _resetClientInstance();
  getGlobalEmitter().clear();
  vi.clearAllTimers();
  vi.useRealTimers();
  vi.unstubAllGlobals();
});

describe('owned host signals', () => {
  it('receives native trigger payloads and emits through the same host transport', async () => {
    const signal = createAuroraView().signal<{ ids: string[] }>('scene.selection');
    const slot = vi.fn();
    const disconnect = signal.connect(slot);
    const payload = { ids: ['cube'] };
    window.auroraview!.trigger('scene.selection', payload);
    expect(slot).toHaveBeenCalledExactlyOnceWith(payload);
    await signal.emit(payload);
    expect(window.auroraview!.send_event).toHaveBeenCalledWith('scene.selection', payload);
    disconnect();
    disconnect();
    window.auroraview!.trigger('scene.selection', payload);
    expect(slot).toHaveBeenCalledTimes(1);
  });

  it('disconnects only its own slots when multiple panels share an event', () => {
    const client = createAuroraView();
    const first = client.signal('scene.changed');
    const second = client.signal('scene.changed');
    const slot = vi.fn();
    first.connect(slot);
    second.connect(slot);
    first.disconnect(slot);
    window.auroraview!.trigger('scene.changed', 42);
    expect(slot).toHaveBeenCalledExactlyOnceWith(42);
    second.disconnect();
    expect(getGlobalEmitter().handlerCount('scene.changed')).toBe(0);
  });

  it('removes once slots before reentrant native delivery', () => {
    const signal = createAuroraView().signal('once');
    const slot = vi.fn(() => window.auroraview!.trigger('once', 'recursive'));
    signal.connect(slot, { once: true });
    window.auroraview!.trigger('once', 'initial');
    expect(slot).toHaveBeenCalledExactlyOnceWith('initial');
    expect(getGlobalEmitter().handlerCount('once')).toBe(0);
  });

  it('owns repeated connections independently and cancels them by scope', () => {
    const signal = createAuroraView().signal('scope');
    const scope = new AbortController();
    const slot = vi.fn();
    const disconnect = signal.connect(slot, { signal: scope.signal });
    signal.connect(slot, { signal: scope.signal });
    disconnect();
    window.auroraview!.trigger('scope', null);
    expect(slot).toHaveBeenCalledTimes(1);
    scope.abort();
    signal.connect(slot, { signal: scope.signal });
    expect(getGlobalEmitter().handlerCount('scope')).toBe(0);
    signal.disconnect(slot);
  });

  it('cannot let an old unsubscribe remove a reopened panel subscription', () => {
    const client = createAuroraView();
    const previous = client.on('reopened', () => {});
    client.off('reopened');
    const current = vi.fn();
    client.on('reopened', current);
    previous();
    window.auroraview!.trigger('reopened', 'current');
    expect(current).toHaveBeenCalledExactlyOnceWith('current');
  });

  it('delays connections created during delivery until the next event', () => {
    const signal = createAuroraView().signal('delivery');
    const late = vi.fn();
    signal.connect(() => signal.connect(late), { once: true });
    window.auroraview!.trigger('delivery', 1);
    expect(late).not.toHaveBeenCalled();
    window.auroraview!.trigger('delivery', 2);
    expect(late).toHaveBeenCalledExactlyOnceWith(2);
    signal.disconnect();
  });

  it('rejects empty signal names', () => {
    expect(() => createAuroraView().signal('  ')).toThrow(TypeError);
  });

  it('does not deliver to a listener removed by an earlier slot', () => {
    const client = createAuroraView();
    let disconnect = () => {};
    client.on('closing', () => disconnect());
    const slot = vi.fn();
    disconnect = client.on('closing', slot);
    window.auroraview!.trigger('closing', 'closed');
    expect(slot).not.toHaveBeenCalled();
  });

  it('rejects emission after readiness fails or the bridge becomes unavailable', async () => {
    const client = createAuroraView();
    const signal = client.signal('failed');
    const error = new Error('Host stopped');
    vi.spyOn(client, 'whenReady').mockRejectedValueOnce(error);
    await expect(signal.emit(null)).rejects.toBe(error);
    vi.spyOn(client, 'isReady').mockReturnValue(false);
    await expect(signal.emit(null)).rejects.toThrow('bridge not ready');
    expect(window.auroraview!.send_event).not.toHaveBeenCalled();
  });
});
