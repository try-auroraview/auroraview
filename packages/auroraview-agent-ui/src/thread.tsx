"use client";

import { createContext, lazy, Suspense, useContext, useMemo, useRef, type ComponentProps, type ReactNode } from "react";
import {
  ActionBarPrimitive, AssistantRuntimeProvider, ComposerPrimitive,
  MessagePrimitive, ThreadPrimitive, useAuiState, useExternalStoreRuntime,
  unstable_useComposerInputHistory, unstable_useTriggerPopoverAriaProps,
  type AppendMessage, type ThreadMessageLike,
} from "@assistant-ui/react";
import { ComposerTarget, ComposerTargetMenu, ComposerTargetButton, type AgentComposerTargets } from "./composer-targets.js";

const Markdown = lazy(() => import("@lobehub/streamdown").then(({ Streamdown }) => ({ default: Streamdown })));

export interface AgentMessage {
  id: string;
  role: string;
  content: string;
  source?: string;
  createdAt?: Date;
}

export interface AgentPendingTurn {
  key: string;
  input: string;
  text: string;
  source?: string;
  createdAt?: Date;
}

interface ThreadLabels {
  history: string;
  input: string;
  placeholder: string;
  send: string;
  stop: string;
  waiting: string;
  copy: string;
  latest: string;
}

const english: ThreadLabels = {
  history: "Conversation history",
  input: "Message",
  placeholder: "Describe a task or continue the conversation…",
  send: "Send",
  stop: "Stop",
  waiting: "Waiting for a reply",
  copy: "Copy reply",
  latest: "Jump to latest",
};

const Presentation = createContext<{
  author?: ReactNode;
  formatTime?: (date: Date) => string;
  renderAssistantExtension?: (messageId: string) => ReactNode;
}>({});

export interface AgentThreadProps {
  messages: readonly AgentMessage[];
  pending?: AgentPendingTurn;
  enabled: boolean;
  onSend: (content: string) => Promise<void>;
  onCancel?: () => Promise<void>;
  controls?: ReactNode;
  targets?: AgentComposerTargets;
  emptyState?: ReactNode;
  assistantIdentity?: ReactNode;
  renderAssistantExtension?: (messageId: string) => ReactNode;
  formatTime?: (date: Date) => string;
  status?: ReactNode;
  inputId?: string;
  sendId?: string;
  labels?: Partial<ThreadLabels>;
}

function MessageTime() {
  const created = useAuiState((state) => state.message.createdAt);
  const { formatTime } = useContext(Presentation);
  if (!formatTime || !created || Number.isNaN(created.getTime())) return null;
  return <time dateTime={created.toISOString()}>{formatTime(created)}</time>;
}

function UserMessage() {
  const source = useAuiState((state) => state.message.metadata.custom.source);
  return <MessagePrimitive.Root className="av-agent-user">
    <div className="av-agent-source">{typeof source === "string" && <span>{source}</span>}<MessageTime /></div>
    <div className="av-agent-user-text"><MessagePrimitive.Parts /></div>
  </MessagePrimitive.Root>;
}

function ReplyText({ text }: { text: string }) {
  if (!text) return null;
  return <div className="av-agent-reply">
    <Suspense fallback={<div className="av-agent-user-text">{text}</div>}>
      <Markdown content={text} />
    </Suspense>
  </div>;
}

function AssistantMessage({ waiting, copy }: Pick<ThreadLabels, "waiting" | "copy">) {
  const { author, renderAssistantExtension } = useContext(Presentation);
  const messageId = useAuiState((state) => state.message.id);
  const running = useAuiState((state) => state.message.status?.type === "running");
  const hasText = useAuiState((state) => state.message.content.some((part) => part.type === "text" && part.text.length > 0));
  return <MessagePrimitive.Root className="av-agent-assistant">
    {author && <div className="av-agent-source">{author}<MessageTime /></div>}
    {running && !hasText && <p role="status" className="av-agent-source">{waiting}</p>}
    <MessagePrimitive.Parts components={{ Text: ReplyText }} />
    <ActionBarPrimitive.Root hideWhenRunning>
      <ActionBarPrimitive.Copy asChild>
        <button type="button" className="av-agent-secondary">{copy}</button>
      </ActionBarPrimitive.Copy>
    </ActionBarPrimitive.Root>
    {!running && renderAssistantExtension?.(messageId)}
  </MessagePrimitive.Root>;
}

