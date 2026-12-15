# @auroraview/agent-ui

[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](https://opensource.org/licenses/MIT)

Shared AuroraView Agent UI core for AuroraView WebView panels and DCC-MCP clients. It provides the conversation thread, composer, streaming Markdown view, activity extension model, compact command/tool cards, bounded unified diff preview, approval cards, interactive parameter/choice cards, target/skill pickers, DCC/office primitives, embedded browser chrome, and resizable workspace layout.

## Installation

```bash
npm install @auroraview/agent-ui react react-dom
```

## Runtime Contract

`AgentThread` renders committed messages and one active pending turn. The host owns run/session IDs, streaming transport, cancellation, approvals, and persistence. Activities are a read-only extension projected from existing run data or validated `auroraview-*` JSON fences; they do not create a second message runtime.

```tsx
import { AgentThread, AgentWorkspace } from "@auroraview/agent-ui";
import "@auroraview/agent-ui/styles.css";

<AgentWorkspace preset="dcc" history={history} preview={preview}>
  <AgentThread
    messages={messages}
    pending={pending}
    enabled={connected}
    onSend={sendMessage}
    onCancel={cancelRun}
  />
</AgentWorkspace>
```

### Schemas

- **Activity** (`auroraview.activity/v1`): limits, allowlisted fence languages, status validation, diff line bounding, and text-only rendering live in `src/activity-model.ts` and `src/activity.tsx`.
- **Approval** (`auroraview.approval/v1`): controlled host-owned approval snapshots and decision intents live in `src/approval-model.ts` and `src/approval.tsx`.
- **Host Surface** (`auroraview.host-surface/v1`): host-agnostic surface resolution (`desktop`, `dcc-dock`, `web`) and personal memory bridge contracts live in `src/host-contract.ts`.

### Package Exports

| Entrypoint | Description |
| --- | --- |
| `@auroraview/agent-ui` | Core components, models, interactive cards, DCC/office primitives, and workspace layout |
| `@auroraview/agent-ui/composer-controls` | `AgentComposerFooter`, `AgentVoiceButton`, and `AgentProjectPicker` |
| `@auroraview/agent-ui/mcp-app` | Optional `AgentMcpApp` wrapper (requires a host-installed `@mcp-ui/client`) |
| `@auroraview/agent-ui/styles.css` | Base styles, dark/light matte tokens (`themes.css`), and thread skins (`skins.css`) |

## Development & Validation

From `packages/auroraview-agent-ui`:

```bash
npm install
npm run typecheck
npm run build
npm test
```

Or via `just`:

```bash
vx just test
```

## License

MIT © [AuroraView Contributors](https://github.com/try-auroraview/auroraview)

## Links

- [Documentation](https://try-auroraview.github.io/auroraview/)
- [GitHub Repository](https://github.com/try-auroraview/auroraview)
- [Issue Tracker](https://github.com/try-auroraview/auroraview/issues)
