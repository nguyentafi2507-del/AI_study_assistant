"use client";

import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import {
  BookOpen,
  MessageSquare,
  Brain,
  Map,
  FileQuestion,
  Plus,
  Trash2,
  LogOut,
  ChevronRight,
  ArrowLeft,
  FileText,
} from "lucide-react";
import { useAuth } from "@/hooks/useAuth";
import { useChat } from "@/hooks/useChat";
import { useConversationDocuments } from "@/hooks/useDocuments";
import { truncate } from "@/lib/utils";

// Các công cụ nằm trong từng cuộc trò chuyện: /chat/[chatId]/<slug>
const NAV_ITEMS = [
  { slug: "quiz", label: "Quiz", icon: FileQuestion, color: "#fbbf24" },
  { slug: "flashcards", label: "Flashcard", icon: Brain, color: "#4ade80" },
  { slug: "learning-path", label: "Roadmap", icon: Map, color: "#60a5fa" },
];

const NAV_CLASS =
  "flex items-center gap-3 px-3 py-2.5 rounded-xl text-[15px] font-medium transition-all duration-150 mt-0.5";

const ACTIVE_BG = "rgba(99,102,241,0.2)";

export function Sidebar() {
  const pathname = usePathname();
  const router = useRouter();
  const { user, logout } = useAuth();
  const { activeConversation, createSession, setActiveSession, deleteSession } = useChat();

  const chatId = activeConversation?.id ?? null;
  const { documents } = useConversationDocuments(chatId);

  const isChatRoute = /^\/chat\/[^/]+\/?$/.test(pathname);

  if (!activeConversation) return null;

  const sessions = activeConversation.sessions;

  const handleSelectSession = (sessionId: string) => {
    setActiveSession(activeConversation.id, sessionId);
    router.push(`/chat/${activeConversation.id}`);
  };

  const handleNewSession = () => {
    createSession(activeConversation.id);
    router.push(`/chat/${activeConversation.id}`);
  };

  const handleDeleteSession = (sessionId: string) => {
    const s = sessions.find((x) => x.id === sessionId);
    if ((s?.messages.length ?? 0) > 0 && !window.confirm("Xóa phiên này và toàn bộ tin nhắn trong phiên?")) {
      return;
    }
    deleteSession(activeConversation.id, sessionId);
  };

  return (
    <aside
      className="flex flex-col h-full flex-shrink-0"
      style={{
        width: "var(--sidebar-width)",
        background: "var(--bg-secondary)",
        borderRight: "1px solid var(--border-default)",
      }}
    >
      {/* ─── Logo ─── */}
      <div
        className="flex items-center gap-3 px-5 py-5"
        style={{ borderBottom: "1px solid var(--border-default)" }}
      >
        <div
          className="flex items-center justify-center w-9 h-9 rounded-xl flex-shrink-0"
          style={{ background: "linear-gradient(135deg, var(--accent-from), var(--accent-to))" }}
        >
          <BookOpen size={18} color="white" />
        </div>
        <div>
          <span className="font-bold text-base" style={{ color: "var(--text-primary)" }}>
            AI Study
          </span>
          <p className="text-xs" style={{ color: "var(--text-secondary)" }}>
            Assistant
          </p>
        </div>
      </div>

      {/* ─── Cuộc trò chuyện hiện tại ─── */}
      <div className="px-3 pt-4 pb-3" style={{ borderBottom: "1px solid var(--border-default)" }}>
        <Link
          href="/chat"
          className="flex items-center gap-2 px-2 py-1.5 mb-3 rounded-lg text-sm font-medium hover:brightness-125 transition"
          style={{ color: "var(--text-secondary)" }}
        >
          <ArrowLeft size={15} />
          Tất cả cuộc trò chuyện
        </Link>

        <div
          className="px-3 py-3 rounded-xl"
          style={{ background: "var(--bg-tertiary)", border: "1px solid var(--border-default)" }}
        >
          <p className="text-[15px] font-semibold truncate" style={{ color: "var(--text-primary)" }}>
            {activeConversation.title}
          </p>
          <p className="flex items-center gap-1.5 text-xs mt-1" style={{ color: "var(--text-secondary)" }}>
            <FileText size={12} />
            {documents.length} tài liệu chung
          </p>
        </div>
      </div>

      {/* ─── Công cụ ─── */}
      <div className="px-3 pt-4 pb-3" style={{ borderBottom: "1px solid var(--border-default)" }}>
        <p
          className="text-xs font-semibold uppercase tracking-widest px-2 mb-2"
          style={{ color: "var(--text-secondary)" }}
        >
          Công cụ học tập
        </p>

        <Link
          href={`/chat/${activeConversation.id}`}
          className={NAV_CLASS}
          style={{
            background: isChatRoute ? ACTIVE_BG : "transparent",
            color: isChatRoute ? "var(--text-primary)" : "var(--text-secondary)",
          }}
        >
          <MessageSquare size={17} style={{ color: "var(--accent-from)" }} />
          <span>Chat với AI</span>
          {isChatRoute && <ChevronRight size={14} className="ml-auto" />}
        </Link>

        {NAV_ITEMS.map((item) => {
          const Icon = item.icon;
          const href = `/chat/${activeConversation.id}/${item.slug}`;
          const isActive = pathname === href;
          return (
            <Link
              key={item.slug}
              href={href}
              className={NAV_CLASS}
              style={{
                background: isActive ? ACTIVE_BG : "transparent",
                color: isActive ? "var(--text-primary)" : "var(--text-secondary)",
              }}
            >
              <Icon size={17} style={{ color: item.color }} />
              <span>{item.label}</span>
              {isActive && <ChevronRight size={14} className="ml-auto" />}
            </Link>
          );
        })}
      </div>

      {/* ─── Phiên trò chuyện ─── */}
      <div className="flex flex-col flex-1 overflow-hidden px-3 pt-3">
        <div className="flex items-center justify-between px-2 mb-2">
          <p
            className="text-xs font-semibold uppercase tracking-widest"
            style={{ color: "var(--text-secondary)" }}
          >
            Đoạn chat
          </p>
          <button
            id="new-session-btn"
            onClick={handleNewSession}
            title="Tạo đoạn chat mới"
            className="flex items-center justify-center w-7 h-7 rounded-lg transition-all duration-150 hover:scale-105"
            style={{ background: "linear-gradient(135deg, var(--accent-from), var(--accent-to))" }}
          >
            <Plus size={15} color="white" />
          </button>
        </div>

        <div className="flex-1 overflow-y-auto space-y-1 pr-0.5 pb-2">
          {sessions.map((s) => {
            const isActive = s.id === activeConversation.activeSessionId;
            return (
              <div
                key={s.id}
                onClick={() => handleSelectSession(s.id)}
                className="group flex items-center gap-2.5 px-3 py-2.5 rounded-xl cursor-pointer transition-all duration-150"
                style={{
                  background: isActive ? ACTIVE_BG : "transparent",
                  border: isActive ? "1px solid rgba(99,102,241,0.4)" : "1px solid transparent",
                }}
              >
                <MessageSquare
                  size={14}
                  className="flex-shrink-0"
                  style={{ color: isActive ? "var(--accent-from)" : "var(--text-secondary)" }}
                />
                <div className="flex-1 min-w-0">
                  <p
                    className="text-sm font-medium truncate"
                    style={{ color: isActive ? "var(--text-primary)" : "var(--text-secondary)" }}
                  >
                    {truncate(s.title, 26)}
                  </p>
                  <p className="text-xs mt-0.5" style={{ color: "var(--text-secondary)", opacity: 0.8 }}>
                    {s.messages.length} tin nhắn
                  </p>
                </div>
                <button
                  onClick={(e) => {
                    e.stopPropagation();
                    handleDeleteSession(s.id);
                  }}
                  className="opacity-0 group-hover:opacity-100 transition-opacity p-1 rounded-md hover:bg-red-500/20"
                  title="Xóa đoạn chat"
                >
                  <Trash2 size={13} style={{ color: "var(--error)" }} />
                </button>
              </div>
            );
          })}
        </div>
      </div>

      {/* ─── User Footer ─── */}
      <div
        className="px-4 py-4 flex items-center gap-3"
        style={{ borderTop: "1px solid var(--border-default)" }}
      >
        <div
          className="w-9 h-9 rounded-full flex items-center justify-center text-white text-sm font-bold flex-shrink-0"
          style={{ background: "linear-gradient(135deg, var(--accent-from), var(--accent-to))" }}
        >
          {user?.full_name?.[0]?.toUpperCase() ?? "U"}
        </div>
        <div className="flex-1 min-w-0">
          <p className="text-sm font-semibold truncate" style={{ color: "var(--text-primary)" }}>
            {user?.full_name ?? "Người dùng"}
          </p>
          <p className="text-xs truncate" style={{ color: "var(--text-secondary)" }}>
            {user?.email ?? ""}
          </p>
        </div>
        <button
          id="logout-btn"
          onClick={logout}
          title="Đăng xuất"
          className="p-1.5 rounded-lg transition-colors hover:bg-red-500/10"
        >
          <LogOut size={16} style={{ color: "var(--text-secondary)" }} />
        </button>
      </div>
    </aside>
  );
}