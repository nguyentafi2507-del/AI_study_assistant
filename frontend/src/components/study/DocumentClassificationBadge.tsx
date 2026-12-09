"use client";

import Link from "next/link";
import {
  AlertTriangle,
  Ban,
  Check,
  CheckCircle2,
  FolderKanban,
  Loader2,
  RefreshCw,
  ShieldAlert,
  Sparkles,
  X,
} from "lucide-react";
import {
  useApproveDocument,
  useRejectDocument,
  useRetryClassification,
  type DocumentItem,
} from "@/hooks/useDocuments";

const CLASS_META: Record<
  string,
  { label: string; color: string; bg: string; border: string }
> = {
  RELEVANT: {
    label: "Phù hợp",
    color: "#4ade80",
    bg: "rgba(34, 197, 94, 0.14)",
    border: "rgba(74, 222, 128, 0.42)",
  },
  POSSIBLY_RELEVANT: {
    label: "Cần xem xét",
    color: "#fbbf24",
    bg: "rgba(245, 158, 11, 0.14)",
    border: "rgba(251, 191, 36, 0.45)",
  },
  IRRELEVANT: {
    label: "Không phù hợp",
    color: "#fb7185",
    bg: "rgba(244, 63, 94, 0.14)",
    border: "rgba(251, 113, 133, 0.45)",
  },
};

