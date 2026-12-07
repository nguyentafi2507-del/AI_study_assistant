"use client";

import { useMemo, useRef, useState, KeyboardEvent } from "react";
import { Send, Paperclip, AtSign, X, FileText, Mic, MicOff, ShieldCheck } from "lucide-react";
import toast from "react-hot-toast";
import type { DocumentItem } from "@/hooks/useDocuments";

interface ChatInputProps {
  onSend: (message: string, mentions: DocumentItem[], options?: { requireApproval?: boolean }) => void;
  disabled?: boolean;
  documents?: DocumentItem[]; // tài liệu của đoạn chat đang mở
}

export function ChatInput({ onSend, disabled, documents = [] }: ChatInputProps) {
  const [value, setValue] = useState("");
  const [mentions, setMentions] = useState<DocumentItem[]>([]);
  const [mentionQuery, setMentionQuery] = useState<string | null>(null); // null = menu đóng
  const [activeIndex, setActiveIndex] = useState(0);
  const [requireApproval, setRequireApproval] = useState(false);
  const [listening, setListening] = useState(false);
  const recognitionRef = useRef<any>(null);
  const textareaRef = useRef<HTMLTextAreaElement>(null);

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

  // Chỉ gợi ý tài liệu sẵn sàng, chưa được gắn thẻ, khớp từ đang gõ sau @
  const candidates = useMemo(() => {
    if (mentionQuery === null) return [];
    const q = mentionQuery.toLowerCase();
    return documents.filter(
      (d) =>
        d.status === "READY" &&
        !mentions.some((m) => m.id === d.id) &&
        d.title.toLowerCase().includes(q)
    );
  }, [documents, mentions, mentionQuery]);

  const menuOpen = mentionQuery !== null;

  // Xem con trỏ có đang ở ngay sau một "@từ" không
  const detectMention = (text: string, caret: number) => {
    const before = text.slice(0, caret);
    const m = before.match(/(?:^|\s)@([^\s@]*)$/);
    setMentionQuery(m ? m[1] : null);
    setActiveIndex(0);
  };

  const selectMention = (doc: DocumentItem) => {
    const el = textareaRef.current;
    const caret = el?.selectionStart ?? value.length;
    const atIdx = value.slice(0, caret).lastIndexOf("@");
    const next = atIdx >= 0 ? value.slice(0, atIdx) + value.slice(caret) : value;

    setValue(next);
    setMentions((prev) => [...prev, doc]);
    setMentionQuery(null);

    requestAnimationFrame(() => {
      if (!el) return;
      el.focus();
      const pos = atIdx >= 0 ? atIdx : next.length;
      el.setSelectionRange(pos, pos);
    });
  };

  const removeMention = (id: string) => setMentions((prev) => prev.filter((m) => m.id !== id));

  const handleSend = () => {
    const trimmed = value.trim();
    if (!trimmed || disabled) return;
    onSend(trimmed, mentions, { requireApproval });
    setValue("");
    setMentions([]);
    setMentionQuery(null);
    if (textareaRef.current) textareaRef.current.style.height = "auto";
  };

  const handleKeyDown = (e: KeyboardEvent<HTMLTextAreaElement>) => {
    if (menuOpen) {
      if (e.key === "ArrowDown" && candidates.length) {
        e.preventDefault();
        setActiveIndex((i) => (i + 1) % candidates.length);
        return;
      }
      if (e.key === "ArrowUp" && candidates.length) {
        e.preventDefault();
        setActiveIndex((i) => (i - 1 + candidates.length) % candidates.length);
        return;
      }
      if ((e.key === "Enter" || e.key === "Tab") && candidates.length) {
        e.preventDefault();
        selectMention(candidates[activeIndex]);
        return;
      }
      if (e.key === "Escape") {
        e.preventDefault();
        setMentionQuery(null);
        return;
      }
    }

    // Ô trống mà bấm Backspace thì gỡ thẻ cuối
    if (e.key === "Backspace" && value === "" && mentions.length > 0) {
      setMentions((prev) => prev.slice(0, -1));
      return;
    }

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

  const openMentionMenu = () => {
    const el = textareaRef.current;
    if (!el) return;
    const caret = el.selectionStart ?? value.length;
    const needSpace = caret > 0 && !/\s/.test(value[caret - 1]);
    const insert = (needSpace ? " " : "") + "@";
    const next = value.slice(0, caret) + insert + value.slice(caret);
    setValue(next);
    detectMention(next, caret + insert.length);
    requestAnimationFrame(() => {
      el.focus();
      el.setSelectionRange(caret + insert.length, caret + insert.length);
    });
  };

  const canSend = value.trim().length > 0 && !disabled;
  const documentCount = documents.length;

  return (
    <div className="px-6 pb-6 pt-3">
      {documentCount > 0 && (
        <div className="flex items-center gap-1.5 mb-2 px-1">
          <Paperclip size={11} style={{ color: "var(--accent-from)" }} />
          <span className="text-xs" style={{ color: "var(--text-muted)" }}>
            {documentCount} tài liệu trong đoạn chat này · gõ @ để gắn thẻ tài liệu cần tập trung
          </span>
        </div>
      )}

      <div className="relative">
        {/* Menu gợi ý tài liệu */}
        {menuOpen && (
          <div
            className="absolute bottom-full left-0 right-0 mb-2 rounded-xl overflow-hidden animate-fade-in z-20"
            style={{
              background: "var(--bg-secondary)",
              border: "1px solid var(--border-strong)",
              boxShadow: "0 8px 32px rgba(0,0,0,0.4)",
            }}
          >
            <p
              className="px-3 pt-2 pb-1 text-[10px] uppercase tracking-widest"
              style={{ color: "var(--text-muted)" }}
            >
              Gắn thẻ tài liệu
            </p>
            <div className="max-h-56 overflow-y-auto pb-1">
              {candidates.length === 0 ? (
                <p className="px-3 py-3 text-xs" style={{ color: "var(--text-muted)" }}>
                  {documents.some((d) => d.status === "READY")
                    ? "Không có tài liệu nào khớp"
                    : "Chưa có tài liệu sẵn sàng trong đoạn chat này"}
                </p>
              ) : (
                candidates.map((doc, i) => (
                  <button
                    key={doc.id}
                    type="button"
                    // onMouseDown để chọn trước khi textarea mất focus
                    onMouseDown={(e) => {
                      e.preventDefault();
                      selectMention(doc);
                    }}
                    onMouseEnter={() => setActiveIndex(i)}
                    className="w-full flex items-center gap-2 px-3 py-2 text-left"
                    style={{
                      background: i === activeIndex ? "rgba(99,102,241,0.15)" : "transparent",
                    }}
                  >
                    <FileText size={14} style={{ color: "var(--accent-from)" }} className="flex-shrink-0" />
                    <span className="text-sm truncate" style={{ color: "var(--text-primary)" }}>
                      {doc.title}
                    </span>
                    {doc.page_count ? (
                      <span className="ml-auto text-[11px] flex-shrink-0" style={{ color: "var(--text-muted)" }}>
                        {doc.page_count} trang
                      </span>
                    ) : null}
                  </button>
                ))
              )}
            </div>
          </div>
        )}

        {/* Ô nhập */}
        <div
          className="card-night px-4 py-3 transition-all duration-200"
          style={{
            borderColor: listening ? "rgba(248, 113, 113, 0.78)" : "var(--border-default)",
            boxShadow: listening
              ? "0 0 0 2px rgba(248, 113, 113, 0.22), 0 8px 28px rgba(239, 68, 68, 0.25)"
              : "0 8px 28px rgba(4, 3, 24, 0.45)",
          }}
        >
          {/* Thanh trạng thái Voice đang bật — cực kỳ dễ nhận biết */}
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
          {/* Các thẻ đã gắn */}
          {mentions.length > 0 && (
            <div className="flex flex-wrap gap-1.5 mb-2">
              {mentions.map((m) => (
                <span
                  key={m.id}
                  className="inline-flex items-center gap-1 max-w-full pl-2 pr-1 py-0.5 rounded-lg text-xs"
                  style={{
                    background: "rgba(99,102,241,0.15)",
                    border: "1px solid rgba(99,102,241,0.35)",
                    color: "var(--accent-from)",
                  }}
                >
                  <AtSign size={11} className="flex-shrink-0" />
                  <span className="truncate max-w-[220px]">{m.title}</span>
                  <button
                    type="button"
                    onClick={() => removeMention(m.id)}
                    aria-label={`Gỡ thẻ ${m.title}`}
                    className="p-0.5 rounded hover:bg-white/10"
                  >
                    <X size={11} />
                  </button>
                </span>
              ))}
            </div>
          )}

          <div className="flex items-end gap-3">
            <button
              type="button"
              onClick={openMentionMenu}
              disabled={disabled || documentCount === 0}
              title="Gắn thẻ tài liệu (@)"
              className="flex items-center justify-center w-9 h-9 rounded-xl flex-shrink-0 transition-colors hover:bg-white/5 disabled:opacity-40 disabled:cursor-not-allowed"
              style={{ color: "var(--text-muted)" }}
            >
              <AtSign size={16} />
            </button>

            <button
              type="button"
              onClick={toggleVoice}
              disabled={disabled}
              aria-pressed={listening}
              title={listening ? "Micro đang BẬT — Nhấn để dừng ghi âm" : "Bật nhập bằng giọng nói (Voice)"}
              className="inline-flex items-center gap-1.5 h-9 px-2.5 rounded-xl text-xs font-semibold flex-shrink-0 transition-all hover:brightness-110 disabled:opacity-40 cursor-pointer"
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
                  <MicOff size={14} className="animate-pulse" />
                  <span>Đang nghe</span>
                </>
              ) : (
                <>
                  <Mic size={14} />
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
              className="flex items-center justify-center w-9 h-9 rounded-xl flex-shrink-0 transition-colors hover:bg-white/5"
              style={{
                color: requireApproval ? "#4ade80" : "var(--text-muted)",
                background: requireApproval ? "rgba(74,222,128,0.14)" : "transparent",
              }}
            >
              <ShieldCheck size={16} />
            </button>

            <textarea
              id="chat-input"
              ref={textareaRef}
              value={value}
              onChange={(e) => {
                setValue(e.target.value);
                handleInput();
                detectMention(e.target.value, e.target.selectionStart ?? e.target.value.length);
              }}
              onKeyDown={handleKeyDown}
              onClick={(e) =>
                detectMention(value, (e.target as HTMLTextAreaElement).selectionStart ?? value.length)
              }
              onBlur={() => setMentionQuery(null)}
              placeholder={
                documentCount > 0
                  ? "Hỏi AI về tài liệu của bạn... (gõ @ để gắn thẻ)"
                  : "Nhập câu hỏi (Shift+Enter để xuống dòng)..."
              }
              rows={1}
              className="flex-1 resize-none bg-transparent text-sm focus:outline-none leading-relaxed py-2"
              style={{ color: "var(--text-primary)", maxHeight: "160px", minHeight: "24px" }}
              disabled={disabled}
            />

            <button
              id="send-message-btn"
              onClick={handleSend}
              disabled={!canSend}
              className="flex items-center justify-center w-9 h-9 rounded-xl transition-all duration-200 flex-shrink-0"
              style={{
                background: canSend
                  ? "linear-gradient(135deg, var(--accent-from), var(--accent-to))"
                  : "var(--bg-elevated)",
                cursor: canSend ? "pointer" : "not-allowed",
                boxShadow: canSend ? "0 2px 12px rgba(99,102,241,0.4)" : "none",
              }}
            >
              <Send size={15} style={{ color: canSend ? "white" : "var(--text-muted)" }} />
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