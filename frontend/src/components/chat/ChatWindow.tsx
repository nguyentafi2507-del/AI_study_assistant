"use client";

import { useChat } from "@/hooks/useChat";
import { useConversationDocuments } from "@/hooks/useDocuments";
import { MessageList } from "@/components/chat/MessageList";
import { ChatInput } from "@/components/chat/ChatInput";
import { RightPanel } from "@/components/layout/RightPanel";
import { Bot, FileText, Plus } from "lucide-react";
import { useRouter } from "next/navigation";

interface ChatWindowProps {
  conversationId?: string;
}

export function ChatWindow({ conversationId }: ChatWindowProps) {
  const router = useRouter();
  const {
    activeConversation,
    activeConversationId,
    isTyping,
    sendMessage,
    isSending,
    createConversation,
  } = useChat();

  // Tài liệu của đúng đoạn chat đang mở (lấy từ server)
  const { documents } = useConversationDocuments(activeConversationId);
  const docCount = documents.length;

  const handleSend = (content: string, mentions: { id: string; title: string }[]) => {
    sendMessage(content, mentions);
  };

  const handleNewChat = () => {
    const conv = createConversation();
    router.push(`/chat/${conv.id}`);
  };

  // Chưa chọn đoạn chat nào: màn hình chào
  if (!activeConversation) {
    return (
      <div className="flex h-full">
        <div className="flex-1 flex flex-col items-center justify-center gap-6 px-8 animate-fade-in">
          <div
            className="flex items-center justify-center w-20 h-20 rounded-3xl"
            style={{
              background: "linear-gradient(135deg, rgba(99,102,241,0.2), rgba(139,92,246,0.2))",
              border: "1px solid rgba(99,102,241,0.3)",
            }}
          >
            <Bot size={36} style={{ color: "var(--accent-from)" }} />
          </div>
          <div className="text-center max-w-md">
            <h2 className="text-2xl font-bold mb-2" style={{ color: "var(--text-primary)" }}>
              Trợ lý học tập AI
            </h2>
            <p className="text-sm leading-relaxed" style={{ color: "var(--text-secondary)" }}>
              Upload tài liệu PDF, đặt câu hỏi và nhận câu trả lời thông minh từ AI.
              Mỗi đoạn chat có bộ tài liệu riêng biệt.
            </p>
          </div>

          <div className="grid grid-cols-2 gap-3 w-full max-w-md">
            {[
              { icon: "💬", title: "Chat thông minh", desc: "Hỏi đáp về tài liệu PDF" },
              { icon: "❓", title: "Tạo Quiz", desc: "Câu hỏi tự động từ nội dung" },
              { icon: "🧠", title: "Flashcard", desc: "Thẻ ghi nhớ tối ưu" },
              { icon: "🗺️", title: "Roadmap", desc: "Lộ trình học cá nhân hoá" },
            ].map((f) => (
              <div
                key={f.title}
                className="p-4 rounded-xl"
                style={{
                  background: "var(--bg-secondary)",
                  border: "1px solid var(--border-subtle)",
                }}
              >
                <div className="text-2xl mb-1.5">{f.icon}</div>
                <p className="text-xs font-semibold" style={{ color: "var(--text-primary)" }}>
                  {f.title}
                </p>
                <p className="text-[11px] mt-0.5" style={{ color: "var(--text-muted)" }}>
                  {f.desc}
                </p>
              </div>
            ))}
          </div>

          <button
            id="start-new-chat-btn"
            onClick={handleNewChat}
            className="flex items-center gap-2 px-6 py-3 rounded-2xl font-semibold text-sm text-white transition-all duration-200"
            style={{
              background: "linear-gradient(135deg, var(--accent-from), var(--accent-to))",
              boxShadow: "0 4px 20px rgba(99,102,241,0.35)",
            }}
          >
            <Plus size={16} />
            Bắt đầu đoạn chat mới
          </button>
        </div>

        <RightPanel />
      </div>
    );
  }

  return (
    <div className="flex h-full">
      {/* ─── Chat area ─── */}
      <div className="flex-1 flex flex-col overflow-hidden">
        <div
          className="flex items-center gap-3 px-6 py-4"
          style={{ borderBottom: "1px solid var(--border-subtle)" }}
        >
          <div
            className="flex items-center justify-center w-8 h-8 rounded-xl"
            style={{ background: "rgba(99,102,241,0.15)", border: "1px solid rgba(99,102,241,0.3)" }}
          >
            <Bot size={15} style={{ color: "var(--accent-from)" }} />
          </div>
          <div className="flex-1 min-w-0">
            <h3 className="text-sm font-semibold truncate" style={{ color: "var(--text-primary)" }}>
              {activeConversation.title}
            </h3>
            <p className="text-xs" style={{ color: "var(--text-muted)" }}>
              {docCount > 0
                ? `${docCount} tài liệu · ${activeConversation.messages.length} tin nhắn`
                : "Chưa có tài liệu — upload PDF bên phải"}
            </p>
          </div>
          {docCount === 0 && (
            <div
              className="flex items-center gap-1 text-xs px-2.5 py-1 rounded-lg"
              style={{
                background: "rgba(245,158,11,0.1)",
                color: "#f59e0b",
                border: "1px solid rgba(245,158,11,0.2)",
              }}
            >
              <FileText size={11} />
              Upload PDF
            </div>
          )}
        </div>

        <MessageList messages={activeConversation.messages} isTyping={isTyping} />

                <ChatInput onSend={handleSend} disabled={isSending} documents={documents} />
      </div>

      {/* ─── Right panel ─── */}
      <RightPanel />
    </div>
  );
}