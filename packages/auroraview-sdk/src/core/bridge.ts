/**
 * AuroraView SDK Bridge Client
 *
 * Provides a type-safe wrapper around the native bridge API.
 */

import { EventEmitter, getGlobalEmitter } from './events';
import { getRealm } from './realm';
import { createSignal, type AuroraSignal } from './signals';
import { waitForBridge, type ReadyOptions } from './readiness';
import type {
  EventHandler,
  Unsubscribe,
  AuroraViewBridge,
  AuroraViewConfig,
  FileSystemAPI,

  DialogAPI,
  ClipboardAPI,
  ShellAPI,
  AuroraViewState,
  ResizeDirection,
} from './types';

/**
 * AuroraView client interface
 */
export interface AuroraViewClient {
  /** Call a Python method (RPC-style) */
  call<T = unknown>(method: string, params?: unknown): Promise<T>;

  /** Invoke a plugin command */
  invoke<T = unknown>(cmd: string, args?: Record<string, unknown>): Promise<T>;

  /** Send an event to Python (fire-and-forget) */
  emit(event: string, data?: unknown): void;

  /** Send a zero-roundtrip native host command */
  command(cmd: string, payload?: Record<string, unknown>): void;

  /** Start native edge or corner resize for a frameless window */
  startResize(direction: ResizeDirection): void;

  /** Subscribe to an event from Python */
  on<T = unknown>(event: string, handler: EventHandler<T>): Unsubscribe;

  /** Subscribe to an event once */
  once<T = unknown>(event: string, handler: EventHandler<T>): Unsubscribe;

  /** Unsubscribe from an event */
  off(event: string, handler?: EventHandler): void;

  /** Check if bridge is ready */
  isReady(): boolean;

  /** Wait for bridge to be ready */
  whenReady(options?: ReadyOptions): Promise<AuroraViewClient>;

  /** Create an owned, typed signal using the existing host event transport. */
  signal<T = unknown>(event: string): AuroraSignal<T>;

  /** Configure timeouts and health strategy */
  setConfig(config: AuroraViewConfig): void;


  /** Get the raw bridge object */
  getRawBridge(): AuroraViewBridge | undefined;

  /** File system API */
  readonly fs: FileSystemAPI | undefined;

  /** Dialog API */
  readonly dialog: DialogAPI | undefined;

  /** Clipboard API */
  readonly clipboard: ClipboardAPI | undefined;

  /** Shell API */
  readonly shell: ShellAPI | undefined;

  /** Shared state */
  readonly state: AuroraViewState | undefined;
}

/**
 * Internal client implementation
 */
class AuroraViewClientImpl implements AuroraViewClient {
  private events: EventEmitter;
  private interceptInstalled = false;
  private watchingBridge = false;

  constructor() {
    this.events = getGlobalEmitter();
    this.installTriggerIntercept();
  }

  /**
   * Install intercept on window.auroraview.trigger to forward events
   */
  private installTriggerIntercept(): void {
    if (typeof window === 'undefined') return;

    const self = this;

    const install = () => {
      const bridge = window.auroraview;
      if (!bridge) return;

      // Check if we've already wrapped this trigger function
      // eslint-disable-next-line @typescript-eslint/no-explicit-any
      if ((bridge.trigger as any)?._sdkWrapped) {
        self.interceptInstalled = true;
        return;
      }

      const originalTrigger = bridge.trigger;
      const wrappedTrigger = function(event: string, detail?: unknown) {
        // Call original trigger first
        originalTrigger?.call(bridge, event, detail);
        // Forward to our event system
        self.events.emit(event, detail);
      };
      // Mark as wrapped to prevent double-wrapping
      // eslint-disable-next-line @typescript-eslint/no-explicit-any
      (wrappedTrigger as any)._sdkWrapped = true;
      bridge.trigger = wrappedTrigger;

      self.interceptInstalled = true;
    };

    // Install immediately if bridge available
    if (window.auroraview) {
      install();
    }

    if (this.watchingBridge) return;
    this.watchingBridge = true;

    // Also listen for auroraviewready event to handle late initialization
    window.addEventListener('auroraviewready', () => {
      install();
    });

    // Fallback: check periodically in case the event was missed
    if (!this.interceptInstalled) {
      const checkInterval = setInterval(() => {
        if (window.auroraview) {
          install();
          if (self.interceptInstalled) {
            clearInterval(checkInterval);
          }
        }
      }, 50);

      // Stop checking after 10 seconds
      setTimeout(() => clearInterval(checkInterval), 10000);
    }
  }

