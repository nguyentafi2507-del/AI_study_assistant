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
  Hash,
} from "lucide-react";
import { useAuth } from "@/hooks/useAuth";
import { useChat } from "@/hooks/useChat";
import { useDocuments } from "@/hooks/useDocuments";
import { cn, truncate } from "@/lib/utils";

// Các công cụ này nằm trong từng đoạn chat: /chat/[chatId]/<slug>
const NAV_ITEMS = [
  { slug: "quiz", label: "Quiz", icon: FileQuestion, color: "#f59e0b" },
  { slug: "flashcards", label: "Flashcard", icon: Brain, color: "#22c55e" },
  { slug: "learning-path", label: "Roadmap", icon: Map, color: "#3b82f6" },
];

const NAV_CLASS =
  "flex items-center gap-3 px-3 py-2.5 rounded-xl text-sm font-medium transition-all duration-150 mt-0.5";

export function Sidebar() {
  const pathname = usePathname();
  const router = useRouter();
  const { user, logout } = useAuth();
  const {
    conversations,
    activeConversationId,
    setActiveConversation,
    createConversation,
    deleteConversation,
  } = useChat();

  // Số tài liệu của từng đoạn chat (lấy từ server)
  const { data: allDocs = [] } = useDocuments();
  const countDocs = (id: string) => allDocs.filter((d) => d.conversation_id === id).length;

  const chatId = activeConversationId;
  // Chỉ sáng "Chat với AI" khi đang ở /chat hoặc /chat/<id>, không sáng khi ở /chat/<id>/quiz...
  const isChatRoute = /^\/chat(\/[^/]+)?\/?$/.test(pathname);

  const handleNewChat = () => {
    const conv = createConversation();
    router.push(`/chat/${conv.id}`);
  };

  const handleSelectConversation = (id: string) => {
    setActiveConversation(id);
    // Đang ở trang công cụ nào thì giữ nguyên công cụ đó khi đổi đoạn chat
    const tool = NAV_ITEMS.find((item) => pathname.endsWith(`/${item.slug}`));
    router.push(tool ? `/chat/${id}/${tool.slug}` : `/chat/${id}`);
  };

  const handleDeleteConversation = async (id: string) => {
    const n = countDocs(id);
    const msg = n > 0 ? `Xóa đoạn chat này và ${n} tài liệu của nó?` : "Xóa đoạn chat này?";
    if (!window.confirm(msg)) return;
    const ok = await deleteConversation(id);
    if (ok && id === activeConversationId) router.push("/chat");
  };

  return (
    <aside
      className="flex flex-col h-full flex-shrink-0"
      style={{
        width: "var(--sidebar-width)",
        background: "var(--bg-secondary)",
        borderRight: "1px solid var(--border-subtle)",
      }}
    >
      {/* ─── Logo ─── */}
      <div
        className="flex items-center gap-3 px-5 py-5"
        style={{ borderBottom: "1px solid var(--border-subtle)" }}
      >
        <div
          className="flex items-center justify-center w-9 h-9 rounded-xl flex-shrink-0"
          style={{ background: "linear-gradient(135deg, var(--accent-from), var(--accent-to))" }}
        >
          <BookOpen size={18} color="white" />
        </div>
        <div>
          <span className="font-bold text-sm" style={{ color: "var(--text-primary)" }}>
            AI Study
          </span>
          <p className="text-xs" style={{ color: "var(--text-muted)" }}>
            Assistant
          </p>
        </div>
      </div>

      {/* ─── Navigation ─── */}
      <div className="px-3 pt-4 pb-3" style={{ borderBottom: "1px solid var(--border-subtle)" }}>
        <p
          className="text-xs font-semibold uppercase tracking-widest px-2 mb-2"
          style={{ color: "var(--text-muted)" }}
        >
          Công cụ học tập
        </p>

        <Link
          href={chatId ? `/chat/${chatId}` : "/chat"}
          className={cn(
            "flex items-center gap-3 px-3 py-2.5 rounded-xl text-sm font-medium transition-all duration-150 group"
          )}
          style={{
            background: isChatRoute ? "rgba(99,102,241,0.15)" : "transparent",
            color: isChatRoute ? "var(--accent-from)" : "var(--text-secondary)",
          }}
        >
          <MessageSquare size={16} />
          <span>Chat với AI</span>
          {isChatRoute && <ChevronRight size={14} className="ml-auto" />}
        </Link>

        {NAV_ITEMS.map((item) => {
          const Icon = item.icon;
          const href = chatId ? `/chat/${chatId}/${item.slug}` : null;
          const isActive = !!href && pathname === href;
          const style = {
            background: isActive ? "rgba(99,102,241,0.15)" : "transparent",
            color: isActive ? "var(--accent-from)" : "var(--text-secondary)",
            opacity: href ? 1 : 0.4,
          };
          const content = (
            <>
              <Icon size={16} style={{ color: isActive ? "var(--accent-from)" : item.color }} />
              <span>{item.label}</span>
              {isActive && <ChevronRight size={14} className="ml-auto" />}
            </>
          );

          // Chưa có đoạn chat nào → không có chỗ để gắn quiz/flashcard/roadmap
          return href ? (
            <Link key={item.slug} href={href} className={NAV_CLASS} style={style}>
              {content}
            </Link>
          ) : (
            <div
              key={item.slug}
              className={cn(NAV_CLASS, "cursor-not-allowed")}
              style={style}
              title="Hãy tạo hoặc chọn một đoạn chat trước"
            >
              {content}
            </div>
          );
        })}
      </div>

      {/* ─── Conversations ─── */}
      <div className="flex flex-col flex-1 overflow-hidden px-3 pt-3">
        <div className="flex items-center justify-between px-2 mb-2">
          <p
            className="text-xs font-semibold uppercase tracking-widest"
            style={{ color: "var(--text-muted)" }}
          >
            Đoạn chat
          </p>
          <button
            id="new-conversation-btn"
            onClick={handleNewChat}
            title="Tạo đoạn chat mới"
            className="flex items-center justify-center w-6 h-6 rounded-lg transition-all duration-150 hover:scale-105"
            style={{ background: "linear-gradient(135deg, var(--accent-from), var(--accent-to))" }}
          >
            <Plus size={13} color="white" />
          </button>
        </div>

        <div className="flex-1 overflow-y-auto space-y-0.5 pr-0.5">
          {conversations.length === 0 ? (
            <div className="flex flex-col items-center justify-center py-8 gap-2">
              <Hash size={20} style={{ color: "var(--text-muted)" }} />
              <p className="text-xs text-center" style={{ color: "var(--text-muted)" }}>
                Chưa có đoạn chat nào
              </p>
              <button
                onClick={handleNewChat}
                className="text-xs px-3 py-1.5 rounded-lg transition-colors"
                style={{
                  background: "rgba(99,102,241,0.1)",
                  color: "var(--accent-from)",
                  border: "1px solid rgba(99,102,241,0.2)",
                }}
              >
                Tạo chat mới
              </button>
            </div>
          ) : (
            conversations.map((conv) => {
              const isActive = conv.id === activeConversationId;
              return (
                <div
                  key={conv.id}
                  onClick={() => handleSelectConversation(conv.id)}
                  className="group flex items-center gap-2 px-3 py-2.5 rounded-xl cursor-pointer transition-all duration-150"
                  style={{
                    background: isActive ? "rgba(99,102,241,0.15)" : "transparent",
                    border: isActive
                      ? "1px solid rgba(99,102,241,0.25)"
                      : "1px solid transparent",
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
                      {truncate(conv.title, 28)}
                    </p>
                    <p className="text-[10px] mt-0.5" style={{ color: "var(--text-muted)" }}>
                      {countDocs(conv.id)} tài liệu
                    </p>
                  </div>
                  <button
                    onClick={(e) => {
                      e.stopPropagation();
                      handleDeleteConversation(conv.id);
                    }}
                    className="opacity-0 group-hover:opacity-100 transition-opacity p-1 rounded-md hover:bg-red-500/20"
                    title="Xóa đoạn chat"
                  >
                    <Trash2 size={11} style={{ color: "var(--error)" }} />
                  </button>
                </div>
              );
            })
          )}
        </div>
      </div>

      {/* ─── User Footer ─── */}
      <div
        className="px-4 py-4 flex items-center gap-3"
        style={{ borderTop: "1px solid var(--border-subtle)" }}
      >
        <div
          className="w-8 h-8 rounded-full flex items-center justify-center text-white text-xs font-bold flex-shrink-0"
          style={{ background: "linear-gradient(135deg, var(--accent-from), var(--accent-to))" }}
        >
          {user?.full_name?.[0]?.toUpperCase() ?? "U"}
        </div>
        <div className="flex-1 min-w-0">
          <p className="text-xs font-semibold truncate" style={{ color: "var(--text-primary)" }}>
            {user?.full_name ?? "Người dùng"}
          </p>
          <p className="text-[10px] truncate" style={{ color: "var(--text-muted)" }}>
            {user?.email ?? ""}
          </p>
        </div>
        <button
          id="logout-btn"
          onClick={logout}
          title="Đăng xuất"
          className="p-1.5 rounded-lg transition-colors hover:bg-red-500/10"
        >
          <LogOut size={14} style={{ color: "var(--text-muted)" }} />
        </button>
      </div>
    </aside>
  );
}