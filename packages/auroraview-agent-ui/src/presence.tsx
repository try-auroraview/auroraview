"use client";

import type { ReactNode } from "react";

export type AgentPresencePhase =
  | "idle"
  | "thinking"
  | "executing"
  | "memory"
  | "streaming"
  | "attention"
  | "done"
  | "error";

export interface AgentPresenceLabels {
  idle: string;
  thinking: string;
  executing: string;
  memory: string;
  streaming: string;
  attention: string;
  done: string;
  error: string;
}

const englishLabels: AgentPresenceLabels = {
  idle: "Ready",
  thinking: "Thinking…",
  executing: "Working…",
  memory: "Organizing memory…",
  streaming: "Responding…",
  attention: "Needs input",
  done: "Done",
  error: "Failed",
};

export interface AgentPresenceResolutionInput {
  running?: boolean;
  streaming?: boolean;
  awaitingInput?: boolean;
  failed?: boolean;
  completed?: boolean;
  /** Optional host-classified phase override (e.g. "memory" or "executing"). */
  activePhase?: AgentPresencePhase;
}

/**
 * Deterministic, host-independent resolver mapping normalized turn state to a calm
 * Muse-style presence phase without guessing from localized text.
 */
export function resolveAgentPresencePhase(input: AgentPresenceResolutionInput): AgentPresencePhase {
  if (input.failed) return "error";
  if (input.awaitingInput) return "attention";
  if (input.activePhase && input.activePhase !== "idle") return input.activePhase;
  if (input.streaming) return "streaming";
  if (input.running) return "thinking";
  if (input.completed) return "done";
  return "idle";
}

export interface AgentPresenceStatusProps {
  phase: AgentPresencePhase;
  /** Optional concise micro-status detail supplied by the host. */
  detail?: string;
  /** Hide completely when `phase === "idle"` and no `detail` is provided. */
  hideWhenIdle?: boolean;
  avatar?: ReactNode;
  labels?: Partial<AgentPresenceLabels>;
  className?: string;
}

/**
 * Calm Muse-inspired micro-status pill with a subtle non-distracting status dot.
 * Avoids erratic bouncing animations so headers and sidebars stay readable.
 */
export function AgentPresenceStatus({
  phase,
  detail,
  hideWhenIdle = false,
  avatar,
  labels: overrides,
  className,
}: AgentPresenceStatusProps) {
  const trimmed = detail?.trim();
  if (hideWhenIdle && phase === "idle" && !trimmed) return null;
  const labels = { ...englishLabels, ...overrides };
  const text = trimmed || labels[phase];
  const active =
    phase === "thinking" || phase === "executing" || phase === "memory" || phase === "streaming";

  return (
    <div
      className={["av-agent-presence", className].filter(Boolean).join(" ")}
      data-phase={phase}
      data-active={active}
      role="status"
      aria-live="polite"
    >
      {avatar && <span className="av-agent-presence-avatar">{avatar}</span>}
      <span className="av-agent-presence-dot" aria-hidden="true" />
      <span className="av-agent-presence-text">{text}</span>
    </div>
  );
}
