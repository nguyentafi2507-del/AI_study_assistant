"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import {
  BarChart3,
  Brain,
  ChevronRight,
  FileQuestion,
  Home,
  Map,
  MessageSquare,
  Pencil,
} from "lucide-react";
import { useAuth } from "@/hooks/useAuth";
import { useChat } from "@/hooks/useChat";

const TABS = [
  { slug: "", label: "Trò chuyện AI", icon: MessageSquare },
  { slug: "quiz", label: "Quiz", icon: FileQuestion },
  { slug: "flashcards", label: "Flashcards", icon: Brain },
  { slug: "learning-path", label: "Lộ trình", icon: Map },
  { slug: "progress", label: "Thống kê", icon: BarChart3 },
];

/** Thanh đầu trang dùng chung cho mọi màn hình bên trong một cuộc trò chuyện,
 *  đồng bộ kính mờ + bảng màu bầu trời đêm với Trang chủ Moon. */
export function WorkspaceTopbar({ chatId }: { chatId: string }) {
  const pathname = usePathname();
  const { user } = useAuth();
  const { activeConversation, updateConversationTitle } = useChat();

  const handleRename = () => {
    if (!activeConversation) return;
    const name = window.prompt("Đổi tên cuộc trò chuyện", activeConversation.title)?.trim();
    if (name) updateConversationTitle(activeConversation.id, name.slice(0, 60));
  };

  return (
    <header
      className="flex items-center justify-between gap-4 px-6 py-3 flex-shrink-0 z-20"
      style={{
        background: "rgba(8, 8, 24, 0.72)",
        backdropFilter: "blur(12px)",
        WebkitBackdropFilter: "blur(12px)",
        borderBottom: "1px solid var(--border-subtle)",
      }}
    >
      {/* Breadcrumb: Trang chủ / Tên cuộc trò chuyện */}
      <div className="flex items-center gap-2 min-w-0">
        <Link
          href="/chat"
          className="inline-flex items-center gap-1.5 px-2.5 py-1.5 rounded-lg text-xs font-medium transition hover:bg-white/5 flex-shrink-0"
          style={{
            color: "var(--text-secondary)",
            border: "1px solid var(--border-subtle)",
          }}
        >
          <Home size={13} style={{ color: "#c4b5fd" }} />
          <span>Trang chủ</span>
        </Link>

        <ChevronRight size={14} className="flex-shrink-0" style={{ color: "var(--text-muted)" }} />

        <div className="flex items-center gap-1.5 min-w-0">
          <span
            className="text-sm font-semibold truncate max-w-[180px] md:max-w-[260px]"
            style={{ color: "var(--text-primary)" }}
          >
            {activeConversation?.title ?? "Cuộc trò chuyện"}
          </span>
          {activeConversation && (
            <button
              type="button"
              onClick={handleRename}
              title="Đổi tên cuộc trò chuyện"
              className="p-1 rounded-md hover:bg-white/10 transition flex-shrink-0"
              style={{ color: "var(--text-secondary)" }}
            >
              <Pencil size={12} />
            </button>
          )}
        </div>
      </div>

      {/* Thanh chuyển nhanh công cụ đồng bộ kiểu pill tím của Moon */}
      <nav
        className="hidden xl:flex items-center gap-1 p-1 rounded-xl"
        style={{
          background: "rgba(13, 13, 38, 0.8)",
          border: "1px solid var(--border-subtle)",
        }}
      >
        {TABS.map((t) => {
          const Icon = t.icon;
          const href = t.slug ? `/chat/${chatId}/${t.slug}` : `/chat/${chatId}`;
          const active = t.slug === "" ? /^\/chat\/[^/]+\/?$/.test(pathname) : pathname === href;
          return (
            <Link
              key={t.slug || "chat"}
              href={href}
              className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg text-xs font-medium transition-all"
              style={
                active
                  ? {
                      background: "linear-gradient(135deg, rgba(109,94,252,0.42), rgba(160,107,255,0.22))",
                      border: "1px solid rgba(160,140,255,0.42)",
                      color: "var(--text-primary)",
                      boxShadow: "0 2px 12px rgba(109,94,252,0.25)",
                    }
                  : {
                      background: "transparent",
                      border: "1px solid transparent",
                      color: "var(--text-secondary)",
                    }
              }
            >
              <Icon size={13} style={{ color: active ? "#c4b5fd" : "#8f86e0" }} />
              <span>{t.label}</span>
            </Link>
          );
        })}
      </nav>

      {/* Avatar người dùng */}
      <div className="flex items-center gap-2.5 flex-shrink-0">
        <span className="hidden md:inline text-xs font-medium" style={{ color: "var(--text-secondary)" }}>
          {user?.full_name ?? "Người dùng"}
        </span>
        <div
          className="w-8 h-8 rounded-full flex items-center justify-center text-white text-xs font-bold"
          style={{
            background: "linear-gradient(135deg, var(--accent-from), var(--accent-to))",
            boxShadow: "0 2px 12px rgba(109,94,252,0.35)",
          }}
        >
          {user?.full_name?.[0]?.toUpperCase() ?? "U"}
        </div>
      </div>
    </header>
  );
}
