export const AGENT_ACTIVITY_SCHEMA = "auroraview.activity/v1" as const;

export const AGENT_ACTIVITY_LIMITS = Object.freeze({
  activities: 32,
  id: 256,
  name: 512,
  command: 16_384,
  path: 2_048,
  cwd: 8_192,
  input: 131_072,
  output: 524_288,
  error: 131_072,
  patch: 1_048_576,
});

export type AgentActivityStatus = "pending" | "running" | "completed" | "failed" | "cancelled";

interface AgentActivityBase {
  /** Stable host or runtime identity. When absent, the list uses a deterministic UI key. */
  id?: string;
  status: AgentActivityStatus;
  startedAt?: string;
  endedAt?: string;
}

export interface AgentToolActivity extends AgentActivityBase {
  kind: "tool";
  name: string;
  input?: string;
  output?: string;
  error?: string;
}

export interface AgentCommandActivity extends AgentActivityBase {
  kind: "command";
  command: string;
  cwd?: string;
  output?: string;
  error?: string;
  exitCode?: number;
}

export interface AgentDiffActivity extends AgentActivityBase {
  kind: "diff";
  path?: string;
  patch: string;
}

export type AgentActivity = AgentToolActivity | AgentCommandActivity | AgentDiffActivity;

export interface AgentActivityFenceResult {
  /** Message content with validated activity fences removed. Invalid fences remain visible. */
  content: string;
  activities: AgentActivity[];
}

const fenceLanguages = {
  "auroraview-tool": "tool",
  "auroraview-command": "command",
  "auroraview-diff": "diff",
  "auroraview-activity": undefined,
} as const;

type FenceLanguage = keyof typeof fenceLanguages;

const statusAliases: Readonly<Record<string, AgentActivityStatus>> = {
  pending: "pending",
  queued: "pending",
  running: "running",
  in_progress: "running",
  completed: "completed",
  succeeded: "completed",
  success: "completed",
  failed: "failed",
  error: "failed",
  cancelled: "cancelled",
  canceled: "cancelled",
};

function record(value: unknown): Record<string, unknown> | undefined {
  return value && typeof value === "object" && !Array.isArray(value)
    ? value as Record<string, unknown>
    : undefined;
}

function text(value: unknown, limit: number, required = false) {
  if (typeof value !== "string") return;
  if (required && !value.trim()) return;
  if (value.length > limit) return;
  return value;
}

function timestamp(value: unknown) {
  if (value === undefined || value === null) return;
  if (typeof value !== "string" || !value.trim() || !Number.isFinite(Date.parse(value))) return;
  return value;
}

function status(value: unknown) {
  if (typeof value !== "string") return;
  const key = value.trim().toLowerCase();
  return Object.hasOwn(statusAliases, key) ? statusAliases[key] : undefined;
}

function integer(value: unknown) {
  if (value === undefined || value === null) return;
  if (typeof value !== "number" || !Number.isSafeInteger(value)) return;
  return value;
}

function base(value: Record<string, unknown>) {
  const id = value.id === undefined || value.id === null
    ? undefined
    : text(value.id, AGENT_ACTIVITY_LIMITS.id, true);
  const activityStatus = status(value.status);
  const startedAt = timestamp(value.startedAt);
  const endedAt = timestamp(value.endedAt);
  if ((value.id !== undefined && value.id !== null && !id) || !activityStatus
    || (value.startedAt !== undefined && value.startedAt !== null && !startedAt)
    || (value.endedAt !== undefined && value.endedAt !== null && !endedAt)) return;
  return { id, status: activityStatus, startedAt, endedAt };
}

