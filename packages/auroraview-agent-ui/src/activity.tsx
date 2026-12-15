"use client";

import { useId, useMemo, useState, type ReactNode } from "react";
import type {
  AgentActivity,
  AgentActivityStatus,
  AgentCommandActivity,
  AgentDiffActivity,
  AgentToolActivity,
} from "./activity-model.js";

const initialDiffLines = 240;
const diffLineStep = 240;
const maxDiffLines = 2_000;

export interface AgentActivityLabels {
  activity: string;
  tool: string;
  command: string;
  diff: string;
  showDetails: string;
  hideDetails: string;
  input: string;
  output: string;
  error: string;
  workingDirectory: string;
  exitCode: string;
  noOutput: string;
  copyDiff: string;
  copied: string;
  copyFailed: string;
  expandDiff: string;
  collapseDiff: string;
  loadMoreLines: string;
  diffTruncated: string;
  pending: string;
  running: string;
  completed: string;
  failed: string;
  cancelled: string;
}

const englishLabels: AgentActivityLabels = {
  activity: "Agent activity",
  tool: "Tool",
  command: "Command",
  diff: "Diff",
  showDetails: "Show details",
  hideDetails: "Hide details",
  input: "Input",
  output: "Output",
  error: "Error",
  workingDirectory: "Working directory",
  exitCode: "Exit code",
  noOutput: "No output",
  copyDiff: "Copy diff",
  copied: "Copied",
  copyFailed: "Copy failed",
  expandDiff: "Expand diff",
  collapseDiff: "Collapse diff",
  loadMoreLines: "Load more lines",
  diffTruncated: "The visual preview is truncated. Copy diff still contains the complete validated patch.",
  pending: "Pending",
  running: "Running",
  completed: "Completed",
  failed: "Failed",
  cancelled: "Cancelled",
};

export interface AgentActivityListProps {
  activities: readonly AgentActivity[];
  className?: string;
  labels?: Partial<AgentActivityLabels>;
  formatTime?: (date: Date) => string;
  copyText?: (text: string) => Promise<void>;
}

export interface AgentToolCardProps {
  activity: AgentToolActivity;
  labels?: Partial<AgentActivityLabels>;
  formatTime?: (date: Date) => string;
}

export interface AgentCommandCardProps {
  activity: AgentCommandActivity;
  labels?: Partial<AgentActivityLabels>;
  formatTime?: (date: Date) => string;
}

export interface AgentDiffPreviewProps {
  activity: AgentDiffActivity;
  labels?: Partial<AgentActivityLabels>;
  formatTime?: (date: Date) => string;
  copyText?: (text: string) => Promise<void>;
}

type DiffLineKind = "context" | "add" | "remove" | "hunk" | "meta";

interface DiffLine {
  kind: DiffLineKind;
  oldLine?: number;
  newLine?: number;
  text: string;
}

function labelsWithOverrides(labels?: Partial<AgentActivityLabels>) {
  return { ...englishLabels, ...labels };
}

function timeFormatter(formatTime?: (date: Date) => string) {
  if (formatTime) return formatTime;
  const formatter = new Intl.DateTimeFormat(undefined, {
    hour: "2-digit",
    minute: "2-digit",
    second: "2-digit",
  });
  return (date: Date) => formatter.format(date);
}

function Status({ status, labels }: { status: AgentActivityStatus; labels: AgentActivityLabels }) {
  const symbols: Record<AgentActivityStatus, string> = {
    pending: "·",
    running: "…",
    completed: "✓",
    failed: "!",
    cancelled: "×",
  };
  return <span className="av-agent-activity-status" data-status={status} role="status">
    <span aria-hidden="true">{symbols[status]}</span>{labels[status]}
  </span>;
}

function ActivityTime({ activity, formatTime }: { activity: AgentActivity; formatTime?: (date: Date) => string }) {
  if (!activity.startedAt) return null;
  const start = new Date(activity.startedAt);
  if (Number.isNaN(start.getTime())) return null;
  const end = activity.endedAt ? new Date(activity.endedAt) : undefined;
  const validEnd = end && !Number.isNaN(end.getTime()) ? end : undefined;
  const format = timeFormatter(formatTime);
  return <span className="av-agent-activity-time">
    <time dateTime={start.toISOString()}>{format(start)}</time>
    {validEnd && <><span aria-hidden="true">–</span><time dateTime={validEnd.toISOString()}>{format(validEnd)}</time></>}
  </span>;
}

