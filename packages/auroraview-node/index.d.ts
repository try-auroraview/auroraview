import { EventEmitter } from 'node:events';

export type Json = null | boolean | number | string | Json[] | { [key: string]: Json };
export type Handler = (params: Json) => Json | void | Promise<Json | void>;
export type Content = { kind: 'html' | 'url' | 'assets'; value: string };

export interface ClientOptions {
  content: Content;
  title?: string;
  width?: number;
  height?: number;
  visible?: boolean;
  dev_tools?: boolean;
  call_timeout_ms?: number;
  bindings?: Record<string, Handler>;
  events?: string[];
}

export class Client extends EventEmitter {
  private constructor();
  readonly closed: boolean;
  static create(options: ClientOptions): Promise<Client>;
  navigate(url: string): Promise<void>;
  loadHtml(html: string): Promise<void>;
  send(event: string, data?: Json): Promise<void>;
  setSize(width: number, height: number): Promise<void>;
  setVisible(visible: boolean): Promise<void>;
  bind(method: string, handler: Handler): Promise<void>;
  unbind(method: string): Promise<void>;
  subscribe(event: string, listener: (data: Json) => void): Promise<() => Promise<void>>;
  unsubscribe(event: string, listener: (data: Json) => void): Promise<void>;
  close(): Promise<void>;
}

export function createClient(options: ClientOptions): Promise<Client>;
