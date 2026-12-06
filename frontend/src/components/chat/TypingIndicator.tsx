"use client";

import { MoonLogo } from "@/components/brand/MoonLogo";

export function TypingIndicator() {
  return (
    <div className="flex gap-3 animate-fade-in">
      {/* Avatar */}
      <MoonLogo size={34} className="mt-0.5" />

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
