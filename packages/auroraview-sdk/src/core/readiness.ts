import type { AuroraViewBridge } from './types';

export interface ReadyOptions {
  /** Maximum wait in milliseconds, including native bridge initialization. */
  timeoutMs?: number;
  signal?: AbortSignal;
}

export function waitForBridge(options: ReadyOptions = {}): Promise<void> {
  const timeout = options.timeoutMs ?? 30000;
  if (!Number.isFinite(timeout) || timeout < 0) {
    return Promise.reject(new RangeError('timeoutMs must be finite and non-negative'));
  }
  if (typeof window === 'undefined') {
    return Promise.reject(new Error('AuroraView bridge requires a browser window'));
  }
  return new Promise((resolve, reject) => {
    let settled = false;
    let candidate: AuroraViewBridge | undefined;
    let poll: ReturnType<typeof setInterval> | undefined;
    let deadline: ReturnType<typeof setTimeout> | undefined;
    const finish = (error?: unknown, failed = false) => {
      if (settled) return;
      settled = true;
      clearInterval(poll);
      clearTimeout(deadline);
      options.signal?.removeEventListener('abort', abort);
      if (failed) reject(error);
      else resolve();
    };
    const abort = () => {
      const error = new Error('AuroraView bridge wait aborted');
      error.name = 'AbortError';
      finish(error, true);
    };
    const check = () => {
      const bridge = window.auroraview;
      if (bridge?._ready === true) {
        finish();
      } else if (bridge && bridge !== candidate) {
        candidate = bridge;
        Promise.resolve().then(() => bridge.whenReady()).then(() => {
          if (window.auroraview === bridge) finish();
        }, error => {
          if (window.auroraview === bridge) finish(error, true);
        });
      }
    };
    if (options.signal?.aborted) {
      abort();
      return;
    }
    options.signal?.addEventListener('abort', abort, { once: true });
    deadline = setTimeout(() => {
      const error = new Error('AuroraView bridge readiness timed out');
      error.name = 'TimeoutError';
      finish(error, true);
    }, timeout);
    poll = setInterval(check, 10);
    check();
  });
}
