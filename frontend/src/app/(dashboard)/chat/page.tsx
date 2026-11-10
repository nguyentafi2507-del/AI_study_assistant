"use client";

import { useEffect, useMemo } from "react";
import { useRouter } from "next/navigation";
import { Plus, MessageSquare, FileText, Trash2, Loader2, BookOpen, LogOut } from "lucide-react";
import { useAuth } from "@/hooks/useAuth";
import { useChat } from "@/hooks/useChat";
import { useDocuments } from "@/hooks/useDocuments";
import { getLastActivity, getLastMessage } from "@/store/chatStore";
import { truncate } from "@/lib/utils";

export default function ChatListPage() {
  const router = useRouter();
  const { user, logout } = useAuth();
  const { conversations, setActiveConversation, createConversation, deleteConversation } = useChat();
  const { data: allDocs = [], isLoading } = useDocuments();

  // Đang ở trang danh sách thì chưa chọn cuộc trò chuyện nào
  useEffect(() => {
    setActiveConversation(null);
  }, [setActiveConversation]);

  const sorted = useMemo(
    () => [...conversations].sort((a, b) => getLastActivity(b).localeCompare(getLastActivity(a))),
    [conversations]
  );

  const countDocs = (id: string) => allDocs.filter((d) => d.conversation_id === id).length;

  const handleNew = () => {
    const conv = createConversation();
    router.push(`/chat/${conv.id}`);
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

  return (
    <div className="h-full flex flex-col">
      {/* ─── Thanh trên cùng (thay cho sidebar) ─── */}
      <header
        className="flex items-center justify-between px-8 py-4 flex-shrink-0"
        style={{ background: "var(--bg-secondary)", borderBottom: "1px solid var(--border-default)" }}
      >
        <div className="flex items-center gap-3">
          <div
            className="flex items-center justify-center w-10 h-10 rounded-xl"
            style={{ background: "linear-gradient(135deg, var(--accent-from), var(--accent-to))" }}
          >
            <BookOpen size={20} color="white" />
          </div>
          <div>
            <p className="font-bold text-lg leading-tight" style={{ color: "var(--text-primary)" }}>
              AI Study Assistant
            </p>
            <p className="text-sm" style={{ color: "var(--text-secondary)" }}>
              Trợ lý học tập
            </p>
          </div>
        </div>

        <div className="flex items-center gap-3">
          <div className="text-right">
            <p className="text-sm font-semibold" style={{ color: "var(--text-primary)" }}>
              {user?.full_name ?? "Người dùng"}
            </p>
            <p className="text-xs" style={{ color: "var(--text-secondary)" }}>
              {user?.email ?? ""}
            </p>
          </div>
          <button
            id="logout-btn"
            onClick={logout}
            title="Đăng xuất"
            className="flex items-center gap-2 px-3 py-2 rounded-lg text-sm transition-colors hover:bg-red-500/10"
            style={{ color: "var(--text-primary)", border: "1px solid var(--border-default)" }}
          >
            <LogOut size={15} />
            Đăng xuất
          </button>
        </div>
      </header>

      {/* ─── Danh sách cuộc trò chuyện ─── */}
      <div className="flex-1 overflow-y-auto">
        <div className="max-w-5xl mx-auto px-8 py-10">
          <div className="flex items-center justify-between mb-8">
            <div>
              <h1 className="text-3xl font-bold" style={{ color: "var(--text-primary)" }}>
                Cuộc trò chuyện của bạn
              </h1>
              <p className="text-base mt-2" style={{ color: "var(--text-secondary)" }}>
                Mỗi cuộc trò chuyện có kho tài liệu chung, nhiều đoạn chat, và dùng chung cho Quiz,
                Flashcard, Roadmap
              </p>
            </div>
            <button
              id="new-chat-card-btn"
              onClick={handleNew}
              className="flex items-center gap-2 px-5 py-3 rounded-xl text-base font-semibold text-white hover:brightness-110 transition flex-shrink-0"
              style={{ background: "linear-gradient(135deg, var(--accent-from), var(--accent-to))" }}
            >
              <Plus size={18} /> Cuộc trò chuyện mới
            </button>
          </div>

          {isLoading && conversations.length > 0 && (
            <div className="flex justify-center py-4">
              <Loader2 size={20} className="animate-spin-slow" style={{ color: "var(--text-secondary)" }} />
            </div>
          )}

          {sorted.length === 0 ? (
            <div
              className="rounded-2xl py-20 text-center"
              style={{ background: "var(--bg-secondary)", border: "1px dashed var(--border-strong)" }}
            >
              <MessageSquare size={36} className="mx-auto mb-4" style={{ color: "var(--text-secondary)" }} />
              <p className="text-base mb-5" style={{ color: "var(--text-primary)" }}>
                Bạn chưa có cuộc trò chuyện nào
              </p>
              <button
                onClick={handleNew}
                className="px-5 py-2.5 rounded-xl text-sm font-semibold"
                style={{
                  background: "rgba(99,102,241,0.15)",
                  color: "var(--text-primary)",
                  border: "1px solid rgba(99,102,241,0.4)",
                }}
              >
                Tạo cuộc trò chuyện đầu tiên
              </button>
            </div>
          ) : (
            <div className="grid grid-cols-1 md:grid-cols-2 gap-5">
              {sorted.map((conv) => {
                const last = getLastMessage(conv);
                const docCount = countDocs(conv.id);
                return (
                  <div
                    key={conv.id}
                    onClick={() => router.push(`/chat/${conv.id}`)}
                    className="group relative rounded-2xl p-6 cursor-pointer transition-all duration-150 hover:-translate-y-0.5 hover:brightness-110"
                    style={{
                      background: "var(--bg-secondary)",
                      border: "1px solid var(--border-strong)",
                    }}
                  >
                    <div className="flex items-start gap-4">
                      <div
                        className="w-11 h-11 rounded-xl flex items-center justify-center flex-shrink-0"
                        style={{ background: "rgba(99,102,241,0.2)" }}
                      >
                        <MessageSquare size={20} style={{ color: "var(--accent-from)" }} />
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
                      style={{ borderTop: "1px solid var(--border-default)", color: "var(--text-secondary)" }}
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
        </div>
      </div>
    </div>
  );
}