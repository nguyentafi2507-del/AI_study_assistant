"use client";

import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import {
  Brain,
  Map,
  FileQuestion,
  FileText,
  Home,
  MessageSquare,
  Plus,
  Trash2,
  LogOut,
  BarChart3,
} from "lucide-react";
import { MoonLogo } from "@/components/brand/MoonLogo";
import { useAuth } from "@/hooks/useAuth";
import { useChat } from "@/hooks/useChat";
import { useConversationDocuments } from "@/hooks/useDocuments";
import { getLastActivity } from "@/store/chatStore";
import { truncate } from "@/lib/utils";

// Các công cụ nằm trong từng cuộc trò chuyện: /chat/[chatId]/<slug>
const TOOLS = [
  { slug: "quiz", label: "Quiz", icon: FileQuestion },
  { slug: "flashcards", label: "Flashcards", icon: Brain },
  { slug: "learning-path", label: "Lộ trình học", icon: Map },
  { slug: "progress", label: "Thống kê", icon: BarChart3 },
];

const NAV_CLASS =
  "flex items-center gap-3 px-3.5 py-2.5 rounded-xl text-[15px] font-medium transition-all duration-150 mt-1 w-full text-left";

const ACTIVE_STYLE = {
  background: "linear-gradient(135deg, rgba(109,94,252,0.38), rgba(160,107,255,0.16))",
  border: "1px solid rgba(160,140,255,0.38)",
  color: "var(--text-primary)",
  boxShadow: "0 4px 18px rgba(109,94,252,0.22)",
};

const IDLE_STYLE = {
  background: "transparent",
  border: "1px solid transparent",
  color: "var(--text-secondary)",
};

const SIDEBAR_STYLE = {
  width: "var(--sidebar-width)",
  background:
    "radial-gradient(260px 220px at 50% 108%, rgba(109,94,252,0.22), transparent 70%), linear-gradient(180deg, #0d0d26 0%, #0a0a20 100%)",
  borderRight: "1px solid var(--border-default)",
};

function BrandHeader() {
  return (
    <Link
      href="/chat"
      className="flex items-center gap-3 px-5 py-5"
      style={{ borderBottom: "1px solid var(--border-subtle)" }}
    >
      <MoonLogo size={42} priority />
      <div className="leading-tight">
        <span className="block font-bold text-xl gradient-text">Moon</span>
        <span className="block text-xs mt-0.5" style={{ color: "var(--text-secondary)" }}>
          AI Study Assistant
        </span>
      </div>
    </Link>
  );
}

function UserFooter() {
  const { user, logout } = useAuth();
  return (
    <div
      className="px-4 py-4 flex items-center gap-3"
      style={{ borderTop: "1px solid var(--border-subtle)" }}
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
  );
}

// ───────────────────────── Sidebar của Trang chủ ─────────────────────────
function HomeSidebar() {
  const router = useRouter();
  const { conversations, createConversation } = useChat();

  const sorted = [...conversations].sort((a, b) => getLastActivity(b).localeCompare(getLastActivity(a)));

  // Mở công cụ ở cuộc trò chuyện gần nhất (chưa có thì tạo mới)
  const openTool = (slug: string) => {
    const target = sorted[0] ?? createConversation();
    router.push(slug ? `/chat/${target.id}/${slug}` : `/chat/${target.id}`);
  };

  const items = [
    { key: "chat", label: "Trò chuyện AI", icon: MessageSquare, slug: "" },
    { key: "docs", label: "Tài liệu", icon: FileText, slug: "" },
    ...TOOLS.map((t) => ({ key: t.slug, label: t.label, icon: t.icon, slug: t.slug })),
  ];

  return (
    <aside className="flex flex-col h-full flex-shrink-0" style={SIDEBAR_STYLE}>
      <BrandHeader />

      <nav className="px-3 pt-4 pb-3">
        <Link href="/chat" className={NAV_CLASS} style={ACTIVE_STYLE}>
          <Home size={18} style={{ color: "#c4b5fd" }} />
          <span>Trang chủ</span>
        </Link>
        {items.map((item) => {
          const Icon = item.icon;
          return (
            <button
              key={item.key}
              type="button"
              onClick={() => openTool(item.slug)}
              className={`${NAV_CLASS} hover:bg-white/5`}
              style={IDLE_STYLE}
            >
              <Icon size={18} style={{ color: "#8f86e0" }} />
              <span>{item.label}</span>
            </button>
          );
        })}
      </nav>

      {/* Cuộc trò chuyện gần đây */}
      <div className="flex flex-col flex-1 overflow-hidden px-3 pt-3" style={{ borderTop: "1px solid var(--border-subtle)" }}>
        <p
          className="text-[11px] font-semibold uppercase tracking-widest px-2 mb-2"
          style={{ color: "var(--text-muted)" }}
        >
          Gần đây
        </p>
        <div className="flex-1 overflow-y-auto space-y-1 pb-3">
          {sorted.length === 0 ? (
            <p className="px-2 text-xs" style={{ color: "var(--text-muted)" }}>
              Chưa có cuộc trò chuyện nào
            </p>
          ) : (
            sorted.slice(0, 8).map((c) => (
              <Link
                key={c.id}
                href={`/chat/${c.id}`}
                className="flex items-center gap-2.5 px-3 py-2 rounded-xl text-sm hover:bg-white/5 transition-colors"
                style={{ color: "var(--text-secondary)" }}
              >
                <MessageSquare size={14} className="flex-shrink-0" style={{ color: "#8f86e0" }} />
                <span className="truncate">{truncate(c.title, 24)}</span>
              </Link>
            ))
          )}
        </div>
      </div>

      <UserFooter />
    </aside>
  );
}

