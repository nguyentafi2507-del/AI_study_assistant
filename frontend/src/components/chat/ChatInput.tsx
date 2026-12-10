"use client";

import { useEffect, useRef, useState, KeyboardEvent } from "react";
import { Send, Paperclip, Mic, MicOff, ShieldCheck } from "lucide-react";
import toast from "react-hot-toast";
import type { DocumentItem } from "@/hooks/useDocuments";

interface ChatInputProps {
  onSend: (message: string, mentions: DocumentItem[], options?: { requireApproval?: boolean }) => void;
  disabled?: boolean;
  documents?: DocumentItem[]; // tài liệu của không gian / đoạn chat đang mở
  initialPrompt?: string;
  onInitialPromptConsumed?: () => void;
}

export function ChatInput({
  onSend,
  disabled,
  documents = [],
  initialPrompt,
  onInitialPromptConsumed,
}: ChatInputProps) {
  const [value, setValue] = useState("");
  const [requireApproval, setRequireApproval] = useState(false);
  const [listening, setListening] = useState(false);
  const recognitionRef = useRef<any>(null);
  const textareaRef = useRef<HTMLTextAreaElement>(null);

  useEffect(() => {
    if (!initialPrompt || !initialPrompt.trim()) return;
    setValue(initialPrompt.trim());
    onInitialPromptConsumed?.();
    requestAnimationFrame(() => {
      const el = textareaRef.current;
      if (el) {
        el.focus();
        el.style.height = "auto";
        el.style.height = Math.min(el.scrollHeight, 160) + "px";
      }
    });
  }, [initialPrompt, onInitialPromptConsumed]);

  const toggleVoice = () => {
    if (listening && recognitionRef.current) {
      recognitionRef.current.stop();
      setListening(false);
      return;
    }
    const SpeechRec =
      typeof window !== "undefined"
        ? (window as any).SpeechRecognition || (window as any).webkitSpeechRecognition
        : null;
    if (!SpeechRec) {
      toast.error("Trình duyệt không hỗ trợ nhận diện giọng nói (hãy dùng Chrome/Edge).");
      return;
    }
    const rec = new SpeechRec();
    rec.lang = "vi-VN";
    rec.interimResults = true;
    rec.continuous = false;
    rec.onresult = (e: any) => {
      const transcript = Array.from(e.results)
        .map((r: any) => r[0]?.transcript || "")
        .join("");
      setValue(transcript);
      requestAnimationFrame(handleInput);
    };
    rec.onerror = () => setListening(false);
    rec.onend = () => setListening(false);
    recognitionRef.current = rec;
    setListening(true);
    rec.start();
  };

  const handleSend = () => {
    const trimmed = value.trim();
    if (!trimmed || disabled) return;
    onSend(trimmed, [], { requireApproval });
    setValue("");
    if (textareaRef.current) textareaRef.current.style.height = "auto";
  };

  const handleKeyDown = (e: KeyboardEvent<HTMLTextAreaElement>) => {
    if (e.key === "Enter" && !e.shiftKey) {
      e.preventDefault();
      handleSend();
    }
  };

  const handleInput = () => {
    const el = textareaRef.current;
    if (!el) return;
    el.style.height = "auto";
    el.style.height = Math.min(el.scrollHeight, 160) + "px";
  };

  const canSend = value.trim().length > 0 && !disabled;
  const readyDocCount = documents.filter(
    (d) => d.status === "READY" && (!d.approval_status || d.approval_status === "APPROVED")
  ).length;
  const documentCount = documents.length;

  return (
    <div className="px-3 sm:px-6 pt-2.5 sm:pt-3 pb-[max(0.75rem,env(safe-area-inset-bottom))] sm:pb-6 flex-shrink-0">
      {documentCount > 0 && (
        <div className="flex items-center gap-1.5 mb-2 px-1">
          <Paperclip size={11} className="flex-shrink-0" style={{ color: "var(--accent-from)" }} />
          <span className="text-xs truncate" style={{ color: "var(--text-muted)" }}>
            {readyDocCount > 0
              ? `AI tự động đọc toàn bộ ${readyDocCount} tài liệu sẵn sàng trong không gian này`
              : `${documentCount} tài liệu trong không gian này (chưa có tài liệu nào ở trạng thái sẵn sàng)`}
          </span>
        </div>
      )}

      <div className="relative">
        {/* Ô nhập */}
        <div
          className="card-night px-2.5 sm:px-4 py-2 sm:py-3 transition-all duration-200"
          style={{
            borderColor: listening ? "rgba(248, 113, 113, 0.78)" : "var(--border-default)",
            boxShadow: listening
              ? "0 0 0 2px rgba(248, 113, 113, 0.22), 0 8px 28px rgba(239, 68, 68, 0.25)"
              : "0 8px 28px rgba(4, 3, 24, 0.45)",
          }}
        >
          {/* Thanh trạng thái Voice đang bật */}
          {listening && (
            <div
              className="flex items-center justify-between gap-2 px-3 py-1.5 mb-2.5 rounded-xl text-xs font-semibold"
              style={{
                background: "rgba(239, 68, 68, 0.16)",
                border: "1px solid rgba(248, 113, 113, 0.45)",
                color: "#fecaca",
              }}
            >
              <span className="inline-flex items-center gap-2">
                <span className="relative flex h-2.5 w-2.5">
                  <span className="animate-ping absolute inline-flex h-full w-full rounded-full bg-red-400 opacity-75" />
                  <span className="relative inline-flex rounded-full h-2.5 w-2.5 bg-red-500" />
                </span>
                Micro đang BẬT · Hãy nói câu hỏi của bạn...
              </span>
              <button
                type="button"
                onClick={toggleVoice}
                className="px-2 py-0.5 rounded-md text-[11px] font-bold hover:bg-red-500/25 transition cursor-pointer"
                style={{ color: "#fee2e2", border: "1px solid rgba(248,113,113,0.45)" }}
              >
                Dừng nói
              </button>
            </div>
          )}

          <div className="flex items-end gap-1.5 sm:gap-3">
            <button
              type="button"
              onClick={toggleVoice}
              disabled={disabled}
              aria-pressed={listening}
              title={listening ? "Micro đang BẬT — Nhấn để dừng ghi âm" : "Bật nhập bằng giọng nói (Voice)"}
              className="inline-flex items-center justify-center gap-1.5 min-w-[44px] min-h-[44px] sm:min-w-0 sm:min-h-0 sm:h-9 px-2.5 rounded-xl text-xs font-semibold flex-shrink-0 transition-all hover:brightness-110 disabled:opacity-40 cursor-pointer"
              style={
                listening
                  ? {
                      color: "#ffffff",
                      background: "linear-gradient(135deg, #ef4444, #dc2626)",
                      border: "1px solid rgba(252, 165, 165, 0.65)",
                      boxShadow: "0 0 14px rgba(239, 68, 68, 0.48)",
                    }
                  : {
                      color: "var(--text-secondary)",
                      background: "rgba(255, 255, 255, 0.04)",
                      border: "1px solid var(--border-subtle)",
                    }
              }
            >
              {listening ? (
                <>
                  <MicOff size={15} className="animate-pulse" />
                  <span className="hidden sm:inline">Đang nghe</span>
                </>
              ) : (
                <>
                  <Mic size={15} />
                  <span className="hidden sm:inline">Voice</span>
                </>
              )}
            </button>

            <button
              type="button"
              onClick={() => setRequireApproval((v) => !v)}
              title={
                requireApproval
                  ? "Đang bật duyệt hành động (Human-in-the-loop)"
                  : "Bật duyệt hành động quan trọng của Agent (HITL)"
              }
              className="flex items-center justify-center w-11 h-11 sm:w-9 sm:h-9 rounded-xl flex-shrink-0 transition-colors hover:bg-white/5"
              style={{
                color: requireApproval ? "#4ade80" : "var(--text-muted)",
                background: requireApproval ? "rgba(74,222,128,0.14)" : "transparent",
              }}
            >
              <ShieldCheck size={17} />
            </button>

            <textarea
              id="chat-input"
              ref={textareaRef}
              value={value}
              onChange={(e) => {
                setValue(e.target.value);
                handleInput();
              }}
              onKeyDown={handleKeyDown}
              placeholder={
                readyDocCount > 0
                  ? "Hỏi AI về tài liệu trong không gian này..."
                  : "Nhập câu hỏi (Shift+Enter xuống dòng)..."
              }
              rows={1}
              className="flex-1 min-w-0 resize-none bg-transparent text-base sm:text-sm focus:outline-none leading-relaxed py-2"
              style={{ color: "var(--text-primary)", maxHeight: "160px", minHeight: "24px" }}
              disabled={disabled}
            />

            <button
              id="send-message-btn"
              onClick={handleSend}
              disabled={!canSend}
              className="flex items-center justify-center w-11 h-11 sm:w-9 sm:h-9 rounded-xl transition-all duration-200 flex-shrink-0"
              style={{
                background: canSend
                  ? "linear-gradient(135deg, var(--accent-from), var(--accent-to))"
                  : "var(--bg-elevated)",
                cursor: canSend ? "pointer" : "not-allowed",
                boxShadow: canSend ? "0 2px 12px rgba(99,102,241,0.4)" : "none",
              }}
            >
              <Send size={16} style={{ color: canSend ? "white" : "var(--text-muted)" }} />
            </button>
          </div>
        </div>
      </div>

      <p className="text-center text-[10px] mt-2" style={{ color: "var(--text-muted)" }}>
        AI có thể mắc lỗi. Hãy kiểm tra thông tin quan trọng.
      </p>
    </div>
  );
}
