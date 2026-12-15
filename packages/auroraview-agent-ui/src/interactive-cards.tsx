"use client";

import { useId, useState, type FormEvent, type ReactNode } from "react";
import { AgentDiffPreview } from "./activity.js";

export interface AgentChoiceOption {
  id: string;
  label: string;
  description?: string;
  badge?: string;
  disabled?: boolean;
}

export interface AgentChoiceCardProps {
  title?: string;
  description?: string;
  options: readonly AgentChoiceOption[];
  selectedId?: string;
  /** Controlled selection intent; prompt construction and dispatch remain in the host. */
  onSelect?: (option: AgentChoiceOption) => void;
  disabled?: boolean;
  className?: string;
}

/** Controlled single-choice decision card. */
export function AgentChoiceCard({
  title,
  description,
  options,
  selectedId,
  onSelect,
  disabled = false,
  className,
}: AgentChoiceCardProps) {
  const titleId = useId();
  const valid = options.filter((opt) => opt && typeof opt.id === "string" && opt.id.trim() && opt.label.trim());
  if (!valid.length) return null;

  return (
    <section
      className={["av-agent-choice-card", className].filter(Boolean).join(" ")}
      aria-labelledby={title ? titleId : undefined}
    >
      {title && <h4 id={titleId} className="av-agent-card-heading">{title}</h4>}
      {description && <p className="av-agent-card-description">{description}</p>}
      <div className="av-agent-choice-list" role="group" aria-labelledby={title ? titleId : undefined}>
        {valid.map((option) => {
          const selected = selectedId === option.id;
          const itemDisabled = disabled || Boolean(option.disabled) || !onSelect;
          return (
            <button
              key={option.id}
              type="button"
              className="av-agent-choice-option"
              data-selected={selected}
              aria-pressed={selected}
              disabled={itemDisabled}
              onClick={() => {
                if (!itemDisabled) onSelect?.(option);
              }}
            >
              <span className="av-agent-choice-main">
                <strong>{option.label}</strong>
                {option.description && <small>{option.description}</small>}
              </span>
              {option.badge && <span className="av-agent-target-badge">{option.badge}</span>}
            </button>
          );
        })}
      </div>
    </section>
  );
}

export type AgentParameterValue = string | number | boolean;

export interface AgentParameterSelectOption {
  value: string;
  label: string;
}

export interface AgentParameterField {
  id: string;
  label: string;
  kind?: "text" | "number" | "range" | "select" | "boolean";
  placeholder?: string;
  description?: string;
  min?: number;
  max?: number;
  step?: number;
  options?: readonly AgentParameterSelectOption[];
  defaultValue?: AgentParameterValue;
}

export interface AgentParameterFormLabels {
  submit: string;
  submitting: string;
}

const englishFormLabels: AgentParameterFormLabels = {
  submit: "Apply",
  submitting: "Applying…",
};

export interface AgentParameterFormProps {
  title?: string;
  description?: string;
  fields: readonly AgentParameterField[];
  /** Controlled values keyed by `field.id`. */
  values: Readonly<Record<string, AgentParameterValue>>;
  onChange?: (fieldId: string, value: AgentParameterValue) => void;
  /** Structured submission callback; prompt/tool dispatch stays in the host. */
  onSubmit?: (values: Record<string, AgentParameterValue>) => void;
  submitting?: boolean;
  disabled?: boolean;
  labels?: Partial<AgentParameterFormLabels>;
  className?: string;
}

