"use client";

import { useEffect, useMemo, useRef, useState } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import {
  ArrowRight,
  Bell,
  BookOpen,
  Brain,
  CalendarClock,
  FileQuestion,
  FileText,
  FolderKanban,
  Loader2,
  Map,
  MessageSquare,
  Plus,
  Search,
  Send,
  Sparkles,
  Target,
  type LucideIcon,
} from "lucide-react";
import toast from "react-hot-toast";
import { MoonLogo } from "@/components/brand/MoonLogo";
import { Sidebar } from "@/components/layout/Sidebar";
import { GlobalSearchButton, NotificationBell } from "@/components/layout/GlobalUtilities";
import { UserAvatarButton } from "@/components/layout/UserAvatarButton";
import { useAuth } from "@/hooks/useAuth";
import { useChat } from "@/hooks/useChat";
import { useNotifications, type NotificationItem } from "@/hooks/useWorkspace";
import {
  useCreateWorkspaceConversation,
  useStudyWorkspaces,
  useWorkspaceConversations,
} from "@/hooks/useStudyWorkspaces";
import { useChatStore } from "@/store/chatStore";
import { useWorkspaceStore } from "@/store/workspaceStore";

const SUGGESTIONS = [
  "Tóm tắt tài liệu này",
  "Tạo bài quiz về chủ đề này",
  "Lập lộ trình học cho tôi",
];

interface Feature {
  slug: string;
  title: string;
  desc: string;
  icon: LucideIcon;
  color: string;
}

const FEATURES: Feature[] = [
  {
    slug: "",
    title: "Quản lý tài liệu",
    desc: "Upload PDF, Word, ảnh... phân loại AI và hỏi đáp trực tiếp với tài liệu.",
    icon: FileText,
    color: "#8b9cff",
  },
  {
    slug: "quiz",
    title: "Làm Quiz",
    desc: "Kiểm tra kiến thức, nhận phản hồi và lời giải chi tiết từng bước.",
    icon: FileQuestion,
    color: "#5eead4",
  },
  {
    slug: "flashcards",
    title: "Flashcards",
    desc: "Học hiệu quả với thẻ ghi nhớ 3D và lặp lại ngắt quãng Leitner.",
    icon: Brain,
    color: "#c084fc",
  },
  {
    slug: "learning-path",
    title: "Lộ trình học",
    desc: "Cá nhân hóa lộ trình từng chặng theo mục tiêu môn học của bạn.",
    icon: Map,
    color: "#f0abfc",
  },
];

