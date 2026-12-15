export interface AgentBrowserTab {
  id: string;
  title: string;
  url: string;
  status: "idle" | "loading" | "ready" | "error";
  canGoBack?: boolean;
  canGoForward?: boolean;
  error?: string;
}

export interface AgentBrowserNavigation {
  tabId: string;
  url: string;
}

/** Resolve an address, never a search or executable URL. Hosts may supply a search resolver. */
export function resolveAgentBrowserAddress(input: string): string | undefined {
  const value = input.trim();
  if (!value || /[\u0000-\u001f\u007f]/u.test(value)) return;
  if (value === "about:blank") return value;
  const loopback = /^(?:localhost|127\.0\.0\.1|\[::1\])(?::\d+)?(?:[/?#]|$)/iu.test(value);
  const hostname = /^(?:[a-z0-9-]+\.)+[a-z0-9-]+(?::\d+)?(?:[/?#]|$)/iu.test(value);
  const withScheme = /^https?:\/\//iu.test(value);
  if (!loopback && !hostname && !withScheme) return;
  try {
    const url = new URL(withScheme ? value : `${loopback ? "http" : "https"}://${value}`);
    if (!['http:', 'https:'].includes(url.protocol) || url.username || url.password) return;
    return url.href;
  } catch {
    return;
  }
}
