# AuroraView Agent UI

React components for agent conversations in a standalone workbench or a DCC
host panel. The workbench shows history, chat, and an optional preview on wide
surfaces. It uses panel navigation inside narrow host docks.

```tsx
import { AgentAvatar, AgentThread, AgentWorkspace } from "@auroraview/agent-ui";
import "@auroraview/agent-ui/styles.css";

<AgentWorkspace history={historyList} preview={artifactPreview}>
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
`--av-agent-*` variables to match the host's colors and pane widths.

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
