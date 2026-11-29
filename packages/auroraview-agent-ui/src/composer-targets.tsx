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

type TriggerAdapter = NonNullable<ComponentProps<typeof ComposerPrimitive.TriggerPopover>["adapter"]>;

const matchTarget: TriggerMatcher = (text, _trigger, cursor) => {
  const before = text.slice(0, cursor);
  const match = /(?:^|\s)@([^@\r\n]{0,96})$/u.exec(before);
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
    const separator = text && !/\s$/u.test(text) ? " " : "";
    const draft = matchTarget(text, "@", text.length) ? text : `${text}${separator}@`;
    aui.composer.setText(draft, { origin: "user" });
    input.focus({ preventScroll: true });
    requestAnimationFrame(() => {
      if (document.activeElement !== input || input.value !== draft) return;
      input.setSelectionRange(draft.length, draft.length);
      popovers.getTriggers().get("@")?.resource.setCursorPosition(draft.length);
    });
  }

  return <button type="button" className="av-agent-mention-button" aria-label={label} title={label}
    disabled={disabled} onClick={openPicker}>@</button>;
}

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
