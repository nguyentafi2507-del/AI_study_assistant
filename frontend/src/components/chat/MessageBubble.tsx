"use client";

import { memo, useEffect, useState } from "react";
import Link from "next/link";
import toast from "react-hot-toast";
import type { AgentArtifact, ChatMessage } from "@/store/chatStore";
import { downloadExportFile, fetchExportBlobUrl } from "@/lib/exportFile";
import { MoonLogo } from "@/components/brand/MoonLogo";
import { Markdown } from "@/components/study/Markdown";
import { useCreateBookmark } from "@/hooks/useWorkspace";
import { cn, formatDate } from "@/lib/utils";
import {
  ArrowRight,
  Bookmark,
  Brain,
  ChevronDown,
  ChevronRight,
  Download,
  ExternalLink,
  Eye,
  FileQuestion,
  FileText,
  Loader2,
  Map,
  ShieldCheck,
  Sparkles,
  User,
  Volume2,
  VolumeX,
  X,
} from "lucide-react";

interface MessageBubbleProps {
  message: ChatMessage;
  streaming?: boolean;
  conversationId?: string;
  onApprovePrompt?: (prompt: string) => void;
}

function artifactMeta(a: AgentArtifact) {
  switch (a.type) {
    case "quiz":
      return { icon: FileQuestion, color: "#fbbf24", cta: "Làm Quiz ngay" };
    case "flashcards":
      return { icon: Brain, color: "#4ade80", cta: "Ôn Flashcards" };
    case "learning_path":
      return { icon: Map, color: "#60a5fa", cta: "Mở Roadmap" };
    case "file":
      return { icon: Download, color: "#34d399", cta: "Tải xuống" };
    default:
      return { icon: Sparkles, color: "#818cf8", cta: "Xem chi tiết" };
  }
}

function isPdfArtifact(a: AgentArtifact): boolean {
  return a.title.toLowerCase().endsWith(".pdf") || a.url.toLowerCase().includes("format=pdf");
}

