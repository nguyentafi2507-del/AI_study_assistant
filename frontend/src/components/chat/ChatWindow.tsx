"use client";

import { useChat } from "@/hooks/useChat";
import { useConversationDocuments } from "@/hooks/useDocuments";
import { useStudyTimer } from "@/hooks/useProgress";
import { useStreamStore } from "@/store/streamStore";
import { MessageList } from "@/components/chat/MessageList";
import { ChatInput } from "@/components/chat/ChatInput";
import { RightPanel } from "@/components/layout/RightPanel";
import { MoonLogo } from "@/components/brand/MoonLogo";
import { FileText, Sparkles, Square } from "lucide-react";

interface ChatWindowProps {
  conversationId?: string;
}

const QUICK_PROMPTS = [
  "Tóm tắt tài liệu này theo ý chính",
  "Tạo 5 câu quiz mức trung bình từ tài liệu",
  "Tạo 8 thẻ flashcard kèm mẹo ghi nhớ",
  "Xem tiến độ học của tôi và gợi ý ôn tập",
];

export function ChatWindow({ conversationId: _conversationId }: ChatWindowProps) {
  void _conversationId;
  const {
    activeConversation,
    activeConversationId,
    activeSession,
    isTyping,
    isSending,
    sendMessage,
    stopGeneration,
  } = useChat();

  // Câu trả lời đang stream (chỉ hiện nếu thuộc đúng phiên đang mở)
  const streamActive = useStreamStore((s) => s.active);
  const streaming =
    streamActive &&
    streamActive.conversationId === activeConversation?.id &&
    streamActive.sessionId === activeSession?.id
      ? streamActive
      : null;

  // Tài liệu chung của cuộc trò chuyện (lấy từ server)
  const { documents } = useConversationDocuments(activeConversationId);
  const docCount = documents.length;

  // Đo thời gian chat với AI (chỉ tính khi tab đang hiển thị)
  useStudyTimer("chat", activeConversation?.id, !!activeConversation);

  const handleSend = (content: string, mentions: { id: string; title: string }[]) => {
    sendMessage(content, mentions);
  };

  // Layout [chatId]/layout.tsx đã chặn cuộc trò chuyện không tồn tại
  if (!activeConversation || !activeSession) return null;

  const isEmpty = activeSession.messages.length === 0 && !streaming && !isTyping;

  return (
    <div className="flex h-full">
      {/* ─── Chat area ─── */}
      <div className="flex-1 flex flex-col overflow-hidden">
        {/* Thanh trạng thái phiên chat gọn nhẹ */}
        <div
          className="flex items-center justify-between gap-3 px-6 py-2.5 flex-shrink-0"
          style={{
            background: "rgba(13, 13, 38, 0.45)",
            borderBottom: "1px solid var(--border-subtle)",
          }}
        >
          <div className="flex items-center gap-2.5 min-w-0">
            <MoonLogo size={28} />
            <div className="min-w-0">
              <p className="text-sm font-medium truncate" style={{ color: "var(--text-primary)" }}>
                {activeSession.title}
              </p>
            </div>
            <span
              className="hidden sm:inline-flex items-center gap-1 px-2 py-0.5 rounded-full text-[11px] font-medium"
              style={{
                background: "rgba(109, 94, 252, 0.16)",
                border: "1px solid rgba(160, 140, 255, 0.3)",
                color: "#c4b5fd",
              }}
            >
              <Sparkles size={10} />
              Moon AI Agent
            </span>
          </div>

          <div
            className="flex items-center gap-1.5 text-xs px-2.5 py-1 rounded-lg flex-shrink-0"
            style={{
              background: docCount > 0 ? "rgba(109, 94, 252, 0.14)" : "rgba(245, 158, 11, 0.12)",
              color: docCount > 0 ? "#c4b5fd" : "#fbbf24",
              border: `1px solid ${docCount > 0 ? "rgba(160, 140, 255, 0.28)" : "rgba(245, 158, 11, 0.3)"}`,
            }}
          >
            <FileText size={12} />
            {docCount > 0 ? `${docCount} tài liệu` : "Upload tài liệu bên phải"}
          </div>
        </div>

        {/* Nội dung chat hoặc màn hình chào Moon khi phiên mới */}
        {isEmpty ? (
          <div className="flex-1 overflow-y-auto flex items-center justify-center px-6 py-10">
            <div className="max-w-xl w-full text-center animate-fade-in">
              <div className="inline-block mb-5 animate-floaty">
                <MoonLogo size={88} />
              </div>
              <h2 className="text-2xl font-bold" style={{ color: "var(--text-primary)" }}>
                Hỏi <span className="gradient-text">Moon AI Agent</span> bất kỳ điều gì
              </h2>
              <p className="text-sm mt-2 leading-relaxed" style={{ color: "var(--text-secondary)" }}>
                Moon có thể tra cứu tài liệu, tạo Quiz, Flashcards, lập Lộ trình học, xem Tiến độ và xuất file
                PDF / Word / Excel ngay tại đây.
              </p>

              <div className="grid grid-cols-1 sm:grid-cols-2 gap-2.5 mt-6 text-left">
                {QUICK_PROMPTS.map((q) => (
                  <button
                    key={q}
                    type="button"
                    onClick={() => handleSend(q, [])}
                    className="card-night card-night-hover px-4 py-3 text-xs font-medium flex items-center gap-2.5"
                    style={{ color: "var(--text-primary)" }}
                  >
                    <Sparkles size={13} className="flex-shrink-0" style={{ color: "#c4b5fd" }} />
                    <span className="leading-snug">{q}</span>
                  </button>
                ))}
              </div>
            </div>
          </div>
        ) : (
          <MessageList messages={activeSession.messages} isTyping={isTyping} streaming={streaming} />
        )}

        {/* Nút dừng: hiện khi AI đang trả lời */}
        {isSending && (
          <div className="flex justify-center pb-2">
            <button
              onClick={stopGeneration}
              className="flex items-center gap-2 px-4 py-1.5 rounded-full text-sm font-medium hover:brightness-125 transition"
              style={{
                background: "rgba(28, 27, 74, 0.85)",
                border: "1px solid var(--border-strong)",
                color: "var(--text-primary)",
                boxShadow: "0 4px 16px rgba(109, 94, 252, 0.25)",
              }}
            >
              <Square size={12} fill="currentColor" />
              Dừng tạo câu trả lời
            </button>
          </div>
        )}

        <ChatInput onSend={handleSend} disabled={isSending} documents={documents} />
      </div>

      {/* ─── Tài liệu chung của cuộc trò chuyện ─── */}
      <RightPanel />
    </div>
  );
}
