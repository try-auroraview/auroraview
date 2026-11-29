"use client";

import { lazy, Suspense, useState, type ReactNode } from "react";
import type { AppRendererProps, RequestHandlerExtra } from "@mcp-ui/client";

const Renderer = lazy(() => import("@mcp-ui/client").then(({ AppRenderer }) => ({ default: AppRenderer })));
const readOnlyCapabilities = {};
const toolCapabilities = { serverTools: {} };

export interface AgentMcpAppProps {
  toolName: string;
  resourceUri: string;
  sandboxUrl: URL;
  readResource: NonNullable<AppRendererProps["onReadResource"]>;
  toolInput?: AppRendererProps["toolInput"];
  toolResult?: AppRendererProps["toolResult"];
  hostContext?: AppRendererProps["hostContext"];
  callTool?: AppRendererProps["onCallTool"];
  renderError?: (error: Error) => ReactNode;
}

function McpApp({ toolName, resourceUri, sandboxUrl, readResource, toolInput, toolResult,
  hostContext, callTool, renderError }: AgentMcpAppProps) {
  const [error, setError] = useState<Error>();
  if (!resourceUri.startsWith("ui://") || error) {
    const failure = error ?? new Error("Expected an MCP Apps ui:// resource");
    return renderError ? renderError(failure) : <p role="alert">{failure.message}</p>;
  }
  return <div className="av-agent-mcp-app"><Suspense fallback={null}>
    <Renderer toolName={toolName} toolResourceUri={resourceUri}
      sandbox={{ url: sandboxUrl }}
      onReadResource={(request: { uri: string }, extra: RequestHandlerExtra) => {
        if (request.uri !== resourceUri) throw new Error("Resource is outside the current tool result");
        return readResource(request, extra);
      }}
      hostCapabilities={callTool ? toolCapabilities : readOnlyCapabilities}
      onCallTool={callTool}
      onOpenLink={async () => ({ isError: true })}
      toolInput={toolInput} toolResult={toolResult} hostContext={hostContext}
      onError={setError} />
  </Suspense></div>;
}

/** Renders an MCP Apps view using only the resource and data provided by the host. */
export function AgentMcpApp(props: AgentMcpAppProps) {
  return <McpApp key={`${props.toolName}:${props.resourceUri}`} {...props} />;
}
