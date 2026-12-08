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
    streaming?.toolSteps.length,
    streaming?.artifacts.length,
    streaming?.planSteps.length,
  ]);

  const hasStreamActivity =
    !!streaming &&
    (streaming.content.length > 0 ||
      streaming.toolSteps.length > 0 ||
      streaming.artifacts.length > 0 ||
      streaming.planSteps.length > 0 ||
      streaming.pendingActions.length > 0);
  const showTyping = (isTyping || !!streaming) && !hasStreamActivity;

  return (
    <div ref={containerRef} onScroll={onScroll} className="flex-1 overflow-y-auto px-6 py-6 space-y-5">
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
            toolSteps: streaming.toolSteps,
            artifacts: streaming.artifacts,
            planSteps: streaming.planSteps,
            pendingActions: streaming.pendingActions,
            evaluation: streaming.evaluation ?? undefined,
            groundingNote: streaming.groundingNote ?? undefined,
          }}
        />
      )}
      {showTyping && <TypingIndicator />}
      <div ref={bottomRef} />
    </div>
  );
}
