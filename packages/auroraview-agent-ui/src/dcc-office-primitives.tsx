import { useRef, useState } from "react";

// ============================================================================
// 1. DCC Scrubbable Numeric Input (Blender / Maya / DaVinci Resolve pattern)
// ============================================================================

export interface AgentNumberScrubberProps {
  label?: string;
  value: number;
  min?: number;
  max?: number;
  step?: number;
  precision?: number;
  unit?: string;
  accentColor?: string;
  disabled?: boolean;
  onChange: (nextValue: number) => void;
  onCommit?: (finalValue: number) => void;
}

export function AgentNumberScrubber({
  label,
  value,
  min = -Infinity,
  max = Infinity,
  step = 0.1,
  precision = 2,
  unit = "",
  accentColor,
  disabled = false,
  onChange,
  onCommit,
}: AgentNumberScrubberProps) {
  const [editing, setEditing] = useState(false);
  const [draft, setDraft] = useState("");
  const dragRef = useRef<{ startX: number; startValue: number; moved: boolean } | null>(null);

  const clampAndRound = (raw: number) => {
    const clamped = Math.min(max, Math.max(min, raw));
    const factor = 10 ** precision;
    return Math.round(clamped * factor) / factor;
  };

  const handlePointerDown = (event: React.PointerEvent<HTMLDivElement>) => {
    if (disabled || editing || event.button !== 0) return;
    event.currentTarget.setPointerCapture(event.pointerId);
    dragRef.current = { startX: event.clientX, startValue: value, moved: false };
  };

  const handlePointerMove = (event: React.PointerEvent<HTMLDivElement>) => {
    const drag = dragRef.current;
    if (!drag || disabled) return;
    const dx = event.clientX - drag.startX;
    if (!drag.moved && Math.abs(dx) < 3) return;
    drag.moved = true;
    const multiplier = event.shiftKey ? 0.1 : event.altKey ? 10 : 1;
    const next = clampAndRound(drag.startValue + Math.round(dx / 2) * step * multiplier);
    onChange(next);
  };

  const handlePointerUp = (event: React.PointerEvent<HTMLDivElement>) => {
    const drag = dragRef.current;
    if (!drag) return;
    dragRef.current = null;
    if (event.currentTarget.hasPointerCapture(event.pointerId)) {
      event.currentTarget.releasePointerCapture(event.pointerId);
    }
    if (drag.moved) {
      onCommit?.(value);
    } else if (!disabled) {
      setDraft(String(value));
      setEditing(true);
    }
  };

  const commitDraft = () => {
    setEditing(false);
    const parsed = Number(draft.trim());
    if (!Number.isNaN(parsed)) {
      const next = clampAndRound(parsed);
      onChange(next);
      onCommit?.(next);
    }
  };

  return (
    <div
      onPointerDown={handlePointerDown}
      onPointerMove={handlePointerMove}
      onPointerUp={handlePointerUp}
      title="Drag horizontally to scrub (hold Shift for fine precision), or click to type"
      style={{
        display: "inline-flex",
        alignItems: "center",
        gap: 6,
        minWidth: 74,
        height: 26,
        padding: "0 8px",
        borderRadius: 6,
        border: "1px solid var(--av-agent-border, #303037)",
        background: "var(--av-agent-card-bg, #222225)",
        color: "var(--av-agent-text, #ececef)",
        fontSize: 11.5,
        cursor: disabled ? "not-allowed" : editing ? "text" : "ew-resize",
        opacity: disabled ? 0.45 : 1,
        userSelect: "none",
      }}
    >
      {label && (
        <span
          style={{
            fontSize: 10.5,
            fontWeight: 600,
            color: accentColor ?? "var(--av-agent-muted, #8e8e93)",
            flexShrink: 0,
          }}
        >
          {label}
        </span>
      )}
      {editing ? (
        <input
          autoFocus
          value={draft}
          onChange={(event) => setDraft(event.target.value)}
          onBlur={commitDraft}
          onKeyDown={(event) => {
            if (event.key === "Enter") commitDraft();
            if (event.key === "Escape") setEditing(false);
          }}
          style={{
            width: "100%",
            minWidth: 36,
            border: "none",
            outline: "none",
            background: "transparent",
            color: "inherit",
            fontFamily: "var(--dcc-mono, ui-monospace, monospace)",
            fontSize: 11.5,
          }}
        />
      ) : (
        <span
          style={{
            marginLeft: "auto",
            fontFamily: "var(--dcc-mono, ui-monospace, monospace)",
            fontVariantNumeric: "tabular-nums",
          }}
        >
          {value.toFixed(precision)}
          {unit}
        </span>
      )}
    </div>
  );
}

