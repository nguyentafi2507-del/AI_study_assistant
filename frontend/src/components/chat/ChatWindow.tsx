"use client";

import { useEffect, useState } from "react";
import { useChat } from "@/hooks/useChat";
import { useConversationDocuments } from "@/hooks/useDocuments";
import { useStudyTimer } from "@/hooks/useProgress";
import { useAvailableModels } from "@/hooks/useStudy";
import { useStreamStore } from "@/store/streamStore";
import { MessageList } from "@/components/chat/MessageList";
import { ChatInput } from "@/components/chat/ChatInput";
import { RightPanel } from "@/components/layout/RightPanel";
import { MoonLogo } from "@/components/brand/MoonLogo";
import { FileText, Globe, Sparkles, Square } from "lucide-react";

interface ChatWindowProps {
  conversationId?: string;
}

const QUICK_PROMPTS = [
  "Tóm tắt tài liệu này theo ý chính",
  "Tạo 5 câu quiz mức trung bình từ tài liệu",
  "Tạo 8 thẻ flashcard kèm mẹo ghi nhớ",
  "Xem tiến độ học của tôi và gợi ý ôn tập",
];

const TUTOR_MODES = [
  { id: "default", label: "Gia sư chuẩn" },
  { id: "socratic", label: "Socratic gợi mở" },
  { id: "eli5", label: "Đơn giản (ELI5)" },
  { id: "exam_coach", label: "Luyện thi" },
  { id: "strict_critic", label: "Phản biện" },
];

const DOC_SCOPES = [
  { id: "workspace", label: "Toàn bộ Workspace" },
  { id: "selected", label: "Tài liệu đã chọn (@)" },
  { id: "all_allowed", label: "Toàn bộ thư viện" },
] as const;

