/**
 * AuroraView Event Bridge - Core JavaScript API
 *
 * This script provides the core event bridge between JavaScript and Python.
 * It is injected at WebView initialization and persists across navigations.
 *
 * @module event_bridge
 */

(function () {
  'use strict';

  // Debug mode: controlled by window.__AURORAVIEW_DEBUG__ or injected by Rust
  // Default to false for production to reduce console noise
  const DEBUG = !!(window as { __AURORAVIEW_DEBUG__?: boolean }).__AURORAVIEW_DEBUG__;

  // Helper for debug logging (only logs when DEBUG is true)
  function debugLog(...args: unknown[]): void {
    if (DEBUG) {
      console.log('[AuroraView]', ...args);
    }
  }

  debugLog('Initializing event bridge...');

  // Check if already initialized (prevent double initialization)
  if (window.auroraview && window.auroraview._ready) {
    debugLog('Event bridge already initialized, skipping');
    return;
  }

  // Preserve any pending calls from stub if it exists
  const pendingFromStub =
    window.auroraview && window.auroraview._pendingCalls
      ? window.auroraview._pendingCalls.slice()
      : [];

  // Ready callbacks for whenReady() API
  let readyCallbacks: Array<(av: typeof window.auroraview) => void> = [];

  // Event handlers registry for Python -> JS communication
  const eventHandlers = new Map<string, Set<(data: unknown) => void>>();

  // Pending call registry for auroraview.call Promise resolution
  let auroraviewCallIdCounter = 0;
  const auroraviewPendingCalls = new Map<
    string,
    { resolve: (value: unknown) => void; reject: (error: Error) => void; timeoutId?: ReturnType<typeof setTimeout> }
  >();

  // Default timeout for pending calls (30 seconds)
  const DEFAULT_CALL_TIMEOUT_MS = 30000;

  type AuroraViewConfig = {
    callTimeoutMs?: number;
    backendFailFast?: boolean;
    heartbeatTimeoutMs?: number;
  };

  const config: Required<AuroraViewConfig> = {
    callTimeoutMs: DEFAULT_CALL_TIMEOUT_MS,
    backendFailFast: true,
    heartbeatTimeoutMs: 0,
  };

  function applyConfig(partial?: AuroraViewConfig): void {
    if (!partial) return;
    if (typeof partial.callTimeoutMs === 'number') {
      config.callTimeoutMs = partial.callTimeoutMs;
    }
    if (typeof partial.backendFailFast === 'boolean') {
      config.backendFailFast = partial.backendFailFast;
    }
    if (typeof partial.heartbeatTimeoutMs === 'number') {
      config.heartbeatTimeoutMs = partial.heartbeatTimeoutMs;
    }
  }

  applyConfig((window as unknown as { __AURORAVIEW_CONFIG__?: AuroraViewConfig }).__AURORAVIEW_CONFIG__);

  let lastHealthTs = Date.now();
  let hasHealthSignal = false;
  let heartbeatTimer: ReturnType<typeof setInterval> | null = null;


  function ensureHeartbeatMonitor(): void {
    if (config.heartbeatTimeoutMs <= 0) {
      if (heartbeatTimer) {
        clearInterval(heartbeatTimer);
        heartbeatTimer = null;
      }
      return;
    }
    if (heartbeatTimer) return;
    heartbeatTimer = setInterval(() => {
      if (!backendHealthy || !hasHealthSignal) return;
      const now = Date.now();

      if (now - lastHealthTs > config.heartbeatTimeoutMs) {
        markBackendUnhealthy('heartbeat timeout');
      }
    }, Math.max(500, Math.floor(config.heartbeatTimeoutMs / 2)));
  }

  ensureHeartbeatMonitor();

  // Backend health state (used for fail-fast behavior)
  let backendHealthy = true;

  // Fatal error keywords that should trigger fail-fast behavior
  const FATAL_ERROR_KEYWORDS = [
    'process has exited',
    'backend ready timeout',
    'stdout closed',
    'connection lost',
    'fatal error',
    'crash',
  ];

  function isFatalError(message: string): boolean {
    const lowerMessage = message.toLowerCase();
    return FATAL_ERROR_KEYWORDS.some(keyword => lowerMessage.includes(keyword));
  }

  function describeBackendError(detail: unknown): string {
    if (typeof detail === 'string') return detail;
    if (detail && typeof detail === 'object') {
      const maybeMessage = (detail as { message?: unknown }).message;
      if (typeof maybeMessage === 'string') return maybeMessage;
      try {
        return JSON.stringify(detail);
      } catch {
        return '[unserializable backend error]';
      }
    }
    return 'unknown backend error';
  }

  function markBackendUnhealthy(detail?: unknown): void {
    const reason = describeBackendError(detail);
    
    // Only log as error and clear pending calls for fatal errors
    // Non-fatal errors (like stderr debug output) should not disrupt IPC
    if (isFatalError(reason)) {
      if (backendHealthy) {
        backendHealthy = false;
        console.error('[AuroraView] Fatal backend error:', reason, detail ?? '');
        clearAllPendingCalls(`backend unavailable: ${reason}`);
      }
    } else {
      // Non-fatal error: log but don't clear pending calls
      console.error('[AuroraView] Backend error received:', detail ?? '');
    }
  }

  function markBackendHealthy(): void {
    lastHealthTs = Date.now();
    if (backendHealthy) return;
    backendHealthy = true;
    debugLog('Backend marked healthy');
  }



  /**
   * Generate unique call ID for Promise tracking
   */
  function auroraviewGenerateCallId(): string {
    auroraviewCallIdCounter += 1;
    return 'av_call_' + Date.now() + '_' + auroraviewCallIdCounter;
  }

  /**
   * Register a pending call with optional timeout
   */
  function registerPendingCall(
    id: string,
    resolve: (value: unknown) => void,
    reject: (error: Error) => void,
    timeoutMs?: number
  ): void {
    const timeout = timeoutMs ?? config.callTimeoutMs;

    const timeoutId = setTimeout(() => {
      const pending = auroraviewPendingCalls.get(id);
      if (pending) {
        auroraviewPendingCalls.delete(id);
        const error = new Error(`AuroraView call timed out after ${timeout}ms`) as Error & { code?: string };
        error.name = 'TimeoutError';
        error.code = 'TIMEOUT';
        pending.reject(error);
        console.warn('[AuroraView] Call timed out:', id);
      }
    }, timeout);

    auroraviewPendingCalls.set(id, { resolve, reject, timeoutId });
  }

  /**
   * Clear all pending calls (e.g., on page unload)
   */
  function clearAllPendingCalls(reason: string): void {
    const count = auroraviewPendingCalls.size;
    if (count > 0) {
      debugLog('Clearing', count, 'pending calls:', reason);
      auroraviewPendingCalls.forEach((pending, id) => {
        if (pending.timeoutId) {
          clearTimeout(pending.timeoutId);
        }
        const error = new Error(`AuroraView call cancelled: ${reason}`) as Error & { code?: string };
        error.name = 'CancelledError';
        error.code = 'CANCELLED';
        pending.reject(error);
      });
      auroraviewPendingCalls.clear();
    }
  }

  // Register cleanup on page unload
  window.addEventListener('beforeunload', () => {
    clearAllPendingCalls('page unloading');
  });

  /**
   * Handle call_result events coming back from Python (Python -> JS)
   */
  function handleCallResult(detail: {
    id?: string;
    ok?: boolean;
    result?: unknown;
    error?: { name?: string; message?: string; code?: string | number; data?: unknown };
  }): void {
    try {
      const id = detail && detail.id;

      if (!id) {
        console.warn('[AuroraView] call_result without id:', detail);
        return;
      }

      const pending = auroraviewPendingCalls.get(id);
      if (!pending) {
        console.warn('[AuroraView] No pending call for id:', id);
        return;
      }

      // Clear the timeout timer
      if (pending.timeoutId) {
        clearTimeout(pending.timeoutId);
      }

      auroraviewPendingCalls.delete(id);

      if (detail.ok) {
        pending.resolve(detail.result);
      } else {
        const errInfo = detail.error || {};
        const error = new Error(errInfo.message || 'AuroraView call failed') as Error & {
          code?: string | number;
          data?: unknown;
        };
        if (errInfo.name) error.name = errInfo.name;
        if (errInfo.code !== undefined) error.code = errInfo.code;
        if (errInfo.data !== undefined) error.data = errInfo.data;
        pending.reject(error);
      }
    } catch (e) {
      console.error('[AuroraView] Error handling call_result:', e);
    }
  }

  /**
   * Primary AuroraView bridge API
   */
  window.auroraview = {
    /**
     * High-level call API (JS -> Python, Promise-based)
     * @param method - The method to call
     * @param params - Optional parameters
     * @param options - Optional call options (e.g., timeout)
     */
    call: function <T = unknown>(method: string, params?: unknown, options?: { timeout?: number }): Promise<T> {
      debugLog('Calling Python method via auroraview.call:', method, DEBUG ? params : '(params hidden)');
      if (config.backendFailFast && !backendHealthy) {
        const error = new Error('AuroraView backend unavailable') as Error & { code?: string };
        error.name = 'BackendUnavailableError';
        error.code = 'BACKEND_UNAVAILABLE';
        return Promise.reject(error);
      }

      return new Promise(function (resolve, reject) {
        const id = auroraviewGenerateCallId();
        // Register with timeout support
        registerPendingCall(
          id,
          resolve as (value: unknown) => void,
          reject,
          options?.timeout
        );


        try {
          const payload: { type: string; id: string; method: string; params?: unknown } = {
            type: 'call',
            id: id,
            method: method,
          };
          if (typeof params !== 'undefined') {
            payload.params = params;
          }
          window.ipc!.postMessage(JSON.stringify(payload));
        } catch (e) {
          // Clean up pending call on error
          const pending = auroraviewPendingCalls.get(id);
          if (pending?.timeoutId) {
            clearTimeout(pending.timeoutId);
          }
          auroraviewPendingCalls.delete(id);
          console.error('[AuroraView] Failed to send call via IPC:', e);
          reject(e);
        }
      });
    },

    /**
     * Send event to Python (JS -> Python, fire-and-forget)
     */
    send_event: function (event: string, detail?: unknown): void {
      try {
        const payload = {
          type: 'event',
          event: event,
          detail: detail === undefined ? {} : detail,
        };
        window.ipc!.postMessage(JSON.stringify(payload));
        debugLog('Event sent:', event, DEBUG ? detail : '(detail hidden)');
      } catch (e) {
        console.error('[AuroraView] Failed to send event:', e);
      }
    },

    /**
     * Register event handler (Python -> JS)
     * @returns Unsubscribe function
     */
    on: function (event: string, handler: (data: unknown) => void): () => void {
      if (typeof handler !== 'function') {
        console.error('[AuroraView] Handler must be a function');
        return () => {};
      }
      if (!eventHandlers.has(event)) {
        eventHandlers.set(event, new Set());
      }
      const handlers = eventHandlers.get(event)!;
      handlers.add(handler);
      debugLog('Registered handler for event:', event);

      // Return unsubscribe function
      return () => {
        handlers.delete(handler);
        if (handlers.size === 0) {
          eventHandlers.delete(event);
        }
        debugLog('Unregistered handler for event:', event);
      };
    },

    /**
     * Remove event handler
     */
    off: function (event: string, handler?: (data: unknown) => void): void {
      if (handler) {
        eventHandlers.get(event)?.delete(handler);
      } else {
        eventHandlers.delete(event);
      }
    },

    /**
     * Trigger event handlers (called by Python)
     */
    trigger: function (event: string, detail?: unknown): void {
      // Special handling for internal call_result events
      if (event === '__auroraview_call_result') {
        handleCallResult(detail as Parameters<typeof handleCallResult>[0]);
        return;
      }

      // Special handling for plugin invoke result events
      if (event === '__invoke_result__') {
        handleCallResult(detail as Parameters<typeof handleCallResult>[0]);
        return;
      }

      if (event === 'backend_error') {
        markBackendUnhealthy(detail);
        const handlers = eventHandlers.get(event);
        if (!handlers || handlers.size === 0) {
          return;
        }
      } else if (event === 'backend_ready' || event === 'backend_health') {
        if (event === 'backend_health') {
          hasHealthSignal = true;
        }
        markBackendHealthy();
        // Silent return for internal health events without handlers
        const handlers = eventHandlers.get(event);
        if (!handlers || handlers.size === 0) {
          return;
        }
      }

      const handlers = eventHandlers.get(event);
      if (!handlers || handlers.size === 0) {
        // Use debug level for internal events to reduce noise
        if (DEBUG) {
          console.debug('[AuroraView] No handlers for event:', event);
        }
        return;
      }

      handlers.forEach(function (handler) {
        try {
          handler(detail);
        } catch (e) {
          console.error('[AuroraView] Error in event handler:', e);
        }
      });
    },

    /**
     * Namespace for API methods (populated by Python)
     */
    api: {},

    /**
     * Invoke a plugin command (JS -> Python, Promise-based)
     * @param cmd - The plugin command to invoke
     * @param args - Optional arguments
     * @param options - Optional call options (e.g., timeout)
     */
    invoke: function <T = unknown>(cmd: string, args?: Record<string, unknown>, options?: { timeout?: number }): Promise<T> {
      debugLog('Invoking plugin command:', cmd, DEBUG ? args : '(args hidden)');
      return new Promise(function (resolve, reject) {

        const id = auroraviewGenerateCallId();
        // Register with timeout support
        registerPendingCall(
          id,
          resolve as (value: unknown) => void,
          reject,
          options?.timeout
        );


        try {
          const payload = {
            type: 'invoke',
            id: id,
            cmd: cmd,
            args: args || {},
          };
          window.ipc!.postMessage(JSON.stringify(payload));
        } catch (e) {
          // Clean up pending call on error
          const pending = auroraviewPendingCalls.get(id);
          if (pending?.timeoutId) {
            clearTimeout(pending.timeoutId);
          }
          auroraviewPendingCalls.delete(id);
          console.error('[AuroraView] Failed to send invoke via IPC:', e);
          reject(e);
        }
      });
    },

    /**
     * Ready state flag
     */
    _ready: false,

    setConfig: function (partial: AuroraViewConfig): void {
      applyConfig(partial);
      ensureHeartbeatMonitor();
    },


    /**
     * Pending calls queue
     */
    _pendingCalls: [],

    /**
     * Wait for event bridge to be ready
     */
    whenReady: function (): Promise<typeof window.auroraview> {
      return new Promise(function (resolve) {
        if (window.auroraview!._ready) {
          resolve(window.auroraview);
        } else {
          readyCallbacks.push(resolve);
        }
      });
    },

    /**
     * Check if bridge is ready (synchronous)
     */
    isReady: function (): boolean {
      return window.auroraview!._ready === true;
    },

    /**
     * Registry of all bound methods
     */
    _boundMethods: {},

    /**
     * Check if a method is already registered
     */
    isMethodBound: function (fullMethodName: string): boolean {
      return !!window.auroraview!._boundMethods[fullMethodName];
    },

    /**
     * Get list of all bound method names
     */
    getBoundMethods: function (): string[] {
      return Object.keys(window.auroraview!._boundMethods);
    },

    /**
     * Start native window drag (for frameless windows)
     * Call this on mousedown event in drag regions
     */
    startDrag: function (): void {
      try {
        const payload = {
          type: '__internal',
          action: 'drag_window',
        };
        window.ipc!.postMessage(JSON.stringify(payload));
      } catch (e) {
        console.warn('[AuroraView] Failed to start native drag:', e);
      }
    },

    /**
     * Enable automatic drag regions based on `-webkit-app-region` CSS.
     *
     * WebView2 doesn't implement Electron/Tauri's app-region behavior, so we emulate it:
     * - If pointer goes down inside an element (or its ancestors) marked as `drag`, we arm dragging.
     * - If the pointer moves more than a small threshold, we call `startDrag()`.
     * - If any ancestor is marked as `no-drag`, dragging is suppressed.
     */
    _installAutoDragRegions: function (): void {
      try {
        const w = window as unknown as Record<string, unknown>;
        if (w.__auroraview_auto_drag_regions_installed) return;
        w.__auroraview_auto_drag_regions_installed = true;

        const DRAG_THRESHOLD_PX = 4;
        let pending: { x: number; y: number } | null = null;
        let suppressClickUntil = 0;

        function getAppRegion(el: Element): string {
          try {
            const v = getComputedStyle(el).getPropertyValue('-webkit-app-region');
            return (v || '').trim();
          } catch {
            return '';
          }
        }

        function isNoDrag(el: Element): boolean {
          return (
            (el as HTMLElement).classList?.contains('no-drag') ||
            getAppRegion(el) === 'no-drag'
          );
        }

        function isDrag(el: Element): boolean {
          return (
            (el as HTMLElement).classList?.contains('drag-handle') ||
            getAppRegion(el) === 'drag'
          );
        }

        function findDragRegion(startEl: Element): Element | null {
          let el: Element | null = startEl;
          let dragEl: Element | null = null;
          while (el && el !== document.documentElement) {
            if (isNoDrag(el)) return null;
            if (!dragEl && isDrag(el)) dragEl = el;
            el = el.parentElement;
          }
          return dragEl;
        }

        function clearPending(): void {
          pending = null;
        }

        document.addEventListener(
          'mousedown',
          (e: MouseEvent) => {
            try {
              if (e.button !== 0) return;
              const t = e.target;
              if (!t || !(t instanceof Element)) return;
              const dragEl = findDragRegion(t);
              if (!dragEl) return;
              pending = { x: e.clientX, y: e.clientY };
            } catch (err) {
              console.warn('[AuroraView] Auto drag region handler error:', err);
            }
          },
          true
        );

        document.addEventListener(
          'mousemove',
          (e: MouseEvent) => {
            try {
              if (!pending) return;
              const dx = e.clientX - pending.x;
              const dy = e.clientY - pending.y;
              if (dx * dx + dy * dy < DRAG_THRESHOLD_PX * DRAG_THRESHOLD_PX) return;
              clearPending();

              suppressClickUntil = Date.now() + 800;
              window.auroraview!.startDrag();
              e.preventDefault();
            } catch (err) {
              console.warn('[AuroraView] Auto drag region handler error:', err);
            }
          },
          true
        );

        document.addEventListener('mouseup', clearPending, true);
        window.addEventListener('blur', clearPending, true);

        document.addEventListener(
          'click',
          (e: MouseEvent) => {
            try {
              if (Date.now() < suppressClickUntil) {
                e.preventDefault();
                e.stopPropagation();
              }
            } catch {
              // ignore
            }
          },
          true
        );
      } catch (e) {
        console.warn('[AuroraView] Failed to install auto drag regions:', e);
      }
    },



    /**
     * Register API methods dynamically
     */
    _registerApiMethods: function (
      namespace: string,
      methods: string[],
      options?: { allowRebind?: boolean }
    ): void {
      if (!namespace || !methods || !Array.isArray(methods)) {
        console.error('[AuroraView] Invalid arguments for _registerApiMethods');
        return;
      }

      const opts = options || {};
      const allowRebind = opts.allowRebind !== false;

      // Create namespace if it doesn't exist
      if (!(window.auroraview as Record<string, unknown>)[namespace]) {
        (window.auroraview as Record<string, unknown>)[namespace] = {};
      }

      let registeredCount = 0;
      let skippedCount = 0;

      for (let i = 0; i < methods.length; i++) {
        const methodName = methods[i];
        const fullMethodName = namespace + '.' + methodName;

        if (window.auroraview!._boundMethods[fullMethodName]) {
          if (!allowRebind) {
            console.debug('[AuroraView] Skipping already bound method:', fullMethodName);
            skippedCount++;
            continue;
          }
          console.debug('[AuroraView] Rebinding method:', fullMethodName);
        }

        // Create closure to capture method name
        ((window.auroraview as Record<string, Record<string, unknown>>)[namespace] as Record<
          string,
          (params?: unknown) => Promise<unknown>
        >)[methodName] = (function (fullName: string) {
          return function (params?: unknown): Promise<unknown> {
            return window.auroraview!.call(fullName, params);
          };
        })(fullMethodName);

        window.auroraview!._boundMethods[fullMethodName] = true;
        registeredCount++;
      }

      if (registeredCount > 0) {
        debugLog('Registered', registeredCount, 'methods in window.auroraview.' + namespace);
      }
      if (skippedCount > 0) {
        debugLog('Skipped', skippedCount, 'already-bound methods in window.auroraview.' + namespace);
      }
    },
  };

  // Mark bridge as ready
  window.auroraview._ready = true;

  // Auto drag regions (frameless windows)
  window.auroraview._installAutoDragRegions();


  // Process any pending calls from stub
  if (pendingFromStub.length > 0) {
    debugLog('Processing', pendingFromStub.length, 'pending calls from stub');
    pendingFromStub.forEach(function (pending: {
      type?: string;
      method?: string;
      params?: unknown;
      event?: string;
      detail?: unknown;
      handler?: (data: unknown) => void;
      namespace?: string;
      methods?: string[];
      resolve?: (value: unknown) => void;
      reject?: (error: Error) => void;
    }) {
      try {
        if (pending.type === 'event' && pending.event) {
          window.auroraview!.send_event(pending.event, pending.detail);
        } else if (pending.type === 'handler' && pending.event && pending.handler) {
          window.auroraview!.on(pending.event, pending.handler);
        } else if (pending.type === 'register' && pending.namespace && pending.methods) {
          window.auroraview!._registerApiMethods!(pending.namespace, pending.methods);
        } else if (pending.method && pending.resolve && pending.reject) {
          window.auroraview!.call(pending.method, pending.params)
            .then(pending.resolve)
            .catch(pending.reject);
        }
      } catch (e) {
        if (pending.reject) {
          pending.reject(e as Error);
        }
      }
    });
  }

  // Notify all whenReady() waiters
  if (readyCallbacks.length > 0) {
    debugLog('Notifying', readyCallbacks.length, 'ready callbacks');
    readyCallbacks.forEach(function (callback) {
      try {
        callback(window.auroraview);
      } catch (e) {
        console.error('[AuroraView] Error in ready callback:', e);
      }
    });
    readyCallbacks = [];
  }

  // Only log initialization in debug mode (reduce console noise in production)
  debugLog('✓ Event bridge initialized');
  debugLog('✓ API: window.auroraview.call() / .send_event() / .on() / .whenReady()');

  // Emit __auroraview_ready event to Python backend
  try {
    window.auroraview.send_event('__auroraview_ready', {
      timestamp: Date.now(),
      url: window.location.href,
    });
    debugLog('✓ Sent __auroraview_ready event to backend');
  } catch (e) {
    console.warn('[AuroraView] Failed to send __auroraview_ready event:', e);
  }

  // Dispatch DOM event for frontend listeners (e.g., window.addEventListener('auroraviewready', ...))
  // Use setTimeout(0) to ensure this runs after the current script execution completes,
  // giving the HTML's inline scripts a chance to register their event listeners first.
  function dispatchReadyEvent() {
    try {
      window.dispatchEvent(
        new CustomEvent('auroraviewready', {
          detail: { timestamp: Date.now(), url: window.location.href },
        })
      );
      debugLog('✓ Dispatched auroraviewready DOM event');
    } catch (e) {
      console.warn('[AuroraView] Failed to dispatch auroraviewready event:', e);
    }
  }

  // If DOM is already loaded, dispatch after a microtask to let inline scripts run
  // Otherwise, wait for DOMContentLoaded
  if (document.readyState === 'loading') {
    document.addEventListener('DOMContentLoaded', dispatchReadyEvent);
  } else {
    // DOM already loaded, use setTimeout(0) to yield to any pending scripts
    setTimeout(dispatchReadyEvent, 0);
  }
})();