// ============================================================================
// 2. DCC Vector Parameter Input (X / Y / Z / W or R / G / B)
// ============================================================================

export interface AgentVectorInputProps {
  label: string;
  axes: readonly { key: string; label: string; value: number; color?: string }[];
  step?: number;
  precision?: number;
  unit?: string;
  disabled?: boolean;
  onChange: (axisKey: string, nextValue: number) => void;
  onCommit?: (axisKey: string, finalValue: number) => void;
}

export function AgentVectorInput({
  label,
  axes,
  step = 0.1,
  precision = 2,
  unit = "",
  disabled = false,
  onChange,
  onCommit,
}: AgentVectorInputProps) {
  return (
    <div style={{ display: "flex", flexDirection: "column", gap: 4 }}>
      <span style={{ fontSize: 11, color: "var(--av-agent-muted, #8e8e93)" }}>{label}</span>
      <div style={{ display: "grid", gridTemplateColumns: `repeat(${Math.max(1, axes.length)}, minmax(0, 1fr))`, gap: 6 }}>
        {axes.map((axis) => (
          <AgentNumberScrubber
            key={axis.key}
            label={axis.label}
            value={axis.value}
            step={step}
            precision={precision}
            unit={unit}
            accentColor={axis.color}
            disabled={disabled}
            onChange={(next) => onChange(axis.key, next)}
            onCommit={(finalValue) => onCommit?.(axis.key, finalValue)}
          />
        ))}
      </div>
    </div>
  );
}

// ============================================================================
// 3. DCC Scene Outliner Tree (Blender / Maya / Houdini compact hierarchy)
// ============================================================================

export interface AgentSceneNode {
  id: string;
  name: string;
  kind: "mesh" | "camera" | "light" | "joint" | "group" | "material" | "node" | string;
  visible?: boolean;
  locked?: boolean;
  children?: readonly AgentSceneNode[];
}

export interface AgentSceneOutlinerProps {
  title?: string;
  nodes: readonly AgentSceneNode[];
  selectedId?: string;
  onSelect?: (node: AgentSceneNode) => void;
  onToggleVisibility?: (node: AgentSceneNode) => void;
  onMentionNode?: (node: AgentSceneNode) => void;
}