export function ChatWindow({ conversationId: _conversationId }: ChatWindowProps) {
  void _conversationId;
  const [tutorMode, setTutorMode] = useState("default");
  const [documentScope, setDocumentScope] = useState<"selected" | "workspace" | "all_allowed">("workspace");
  const [allowExternal, setAllowExternal] = useState(false);
  const { data: modelsData } = useAvailableModels();
  const [selectedModelId, setSelectedModelId] = useState<string>(() => {
    if (typeof window === "undefined") return "";
    return localStorage.getItem("moon-selected-model") || "";
  });

  useEffect(() => {
    if (!modelsData?.models?.length) return;
    if (!selectedModelId || !modelsData.models.some((m) => m.id === selectedModelId)) {
      const def = modelsData.models.find((m) => m.is_default) || modelsData.models[0];
      if (def) setSelectedModelId(def.id);
    }
  }, [modelsData, selectedModelId]);

  const activeModelObj = modelsData?.models?.find((m) => m.id === selectedModelId);
  const handleModelChange = (nextId: string) => {
    setSelectedModelId(nextId);
    try {
      localStorage.setItem("moon-selected-model", nextId);
    } catch {
      // ignore storage errors
    }
  };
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

  const handleSend = (
    content: string,
    mentions: { id: string; title: string }[],
    options?: { requireApproval?: boolean }
  ) => {
    sendMessage(content, mentions, {
      ...options,
      tutorMode,
      documentScope,
      allowExternal,
      llmProvider: activeModelObj?.provider,
      llmModel: activeModelObj?.model,
    });
  };

  const handleApprovePrompt = (promptText: string) => {
    sendMessage(promptText, [], {
      requireApproval: false,
      tutorMode,
      documentScope,
      allowExternal,
      llmProvider: activeModelObj?.provider,
      llmModel: activeModelObj?.model,
    });
  };

  // Layout [chatId]/layout.tsx đã chặn cuộc trò chuyện không tồn tại
  if (!activeConversation || !activeSession) return null;

  const isEmpty = activeSession.messages.length === 0 && !streaming && !isTyping;

  return (
    <div className="flex h-full">
      {/* ─── Chat area ─── */}
      <div className="flex-1 flex flex-col overflow-hidden">
        {/* Thanh trạng thái phiên chat gọn nhẹ */}
        {activeModelObj?.rate_limited && activeModelObj.rate_limit_message && (
          <div
            className="px-6 py-2 text-xs font-medium flex items-center justify-between gap-3 flex-shrink-0"
            style={{
              background: "rgba(245, 158, 11, 0.14)",
              borderBottom: "1px solid rgba(251, 191, 36, 0.35)",
              color: "#fde68a",
            }}
          >
            <span>⏳ {activeModelObj.rate_limit_message}</span>
          </div>
        )}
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

          <div className="flex items-center gap-2 flex-wrap justify-end flex-shrink-0">
            {modelsData && modelsData.models.length > 0 && (
              <select
                value={selectedModelId}
                onChange={(e) => handleModelChange(e.target.value)}
                title="Chọn Model AI sử dụng cho lượt trò chuyện"
                className="px-2.5 py-1 rounded-lg text-xs font-medium focus:outline-none max-w-[230px]"
                style={{
                  background: "rgba(13, 13, 38, 0.85)",
                  border: "1px solid rgba(56, 189, 248, 0.4)",
                  color: "#bae6fd",
                }}
              >
                {modelsData.models.map((m) => (
                  <option
                    key={m.id}
                    value={m.id}
                    disabled={!m.configured}
                    style={{ background: "#0d0d26", color: m.configured ? "#eeeaff" : "#64748b" }}
                  >
                    {m.label}
                    {m.provider === "ollama"
                      ? ""
                      : !m.configured
                        ? " (Chưa có key)"
                        : m.rate_limited
                          ? ` (Hết limit · đợi ~${m.retry_after_seconds ?? 60}s)`
                          : ` (${m.available_key_count ?? m.key_count}/${m.key_count} key)`}
                  </option>
                ))}
              </select>
            )}
            <select
              value={documentScope}
              onChange={(e) => setDocumentScope(e.target.value as "selected" | "workspace" | "all_allowed")}
              title="Phạm vi tài liệu Agent được phép truy xuất"
              className="px-2.5 py-1 rounded-lg text-xs font-medium focus:outline-none"
              style={{
                background: "rgba(13, 13, 38, 0.85)",
                border: "1px solid var(--border-default)",
                color: "var(--text-primary)",
              }}
            >
              {DOC_SCOPES.map((s) => (
                <option key={s.id} value={s.id} style={{ background: "#0d0d26", color: "#eeeaff" }}>
                  Phạm vi: {s.label}
                </option>
              ))}
            </select>
            <button
              type="button"
              onClick={() => setAllowExternal((v) => !v)}
              title="Cho phép Agent kết hợp kiến thức bên ngoài tài liệu (tách biệt rõ nguồn)"
              className="inline-flex items-center gap-1 px-2.5 py-1 rounded-lg text-xs font-medium transition cursor-pointer"
              style={
                allowExternal
                  ? {
                      background: "rgba(16, 185, 129, 0.16)",
                      border: "1px solid rgba(52, 211, 153, 0.45)",
                      color: "#6ee7b7",
                    }
                  : {
                      background: "rgba(13, 13, 38, 0.72)",
                      border: "1px solid var(--border-subtle)",
                      color: "var(--text-secondary)",
                    }
              }
            >
              <Globe size={12} />
              <span className="hidden md:inline">
                {allowExternal ? "Nguồn ngoài: Bật" : "Nguồn ngoài: Tắt"}
              </span>
            </button>
            <select
              value={tutorMode}
              onChange={(e) => setTutorMode(e.target.value)}
              title="Chế độ Gia sư AI (AI Tutor Mode)"
              className="px-2.5 py-1 rounded-lg text-xs font-medium focus:outline-none"
              style={{
                background: "rgba(109, 94, 252, 0.16)",
                border: "1px solid rgba(160, 140, 255, 0.35)",
                color: "#c4b5fd",
              }}
            >
              {TUTOR_MODES.map((m) => (
                <option key={m.id} value={m.id} style={{ background: "#0d0d26", color: "#eeeaff" }}>
                  Mode: {m.label}
                </option>
              ))}
            </select>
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
          <MessageList
            messages={activeSession.messages}
            isTyping={isTyping}
            streaming={streaming}
            conversationId={activeConversation.id}
            onApprovePrompt={handleApprovePrompt}
          />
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
