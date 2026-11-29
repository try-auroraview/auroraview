import { examples, getExample, renderAvatarSvg, validateAvatar, type AvatarDefinition } from "open-bot-avatar";

const prefix = "open-bot-avatar:";
const fallback = getExample("chat")!;

export const avatarPresets = examples.map(({ id, name }) => ({ value: prefix + id, name }));

function definition(value: string): AvatarDefinition | undefined {
  if (!value) return fallback;
  if (value.startsWith(prefix)) return getExample(value.slice(prefix.length));
  if (!value.startsWith("{") || new TextEncoder().encode(value).length > 4096) return;
  try {
    const result = validateAvatar(JSON.parse(value));
    return result.ok ? result.value : undefined;
  } catch {
    return undefined;
  }
}

export function validAvatar(avatar: string) {
  const value = avatar.trim();
  return value.startsWith(prefix) || value.startsWith("{") ? !!definition(value) : true;
}

export function AgentAvatar({ avatar, color = "#a8c784", className }: {
  avatar?: string | null;
  color?: string;
  className?: string;
}) {
  const value = avatar?.trim() ?? "";
  const art = definition(value);
  if (/^https?:\/\//i.test(value)) {
    return <img aria-hidden="true" alt="" className={className} src={value} referrerPolicy="no-referrer" />;
  }
  if (!art && !value.startsWith("{") && value.length <= 12) {
    return <span aria-hidden="true" className={className}>{value}</span>;
  }
  const svg = renderAvatarSvg(art ?? fallback, { color, size: 128 });
  return <img aria-hidden="true" alt="" className={className} src={`data:image/svg+xml,${encodeURIComponent(svg)}`} />;
}
