"use client";

import { useEffect, useMemo, useRef, useState } from "react";
import { useRouter } from "next/navigation";
import {
  Brain,
  FileQuestion,
  FileText,
  Loader2,
  Map,
  MessageSquare,
  Plus,
  Search,
  Send,
  Sparkles,
  Trash2,
  type LucideIcon,
} from "lucide-react";
import { MoonLogo } from "@/components/brand/MoonLogo";
import { Sidebar } from "@/components/layout/Sidebar";
import { useAuth } from "@/hooks/useAuth";
import { useChat } from "@/hooks/useChat";
import { useDocuments } from "@/hooks/useDocuments";
import { getLastActivity, getLastMessage } from "@/store/chatStore";
import { truncate } from "@/lib/utils";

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
    desc: "Upload PDF, Word, ảnh... và hỏi đáp trực tiếp với tài liệu của bạn.",
    icon: FileText,
    color: "#8b9cff",
  },
  {
    slug: "quiz",
    title: "Làm Quiz",
    desc: "Kiểm tra kiến thức, nhận phản hồi và lời giải ngay.",
    icon: FileQuestion,
    color: "#5eead4",
  },
  {
    slug: "flashcards",
    title: "Flashcards",
    desc: "Học hiệu quả với thẻ ghi nhớ và lặp lại ngắt quãng.",
    icon: Brain,
    color: "#c084fc",
  },
  {
    slug: "learning-path",
    title: "Lộ trình học",
    desc: "Cá nhân hóa lộ trình từng chặng theo mục tiêu của bạn.",
    icon: Map,
    color: "#f0abfc",
  },
];