  call<T = unknown>(method: string, params?: unknown): Promise<T> {
    const bridge = window.auroraview;
    if (!bridge) {
      return Promise.reject(new Error('AuroraView bridge not available'));
    }
    return bridge.call<T>(method, params);
  }

  invoke<T = unknown>(cmd: string, args?: Record<string, unknown>): Promise<T> {
    const bridge = window.auroraview;
    if (!bridge) {
      return Promise.reject(new Error('AuroraView bridge not available'));
    }
    return bridge.invoke<T>(cmd, args);
  }

  emit(event: string, data?: unknown): void {
    const bridge = window.auroraview;
    if (bridge) {
      bridge.send_event(event, data);
    }
  }

  command(cmd: string, payload?: Record<string, unknown>): void {
    window.auroraview?.command?.(cmd, payload);
  }

  startResize(direction: ResizeDirection): void {
    window.auroraview?.startResize?.(direction);
  }

  on<T = unknown>(event: string, handler: EventHandler<T>): Unsubscribe {
    return this.events.on(event, handler);
  }

  once<T = unknown>(event: string, handler: EventHandler<T>): Unsubscribe {
    return this.events.once(event, handler);
  }

  off(event: string, handler?: EventHandler): void {
    this.events.off(event, handler);
  }

  isReady(): boolean {
    return typeof window !== 'undefined' && window.auroraview?._ready === true;
  }

  async whenReady(options?: ReadyOptions): Promise<AuroraViewClient> {
    await waitForBridge(options);
    this.installTriggerIntercept();
    return this;
  }

  signal<T = unknown>(event: string): AuroraSignal<T> {
    return createSignal<T>(this, event);
  }

  setConfig(config: AuroraViewConfig): void {
    const bridge = window.auroraview;
    if (bridge?.setConfig) {
      bridge.setConfig(config);
    }
  }

  getRawBridge(): AuroraViewBridge | undefined {
    return window.auroraview;
  }


  get fs(): FileSystemAPI | undefined {
    return window.auroraview?.fs;
  }

  get dialog(): DialogAPI | undefined {
    return window.auroraview?.dialog;
  }

  get clipboard(): ClipboardAPI | undefined {
    return window.auroraview?.clipboard;
  }

  get shell(): ShellAPI | undefined {
    return window.auroraview?.shell;
  }

  get state(): AuroraViewState | undefined {
    return window.auroraview?.state;
  }
}

// tsup emits separate framework and ESM/CJS bundles. Share one client per realm.
const CLIENT_KEY = Symbol.for('@auroraview/sdk.client.v1');
type ClientGlobal = typeof globalThis & { [CLIENT_KEY]?: AuroraViewClient };

/**
 * Create or get the AuroraView client instance
 */
export function createAuroraView(): AuroraViewClient {
  const root = getRealm() as ClientGlobal;
  return root[CLIENT_KEY] ?? (root[CLIENT_KEY] = new AuroraViewClientImpl());
}

/**
 * Get the AuroraView client instance (alias for createAuroraView)
 */
export function getAuroraView(): AuroraViewClient {
  return createAuroraView();
}

/**
 * Reset the singleton instance (for testing only)
 * @internal
 */
export function _resetClientInstance(): void {
  delete (getRealm() as ClientGlobal)[CLIENT_KEY];
}
