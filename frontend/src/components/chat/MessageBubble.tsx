"use client";

import ReactMarkdown from "react-markdown";
import type { ChatMessage } from "@/store/chatStore";
import { cn, formatDate } from "@/lib/utils";
import { BookOpen, User } from "lucide-react";

interface MessageBubbleProps {
  message: ChatMessage;
}

export function MessageBubble({ message }: MessageBubbleProps) {
  const isUser = message.role === "user";

  return (
    <div
      className={cn(
        "flex gap-3 animate-fade-in",
        isUser ? "flex-row-reverse" : "flex-row"
      )}
    >
      {/* Avatar */}
      <div
        className="flex items-center justify-center w-8 h-8 rounded-full flex-shrink-0 mt-1"
        style={{
          background: isUser
            ? "linear-gradient(135deg, #6366f1, #8b5cf6)"
            : "linear-gradient(135deg, #1e293b, #334155)",
          border: "1px solid var(--border-default)",
        }}
      >
        {isUser ? (
          <User size={14} color="white" />
        ) : (
          <BookOpen size={14} color="#818cf8" />
        )}
      </div>

      {/* Bubble */}
      <div className={cn("flex flex-col gap-1 max-w-[78%]", isUser ? "items-end" : "items-start")}>
        <div
          className={cn("rounded-2xl px-4 py-3 text-sm shadow-sm")}
          style={{
            background: isUser
              ? "linear-gradient(135deg, rgba(99,102,241,0.25), rgba(139,92,246,0.20))"
              : "var(--bg-tertiary)",
            border: isUser ? "1px solid rgba(99,102,241,0.3)" : "1px solid var(--border-subtle)",
            color: "var(--text-primary)",
            borderTopRightRadius: isUser ? "4px" : "16px",
            borderTopLeftRadius: isUser ? "16px" : "4px",
          }}
        >
          {isUser ? (
            <p className="whitespace-pre-wrap leading-relaxed">{message.content}</p>
          ) : (
            <div className="prose-chat">
              <ReactMarkdown>{message.content}</ReactMarkdown>
            </div>
          )}
        </div>
        <span className="text-[10px] px-1" style={{ color: "var(--text-muted)" }}>
          {formatDate(message.createdAt)}
        </span>
      </div>
    </div>
  );
}

