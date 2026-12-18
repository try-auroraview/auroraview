# @auroraview/sdk

[![npm version](https://img.shields.io/npm/v/@auroraview/sdk.svg)](https://www.npmjs.com/package/@auroraview/sdk)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](https://opensource.org/licenses/MIT)

Framework-agnostic SDK for AuroraView WebView bridge. Provides type-safe APIs for communication between JavaScript and Python in AuroraView applications.

## Features

- 🎯 **Type-safe** - Full TypeScript support with comprehensive type definitions
- 🔌 **Framework Adapters** - First-class support for React and Vue 3
- 📡 **IPC Communication** - Call Python methods, invoke plugin commands, and emit events
- 🔄 **State Sync** - Reactive shared state between JavaScript and Python
- 📁 **File System API** - Read, write, and manage files
- 💬 **Dialog API** - Native file dialogs and message boxes
- 📋 **Clipboard API** - Read and write clipboard content
- 🐚 **Shell API** - Execute commands and open URLs

## Installation

```bash
npm install @auroraview/sdk
# or
pnpm add @auroraview/sdk
# or
yarn add @auroraview/sdk
```

## Quick Start

### Static HTML and embedded browsers

The package exports `@auroraview/sdk/browser` as a plain script at
`dist/auroraview.js`. Load a local copy before application code to access
`window.AuroraViewSDK.createAuroraView()`. AuroraView Unreal injects this same
public SDK before its frontend fragment; bundled frontends can also import
`createAuroraView` from `@auroraview/sdk` normally.
The plain script exposes the shared client and signals without automatically
starting optional DOM plugins.

The browser build targets Chromium 59 syntax and avoids `globalThis` and
`Array.prototype.flatMap` requirements. It still needs the host's AuroraView
bridge; it does not install a transport. Use returned disconnect callbacks or
`signal.disconnect()` on older hosts without `AbortController`. React/Vue
adapters and application dependencies have their own browser requirements.
Native CEF rendering must be verified separately from package/VM checks.

### Signals and owned connections

Use the SDK's signal API instead of repeating bridge setup and subscription
cleanup in each frontend. Signal names and JSON payloads use the host's existing
`emit`/`trigger`/`send_event` contract; registering a new signal does not expose
arbitrary Python or Qt methods.

```typescript
import { createAuroraView } from '@auroraview/sdk';

const client = createAuroraView();
const scope = new AbortController();
const selection = client.signal<{ nodes: string[] }>('scene.selection');
selection.connect(({ nodes }) => renderSelection(nodes), { signal: scope.signal });
selection.connect(logFirstSelection, { once: true });

await client.whenReady({ timeoutMs: 5000, signal: scope.signal });
const nodes = await client.call<string[]>('api.selection');
await client.signal<{ nodes: string[] }>('selection.request').emit({ nodes });

// When this panel closes, release its subscriptions and any pending ready wait.
scope.abort();
selection.disconnect();
```

Each `signal()` object owns its connections. `disconnect(slot)` removes that
object's connections to the slot; `disconnect()` removes all of its connections.
Other panels listening to the same event remain connected. `connect()` also
returns an idempotent unsubscribe function. A once slot disconnects before it
runs, including during reentrant host delivery. Sending through `signal.emit()`
waits for readiness and rejects on failure; RPC operations continue to use `call()`.

React and Vue offer the same component-owned API:

```tsx
import { useAuroraSignal } from '@auroraview/sdk/react';

// Inside a component: receives host events with current props and disconnects
// all connections owned by this hook when the component unmounts or name changes.
const selection = useAuroraSignal<{ nodes: string[] }>('scene.selection', updateSelection);
```

```typescript
import { useAuroraSignal } from '@auroraview/sdk/vue';

// Inside setup(): connects on mount and disconnects on unmount.
const selection = useAuroraSignal<{ nodes: string[] }>('scene.selection', updateSelection);
```

`whenReady()` now rejects on timeout instead of resolving an unavailable client.
It also propagates native startup failures and accepts `AbortSignal` cancellation.
Both framework `useAuroraView()` adapters expose a readiness `error` alongside
`client` and `isReady`. Existing `on`, `once`, `off`, `call` and `emit` APIs remain
available. Reuse the same frontend build in standalone clients and host adapters;
the host must explicitly supply matching event names and business RPC bindings.

### Vanilla JavaScript/TypeScript

```typescript
import { createAuroraView } from '@auroraview/sdk';

const av = createAuroraView();

// Wait for bridge to be ready
await av.whenReady();

// Call a Python method
const result = await av.call('api.greet', { name: 'World' });

// Invoke a plugin command
const files = await av.invoke('plugin:fs|read_dir', { path: '/tmp' });

// Subscribe to events
av.on('custom:event', (data) => {
  console.log('Received:', data);
});

// Emit events to Python
av.emit('user:action', { type: 'click' });
```

### React

```tsx
import { useAuroraView, useAuroraEvent, useAuroraCall, useAuroraState } from '@auroraview/sdk/react';

function App() {
  const { client, isReady } = useAuroraView();
  
  // Subscribe to events
  useAuroraEvent('notification', (data) => {
    console.log('Notification:', data);
  });

  // Call API with loading/error states
  const { execute, loading, data, error } = useAuroraCall<string>('api.greet');

  // Reactive shared state
  const [theme, setTheme] = useAuroraState<string>('theme', 'light');

  return (
    <div>
      <button onClick={() => execute({ name: 'World' })} disabled={loading || !isReady}>
        {loading ? 'Loading...' : 'Greet'}
      </button>
      {data && <p>Result: {data}</p>}
      {error && <p>Error: {error.message}</p>}
      <button onClick={() => setTheme(theme === 'light' ? 'dark' : 'light')}>
        Theme: {theme}
      </button>
    </div>
  );
}
```

### Vue 3

```vue
<script setup lang="ts">
import { useAuroraView, useAuroraEvent, useAuroraCall, useAuroraState } from '@auroraview/sdk/vue';

const { client, isReady } = useAuroraView();

// Subscribe to events
useAuroraEvent('notification', (data) => {
  console.log('Notification:', data);
});

// Call API with loading/error states
const { execute, loading, data, error } = useAuroraCall<string>('api.greet');

// Reactive shared state
const theme = useAuroraState<string>('theme', 'light');
</script>

<template>
  <div>
    <button @click="execute({ name: 'World' })" :disabled="loading || !isReady">
      {{ loading ? 'Loading...' : 'Greet' }}
    </button>
    <p v-if="data">Result: {{ data }}</p>
    <p v-if="error">Error: {{ error.message }}</p>
    <button @click="theme = theme === 'light' ? 'dark' : 'light'">
      Theme: {{ theme }}
    </button>
  </div>
</template>
```

## API Reference

### Core Client

```typescript
interface AuroraViewClient {
  // RPC-style call to Python method
  call<T>(method: string, params?: unknown): Promise<T>;
  
  // Invoke plugin command
  invoke<T>(cmd: string, args?: Record<string, unknown>): Promise<T>;
  
  // Fire-and-forget event to Python
  emit(event: string, data?: unknown): void;

  // Send zero-roundtrip native window command (e.g., start_drag, start_resize, minimize)
  command?(command: string, payload?: Record<string, unknown>): void;

  // Initiate native frameless edge/corner resize ('n' | 's' | 'e' | 'w' | 'ne' | 'nw' | 'se' | 'sw')
  startResize?(direction: string): void;
  
  // Subscribe to events from Python
  on<T>(event: string, handler: (data: T) => void): () => void;
  
  // Subscribe once
  once<T>(event: string, handler: (data: T) => void): () => void;
  
  // Unsubscribe
  off(event: string, handler?: EventHandler): void;
  
  // Check if bridge is ready
  isReady(): boolean;
  
  // Wait for bridge to be ready
  whenReady(): Promise<AuroraViewClient>;
  
  // Built-in APIs
  readonly fs: FileSystemAPI | undefined;
  readonly dialog: DialogAPI | undefined;
  readonly clipboard: ClipboardAPI | undefined;
  readonly shell: ShellAPI | undefined;
  readonly state: AuroraViewState | undefined;
}
```

### React Hooks

| Hook | Description |
|------|-------------|
| `useAuroraView()` | Get client instance and ready state |
| `useAuroraEvent(event, handler)` | Subscribe to an event |
| `useAuroraEvents(events)` | Subscribe to multiple events |
| `useAuroraCall<T>(method)` | Call API with loading/error states |
| `useAuroraInvoke<T>(cmd)` | Invoke plugin with loading/error states |
| `useAuroraState<T>(key, default?)` | Reactive shared state |
| `useProcessEvents(options)` | Subscribe to process stdout/stderr/exit |

### Vue Composables

| Composable | Description |
|------------|-------------|
| `useAuroraView()` | Get client ref and ready state |
| `useAuroraEvent(event, handler)` | Subscribe to an event |
| `useAuroraEvents(events)` | Subscribe to multiple events |
| `useAuroraCall<T>(method)` | Call API with reactive loading/error |
| `useAuroraInvoke<T>(cmd)` | Invoke plugin with reactive loading/error |
| `useAuroraState<T>(key, default?)` | Two-way reactive shared state |
| `useProcessEvents(options)` | Subscribe to process events |

### File System API

```typescript
const av = createAuroraView();

// Read file
const content = await av.fs?.readFile('/path/to/file.txt');

// Write file
await av.fs?.writeFile('/path/to/file.txt', 'Hello World');

// Read directory
const entries = await av.fs?.readDir('/path/to/dir', true); // recursive

// Check existence
const exists = await av.fs?.exists('/path/to/file.txt');

// Get file stats
const stat = await av.fs?.stat('/path/to/file.txt');

// Create directory
await av.fs?.createDir('/path/to/new/dir', true); // recursive

// Copy/Move/Delete
await av.fs?.copy('/from', '/to');
await av.fs?.rename('/from', '/to');
await av.fs?.remove('/path', true); // recursive
```

### Dialog API

```typescript
const av = createAuroraView();

// Open file dialog
const { path, cancelled } = await av.dialog?.openFile({
  title: 'Select File',
  filters: [{ name: 'Images', extensions: ['png', 'jpg'] }]
});

// Open folder dialog
const { path } = await av.dialog?.openFolder();

// Save file dialog
const { path } = await av.dialog?.saveFile({
  defaultName: 'document.txt'
});

// Message dialogs
await av.dialog?.info('Operation completed', 'Success');
await av.dialog?.warning('Are you sure?', 'Warning');
await av.dialog?.error('Something went wrong', 'Error');

// Confirmation
const confirmed = await av.dialog?.ask('Delete this file?', 'Confirm');
```

### Clipboard API

```typescript
const av = createAuroraView();

// Text
await av.clipboard?.writeText('Hello');
const text = await av.clipboard?.readText();

// Image (base64)
const imageData = await av.clipboard?.readImage();
await av.clipboard?.writeImage(base64Data);

// Clear
await av.clipboard?.clear();
```

### Shell API

```typescript
const av = createAuroraView();

// Open URL in browser
await av.shell?.open('https://example.com');

// Open file with default app
await av.shell?.openPath('/path/to/document.pdf');

// Show in file manager
await av.shell?.showInFolder('/path/to/file');

// Execute command
const { code, stdout, stderr } = await av.shell?.execute('ls', ['-la']);

// Spawn process (non-blocking)
const { pid } = await av.shell?.spawn('node', ['server.js']);

// Get environment
const path = await av.shell?.getEnv('PATH');
const allEnv = await av.shell?.getEnvAll();
```

## TypeScript Support

The SDK is written in TypeScript and provides comprehensive type definitions. All APIs are fully typed.

```typescript
import type {
  AuroraViewClient,
  EventHandler,
  FileFilter,
  DirEntry,
  FileStat,
  ExecuteResult,
  // ... and more
} from '@auroraview/sdk';
```

## Browser Compatibility

The SDK is designed to work within AuroraView's WebView environment. It requires:
- ES2020+ support
- `window.auroraview` bridge object (injected by AuroraView runtime)

## License

MIT © [AuroraView Contributors](https://github.com/try-auroraview/auroraview)

## Links

- [Documentation](https://try-auroraview.github.io/auroraview/)
- [GitHub Repository](https://github.com/try-auroraview/auroraview)
- [Issue Tracker](https://github.com/try-auroraview/auroraview/issues)
