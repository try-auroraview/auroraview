import { EventEmitter } from 'node:events';
import { createRequire } from 'node:module';

const require = createRequire(import.meta.url);
const native = require('./build/Release/auroraview_node.node');
const token = Symbol('AuroraView client');

/** A standalone native client; its UI stays on the native owner thread. */
export class Client extends EventEmitter {
  #handle;
  #handlers = new Map();
  #closed = false;
  #closing;

  constructor(key) {
    super();
    if (key !== token) throw new TypeError('Use createClient()');
  }

  static async create({ bindings = {}, ...options }) {
    const client = new Client(token);
    for (const [name, handler] of Object.entries(bindings)) {
      if (typeof handler !== 'function') throw new TypeError(`Invalid handler: ${name}`);
      client.#handlers.set(name, handler);
    }
    const config = { ...options, bindings: [...client.#handlers.keys()] };
    client.#handle = await native.create(JSON.stringify(config), event => client.#dispatch(event));
    return client;
  }

  get closed() { return this.#closed; }

  #request(command) {
    if (this.#closed || !this.#handle) return Promise.reject(new Error('Client is closed'));
    return native.request(this.#handle, JSON.stringify(command));
  }

  #finishClose() {
    if (this.#closed) return;
    this.#closed = true;
    this.#handlers.clear();
    if (this.#handle) native.release(this.#handle);
    this.#handle = undefined;
    this.emit('close');
  }

  #dispatch(event) {
    if (this.#closed) return;
    if (event.kind === 4) {
      this.#finishClose();
      return;
    }
    const data = JSON.parse(event.json);
    if (event.kind === 3) { this.emit('overflow', data); return; }
    if (event.kind !== 1) { this.emit(event.name, data); return; }
    void this.#reply(event, data);
  }

  async #reply(event, data) {
    try {
      const handler = this.#handlers.get(event.name);
      if (!handler) throw new Error(`Unknown method: ${event.name}`);
      const value = await handler(data);
      await this.#request({ command: 'resolve', id: event.id, value: value ?? null });
    } catch (error) {
      if (this.#closed) return;
      try {
        await this.#request({ command: 'reject', id: event.id, code: String(error?.code ?? 'HANDLER_ERROR'), message: String(error?.message ?? error) });
      } catch (replyError) {
        if (!this.#closed) this.emit('runtimeError', replyError);
      }
    }
  }

  navigate(url) { return this.#request({ command: 'navigate', url }); }
  loadHtml(html) { return this.#request({ command: 'load_html', html }); }
  send(event, data = null) { return this.#request({ command: 'emit', event, data }); }
  setSize(width, height) { return this.#request({ command: 'set_size', width, height }); }
  setVisible(visible) { return this.#request({ command: 'set_visible', visible }); }

  async bind(method, handler) {
    if (typeof handler !== 'function') throw new TypeError('Handler must be a function');
    const previous = this.#handlers.get(method);
    this.#handlers.set(method, handler);
    try { await this.#request({ command: 'bind', method }); }
    catch (error) {
      if (previous) this.#handlers.set(method, previous);
      else this.#handlers.delete(method);
      throw error;
    }
  }

  async unbind(method) {
    await this.#request({ command: 'unbind', method });
    this.#handlers.delete(method);
  }

  async subscribe(event, listener) {
    this.on(event, listener);
    try { await this.#request({ command: 'on', event }); }
    catch (error) { this.off(event, listener); throw error; }
    return () => this.unsubscribe(event, listener);
  }

  async unsubscribe(event, listener) {
    if (!this.listeners(event).includes(listener)) return;
    if (this.listenerCount(event) <= 1) await this.#request({ command: 'off', event });
    this.off(event, listener);
  }

  close() {
    if (this.#closed) return Promise.resolve();
    if (!this.#closing) {
      this.#closing = this.#request({ command: 'close' }).finally(() => this.#finishClose());
    }
    return this.#closing;
  }
}

export const createClient = options => Client.create(options);
