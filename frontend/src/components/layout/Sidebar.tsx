"use client";

import { useState } from "react";
import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import {
  BarChart3,
  Brain,
  FileQuestion,
  FolderKanban,
  Home,
  LayoutGrid,
  LogOut,
  Map,
  Menu,
  MessageSquare,
  Plus,
  Sparkles,
  Trash2,
  X,
} from "lucide-react";
import { MoonLogo } from "@/components/brand/MoonLogo";
import { UserAvatarButton } from "@/components/layout/UserAvatarButton";
import { useAuth } from "@/hooks/useAuth";
import { useChat } from "@/hooks/useChat";
import {
  useCreateWorkspaceConversation,
  useStudyWorkspace,
  useStudyWorkspaces,
  useWorkspaceByConversation,
  useWorkspaceConversations,
} from "@/hooks/useStudyWorkspaces";
import { getLastActivity, useChatStore } from "@/store/chatStore";
import { truncate } from "@/lib/utils";

const WORKSPACE_CHILD_ITEMS = [
  { key: "chat", slug: "", label: "Trò chuyện AI", icon: MessageSquare },
  { key: "quiz", slug: "quiz", label: "Quiz", icon: FileQuestion },
  { key: "flashcards", slug: "flashcards", label: "Flashcards", icon: Brain },
  { key: "learning-path", slug: "learning-path", label: "Lộ trình học", icon: Map },
  { key: "adaptive", slug: "adaptive", label: "Học thích ứng", icon: Sparkles },
  { key: "progress", slug: "progress", label: "Thống kê", icon: BarChart3 },
] as const;

const NAV_CLASS =
  "flex items-center gap-3 px-3.5 py-2.5 rounded-xl text-[15px] font-medium transition-all duration-150 mt-1 w-full text-left cursor-pointer";

const CHILD_NAV_CLASS =
  "flex items-center gap-2.5 px-3 py-2 rounded-lg text-[14px] font-medium transition-all duration-150 mt-0.5 w-full text-left cursor-pointer";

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