export default function ChatListPage() {
  const router = useRouter();
  const { user } = useAuth();
  const { conversations, setActiveConversation, createConversation, deleteConversation, sendMessage } =
    useChat();
  const { data: allDocs = [], isLoading } = useDocuments();

  const [query, setQuery] = useState("");
  const [prompt, setPrompt] = useState("");
  const searchRef = useRef<HTMLInputElement>(null);

  // Đang ở trang chủ thì chưa chọn cuộc trò chuyện nào
  useEffect(() => {
    setActiveConversation(null);
  }, [setActiveConversation]);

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

  const sorted = useMemo(
    () => [...conversations].sort((a, b) => getLastActivity(b).localeCompare(getLastActivity(a))),
    [conversations]
  );

  const filtered = useMemo(() => {
    const q = query.trim().toLowerCase();
    if (!q) return sorted;
    return sorted.filter((c) => c.title.toLowerCase().includes(q));
  }, [sorted, query]);

  const countDocs = (id: string) => allDocs.filter((d) => d.conversation_id === id).length;

  const handleNew = () => {
    const conv = createConversation();
    router.push(`/chat/${conv.id}`);
  };

  // Bắt đầu cuộc trò chuyện mới với câu hỏi đã nhập, chuyển sang khung chat để xem Agent làm việc
  const handleStart = () => {
    const text = prompt.trim();
    if (!text) return;
    const conv = createConversation();
    sendMessage(text);
    setPrompt("");
    router.push(`/chat/${conv.id}`);
  };

  const openFeature = (slug: string) => {
    const target = sorted[0] ?? createConversation();
    router.push(slug ? `/chat/${target.id}/${slug}` : `/chat/${target.id}`);
  };

  const handleDelete = async (id: string) => {
    const n = countDocs(id);
    const msg =
      n > 0
        ? `Xóa cuộc trò chuyện này cùng ${n} tài liệu, quiz, flashcard và roadmap của nó?`
        : "Xóa cuộc trò chuyện này?";
    if (!window.confirm(msg)) return;
    await deleteConversation(id);
  };

  const displayName = user?.full_name ?? "bạn";

  return (
    <div className="h-full flex night-sky">
      <Sidebar variant="home" />

      <main className="flex-1 overflow-y-auto">
        {/* ─── Thanh trên cùng: tìm kiếm + người dùng ─── */}
        <header className="flex items-center gap-4 px-8 py-4 sticky top-0 z-10"
          style={{ background: "rgba(8,8,24,0.72)", backdropFilter: "blur(12px)" }}
        >
          <div
            className="flex items-center gap-3 flex-1 max-w-xl px-4 py-2.5 rounded-xl"
            style={{ background: "var(--bg-secondary)", border: "1px solid var(--border-default)" }}
          >
            <Search size={16} style={{ color: "var(--text-secondary)" }} />
            <input
              ref={searchRef}
              value={query}
              onChange={(e) => setQuery(e.target.value)}
              placeholder="Tìm kiếm cuộc trò chuyện... (Ctrl + K)"
              className="flex-1 bg-transparent text-sm focus:outline-none"
              style={{ color: "var(--text-primary)" }}
            />
          </div>
          <div className="ml-auto flex items-center gap-3">
            <div className="text-right hidden sm:block">
              <p className="text-sm font-semibold" style={{ color: "var(--text-primary)" }}>
                {user?.full_name ?? "Người dùng"}
              </p>
              <p className="text-xs" style={{ color: "var(--text-secondary)" }}>
                {user?.email ?? ""}
              </p>
            </div>
            <div
              className="w-10 h-10 rounded-full flex items-center justify-center text-white font-bold"
              style={{ background: "linear-gradient(135deg, var(--accent-from), var(--accent-to))" }}
            >
              {user?.full_name?.[0]?.toUpperCase() ?? "U"}
            </div>
          </div>
        </header>

        <div className="max-w-6xl mx-auto px-8 pb-12 space-y-8">
          {/* ─── Hero chào mừng ─── */}
          <section
            className="relative overflow-hidden rounded-3xl px-8 py-8 md:px-10"
            style={{
              background:
                "radial-gradient(420px 260px at 88% 40%, rgba(160,107,255,0.30), transparent 70%), linear-gradient(135deg, rgba(28,27,74,0.75), rgba(13,13,38,0.9))",
              border: "1px solid var(--border-default)",
            }}
          >
            <div className="relative z-10 max-w-xl">
              <h1 className="text-3xl md:text-4xl font-bold leading-tight" style={{ color: "var(--text-primary)" }}>
                Chào bạn, <span className="gradient-text">{displayName}</span>! 👋
              </h1>
              <p className="mt-2 text-lg md:text-xl font-medium" style={{ color: "var(--text-primary)" }}>
                Sẵn sàng khám phá tri thức cùng Moon chưa?
              </p>
              <p className="mt-2 text-sm italic" style={{ color: "var(--text-secondary)" }}>
                Học thông minh hơn. Tiến bộ nhanh hơn. Cùng AI đồng hành trên hành trình tri thức của bạn!
              </p>
            </div>
            <div className="hidden md:block absolute right-10 top-1/2 -translate-y-1/2 animate-floaty">
              <MoonLogo size={150} />
            </div>
          </section>

          {/* ─── Bắt đầu trò chuyện với AI Agent ─── */}
          <section className="card-night p-6">
            <p className="flex items-center gap-2 text-base font-semibold mb-4" style={{ color: "var(--text-primary)" }}>
              <Sparkles size={17} style={{ color: "#c4b5fd" }} />
              Bắt đầu trò chuyện với AI Agent
            </p>
            <form
              onSubmit={(e) => {
                e.preventDefault();
                handleStart();
              }}
              className="flex items-center gap-3 px-4 py-3 rounded-2xl"
              style={{ background: "var(--bg-secondary)", border: "1px solid var(--border-default)" }}
            >
              <Sparkles size={16} style={{ color: "var(--text-muted)" }} />
              <input
                id="home-agent-input"
                value={prompt}
                onChange={(e) => setPrompt(e.target.value)}
                placeholder="Hỏi bất kỳ điều gì về học tập, tài liệu, hoặc yêu cầu hỗ trợ..."
                className="flex-1 bg-transparent text-[15px] focus:outline-none"
                style={{ color: "var(--text-primary)" }}
              />
              <button
                type="submit"
                disabled={!prompt.trim()}
                title="Bắt đầu"
                className="flex items-center justify-center w-10 h-10 rounded-xl text-white transition disabled:opacity-40 hover:brightness-110"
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
                  className="px-4 py-2 rounded-full text-sm transition hover:brightness-125"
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

          {/* ─── Tính năng nổi bật ─── */}
          <section>
            <p className="flex items-center gap-2 text-base font-semibold mb-4" style={{ color: "var(--text-primary)" }}>
              <Sparkles size={16} style={{ color: "#c4b5fd" }} />
              Tính năng nổi bật
            </p>
            <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-5">
              {FEATURES.map((f) => {
                const Icon = f.icon;
                return (
                  <button
                    key={f.title}
                    type="button"
                    onClick={() => openFeature(f.slug)}
                    className="card-night card-night-hover p-5 text-left"
                  >
                    <div
                      className="w-11 h-11 rounded-xl flex items-center justify-center mb-4"
                      style={{ background: `${f.color}22`, border: `1px solid ${f.color}55` }}
                    >
                      <Icon size={20} style={{ color: f.color }} />
                    </div>
                    <p className="font-semibold text-base" style={{ color: "var(--text-primary)" }}>
                      {f.title}
                    </p>
                    <p className="text-sm mt-1.5 leading-relaxed" style={{ color: "var(--text-secondary)" }}>
                      {f.desc}
                    </p>
                  </button>
                );
              })}
            </div>
          </section>

          {/* ─── Danh sách cuộc trò chuyện ─── */}
          <section>
            <div className="flex items-center justify-between mb-4">
              <div>
                <p className="flex items-center gap-2 text-base font-semibold" style={{ color: "var(--text-primary)" }}>
                  <MessageSquare size={16} style={{ color: "#c4b5fd" }} />
                  Cuộc trò chuyện của bạn
                </p>
                <p className="text-sm mt-1" style={{ color: "var(--text-secondary)" }}>
                  Mỗi cuộc trò chuyện có kho tài liệu chung, nhiều đoạn chat, dùng chung cho Quiz, Flashcard, Lộ trình.
                </p>
              </div>
              <button
                id="new-chat-card-btn"
                onClick={handleNew}
                className="flex items-center gap-2 px-4 py-2.5 rounded-xl text-sm font-semibold text-white hover:brightness-110 transition flex-shrink-0"
                style={{
                  background: "linear-gradient(135deg, var(--accent-from), var(--accent-to))",
                  boxShadow: "0 6px 20px rgba(109,94,252,0.35)",
                }}
              >
                <Plus size={16} /> Cuộc trò chuyện mới
              </button>
            </div>

            {isLoading && conversations.length > 0 && (
              <div className="flex justify-center py-4">
                <Loader2 size={20} className="animate-spin-slow" style={{ color: "var(--text-secondary)" }} />
              </div>
            )}

            {filtered.length === 0 ? (
              <div
                className="rounded-2xl py-14 text-center"
                style={{ background: "rgba(13,13,38,0.6)", border: "1px dashed var(--border-strong)" }}
              >
                <MessageSquare size={32} className="mx-auto mb-3" style={{ color: "var(--text-secondary)" }} />
                <p className="text-base mb-4" style={{ color: "var(--text-primary)" }}>
                  {query ? "Không tìm thấy cuộc trò chuyện phù hợp" : "Bạn chưa có cuộc trò chuyện nào"}
                </p>
                {!query && (
                  <button
                    onClick={handleNew}
                    className="px-5 py-2.5 rounded-xl text-sm font-semibold"
                    style={{
                      background: "rgba(109,94,252,0.18)",
                      color: "var(--text-primary)",
                      border: "1px solid rgba(160,140,255,0.4)",
                    }}
                  >
                    Tạo cuộc trò chuyện đầu tiên
                  </button>
                )}
              </div>
            ) : (
              <div className="grid grid-cols-1 md:grid-cols-2 gap-5">
                {filtered.map((conv) => {
                  const last = getLastMessage(conv);
                  const docCount = countDocs(conv.id);
                  return (
                    <div
                      key={conv.id}
                      onClick={() => router.push(`/chat/${conv.id}`)}
                      className="group card-night card-night-hover relative p-5 cursor-pointer"
                    >
                      <div className="flex items-start gap-4">
                        <div
                          className="w-11 h-11 rounded-xl flex items-center justify-center flex-shrink-0"
                          style={{ background: "rgba(109,94,252,0.2)", border: "1px solid rgba(160,140,255,0.3)" }}
                        >
                          <MessageSquare size={19} style={{ color: "#c4b5fd" }} />
                        </div>
                        <div className="flex-1 min-w-0">
                          <p className="font-semibold text-lg truncate" style={{ color: "var(--text-primary)" }}>
                            {conv.title}
                          </p>
                          <p className="text-sm mt-1.5 line-clamp-2" style={{ color: "var(--text-secondary)" }}>
                            {last ? truncate(last.content, 100) : "Chưa có tin nhắn"}
                          </p>
                        </div>
                        <button
                          onClick={(e) => {
                            e.stopPropagation();
                            handleDelete(conv.id);
                          }}
                          title="Xóa cuộc trò chuyện"
                          className="opacity-0 group-hover:opacity-100 transition-opacity p-2 rounded-lg hover:bg-red-500/20"
                        >
                          <Trash2 size={16} style={{ color: "var(--error)" }} />
                        </button>
                      </div>

                      <div
                        className="flex items-center justify-between mt-5 pt-4 text-sm"
                        style={{ borderTop: "1px solid var(--border-subtle)", color: "var(--text-secondary)" }}
                      >
                        <span className="flex items-center gap-4">
                          <span className="flex items-center gap-1.5">
                            <FileText size={14} /> {docCount} tài liệu
                          </span>
                          <span className="flex items-center gap-1.5">
                            <MessageSquare size={14} /> {conv.sessions.length} đoạn chat
                          </span>
                        </span>
                        <span>{new Date(getLastActivity(conv)).toLocaleDateString("vi-VN")}</span>
                      </div>
                    </div>
                  );
                })}
              </div>
            )}
          </section>
        </div>
      </main>
    </div>
  );
}