function MessageBubbleImpl({
  message,
  streaming = false,
  conversationId,
  onApprovePrompt,
}: MessageBubbleProps) {
  const [downloadingId, setDownloadingId] = useState<string | null>(null);
  const [previewingId, setPreviewingId] = useState<string | null>(null);
  const [pdfPreview, setPdfPreview] = useState<{ blobUrl: string; filename: string; url: string } | null>(null);
  const [pdfFullscreen, setPdfFullscreen] = useState(false);
  const [speaking, setSpeaking] = useState(false);
  const [approved, setApproved] = useState(false);
  const [bookmarked, setBookmarked] = useState(false);
  const [thinkingOpen, setThinkingOpen] = useState<boolean>(false);
  const createBookmark = useCreateBookmark();
  const isUser = message.role === "user";
  // Lọc an toàn thẻ đóng </think> mồ côi nếu model reasoning không phát thẻ mở <think>
  const rawContent = message.content ?? "";
  const displayContent =
    !isUser && rawContent.includes("</think>")
      ? rawContent.slice(rawContent.lastIndexOf("</think>") + "</think>".length).trimStart()
      : rawContent;

  const toggleSpeak = () => {
    if (typeof window === "undefined" || !("speechSynthesis" in window)) {
      toast.error("Trình duyệt không hỗ trợ đọc giọng nói.");
      return;
    }
    if (speaking) {
      window.speechSynthesis.cancel();
      setSpeaking(false);
      return;
    }
    window.speechSynthesis.cancel();
    const plain = displayContent.replace(/[#*`$>]/g, " ").replace(/\s+/g, " ").trim();
    const utter = new SpeechSynthesisUtterance(plain);
    utter.lang = "vi-VN";
    utter.onend = () => setSpeaking(false);
    utter.onerror = () => setSpeaking(false);
    setSpeaking(true);
    window.speechSynthesis.speak(utter);
  };

  const handleBookmark = () => {
    if (bookmarked || !displayContent.trim()) return;
    const firstLine = displayContent.split("\n").find((l) => l.trim()) || "Kiến thức quan trọng";
    const title = firstLine.replace(/[#*`]/g, "").trim().slice(0, 80);
    createBookmark.mutate(
      { title, content: displayContent, conversation_id: conversationId },
      { onSuccess: () => setBookmarked(true) }
    );
  };

  useEffect(() => {
    return () => {
      if (pdfPreview?.blobUrl) window.URL.revokeObjectURL(pdfPreview.blobUrl);
    };
  }, [pdfPreview]);

  useEffect(() => {
    if (!pdfPreview) return;
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") closePreview();
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [pdfPreview]);

  const closePreview = () => {
    if (pdfPreview?.blobUrl) window.URL.revokeObjectURL(pdfPreview.blobUrl);
    setPdfPreview(null);
    setPdfFullscreen(false);
  };

  const openPdfPreview = async (a: AgentArtifact) => {
    setPreviewingId(a.id);
    try {
      const sep = a.url.includes("?") ? "&" : "?";
      const { blobUrl, filename } = await fetchExportBlobUrl(`${a.url}${sep}inline=true`, a.title);
      setPdfPreview({ blobUrl, filename, url: a.url });
    } catch {
      toast.error("Không thể mở xem trước PDF, thử tải xuống trực tiếp.");
    } finally {
      setPreviewingId(null);
    }
  };
  const sources = !isUser ? message.sources ?? [] : [];
  const artifacts = !isUser ? message.artifacts ?? [] : [];
  const pendingActions = !isUser ? message.pendingActions ?? [] : [];
  const thinkingText = !isUser ? (message.thinking ?? "").trim() : "";
  const isActivelyThinking = !isUser && streaming && thinkingText.length > 0 && !displayContent;
  const thinkingSeconds =
    typeof message.thinkingDurationMs === "number" && message.thinkingDurationMs >= 1000
      ? Math.max(1, Math.round(message.thinkingDurationMs / 1000))
      : null;

  return (
    <div
      className={cn(
        "flex gap-2 sm:gap-3 animate-fade-in",
        isUser ? "flex-row-reverse" : "flex-row"
      )}
    >
      {/* Avatar */}
      {isUser ? (
        <div
          className="flex items-center justify-center w-7 h-7 sm:w-8 sm:h-8 rounded-full flex-shrink-0 mt-1"
          style={{
            background: "linear-gradient(135deg, var(--accent-from), var(--accent-to))",
            border: "1px solid var(--border-default)",
          }}
        >
          <User size={13} color="white" />
        </div>
      ) : (
        <MoonLogo size={30} className="mt-0.5 flex-shrink-0" />
      )}

      {/* Bubble */}
      <div className={cn("flex flex-col gap-1.5 max-w-[88%] sm:max-w-[82%] md:max-w-[78%] min-w-0", isUser ? "items-end" : "items-start")}>
        {/* Quá trình suy nghĩ kiểu GPT / Claude / Gemini (có thể mở rộng / thu gọn) */}
        {thinkingText.length > 0 && (
          <div
            className="w-full rounded-xl overflow-hidden text-xs transition-all"
            style={{
              background: isActivelyThinking ? "rgba(109,94,252,0.09)" : "rgba(255,255,255,0.03)",
              border: isActivelyThinking
                ? "1px solid rgba(160,140,255,0.32)"
                : "1px solid var(--border-subtle)",
            }}
          >
            <button
              type="button"
              onClick={() => setThinkingOpen((prev) => !prev)}
              className="w-full flex items-center justify-between gap-2 px-3 py-2 text-left hover:bg-white/5 transition"
              style={{ color: isActivelyThinking ? "#c4b5fd" : "var(--text-secondary)" }}
            >
              <span className="inline-flex items-center gap-1.5 font-medium">
                {isActivelyThinking ? (
                  <Sparkles size={13} className="animate-pulse text-violet-300" />
                ) : (
                  <Brain size={13} style={{ color: "#a5b4fc" }} />
                )}
                {isActivelyThinking
                  ? "Đang suy nghĩ..."
                  : thinkingSeconds !== null
                    ? `Đã suy nghĩ trong ${thinkingSeconds} giây`
                    : "Quá trình suy nghĩ"}
              </span>
              {thinkingOpen || isActivelyThinking ? (
                <ChevronDown size={13} className="flex-shrink-0 opacity-75" />
              ) : (
                <ChevronRight size={13} className="flex-shrink-0 opacity-75" />
              )}
            </button>

            {(thinkingOpen || isActivelyThinking) && (
              <div
                className="px-3.5 pb-2.5 pt-0.5 text-[12px] leading-relaxed whitespace-pre-wrap max-h-64 overflow-y-auto"
                style={{ color: "var(--text-muted)" }}
              >
                <div
                  className="pl-3 space-y-1"
                  style={{ borderLeft: "2px solid rgba(160,140,255,0.35)" }}
                >
                  {thinkingText}
                </div>
              </div>
            )}
          </div>
        )}

        {(displayContent || isUser || (streaming && !isActivelyThinking)) && (
          <div
            className={cn("rounded-2xl px-3.5 py-2.5 sm:px-4 sm:py-3 text-sm shadow-sm max-w-full min-w-0 overflow-hidden")}
            style={{
              background: isUser
                ? "linear-gradient(135deg, rgba(99,102,241,0.25), rgba(139,92,246,0.20))"
                : "var(--bg-tertiary)",
              border: isUser ? "1px solid rgba(99,102,241,0.3)" : "1px solid var(--border-subtle)",
              color: "var(--text-primary)",
              borderTopRightRadius: isUser ? "4px" : "16px",
              borderTopLeftRadius: isUser ? "16px" : "4px",
            }}
          >
            {isUser ? (
              <p className="whitespace-pre-wrap break-words leading-relaxed">{displayContent}</p>
            ) : (
              <div className="min-w-0">
                <Markdown content={displayContent} />
                {streaming && (
                  <span
                    className="inline-block w-1.5 h-4 ml-0.5 align-middle rounded-sm animate-pulse"
                    style={{ background: "var(--accent-from)" }}
                  />
                )}
              </div>
            )}
          </div>
        )}

        {/* Thẻ Human-in-the-loop: chờ người dùng duyệt hành động quan trọng */}
        {pendingActions.length > 0 && !approved && (
          <div
            className="w-full rounded-xl px-4 py-3 text-xs space-y-2.5"
            style={{
              background: "rgba(74,222,128,0.08)",
              border: "1px solid rgba(74,222,128,0.35)",
            }}
          >
            <p className="flex items-center gap-1.5 font-semibold" style={{ color: "#4ade80" }}>
              <ShieldCheck size={14} />
              Yêu cầu duyệt hành động (Human-in-the-loop)
            </p>
            <ul className="space-y-1" style={{ color: "var(--text-primary)" }}>
              {pendingActions.map((act, idx) => (
                <li key={idx}>• {act.label}</li>
              ))}
            </ul>
            {message.pendingPrompt && onApprovePrompt && (
              <div className="flex items-center gap-2 pt-1">
                <button
                  type="button"
                  onClick={() => {
                    setApproved(true);
                    onApprovePrompt(message.pendingPrompt!);
                  }}
                  className="px-3.5 py-1.5 rounded-lg text-xs font-semibold text-white hover:brightness-110 transition"
                  style={{ background: "linear-gradient(135deg, #22c55e, #16a34a)" }}
                >
                  Duyệt &amp; Thực hiện
                </button>
                <button
                  type="button"
                  onClick={() => setApproved(true)}
                  className="px-3 py-1.5 rounded-lg text-xs font-medium hover:bg-white/10 transition"
                  style={{ color: "var(--text-secondary)", border: "1px solid var(--border-default)" }}
                >
                  Bỏ qua
                </button>
              </div>
            )}
          </div>
        )}

        {/* Thẻ hành động khi Agent tự tạo Quiz / Flashcards / Roadmap / File tải xuống */}
        {artifacts.length > 0 && (
          <div className="w-full space-y-1.5">
            {artifacts.map((a) => {
              const meta = artifactMeta(a);
              const Icon = meta.icon;
              const isFile = a.type === "file";
              const isBusy = downloadingId === a.id;

              const inner = (
                <>
                  <div className="flex items-center gap-2.5 min-w-0">
                    <div
                      className="flex items-center justify-center w-8 h-8 rounded-lg flex-shrink-0"
                      style={{ background: "var(--bg-tertiary)" }}
                    >
                      {isBusy ? (
                        <Loader2 size={16} color={meta.color} className="animate-spin" />
                      ) : (
                        <Icon size={16} color={meta.color} />
                      )}
                    </div>
                    <div className="min-w-0 text-left">
                      <p className="text-xs font-semibold truncate" style={{ color: "var(--text-primary)" }}>
                        {a.title}
                      </p>
                      {a.subtitle && (
                        <p className="text-[11px] truncate" style={{ color: "var(--text-secondary)" }}>
                          {a.subtitle}
                        </p>
                      )}
                    </div>
                  </div>
                  <span
                    className="inline-flex items-center gap-1 text-xs font-medium flex-shrink-0"
                    style={{ color: meta.color }}
                  >
                    {isBusy ? "Đang tải..." : meta.cta}
                    {isFile ? <Download size={13} /> : <ArrowRight size={13} />}
                  </span>
                </>
              );

              if (isFile) {
                const isPdf = isPdfArtifact(a);
                const isOpening = previewingId === a.id;
                return (
                  <div
                    key={`${a.type}-${a.id}`}
                    role="button"
                    tabIndex={0}
                    onClick={() => {
                      if (isPdf) {
                        void openPdfPreview(a);
                      } else if (!isBusy) {
                        setDownloadingId(a.id);
                        void downloadExportFile(a.url, a.title).finally(() => setDownloadingId(null));
                      }
                    }}
                    onKeyDown={(e) => {
                      if (e.key === "Enter" || e.key === " ") {
                        e.preventDefault();
                        if (isPdf) void openPdfPreview(a);
                      }
                    }}
                    className="w-full flex flex-wrap sm:flex-nowrap items-center justify-between gap-2.5 sm:gap-3 px-3 sm:px-3.5 py-2.5 rounded-xl transition-all hover:brightness-115 cursor-pointer"
                    style={{
                      background: "var(--bg-secondary)",
                      border: "1px solid var(--border-strong)",
                    }}
                  >
                    <div className="flex items-center gap-2.5 min-w-0">
                      <div
                        className="flex items-center justify-center w-9 h-9 rounded-lg flex-shrink-0"
                        style={{
                          background: isPdf ? "rgba(248,113,113,0.16)" : "var(--bg-tertiary)",
                          border: isPdf ? "1px solid rgba(248,113,113,0.35)" : "1px solid var(--border-subtle)",
                        }}
                      >
                        {isOpening ? (
                          <Loader2 size={16} color="#f87171" className="animate-spin" />
                        ) : (
                          <FileText size={16} color={isPdf ? "#f87171" : meta.color} />
                        )}
                      </div>
                      <div className="min-w-0 text-left">
                        <p className="text-xs font-semibold truncate" style={{ color: "var(--text-primary)" }}>
                          {a.title}
                        </p>
                        <p className="text-[11px] truncate" style={{ color: "var(--text-secondary)" }}>
                          {isPdf ? "Nhấn vào file để xem trực tiếp" : a.subtitle || "Nhấn để tải xuống"}
                        </p>
                      </div>
                    </div>

                    <div className="flex items-center gap-1.5 flex-shrink-0">
                      {isPdf && (
                        <button
                          type="button"
                          disabled={isOpening}
                          onClick={(e) => {
                            e.stopPropagation();
                            void openPdfPreview(a);
                          }}
                          className="inline-flex items-center gap-1 px-2.5 py-1.5 rounded-lg text-xs font-medium hover:brightness-125 transition"
                          style={{
                            background: "rgba(109,94,252,0.18)",
                            border: "1px solid rgba(160,140,255,0.35)",
                            color: "#c4b5fd",
                          }}
                        >
                          {isOpening ? <Loader2 size={12} className="animate-spin" /> : <Eye size={12} />}
                          Xem
                        </button>
                      )}
                      <button
                        type="button"
                        disabled={isBusy}
                        onClick={async (e) => {
                          e.stopPropagation();
                          setDownloadingId(a.id);
                          try {
                            await downloadExportFile(a.url, a.title);
                          } finally {
                            setDownloadingId(null);
                          }
                        }}
                        className="inline-flex items-center gap-1 px-2.5 py-1.5 rounded-lg text-xs font-medium hover:brightness-125 transition"
                        style={{
                          background: "rgba(52,211,153,0.16)",
                          border: "1px solid rgba(52,211,153,0.35)",
                          color: "#34d399",
                        }}
                      >
                        {isBusy ? <Loader2 size={12} className="animate-spin" /> : <Download size={12} />}
                        {isBusy ? "Đang tải..." : "Tải xuống"}
                      </button>
                    </div>
                  </div>
                );
              }

              return (
                <Link
                  key={`${a.type}-${a.id}`}
                  href={a.url}
                  className="flex items-center justify-between gap-3 px-3.5 py-2.5 rounded-xl transition-all hover:brightness-115"
                  style={{
                    background: "var(--bg-secondary)",
                    border: "1px solid var(--border-strong)",
                  }}
                >
                  {inner}
                </Link>
              );
            })}
          </div>
        )}

        {/* Ghi chú bám nguồn nhẹ (chỉ hiện khi SELF_RAG_GROUNDING_CHECK=True và allow_external=False) */}
        {!isUser && message.groundingNote && (
          <div
            className="inline-flex items-center gap-1.5 px-2.5 py-1 rounded-lg text-[11px]"
            style={{
              background: "rgba(245, 158, 11, 0.12)",
              border: "1px solid rgba(245, 158, 11, 0.35)",
              color: "#fcd34d",
            }}
          >
            <span>⚠</span>
            <span>{message.groundingNote}</span>
          </div>
        )}

        {/* Nguồn tham khảo: các đoạn tài liệu hệ thống đã lấy ra để AI trả lời */}
        {sources.length > 0 && (
          <details
            className="w-full rounded-xl text-xs"
            style={{ background: "var(--bg-secondary)", border: "1px solid var(--border-default)" }}
          >
            <summary
              className="cursor-pointer select-none px-3 py-2 flex items-center gap-1.5"
              style={{ color: "var(--text-secondary)" }}
            >
              <FileText size={12} />
              Nguồn tham khảo ({sources.length})
            </summary>
            <ul className="px-3 pb-3 pt-1 space-y-2">
              {sources.map((s, i) => (
                <li
                  key={`${s.document_id}-${s.page ?? "x"}-${i}`}
                  className="px-3 py-2 rounded-lg"
                  style={{ background: "var(--bg-tertiary)", border: "1px solid var(--border-default)" }}
                >
                  <p className="flex items-center gap-2 font-semibold" style={{ color: "var(--text-primary)" }}>
                    <span className="truncate">{s.title}</span>
                    {s.page != null && (
                      <span
                        className="px-1.5 py-0.5 rounded-md text-[10px] font-medium flex-shrink-0"
                        style={{ background: "rgba(99,102,241,0.2)", color: "var(--text-primary)" }}
                      >
                        Trang {s.page}
                      </span>
                    )}
                  </p>
                  <p className="mt-1 leading-relaxed italic" style={{ color: "var(--text-secondary)" }}>
                    {s.snippet}
                  </p>
                </li>
              ))}
            </ul>
          </details>
        )}

        {!streaming && (
          <div className="flex flex-wrap items-center gap-2 px-1">
            <span className="text-[10px]" style={{ color: "var(--text-muted)" }}>
              {formatDate(message.createdAt)}
            </span>

            {!isUser && message.content.trim() && (
              <>
                <button
                  type="button"
                  onClick={toggleSpeak}
                  title={speaking ? "Dừng đọc" : "Đọc to câu trả lời (Voice TTS)"}
                  className="inline-flex items-center gap-1 text-[11px] px-1.5 py-0.5 rounded hover:bg-white/10 transition"
                  style={{ color: speaking ? "#c4b5fd" : "var(--text-muted)" }}
                >
                  {speaking ? <VolumeX size={12} /> : <Volume2 size={12} />}
                  {speaking ? "Dừng" : "Nghe"}
                </button>
                <button
                  type="button"
                  onClick={handleBookmark}
                  disabled={bookmarked}
                  title="Lưu vào Đánh dấu (Bookmark)"
                  className="inline-flex items-center gap-1 text-[11px] px-1.5 py-0.5 rounded hover:bg-white/10 transition"
                  style={{ color: bookmarked ? "#fbbf24" : "var(--text-muted)" }}
                >
                  <Bookmark size={12} fill={bookmarked ? "currentColor" : "none"} />
                  {bookmarked ? "Đã lưu" : "Lưu"}
                </button>
              </>
            )}
          </div>
        )}
      </div>

      {/* Modal xem trước PDF trực tiếp ngay trong ứng dụng */}
      {pdfPreview && (
        <div
          className={`fixed inset-0 z-50 flex items-center justify-center ${pdfFullscreen ? "p-0 sm:p-1.5" : "p-0 sm:p-4 md:p-8"}`}
          style={{ background: "rgba(4, 3, 18, 0.85)", backdropFilter: "blur(6px)" }}
          onClick={closePreview}
        >
          <div
            className={`card-night w-full flex flex-col overflow-hidden transition-all h-dvh rounded-none sm:rounded-2xl ${
              pdfFullscreen ? "sm:max-w-[98vw] sm:h-[96vh]" : "sm:max-w-5xl sm:h-[88vh]"
            }`}
            onClick={(e) => e.stopPropagation()}
          >
            <div
              className="flex items-center justify-between gap-2 sm:gap-3 px-3 sm:px-5 py-2.5 sm:py-3.5 flex-shrink-0 safe-top"
              style={{ borderBottom: "1px solid var(--border-default)" }}
            >
              <div className="flex items-center gap-2 min-w-0">
                <FileText size={17} color="#f87171" className="flex-shrink-0" />
                <p className="text-xs sm:text-sm font-semibold truncate" style={{ color: "var(--text-primary)" }}>
                  {pdfPreview.filename}
                </p>
              </div>
              <div className="flex items-center gap-1.5 sm:gap-2 flex-shrink-0">
                <button
                  type="button"
                  onClick={() => setPdfFullscreen((v) => !v)}
                  className="hidden sm:inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg text-xs font-medium hover:brightness-125 transition cursor-pointer"
                  style={{
                    background: "var(--bg-elevated)",
                    border: "1px solid var(--border-default)",
                    color: "var(--text-primary)",
                  }}
                >
                  {pdfFullscreen ? "Thu gọn" : "Toàn màn hình"}
                </button>
                <a
                  href={pdfPreview.blobUrl}
                  target="_blank"
                  rel="noopener noreferrer"
                  className="inline-flex items-center gap-1 px-2.5 sm:px-3 py-2 sm:py-1.5 rounded-lg text-xs font-medium hover:brightness-125 transition"
                  style={{
                    background: "var(--bg-elevated)",
                    border: "1px solid var(--border-default)",
                    color: "var(--text-primary)",
                  }}
                >
                  <ExternalLink size={13} />
                  <span className="hidden xs:inline sm:inline">Mở tab mới</span>
                </a>
                <button
                  type="button"
                  onClick={() => void downloadExportFile(pdfPreview.url, pdfPreview.filename)}
                  className="inline-flex items-center gap-1 px-2.5 sm:px-3 py-2 sm:py-1.5 rounded-lg text-xs font-semibold text-white hover:brightness-110 transition cursor-pointer"
                  style={{ background: "linear-gradient(135deg, var(--accent-from), var(--accent-to))" }}
                >
                  <Download size={13} />
                  <span>Tải PDF</span>
                </button>
                <button
                  type="button"
                  onClick={closePreview}
                  title="Đóng (Esc)"
                  className="w-10 h-10 sm:w-8 sm:h-8 flex items-center justify-center rounded-lg hover:bg-white/10 transition cursor-pointer"
                  style={{ color: "var(--text-secondary)" }}
                >
                  <X size={16} />
                </button>
              </div>
            </div>
            <div
              className="sm:hidden px-3 py-1.5 text-[11px] flex-shrink-0"
              style={{
                background: "rgba(109, 94, 252, 0.12)",
                borderBottom: "1px solid var(--border-subtle)",
                color: "var(--text-secondary)",
              }}
            >
              Nếu trình duyệt di động không hiển thị PDF trực tiếp, nhấn <strong>Mở tab mới</strong> hoặc <strong>Tải PDF</strong> ở trên.
            </div>
            <iframe
              src={`${pdfPreview.blobUrl}#view=FitH`}
              title={pdfPreview.filename}
              className="flex-1 w-full bg-white"
            />
          </div>
        </div>
      )}
    </div>
  );
}

export const MessageBubble = memo(MessageBubbleImpl);