/** Controlled structured parameter form view. */
export function AgentParameterForm({
  title,
  description,
  fields,
  values,
  onChange,
  onSubmit,
  submitting = false,
  disabled = false,
  labels: overrides,
  className,
}: AgentParameterFormProps) {
  const titleId = useId();
  const baseId = useId();
  const validFields = fields.filter((f) => f && typeof f.id === "string" && f.id.trim() && f.label.trim());
  if (!validFields.length) return null;
  const labels = { ...englishFormLabels, ...overrides };
  const interactive = !disabled && !submitting;

  function resolveValue(field: AgentParameterField): AgentParameterValue {
    const hasExplicit = Object.prototype.hasOwnProperty.call(values, field.id);
    const raw = hasExplicit ? values[field.id] : field.defaultValue;
    if (field.kind === "range") {
      const min = field.min ?? 0;
      const max = field.max ?? 100;
      const parsed = typeof raw === "number" ? raw : Number(raw);
      return Number.isFinite(parsed) ? Math.max(min, Math.min(max, parsed)) : min;
    }
    if (raw !== undefined) return raw;
    if (field.kind === "boolean") return false;
    if (field.kind === "number") return field.min ?? 0;
    if (field.kind === "select") return field.options?.[0]?.value ?? "";
    return "";
  }

  function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!interactive || !onSubmit) return;
    const snapshot: Record<string, AgentParameterValue> = {};
    for (const field of validFields) {
      snapshot[field.id] = resolveValue(field);
    }
    onSubmit(snapshot);
  }

  return (
    <form
      className={["av-agent-param-form", className].filter(Boolean).join(" ")}
      aria-labelledby={title ? titleId : undefined}
      aria-busy={submitting}
      onSubmit={handleSubmit}
    >
      {title && <h4 id={titleId} className="av-agent-card-heading">{title}</h4>}
      {description && <p className="av-agent-card-description">{description}</p>}
      <div className="av-agent-param-fields">
        {validFields.map((field) => {
          const inputId = `${baseId}-${field.id}`;
          const current = resolveValue(field);
          const kind = field.kind ?? "text";
          return (
            <div key={field.id} className="av-agent-param-row" data-kind={kind}>
              <label htmlFor={inputId} className="av-agent-param-label">
                <span>{field.label}</span>
                {field.description && <small>{field.description}</small>}
              </label>
              {kind === "boolean" ? (
                <input
                  id={inputId}
                  type="checkbox"
                  checked={Boolean(current)}
                  disabled={!interactive || !onChange}
                  onChange={(e) => onChange?.(field.id, e.currentTarget.checked)}
                />
              ) : kind === "select" ? (
                <select
                  id={inputId}
                  value={String(current)}
                  disabled={!interactive || !onChange}
                  onChange={(e) => onChange?.(field.id, e.currentTarget.value)}
                >
                  {(field.options ?? []).map((opt) => (
                    <option key={opt.value} value={opt.value}>{opt.label}</option>
                  ))}
                </select>
              ) : kind === "range" ? (() => {
                const min = field.min ?? 0;
                const max = field.max ?? 100;
                const step = field.step && field.step > 0 ? field.step : 1;
                const stepDecimals = (() => {
                  const s = String(step);
                  const dot = s.indexOf(".");
                  return dot >= 0 ? s.length - dot - 1 : 0;
                })();
                const val = typeof current === "number" && Number.isFinite(current) ? current : min;
                const pct = max > min ? Math.max(0, Math.min(100, ((val - min) / (max - min)) * 100)) : 0;
                const commitFromPointer = (clientX: number, rect: DOMRect) => {
                  if (!interactive || !onChange || rect.width <= 0) return;
                  const ratio = Math.max(0, Math.min(1, (clientX - rect.left) / rect.width));
                  const stepsFromMin = Math.round((ratio * (max - min)) / step);
                  const stepped = min + stepsFromMin * step;
                  const clamped = Math.max(min, Math.min(max, stepped));
                  const next = stepDecimals > 0 ? Number(clamped.toFixed(stepDecimals)) : clamped;
                  if (next !== val) onChange(field.id, next);
                };
                return (
                  <div className="av-agent-param-range">
                    <input
                      id={inputId}
                      type="range"
                      value={val}
                      min={min}
                      max={max}
                      step={step}
                      disabled={!interactive || !onChange}
                      style={{ ["--av-range-pct" as string]: `${pct}%` }}
                      onInput={(e) => {
                        const parsed = Number(e.currentTarget.value);
                        if (Number.isFinite(parsed)) onChange?.(field.id, parsed);
                      }}
                      onChange={(e) => {
                        const parsed = Number(e.currentTarget.value);
                        if (Number.isFinite(parsed)) onChange?.(field.id, parsed);
                      }}
                      onPointerDown={(e) => {
                        if (e.button !== 0) return;
                        commitFromPointer(e.clientX, e.currentTarget.getBoundingClientRect());
                      }}
                      onPointerMove={(e) => {
                        if ((e.buttons & 1) !== 1) return;
                        commitFromPointer(e.clientX, e.currentTarget.getBoundingClientRect());
                      }}
                    />
                    <output htmlFor={inputId} className="av-agent-param-range-value">
                      {String(val)}
                    </output>
                  </div>
                );
              })() : kind === "number" ? (
                <input
                  id={inputId}
                  type="number"
                  value={typeof current === "number" && Number.isFinite(current) ? current : 0}
                  min={field.min}
                  max={field.max}
                  step={field.step}
                  disabled={!interactive || !onChange}
                  onChange={(e) => {
                    const parsed = Number(e.currentTarget.value);
                    if (Number.isFinite(parsed)) onChange?.(field.id, parsed);
                  }}
                />
              ) : (
                <input
                  id={inputId}
                  type="text"
                  value={String(current)}
                  placeholder={field.placeholder}
                  disabled={!interactive || !onChange}
                  onChange={(e) => onChange?.(field.id, e.currentTarget.value)}
                />
              )}
            </div>
          );
        })}
      </div>
      {onSubmit && (
        <div className="av-agent-param-actions">
          <button type="submit" data-primary="true" disabled={!interactive}>
            {submitting ? labels.submitting : labels.submit}
          </button>
        </div>
      )}
    </form>
  );
}

export interface AgentChangedFile {
  id: string;
  path: string;
  additions?: number;
  deletions?: number;
  status?: "added" | "modified" | "deleted" | "renamed";
  patch?: string;
}

export interface AgentChangedFilesLabels {
  heading: string;
  openFile: string;
  showFiles: string;
  hideFiles: string;
}

