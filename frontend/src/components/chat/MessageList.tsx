"use client";

import { useEffect, useRef } from "react";
import type { AgentArtifact, AgentToolStep, ChatMessage, ChatSource } from "@/store/chatStore";
import { MessageBubble } from "./MessageBubble";
import { TypingIndicator } from "./TypingIndicator";

interface MessageListProps {
  messages: ChatMessage[];
  isTyping: boolean;
  // Câu trả lời đang được stream của phiên này (nếu có)
  streaming?: {
    content: string;
    sources: ChatSource[];
    toolSteps: AgentToolStep[];
    artifacts: AgentArtifact[];
    startedAt: string;
  } | null;
}

const STICK_THRESHOLD = 120; // px: cách đáy nhỏ hơn mức này thì coi như người dùng đang đọc ở cuối

export function MessageList({ messages, isTyping, streaming = null }: MessageListProps) {
  const containerRef = useRef<HTMLDivElement>(null);
  const bottomRef = useRef<HTMLDivElement>(null);
  const stickToBottom = useRef(true);

  const onScroll = () => {
    const el = containerRef.current;
    if (!el) return;
    stickToBottom.current = el.scrollHeight - el.scrollTop - el.clientHeight < STICK_THRESHOLD;
  };

  // Người dùng cuộn lên đọc thì không kéo xuống đáy khi chữ mới hiện ra
  useEffect(() => {
    if (!stickToBottom.current) return;
    bottomRef.current?.scrollIntoView({ behavior: streaming ? "auto" : "smooth" });
  }, [messages, isTyping, streaming?.content, streaming?.toolSteps.length, streaming?.artifacts.length]);

  const hasStreamActivity =
    !!streaming &&
    (streaming.content.length > 0 ||
      streaming.toolSteps.length > 0 ||
      streaming.artifacts.length > 0);
  // Chưa có chữ hay tool step nào thì hiện ba chấm nhảy
  const showTyping = (isTyping || !!streaming) && !hasStreamActivity;

  return (
    <div ref={containerRef} onScroll={onScroll} className="flex-1 overflow-y-auto px-6 py-6 space-y-5">
      {messages.map((msg) => (
        <MessageBubble key={msg.id} message={msg} />
      ))}
      {hasStreamActivity && streaming && (
        <MessageBubble
          streaming
          message={{
            id: "__streaming__",
            role: "assistant",
            content: streaming.content,
            createdAt: streaming.startedAt,
            sources: streaming.sources,
            toolSteps: streaming.toolSteps,
            artifacts: streaming.artifacts,
          }}
        />
      )}
      {showTyping && <TypingIndicator />}
      <div ref={bottomRef} />
    </div>
  );
}
