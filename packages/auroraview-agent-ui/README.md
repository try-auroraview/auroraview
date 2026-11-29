# AuroraView Agent UI

React components for agent conversations in a standalone workbench or a DCC
host panel. The workbench shows history, chat, and an optional preview on wide
surfaces. It uses panel navigation inside narrow host docks.

```tsx
import { AgentAvatar, AgentThread, AgentWorkspace } from "@auroraview/agent-ui";
import "@auroraview/agent-ui/styles.css";

  <AgentWorkspace preset="desktop" layoutKey="studio.desktop" history={historyList} preview={artifactPreview}>
  <AgentThread
    messages={messages}
    pending={pendingTurn}
    enabled={connected}
    onSend={sendMessage}
    onCancel={cancelRun}
    controls={modelControls}
    assistantIdentity={<AgentAvatar avatar={agent.avatar} />}
  />
</AgentWorkspace>
```

Pass loaded messages and the current streaming reply through props. The caller
owns session selection, authentication, transport, DCC target binding, and
preview rendering. The label props support localization. Override
`--av-agent-*` variables to match the host's colors.

On wide surfaces, drag either separator or focus it and use the arrow keys.
Set a distinct `layoutKey` on each workspace to remember the resize in
local storage. Use `preset="dcc"` for native docks. The `layout` prop can
override `compactBelow` in pixels and the initial `historyPercent` and
`previewPercent`. The workspace uses its own container width to switch to
panel navigation and keeps the chat mounted when switching panels.

Pass `targets` on `AgentThread` to enable the `@` button and typing shortcut. Items have a stable
ID, a display label, an optional badge and detail, and search keywords. The menu uses
assistant-ui's composer trigger for search, keyboard navigation, and selection.
The caller owns the selected ID and decides how it is sent to the backend.

The avatar accepts an `open-bot-avatar:<preset>` selector, a validated Open Bot
Avatar JSON definition, a short text avatar, or a web image URL. Presets and
JSON render locally. Avatar definitions can be created in the
[Open Bot Avatar editor](https://dominikscholz.github.io/open-bot-avatar/).

From this directory, use `vx npm ci` and `vx npm run build` before running
consumers linked to the local package. `vx npm pack` produces the npm package
for use by other workspaces. Node.js 22.12+ is required for the build.

## Install editable source

Run `vx npm run build:registry` to generate the shadcn Registry in
`dist/registry`. In a React 19 app with shadcn configured, install the item
from a local file or an HTTP URL.

```sh
vx npx shadcn@4.23.1 add ./agent-workspace.json
```

The item installs under the app's configured components directory. Import
`AgentWorkspace` and `AgentThread` from that directory and import its
`styles.css`. The copied MIT-licensed files can be customized in the app.
For a local install, copy the generated item to the consumer project first.

Pass `renderAssistantExtension` to `AgentThread` to render approvals, previews,
or `AgentMcpApp` beneath the corresponding assistant reply. For an MCP App,
provide the tool's `_meta.ui.resourceUri`, the host's sandbox proxy URL, a
scoped `readResource` callback, and the tool result. Use a trusted sandbox
proxy that isolates the tool's HTML in a separate iframe. Tool calls require
an explicit `callTool` callback scoped to that tool's MCP connection and its
app-visible tools. Route write requests through the surrounding host's
approval flow.
