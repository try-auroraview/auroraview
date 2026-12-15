export const AGENT_HOST_CONTRACT_SCHEMA = "auroraview.host-surface/v1" as const;

export type AgentHostSurfaceKind = "desktop" | "dcc-dock" | "web";

export interface AgentHostSurface {
  schema: typeof AGENT_HOST_CONTRACT_SCHEMA;
  kind: AgentHostSurfaceKind;
  /** Canonical DCC app identifier when embedded inside a DCC host; null when not specified. */
  dccApp: string | null;
  /** Optional live DCC instance identifier injected by the host bridge. */
  instanceId: string | null;
  /** True when running inside an AuroraView / DCC docked panel. */
  isEmbeddedDcc: boolean;
}

export interface AgentHostMemoryFile {
  path: string;
  content: string;
  hash: string;
  bytes: number;
}

/**
 * Host-agnostic personal memory contract so Desktop and embedded DCC AuroraView
 * AI assistants can share the same MEMORY.md / topic / recall backend without
 * coupling UI components to Tauri or a specific runtime transport.
 */
export interface AgentMemoryBridge {
  readFile(path: string, agentId?: string): Promise<AgentHostMemoryFile>;
  writeFile(params: {
    agentId?: string;
    path: string;
    content: string;
    expectedHash?: string;
  }): Promise<{ ok: boolean; path: string; hash: string }>;
  remember(params: {
    agentId?: string;
    content: string;
    source?: string;
    topic?: string;
  }): Promise<Record<string, unknown>>;
  recall(query: string, agentId?: string): Promise<{ query: string; results: string[] }>;
}

/**
 * Resolve host surface metadata from a URL query string without any DCC-specific
 * hardcoded fallbacks (never defaults to "maya" or any single DCC).
 */
export function resolveAgentHostSurface(
  search: string,
  normalizeDcc: (raw: string) => string = (raw) => raw.trim().toLowerCase(),
): AgentHostSurface {
  const params = new URLSearchParams(search.startsWith("?") ? search : `?${search}`);
  const explicitHost = (params.get("dccHost") || "").trim();
  const surface = (params.get("surface") || "").trim().toLowerCase();
  const rawDcc = explicitHost || (params.get("dcc") || "").trim();
  const instanceId = (params.get("instanceId") || "").trim() || null;

  const isEmbeddedDcc =
    Boolean(explicitHost) || surface === "auroraview" || surface === "dcc-dock";

  const dccApp = rawDcc ? normalizeDcc(rawDcc) || null : null;

  return {
    schema: AGENT_HOST_CONTRACT_SCHEMA,
    kind: isEmbeddedDcc ? "dcc-dock" : surface === "web" || surface === "mobile" ? "web" : "desktop",
    dccApp,
    instanceId,
    isEmbeddedDcc,
  };
}
