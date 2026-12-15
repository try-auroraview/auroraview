import { useMemo, type ComponentProps, type RefObject } from "react";
import { ComposerPrimitive, unstable_useTriggerPopoverRootContext, useAui, type TriggerMatcher } from "@assistant-ui/react";

export interface AgentTarget {
  id: string;
  label: string;
  badge?: string;
  detail?: string;
  keywords?: readonly string[];
}

export interface AgentComposerTargets {
  items: readonly AgentTarget[];
  selectedId?: string;
  onSelect: (id?: string) => void;
  label?: string;
  clearLabel?: string;
  emptyLabel?: string;
  unavailableLabel?: string;
}

export interface AgentComposerSkills {
  items: readonly AgentTarget[];
  selectedIds?: readonly string[];
  disabled?: boolean;
  maxSelections?: number;
  onSelect: (id: string) => void;
  onRemove: (id: string) => void;
  label?: string;
  emptyLabel?: string;
  selectionLabel?: string;
  removeLabel?: string;
}

export function ComposerSkillSelections({ items, selectedIds, disabled, onRemove, selectionLabel, removeLabel }: AgentComposerSkills) {
  if (!selectedIds?.length) return null;
  const byId = new Map(items.map((item) => [item.id, item]));
  return <div className="av-agent-skill-selections" aria-label={selectionLabel ?? "Selected Skills"}>
    {selectedIds.map((id) => {
      const label = byId.get(id)?.label ?? id;
      return <div className="av-agent-mention-chip" key={id}>
        <span aria-hidden="true">$</span><span title={label}>{label}</span>
        <button type="button" disabled={disabled} aria-label={`${removeLabel ?? "Remove"} ${label}`} onClick={() => onRemove(id)}>
          <span aria-hidden="true">×</span>
        </button>
      </div>;
    })}
  </div>;
}

type TriggerAdapter = NonNullable<ComponentProps<typeof ComposerPrimitive.TriggerPopover>["adapter"]>;

const matchTarget: TriggerMatcher = (text, _trigger, cursor) => {
  const before = text.slice(0, cursor);
  const match = /(?:^|\s)@([^@$\r\n]{0,96})$/u.exec(before);
  if (!match) return null;
  const query = match[1];
  return { query, offset: cursor - query.length - 1, endOffset: cursor };
};

export function ComposerTargetButton({ inputRef, label = "Choose a target", disabled }: {
  inputRef: RefObject<HTMLTextAreaElement | null>;
  label?: string;
  disabled: boolean;
}) {
  const aui = useAui();
  const popovers = unstable_useTriggerPopoverRootContext();

  function openPicker() {
    const input = inputRef.current;
    if (!input || input.disabled) return;
    const text = input.value;
    const start = input.selectionStart;
    const end = input.selectionEnd;
    const existingTrigger = start === end && matchTarget(text, "@", start);
    const before = text.slice(0, start);
    const after = text.slice(end);
    const prefix = before && !/\s$/u.test(before) ? " " : "";
    const suffix = after && !/^\s/u.test(after) ? " " : "";
    const draft = existingTrigger ? text : `${before}${prefix}@${suffix}${after}`;
    const cursor = existingTrigger ? start : before.length + prefix.length + 1;
    aui.composer.setText(draft, { origin: "user" });
    input.focus({ preventScroll: true });
    requestAnimationFrame(() => {
      if (document.activeElement !== input || input.value !== draft) return;
      input.setSelectionRange(cursor, cursor);
      popovers.getTriggers().get("@")?.resource.setCursorPosition(cursor);
    });
  }

  return <button type="button" className="av-agent-mention-button" aria-label={label} title={label}
    disabled={disabled} onClick={openPicker}>@</button>;
}

export const matchSkill: TriggerMatcher = (text, _trigger, cursor) => {
  const before = text.slice(0, cursor);
  const match = /(?:^|\s)\$([^\s@$]{0,96})$/u.exec(before);
  if (!match) return null;
  const query = match[1];
  return { query, offset: cursor - query.length - 1, endOffset: cursor };
};

export function ComposerTarget({ items, selectedId, onSelect, clearLabel, unavailableLabel }: AgentComposerTargets) {
  if (!selectedId) return null;
  const target = items.find(({ id }) => id === selectedId);
  return <div className="av-agent-mention-chip">
    <span aria-hidden="true">@</span>
    <span title={target?.label}>{target?.label ?? unavailableLabel ?? "Target unavailable"}</span>
    {target?.badge && <span className="av-agent-target-badge">{target.badge}</span>}
    {target?.detail && <small title={target.detail}>{target.detail}</small>}
    <button type="button" aria-label={clearLabel ?? "Clear target"} onClick={() => onSelect()}>
      <span aria-hidden="true">×</span>
    </button>
  </div>;
}

