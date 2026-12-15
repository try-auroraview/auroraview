"use client";

import { useId, type ReactNode } from "react";
import { readAgentApproval, type AgentApproval, type AgentApprovalDecision } from "./approval-model.js";

export interface AgentApprovalLabels {
  pending: string;
  approved: string;
  rejected: string;
  cancelled: string;
  expired: string;
  submitting: string;
  approve: string;
  reject: string;
}

const englishLabels: AgentApprovalLabels = {
  pending: "Awaiting approval",
  approved: "Approved",
  rejected: "Rejected",
  cancelled: "Cancelled",
  expired: "Expired",
  submitting: "Submitting decision…",
  approve: "Approve",
  reject: "Reject",
};

export interface AgentApprovalCardProps {
  approval: AgentApproval;
  /** Omit on read-only surfaces. The host handles errors and publishes the next snapshot. */
  onDecide?: (decision: AgentApprovalDecision) => void;
  /** Remains true until the host confirms the result or reports an error. */
  submitting?: boolean;
  error?: string;
  disabled?: boolean;
  labels?: Partial<AgentApprovalLabels>;
  className?: string;
  /** Host-rendered details, such as a command or diff preview. */
  children?: ReactNode;
  /** Optional custom action controls for multi-option host approval flows. */
  actions?: ReactNode;
}

/** Controlled approval view: clicks emit intent; only props can resolve the request. */
export function AgentApprovalCard({
  approval, onDecide, submitting = false, error, disabled = false,
  labels: overrides, className, children, actions,
}: AgentApprovalCardProps) {
  const titleId = useId();
  const descriptionId = useId();
  const errorId = useId();
  const request = readAgentApproval(approval);
  if (!request) return null;
  const labels = { ...englishLabels, ...overrides };
  const pending = request.status === "pending";
  const busy = pending && submitting;
  const message = pending ? error : undefined;
  const canDecide = pending && !busy && !disabled && !!onDecide;
  const approvalId = request.id;
  const describedBy = [request.description && descriptionId, message && errorId].filter(Boolean).join(" ") || undefined;

  function decide(decision: AgentApprovalDecision["decision"]) {
    if (canDecide) onDecide?.({ approvalId, decision });
  }

  return <article className={["av-agent-approval", className].filter(Boolean).join(" ")}
    data-approval-id={request.id} data-status={request.status} aria-labelledby={titleId}
    aria-describedby={describedBy} aria-busy={busy}>
    <header className="av-agent-approval-header">
      <h3 id={titleId}>{request.title}</h3>
      <span className="av-agent-approval-status" role="status">
        {busy ? labels.submitting : labels[request.status]}
      </span>
    </header>
    {request.description && <p className="av-agent-approval-description" id={descriptionId}>{request.description}</p>}
    {children && <div className="av-agent-approval-details">{children}</div>}
    {message && <p className="av-agent-approval-error" role="alert" id={errorId}>{message}</p>}
    {pending && actions ? (
      <div className="av-agent-approval-actions">{actions}</div>
    ) : pending && onDecide ? (
      <div className="av-agent-approval-actions">
        <button type="button" disabled={!canDecide} onClick={() => decide("reject")}>{labels.reject}</button>
        <button type="button" data-primary="true" disabled={!canDecide} onClick={() => decide("approve")}>{labels.approve}</button>
      </div>
    ) : null}
  </article>;
}
