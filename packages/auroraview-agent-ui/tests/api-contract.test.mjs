import assert from "node:assert/strict";
import { readFile } from "node:fs/promises";
import test from "node:test";

test("package keeps the Desktop-facing exports and production versions", async () => {
  const packageJson = JSON.parse(await readFile(new URL("../package.json", import.meta.url), "utf8"));
  assert.equal(packageJson.name, "@auroraview/agent-ui");
  assert.deepEqual(packageJson.exports, {
    ".": "./src/index.ts",
    "./composer-controls": "./src/composer-controls.tsx",
    "./mcp-app": "./src/mcp-app.tsx",
    "./styles.css": "./src/styles.css",
  });
  assert.deepEqual(packageJson.dependencies, {
    "@assistant-ui/react": "0.15.38",
    "@lobehub/streamdown": "1.4.7",
    "open-bot-avatar": "0.5.2",
    "react-resizable-panels": "4.27.0",
  });
});

test("root index exposes the shared core API", async () => {
  const index = await readFile(new URL("../src/index.ts", import.meta.url), "utf8");
  for (const symbol of [
    "AgentActivityList", "AgentActivityTrace", "AgentApprovalCard", "AgentAttachmentCard",
    "AgentBrowser", "AgentChangedFilesCard", "AgentChoiceCard", "AgentCommandCard",
    "AgentDiffPreview", "AgentMarkdown", "AgentParameterForm", "AgentPresenceStatus",
    "AgentResourceCard", "AgentThread", "AgentToolCard", "AgentWorkspace",
    "parseAgentActivityFences", "parseUnifiedDiff", "readAgentActivities", "readAgentApproval",
    "resolveAgentBrowserAddress", "resolveAgentPresencePhase",
    "AGENT_HOST_CONTRACT_SCHEMA", "resolveAgentHostSurface",
  ]) assert.match(index, new RegExp(`\\b${symbol}\\b`));
});
