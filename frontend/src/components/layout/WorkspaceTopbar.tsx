"use client";

import { useState } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import {
  ChevronRight,
  FolderKanban,
  Home,
  LogOut,
  Pencil,
} from "lucide-react";
import toast from "react-hot-toast";
import { useChat } from "@/hooks/useChat";
import { useWorkspaceByConversation } from "@/hooks/useStudyWorkspaces";
import { GlobalSearchButton, NotificationBell } from "@/components/layout/GlobalUtilities";
import { UserAvatarButton } from "@/components/layout/UserAvatarButton";
import { useChatStore } from "@/store/chatStore";
import { useWorkspaceStore } from "@/store/workspaceStore";

/** Thanh đầu trang dùng chung cho mọi màn hình bên trong một cuộc trò chuyện,
 *  đồng bộ kính mờ + bảng màu bầu trời đêm với Trang chủ Moon. */
export function WorkspaceTopbar({ chatId }: { chatId: string }) {
  const router = useRouter();
  const { activeConversation, updateConversationTitle } = useChat();
  const { data: activeWorkspace } = useWorkspaceByConversation(chatId);
  const [editing, setEditing] = useState(false);
  const [draft, setDraft] = useState("");

  const startRename = () => {
    if (!activeConversation) return;
    setDraft(activeConversation.title);
    setEditing(true);
  };

  const commitRename = () => {
    const trimmed = draft.trim();
    if (activeConversation && trimmed) {
      updateConversationTitle(activeConversation.id, trimmed.slice(0, 60));
    }
    setEditing(false);
  };

  return (
    <header
      className="flex items-center justify-between gap-2 sm:gap-4 pl-16 lg:pl-6 pr-3 sm:pr-6 py-2.5 sm:py-3 flex-shrink-0 z-20 safe-top min-w-0"
      style={{
        background: "rgba(8, 8, 24, 0.72)",
        backdropFilter: "blur(12px)",
        WebkitBackdropFilter: "blur(12px)",
        borderBottom: "1px solid var(--border-subtle)",
      }}
    >
      {/* Breadcrumb: Trang chủ / Không gian học tập / Tên cuộc trò chuyện */}
      <div className="flex items-center gap-1.5 sm:gap-2 min-w-0 flex-1">
        <Link
          href="/chat"
          aria-label="Trang chủ"
          className="hidden sm:inline-flex items-center gap-1.5 px-2.5 py-1.5 rounded-lg text-xs font-medium transition hover:bg-white/5 flex-shrink-0"
          style={{
            color: "var(--text-secondary)",
            border: "1px solid var(--border-subtle)",
          }}
        >
          <Home size={13} style={{ color: "#c4b5fd" }} />
          <span className="hidden md:inline">Trang chủ</span>
        </Link>

        {activeWorkspace && (
          <>
            <ChevronRight size={14} className="hidden sm:block flex-shrink-0" style={{ color: "var(--text-muted)" }} />
            <Link
              href={`/workspaces/${activeWorkspace.id}`}
              title={`Đang học trong không gian: ${activeWorkspace.name}`}
              className="hidden md:inline-flex items-center gap-1.5 px-2.5 py-1.5 rounded-lg text-xs font-semibold transition hover:opacity-90 max-w-[170px] flex-shrink-0"
              style={{
                background: "rgba(109, 94, 252, 0.22)",
                border: "1px solid rgba(167, 139, 250, 0.45)",
                color: "#e9d5ff",
              }}
            >
              <FolderKanban size={13} className="flex-shrink-0" style={{ color: "#c4b5fd" }} />
              <span className="truncate">{activeWorkspace.name}</span>
            </Link>
          </>
        )}

        <ChevronRight size={14} className="hidden sm:block flex-shrink-0" style={{ color: "var(--text-muted)" }} />

        <div className="flex items-center gap-1.5 min-w-0">
          {editing ? (
            <input
              autoFocus
              value={draft}
              onChange={(e) => setDraft(e.target.value)}
              onBlur={commitRename}
              onKeyDown={(e) => {
                if (e.key === "Enter") commitRename();
                if (e.key === "Escape") setEditing(false);
              }}
              className="px-2 py-0.5 rounded-lg text-sm font-semibold focus:outline-none max-w-[240px]"
              style={{
                background: "var(--bg-elevated)",
                border: "1px solid var(--accent-from)",
                color: "var(--text-primary)",
              }}
            />
          ) : (
            <>
              <span
                onClick={startRename}
                className="text-sm font-semibold truncate max-w-[180px] md:max-w-[260px] cursor-pointer hover:underline"
                style={{ color: "var(--text-primary)" }}
                title="Nhấn để đổi tên cuộc trò chuyện"
              >
                {activeConversation?.title ?? "Cuộc trò chuyện"}
              </span>
              {activeConversation && (
                <button
                  type="button"
                  onClick={startRename}
                  title="Đổi tên cuộc trò chuyện"
                  className="p-1 rounded-md hover:bg-white/10 transition flex-shrink-0"
                  style={{ color: "var(--text-secondary)" }}
                >
                  <Pencil size={12} />
                </button>
              )}
            </>
          )}
        </div>
      </div>

      {/* Tìm kiếm toàn cục + Thông báo + Thoát không gian + Avatar người dùng */}
      <div className="flex items-center gap-2 flex-shrink-0">
        {activeWorkspace && (
          <button
            type="button"
            onClick={() => {
              useWorkspaceStore.getState().clearActiveWorkspace();
              useChatStore.getState().setActiveConversation(null);
              toast.success("Đã thoát khỏi không gian học tập");
              router.push("/chat");
            }}
            title="Thoát khỏi không gian học tập hiện tại"
            className="hidden sm:inline-flex items-center gap-1.5 px-2.5 py-1.5 rounded-lg text-xs font-semibold hover:bg-red-500/15 transition cursor-pointer"
            style={{ color: "#fca5a5", border: "1px solid rgba(248, 113, 113, 0.35)" }}
          >
            <LogOut size={12} />
            Thoát
          </button>
        )}
        <GlobalSearchButton />
        <NotificationBell />
        <UserAvatarButton size={36} triggerVariant="topbar" />
      </div>
    </header>
  );
}
