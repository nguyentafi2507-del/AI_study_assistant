"use client";

import { useEffect, useState } from "react";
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
  CheckCircle2,
  Download,
  ExternalLink,
  Eye,
  FileQuestion,
  FileText,
  ListChecks,
  Loader2,
  Map,
  ShieldCheck,
  Sparkles,
  Star,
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

export function MessageBubble({
  message,
  streaming = false,
  conversationId,
  onApprovePrompt,
}: MessageBubbleProps) {
  const [downloadingId, setDownloadingId] = useState<string | null>(null);
  const [previewingId, setPreviewingId] = useState<string | null>(null);
  const [pdfPreview, setPdfPreview] = useState<{ blobUrl: string; filename: string; url: string } | null>(null);
  const [speaking, setSpeaking] = useState(false);
  const [approved, setApproved] = useState(false);
  const [bookmarked, setBookmarked] = useState(false);
  const createBookmark = useCreateBookmark();
  const isUser = message.role === "user";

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
    const plain = message.content.replace(/[#*`$>]/g, " ").replace(/\s+/g, " ").trim();
    const utter = new SpeechSynthesisUtterance(plain);
    utter.lang = "vi-VN";
    utter.onend = () => setSpeaking(false);
    utter.onerror = () => setSpeaking(false);
    setSpeaking(true);
    window.speechSynthesis.speak(utter);
  };

  const handleBookmark = () => {
    if (bookmarked || !message.content.trim()) return;
    const firstLine = message.content.split("\n").find((l) => l.trim()) || "Kiến thức quan trọng";
    const title = firstLine.replace(/[#*`]/g, "").trim().slice(0, 80);
    createBookmark.mutate(
      { title, content: message.content, conversation_id: conversationId },
      { onSuccess: () => setBookmarked(true) }
    );
  };

  useEffect(() => {
    return () => {
      if (pdfPreview?.blobUrl) window.URL.revokeObjectURL(pdfPreview.blobUrl);
    };
  }, [pdfPreview]);

  const closePreview = () => {
    if (pdfPreview?.blobUrl) window.URL.revokeObjectURL(pdfPreview.blobUrl);
    setPdfPreview(null);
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
  const toolSteps = !isUser ? message.toolSteps ?? [] : [];
  const artifacts = !isUser ? message.artifacts ?? [] : [];
  const planSteps = !isUser ? message.planSteps ?? [] : [];
  const pendingActions = !isUser ? message.pendingActions ?? [] : [];
  const evaluation = !isUser ? message.evaluation : undefined;

  return (
    <div
      className={cn(
        "flex gap-3 animate-fade-in",
        isUser ? "flex-row-reverse" : "flex-row"
      )}
    >
      {/* Avatar */}
      {isUser ? (
        <div
          className="flex items-center justify-center w-8 h-8 rounded-full flex-shrink-0 mt-1"
          style={{
            background: "linear-gradient(135deg, var(--accent-from), var(--accent-to))",
            border: "1px solid var(--border-default)",
          }}
        >
          <User size={14} color="white" />
        </div>
      ) : (
        <MoonLogo size={34} className="mt-0.5" />
      )}

      {/* Bubble */}
      <div className={cn("flex flex-col gap-1.5 max-w-[78%]", isUser ? "items-end" : "items-start")}>
        {/* Kế hoạch thực hiện từ Planner Agent */}
        {planSteps.length > 0 && (
          <div
            className="w-full rounded-xl px-3.5 py-2.5 text-xs"
            style={{
              background: "rgba(109,94,252,0.10)",
              border: "1px solid rgba(160,140,255,0.28)",
            }}
          >
            <p className="flex items-center gap-1.5 font-semibold mb-1.5" style={{ color: "#c4b5fd" }}>
              <ListChecks size={13} />
              Kế hoạch thực hiện (Planner Agent)
            </p>
            <ol className="space-y-1 list-decimal pl-4" style={{ color: "var(--text-secondary)" }}>
              {planSteps.map((st, idx) => (
                <li key={idx}>{st}</li>
              ))}
            </ol>
          </div>
        )}

        {/* Các bước công cụ LangGraph Agent đang chạy / đã hoàn thành */}
        {toolSteps.length > 0 && (
          <div className="flex flex-wrap gap-1.5">
            {toolSteps.map((step, i) => {
              const running = step.status === "running";
              return (
                <span
                  key={`${step.tool}-${i}`}
                  className="inline-flex items-center gap-1.5 px-2.5 py-1 rounded-full text-[11px] font-medium"
                  style={{
                    background: running ? "rgba(99,102,241,0.16)" : "var(--bg-secondary)",
                    border: running
                      ? "1px solid rgba(99,102,241,0.35)"
                      : "1px solid var(--border-default)",
                    color: running ? "#a5b4fc" : "var(--text-secondary)",
                  }}
                >
                  {running ? (
                    <Loader2 size={11} className="animate-spin" />
                  ) : (
                    <CheckCircle2 size={11} color="#4ade80" />
                  )}
                  {step.label}
                </span>
              );
            })}
          </div>
        )}

        {(message.content || isUser || (streaming && toolSteps.length === 0)) && (
          <div
            className={cn("rounded-2xl px-4 py-3 text-sm shadow-sm")}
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
              <p className="whitespace-pre-wrap leading-relaxed">{message.content}</p>
            ) : (
              <div>
                <Markdown content={message.content} />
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
                    className="w-full flex items-center justify-between gap-3 px-3.5 py-2.5 rounded-xl transition-all hover:brightness-115 cursor-pointer"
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

            {evaluation && (
              <span
                className="inline-flex items-center gap-1 text-[10px] px-2 py-0.5 rounded-full"
                style={{
                  background: "rgba(109,94,252,0.14)",
                  border: "1px solid rgba(160,140,255,0.28)",
                  color: "#c4b5fd",
                }}
                title={evaluation.feedback}
              >
                <Star size={10} fill="currentColor" />
                Eval {evaluation.overall_score}/10
              </span>
            )}
          </div>
        )}
      </div>

      {/* Modal xem trước PDF trực tiếp ngay trong ứng dụng */}
      {pdfPreview && (
        <div
          className="fixed inset-0 z-50 flex items-center justify-center p-4 md:p-8"
          style={{ background: "rgba(4, 3, 18, 0.82)", backdropFilter: "blur(6px)" }}
          onClick={closePreview}
        >
          <div
            className="card-night w-full max-w-5xl h-[88vh] flex flex-col overflow-hidden"
            onClick={(e) => e.stopPropagation()}
          >
            <div
              className="flex items-center justify-between gap-3 px-5 py-3.5 flex-shrink-0"
              style={{ borderBottom: "1px solid var(--border-default)" }}
            >
              <div className="flex items-center gap-2.5 min-w-0">
                <FileText size={18} color="#f87171" className="flex-shrink-0" />
                <p className="text-sm font-semibold truncate" style={{ color: "var(--text-primary)" }}>
                  {pdfPreview.filename}
                </p>
              </div>
              <div className="flex items-center gap-2 flex-shrink-0">
                <a
                  href={pdfPreview.blobUrl}
                  target="_blank"
                  rel="noopener noreferrer"
                  className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg text-xs font-medium hover:brightness-125 transition"
                  style={{
                    background: "var(--bg-elevated)",
                    border: "1px solid var(--border-default)",
                    color: "var(--text-primary)",
                  }}
                >
                  <ExternalLink size={13} />
                  Mở tab mới
                </a>
                <button
                  type="button"
                  onClick={() => void downloadExportFile(pdfPreview.url, pdfPreview.filename)}
                  className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg text-xs font-semibold text-white hover:brightness-110 transition"
                  style={{ background: "linear-gradient(135deg, var(--accent-from), var(--accent-to))" }}
                >
                  <Download size={13} />
                  Tải PDF
                </button>
                <button
                  type="button"
                  onClick={closePreview}
                  title="Đóng"
                  className="p-1.5 rounded-lg hover:bg-white/10 transition"
                  style={{ color: "var(--text-secondary)" }}
                >
                  <X size={16} />
                </button>
              </div>
            </div>
            <iframe
              src={pdfPreview.blobUrl}
              title={pdfPreview.filename}
              className="flex-1 w-full bg-white"
            />
          </div>
        </div>
      )}
    </div>
  );
}
