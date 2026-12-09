"use client";

import { useEffect, useRef, useState } from "react";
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

/** Nút & Modal Tìm kiếm toàn cục (Ctrl + K): tìm Tài liệu, Hội thoại, Quiz, Flashcards, Lộ trình, Bookmarks. */
export function GlobalSearchButton() {
  const router = useRouter();
  const [open, setOpen] = useState(false);
  const [q, setQ] = useState("");
  const [debouncedQ, setDebouncedQ] = useState("");
  const inputRef = useRef<HTMLInputElement>(null);
  const conversations = useChatStore((s) => s.conversations);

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
        className="inline-flex items-center gap-2 px-3 py-1.5 rounded-xl text-xs transition hover:brightness-125"
        style={{
          background: "rgba(13, 13, 38, 0.8)",
          border: "1px solid var(--border-default)",
          color: "var(--text-secondary)",
        }}
      >
        <Search size={14} style={{ color: "#c4b5fd" }} />
        <span className="hidden md:inline">Tìm kiếm...</span>
        <kbd
          className="hidden md:inline px-1.5 py-0.5 rounded text-[10px]"
          style={{ background: "var(--bg-elevated)", color: "var(--text-muted)" }}
        >
          Ctrl K
        </kbd>
      </button>

      {open && (
        <div
          className="fixed inset-0 z-50 flex items-start justify-center pt-20 px-4"
          style={{ background: "rgba(4, 3, 18, 0.78)", backdropFilter: "blur(6px)" }}
          onClick={() => setOpen(false)}
        >
          <div
            className="card-night w-full max-w-2xl overflow-hidden animate-fade-in"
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
                placeholder="Tìm tài liệu, cuộc trò chuyện, quiz, flashcard, lộ trình, bookmark..."
                className="flex-1 bg-transparent text-sm focus:outline-none"
                style={{ color: "var(--text-primary)" }}
              />
              {isFetching && <Loader2 size={15} className="animate-spin" style={{ color: "#c4b5fd" }} />}
              <button
                type="button"
                onClick={() => setOpen(false)}
                className="p-1 rounded-lg hover:bg-white/10"
                style={{ color: "var(--text-secondary)" }}
              >
                <X size={16} />
              </button>
            </div>

            <div className="max-h-[60vh] overflow-y-auto p-3 space-y-4">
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
                          <span className="truncate">{x.title}</span>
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
                          <span className="truncate">{x.title}</span>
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
                          <span className="truncate">{x.title}</span>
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
        </div>
      )}
    </>
  );
}

/** Chuông Trung tâm Thông báo (Notification Center). */
export function NotificationBell() {
  const [open, setOpen] = useState(false);
  const wrapRef = useRef<HTMLDivElement>(null);
  const { data } = useNotifications();
  const count = data?.unread_count ?? 0;

  useEffect(() => {
    if (!open) return;
    const onOutside = (e: MouseEvent) => {
      if (wrapRef.current && !wrapRef.current.contains(e.target as Node)) setOpen(false);
    };
    document.addEventListener("mousedown", onOutside);
    return () => document.removeEventListener("mousedown", onOutside);
  }, [open]);

  return (
    <div ref={wrapRef} className="relative">
      <button
        type="button"
        onClick={() => setOpen((v) => !v)}
        title="Trung tâm thông báo"
        className="relative flex items-center justify-center w-9 h-9 rounded-xl transition hover:bg-white/10"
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

      {open && (
        <div
          className="card-night absolute right-0 mt-2 w-80 p-3 z-40 animate-fade-in"
          style={{ borderColor: "var(--border-strong)" }}
        >
          <p className="text-xs font-semibold uppercase tracking-widest px-2 mb-2" style={{ color: "#c4b5fd" }}>
            Thông báo học tập ({count})
          </p>
          {count === 0 ? (
            <p className="text-xs px-2 py-4 text-center" style={{ color: "var(--text-secondary)" }}>
              Mọi thứ đều ổn! Chưa có thông báo mới.
            </p>
          ) : (
            <div className="space-y-1.5 max-h-72 overflow-y-auto">
              {data?.items.map((n) => (
                <Link
                  key={n.id}
                  href={n.url}
                  onClick={() => setOpen(false)}
                  className="block px-3 py-2.5 rounded-xl hover:bg-white/5 transition"
                  style={{
                    background: "rgba(20, 20, 58, 0.6)",
                    border: "1px solid var(--border-subtle)",
                  }}
                >
                  <p className="text-xs font-semibold" style={{ color: "var(--text-primary)" }}>
                    {n.title}
                  </p>
                  <p className="text-[11px] mt-0.5 leading-relaxed" style={{ color: "var(--text-secondary)" }}>
                    {n.body}
                  </p>
                </Link>
              ))}
            </div>
          )}
        </div>
      )}
    </div>
  );
}