function DetailSection({ label, children, code = false }: { label: string; children: ReactNode; code?: boolean }) {
  return <section className="av-agent-activity-detail">
    <h4>{label}</h4>
    {code ? <pre>{children}</pre> : <div>{children}</div>}
  </section>;
}

function ActivityCard({
  kind,
  title,
  summary,
  activity,
  labels,
  formatTime,
  children,
}: {
  kind: "tool" | "command";
  title: string;
  summary: string;
  activity: AgentToolActivity | AgentCommandActivity;
  labels: AgentActivityLabels;
  formatTime?: (date: Date) => string;
  children: ReactNode;
}) {
  const [expanded, setExpanded] = useState(false);
  const detailsId = useId();
  const kindLabel = kind === "tool" ? labels.tool : labels.command;
  return <article className="av-agent-activity-card" data-kind={kind} data-status={activity.status}>
    <button type="button" className="av-agent-activity-summary" aria-expanded={expanded}
      aria-controls={detailsId} title={expanded ? labels.hideDetails : labels.showDetails}
      onClick={() => setExpanded((value) => !value)}>
      <span className="av-agent-activity-kind" aria-hidden="true">{kind === "tool" ? "◇" : "$"}</span>
      <span className="av-agent-activity-label">{kindLabel}</span>
      <span className="av-agent-activity-title" title={title}>{title}</span>
      {summary && <span className="av-agent-activity-summary-text" title={summary}>{summary}</span>}
      <Status status={activity.status} labels={labels} />
      <ActivityTime activity={activity} formatTime={formatTime} />
      <span className="av-agent-activity-chevron" aria-hidden="true">{expanded ? "⌃" : "⌄"}</span>
    </button>
    {expanded && <div className="av-agent-activity-details" id={detailsId}>{children}</div>}
  </article>;
}

export function AgentToolCard({ activity, labels: overrides, formatTime }: AgentToolCardProps) {
  const labels = labelsWithOverrides(overrides);
  const summary = activity.input?.split(/\r?\n/u)[0]?.trim() ?? "";
  return <ActivityCard kind="tool" title={activity.name} summary={summary} activity={activity}
    labels={labels} formatTime={formatTime}>
    {activity.input && <DetailSection label={labels.input} code>{activity.input}</DetailSection>}
    {activity.error && <DetailSection label={labels.error} code>{activity.error}</DetailSection>}
    <DetailSection label={labels.output} code>{activity.output || labels.noOutput}</DetailSection>
  </ActivityCard>;
}

export function AgentCommandCard({ activity, labels: overrides, formatTime }: AgentCommandCardProps) {
  const labels = labelsWithOverrides(overrides);
  return <ActivityCard kind="command" title={activity.command.split(/\r?\n/u)[0] ?? activity.command}
    summary={activity.cwd ?? ""} activity={activity} labels={labels} formatTime={formatTime}>
    <DetailSection label={labels.command} code>{activity.command}</DetailSection>
    {activity.cwd && <DetailSection label={labels.workingDirectory} code>{activity.cwd}</DetailSection>}
    {activity.exitCode !== undefined && <DetailSection label={labels.exitCode}>{activity.exitCode}</DetailSection>}
    {activity.error && <DetailSection label={labels.error} code>{activity.error}</DetailSection>}
    <DetailSection label={labels.output} code>{activity.output || labels.noOutput}</DetailSection>
  </ActivityCard>;
}

function humanLine(value: number | undefined) {
  return value === undefined ? "" : String(value);
}

export function parseUnifiedDiff(patch: string): DiffLine[] {
  const result: DiffLine[] = [];
  let oldLine: number | undefined;
  let newLine: number | undefined;
  for (const text of patch.replaceAll("\r\n", "\n").split("\n")) {
    const hunk = /^@@ -(\d+)(?:,\d+)? \+(\d+)(?:,\d+)? @@/u.exec(text);
    if (hunk) {
      oldLine = Number(hunk[1]);
      newLine = Number(hunk[2]);
      result.push({ kind: "hunk", text });
      continue;
    }
    if (text.startsWith("\\ No newline at end of file")) {
      result.push({ kind: "meta", text });
      continue;
    }
    if (text.startsWith("+")) {
      result.push({ kind: "add", newLine, text });
      if (newLine !== undefined) newLine += 1;
      continue;
    }
    if (text.startsWith("-")) {
      result.push({ kind: "remove", oldLine, text });
      if (oldLine !== undefined) oldLine += 1;
      continue;
    }
    if (text.startsWith(" ")) {
      result.push({ kind: "context", oldLine, newLine, text });
      if (oldLine !== undefined) oldLine += 1;
      if (newLine !== undefined) newLine += 1;
      continue;
    }
    result.push({ kind: "meta", text });
  }
  return result;
}