const identity = (message: ThreadMessageLike) => message;

function ThreadInput(props: ComponentProps<typeof ComposerPrimitive.Input>) {
  const history = unstable_useComposerInputHistory();
  return <ComposerPrimitive.Input {...props} {...history} minRows={2} maxRows={7} />;
}

function ThreadSend({ id, label, enabled }: { id?: string; label: string; enabled: boolean }) {
  const choosingTarget = !!unstable_useTriggerPopoverAriaProps()["aria-controls"];
  return <ComposerPrimitive.Send id={id} className="av-agent-send" aria-label={label} title={label}
    disabled={!enabled || choosingTarget}>
    <span aria-hidden="true">↑</span>
  </ComposerPrimitive.Send>;
}

export function AgentThread({
  messages, pending, enabled, onSend, onCancel, controls, targets, emptyState,
  assistantIdentity, formatTime, renderAssistantExtension, status, inputId, sendId, labels,
}: AgentThreadProps) {
  const text = { ...english, ...labels };
  const inputRef = useRef<HTMLTextAreaElement>(null);
  const components = useMemo(() => ({
    UserMessage,
    AssistantMessage: () => <AssistantMessage waiting={text.waiting} copy={text.copy} />,
  }), [text.waiting, text.copy]);
  const content = useMemo<ThreadMessageLike[]>(() => {
    const items = messages.flatMap((message): ThreadMessageLike[] => {
      if (message.role !== "user" && message.role !== "assistant") return [];
      return [{ id: message.id, role: message.role, content: message.content,
        createdAt: message.createdAt,
        metadata: { custom: { source: message.source } } }];
    });
    if (pending) {
      items.push(
        { id: pending.key + "-user", role: "user", content: pending.input,
          createdAt: pending.createdAt,
          metadata: { custom: { source: pending.source } } },
        { id: pending.key + "-assistant", role: "assistant", content: pending.text,
          createdAt: pending.createdAt, status: { type: "running" } },
      );
    }
    return items;
  }, [messages, pending]);

  const runtime = useExternalStoreRuntime({
    messages: content,
    convertMessage: identity,
    isRunning: !!pending,
    onNew: async (message: AppendMessage) => {
      const input = message.content.flatMap((part) => part.type === "text" ? [part.text] : []).join("\n").trim();
      if (input && enabled && !pending) await onSend(input);
    },
    onCancel,
  });

  return <Presentation.Provider value={{ author: assistantIdentity, formatTime, renderAssistantExtension }}>
    <AssistantRuntimeProvider runtime={runtime}>
    <ThreadPrimitive.Root className="av-agent-thread">
      <ThreadPrimitive.Viewport className="av-agent-viewport" aria-label={text.history} autoScroll>
        <div className="av-agent-messages">
          {!content.length && emptyState && <div className="av-agent-empty">{emptyState}</div>}
          <ThreadPrimitive.Messages components={components} />
          {status}
        </div>
      </ThreadPrimitive.Viewport>
      <div className="av-agent-composer-wrap">
        <ThreadPrimitive.ScrollToBottom asChild>
          <button className="av-agent-secondary av-agent-latest" type="button">{text.latest}</button>
        </ThreadPrimitive.ScrollToBottom>
        <ComposerPrimitive.TriggerPopoverRoot>
          <ComposerPrimitive.Root className="av-agent-composer">
            {targets && <ComposerTarget {...targets} />}
            <ThreadInput ref={inputRef} id={inputId} aria-label={text.input} placeholder={text.placeholder}
              disabled={!enabled && !pending} autoComplete="off" addAttachmentOnPaste={false} />
            {targets && <ComposerTargetMenu {...targets} />}
            <div className="av-agent-composer-footer">
              <div className="av-agent-controls">
                {targets && <ComposerTargetButton inputRef={inputRef} label={targets.label} disabled={!enabled} />}
                {controls}
              </div>
              {pending
                ? <ComposerPrimitive.Cancel className="av-agent-send" aria-label={text.stop} title={text.stop} disabled={!onCancel}>
                  <span aria-hidden="true">■</span>
                </ComposerPrimitive.Cancel>
                : <ThreadSend id={sendId} label={text.send} enabled={enabled} />}
            </div>
          </ComposerPrimitive.Root>
        </ComposerPrimitive.TriggerPopoverRoot>
      </div>
    </ThreadPrimitive.Root>
    </AssistantRuntimeProvider>
  </Presentation.Provider>;
}