const englishChangedLabels: AgentChangedFilesLabels = {
  heading: "Changed files",
  openFile: "Open file",
  showFiles: "Show changed files",
  hideFiles: "Hide changed files",
};

export interface AgentChangedFilesCardProps {
  files: readonly AgentChangedFile[];
  title?: string;
  defaultExpanded?: boolean;
  onOpenFile?: (file: AgentChangedFile) => void;
  labels?: Partial<AgentChangedFilesLabels>;
  className?: string;
}

/** Expandable summary of changed files with tabular +/- totals and optional diff previews. */
export function AgentChangedFilesCard({
  files,
  title,
  defaultExpanded = false,
  onOpenFile,
  labels: overrides,
  className,
}: AgentChangedFilesCardProps) {
  const [expanded, setExpanded] = useState(defaultExpanded);
  const listId = useId();
  const valid = files.filter((f) => f && typeof f.id === "string" && f.id.trim() && f.path.trim());
  if (!valid.length) return null;
  const labels = { ...englishChangedLabels, ...overrides };

  const totalAdditions = valid.reduce((sum, f) => sum + (typeof f.additions === "number" && f.additions > 0 ? f.additions : 0), 0);
  const totalDeletions = valid.reduce((sum, f) => sum + (typeof f.deletions === "number" && f.deletions > 0 ? f.deletions : 0), 0);

  return (
    <section className={["av-agent-changed-card", className].filter(Boolean).join(" ")}>
      <button
        type="button"
        className="av-agent-changed-summary"
        aria-expanded={expanded}
        aria-controls={listId}
        title={expanded ? labels.hideFiles : labels.showFiles}
        onClick={() => setExpanded((v) => !v)}
      >
        <span className="av-agent-changed-title">{title ?? labels.heading}</span>
        <span className="av-agent-trace-count">{valid.length}</span>
        {(totalAdditions > 0 || totalDeletions > 0) && (
          <span className="av-agent-changed-stats">
            <span className="av-agent-stat-add">+{totalAdditions}</span>
            <span className="av-agent-stat-del">-{totalDeletions}</span>
          </span>
        )}
        <span aria-hidden="true">{expanded ? "⌄" : "›"}</span>
      </button>
      {expanded && (
        <div id={listId} className="av-agent-changed-list">
          {valid.map((file) =>
            file.patch ? (
              <AgentDiffPreview
                key={file.id}
                activity={{
                  id: file.id,
                  kind: "diff",
                  path: file.path,
                  patch: file.patch,
                  status: "completed",
                }}
              />
            ) : (
              <div key={file.id} className="av-agent-changed-row">
                <span className="av-agent-changed-path">{file.path}</span>
                {(typeof file.additions === "number" || typeof file.deletions === "number") && (
                  <span className="av-agent-changed-stats">
                    {typeof file.additions === "number" && <span className="av-agent-stat-add">+{file.additions}</span>}
                    {typeof file.deletions === "number" && <span className="av-agent-stat-del">-{file.deletions}</span>}
                  </span>
                )}
                {onOpenFile && (
                  <button
                    type="button"
                    className="av-agent-changed-open"
                    onClick={() => onOpenFile(file)}
                  >
                    {labels.openFile}
                  </button>
                )}
              </div>
            ),
          )}
        </div>
      )}
    </section>
  );
}

export interface AgentResourceItem {
  id: string;
  title: string;
  subtitle?: string;
  badge?: string;
  meta?: string;
}

export interface AgentResourceCardProps {
  resource: AgentResourceItem;
  icon?: ReactNode;
  openLabel?: string;
  /** Controlled open callback; URL validation and routing policy stay in the host. */
  onOpen?: (resource: AgentResourceItem) => void;
  className?: string;
}

/** Host-safe resource / artifact link card without browser-navigable anchors. */
export function AgentResourceCard({
  resource,
  icon,
  openLabel = "Open resource",
  onOpen,
  className,
}: AgentResourceCardProps) {
  if (!resource || !resource.id?.trim() || !resource.title?.trim()) return null;
  const classes = ["av-agent-resource-card", className].filter(Boolean).join(" ");
  const content = (
    <>
      <span className="av-agent-resource-icon" aria-hidden="true">{icon ?? "◈"}</span>
      <span className="av-agent-resource-body">
        <strong>{resource.title}</strong>
        {(resource.subtitle || resource.meta) && (
          <small>{[resource.subtitle, resource.meta].filter(Boolean).join(" · ")}</small>
        )}
      </span>
      {resource.badge && <span className="av-agent-target-badge">{resource.badge}</span>}
      {onOpen && <span className="av-agent-resource-arrow" aria-hidden="true">↗</span>}
    </>
  );

  return onOpen ? (
    <button
      type="button"
      className={classes}
      title={`${openLabel}: ${resource.title}`}
      aria-label={`${openLabel}: ${resource.title}`}
      onClick={() => onOpen(resource)}
    >
      {content}
    </button>
  ) : (
    <div className={classes}>{content}</div>
  );
}