function readActivity(value: unknown, expectedKind?: "tool" | "command" | "diff"): AgentActivity | undefined {
  const item = record(value);
  if (!item) return;
  if (item.schema !== undefined && item.schema !== AGENT_ACTIVITY_SCHEMA) return;
  const kind = item.kind;
  if (kind !== "tool" && kind !== "command" && kind !== "diff") return;
  if (expectedKind && kind !== expectedKind) return;
  const common = base(item);
  if (!common) return;

  if (kind === "tool") {
    const name = text(item.name, AGENT_ACTIVITY_LIMITS.name, true);
    const input = text(item.input, AGENT_ACTIVITY_LIMITS.input);
    const output = text(item.output, AGENT_ACTIVITY_LIMITS.output);
    const error = text(item.error, AGENT_ACTIVITY_LIMITS.error);
    if (!name || (item.input != null && input === undefined) || (item.output != null && output === undefined)
      || (item.error != null && error === undefined)) return;
    return { ...common, kind, name, input, output, error };
  }

  if (kind === "command") {
    const command = text(item.command, AGENT_ACTIVITY_LIMITS.command, true);
    const cwd = text(item.cwd, AGENT_ACTIVITY_LIMITS.cwd);
    const output = text(item.output, AGENT_ACTIVITY_LIMITS.output);
    const error = text(item.error, AGENT_ACTIVITY_LIMITS.error);
    const exitCode = integer(item.exitCode);
    if (!command || (item.cwd != null && cwd === undefined) || (item.output != null && output === undefined)
      || (item.error != null && error === undefined) || (item.exitCode != null && exitCode === undefined)) return;
    return { ...common, kind, command, cwd, output, error, exitCode };
  }

  const path = text(item.path, AGENT_ACTIVITY_LIMITS.path);
  const patch = text(item.patch, AGENT_ACTIVITY_LIMITS.patch, true);
  if (item.path != null && path === undefined) return;
  if (!patch) return;
  return { ...common, kind, path, patch };
}

/** Validates an untrusted activity extension and drops invalid entries. */
export function readAgentActivities(value: unknown): AgentActivity[] {
  if (!Array.isArray(value)) return [];
  return value.slice(0, AGENT_ACTIVITY_LIMITS.activities).flatMap((item) => {
    const activity = readActivity(item);
    return activity ? [activity] : [];
  });
}

/** Prefers host-normalized data when a fence repeats the same activity ID. */
export function mergeAgentActivities(
  primary: readonly AgentActivity[],
  secondary: readonly AgentActivity[],
): AgentActivity[] {
  const seen = new Set<string>();
  const merged: AgentActivity[] = [];
  for (const activity of [...primary, ...secondary]) {
    if (activity.id) {
      if (seen.has(activity.id)) continue;
      seen.add(activity.id);
    }
    merged.push(activity);
    if (merged.length >= AGENT_ACTIVITY_LIMITS.activities) break;
  }
  return merged;
}

function parseFencePayload(payload: string, expectedKind?: "tool" | "command" | "diff") {
  if (payload.length > AGENT_ACTIVITY_LIMITS.patch + 32_768) return;
  let parsed: unknown;
  try {
    parsed = JSON.parse(payload);
  } catch {
    return;
  }
  return readActivity(parsed, expectedKind);
}

/**
 * Extracts AuroraView activity cards from validated fenced JSON. Only exact,
 * allowlisted fence languages are consumed. Invalid or oversized fences remain
 * in the Markdown so a reader never loses the original content.
 */
export function parseAgentActivityFences(content: string): AgentActivityFenceResult {
  const lines = content.replaceAll("\r\n", "\n").split("\n");
  const output: string[] = [];
  const activities: AgentActivity[] = [];
  for (let index = 0; index < lines.length;) {
    const opening = /^ {0,3}```\s*([A-Za-z0-9_-]+)\s*$/u.exec(lines[index]);
    if (!opening || !Object.hasOwn(fenceLanguages, opening[1])) {
      output.push(lines[index]);
      index += 1;
      continue;
    }

    const language = opening[1] as FenceLanguage;
    let closing = index + 1;
    while (closing < lines.length && !/^ {0,3}```\s*$/u.test(lines[closing])) closing += 1;
    if (closing >= lines.length) {
      output.push(lines[index]);
      index += 1;
      continue;
    }

    const expectedKind = fenceLanguages[language];
    const activity = activities.length < AGENT_ACTIVITY_LIMITS.activities
      ? parseFencePayload(lines.slice(index + 1, closing).join("\n"), expectedKind)
      : undefined;
    if (!activity) {
      output.push(...lines.slice(index, closing + 1));
    } else {
      activities.push(activity);
    }
    index = closing + 1;
  }

  return {
    content: activities.length
      ? output.join("\n").replace(/\n{3,}/gu, "\n\n").trim()
      : content,
    activities,
  };
}