async function defaultCopyText(text: string) {
  if (typeof navigator === "undefined" || !navigator.clipboard?.writeText) {
    throw new Error("Clipboard API is unavailable");
  }
  await navigator.clipboard.writeText(text);
}

export function AgentDiffPreview({ activity, labels: overrides, formatTime, copyText }: AgentDiffPreviewProps) {
  const labels = labelsWithOverrides(overrides);
  const [expanded, setExpanded] = useState(false);
  const [visibleLines, setVisibleLines] = useState(initialDiffLines);
  const [copyState, setCopyState] = useState<"idle" | "copied" | "failed">("idle");
  const detailsId = useId();
  const lines = useMemo(() => expanded ? parseUnifiedDiff(activity.patch) : [], [activity.patch, expanded]);
  const limited = lines.length > maxDiffLines;
  const loadable = Math.min(lines.length, maxDiffLines);
  const shown = lines.slice(0, Math.min(visibleLines, maxDiffLines));
  const title = activity.path || labels.diff;

  async function copy() {
    try {
      await (copyText ?? defaultCopyText)(activity.patch);
      setCopyState("copied");
    } catch {
      setCopyState("failed");
    }
  }

  return <article className="av-agent-activity-card av-agent-diff" data-kind="diff" data-status={activity.status}>
    <div className="av-agent-diff-toolbar">
      <button type="button" className="av-agent-activity-summary" aria-expanded={expanded}
        aria-controls={detailsId} onClick={() => setExpanded((value) => !value)}>
        <span className="av-agent-activity-kind" aria-hidden="true">±</span>
        <span className="av-agent-activity-label">{labels.diff}</span>
        <span className="av-agent-activity-title" title={title}>{title}</span>
        <Status status={activity.status} labels={labels} />
        <ActivityTime activity={activity} formatTime={formatTime} />
        <span className="av-agent-activity-chevron" aria-hidden="true">{expanded ? "⌃" : "⌄"}</span>
      </button>
      <button type="button" className="av-agent-activity-action" aria-live="polite" onClick={() => void copy()}>
        {copyState === "copied" ? labels.copied : copyState === "failed" ? labels.copyFailed : labels.copyDiff}
      </button>
    </div>
    {expanded && <div className="av-agent-diff-details" id={detailsId}>
      <div className="av-agent-diff-code" role="region" aria-label={`${labels.diff}: ${title}`}>
        {shown.map((line, index) => <div className="av-agent-diff-line" data-line-kind={line.kind} key={`${index}:${line.text}`}>
          <span className="av-agent-diff-number" aria-hidden="true">{humanLine(line.oldLine)}</span>
          <span className="av-agent-diff-number" aria-hidden="true">{humanLine(line.newLine)}</span>
          <span className="av-agent-diff-code-text">{line.text || " "}</span>
        </div>)}
      </div>
      {(shown.length < loadable || (limited && shown.length >= maxDiffLines)) && <div className="av-agent-diff-footer">
        {shown.length < loadable && <button type="button" className="av-agent-activity-action"
          onClick={() => setVisibleLines((count) => count + diffLineStep)}>{labels.loadMoreLines}</button>}
        {limited && shown.length >= maxDiffLines && <p role="status">{labels.diffTruncated}</p>}
      </div>}
    </div>}
  </article>;
}

export function AgentActivityList({ activities, className, labels, formatTime, copyText }: AgentActivityListProps) {
  if (!activities.length) return null;
  return <section className={`av-agent-activities ${className ?? ""}`} aria-label={labels?.activity ?? englishLabels.activity}>
    {activities.map((activity, index) => {
      const key = activity.id ?? `${activity.kind}:${index}`;
      if (activity.kind === "tool") return <AgentToolCard key={key} activity={activity} labels={labels} formatTime={formatTime} />;
      if (activity.kind === "command") return <AgentCommandCard key={key} activity={activity} labels={labels} formatTime={formatTime} />;
      return <AgentDiffPreview key={key} activity={activity} labels={labels} formatTime={formatTime} copyText={copyText} />;
    })}
  </section>;
}
