"use client";

import { useState } from "react";
import Link from "next/link";
import ReactMarkdown from "react-markdown";
import type { AgentArtifact, ChatMessage } from "@/store/chatStore";
import { downloadExportFile } from "@/lib/exportFile";
import { MoonLogo } from "@/components/brand/MoonLogo";
import { cn, formatDate } from "@/lib/utils";
import {
  ArrowRight,
  Brain,
  CheckCircle2,
  Download,
  FileQuestion,
  FileText,
  Loader2,
  Map,
  Sparkles,
  User,
} from "lucide-react";

interface MessageBubbleProps {
  message: ChatMessage;
  streaming?: boolean; // câu trả lời đang được gõ: hiện con trỏ nhấp nháy, ẩn giờ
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

export function MessageBubble({ message, streaming = false }: MessageBubbleProps) {
  const [downloadingId, setDownloadingId] = useState<string | null>(null);
  const isUser = message.role === "user";
  const sources = !isUser ? message.sources ?? [] : [];
  const toolSteps = !isUser ? message.toolSteps ?? [] : [];
  const artifacts = !isUser ? message.artifacts ?? [] : [];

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
              <div className="prose-chat">
                <ReactMarkdown>{message.content}</ReactMarkdown>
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
                return (
                  <button
                    key={`${a.type}-${a.id}`}
                    type="button"
                    disabled={isBusy}
                    onClick={async () => {
                      setDownloadingId(a.id);
                      try {
                        await downloadExportFile(a.url, a.title);
                      } finally {
                        setDownloadingId(null);
                      }
                    }}
                    className="w-full flex items-center justify-between gap-3 px-3.5 py-2.5 rounded-xl transition-all hover:brightness-115 cursor-pointer"
                    style={{
                      background: "var(--bg-secondary)",
                      border: "1px solid var(--border-strong)",
                    }}
                  >
                    {inner}
                  </button>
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
          <span className="text-[10px] px-1" style={{ color: "var(--text-muted)" }}>
            {formatDate(message.createdAt)}
          </span>
        )}
      </div>
    </div>
  );
}
