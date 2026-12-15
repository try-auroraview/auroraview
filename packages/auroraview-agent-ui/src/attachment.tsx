"use client";

import type { ReactNode } from "react";

export interface AgentAttachment {
  id: string;
  name: string;
  kind?: "document" | "code" | "image" | "table" | "model" | "file";
  typeLabel?: string;
  sizeBytes?: number;
  previewText?: string;
}

export interface AgentAttachmentCardProps {
  attachment: AgentAttachment;
  onOpen?: (attachment: AgentAttachment) => void;
  compact?: boolean;
  icon?: ReactNode;
  openLabel?: string;
  formatSize?: (bytes: number) => string;
}

function fileSize(bytes: number) {
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1024 ** 2) return `${(bytes / 1024).toFixed(1)} KB`;
  return `${(bytes / 1024 ** 2).toFixed(1)} MB`;
}

export function AgentAttachmentCard({ attachment, onOpen, compact = false, icon, openLabel = "Open attachment", formatSize = fileSize }: AgentAttachmentCardProps) {
  const { name, typeLabel, kind = "file", previewText, sizeBytes } = attachment;
  const meta = [typeLabel ?? kind, typeof sizeBytes === "number" && Number.isFinite(sizeBytes) && sizeBytes >= 0 ? formatSize(sizeBytes) : undefined].filter(Boolean).join(" · ");
  const body = <>
    {!compact && <span className="av-agent-attachment-preview" aria-hidden="true">{previewText?.trim().slice(0, 800) || name}</span>}
    <span className="av-agent-attachment-footer">
      <span className="av-agent-attachment-icon" aria-hidden="true">{icon ?? (kind === "image" ? "▧" : kind === "model" ? "◇" : "▤")}</span>
      <span className="av-agent-attachment-label"><strong>{name}</strong><small>{meta}</small></span>
      {onOpen && <span aria-hidden="true">↗</span>}
    </span>
  </>;
  const className = `av-agent-attachment${compact ? " av-agent-attachment-compact" : ""}`;
  return onOpen ? <button type="button" className={className} title={`${openLabel}: ${name}`}
    aria-label={`${openLabel}: ${name}`} onClick={() => onOpen(attachment)}>{body}</button>
    : <div className={className}>{body}</div>;
}

export interface AgentAttachmentListProps extends Omit<AgentAttachmentCardProps, "attachment" | "icon"> {
  attachments: readonly AgentAttachment[];
  label?: string;
}

export function AgentAttachmentList({ attachments, label = "Attachments", ...props }: AgentAttachmentListProps) {
  if (!attachments.length) return null;
  return <section className="av-agent-attachments" aria-label={label}>
    {attachments.map((attachment) => <AgentAttachmentCard key={attachment.id} attachment={attachment} {...props} />)}
  </section>;
}
