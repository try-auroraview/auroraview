"use client";

import { useEffect, useId, useRef, useState, type ReactNode, type Ref } from "react";
import { resolveAgentBrowserAddress, type AgentBrowserNavigation, type AgentBrowserTab } from "./browser-model.js";

export interface AgentBrowserLabels {
  browser: string;
  tabs: string;
  newTab: string;
  closeTab: string;
  back: string;
  forward: string;
  reload: string;
  stop: string;
  address: string;
  navigate: string;
  openExternal: string;
  quote: string;
  loading: string;
  invalidAddress: string;
  empty: string;
  frameBlocked: string;
}

const english: AgentBrowserLabels = {
  browser: "Browser", tabs: "Browser tabs", newTab: "New tab", closeTab: "Close tab",
  back: "Back", forward: "Forward", reload: "Reload", stop: "Stop loading",
  address: "Page address", navigate: "Go", openExternal: "Open externally",
  quote: "Add page to conversation", loading: "Loading page…",
  invalidAddress: "Enter an HTTP or HTTPS address.", empty: "Open a page to start browsing.",
  frameBlocked: "This address is not allowed in this embedded frame.",
};

export interface AgentBrowserProps {
  tabs: readonly AgentBrowserTab[];
  activeTabId?: string;
  onSelect: (tabId: string) => void;
  onNavigate: (navigation: AgentBrowserNavigation) => void;
  /** The host renders an actual WebView or an explicitly permitted frame. Keep inactive native surfaces hidden. */
  renderSurface: (context: { tab: AgentBrowserTab; active: boolean }) => ReactNode;
  onNew?: () => void;
  onClose?: (tabId: string) => void;
  onBack?: (tabId: string) => void;
  onForward?: (tabId: string) => void;
  onReload?: (tabId: string) => void;
  onStop?: (tabId: string) => void;
  onOpenExternal?: (tabId: string) => void;
  onQuote?: (tabId: string) => void;
  resolveAddress?: (address: string) => string | undefined;
  labels?: Partial<AgentBrowserLabels>;
  className?: string;
}

function BrowserToolbar({ tab, labels, ...props }: AgentBrowserProps & { tab: AgentBrowserTab; labels: AgentBrowserLabels }) {
  const [draft, setDraft] = useState(tab.url);
  const editing = useRef(false);
  const [error, setError] = useState(false);
  const errorId = useId();
  useEffect(() => { if (!editing.current) setDraft(tab.url); }, [tab.url]);
  const loading = tab.status === "loading";
  return <>
    <div className="av-agent-browser-toolbar">
      <button type="button" aria-label={labels.back} title={labels.back}
        disabled={!tab.canGoBack || !props.onBack} onClick={() => props.onBack?.(tab.id)}>←</button>
      <button type="button" aria-label={labels.forward} title={labels.forward}
        disabled={!tab.canGoForward || !props.onForward} onClick={() => props.onForward?.(tab.id)}>→</button>
      <button type="button" aria-label={loading ? labels.stop : labels.reload} title={loading ? labels.stop : labels.reload}
        disabled={loading ? !props.onStop : !props.onReload}
        onClick={() => loading ? props.onStop?.(tab.id) : props.onReload?.(tab.id)}>{loading ? "×" : "↻"}</button>
      <form className="av-agent-browser-address" onSubmit={(event) => {
        event.preventDefault();
        const resolved = (props.resolveAddress ?? resolveAgentBrowserAddress)(draft);
        // Custom search resolvers still cannot introduce executable or credential-bearing URLs.
        const url = resolved && resolveAgentBrowserAddress(resolved);
        setError(!url);
        if (url) { editing.current = false; setDraft(url); props.onNavigate({ tabId: tab.id, url }); }
      }}>
        <input aria-label={labels.address} aria-invalid={error} aria-describedby={error ? errorId : undefined}
          value={draft} inputMode="url" autoComplete="off" spellCheck={false}
          onFocus={() => { editing.current = true; }} onBlur={() => { editing.current = false; }}
          onChange={(event) => { setDraft(event.target.value); setError(false); }} />
        <button type="submit" aria-label={labels.navigate} title={labels.navigate}>↵</button>
      </form>
      {props.onQuote && <button type="button" aria-label={labels.quote} title={labels.quote}
        onClick={() => props.onQuote?.(tab.id)}>“”</button>}
      {props.onOpenExternal && <button type="button" aria-label={labels.openExternal} title={labels.openExternal}
        onClick={() => props.onOpenExternal?.(tab.id)}>↗</button>}
    </div>
    {error && <p className="av-agent-browser-error" role="alert" id={errorId}>{labels.invalidAddress}</p>}
  </>;
}