/** Thanh bên trái thống nhất 1 bố cục duy nhất cho cả Trang chủ lẫn mọi trang bên trong cuộc trò chuyện. */
export function Sidebar({ variant = "chat" }: { variant?: "chat" | "home" }) {
  const pathname = usePathname();
  const router = useRouter();
  const [mobileOpen, setMobileOpen] = useState(false);
  const { logout } = useAuth();
  const {
    conversations,
    activeConversation,
    createConversation,
    createSession,
    setActiveSession,
    deleteSession,
  } = useChat();

  const sortedConversations = [...conversations].sort((a, b) =>
    getLastActivity(b).localeCompare(getLastActivity(a))
  );

  const isHome = variant === "home" || pathname === "/chat";
  const isStudyWorkspaces = pathname.startsWith("/workspaces");
  const isWorkspace = pathname === "/workspace" || pathname.startsWith("/workspace/");
  const currentConv = isHome || isWorkspace || isStudyWorkspaces ? null : activeConversation;

  // Xác định Không gian học tập đang hoạt động (từ URL /workspaces/[id] hoặc từ conversation hiện tại)
  const wsMatch = pathname.match(/^\/workspaces\/([^/]+)/);
  const urlWorkspaceId = wsMatch ? wsMatch[1] : "";
  const { data: wsByUrl } = useStudyWorkspace(urlWorkspaceId);
  const { data: wsByConv } = useWorkspaceByConversation(currentConv?.id);
  const { data: allWorkspaces = [] } = useStudyWorkspaces();
  const activeWorkspace = wsByUrl ?? wsByConv ?? null;
  const { data: activeWsConversations = [] } = useWorkspaceConversations(activeWorkspace?.id ?? "");
  const createWsConv = useCreateWorkspaceConversation(activeWorkspace?.id ?? "");
  const ensureConversation = useChatStore((s) => s.ensureConversation);

  const isItemActive = (slug: string | null) => {
    if (slug === "__study_workspaces__") return isStudyWorkspaces;
    if (slug === "__workspace__") return isWorkspace;
    if (slug === null) return isHome && !isWorkspace && !isStudyWorkspaces;
    if (!currentConv) return false;
    if (slug === "") return /^\/chat\/[^/]+\/?$/.test(pathname);
    return pathname === `/chat/${currentConv.id}/${slug}`;
  };

  const handleNavClick = async (slug: string | null) => {
    setMobileOpen(false);
    if (slug === "__study_workspaces__") {
      router.push("/workspaces");
      return;
    }
    if (slug === "__workspace__") {
      router.push("/workspace");
      return;
    }
    if (slug === null) {
      router.push("/chat");
      return;
    }

    // Nếu đang ở trong một Không gian học tập cụ thể (vd. vừa chuyển sang Workspace B):
    // luôn điều hướng vào cuộc trò chuyện thuộc ĐÚNG Workspace đó (tự tạo mới nếu Workspace chưa có chat)
    if (activeWorkspace) {
      const currentBelongsToWs =
        currentConv && activeWsConversations.some((c) => c.id === currentConv.id);
      if (currentBelongsToWs && currentConv) {
        router.push(slug ? `/chat/${currentConv.id}/${slug}` : `/chat/${currentConv.id}`);
        return;
      }
      if (activeWsConversations.length > 0) {
        const first = activeWsConversations[0];
        ensureConversation(first.id, first.title);
        router.push(slug ? `/chat/${first.id}/${slug}` : `/chat/${first.id}`);
        return;
      }
      try {
        const created = await createWsConv.mutateAsync({ title: activeWorkspace.name });
        ensureConversation(created.id, created.title);
        router.push(slug ? `/chat/${created.id}/${slug}` : `/chat/${created.id}`);
        return;
      } catch {
        // Fallback nếu không tạo được cuộc trò chuyện trên server
      }
    }

    const target = currentConv ?? sortedConversations[0] ?? createConversation();
    router.push(slug ? `/chat/${target.id}/${slug}` : `/chat/${target.id}`);
  };

  const handleSelectSession = (sessionId: string) => {
    if (!currentConv) return;
    setActiveSession(currentConv.id, sessionId);
    router.push(`/chat/${currentConv.id}`);
  };

  const handleNewAction = () => {
    if (currentConv) {
      createSession(currentConv.id);
      router.push(`/chat/${currentConv.id}`);
    } else {
      const conv = createConversation();
      router.push(`/chat/${conv.id}`);
    }
  };

  const handleDeleteSession = (sessionId: string) => {
    if (!currentConv) return;
    deleteSession(currentConv.id, sessionId);
  };

  return (
    <>
      {/* Nút mở menu trên màn hình điện thoại (< lg) */}
      <button
        type="button"
        onClick={() => setMobileOpen(true)}
        aria-label="Mở menu"
        className="lg:hidden fixed bottom-5 left-4 z-40 w-11 h-11 rounded-full flex items-center justify-center text-white shadow-lg"
        style={{ background: "linear-gradient(135deg, var(--accent-from), var(--accent-to))" }}
      >
        <Menu size={20} />
      </button>

      {mobileOpen && (
        <div
          className="lg:hidden fixed inset-0 z-40"
          style={{ background: "rgba(4,3,18,0.7)", backdropFilter: "blur(4px)" }}
          onClick={() => setMobileOpen(false)}
        />
      )}

      <aside
        className={`fixed lg:static inset-y-0 left-0 z-50 flex flex-col h-full flex-shrink-0 transition-transform duration-200 ${
          mobileOpen ? "translate-x-0" : "-translate-x-full lg:translate-x-0"
        }`}
        style={SIDEBAR_STYLE}
      >
      {/* ─── Logo Moon (cố định) ─── */}
      <div
        className="flex items-center justify-between px-5 py-5 flex-shrink-0"
        style={{ borderBottom: "1px solid var(--border-subtle)" }}
      >
        <Link href="/chat" onClick={() => setMobileOpen(false)} className="flex items-center gap-3">
          <MoonLogo size={42} priority />
          <div className="leading-tight">
            <span className="block font-bold text-xl gradient-text">Moon</span>
            <span className="block text-xs mt-0.5" style={{ color: "var(--text-secondary)" }}>
              AI Study Assistant
            </span>
          </div>
        </Link>
        <button
          type="button"
          onClick={() => setMobileOpen(false)}
          className="lg:hidden p-1.5 rounded-lg hover:bg-white/10"
          style={{ color: "var(--text-secondary)" }}
        >
          <X size={18} />
        </button>
      </div>

      {/* ─── Menu điều hướng dạng cấu trúc thư mục: các công cụ học nằm thụt lề bên trong Không gian học tập ─── */}
      <nav className="px-3 pt-3 pb-3 flex-shrink-0">
        {/* Cấp 0: Trang chủ */}
        <button
          type="button"
          onClick={() => handleNavClick(null)}
          className={`${NAV_CLASS} ${isItemActive(null) ? "" : "hover:bg-white/5"}`}
          style={isItemActive(null) ? ACTIVE_STYLE : IDLE_STYLE}
        >
          <Home size={18} style={{ color: isItemActive(null) ? "#c4b5fd" : "#8f86e0" }} />
          <span>Trang chủ</span>
        </button>

        {/* Cấp 0: Thư mục Không gian học tập */}
        <button
          type="button"
          onClick={() => handleNavClick("__study_workspaces__")}
          className={`${NAV_CLASS} ${isItemActive("__study_workspaces__") ? "" : "hover:bg-white/5"}`}
          style={isItemActive("__study_workspaces__") ? ACTIVE_STYLE : IDLE_STYLE}
        >
          <FolderKanban size={18} style={{ color: isItemActive("__study_workspaces__") ? "#c4b5fd" : "#8f86e0" }} />
          <span>Không gian học tập</span>
        </button>

        {/* Cấp 1 (nhánh cây thư mục nằm bên trong Không gian học tập) */}
        <div
          className="ml-4 pl-3 mt-1.5 mb-2 space-y-1"
          style={{ borderLeft: "2px solid rgba(167, 139, 250, 0.32)" }}
        >
          {/* Tên không gian đang mở */}
          {activeWorkspace ? (
            <div
              className="rounded-lg px-2.5 py-2 mb-1.5"
              style={{
                background:
                  "linear-gradient(135deg, rgba(109,94,252,0.22), rgba(160,107,255,0.09))",
                border: "1px solid rgba(167, 139, 250, 0.4)",
              }}
            >
              <div className="flex items-center justify-between gap-2">
                <span
                  className="inline-flex items-center gap-1.5 text-[10px] font-bold uppercase tracking-wider"
                  style={{ color: "#d8b4fe" }}
                >
                  <span className="w-1.5 h-1.5 rounded-full bg-emerald-400 flex-shrink-0" />
                  Đang mở
                </span>
                <Link
                  href="/workspaces"
                  onClick={() => setMobileOpen(false)}
                  className="text-[11px] font-semibold hover:underline"
                  style={{ color: "#c4b5fd" }}
                >
                  Đổi
                </Link>
              </div>
              <Link
                href={`/workspaces/${activeWorkspace.id}`}
                onClick={() => setMobileOpen(false)}
                className="block text-xs font-bold truncate mt-0.5 hover:underline"
                style={{ color: "var(--text-primary)" }}
                title={activeWorkspace.name}
              >
                {activeWorkspace.name}
              </Link>
              {activeWorkspace.subject && (
                <p className="text-[11px] truncate" style={{ color: "var(--text-secondary)" }}>
                  {activeWorkspace.subject}
                </p>
              )}
            </div>
          ) : (
            <Link
              href="/workspaces"
              onClick={() => setMobileOpen(false)}
              className="flex items-center justify-between gap-2 rounded-lg px-2.5 py-1.5 mb-1.5 transition hover:bg-white/5"
              style={{
                background: "rgba(255,255,255,0.03)",
                border: "1px dashed var(--border-default)",
              }}
            >
              <span className="text-[11px] font-medium truncate" style={{ color: "var(--text-secondary)" }}>
                {currentConv
                  ? "Phiên độc lập · Chọn không gian"
                  : `${allWorkspaces.length} không gian của bạn`}
              </span>
              <span className="text-[11px] font-semibold flex-shrink-0" style={{ color: "#c4b5fd" }}>
                Chọn →
              </span>
            </Link>
          )}

          {/* Các nút công cụ học tập nằm bên trong Không gian học tập (thụt vô trong) */}
          {WORKSPACE_CHILD_ITEMS.map((item) => {
            const Icon = item.icon;
            const active = isItemActive(item.slug);
            return (
              <button
                key={item.key}
                type="button"
                onClick={() => handleNavClick(item.slug)}
                className={`${CHILD_NAV_CLASS} ${active ? "" : "hover:bg-white/5"}`}
                style={active ? ACTIVE_STYLE : IDLE_STYLE}
              >
                <Icon size={16} style={{ color: active ? "#c4b5fd" : "#8f86e0" }} />
                <span>{item.label}</span>
              </button>
            );
          })}
        </div>

        {/* Cấp 0: Trung tâm học tập (toàn tài khoản) */}
        <button
          type="button"
          onClick={() => handleNavClick("__workspace__")}
          className={`${NAV_CLASS} ${isItemActive("__workspace__") ? "" : "hover:bg-white/5"}`}
          style={isItemActive("__workspace__") ? ACTIVE_STYLE : IDLE_STYLE}
        >
          <LayoutGrid size={18} style={{ color: isItemActive("__workspace__") ? "#c4b5fd" : "#8f86e0" }} />
          <span>Trung tâm học tập</span>
        </button>
      </nav>

      {/* ─── Danh sách phiên / cuộc trò chuyện gần đây (cùng 1 vị trí cố định) ─── */}
      <div
        className="flex flex-col flex-1 overflow-hidden px-3 pt-3"
        style={{ borderTop: "1px solid var(--border-subtle)" }}
      >
        <div className="flex items-center justify-between px-2 mb-2">
          <p
            className="text-[11px] font-semibold uppercase tracking-widest"
            style={{ color: "var(--text-muted)" }}
          >
            {currentConv ? "Đoạn chat" : "Gần đây"}
          </p>
          <button
            id="new-session-btn"
            type="button"
            onClick={handleNewAction}
            title={currentConv ? "Tạo đoạn chat mới" : "Tạo cuộc trò chuyện mới"}
            className="flex items-center justify-center w-7 h-7 rounded-lg transition-all duration-150 hover:scale-105"
            style={{ background: "linear-gradient(135deg, var(--accent-from), var(--accent-to))" }}
          >
            <Plus size={15} color="white" />
          </button>
        </div>

        <div className="flex-1 overflow-y-auto space-y-1 pr-0.5 pb-2">
          {currentConv ? (
            currentConv.sessions.map((s) => {
              const active = s.id === currentConv.activeSessionId;
              return (
                <div
                  key={s.id}
                  onClick={() => handleSelectSession(s.id)}
                  className="group flex items-center gap-2.5 px-3 py-2.5 rounded-xl cursor-pointer transition-all duration-150 hover:bg-white/5"
                  style={{
                    background: active ? "rgba(109,94,252,0.2)" : "transparent",
                    border: active ? "1px solid rgba(160,140,255,0.38)" : "1px solid transparent",
                  }}
                >
                  <MessageSquare
                    size={14}
                    className="flex-shrink-0"
                    style={{ color: active ? "#c4b5fd" : "#8f86e0" }}
                  />
                  <div className="flex-1 min-w-0">
                    <p
                      className="text-sm font-medium truncate"
                      style={{ color: active ? "var(--text-primary)" : "var(--text-secondary)" }}
                    >
                      {truncate(s.title, 24)}
                    </p>
                    <p className="text-xs mt-0.5" style={{ color: "var(--text-muted)" }}>
                      {s.messages.length} tin nhắn
                    </p>
                  </div>
                  <button
                    type="button"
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
            })
          ) : sortedConversations.length === 0 ? (
            <p className="px-2 text-xs" style={{ color: "var(--text-muted)" }}>
              Chưa có cuộc trò chuyện nào
            </p>
          ) : (
            sortedConversations.slice(0, 8).map((c) => (
              <Link
                key={c.id}
                href={`/chat/${c.id}`}
                className="flex items-center gap-2.5 px-3 py-2.5 rounded-xl text-sm hover:bg-white/5 transition-colors"
                style={{ color: "var(--text-secondary)" }}
              >
                <MessageSquare size={14} className="flex-shrink-0" style={{ color: "#8f86e0" }} />
                <div className="flex-1 min-w-0">
                  <p className="text-sm font-medium truncate" style={{ color: "var(--text-secondary)" }}>
                    {truncate(c.title, 24)}
                  </p>
                  <p className="text-xs mt-0.5" style={{ color: "var(--text-muted)" }}>
                    {c.sessions.length} đoạn chat
                  </p>
                </div>
              </Link>
            ))
          )}
        </div>
      </div>

      {/* ─── User Footer (cố định) ─── */}
      <div
        className="px-4 py-4 flex items-center gap-3 flex-shrink-0"
        style={{ borderTop: "1px solid var(--border-subtle)" }}
      >
        <UserAvatarButton size={36} triggerVariant="sidebar" />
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
    </>
  );
}
