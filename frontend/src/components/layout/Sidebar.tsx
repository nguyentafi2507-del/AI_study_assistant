"use client";

import { useEffect, useMemo, useState } from "react";
import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import {
  BarChart3,
  Brain,
  Check,
  FileQuestion,
  FileText,
  FolderKanban,
  Home,
  LayoutGrid,
  Lock,
  LogOut,
  Map,
  Menu,
  MessageSquare,
  MoreVertical,
  Pencil,
  Plus,
  Sparkles,
  Trash2,
  X,
} from "lucide-react";
import toast from "react-hot-toast";
import { MoonLogo } from "@/components/brand/MoonLogo";
import { UserAvatarButton } from "@/components/layout/UserAvatarButton";
import { useAuth } from "@/hooks/useAuth";
import { useChat } from "@/hooks/useChat";
import {
  useCreateWorkspaceConversation,
  useRecentWorkspaceConversations,
  useStudyWorkspaces,
  useWorkspaceByConversation,
  useWorkspaceConversations,
} from "@/hooks/useStudyWorkspaces";
import { getLastActivity, useChatStore } from "@/store/chatStore";
import { useWorkspaceStore } from "@/store/workspaceStore";
import { truncate } from "@/lib/utils";

const WORKSPACE_CHILD_ITEMS = [
  { key: "documents", slug: "__documents__", label: "Quản lý tài liệu", icon: FileText },
  { key: "chat", slug: "", label: "Trò chuyện AI", icon: MessageSquare },
  { key: "quiz", slug: "quiz", label: "Quiz & Thi thử", icon: FileQuestion },
  { key: "flashcards", slug: "flashcards", label: "Flashcards", icon: Brain },
  { key: "learning-path", slug: "learning-path", label: "Lộ trình học", icon: Map },
  { key: "adaptive", slug: "adaptive", label: "Ôn tập thông minh", icon: Sparkles },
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

/** Thanh bên trái thống nhất dạng cây thư mục:
 *  - Lưu bền vững Không gian học tập đang chọn (chỉ thoát khi bấm nút Thoát).
 *  - Khi đang trong Không gian: chỉ hiện các phiên thuộc đúng không gian đó.
 *  - Khi đã thoát Không gian: hiện mục "Gần đây" kèm tên cuộc trò chuyện + tên Không gian học tập.
 *  - Mỗi mục đều có nút 3 chấm (⋮) để Đổi tên / Mở không gian / Xóa. */
export function Sidebar({ variant = "chat" }: { variant?: "chat" | "home" }) {
  const pathname = usePathname();
  const router = useRouter();
  const [mobileOpen, setMobileOpen] = useState(false);

  // Menu 3 chấm & sửa tên inline cho từng phiên/cuộc trò chuyện
  const [openMenuId, setOpenMenuId] = useState<string | null>(null);
  const [editingId, setEditingId] = useState<string | null>(null);
  const [editingDraft, setEditingDraft] = useState("");

  const { logout } = useAuth();
  const {
    conversations,
    activeConversation,
    createSession,
    setActiveSession,
    deleteSession,
    updateConversationTitle,
    deleteConversation,
  } = useChat();
  const ensureConversation = useChatStore((s) => s.ensureConversation);
  const renameSession = useChatStore((s) => s.renameSession);

  const { activeWorkspaceId, setActiveWorkspaceId, clearActiveWorkspace } = useWorkspaceStore();

  const sortedConversations = useMemo(
    () => [...conversations].sort((a, b) => getLastActivity(b).localeCompare(getLastActivity(a))),
    [conversations]
  );

  const isHome = variant === "home" || pathname === "/chat";
  const isStudyWorkspaces = pathname.startsWith("/workspaces");
  const isWorkspace = pathname === "/workspace" || pathname.startsWith("/workspace/");
  const currentConv = isHome || isWorkspace || isStudyWorkspaces ? null : activeConversation;

  // Đồng bộ URL /workspaces/[id] hoặc cuộc trò chuyện thuộc workspace vào store bền vững (KHÔNG tự thoát khi chuyển trang)
  const wsMatch = pathname.match(/^\/workspaces\/([^/]+)/);
  const urlWorkspaceId = wsMatch ? wsMatch[1] : "";
  const { data: wsByConv } = useWorkspaceByConversation(currentConv?.id);
  const { data: allWorkspaces = [] } = useStudyWorkspaces();

  useEffect(() => {
    if (urlWorkspaceId && allWorkspaces.some((w) => w.id === urlWorkspaceId)) {
      if (activeWorkspaceId !== urlWorkspaceId) setActiveWorkspaceId(urlWorkspaceId);
    } else if (wsByConv?.id && allWorkspaces.some((w) => w.id === wsByConv.id)) {
      if (activeWorkspaceId !== wsByConv.id) setActiveWorkspaceId(wsByConv.id);
    }
  }, [urlWorkspaceId, wsByConv?.id, allWorkspaces, activeWorkspaceId, setActiveWorkspaceId]);

  // Nếu workspace đang lưu đã bị xóa trên server thì tự dọn sạch
  useEffect(() => {
    if (activeWorkspaceId && allWorkspaces.length > 0 && !allWorkspaces.some((w) => w.id === activeWorkspaceId)) {
      clearActiveWorkspace();
    }
  }, [activeWorkspaceId, allWorkspaces, clearActiveWorkspace]);

  const activeWorkspace = useMemo(
    () => allWorkspaces.find((w) => w.id === activeWorkspaceId) ?? null,
    [allWorkspaces, activeWorkspaceId]
  );

  const { data: activeWsConversations = [] } = useWorkspaceConversations(activeWorkspace?.id ?? "");
  const { data: recentServerConvs = [] } = useRecentWorkspaceConversations();
  const createWsConv = useCreateWorkspaceConversation(activeWorkspace?.id ?? "");

  // Bản đồ tra cứu nhanh tên Không gian học tập theo conversation_id (cho danh sách Gần đây)
  const convWorkspaceMap = useMemo(() => {
    const map: Record<string, { workspace_id: string; workspace_name: string }> = {};
    for (const rc of recentServerConvs) {
      map[rc.id] = { workspace_id: rc.workspace_id, workspace_name: rc.workspace_name };
    }
    return map;
  }, [recentServerConvs]);

  // Đóng menu 3 chấm khi click ra ngoài
  useEffect(() => {
    if (!openMenuId) return;
    const onDocClick = () => setOpenMenuId(null);
    window.addEventListener("click", onDocClick);
    return () => window.removeEventListener("click", onDocClick);
  }, [openMenuId]);

  const canAccessSpaceTools = Boolean(activeWorkspace);

  const isItemActive = (slug: string | null) => {
    if (slug === "__study_workspaces__") return pathname === "/workspaces";
    if (slug === "__documents__") return Boolean(activeWorkspace && pathname === `/workspaces/${activeWorkspace.id}`);
    if (slug === "__workspace__") return isWorkspace;
    if (slug === null) return isHome && !isWorkspace && !isStudyWorkspaces;
    if (!currentConv) return false;
    if (slug === "") return /^\/chat\/[^/]+\/?$/.test(pathname);
    return pathname === `/chat/${currentConv.id}/${slug}`;
  };

  const handleExitWorkspace = () => {
    setMobileOpen(false);
    clearActiveWorkspace();
    useChatStore.getState().setActiveConversation(null);
    toast.success("Đã thoát khỏi không gian học tập");
    router.push("/chat");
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

    if (!activeWorkspace) {
      toast.error(
        "Bạn chưa vào Không gian học tập nào nên chưa thể vào mục này. Hãy chọn hoặc tạo không gian trước!"
      );
      return;
    }

    if (slug === "__documents__") {
      router.push(`/workspaces/${activeWorkspace.id}`);
      return;
    }

    // Luôn mở cuộc trò chuyện thuộc ĐÚNG Không gian học tập đang mở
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
    } catch {
      toast.error("Không thể mở không gian học tập này");
    }
  };

  const handleSelectSession = (sessionId: string) => {
    if (!currentConv) return;
    setActiveSession(currentConv.id, sessionId);
    router.push(`/chat/${currentConv.id}`);
  };

  const handleOpenWorkspaceConv = (convId: string, title: string, wsId?: string) => {
    setMobileOpen(false);
    if (wsId) setActiveWorkspaceId(wsId);
    ensureConversation(convId, title);
    router.push(`/chat/${convId}`);
  };

  const handleNewAction = async () => {
    if (!activeWorkspace) {
      toast("Hãy chọn một Không gian học tập trước khi tạo đoạn chat mới!");
      router.push("/workspaces");
      return;
    }
    if (currentConv && activeWsConversations.some((c) => c.id === currentConv.id)) {
      createSession(currentConv.id);
      router.push(`/chat/${currentConv.id}`);
      return;
    }
    try {
      const created = await createWsConv.mutateAsync({
        title: `${activeWorkspace.name} — Phiên mới`,
      });
      ensureConversation(created.id, created.title);
      router.push(`/chat/${created.id}`);
    } catch {
      toast.error("Không thể tạo phiên mới");
    }
  };

  const startInlineRename = (id: string, currentTitle: string) => {
    setOpenMenuId(null);
    setEditingId(id);
    setEditingDraft(currentTitle);
  };

  const commitSessionRename = (sessionId: string) => {
    if (currentConv && editingDraft.trim()) {
      renameSession(currentConv.id, sessionId, editingDraft.trim().slice(0, 60));
    }
    setEditingId(null);
  };

  const commitConvRename = (convId: string) => {
    if (editingDraft.trim()) {
      updateConversationTitle(convId, editingDraft.trim().slice(0, 60));
    }
    setEditingId(null);
  };

  // Danh sách Gần đây (CHỈ dùng khi đã thoát Không gian học tập): hợp nhất server + client
  const recentItems = useMemo(() => {
    const seen = new Set<string>();
    const list: { id: string; title: string; workspaceId?: string; workspaceName?: string; countText: string }[] = [];

    for (const rc of recentServerConvs) {
      seen.add(rc.id);
      const local = conversations.find((c) => c.id === rc.id);
      list.push({
        id: rc.id,
        title: local?.title || rc.title,
        workspaceId: rc.workspace_id,
        workspaceName: rc.workspace_name,
        countText: local ? `${local.sessions.length} đoạn chat` : "Trong không gian",
      });
    }
    for (const c of sortedConversations) {
      if (seen.has(c.id)) continue;
      const meta = convWorkspaceMap[c.id];
      list.push({
        id: c.id,
        title: c.title,
        workspaceId: meta?.workspace_id,
        workspaceName: meta?.workspace_name,
        countText: `${c.sessions.length} đoạn chat`,
      });
    }
    return list.slice(0, 10);
  }, [recentServerConvs, sortedConversations, conversations, convWorkspaceMap]);

  // Khóa cuộn nền & hỗ trợ phím Esc khi mở drawer trên điện thoại
  useEffect(() => {
    if (!mobileOpen) return;
    const prev = document.body.style.overflow;
    document.body.style.overflow = "hidden";
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") setMobileOpen(false);
    };
    window.addEventListener("keydown", onKey);
    return () => {
      document.body.style.overflow = prev;
      window.removeEventListener("keydown", onKey);
    };
  }, [mobileOpen]);

  const inActiveConvOfWorkspace = Boolean(
    activeWorkspace && currentConv && activeWsConversations.some((c) => c.id === currentConv.id)
  );

  return (
    <>
      {/* Nút mở menu trên màn hình điện thoại & tablet (< lg), đồng kích thước 40x40 với các nút header */}
      <button
        type="button"
        onClick={() => setMobileOpen(true)}
        aria-label="Mở menu điều hướng"
        className="lg:hidden fixed left-3 z-40 w-10 h-10 rounded-xl flex items-center justify-center text-white shadow-lg cursor-pointer"
        style={{
          background: "linear-gradient(135deg, var(--accent-from), var(--accent-to))",
          top: "calc(0.625rem + env(safe-area-inset-top))",
        }}
      >
        <Menu size={18} />
      </button>

      {mobileOpen && (
        <div
          className="lg:hidden fixed inset-0 z-40"
          style={{ background: "rgba(4,3,18,0.72)", backdropFilter: "blur(4px)" }}
          onClick={() => setMobileOpen(false)}
        />
      )}

      <aside
        className={`fixed lg:static inset-y-0 left-0 z-50 flex flex-col h-dvh lg:h-full max-w-[85vw] flex-shrink-0 transition-transform duration-200 ${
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

        {/* ─── Menu điều hướng dạng cây thư mục ─── */}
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

          {/* Cấp 0: Không gian học tập */}
          <button
            type="button"
            onClick={() => handleNavClick("__study_workspaces__")}
            className={`${NAV_CLASS} ${isItemActive("__study_workspaces__") ? "" : "hover:bg-white/5"}`}
            style={isItemActive("__study_workspaces__") ? ACTIVE_STYLE : IDLE_STYLE}
          >
            <FolderKanban
              size={18}
              style={{ color: isItemActive("__study_workspaces__") ? "#c4b5fd" : "#8f86e0" }}
            />
            <span>Không gian học tập</span>
          </button>

          {/* Cấp 1: nhánh cây bên trong Không gian học tập */}
          <div
            className="ml-4 pl-3 mt-1.5 mb-2 space-y-1"
            style={{ borderLeft: "2px solid rgba(167, 139, 250, 0.32)" }}
          >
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
                  <div className="flex items-center gap-2">
                    <Link
                      href="/workspaces"
                      onClick={() => setMobileOpen(false)}
                      className="text-[11px] font-semibold hover:underline"
                      style={{ color: "#c4b5fd" }}
                    >
                      Đổi
                    </Link>
                    <button
                      type="button"
                      onClick={handleExitWorkspace}
                      className="text-[11px] font-semibold hover:underline cursor-pointer"
                      style={{ color: "#fca5a5" }}
                      title="Thoát khỏi không gian học tập hiện tại"
                    >
                      Thoát
                    </button>
                  </div>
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
                  Chưa chọn không gian
                </span>
                <span className="text-[11px] font-semibold flex-shrink-0" style={{ color: "#c4b5fd" }}>
                  Chọn →
                </span>
              </Link>
            )}

            {WORKSPACE_CHILD_ITEMS.map((item) => {
              const Icon = item.icon;
              const active = isItemActive(item.slug);
              const locked = !canAccessSpaceTools;
              return (
                <button
                  key={item.key}
                  type="button"
                  aria-disabled={locked}
                  onClick={() => handleNavClick(item.slug)}
                  title={
                    locked
                      ? "Bạn chưa vào Không gian học tập nào nên chưa thể vào mục này"
                      : item.label
                  }
                  className={`${CHILD_NAV_CLASS} ${
                    locked ? "opacity-50 hover:bg-white/5" : active ? "" : "hover:bg-white/5"
                  }`}
                  style={active ? ACTIVE_STYLE : IDLE_STYLE}
                >
                  <Icon size={16} style={{ color: active ? "#c4b5fd" : "#8f86e0" }} />
                  <span className="flex-1 truncate">{item.label}</span>
                  {locked && <Lock size={12} style={{ color: "var(--text-muted)" }} />}
                </button>
              );
            })}
          </div>

          {/* Cấp 0: Trung tâm học tập */}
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

        {/* ─── Danh sách phiên:
             • Khi ĐANG TRONG không gian → CHỈ hiện các phiên thuộc không gian đó.
             • Khi ĐÃ THOÁT không gian → Hiện "Gần đây" kèm tên cuộc trò chuyện + tên Không gian học tập.
             • Mỗi dòng có nút 3 chấm (⋮) để Đổi tên / Mở không gian / Xóa. ─── */}
        <div
          className="flex flex-col flex-1 overflow-hidden px-3 pt-3"
          style={{ borderTop: "1px solid var(--border-subtle)" }}
        >
          <div className="flex items-center justify-between px-2 mb-2">
            <p
              className="text-[11px] font-semibold uppercase tracking-widest truncate"
              style={{ color: "var(--text-muted)" }}
            >
              {activeWorkspace ? "Phiên trong không gian" : "Gần đây"}
            </p>
            {activeWorkspace && (
              <button
                id="new-session-btn"
                type="button"
                onClick={handleNewAction}
                title="Tạo phiên chat mới trong không gian này"
                className="flex items-center justify-center w-7 h-7 rounded-lg transition-all duration-150 hover:scale-105 cursor-pointer"
                style={{ background: "linear-gradient(135deg, var(--accent-from), var(--accent-to))" }}
              >
                <Plus size={15} color="white" />
              </button>
            )}
          </div>

          <div className="flex-1 overflow-y-auto space-y-1 pr-0.5 pb-2">
            {activeWorkspace ? (
              /* Đang ở trong 1 Không gian học tập → chỉ hiện các phiên của không gian này */
              inActiveConvOfWorkspace && currentConv ? (
                currentConv.sessions.map((s) => {
                  const active = s.id === currentConv.activeSessionId;
                  const isEditing = editingId === s.id;
                  return (
                    <div
                      key={s.id}
                      onClick={() => !isEditing && handleSelectSession(s.id)}
                      className="relative group flex items-center gap-2 px-3 py-2 rounded-xl cursor-pointer transition-all duration-150 hover:bg-white/5"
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
                        {isEditing ? (
                          <div className="flex items-center gap-1" onClick={(e) => e.stopPropagation()}>
                            <input
                              autoFocus
                              value={editingDraft}
                              onChange={(e) => setEditingDraft(e.target.value)}
                              onKeyDown={(e) => {
                                if (e.key === "Enter") commitSessionRename(s.id);
                                if (e.key === "Escape") setEditingId(null);
                              }}
                              className="w-full px-1.5 py-0.5 rounded text-xs focus:outline-none"
                              style={{
                                background: "var(--bg-elevated)",
                                border: "1px solid var(--accent-from)",
                                color: "var(--text-primary)",
                              }}
                            />
                            <button
                              type="button"
                              onClick={() => commitSessionRename(s.id)}
                              className="p-0.5 text-emerald-400 cursor-pointer"
                            >
                              <Check size={13} />
                            </button>
                          </div>
                        ) : (
                          <>
                            <p
                              className="text-xs font-semibold truncate"
                              style={{ color: active ? "var(--text-primary)" : "var(--text-secondary)" }}
                            >
                              {truncate(s.title, 22)}
                            </p>
                            <p className="text-[11px] mt-0.5" style={{ color: "var(--text-muted)" }}>
                              {s.messages.length} tin nhắn
                            </p>
                          </>
                        )}
                      </div>

                      {/* Nút 3 chấm thao tác */}
                      {!isEditing && (
                        <div className="relative" onClick={(e) => e.stopPropagation()}>
                          <button
                            type="button"
                            onClick={() => setOpenMenuId(openMenuId === s.id ? null : s.id)}
                            title="Tùy chọn phiên"
                            className="p-1 rounded-md hover:bg-white/10 transition cursor-pointer"
                            style={{ color: "var(--text-secondary)" }}
                          >
                            <MoreVertical size={14} />
                          </button>
                          {openMenuId === s.id && (
                            <div
                              className="absolute right-0 top-7 z-50 w-36 rounded-xl py-1 shadow-xl"
                              style={{
                                background: "#14143a",
                                border: "1px solid var(--border-strong)",
                              }}
                            >
                              <button
                                type="button"
                                onClick={() => startInlineRename(s.id, s.title)}
                                className="w-full flex items-center gap-2 px-3 py-1.5 text-xs hover:bg-white/10 text-left cursor-pointer"
                                style={{ color: "var(--text-primary)" }}
                              >
                                <Pencil size={12} style={{ color: "#c4b5fd" }} />
                                Đổi tên
                              </button>
                              <button
                                type="button"
                                onClick={() => {
                                  setOpenMenuId(null);
                                  deleteSession(currentConv.id, s.id);
                                }}
                                className="w-full flex items-center gap-2 px-3 py-1.5 text-xs hover:bg-red-500/15 text-left cursor-pointer"
                                style={{ color: "#fca5a5" }}
                              >
                                <Trash2 size={12} />
                                Xóa phiên
                              </button>
                            </div>
                          )}
                        </div>
                      )}
                    </div>
                  );
                })
              ) : activeWsConversations.length === 0 ? (
                <p className="px-2 text-xs" style={{ color: "var(--text-muted)" }}>
                  Chưa có phiên nào trong không gian này. Bấm + để tạo mới.
                </p>
              ) : (
                activeWsConversations.map((c) => {
                  const local = conversations.find((x) => x.id === c.id);
                  const displayTitle = local?.title || c.title;
                  const isEditing = editingId === c.id;
                  return (
                    <div
                      key={c.id}
                      onClick={() => !isEditing && handleOpenWorkspaceConv(c.id, displayTitle, activeWorkspace.id)}
                      className="relative group flex items-center gap-2 px-3 py-2 rounded-xl cursor-pointer hover:bg-white/5 transition"
                    >
                      <MessageSquare size={14} className="flex-shrink-0" style={{ color: "#8f86e0" }} />
                      <div className="flex-1 min-w-0">
                        {isEditing ? (
                          <div className="flex items-center gap-1" onClick={(e) => e.stopPropagation()}>
                            <input
                              autoFocus
                              value={editingDraft}
                              onChange={(e) => setEditingDraft(e.target.value)}
                              onKeyDown={(e) => {
                                if (e.key === "Enter") commitConvRename(c.id);
                                if (e.key === "Escape") setEditingId(null);
                              }}
                              className="w-full px-1.5 py-0.5 rounded text-xs focus:outline-none"
                              style={{
                                background: "var(--bg-elevated)",
                                border: "1px solid var(--accent-from)",
                                color: "var(--text-primary)",
                              }}
                            />
                            <button
                              type="button"
                              onClick={() => commitConvRename(c.id)}
                              className="p-0.5 text-emerald-400 cursor-pointer"
                            >
                              <Check size={13} />
                            </button>
                          </div>
                        ) : (
                          <>
                            <p className="text-xs font-semibold truncate" style={{ color: "var(--text-primary)" }}>
                              {truncate(displayTitle, 22)}
                            </p>
                            <p className="text-[11px] mt-0.5" style={{ color: "var(--text-muted)" }}>
                              {local ? `${local.sessions.length} đoạn chat` : "Trong không gian"}
                            </p>
                          </>
                        )}
                      </div>

                      {!isEditing && (
                        <div className="relative" onClick={(e) => e.stopPropagation()}>
                          <button
                            type="button"
                            onClick={() => setOpenMenuId(openMenuId === c.id ? null : c.id)}
                            title="Tùy chọn"
                            className="p-1 rounded-md hover:bg-white/10 transition cursor-pointer"
                            style={{ color: "var(--text-secondary)" }}
                          >
                            <MoreVertical size={14} />
                          </button>
                          {openMenuId === c.id && (
                            <div
                              className="absolute right-0 top-7 z-50 w-36 rounded-xl py-1 shadow-xl"
                              style={{
                                background: "#14143a",
                                border: "1px solid var(--border-strong)",
                              }}
                            >
                              <button
                                type="button"
                                onClick={() => startInlineRename(c.id, displayTitle)}
                                className="w-full flex items-center gap-2 px-3 py-1.5 text-xs hover:bg-white/10 text-left cursor-pointer"
                                style={{ color: "var(--text-primary)" }}
                              >
                                <Pencil size={12} style={{ color: "#c4b5fd" }} />
                                Đổi tên
                              </button>
                              <button
                                type="button"
                                onClick={() => {
                                  setOpenMenuId(null);
                                  void deleteConversation(c.id);
                                }}
                                className="w-full flex items-center gap-2 px-3 py-1.5 text-xs hover:bg-red-500/15 text-left cursor-pointer"
                                style={{ color: "#fca5a5" }}
                              >
                                <Trash2 size={12} />
                                Xóa
                              </button>
                            </div>
                          )}
                        </div>
                      )}
                    </div>
                  );
                })
              )
            ) : recentItems.length === 0 ? (
              <p className="px-2 text-xs" style={{ color: "var(--text-muted)" }}>
                Chưa có phiên học gần đây
              </p>
            ) : (
              /* Đã thoát Không gian học tập → hiện Gần đây kèm tên phiên + tên Không gian học tập + nút 3 chấm */
              recentItems.map((item) => {
                const isEditing = editingId === item.id;
                return (
                  <div
                    key={item.id}
                    onClick={() =>
                      !isEditing && handleOpenWorkspaceConv(item.id, item.title, item.workspaceId)
                    }
                    className="relative group flex items-center gap-2 px-3 py-2 rounded-xl cursor-pointer hover:bg-white/5 transition"
                  >
                    <MessageSquare size={14} className="flex-shrink-0" style={{ color: "#8f86e0" }} />
                    <div className="flex-1 min-w-0">
                      {isEditing ? (
                        <div className="flex items-center gap-1" onClick={(e) => e.stopPropagation()}>
                          <input
                            autoFocus
                            value={editingDraft}
                            onChange={(e) => setEditingDraft(e.target.value)}
                            onKeyDown={(e) => {
                              if (e.key === "Enter") commitConvRename(item.id);
                              if (e.key === "Escape") setEditingId(null);
                            }}
                            className="w-full px-1.5 py-0.5 rounded text-xs focus:outline-none"
                            style={{
                              background: "var(--bg-elevated)",
                              border: "1px solid var(--accent-from)",
                              color: "var(--text-primary)",
                            }}
                          />
                          <button
                            type="button"
                            onClick={() => commitConvRename(item.id)}
                            className="p-0.5 text-emerald-400 cursor-pointer"
                          >
                            <Check size={13} />
                          </button>
                        </div>
                      ) : (
                        <>
                          <p className="text-xs font-semibold truncate" style={{ color: "var(--text-primary)" }}>
                            {truncate(item.title, 22)}
                          </p>
                          <p className="text-[10px] truncate mt-0.5 flex items-center gap-1" style={{ color: "#c4b5fd" }}>
                            <FolderKanban size={10} className="flex-shrink-0" />
                            <span className="truncate">
                              {item.workspaceName ?? "Phiên độc lập"}
                            </span>
                          </p>
                        </>
                      )}
                    </div>

                    {!isEditing && (
                      <div className="relative" onClick={(e) => e.stopPropagation()}>
                        <button
                          type="button"
                          onClick={() => setOpenMenuId(openMenuId === item.id ? null : item.id)}
                          title="Tùy chọn"
                          className="p-1 rounded-md hover:bg-white/10 transition cursor-pointer"
                          style={{ color: "var(--text-secondary)" }}
                        >
                          <MoreVertical size={14} />
                        </button>
                        {openMenuId === item.id && (
                          <div
                            className="absolute right-0 top-7 z-50 w-40 rounded-xl py-1 shadow-xl"
                            style={{
                              background: "#14143a",
                              border: "1px solid var(--border-strong)",
                            }}
                          >
                            <button
                              type="button"
                              onClick={() => startInlineRename(item.id, item.title)}
                              className="w-full flex items-center gap-2 px-3 py-1.5 text-xs hover:bg-white/10 text-left cursor-pointer"
                              style={{ color: "var(--text-primary)" }}
                            >
                              <Pencil size={12} style={{ color: "#c4b5fd" }} />
                              Đổi tên
                            </button>
                            {item.workspaceId && (
                              <button
                                type="button"
                                onClick={() => {
                                  setOpenMenuId(null);
                                  setActiveWorkspaceId(item.workspaceId!);
                                  router.push(`/workspaces/${item.workspaceId}`);
                                }}
                                className="w-full flex items-center gap-2 px-3 py-1.5 text-xs hover:bg-white/10 text-left cursor-pointer"
                                style={{ color: "#e9d5ff" }}
                              >
                                <FolderKanban size={12} style={{ color: "#c4b5fd" }} />
                                Mở không gian
                              </button>
                            )}
                            <button
                              type="button"
                              onClick={() => {
                                setOpenMenuId(null);
                                void deleteConversation(item.id);
                              }}
                              className="w-full flex items-center gap-2 px-3 py-1.5 text-xs hover:bg-red-500/15 text-left cursor-pointer"
                              style={{ color: "#fca5a5" }}
                            >
                              <Trash2 size={12} />
                              Xóa phiên
                            </button>
                          </div>
                        )}
                      </div>
                    )}
                  </div>
                );
              })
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
