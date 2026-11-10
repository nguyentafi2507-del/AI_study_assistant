"use client";

import { Plus, MessageSquare, Trash2 } from "lucide-react";
import type { ChatSession } from "@/store/chatStore";
import { truncate } from "@/lib/utils";

interface SessionListProps {
  sessions: ChatSession[];
  activeId: string | null;
  disabled?: boolean;
  onSelect: (id: string) => void;
  onCreate: () => void;
  onDelete: (id: string) => void;
}

export function SessionList({ sessions, activeId, disabled, onSelect, onCreate, onDelete }: SessionListProps) {
  return (
    <div
      className="flex flex-col h-full flex-shrink-0"
      style={{
        width: 230,
        background: "var(--bg-secondary)",
        borderRight: "1px solid var(--border-subtle)",
      }}
    >
      <div
        className="flex items-center justify-between px-4 py-4"
        style={{ borderBottom: "1px solid var(--border-subtle)" }}
      >
        <p
          className="text-xs font-semibold uppercase tracking-widest"
          style={{ color: "var(--text-muted)" }}
        >
          Phiên trò chuyện
        </p>
        <button
          id="new-session-btn"
          onClick={onCreate}
          disabled={disabled}
          title="Phiên mới"
          className="flex items-center justify-center w-6 h-6 rounded-lg hover:scale-105 transition disabled:opacity-40"
          style={{ background: "linear-gradient(135deg, var(--accent-from), var(--accent-to))" }}
        >
          <Plus size={13} color="white" />
        </button>
      </div>

      <div className="flex-1 overflow-y-auto p-2 space-y-0.5">
        {sessions.map((s) => {
          const isActive = s.id === activeId;
          return (
            <div
              key={s.id}
              onClick={() => !disabled && onSelect(s.id)}
              className="group flex items-center gap-2 px-3 py-2.5 rounded-xl cursor-pointer transition-all duration-150"
              style={{
                background: isActive ? "rgba(99,102,241,0.15)" : "transparent",
                border: isActive ? "1px solid rgba(99,102,241,0.25)" : "1px solid transparent",
              }}
            >
              <MessageSquare
                size={13}
                className="flex-shrink-0"
                style={{ color: isActive ? "var(--accent-from)" : "var(--text-muted)" }}
              />
              <div className="flex-1 min-w-0">
                <p
                  className="text-xs font-medium truncate"
                  style={{ color: isActive ? "var(--text-primary)" : "var(--text-secondary)" }}
                >
                  {truncate(s.title, 26)}
                </p>
                <p className="text-[10px] mt-0.5" style={{ color: "var(--text-muted)" }}>
                  {s.messages.length} tin nhắn
                </p>
              </div>
              <button
                onClick={(e) => {
                  e.stopPropagation();
                  onDelete(s.id);
                }}
                title="Xóa phiên"
                className="opacity-0 group-hover:opacity-100 transition-opacity p-1 rounded-md hover:bg-red-500/20"
              >
                <Trash2 size={11} style={{ color: "var(--error)" }} />
              </button>
            </div>
          );
        })}
      </div>
    </div>
  );
}