// ───────────────────────── Sidebar trong một cuộc trò chuyện ─────────────────────────
export function Sidebar({ variant = "chat" }: { variant?: "chat" | "home" }) {
  const pathname = usePathname();
  const router = useRouter();
  const { activeConversation, createSession, setActiveSession, deleteSession } = useChat();

  const chatId = activeConversation?.id ?? null;
  const { documents } = useConversationDocuments(chatId);

  const isChatRoute = /^\/chat\/[^/]+\/?$/.test(pathname);

  if (variant === "home") return <HomeSidebar />;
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
    <aside className="flex flex-col h-full flex-shrink-0" style={SIDEBAR_STYLE}>
      <BrandHeader />

      {/* ─── Cuộc trò chuyện hiện tại ─── */}
      <div className="px-3 pt-4 pb-3" style={{ borderBottom: "1px solid var(--border-subtle)" }}>
        <Link href="/chat" className={`${NAV_CLASS} hover:bg-white/5 !mt-0 mb-2`} style={IDLE_STYLE}>
          <Home size={17} style={{ color: "#8f86e0" }} />
          <span>Trang chủ</span>
        </Link>

        <div
          className="px-3.5 py-3 rounded-xl"
          style={{
            background: "linear-gradient(180deg, rgba(28,27,74,0.6), rgba(20,20,58,0.6))",
            border: "1px solid var(--border-default)",
          }}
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
      <div className="px-3 pt-4 pb-3" style={{ borderBottom: "1px solid var(--border-subtle)" }}>
        <p
          className="text-[11px] font-semibold uppercase tracking-widest px-2 mb-2"
          style={{ color: "var(--text-muted)" }}
        >
          Công cụ học tập
        </p>

        <Link
          href={`/chat/${activeConversation.id}`}
          className={NAV_CLASS}
          style={isChatRoute ? ACTIVE_STYLE : IDLE_STYLE}
        >
          <MessageSquare size={18} style={{ color: isChatRoute ? "#c4b5fd" : "#8f86e0" }} />
          <span>Trò chuyện AI</span>
        </Link>

        {TOOLS.map((item) => {
          const Icon = item.icon;
          const href = `/chat/${activeConversation.id}/${item.slug}`;
          const isActive = pathname === href;
          return (
            <Link
              key={item.slug}
              href={href}
              className={NAV_CLASS}
              style={isActive ? ACTIVE_STYLE : IDLE_STYLE}
            >
              <Icon size={18} style={{ color: isActive ? "#c4b5fd" : "#8f86e0" }} />
              <span>{item.label}</span>
            </Link>
          );
        })}
      </div>

      {/* ─── Phiên trò chuyện ─── */}
      <div className="flex flex-col flex-1 overflow-hidden px-3 pt-3">
        <div className="flex items-center justify-between px-2 mb-2">
          <p
            className="text-[11px] font-semibold uppercase tracking-widest"
            style={{ color: "var(--text-muted)" }}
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
                className="group flex items-center gap-2.5 px-3 py-2.5 rounded-xl cursor-pointer transition-all duration-150 hover:bg-white/5"
                style={{
                  background: isActive ? "rgba(109,94,252,0.2)" : "transparent",
                  border: isActive ? "1px solid rgba(160,140,255,0.38)" : "1px solid transparent",
                }}
              >
                <MessageSquare
                  size={14}
                  className="flex-shrink-0"
                  style={{ color: isActive ? "#c4b5fd" : "var(--text-secondary)" }}
                />
                <div className="flex-1 min-w-0">
                  <p
                    className="text-sm font-medium truncate"
                    style={{ color: isActive ? "var(--text-primary)" : "var(--text-secondary)" }}
                  >
                    {truncate(s.title, 26)}
                  </p>
                  <p className="text-xs mt-0.5" style={{ color: "var(--text-muted)" }}>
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

      <UserFooter />
    </aside>
  );
}
