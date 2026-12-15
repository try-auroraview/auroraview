declare module "@mcp-ui/client" {
  import type { ComponentType } from "react";

  export interface RequestHandlerExtra {
    signal: AbortSignal;
  }

  export interface AppRendererProps {
    toolName: string;
    toolResourceUri: string;
    sandbox: { url: URL };
    onReadResource?: (request: { uri: string }, extra: RequestHandlerExtra) => unknown;
    toolInput?: unknown;
    toolResult?: unknown;
    hostContext?: unknown;
    hostCapabilities?: unknown;
    onCallTool?: (request: unknown, extra?: RequestHandlerExtra) => unknown;
    onOpenLink?: (url: string) => Promise<{ isError: boolean }>;
    onError?: (error: Error) => void;
  }

  export const AppRenderer: ComponentType<AppRendererProps>;
}
