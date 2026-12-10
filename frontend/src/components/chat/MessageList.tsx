"use client";

import { useEffect, useRef } from "react";
import type {
  AgentArtifact,
  AgentEvalSummary,
  AgentPendingAction,
  AgentToolStep,
  ChatMessage,
  ChatSource,
} from "@/store/chatStore";
import { MessageBubble } from "./MessageBubble";
import { TypingIndicator } from "./TypingIndicator";

interface MessageListProps {
  messages: ChatMessage[];
  isTyping: boolean;
  conversationId?: string;
  onApprovePrompt?: (prompt: string) => void;
  streaming?: {
    content: string;
    sources: ChatSource[];
    toolSteps: AgentToolStep[];
    artifacts: AgentArtifact[];
    planSteps: string[];
    pendingActions: AgentPendingAction[];
    evaluation: AgentEvalSummary | null;
    groundingNote?: string | null;
    thinking: string;
    thinkingDurationMs: number | null;
    startedAt: string;
  } | null;
}

const STICK_THRESHOLD = 120;

export function MessageList({
  messages,
  isTyping,
  conversationId,
  onApprovePrompt,
  streaming = null,
}: MessageListProps) {
  const containerRef = useRef<HTMLDivElement>(null);
  const bottomRef = useRef<HTMLDivElement>(null);
  const stickToBottom = useRef(true);

  const onScroll = () => {
    const el = containerRef.current;
    if (!el) return;
    stickToBottom.current = el.scrollHeight - el.scrollTop - el.clientHeight < STICK_THRESHOLD;
  };

  useEffect(() => {
    if (!stickToBottom.current) return;
    bottomRef.current?.scrollIntoView({ behavior: streaming ? "auto" : "smooth" });
  }, [
    messages,
    isTyping,
    streaming?.content,
    streaming?.thinking,
    streaming?.artifacts.length,
  ]);

  const hasStreamActivity =
    !!streaming &&
    (streaming.content.length > 0 ||
      streaming.thinking.length > 0 ||
      streaming.artifacts.length > 0 ||
      streaming.pendingActions.length > 0);
  const showTyping = (isTyping || !!streaming) && !hasStreamActivity;

  return (
    <div ref={containerRef} onScroll={onScroll} className="flex-1 overflow-y-auto px-3 sm:px-6 py-4 sm:py-6 space-y-4 sm:space-y-5 min-h-0">
      {messages.map((msg) => (
        <MessageBubble
          key={msg.id}
          message={msg}
          conversationId={conversationId}
          onApprovePrompt={onApprovePrompt}
        />
      ))}
      {hasStreamActivity && streaming && (
        <MessageBubble
          streaming
          conversationId={conversationId}
          message={{
            id: "__streaming__",
            role: "assistant",
            content: streaming.content,
            createdAt: streaming.startedAt,
            sources: streaming.sources,
            artifacts: streaming.artifacts,
            pendingActions: streaming.pendingActions,
            groundingNote: streaming.groundingNote ?? undefined,
            thinking: streaming.thinking || undefined,
            thinkingDurationMs: streaming.thinkingDurationMs ?? undefined,
          }}
        />
      )}
      {showTyping && <TypingIndicator />}
      <div ref={bottomRef} />
    </div>
  );
}
