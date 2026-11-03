"use client";

import { BookOpen } from "lucide-react";

export function TypingIndicator() {
  return (
    <div className="flex gap-3 animate-fade-in">
      {/* Avatar */}
      <div
        className="flex items-center justify-center w-8 h-8 rounded-full flex-shrink-0 mt-1"
        style={{
          background: "linear-gradient(135deg, #1e293b, #334155)",
          border: "1px solid var(--border-default)",
        }}
      >
        <BookOpen size={14} color="#818cf8" />
      </div>

      {/* Bubble */}
      <div
        className="flex items-center gap-1.5 px-4 py-3 rounded-2xl"
        style={{
          background: "var(--bg-tertiary)",
          border: "1px solid var(--border-subtle)",
          borderTopLeftRadius: "4px",
        }}
      >
        <span
          className="w-2 h-2 rounded-full"
          style={{
            background: "var(--accent-from)",
            animation: "typingDot 1.4s ease-in-out infinite",
            animationDelay: "0ms",
          }}
        />
        <span
          className="w-2 h-2 rounded-full"
          style={{
            background: "var(--accent-mid)",
            animation: "typingDot 1.4s ease-in-out infinite",
            animationDelay: "200ms",
          }}
        />
        <span
          className="w-2 h-2 rounded-full"
          style={{
            background: "var(--accent-to)",
            animation: "typingDot 1.4s ease-in-out infinite",
            animationDelay: "400ms",
          }}
        />
      </div>
    </div>
  );
}