export default function ChatListPage() {
  const router = useRouter();
  const { user } = useAuth();
  const { sendMessage } = useChat();
  const { data: workspaces = [], isLoading } = useStudyWorkspaces();
  const { data: notifData } = useNotifications();
  const { activeWorkspaceId, setActiveWorkspaceId } = useWorkspaceStore();
  const activeWorkspace = workspaces.find((w) => w.id === activeWorkspaceId) ?? null;
  const { data: activeWsConvs = [] } = useWorkspaceConversations(activeWorkspace?.id ?? "");
  const createWsConv = useCreateWorkspaceConversation(activeWorkspace?.id ?? "");
  const ensureConversation = useChatStore((s) => s.ensureConversation);

  const [query, setQuery] = useState("");
  const [prompt, setPrompt] = useState("");
  const searchRef = useRef<HTMLInputElement>(null);
  const workspacesSectionRef = useRef<HTMLElement>(null);

  // Ctrl + K để tìm kiếm nhanh
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "k") {
        e.preventDefault();
        searchRef.current?.focus();
      }
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, []);

  const filteredWorkspaces = useMemo(() => {
    const q = query.trim().toLowerCase();
    if (!q) return workspaces;
    return workspaces.filter(
      (ws) =>
        ws.name.toLowerCase().includes(q) ||
        (ws.subject || "").toLowerCase().includes(q) ||
        (ws.learning_goal || "").toLowerCase().includes(q)
    );
  }, [workspaces, query]);

  const openWorkspaceTool = async (slug: string, title: string) => {
    if (!activeWorkspace) {
      toast.error(
        `Bạn chưa vào Không gian học tập nào nên chưa thể mở "${title}". Hãy chọn hoặc tạo một Không gian học tập bên dưới!`
      );
      workspacesSectionRef.current?.scrollIntoView({ behavior: "smooth", block: "start" });
      return;
    }
    if (activeWsConvs.length > 0) {
      const first = activeWsConvs[0];
      ensureConversation(first.id, first.title);
      router.push(slug ? `/chat/${first.id}/${slug}` : `/chat/${first.id}`);
      return;
    }
    try {
      const created = await createWsConv.mutateAsync({ title: activeWorkspace.name });
      ensureConversation(created.id, created.title);
      router.push(slug ? `/chat/${created.id}/${slug}` : `/chat/${created.id}`);
    } catch {
      toast.error("Không thể mở công cụ trong không gian học tập");
    }
  };

  // Chỉ cho phép gửi chat khi đã vào một Không gian học tập (gửi thẳng vào cuộc trò chuyện của không gian đang mở)
  const handleStart = async () => {
    if (!activeWorkspace) {
      toast.error(
        "Bạn chưa vào Không gian học tập nào nên chưa thể trò chuyện với AI. Hãy chọn hoặc tạo một Không gian học tập bên dưới!"
      );
      workspacesSectionRef.current?.scrollIntoView({ behavior: "smooth", block: "start" });
      return;
    }
    const text = prompt.trim();
    if (!text) return;
    let convId: string;
    if (activeWsConvs.length > 0) {
      const first = activeWsConvs[0];
      ensureConversation(first.id, first.title);
      convId = first.id;
    } else {
      const created = await createWsConv.mutateAsync({ title: activeWorkspace.name });
      ensureConversation(created.id, created.title);
      convId = created.id;
    }
    sendMessage(text);
    setPrompt("");
    router.push(`/chat/${convId}`);
  };

  const todayNotifications = useMemo(() => {
    const all = notifData?.items ?? [];
    // Ưu tiên thông báo đến hạn hôm nay / quá hạn, giữ nguyên thứ tự ưu tiên từ backend
    const dueToday = all.filter((n) => n.is_today !== false);
    return dueToday.length > 0 ? dueToday : all;
  }, [notifData]);

  const handleOpenNotification = (n: NotificationItem) => {
    if (n.workspace_id) {
      setActiveWorkspaceId(n.workspace_id);
    }
    router.push(n.url);
  };

  const displayName = user?.full_name ?? "bạn";

  return (
    <div className="h-dvh flex night-sky overflow-hidden">
      <Sidebar variant="home" />

      <main className="flex-1 overflow-y-auto min-w-0">
        {/* ─── Thanh trên cùng: tìm kiếm + người dùng ─── */}
        <header
          className="flex items-center gap-2 sm:gap-4 pl-16 lg:pl-8 pr-3 sm:pr-8 py-3 sm:py-4 sticky top-0 z-10 safe-top"
          style={{ background: "rgba(8,8,24,0.72)", backdropFilter: "blur(12px)" }}
        >
          <div
            className="flex items-center gap-2 sm:gap-3 flex-1 max-w-xl px-3 sm:px-4 py-2 sm:py-2.5 rounded-xl min-w-0"
            style={{ background: "var(--bg-secondary)", border: "1px solid var(--border-default)" }}
          >
            <Search size={16} className="flex-shrink-0" style={{ color: "var(--text-secondary)" }} />
            <input
              ref={searchRef}
              value={query}
              onChange={(e) => setQuery(e.target.value)}
              placeholder="Tìm không gian học tập... (Ctrl + K)"
              className="flex-1 min-w-0 bg-transparent text-base sm:text-sm focus:outline-none"
              style={{ color: "var(--text-primary)" }}
            />
          </div>
          <div className="ml-auto flex items-center gap-1.5 sm:gap-2.5 flex-shrink-0">
            <GlobalSearchButton />
            <NotificationBell />
            <UserAvatarButton size={36} triggerVariant="header" />
          </div>
        </header>

        <div className="max-w-6xl mx-auto px-3 sm:px-6 lg:px-8 pb-12 space-y-6 sm:space-y-8">
          {/* ─── Hero chào mừng ─── */}
          <section
            className="relative overflow-hidden rounded-3xl px-5 py-6 sm:px-8 sm:py-8 md:px-10"
            style={{
              background:
                "radial-gradient(420px 260px at 88% 40%, rgba(160,107,255,0.30), transparent 70%), linear-gradient(135deg, rgba(28,27,74,0.75), rgba(13,13,38,0.9))",
              border: "1px solid var(--border-default)",
            }}
          >
            <div className="relative z-10 max-w-xl">
              <h1 className="text-2xl sm:text-3xl md:text-4xl font-bold leading-tight" style={{ color: "var(--text-primary)" }}>
                Chào bạn, <span className="gradient-text">{displayName}</span>! 👋
              </h1>
              <p className="mt-2 text-base sm:text-lg md:text-xl font-medium" style={{ color: "var(--text-primary)" }}>
                Sẵn sàng khám phá tri thức cùng Moon chưa?
              </p>
              <p className="mt-2 text-xs sm:text-sm italic" style={{ color: "var(--text-secondary)" }}>
                Chọn một Không gian học tập bên dưới để bắt đầu học tập thông minh hơn cùng Moon AI Agent!
              </p>
            </div>
            <div className="hidden md:block absolute right-10 top-1/2 -translate-y-1/2 animate-floaty">
              <MoonLogo size={150} />
            </div>
          </section>

          {/* ─── Thông báo & Lịch học đến hạn hôm nay (nhấn để vào thẳng Không gian học tập & trang tương ứng) ─── */}
          {todayNotifications.length > 0 && (
            <section
              className="card-night p-4 sm:p-5"
              style={{ borderColor: "rgba(251, 191, 36, 0.35)" }}
            >
              <div className="flex flex-wrap items-center justify-between gap-2 mb-3.5">
                <p className="flex items-center gap-2 text-base font-semibold" style={{ color: "var(--text-primary)" }}>
                  <Bell size={16} style={{ color: "#fbbf24" }} />
                  Thông báo &amp; Lịch học hôm nay
                  <span
                    className="px-2 py-0.5 rounded-full text-xs font-bold"
                    style={{ background: "rgba(251, 191, 36, 0.18)", color: "#fcd34d" }}
                  >
                    {todayNotifications.length}
                  </span>
                </p>
                <Link
                  href="/workspace?tab=calendar"
                  className="text-xs font-semibold inline-flex items-center gap-1 hover:underline"
                  style={{ color: "#c4b5fd" }}
                >
                  Xem toàn bộ lịch <ArrowRight size={13} />
                </Link>
              </div>
              <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
                {todayNotifications.map((n) => {
                  const isWarn = n.level === "warning";
                  const TypeIcon =
                    n.type === "ai_plan"
                      ? CalendarClock
                      : n.type === "flashcards"
                        ? Brain
                        : n.type === "deadline"
                          ? Map
                          : Target;
                  const accent =
                    n.type === "ai_plan"
                      ? "#60a5fa"
                      : n.type === "flashcards"
                        ? "#c084fc"
                        : n.type === "deadline"
                          ? "#f472b6"
                          : "#4ade80";
                  return (
                    <button
                      key={n.id}
                      type="button"
                      onClick={() => handleOpenNotification(n)}
                      className="group text-left p-3.5 rounded-2xl flex items-start gap-3 transition hover:brightness-115 cursor-pointer"
                      style={{
                        background: isWarn ? "rgba(251, 191, 36, 0.08)" : "rgba(20, 20, 58, 0.7)",
                        border: isWarn
                          ? "1px solid rgba(251, 191, 36, 0.35)"
                          : "1px solid var(--border-subtle)",
                      }}
                    >
                      <span
                        className="w-9 h-9 rounded-xl flex items-center justify-center flex-shrink-0 mt-0.5"
                        style={{ background: `${accent}22`, border: `1px solid ${accent}44` }}
                      >
                        <TypeIcon size={16} style={{ color: accent }} />
                      </span>
                      <div className="flex-1 min-w-0">
                        <div className="flex flex-wrap items-center gap-1.5 mb-0.5">
                          {n.workspace_name && (
                            <span
                              className="text-[10px] font-semibold px-2 py-0.5 rounded-full truncate max-w-[180px]"
                              style={{ background: "rgba(109,94,252,0.22)", color: "#c4b5fd" }}
                            >
                              {n.workspace_name}
                            </span>
                          )}
                          <span
                            className="text-[10px] font-medium px-1.5 py-0.5 rounded-full"
                            style={{
                              background: isWarn ? "rgba(251,191,36,0.18)" : "rgba(96,165,250,0.16)",
                              color: isWarn ? "#fcd34d" : "#93c5fd",
                            }}
                          >
                            {n.type === "ai_plan"
                              ? "Lịch học AI"
                              : n.type === "flashcards"
                                ? "Ôn Flashcards"
                                : n.type === "deadline"
                                  ? "Hạn lộ trình"
                                  : "Mục tiêu"}
                          </span>
                        </div>
                        <p
                          className="text-sm font-semibold leading-snug group-hover:underline"
                          style={{ color: "var(--text-primary)" }}
                        >
                          {n.title}
                        </p>
                        <p className="text-xs mt-0.5 leading-relaxed line-clamp-2" style={{ color: "var(--text-secondary)" }}>
                          {n.body}
                        </p>
                      </div>
                      <ArrowRight
                        size={15}
                        className="flex-shrink-0 mt-1 transition-transform group-hover:translate-x-0.5"
                        style={{ color: "#c4b5fd" }}
                      />
                    </button>
                  );
                })}
              </div>
            </section>
          )}

          {/* ─── Bắt đầu trò chuyện nhanh với AI Agent ─── */}
          <section className="card-night p-4 sm:p-6">
            <p className="flex items-center gap-2 text-base font-semibold mb-4" style={{ color: "var(--text-primary)" }}>
              <Sparkles size={17} style={{ color: "#c4b5fd" }} />
              Hỏi nhanh Moon AI Agent
            </p>
            <form
              onSubmit={(e) => {
                e.preventDefault();
                handleStart();
              }}
              className="flex items-center gap-2.5 sm:gap-3 px-3 sm:px-4 py-2.5 sm:py-3 rounded-2xl"
              style={{ background: "rgba(8,8,24,0.7)", border: "1px solid var(--border-default)" }}
            >
              <input
                value={prompt}
                onChange={(e) => setPrompt(e.target.value)}
                placeholder="Chọn Không gian học tập bên dưới để hỏi Moon AI..."
                className="flex-1 min-w-0 bg-transparent text-base sm:text-sm focus:outline-none"
                style={{ color: "var(--text-primary)" }}
              />
              <button
                type="submit"
                className="w-11 h-11 sm:w-10 sm:h-10 rounded-xl flex items-center justify-center text-white transition hover:brightness-110 cursor-pointer flex-shrink-0"
                style={{ background: "linear-gradient(135deg, var(--accent-from), var(--accent-to))" }}
              >
                <Send size={16} />
              </button>
            </form>
            <div className="flex flex-wrap gap-2.5 mt-4">
              {SUGGESTIONS.map((s) => (
                <button
                  key={s}
                  type="button"
                  onClick={() => setPrompt(s)}
                  className="px-4 py-2 rounded-full text-sm transition hover:brightness-125 cursor-pointer"
                  style={{
                    background: "rgba(109,94,252,0.12)",
                    border: "1px solid var(--border-default)",
                    color: "var(--text-primary)",
                  }}
                >
                  {s}
                </button>
              ))}
            </div>
          </section>

          {/* ─── Tính năng bên trong Không gian học tập (thông báo nếu chưa vào không gian) ─── */}
          <section>
            <p className="flex items-center gap-2 text-base font-semibold mb-4" style={{ color: "var(--text-primary)" }}>
              <Sparkles size={16} style={{ color: "#c4b5fd" }} />
              Tính năng trong mỗi Không gian học tập
            </p>
            <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
              {FEATURES.map((f) => {
                const Icon = f.icon;
                return (
                  <button
                    key={f.title}
                    type="button"
                    onClick={() => void openWorkspaceTool(f.slug, f.title)}
                    className="card-night card-night-hover p-5 text-left cursor-pointer"
                  >
                    <div
                      className="w-10 h-10 rounded-xl flex items-center justify-center mb-3.5"
                      style={{ background: `${f.color}22`, border: `1px solid ${f.color}55` }}
                    >
                      <Icon size={19} style={{ color: f.color }} />
                    </div>
                    <p className="font-semibold text-base" style={{ color: "var(--text-primary)" }}>
                      {f.title}
                    </p>
                    <p className="text-xs mt-1.5 leading-relaxed" style={{ color: "var(--text-secondary)" }}>
                      {f.desc}
                    </p>
                  </button>
                );
              })}
            </div>
          </section>

          {/* ─── Các Không gian học tập của bạn (gọn gàng, tóm tắt đủ thông tin cơ bản) ─── */}
          <section ref={workspacesSectionRef}>
            <div className="flex flex-wrap items-center justify-between gap-3 mb-4">
              <div>
                <p className="flex items-center gap-2 text-base font-semibold" style={{ color: "var(--text-primary)" }}>
                  <FolderKanban size={17} style={{ color: "#c4b5fd" }} />
                  Các không gian học tập của bạn ({filteredWorkspaces.length})
                </p>
                <p className="text-xs mt-1" style={{ color: "var(--text-secondary)" }}>
                  Chọn một không gian để vào học với kho tài liệu, cuộc trò chuyện, Quiz, Flashcards và thống kê riêng.
                </p>
              </div>
              <Link
                href="/workspaces"
                className="inline-flex items-center gap-2 px-4 py-2 rounded-xl text-sm font-semibold text-white hover:brightness-110 transition flex-shrink-0"
                style={{
                  background: "linear-gradient(135deg, var(--accent-from), var(--accent-to))",
                  boxShadow: "0 6px 20px rgba(109,94,252,0.35)",
                }}
              >
                <Plus size={16} /> Quản lý / Tạo mới
              </Link>
            </div>

            {isLoading ? (
              <div className="flex justify-center py-8">
                <Loader2 size={22} className="animate-spin" style={{ color: "#c4b5fd" }} />
              </div>
            ) : filteredWorkspaces.length === 0 ? (
              <div
                className="rounded-2xl py-12 px-6 text-center space-y-3"
                style={{ background: "rgba(13,13,38,0.6)", border: "1px dashed var(--border-strong)" }}
              >
                <FolderKanban size={32} className="mx-auto" style={{ color: "#c4b5fd" }} />
                <p className="text-base font-semibold" style={{ color: "var(--text-primary)" }}>
                  {query ? "Không tìm thấy không gian học tập phù hợp" : "Bạn chưa có không gian học tập nào"}
                </p>
                <p className="text-xs max-w-md mx-auto" style={{ color: "var(--text-secondary)" }}>
                  Tạo một không gian cho từng môn học hoặc mục tiêu ôn thi để AI phân loại tài liệu và đồng hành chính xác hơn.
                </p>
                {!query && (
                  <Link
                    href="/workspaces"
                    className="inline-flex items-center gap-1.5 px-5 py-2.5 rounded-xl text-sm font-semibold text-white"
                    style={{ background: "linear-gradient(135deg, var(--accent-from), var(--accent-to))" }}
                  >
                    <Plus size={15} />
                    Tạo không gian học tập đầu tiên
                  </Link>
                )}
              </div>
            ) : (
              <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-4">
                {filteredWorkspaces.map((ws) => (
                  <Link
                    key={ws.id}
                    href={`/workspaces/${ws.id}`}
                    onClick={() => setActiveWorkspaceId(ws.id)}
                    className="group card-night card-night-hover p-5 flex flex-col justify-between gap-4"
                    style={
                      ws.id === activeWorkspaceId
                        ? { borderColor: "rgba(74, 222, 128, 0.55)" }
                        : undefined
                    }
                  >
                    <div className="space-y-2">
                      <div className="flex items-start justify-between gap-2">
                        <div className="flex items-center gap-2.5 min-w-0">
                          <span
                            className="w-9 h-9 rounded-xl flex items-center justify-center flex-shrink-0"
                            style={{
                              background: "rgba(109,94,252,0.20)",
                              border: "1px solid rgba(167,139,250,0.38)",
                            }}
                          >
                            <FolderKanban size={17} style={{ color: "#c4b5fd" }} />
                          </span>
                          <div className="min-w-0">
                            <h3
                              className="text-sm font-bold truncate group-hover:underline"
                              style={{ color: "var(--text-primary)" }}
                              title={ws.name}
                            >
                              {ws.name}
                            </h3>
                            {ws.subject && (
                              <p
                                className="text-[11px] truncate inline-flex items-center gap-1"
                                style={{ color: "#c4b5fd" }}
                              >
                                <BookOpen size={10} />
                                {ws.subject}
                              </p>
                            )}
                          </div>
                        </div>
                        <ArrowRight
                          size={15}
                          className="flex-shrink-0 mt-1 transition-transform group-hover:translate-x-0.5"
                          style={{ color: "#c4b5fd" }}
                        />
                      </div>

                      {ws.learning_goal ? (
                        <p
                          className="text-xs line-clamp-2 flex items-start gap-1.5"
                          style={{ color: "var(--text-secondary)" }}
                        >
                          <Target size={12} className="mt-0.5 flex-shrink-0" style={{ color: "#f0abfc" }} />
                          <span>{ws.learning_goal}</span>
                        </p>
                      ) : ws.description ? (
                        <p className="text-xs line-clamp-2" style={{ color: "var(--text-secondary)" }}>
                          {ws.description}
                        </p>
                      ) : null}
                    </div>

                    {/* Tóm tắt gọn 4 chỉ số cơ bản bên trong Không gian học tập */}
                    <div
                      className="grid grid-cols-2 gap-x-3 gap-y-1.5 pt-3 text-xs"
                      style={{
                        borderTop: "1px solid var(--border-subtle)",
                        color: "var(--text-secondary)",
                      }}
                    >
                      <span className="inline-flex items-center gap-1.5">
                        <FileText size={12} style={{ color: "#8b9cff" }} />
                        {ws.document_count} tài liệu
                      </span>
                      <span className="inline-flex items-center gap-1.5">
                        <MessageSquare size={12} style={{ color: "#5eead4" }} />
                        {ws.conversation_count} đoạn chat
                      </span>
                      <span className="inline-flex items-center gap-1.5">
                        <FileQuestion size={12} style={{ color: "#fbbf24" }} />
                        {ws.quiz_count} quiz
                      </span>
                      <span className="inline-flex items-center gap-1.5">
                        <Brain size={12} style={{ color: "#c084fc" }} />
                        {ws.flashcard_set_count} flashcard
                      </span>
                    </div>
                  </Link>
                ))}
              </div>
            )}
          </section>
        </div>
      </main>
    </div>
  );
}
