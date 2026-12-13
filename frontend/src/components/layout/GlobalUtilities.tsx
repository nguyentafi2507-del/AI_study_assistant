"use client";

import { useEffect, useRef, useState } from "react";
import { createPortal } from "react-dom";
import Link from "next/link";
import { useRouter } from "next/navigation";
import {
  Bell,
  Bookmark,
  Brain,
  FileQuestion,
  FileText,
  Loader2,
  Map,
  MessageSquare,
  Search,
  X,
} from "lucide-react";
import { useGlobalSearch, useNotifications } from "@/hooks/useWorkspace";
import { useChatStore } from "@/store/chatStore";
import { useWorkspaceStore } from "@/store/workspaceStore";

/** Nút & Modal Tìm kiếm toàn cục (Ctrl + K): tìm Tài liệu, Hội thoại, Quiz, Flashcards, Lộ trình, Bookmarks. */
export function GlobalSearchButton() {
  const router = useRouter();
  const [open, setOpen] = useState(false);
  const [mounted, setMounted] = useState(false);
  const [q, setQ] = useState("");
  const [debouncedQ, setDebouncedQ] = useState("");
  const inputRef = useRef<HTMLInputElement>(null);
  const conversations = useChatStore((s) => s.conversations);

  useEffect(() => {
    setMounted(true);
  }, []);

  useEffect(() => {
    const timer = setTimeout(() => setDebouncedQ(q.trim()), 250);
    return () => clearTimeout(timer);
  }, [q]);

  const { data, isFetching } = useGlobalSearch(debouncedQ);

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "k") {
        e.preventDefault();
        setOpen(true);
      } else if (e.key === "Escape") {
        setOpen(false);
      }
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, []);

  useEffect(() => {
    if (open) setTimeout(() => inputRef.current?.focus(), 30);
  }, [open]);

  const matchedConvs = q.trim()
    ? conversations
        .filter((c) => c.title.toLowerCase().includes(q.trim().toLowerCase()))
        .slice(0, 6)
    : [];

  const go = (url: string) => {
    setOpen(false);
    setQ("");
    router.push(url);
  };

  return (
    <>
      <button
        type="button"
        onClick={() => setOpen(true)}
        title="Tìm kiếm toàn cục (Ctrl + K)"
        aria-label="Tìm kiếm toàn cục"
        className="inline-flex items-center justify-center gap-2 w-10 h-10 md:w-auto md:px-3 rounded-xl text-xs transition hover:brightness-125 cursor-pointer flex-shrink-0"
        style={{
          background: "rgba(13, 13, 38, 0.8)",
          border: "1px solid var(--border-default)",
          color: "var(--text-secondary)",
        }}
      >
        <Search size={15} style={{ color: "#c4b5fd" }} />
        <span className="hidden md:inline">Tìm kiếm...</span>
        <kbd
          className="hidden md:inline px-1.5 py-0.5 rounded text-[10px]"
          style={{ background: "var(--bg-elevated)", color: "var(--text-muted)" }}
        >
          Ctrl K
        </kbd>
      </button>

      {open &&
        mounted &&
        createPortal(
          <div
            className="fixed inset-0 z-[9990] flex items-stretch sm:items-start justify-center sm:pt-20 sm:px-4"
            style={{ background: "rgba(4, 3, 18, 0.86)", backdropFilter: "blur(6px)" }}
            onClick={() => setOpen(false)}
          >
            <div
              className="card-night w-full h-dvh sm:h-auto sm:max-w-2xl rounded-none sm:rounded-2xl flex flex-col overflow-hidden animate-fade-in safe-top safe-bottom"
              onClick={(e) => e.stopPropagation()}
            >
            <div
              className="flex items-center gap-3 px-4 py-3.5"
              style={{ borderBottom: "1px solid var(--border-default)" }}
            >
              <Search size={18} style={{ color: "#c4b5fd" }} />
              <input
                ref={inputRef}
                value={q}
                onChange={(e) => setQ(e.target.value)}
                placeholder="Tìm tài liệu, cuộc trò chuyện, quiz, flashcard..."
                className="flex-1 bg-transparent text-base sm:text-sm focus:outline-none min-w-0"
                style={{ color: "var(--text-primary)" }}
              />
              {isFetching && <Loader2 size={15} className="animate-spin" style={{ color: "#c4b5fd" }} />}
              <button
                type="button"
                onClick={() => setOpen(false)}
                aria-label="Đóng tìm kiếm"
                className="p-2 rounded-lg hover:bg-white/10 min-w-[40px] min-h-[40px] flex items-center justify-center cursor-pointer"
                style={{ color: "var(--text-secondary)" }}
              >
                <X size={18} />
              </button>
            </div>

            <div className="flex-1 sm:max-h-[60vh] overflow-y-auto p-3 space-y-4">
              {!q.trim() ? (
                <p className="text-center text-xs py-8" style={{ color: "var(--text-muted)" }}>
                  Nhập từ khóa để tìm kiếm trên toàn bộ không gian học tập Moon
                </p>
              ) : (
                <>
                  {matchedConvs.length > 0 && (
                    <div>
                      <p className="text-[11px] uppercase tracking-widest px-2 mb-1.5" style={{ color: "var(--text-muted)" }}>
                        Cuộc trò chuyện
                      </p>
                      {matchedConvs.map((c) => (
                        <button
                          key={c.id}
                          type="button"
                          onClick={() => go(`/chat/${c.id}`)}
                          className="w-full flex items-center gap-2.5 px-3 py-2 rounded-xl text-left text-sm hover:bg-white/5"
                          style={{ color: "var(--text-primary)" }}
                        >
                          <MessageSquare size={15} color="#c4b5fd" />
                          <span className="truncate">{c.title}</span>
                        </button>
                      ))}
                    </div>
                  )}

                  {data?.documents?.length > 0 && (
                    <div>
                      <p className="text-[11px] uppercase tracking-widest px-2 mb-1.5" style={{ color: "var(--text-muted)" }}>
                        Tài liệu
                      </p>
                      {data.documents.map((d: any) => (
                        <button
                          key={d.id}
                          type="button"
                          onClick={() => go(d.url)}
                          className="w-full flex items-center gap-2.5 px-3 py-2 rounded-xl text-left text-sm hover:bg-white/5"
                          style={{ color: "var(--text-primary)" }}
                        >
                          <FileText size={15} color="#8b9cff" />
                          <span className="truncate">{d.title}</span>
                        </button>
                      ))}
                    </div>
                  )}

                  {data?.quizzes?.length > 0 && (
                    <div>
                      <p className="text-[11px] uppercase tracking-widest px-2 mb-1.5" style={{ color: "var(--text-muted)" }}>
                        Quiz
                      </p>
                      {data.quizzes.map((x: any) => (
                        <button
                          key={x.id}
                          type="button"
                          onClick={() => go(x.url)}
                          className="w-full flex items-center gap-2.5 px-3 py-2 rounded-xl text-left text-sm hover:bg-white/5"
                          style={{ color: "var(--text-primary)" }}
                        >
                          <FileQuestion size={15} color="#fbbf24" />
                          <span className="truncate flex-1">{x.title}</span>
                          {x.workspace_name && (
                            <span className="text-[10px] px-2 py-0.5 rounded-full flex-shrink-0" style={{ background: "rgba(255,255,255,0.06)", color: "var(--text-muted)" }}>
                              {x.workspace_name}
                            </span>
                          )}
                        </button>
                      ))}
                    </div>
                  )}

                  {data?.flashcards?.length > 0 && (
                    <div>
                      <p className="text-[11px] uppercase tracking-widest px-2 mb-1.5" style={{ color: "var(--text-muted)" }}>
                        Flashcards
                      </p>
                      {data.flashcards.map((x: any) => (
                        <button
                          key={x.id}
                          type="button"
                          onClick={() => go(x.url)}
                          className="w-full flex items-center gap-2.5 px-3 py-2 rounded-xl text-left text-sm hover:bg-white/5"
                          style={{ color: "var(--text-primary)" }}
                        >
                          <Brain size={15} color="#4ade80" />
                          <span className="truncate flex-1">{x.title}</span>
                          {x.workspace_name && (
                            <span className="text-[10px] px-2 py-0.5 rounded-full flex-shrink-0" style={{ background: "rgba(255,255,255,0.06)", color: "var(--text-muted)" }}>
                              {x.workspace_name}
                            </span>
                          )}
                        </button>
                      ))}
                    </div>
                  )}

                  {data?.learning_paths?.length > 0 && (
                    <div>
                      <p className="text-[11px] uppercase tracking-widest px-2 mb-1.5" style={{ color: "var(--text-muted)" }}>
                        Lộ trình học
                      </p>
                      {data.learning_paths.map((x: any) => (
                        <button
                          key={x.id}
                          type="button"
                          onClick={() => go(x.url)}
                          className="w-full flex items-center gap-2.5 px-3 py-2 rounded-xl text-left text-sm hover:bg-white/5"
                          style={{ color: "var(--text-primary)" }}
                        >
                          <Map size={15} color="#60a5fa" />
                          <span className="truncate flex-1">{x.title}</span>
                          {x.workspace_name && (
                            <span className="text-[10px] px-2 py-0.5 rounded-full flex-shrink-0" style={{ background: "rgba(255,255,255,0.06)", color: "var(--text-muted)" }}>
                              {x.workspace_name}
                            </span>
                          )}
                        </button>
                      ))}
                    </div>
                  )}

                  {data?.bookmarks?.length > 0 && (
                    <div>
                      <p className="text-[11px] uppercase tracking-widest px-2 mb-1.5" style={{ color: "var(--text-muted)" }}>
                        Đánh dấu (Bookmarks)
                      </p>
                      {data.bookmarks.map((b: any) => (
                        <button
                          key={b.id}
                          type="button"
                          onClick={() => go(b.url)}
                          className="w-full flex items-center gap-2.5 px-3 py-2 rounded-xl text-left text-sm hover:bg-white/5"
                          style={{ color: "var(--text-primary)" }}
                        >
                          <Bookmark size={15} color="#f0abfc" />
                          <span className="truncate">{b.title}</span>
                        </button>
                      ))}
                    </div>
                  )}

                  {!isFetching &&
                    matchedConvs.length === 0 &&
                    (data?.documents?.length ?? 0) === 0 &&
                    (data?.quizzes?.length ?? 0) === 0 &&
                    (data?.flashcards?.length ?? 0) === 0 &&
                    (data?.learning_paths?.length ?? 0) === 0 &&
                    (data?.bookmarks?.length ?? 0) === 0 && (
                      <p className="text-center text-xs py-8" style={{ color: "var(--text-muted)" }}>
                        Không tìm thấy kết quả nào cho &quot;{q}&quot;
                      </p>
                    )}
                </>
              )}
            </div>
          </div>
        </div>,
          document.body
        )}
    </>
  );
}

