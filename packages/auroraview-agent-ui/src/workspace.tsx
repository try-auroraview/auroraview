import { useId, useState, type ReactNode } from "react";

type Panel = "history" | "conversation" | "preview";

export interface AgentWorkspaceProps {
  history?: ReactNode;
  children: ReactNode;
  preview?: ReactNode;
  previewVisible?: boolean;
  className?: string;
  labels?: Partial<Record<Panel, string>>;
  selectedPanel?: Panel;
  onPanelChange?: (panel: Panel) => void;
}

export function AgentWorkspace({ history, children, preview, previewVisible = true, className, labels, selectedPanel, onPanelChange }: AgentWorkspaceProps) {
  const [active, setActive] = useState<Panel>("conversation");
  const id = useId();
  const hasHistory = history != null;
  const hasPreview = preview != null && previewVisible;
  const selected = selectedPanel ?? active;
  const panel = (selected === "preview" && !hasPreview) || (selected === "history" && !hasHistory)
    ? "conversation" : selected;
  const buttons: [Panel, string][] = [];
  if (hasHistory) buttons.push(["history", labels?.history ?? "History"]);
  buttons.push(["conversation", labels?.conversation ?? "Chat"]);
  if (hasPreview) buttons.push(["preview", labels?.preview ?? "Preview"]);

  return <div className={`av-agent-workspace ${className ?? ""}`}>
    {buttons.length > 1 && <nav className="av-agent-navigation" aria-label={labels?.conversation ?? "Conversation panels"}>
      {buttons.map(([key, label]) => <button type="button" key={key}
        aria-controls={`${id}-${key}`} aria-pressed={panel === key}
        onClick={() => { setActive(key); onPanelChange?.(key); }}>{label}</button>)}
    </nav>}
    <div className="av-agent-panels" data-active={panel} data-history={hasHistory} data-preview={hasPreview}>
      {hasHistory && <div id={`${id}-history`} className="av-agent-history">{history}</div>}
      <div id={`${id}-conversation`} className="av-agent-conversation">{children}</div>
      {preview != null && <div id={`${id}-preview`} className="av-agent-preview" hidden={!hasPreview}>{preview}</div>}
    </div>
  </div>;
}
