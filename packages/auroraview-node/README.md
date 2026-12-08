# AuroraView Node.js client

Render built HTML frontends with AuroraView's shared native runtime and handle
their API calls in Node.js. Python is not required. The initial standalone
runner supports Windows with WebView2 Runtime installed.

```js
import { createClient } from '@auroraview/node';

const client = await createClient({
  content: { kind: 'assets', value: 'C:/my-app/dist' },
  bindings: {
    'api.greet': async ({ name }) => ({ message: `Hello, ${name}` }),
  },
});
```

In the frontend, wait for `window.auroraview.whenReady()`, then call
`window.auroraview.call('api.greet', { name: 'Aurora' })`.

`content` also accepts `{ kind: 'html', value: '<h1>Hello</h1>' }` or a `url`.
Use `send`, `subscribe`, `bind`, `unbind`, `setSize`, `setVisible`, and `close`
on the returned client. Close it during application shutdown. Calls return
Promises for owner-thread completion; a command timeout does not cancel work.
The client emits `close`, `overflow` and `runtimeError` notifications.

Build from the repository with `vx just build-client-runtime` and
`vx just build-client-node <absolute-runtime-directory>`. Build tooling uses
Node 22. Ship `build/Release/auroraview_node.node` and `auroraview_ffi.dll`
together. Automated npm publication and prebuilt downloads are not enabled.
