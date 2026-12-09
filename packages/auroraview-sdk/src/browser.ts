// Static hosts need the client contract without starting optional DOM plugins.
export { createAuroraView, getAuroraView } from './core/bridge';
export { EventEmitter, getGlobalEmitter } from './core/events';
export type { AuroraViewClient } from './core/bridge';
export type { AuroraSignal, SignalOptions } from './core/signals';
export type { ReadyOptions } from './core/readiness';