export function DocumentClassificationPanel({
  doc,
  compact = false,
}: {
  doc: DocumentItem;
  compact?: boolean;
}) {
  const approve = useApproveDocument();
  const reject = useRejectDocument();
  const retry = useRetryClassification();
  const busy = approve.isPending || reject.isPending || retry.isPending;

  if (doc.status === "READY" && (!doc.approval_status || doc.approval_status === "APPROVED")) {
    return (
      <div className="flex flex-wrap items-center gap-2 mt-1.5 text-xs">
        <span className="inline-flex items-center gap-1 font-medium" style={{ color: "#4ade80" }}>
          <CheckCircle2 size={12} /> Sẵn sàng
        </span>
        {doc.page_count ? (
          <span style={{ color: "var(--text-muted)" }}>· {doc.page_count} trang</span>
        ) : null}
        {doc.classification && CLASS_META[doc.classification] && (
          <span
            className="px-2 py-0.5 rounded-full text-[10px] font-semibold"
            style={{
              background: CLASS_META[doc.classification].bg,
              border: `1px solid ${CLASS_META[doc.classification].border}`,
              color: CLASS_META[doc.classification].color,
            }}
          >
            {CLASS_META[doc.classification].label}
            {doc.relevance_score != null ? ` · ${Math.round(doc.relevance_score * 100)}%` : ""}
          </span>
        )}
      </div>
    );
  }

  if (
    doc.status === "PENDING" ||
    doc.status === "EXTRACTING" ||
    doc.status === "CLASSIFYING" ||
    doc.status === "PROCESSING"
  ) {
    const label =
      doc.status === "PENDING"
        ? "Đang chờ xử lý..."
        : doc.status === "EXTRACTING"
          ? "Đang trích xuất văn bản / OCR..."
          : doc.status === "CLASSIFYING"
            ? "AI đang phân loại độ phù hợp với không gian..."
            : "Đã duyệt · Đang chia đoạn & nạp vào AI...";
    return (
      <div className="mt-2 space-y-1.5">
        <div className="flex items-center gap-1.5 text-xs" style={{ color: "#c4b5fd" }}>
          <Loader2 size={12} className="animate-spin flex-shrink-0" />
          <span>{label}</span>
        </div>
        <div className="h-1.5 rounded-full overflow-hidden" style={{ background: "var(--bg-tertiary)" }}>
          <div
            className="h-full w-full rounded-full"
            style={{
              background: "linear-gradient(90deg, transparent, var(--accent-from), transparent)",
              backgroundSize: "200% 100%",
              animation: "shimmer 1.4s linear infinite",
            }}
          />
        </div>
      </div>
    );
  }

  if (doc.status === "AWAITING_APPROVAL") {
    const meta = CLASS_META[doc.classification ?? "POSSIBLY_RELEVANT"] ?? CLASS_META.POSSIBLY_RELEVANT;
    const scorePct = doc.relevance_score != null ? Math.round(doc.relevance_score * 100) : null;

    return (
      <div
        className="mt-2.5 rounded-xl p-3 space-y-2.5"
        style={{ background: meta.bg, border: `1px solid ${meta.border}` }}
      >
        <div className="flex flex-wrap items-center justify-between gap-2">
          <span className="inline-flex items-center gap-1.5 text-xs font-bold" style={{ color: meta.color }}>
            <Sparkles size={12} />
            AI đánh giá: {meta.label}
            {scorePct != null ? ` (${scorePct}%)` : ""}
          </span>
          <span
            className="text-[10px] font-semibold uppercase tracking-wider px-2 py-0.5 rounded-full"
            style={{ background: "rgba(8,8,24,0.55)", color: "var(--text-secondary)" }}
          >
            Chờ duyệt
          </span>
        </div>

        {doc.classification_explanation && (
          <p className="text-xs leading-relaxed" style={{ color: "var(--text-primary)" }}>
            {doc.classification_explanation}
          </p>
        )}

        {doc.detected_topics && doc.detected_topics.length > 0 && (
          <div className="flex flex-wrap gap-1">
            {doc.detected_topics.slice(0, compact ? 3 : 5).map((t, idx) => (
              <span
                key={idx}
                className="px-2 py-0.5 rounded-md text-[10px] font-medium"
                style={{
                  background: "rgba(8,8,24,0.55)",
                  border: "1px solid var(--border-subtle)",
                  color: "var(--text-secondary)",
                }}
              >
                {t}
              </span>
            ))}
          </div>
        )}

        {doc.suggested_workspace_id && doc.suggested_workspace_name && (
          <div
            className="flex items-center justify-between gap-2 px-2.5 py-1.5 rounded-lg text-[11px]"
            style={{ background: "rgba(8,8,24,0.55)", border: "1px solid var(--border-subtle)" }}
          >
            <span className="truncate" style={{ color: "var(--text-secondary)" }}>
              Gợi ý hợp hơn với:{" "}
              <strong style={{ color: "#e9d5ff" }}>{doc.suggested_workspace_name}</strong>
            </span>
            <Link
              href={`/workspaces/${doc.suggested_workspace_id}`}
              className="inline-flex items-center gap-1 font-semibold flex-shrink-0 hover:underline"
              style={{ color: "#c4b5fd" }}
            >
              <FolderKanban size={11} />
              Xem
            </Link>
          </div>
        )}

        <div className="flex flex-wrap items-center gap-2 pt-0.5">
          <button
            type="button"
            disabled={busy}
            onClick={() => approve.mutate(doc.id)}
            className="inline-flex items-center gap-1 px-3 py-1.5 rounded-lg text-xs font-semibold text-white transition hover:opacity-90 disabled:opacity-50 cursor-pointer"
            style={{ background: "linear-gradient(135deg, #16a34a, #22c55e)" }}
          >
            <Check size={13} />
            Duyệt & Nạp AI
          </button>
          <button
            type="button"
            disabled={busy}
            onClick={() => reject.mutate(doc.id)}
            className="inline-flex items-center gap-1 px-3 py-1.5 rounded-lg text-xs font-semibold transition hover:bg-red-500/20 disabled:opacity-50 cursor-pointer"
            style={{
              background: "rgba(239, 68, 68, 0.14)",
              border: "1px solid rgba(248, 113, 113, 0.4)",
              color: "#fecaca",
            }}
          >
            <X size={13} />
            Từ chối
          </button>
          <button
            type="button"
            disabled={busy}
            onClick={() => retry.mutate(doc.id)}
            title="Phân loại lại"
            className="inline-flex items-center gap-1 px-2.5 py-1.5 rounded-lg text-xs font-medium hover:bg-white/10 disabled:opacity-50 cursor-pointer"
            style={{ color: "var(--text-secondary)", border: "1px solid var(--border-subtle)" }}
          >
            <RefreshCw size={12} />
            {!compact && "Phân loại lại"}
          </button>
        </div>
      </div>
    );
  }

  if (doc.status === "CLASSIFICATION_FAILED") {
    return (
      <div
        className="mt-2 rounded-xl p-3 space-y-2"
        style={{
          background: "rgba(245, 158, 11, 0.10)",
          border: "1px solid rgba(251, 191, 36, 0.4)",
        }}
      >
        <div className="flex items-center gap-1.5 text-xs font-bold" style={{ color: "#fde68a" }}>
          <AlertTriangle size={13} />
          Phân loại thất bại
        </div>
        {doc.error_message && (
          <p className="text-[11px] line-clamp-2" style={{ color: "var(--text-secondary)" }}>
            {doc.error_message}
          </p>
        )}
        <div className="flex flex-wrap items-center gap-2">
          <button
            type="button"
            disabled={busy}
            onClick={() => retry.mutate(doc.id)}
            className="inline-flex items-center gap-1 px-2.5 py-1.5 rounded-lg text-xs font-semibold text-white cursor-pointer"
            style={{ background: "linear-gradient(135deg, var(--accent-from), var(--accent-to))" }}
          >
            <RefreshCw size={12} />
            Thử phân loại lại
          </button>
          <button
            type="button"
            disabled={busy}
            onClick={() => approve.mutate(doc.id)}
            className="inline-flex items-center gap-1 px-2.5 py-1.5 rounded-lg text-xs font-semibold hover:bg-white/10 cursor-pointer"
            style={{ color: "#86efac", border: "1px solid rgba(74,222,128,0.35)" }}
          >
            <Check size={12} />
            Duyệt thủ công
          </button>
        </div>
      </div>
    );
  }

  if (doc.status === "REJECTED") {
    return (
      <div className="mt-2 flex flex-wrap items-center justify-between gap-2 text-xs">
        <span className="inline-flex items-center gap-1 font-medium" style={{ color: "#fca5a5" }}>
          <Ban size={12} /> Đã từ chối (AI không truy xuất)
        </span>
        <button
          type="button"
          disabled={busy}
          onClick={() => approve.mutate(doc.id)}
          className="text-[11px] font-semibold hover:underline cursor-pointer"
          style={{ color: "#c4b5fd" }}
        >
          Duyệt lại
        </button>
      </div>
    );
  }

  // ERROR
  return (
    <div className="mt-2 space-y-1.5">
      <div className="flex items-center gap-1 text-xs font-semibold" style={{ color: "#fca5a5" }}>
        <ShieldAlert size={12} /> Xử lý lỗi
      </div>
      {doc.error_message && (
        <p className="text-[11px] line-clamp-2" style={{ color: "var(--text-muted)" }}>
          {doc.error_message}
        </p>
      )}
      <button
        type="button"
        disabled={busy}
        onClick={() => retry.mutate(doc.id)}
        className="inline-flex items-center gap-1 px-2.5 py-1 rounded-lg text-[11px] font-semibold hover:bg-white/10 cursor-pointer"
        style={{ color: "#c4b5fd", border: "1px solid var(--border-default)" }}
      >
        <RefreshCw size={11} /> Thử lại
      </button>
    </div>
  );
}
