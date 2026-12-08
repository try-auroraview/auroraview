/**
 * SDK E2E Tests
 *
 * Tests the SDK in a real browser environment using Playwright.
 * These tests verify that the SDK works correctly when loaded in a browser.
 */

import { test, expect } from '@playwright/test';

test.describe('SDK Browser Integration', () => {
  test.beforeEach(async ({ page }) => {
    // Navigate to test page
    await page.goto('/');
  });

  test('should load SDK in browser', async ({ page }) => {
    // Check that SDK is loaded
    const sdkLoaded = await page.evaluate(() => {
      return typeof (window as any).AuroraView !== 'undefined';
    });
    expect(sdkLoaded).toBe(true);
  });

  test('should create client instance', async ({ page }) => {
    const clientCreated = await page.evaluate(() => {
      const { createAuroraView } = (window as any).AuroraView;
      const client = createAuroraView();
      return typeof client.call === 'function' && typeof client.on === 'function';
    });
    expect(clientCreated).toBe(true);
  });

  test('built SDK owns signal connections and preserves the native event transport', async ({ page }) => {
    const result = await page.evaluate(async () => {
      const client = (window as any).AuroraView.createAuroraView();
      const bridge = (window as any).auroraview;
      const sent: unknown[] = [];
      bridge.send_event = (event: string, data: unknown) => sent.push([event, data]);
      const received: unknown[] = [];
      const first = client.signal('scene.selection');
      const second = client.signal('scene.selection');
      const scope = new AbortController();
      first.connect((data: unknown) => received.push(['first', data]), { signal: scope.signal });
      second.connect((data: unknown) => received.push(['second', data]), { once: true });
      bridge.trigger('scene.selection', { nodes: ['cube'] });
      scope.abort();
      bridge.trigger('scene.selection', { nodes: ['stale'] });
      await first.emit({ nodes: ['sphere'] });
      first.disconnect();
      second.disconnect();
      return { received, sent };
    });
    expect(result.received).toEqual([
      ['first', { nodes: ['cube'] }],
      ['second', { nodes: ['cube'] }],
    ]);
    expect(result.sent).toEqual([['scene.selection', { nodes: ['sphere'] }]]);
  });

  test('built SDK reports readiness timeouts and aborts instead of returning a missing bridge', async ({ page }) => {
    const names = await page.evaluate(async () => {
      const client = (window as any).AuroraView.createAuroraView();
      (window as any).auroraview = undefined;
      const errors: string[] = [];
      try { await client.whenReady({ timeoutMs: 10 }); }
      catch (error) { errors.push((error as Error).name); }
      const scope = new AbortController();
      scope.abort();
      try { await client.whenReady({ signal: scope.signal }); }
      catch (error) { errors.push((error as Error).name); }
      return errors;
    });
    expect(names).toEqual(['TimeoutError', 'AbortError']);
  });

  test('should handle events correctly', async ({ page }) => {
    const eventHandled = await page.evaluate(() => {
      return new Promise((resolve) => {
        const { EventEmitter } = (window as any).AuroraView;
        const emitter = new EventEmitter();

        let received = false;
        emitter.on('test', () => {
          received = true;
        });

        emitter.emit('test', { data: 'hello' });
        resolve(received);
      });
    });
    expect(eventHandled).toBe(true);
  });

  test('should support unsubscribe pattern', async ({ page }) => {
    const unsubscribeWorks = await page.evaluate(() => {
      const { EventEmitter } = (window as any).AuroraView;
      const emitter = new EventEmitter();

      let count = 0;
      const unsubscribe = emitter.on('test', () => {
        count++;
      });

      emitter.emit('test', 1);
      unsubscribe();
      emitter.emit('test', 2);

      return count === 1;
    });
    expect(unsubscribeWorks).toBe(true);
  });

  test('should handle once() correctly', async ({ page }) => {
    const onceWorks = await page.evaluate(() => {
      const { EventEmitter } = (window as any).AuroraView;
      const emitter = new EventEmitter();

      let count = 0;
      emitter.once('test', () => {
        count++;
      });

      emitter.emit('test', 1);
      emitter.emit('test', 2);
      emitter.emit('test', 3);

      return count === 1;
    });
    expect(onceWorks).toBe(true);
  });
});

test.describe('SDK Type Safety', () => {
  test.beforeEach(async ({ page }) => {
    await page.goto('/');
  });

  test('should export all required types', async ({ page }) => {
    const typesExist = await page.evaluate(() => {
      const sdk = (window as any).AuroraView;
      return (
        typeof sdk.createAuroraView === 'function' &&
        typeof sdk.EventEmitter === 'function'
      );
    });
    expect(typesExist).toBe(true);
  });
});
