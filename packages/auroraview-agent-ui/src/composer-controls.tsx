"use client";

import type { ComponentPropsWithoutRef, ReactNode } from "react";

/** Layout only. The caller owns the draft, transport, capabilities and submit policy. */
export function AgentComposerFooter({ controls, children, classes }: {
  controls?: ReactNode;
  children: ReactNode;
  classes?: { root?: string; controls?: string; actions?: string };
}) {
  return <div className={classes?.root ?? "av-agent-composer-footer"} data-dcc-slot="toolbar">
    <div className={classes?.controls ?? "av-agent-controls"}>{controls}</div>
    <div className={classes?.actions ?? "av-agent-composer-actions"}>{children}</div>
  </div>;
}

export type AgentVoiceState = "idle" | "starting" | "listening" | "stopping";

export interface AgentVoiceButtonProps extends Omit<ComponentPropsWithoutRef<"button">,
  "children" | "type" | "aria-pressed" | "aria-label" | "title"> {
  state: AgentVoiceState;
  label: string;
  title?: string;
}

/** Controlled microphone button. Mounting never requests access to the microphone. */
export function AgentVoiceButton({ state, label, title, className, disabled, ...props }: AgentVoiceButtonProps) {
  const active = state !== "idle";
  return <button {...props} type="button" data-voice-primary={true} data-voice-state={state}
    className={"av-agent-voice-button" + (className ? " " + className : "")}
    disabled={disabled || state === "stopping"}
    aria-pressed={active} aria-label={label} title={title ?? label}>
    <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor"
      strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
      {active
        ? <rect x="6" y="6" width="12" height="12" rx="2" fill="currentColor" />
        : <>
          <rect x="9" y="3" width="6" height="11" rx="3" />
          <path d="M5 11a7 7 0 0 0 14 0" />
          <path d="M12 18v3" />
        </>}
    </svg>
  </button>;
}

export interface AgentProjectPickerProps {
  /** A display name only. The native host retains the directory handle. */
  selectedName?: string;
  disabled?: boolean;
  onChoose?: () => void;
  onClear?: () => void;
  labels: { choose: string; change: string; clear: string };
}

export function AgentProjectPicker({ selectedName, disabled, onChoose, onClear, labels }: AgentProjectPickerProps) {
  const action = selectedName ? labels.change : labels.choose;
  return <span className="av-agent-project" data-dcc-slot="workspace">
    <button type="button" className="av-agent-project-choose" aria-label={action}
      title={selectedName ? action + " · " + selectedName : action}
      disabled={disabled || !onChoose} onClick={onChoose}>
      <svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor"
        strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
        <path d="M3 7V5a1 1 0 0 1 1-1h5l2 2h9a1 1 0 0 1 1 1v11a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2Z" />
        <path d="M3 10h18" />
      </svg>
      <span className="av-agent-project-label" aria-live="polite">{selectedName || labels.choose}</span>
      <svg width="12" height="12" viewBox="0 0 12 12" fill="none" stroke="currentColor" strokeWidth="1.5" aria-hidden="true">
        <path d="m2 4 4 4 4-4" />
      </svg>
    </button>
    {selectedName && <button type="button" className="av-agent-project-clear" title={labels.clear}
      aria-label={labels.clear} disabled={disabled || !onClear} onClick={onClear}>
      <svg width="14" height="14" viewBox="0 0 14 14" fill="none" stroke="currentColor"
        strokeWidth="1.5" aria-hidden="true"><path d="m3 3 8 8m0-8-8 8" /></svg>
    </button>}
  </span>;
}
