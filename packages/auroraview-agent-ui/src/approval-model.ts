export const AGENT_APPROVAL_SCHEMA = "auroraview.approval/v1" as const;

export const AGENT_APPROVAL_LIMITS = Object.freeze({ id: 256, title: 512, description: 16_384 });

export type AgentApprovalStatus = "pending" | "approved" | "rejected" | "cancelled" | "expired";

/** A host-owned snapshot. An approved request does not imply successful execution. */
export interface AgentApproval {
  /** Stable identity from the originating host, preserved across every surface. */
  id: string;
  title: string;
  description?: string;
  status: AgentApprovalStatus;
}

/** An intent to submit to the originating host, not an authoritative result. */
export interface AgentApprovalDecision {
  approvalId: string;
  decision: "approve" | "reject";
}

function boundedText(value: unknown, limit: number, required = false): value is string {
  return typeof value === "string" && value.length <= limit && (!required || !!value.trim());
}

/** Validate host data. Approval requests are never extracted from assistant Markdown. */
export function readAgentApproval(value: unknown): AgentApproval | undefined {
  if (!value || typeof value !== "object" || Array.isArray(value)) return;
  const item = value as Record<string, unknown>;
  if (item.schema !== undefined && item.schema !== AGENT_APPROVAL_SCHEMA) return;
  if (!boundedText(item.id, AGENT_APPROVAL_LIMITS.id, true)
    || !boundedText(item.title, AGENT_APPROVAL_LIMITS.title, true)) return;
  let description: string | undefined;
  if (item.description !== undefined) {
    if (!boundedText(item.description, AGENT_APPROVAL_LIMITS.description)) return;
    description = item.description;
  }
  const status = item.status;
  if (status !== "pending" && status !== "approved" && status !== "rejected"
    && status !== "cancelled" && status !== "expired") return;
  return { id: item.id, title: item.title, description, status };
}
