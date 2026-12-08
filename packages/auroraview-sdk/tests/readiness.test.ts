import { afterEach, beforeEach, expect, it, vi } from 'vitest';
import { waitForBridge } from '../src/core/readiness';

beforeEach(() => {
  vi.useFakeTimers();
  vi.stubGlobal('window', { auroraview: undefined });
});

afterEach(() => {
  vi.clearAllTimers();
  vi.useRealTimers();
  vi.unstubAllGlobals();
});

it('handles a bridge appearing after subscription and releases wait timers', async () => {
  const ready = waitForBridge();
  window.auroraview = { _ready: true } as typeof window.auroraview;
  await vi.advanceTimersByTimeAsync(10);
  await ready;
  expect(vi.getTimerCount()).toBe(0);
});

it('bounds a native readiness promise that never completes', async () => {
  window.auroraview = { _ready: false, whenReady: () => new Promise(() => {}) } as typeof window.auroraview;
  const ready = waitForBridge({ timeoutMs: 50 });
  const rejected = expect(ready).rejects.toMatchObject({ name: 'TimeoutError' });
  await vi.advanceTimersByTimeAsync(50);
  await rejected;
  expect(vi.getTimerCount()).toBe(0);
});

it('propagates native startup errors', async () => {
  const error = new Error('Host startup failed');
  window.auroraview = { whenReady: () => Promise.reject(error) } as typeof window.auroraview;
  await expect(waitForBridge()).rejects.toBe(error);
  expect(vi.getTimerCount()).toBe(0);
});

it('preserves an undefined native rejection as a failure', async () => {
  window.auroraview = { whenReady: () => Promise.reject(undefined) } as typeof window.auroraview;
  await expect(waitForBridge()).rejects.toBeUndefined();
  expect(vi.getTimerCount()).toBe(0);
});

it('ignores completion from a replaced native bridge', async () => {
  let complete!: () => void;
  const old = { whenReady: () => new Promise<void>(resolve => { complete = resolve; }) };
  window.auroraview = old as typeof window.auroraview;
  let resolved = false;
  const ready = waitForBridge().then(() => { resolved = true; });
  await Promise.resolve();
  window.auroraview = undefined;
  complete();
  await vi.advanceTimersByTimeAsync(20);
  expect(resolved).toBe(false);
  window.auroraview = { _ready: true } as typeof window.auroraview;
  await vi.advanceTimersByTimeAsync(10);
  await ready;
  expect(vi.getTimerCount()).toBe(0);
});

it.each([false, true])('cancels a readiness scope (already aborted: %s)', async (already) => {
  const scope = new AbortController();
  if (already) scope.abort();
  const ready = waitForBridge({ signal: scope.signal });
  if (!already) scope.abort();
  await expect(ready).rejects.toMatchObject({ name: 'AbortError' });
  expect(vi.getTimerCount()).toBe(0);
});

it.each([-1, Infinity, NaN])('rejects invalid timeout %s', async (timeoutMs) => {
  await expect(waitForBridge({ timeoutMs })).rejects.toBeInstanceOf(RangeError);
});

it('reports a missing browser during server rendering', async () => {
  vi.stubGlobal('window', undefined);
  await expect(waitForBridge()).rejects.toThrow('browser window');
});
