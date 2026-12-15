"use client";

import { useLayoutEffect, useRef } from "react";
import type { AgentBrowserTab } from "./browser-model.js";

export interface AgentBrowserSurfaceState {
  tabId: string;
  url: string;
  visible: boolean;
  /** CSS pixels relative to the Web UI viewport. The native host maps these into its child-window coordinates. */
  bounds: { x: number; y: number; width: number; height: number };
}

export interface AgentBrowserNativeSurfaceProps {
  tab: AgentBrowserTab;
  active: boolean;
  /** Hide native children while a host modal or overlay is above them. */
  suspended?: boolean;
  onSurfaceChange: (state: AgentBrowserSurfaceState) => void;
  label?: string;
}

/** Geometry/visibility slot for an existing host WebView. It never launches or owns a browser engine. */
export function AgentBrowserNativeSurface({ tab, active, suspended = false, onSurfaceChange, label }: AgentBrowserNativeSurfaceProps) {
  const element = useRef<HTMLDivElement>(null);
  const current = useRef({ tab, active, suspended, onSurfaceChange });
  const refresh = useRef<() => void>(() => {});
  current.current = { tab, active, suspended, onSurfaceChange };

  useLayoutEffect(() => {
    const node = element.current;
    if (!node) return;
    const mountedId = tab.id;
    let lastUrl = tab.url;
    let frame = 0;
    let previous = "";
    function publish() {
      const { tab, active, suspended, onSurfaceChange } = current.current;
      if (tab.id !== mountedId) return;
      lastUrl = tab.url;
      const rect = node!.getBoundingClientRect();
      const state: AgentBrowserSurfaceState = { tabId: tab.id, url: tab.url,
        visible: active && !suspended && document.visibilityState !== "hidden" && rect.width > 0 && rect.height > 0,
        bounds: { x: rect.left, y: rect.top, width: rect.width, height: rect.height } };
      const fingerprint = JSON.stringify(state);
      if (fingerprint !== previous) { previous = fingerprint; onSurfaceChange(state); }
    }
    function schedule() { cancelAnimationFrame(frame); frame = requestAnimationFrame(publish); }
    refresh.current = publish;
    const observer = new ResizeObserver(schedule);
    observer.observe(node);
    window.addEventListener("resize", schedule);
    window.addEventListener("scroll", schedule, true);
    document.addEventListener("visibilitychange", schedule);
    publish();
    return () => {
      cancelAnimationFrame(frame); observer.disconnect(); refresh.current = () => {};
      window.removeEventListener("resize", schedule);
      window.removeEventListener("scroll", schedule, true);
      document.removeEventListener("visibilitychange", schedule);
      current.current.onSurfaceChange({ tabId: mountedId, url: lastUrl, visible: false, bounds: { x: 0, y: 0, width: 0, height: 0 } });
    };
  }, [tab.id]);

  useLayoutEffect(() => { refresh.current(); }, [tab.url, active, suspended]);
  return <div ref={element} className="av-agent-browser-native" aria-label={label ?? tab.title} />;
}
