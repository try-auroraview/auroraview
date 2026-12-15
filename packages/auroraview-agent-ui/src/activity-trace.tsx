"use client";

import { useId, useState } from "react";
import { AgentActivityList, type AgentActivityListProps } from "./activity.js";

export interface AgentActivityTraceProps extends AgentActivityListProps {
  running?: boolean;
  summary?: string;
  notes?: string;
  defaultExpanded?: boolean;
  traceLabels?: Partial<{ working: string; completed: string; failed: string; notes: string; show: string; hide: string }>;
}

/** Compact disclosure over normalized activity; host-specific filtering belongs in the host. */
export function AgentActivityTrace({
  activities, running, summary, notes, defaultExpanded = false, traceLabels, ...props
}: AgentActivityTraceProps) {
  const [expanded, setExpanded] = useState(defaultExpanded);
  const id = useId();
  const labels = { working: "Working…", completed: "Activity completed", failed: "Some activity failed",
    notes: "Notes", show: "Show activity", hide: "Hide activity", ...traceLabels };
  const expandable = activities.length > 0 || !!notes;
  const working = running ?? activities.some((activity) => activity.status === "running" || activity.status === "pending");
  if (!expandable && !working) return null;
  const failed = activities.some((activity) => activity.status === "failed");
  const headline = summary ?? (failed ? labels.failed : working ? labels.working : labels.completed);
  return <section className="av-agent-trace">
    <button type="button" className="av-agent-trace-summary" aria-expanded={expanded} aria-controls={id}
      disabled={!expandable} title={expanded ? labels.hide : labels.show} onClick={() => setExpanded((value) => !value)}>
      <span aria-hidden="true">{failed ? "!" : working ? "◌" : "✓"}</span>
      <span role="status">{headline}</span>
      {activities.length > 0 && <span className="av-agent-trace-count">{activities.length}</span>}
      {expandable && <span aria-hidden="true">{expanded ? "⌄" : "›"}</span>}
    </button>
    {expanded && <div id={id} className="av-agent-trace-details">
      <AgentActivityList activities={activities} {...props} />
      {notes && <section className="av-agent-trace-notes"><h4>{labels.notes}</h4><p>{notes}</p></section>}
    </div>}
  </section>;
}