/** Chuông Trung tâm Thông báo (Notification Center). */
const DISMISSED_NOTIFS_KEY = "moon-dismissed-notifications";

export function NotificationBell() {
  const [open, setOpen] = useState(false);
  const [mounted, setMounted] = useState(false);
  const [dismissedIds, setDismissedIds] = useState<string[]>(() => {
    if (typeof window === "undefined") return [];
    try {
      const raw = localStorage.getItem(DISMISSED_NOTIFS_KEY);
      return raw ? (JSON.parse(raw) as string[]) : [];
    } catch {
      return [];
    }
  });
  const wrapRef = useRef<HTMLDivElement>(null);
  const panelRef = useRef<HTMLDivElement>(null);
  const { data } = useNotifications();

  useEffect(() => {
    setMounted(true);
  }, []);

  const visibleItems = (data?.items ?? []).filter((n) => !dismissedIds.includes(n.id));
  const count = visibleItems.length;

  const dismissOne = (id: string) => {
    setDismissedIds((prev) => {
      const next = Array.from(new Set([...prev, id])).slice(-100);
      try {
        localStorage.setItem(DISMISSED_NOTIFS_KEY, JSON.stringify(next));
      } catch {}
      return next;
    });
  };

  const dismissAll = () => {
    const allIds = visibleItems.map((n) => n.id);
    if (!allIds.length) return;
    setDismissedIds((prev) => {
      const next = Array.from(new Set([...prev, ...allIds])).slice(-100);
      try {
        localStorage.setItem(DISMISSED_NOTIFS_KEY, JSON.stringify(next));
      } catch {}
      return next;
    });
  };

  useEffect(() => {
    if (!open) return;
    const onOutside = (e: MouseEvent) => {
      const target = e.target as Node;
      if (
        wrapRef.current &&
        !wrapRef.current.contains(target) &&
        (!panelRef.current || !panelRef.current.contains(target))
      ) {
        setOpen(false);
      }
    };
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") setOpen(false);
    };
    document.addEventListener("mousedown", onOutside);
    window.addEventListener("keydown", onKey);
    return () => {
      document.removeEventListener("mousedown", onOutside);
      window.removeEventListener("keydown", onKey);
    };
  }, [open]);

  return (
    <div ref={wrapRef} className="relative">
      <button
        type="button"
        onClick={() => setOpen((v) => !v)}
        title="Trung tâm thông báo"
        aria-label="Trung tâm thông báo"
        className="relative flex items-center justify-center w-10 h-10 rounded-xl transition hover:bg-white/10 cursor-pointer"
        style={{
          background: "rgba(13, 13, 38, 0.8)",
          border: "1px solid var(--border-default)",
          color: "var(--text-primary)",
        }}
      >
        <Bell size={16} />
        {count > 0 && (
          <span
            className="absolute -top-1 -right-1 min-w-[18px] h-[18px] px-1 rounded-full text-[10px] font-bold flex items-center justify-center text-white"
            style={{ background: "linear-gradient(135deg, #f43f5e, #ec4899)" }}
          >
            {count}
          </span>
        )}
      </button>

      {open &&
        mounted &&
        createPortal(
          <>
            <div
              className="fixed inset-0 z-[9989]"
              style={{ background: "rgba(4, 3, 18, 0.35)" }}
              onClick={() => setOpen(false)}
            />
            <div
              ref={panelRef}
              className="fixed right-3 sm:right-6 top-[calc(3.75rem+env(safe-area-inset-top))] w-[min(21rem,calc(100vw-1.5rem))] p-3.5 rounded-2xl z-[9990] animate-fade-in"
              style={{
                background: "#0e0e2c",
                border: "1px solid rgba(167, 139, 250, 0.42)",
                boxShadow: "0 20px 55px rgba(0, 0, 0, 0.8)",
              }}
            >
          <div className="flex items-center justify-between gap-2 px-1 mb-2">
            <p className="text-xs font-semibold uppercase tracking-widest" style={{ color: "#c4b5fd" }}>
              Thông báo học tập ({count})
            </p>
            <div className="flex items-center gap-1">
              {count > 0 && (
                <button
                  type="button"
                  onClick={dismissAll}
                  className="text-[11px] px-2.5 py-1 rounded-lg hover:bg-white/10 transition cursor-pointer"
                  style={{ color: "var(--text-muted)" }}
                  title="Tắt tất cả thông báo hiện tại"
                >
                  Tắt tất cả
                </button>
              )}
              <button
                type="button"
                onClick={() => setOpen(false)}
                title="Đóng bảng thông báo"
                className="w-8 h-8 flex items-center justify-center rounded-lg hover:bg-white/10 transition cursor-pointer"
                style={{ color: "var(--text-secondary)" }}
              >
                <X size={14} />
              </button>
            </div>
          </div>
          {count === 0 ? (
            <p className="text-xs px-2 py-4 text-center" style={{ color: "var(--text-secondary)" }}>
              Mọi thứ đều ổn! Chưa có thông báo mới.
            </p>
          ) : (
            <div className="space-y-1.5 max-h-[60dvh] sm:max-h-72 overflow-y-auto">
              {visibleItems.map((n) => (
                <div
                  key={n.id}
                  className="relative group rounded-xl transition hover:bg-white/5"
                  style={{
                    background: "rgba(20, 20, 58, 0.6)",
                    border: "1px solid var(--border-subtle)",
                  }}
                >
                  <Link
                    href={n.url}
                    onClick={() => {
                      if (n.workspace_id) {
                        useWorkspaceStore.getState().setActiveWorkspaceId(n.workspace_id);
                      }
                      setOpen(false);
                    }}
                    className="block pl-3 pr-8 py-2.5"
                  >
                    {n.workspace_name && (
                      <span
                        className="inline-block text-[10px] font-medium px-1.5 py-0.5 rounded mb-1"
                        style={{ background: "rgba(109,94,252,0.22)", color: "#c4b5fd" }}
                      >
                        {n.workspace_name}
                      </span>
                    )}
                    <p className="text-xs font-semibold" style={{ color: "var(--text-primary)" }}>
                      {n.title}
                    </p>
                    <p className="text-[11px] mt-0.5 leading-relaxed" style={{ color: "var(--text-secondary)" }}>
                      {n.body}
                    </p>
                  </Link>
                  <button
                    type="button"
                    onClick={(e) => {
                      e.stopPropagation();
                      dismissOne(n.id);
                    }}
                    title="Tắt thông báo này"
                    className="absolute top-2 right-2 p-1 rounded-md opacity-70 hover:opacity-100 hover:bg-white/10 transition cursor-pointer"
                    style={{ color: "var(--text-muted)" }}
                  >
                    <X size={12} />
                  </button>
                </div>
              ))}
            </div>
          )}
          <div className="mt-2.5 pt-2" style={{ borderTop: "1px solid var(--border-subtle)" }}>
            <Link
              href="/workspace?tab=calendar"
              onClick={() => setOpen(false)}
              className="block text-center text-xs font-semibold py-1.5 rounded-lg hover:bg-white/5 transition"
              style={{ color: "#c4b5fd" }}
            >
              Xem toàn bộ trên Lịch học tập →
            </Link>
          </div>
            </div>
          </>,
          document.body
        )}
    </div>
  );
}