export function AgentSceneOutliner({
  title = "Scene Outliner",
  nodes,
  selectedId,
  onSelect,
  onToggleVisibility,
  onMentionNode,
}: AgentSceneOutlinerProps) {
  const [collapsedIds, setCollapsedIds] = useState<Record<string, boolean>>({});

  const renderNode = (node: AgentSceneNode, depth: number) => {
    const hasChildren = Boolean(node.children && node.children.length > 0);
    const collapsed = Boolean(collapsedIds[node.id]);
    const selected = node.id === selectedId;

    return (
      <div key={node.id}>
        <div
          onClick={() => onSelect?.(node)}
          style={{
            display: "flex",
            alignItems: "center",
            gap: 6,
            padding: `4px 8px 4px ${8 + depth * 14}px`,
            borderRadius: 6,
            background: selected ? "var(--av-agent-user-bg, #28282d)" : "transparent",
            color: "var(--av-agent-text, #ececef)",
            fontSize: 11.5,
            cursor: "pointer",
          }}
        >
          <button
            type="button"
            onClick={(event) => {
              event.stopPropagation();
              if (hasChildren) {
                setCollapsedIds((prev) => ({ ...prev, [node.id]: !prev[node.id] }));
              }
            }}
            style={{
              width: 14,
              border: "none",
              background: "transparent",
              color: "var(--av-agent-subtle, #5c5c62)",
              cursor: hasChildren ? "pointer" : "default",
              padding: 0,
              fontSize: 10,
            }}
            aria-label={collapsed ? "Expand node" : "Collapse node"}
          >
            {hasChildren ? (collapsed ? "▸" : "▾") : "·"}
          </button>
          <span
            style={{
              fontFamily: "var(--dcc-mono, ui-monospace, monospace)",
              fontSize: 9.5,
              textTransform: "uppercase",
              color: "var(--av-agent-muted, #8e8e93)",
              flexShrink: 0,
            }}
          >
            {node.kind}
          </span>
          <span style={{ overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap", flex: 1 }}>
            {node.name}
          </span>
          {onMentionNode && (
            <button
              type="button"
              onClick={(event) => {
                event.stopPropagation();
                onMentionNode(node);
              }}
              title="Reference node in assistant prompt (@)"
              style={{
                border: "1px solid var(--av-agent-border, #303037)",
                borderRadius: 4,
                background: "transparent",
                color: "var(--av-agent-muted, #8e8e93)",
                fontSize: 10,
                padding: "0 5px",
                cursor: "pointer",
              }}
            >
              @
            </button>
          )}
          {onToggleVisibility && (
            <button
              type="button"
              onClick={(event) => {
                event.stopPropagation();
                onToggleVisibility(node);
              }}
              title={node.visible === false ? "Show in viewport" : "Hide in viewport"}
              style={{
                border: "none",
                background: "transparent",
                color:
                  node.visible === false
                    ? "var(--av-agent-subtle, #5c5c62)"
                    : "var(--av-agent-muted, #8e8e93)",
                fontSize: 10.5,
                cursor: "pointer",
              }}
            >
              {node.visible === false ? "○" : "●"}
            </button>
          )}
        </div>
        {hasChildren && !collapsed && node.children!.map((child) => renderNode(child, depth + 1))}
      </div>
    );
  };

  return (
    <section
      style={{
        borderRadius: 8,
        border: "1px solid var(--av-agent-border, #303037)",
        background: "var(--av-agent-card-bg, #222225)",
        padding: 6,
      }}
    >
      <div
        style={{
          fontSize: 10.5,
          fontFamily: "var(--dcc-mono, ui-monospace, monospace)",
          color: "var(--av-agent-muted, #8e8e93)",
          padding: "2px 6px 6px",
        }}
      >
        {title}
      </div>
      <div>{nodes.map((node) => renderNode(node, 0))}</div>
    </section>
  );
}

// ============================================================================
// 4. Office / PowerPoint Slide Outline Card (MIT deck navigation & AI preview)
// ============================================================================

export interface AgentSlideOutlineItem {
  index: number;
  title: string;
  summary?: string;
  status?: "unchanged" | "modified" | "added" | "review";
}

export interface AgentSlideOutlineCardProps {
  deckName: string;
  slides: readonly AgentSlideOutlineItem[];
  activeSlideIndex?: number;
  onSelectSlide?: (slideIndex: number) => void;
}

export function AgentSlideOutlineCard({
  deckName,
  slides,
  activeSlideIndex,
  onSelectSlide,
}: AgentSlideOutlineCardProps) {
  return (
    <section
      style={{
        borderRadius: 8,
        border: "1px solid var(--av-agent-border, #303037)",
        background: "var(--av-agent-card-bg, #222225)",
        overflow: "hidden",
      }}
    >
      <header
        style={{
          display: "flex",
          alignItems: "center",
          justifyContent: "space-between",
          padding: "7px 10px",
          borderBottom: "1px solid var(--av-agent-border, #303037)",
          fontSize: 11.5,
          color: "var(--av-agent-text, #ececef)",
        }}
      >
        <span style={{ fontWeight: 600, overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap" }}>
          {deckName}
        </span>
        <span style={{ fontFamily: "var(--dcc-mono, ui-monospace, monospace)", fontSize: 10.5, color: "var(--av-agent-muted, #8e8e93)" }}>
          {slides.length} slides
        </span>
      </header>
      <div style={{ display: "flex", flexDirection: "column", gap: 2, padding: 6 }}>
        {slides.map((slide) => {
          const active = slide.index === activeSlideIndex;
          const badge =
            slide.status === "modified"
              ? "Modified"
              : slide.status === "added"
              ? "Added"
              : slide.status === "review"
              ? "Review"
              : null;
          return (
            <button
              key={slide.index}
              type="button"
              onClick={() => onSelectSlide?.(slide.index)}
              style={{
                display: "flex",
                alignItems: "flex-start",
                gap: 8,
                width: "100%",
                padding: "6px 8px",
                borderRadius: 6,
                border: active
                  ? "1px solid var(--av-agent-border-strong, #52525b)"
                  : "1px solid transparent",
                background: active ? "var(--av-agent-user-bg, #28282d)" : "transparent",
                color: "var(--av-agent-text, #ececef)",
                textAlign: "left",
                cursor: "pointer",
              }}
            >
              <span
                style={{
                  minWidth: 24,
                  height: 18,
                  display: "inline-flex",
                  alignItems: "center",
                  justifyContent: "center",
                  borderRadius: 4,
                  border: "1px solid var(--av-agent-border, #303037)",
                  fontFamily: "var(--dcc-mono, ui-monospace, monospace)",
                  fontSize: 10,
                  color: "var(--av-agent-muted, #8e8e93)",
                }}
              >
                {String(slide.index).padStart(2, "0")}
              </span>
              <span style={{ minWidth: 0, flex: 1 }}>
                <span style={{ display: "block", fontSize: 12, fontWeight: 500, overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap" }}>
                  {slide.title}
                </span>
                {slide.summary && (
                  <span style={{ display: "block", fontSize: 11, color: "var(--av-agent-muted, #8e8e93)", overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap", marginTop: 2 }}>
                    {slide.summary}
                  </span>
                )}
              </span>
              {badge && (
                <span
                  style={{
                    fontSize: 10,
                    padding: "1px 6px",
                    borderRadius: 999,
                    border: "1px solid var(--av-agent-border, #303037)",
                    color: "var(--av-agent-text, #ececef)",
                    flexShrink: 0,
                  }}
                >
                  {badge}
                </span>
              )}
            </button>
          );
        })}
      </div>
    </section>
  );
}

// ============================================================================
// 5. Office / PPT / DCC Inline Document Patch Review Card
// ============================================================================

export interface AgentDocumentPatchCardProps {
  targetLabel: string;
  beforeText: string;
  afterText: string;
  status?: "pending" | "accepted" | "rejected";
  onAccept?: () => void;
  onReject?: () => void;
}

export function AgentDocumentPatchCard({
  targetLabel,
  beforeText,
  afterText,
  status = "pending",
  onAccept,
  onReject,
}: AgentDocumentPatchCardProps) {
  return (
    <section
      style={{
        borderRadius: 8,
        border: "1px solid var(--av-agent-border, #303037)",
        background: "var(--av-agent-card-bg, #222225)",
        padding: 10,
        display: "flex",
        flexDirection: "column",
        gap: 8,
        fontSize: 11.5,
      }}
    >
      <div style={{ display: "flex", alignItems: "center", justifyContent: "space-between", gap: 8 }}>
        <span style={{ fontWeight: 600, color: "var(--av-agent-text, #ececef)" }}>{targetLabel}</span>
        <span style={{ fontFamily: "var(--dcc-mono, ui-monospace, monospace)", fontSize: 10, color: "var(--av-agent-muted, #8e8e93)" }}>
          {status === "accepted" ? "Applied" : status === "rejected" ? "Dismissed" : "Pending"}
        </span>
      </div>

      <div
        style={{
          display: "grid",
          gap: 4,
          fontFamily: "var(--dcc-mono, ui-monospace, monospace)",
          fontSize: 11,
        }}
      >
        <div
          style={{
            padding: "5px 8px",
            borderRadius: 6,
            background: "rgba(239, 68, 68, 0.08)",
            color: "#fca5a5",
            whiteSpace: "pre-wrap",
          }}
        >
          - {beforeText}
        </div>
        <div
          style={{
            padding: "5px 8px",
            borderRadius: 6,
            background: "rgba(34, 197, 94, 0.08)",
            color: "#86efac",
            whiteSpace: "pre-wrap",
          }}
        >
          + {afterText}
        </div>
      </div>

      {status === "pending" && (onAccept || onReject) && (
        <div style={{ display: "flex", justifyContent: "flex-end", gap: 6 }}>
          {onReject && (
            <button
              type="button"
              onClick={onReject}
              style={{
                padding: "4px 10px",
                borderRadius: 6,
                border: "1px solid var(--av-agent-border, #303037)",
                background: "transparent",
                color: "var(--av-agent-muted, #8e8e93)",
                fontSize: 11,
                cursor: "pointer",
              }}
            >
              Dismiss
            </button>
          )}
          {onAccept && (
            <button
              type="button"
              onClick={onAccept}
              style={{
                padding: "4px 10px",
                borderRadius: 6,
                border: "none",
                background: "var(--av-agent-accent, #ececef)",
                color: "var(--av-agent-accent-text, #18181b)",
                fontSize: 11,
                fontWeight: 600,
                cursor: "pointer",
              }}
            >
              Apply Changes
            </button>
          )}
        </div>
      )}
    </section>
  );
}
