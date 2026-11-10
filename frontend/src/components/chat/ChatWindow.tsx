"use client";

import { useChat } from "@/hooks/useChat";
import { useConversationDocuments } from "@/hooks/useDocuments";
import { MessageList } from "@/components/chat/MessageList";
import { ChatInput } from "@/components/chat/ChatInput";
import { RightPanel } from "@/components/layout/RightPanel";
import { Bot, FileText, ArrowLeft, Pencil } from "lucide-react";
import { useRouter } from "next/navigation";

interface ChatWindowProps {
  conversationId?: string;
}

export function ChatWindow({ conversationId }: ChatWindowProps) {
  const router = useRouter();
  const {
    activeConversation,
    activeConversationId,
    activeSession,
    isTyping,
    isSending,
    sendMessage,
    updateConversationTitle,
  } = useChat();

  // Tài liệu chung của cuộc trò chuyện (lấy từ server)
  const { documents } = useConversationDocuments(activeConversationId);
  const docCount = documents.length;

  const handleSend = (content: string, mentions: { id: string; title: string }[]) => {
    sendMessage(content, mentions);
  };

  const handleRename = () => {
    if (!activeConversation) return;
    const name = window.prompt("Đổi tên cuộc trò chuyện", activeConversation.title)?.trim();
    if (name) updateConversationTitle(activeConversation.id, name.slice(0, 60));
  };

  // Layout [chatId]/layout.tsx đã chặn cuộc trò chuyện không tồn tại
  if (!activeConversation || !activeSession) return null;

  return (
    <div className="flex h-full">
      {/* ─── Chat area ─── */}
      <div className="flex-1 flex flex-col overflow-hidden">
        <div
          className="flex items-center gap-3 px-6 py-4"
          style={{ borderBottom: "1px solid var(--border-default)" }}
        >
          <button
            onClick={() => router.push("/chat")}
            title="Về danh sách cuộc trò chuyện"
            className="flex items-center gap-1.5 text-sm px-3 py-1.5 rounded-lg transition-colors hover:brightness-125"
            style={{
              background: "var(--bg-tertiary)",
              border: "1px solid var(--border-default)",
              color: "var(--text-primary)",
            }}
          >
            <ArrowLeft size={14} />
            Cuộc trò chuyện
          </button>
          <div
            className="flex items-center justify-center w-9 h-9 rounded-xl"
            style={{ background: "rgba(99,102,241,0.15)", border: "1px solid rgba(99,102,241,0.3)" }}
          >
            <Bot size={17} style={{ color: "var(--accent-from)" }} />
          </div>
          <div className="flex-1 min-w-0">
            <div className="flex items-center gap-1.5">
              <h3 className="text-base font-semibold truncate" style={{ color: "var(--text-primary)" }}>
                {activeConversation.title}
              </h3>
              <button
                onClick={handleRename}
                title="Đổi tên cuộc trò chuyện"
                className="p-1 rounded hover:brightness-125"
                style={{ color: "var(--text-secondary)" }}
              >
                <Pencil size={13} />
              </button>
            </div>
            <p className="text-sm truncate" style={{ color: "var(--text-secondary)" }}>
              {activeSession.title} ·{" "}
              {docCount > 0
                ? `${docCount} tài liệu chung`
                : "Chưa có tài liệu — upload PDF bên phải"}
            </p>
          </div>
          {docCount === 0 && (
            <div
              className="flex items-center gap-1.5 text-sm px-3 py-1 rounded-lg"
              style={{
                background: "rgba(245,158,11,0.12)",
                color: "#fbbf24",
                border: "1px solid rgba(245,158,11,0.3)",
              }}
            >
              <FileText size={13} />
              Upload PDF
            </div>
          )}
        </div>

        <MessageList messages={activeSession.messages} isTyping={isTyping} />
        <ChatInput onSend={handleSend} disabled={isSending} documents={documents} />
      </div>

      {/* ─── Tài liệu chung của cuộc trò chuyện ─── */}
      <RightPanel />
    </div>
  );
}