export function ComposerTargetMenu({ items, onSelect, label, emptyLabel }: AgentComposerTargets) {
  const byId = useMemo(() => new Map(items.map((item) => [item.id, item])), [items]);
  const adapter = useMemo<TriggerAdapter>(() => ({
    categories: () => [],
    categoryItems: () => [],
    search(query) {
      const words = query.trim().toLocaleLowerCase().split(/\s+/u).filter(Boolean);
      return items
        .filter(({ label, badge, detail, keywords }) => {
          const haystack = [label, badge, detail, ...(keywords ?? [])].join(" ").toLocaleLowerCase();
          return words.every((word) => haystack.includes(word));
        })
        .slice(0, 12)
        .map(({ id, label, detail }) => ({ id, type: "target", label, description: detail }));
    },
  }), [items]);

  return <ComposerPrimitive.TriggerPopover char="@" matcher={matchTarget} adapter={adapter}
    aria-label={label ?? "Choose a target"} className="av-agent-mention-menu">
    <ComposerPrimitive.TriggerPopover.Action removeOnExecute onExecute={(item) => onSelect(item.id)} />
    <ComposerPrimitive.TriggerPopoverItems>
      {(matches) => <>
        <div className="av-agent-mention-heading" aria-hidden="true">{label ?? "Choose a target"}</div>
        {matches.length ? matches.map((item) => <ComposerPrimitive.TriggerPopoverItem item={item} key={item.id}
          className="av-agent-mention-option" onMouseDown={(event) => event.preventDefault()}>
          <div className="av-agent-mention-title">
            <span title={item.label}>{item.label}</span>
            {byId.get(item.id)?.badge && <span className="av-agent-target-badge">{byId.get(item.id)?.badge}</span>}
          </div>
          {item.description && <small>{item.description}</small>}
        </ComposerPrimitive.TriggerPopoverItem>)
        : <p className="av-agent-mention-empty" role="status">{emptyLabel ?? "No matching targets"}</p>}
      </>}
    </ComposerPrimitive.TriggerPopoverItems>
  </ComposerPrimitive.TriggerPopover>;
}

export function ComposerSkillMenu({ items, selectedIds, maxSelections, onSelect, label, emptyLabel }: AgentComposerSkills) {
  const adapter = useMemo<TriggerAdapter>(() => ({
    categories: () => [],
    categoryItems: () => [],
    search(query) {
      const needle = query.toLocaleLowerCase();
      if (maxSelections !== undefined && (selectedIds?.length ?? 0) >= maxSelections) return [];
      return items.filter(({ id, label, keywords }) => !selectedIds?.includes(id) &&
        [id, label, ...(keywords ?? [])].some((value) => value.toLocaleLowerCase().includes(needle)))
        .slice(0, 12)
        .map(({ id, label, detail }) => ({ id, type: "skill", label, description: detail }));
    },
  }), [items, selectedIds, maxSelections]);

  return <ComposerPrimitive.TriggerPopover char="$" matcher={matchSkill} adapter={adapter}
    aria-label={label ?? "Choose a skill"} className="av-agent-mention-menu">
    <ComposerPrimitive.TriggerPopover.Action removeOnExecute onExecute={(item) => onSelect(item.id)} />
    <ComposerPrimitive.TriggerPopoverItems>
      {(matches) => <>
        <div className="av-agent-mention-heading" aria-hidden="true">{label ?? "Choose a skill"}</div>
        {matches.length ? matches.map((item) => <ComposerPrimitive.TriggerPopoverItem item={item} key={item.id}
          className="av-agent-mention-option" onMouseDown={(event) => event.preventDefault()}>
          <div className="av-agent-mention-title"><span title={item.label}>{item.label}</span></div>
          {item.description && <small>{item.description}</small>}
        </ComposerPrimitive.TriggerPopoverItem>)
          : <p className="av-agent-mention-empty" role="status">{emptyLabel ?? "No matching skills"}</p>}
      </>}
    </ComposerPrimitive.TriggerPopoverItems>
  </ComposerPrimitive.TriggerPopover>;
}
