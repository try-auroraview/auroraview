import type { AuroraViewClient } from './bridge';
import type { EventHandler, Unsubscribe } from './types';

export interface SignalOptions {
  /** Disconnect after the first delivery, before invoking the slot. */
  once?: boolean;
  /** Disconnect when the owning scope is aborted. */
  signal?: AbortSignal;
}

export interface AuroraSignal<T> {
  connect(slot: EventHandler<T>, options?: SignalOptions): Unsubscribe;
  /** Disconnect this signal object's slots without affecting other owners. */
  disconnect(slot?: EventHandler<T>): void;
  /** Wait for the bridge, then send a host event through the existing transport. */
  emit(data: T): Promise<void>;
}

export function createSignal<T>(client: AuroraViewClient, event: string): AuroraSignal<T> {
  if (!event.trim()) throw new TypeError('Signal name must be non-empty');
  const connections = new Map<EventHandler<T>, Set<Unsubscribe>>();
  return {
    connect(slot, options = {}) {
      if (options.signal?.aborted) return () => {};
      let active = true;
      const owned = connections.get(slot) ?? new Set<Unsubscribe>();
      connections.set(slot, owned);
      const unsubscribe = client.on<T>(event, (data) => {
        if (!active) return;
        if (options.once) disconnect();
        slot(data);
      });
      const disconnect = () => {
        if (!active) return;
        active = false;
        unsubscribe();
        options.signal?.removeEventListener('abort', disconnect);
        owned.delete(disconnect);
        if (owned.size === 0 && connections.get(slot) === owned) connections.delete(slot);
      };
      owned.add(disconnect);
      options.signal?.addEventListener('abort', disconnect, { once: true });
      return disconnect;
    },
    disconnect(slot) {
      const owned = slot ? connections.get(slot) : undefined;
      const subscriptions = slot ? [...(owned ?? [])] : [];
      if (!slot) connections.forEach(set => set.forEach(disconnect => subscriptions.push(disconnect)));
      subscriptions.forEach(disconnect => disconnect());
    },
    async emit(data) {
      await client.whenReady();
      if (!client.isReady()) throw new Error('AuroraView bridge not ready');
      client.emit(event, data);
    },
  };
}