/** Host-controlled browser chrome. Navigation state and actual browser engines belong to the host. */
export function AgentBrowser(props: AgentBrowserProps) {
  const { tabs, activeTabId, onSelect, onNew, onClose, renderSurface, className } = props;
  const labels = { ...english, ...props.labels };
  const id = useId();
  const tabButtons = useRef(new Map<string, HTMLButtonElement>());
  const active = tabs.find((tab) => tab.id === activeTabId) ?? tabs[0];
  return <section className={`av-agent-browser ${className ?? ""}`} aria-label={labels.browser}>
    <div className="av-agent-browser-tabbar">
      <div className="av-agent-browser-tabs" role="tablist" aria-label={labels.tabs}>
        {tabs.map((tab, index) => <div className="av-agent-browser-tab" key={tab.id} data-active={tab.id === active?.id}>
          <button type="button" role="tab" id={`${id}-tab-${index}`} aria-controls={`${id}-page-${index}`}
            aria-selected={tab.id === active?.id} tabIndex={tab.id === active?.id ? 0 : -1}
            ref={(element) => { if (element) tabButtons.current.set(tab.id, element); else tabButtons.current.delete(tab.id); }}
            title={tab.title || tab.url} onClick={() => onSelect(tab.id)} onKeyDown={(event) => {
              let next: number | undefined;
              if (event.key === "ArrowRight") next = (index + 1) % tabs.length;
              if (event.key === "ArrowLeft") next = (index - 1 + tabs.length) % tabs.length;
              if (event.key === "Home") next = 0;
              if (event.key === "End") next = tabs.length - 1;
              if (next !== undefined) {
                event.preventDefault(); onSelect(tabs[next].id); tabButtons.current.get(tabs[next].id)?.focus();
              }
            }}><span aria-hidden="true" className="av-agent-browser-tab-icon">{tab.status === "loading" ? "◌" : "◇"}</span>
            <span>{tab.title || tab.url || labels.newTab}</span></button>
          {onClose && <button type="button" className="av-agent-browser-close" aria-label={`${labels.closeTab}: ${tab.title || tab.url}`}
            onClick={() => onClose(tab.id)}>×</button>}
        </div>)}
      </div>
      {onNew && <button type="button" className="av-agent-browser-new" aria-label={labels.newTab} title={labels.newTab} onClick={onNew}>+</button>}
    </div>
    {active ? <>
      <BrowserToolbar {...props} key={active.id} tab={active} labels={labels} />
      {active.status === "loading" && <div className="av-agent-browser-progress" role="status">{labels.loading}</div>}
      {active.status === "error" && <p className="av-agent-browser-error" role="alert">{active.error || labels.frameBlocked}</p>}
      <div className="av-agent-browser-pages">
        {tabs.map((tab, index) => <div key={tab.id} className="av-agent-browser-page" role="tabpanel"
          id={`${id}-page-${index}`} aria-labelledby={`${id}-tab-${index}`} hidden={tab.id !== active.id}>
          {renderSurface({ tab, active: tab.id === active.id })}
        </div>)}
      </div>
    </> : <div className="av-agent-browser-empty"><p>{labels.empty}</p>{onNew && <button type="button" onClick={onNew}>{labels.newTab}</button>}</div>}
  </section>;
}

export interface AgentBrowserFrameProps {
  url: string;
  title: string;
  /** Permitted initial navigation origins. This does not enforce policy on redirects or page-initiated navigation. */
  allowedOrigins: readonly string[];
  onLoad?: () => void;
  iframeRef?: Ref<HTMLIFrameElement>;
  blockedLabel?: string;
}

/** Explicit limited web fallback. Full external browsing uses a host WebView, not a framing proxy. */
export function AgentBrowserFrame({ url, title, allowedOrigins, onLoad, iframeRef, blockedLabel }: AgentBrowserFrameProps) {
  const address = resolveAgentBrowserAddress(url);
  let allowed = false;
  if (address && address !== "about:blank") {
    const origin = new URL(address).origin;
    allowed = allowedOrigins.some((item) => {
      try { return new URL(item).origin === origin; } catch { return false; }
    });
  }
  if (!allowed) return <p className="av-agent-browser-error" role="alert">{blockedLabel ?? english.frameBlocked}</p>;
  return <iframe ref={iframeRef} className="av-agent-browser-frame" title={title} src={address}
    sandbox="allow-scripts allow-forms" referrerPolicy="no-referrer" onLoad={onLoad} />;
}
