"use client";

import Link from "next/link";
import { Bookmark, ExternalLink, RefreshCw, Trash2 } from "lucide-react";
import { Markdown } from "@/components/study/Markdown";
import { useBookmarks, useDeleteBookmark } from "@/hooks/useWorkspace";
import { formatDate } from "@/lib/utils";

export function BookmarksTab() {
  const bookmarks = useBookmarks(true);
  const deleteBookmark = useDeleteBookmark();

  return (
    <section className="card-night p-5 space-y-4">
      <div>
        <h2 className="text-sm font-semibold flex items-center gap-2" style={{ color: "var(--text-primary)" }}>
          <Bookmark size={16} color="#fbbf24" />
          Kiến thức &amp; Câu trả lời đã đánh dấu
        </h2>
        <p className="text-xs mt-0.5" style={{ color: "var(--text-muted)" }}>
          Các nội dung bạn đã bấm Lưu từ khung trò chuyện AI (tự động chống lưu trùng).
        </p>
      </div>

      {bookmarks.isLoading ? (
        <div className="space-y-3">
          {[1, 2, 3].map((i) => (
            <div key={i} className="h-24 rounded-xl animate-pulse" style={{ background: "var(--bg-elevated)" }} />
          ))}
        </div>
      ) : bookmarks.isError ? (
        <div
          className="flex items-center justify-between gap-3 p-4 rounded-xl text-xs"
          style={{ background: "var(--bg-elevated)", border: "1px solid var(--border-default)" }}
        >
          <span>Không tải được danh sách đánh dấu.</span>
          <button
            type="button"
            onClick={() => bookmarks.refetch()}
            className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg font-medium hover:bg-white/10"
            style={{ border: "1px solid var(--border-default)" }}
          >
            <RefreshCw size={12} /> Thử lại
          </button>
        </div>
      ) : (bookmarks.data?.length ?? 0) === 0 ? (
        <p className="text-xs py-6 text-center" style={{ color: "var(--text-muted)" }}>
          Chưa có đánh dấu nào — nhấn nút Lưu bên dưới bất kỳ câu trả lời AI nào để giữ lại tại đây.
        </p>
      ) : (
        <div className="space-y-3">
          {bookmarks.data!.map((bm) => (
            <article
              key={bm.id}
              className="rounded-xl p-4 space-y-2.5"
              style={{ background: "var(--bg-secondary)", border: "1px solid var(--border-subtle)" }}
            >
              <div className="flex items-start justify-between gap-3">
                <div className="min-w-0">
                  <h3 className="text-sm font-semibold truncate" style={{ color: "var(--text-primary)" }}>
                    {bm.title}
                  </h3>
                  <div className="flex flex-wrap items-center gap-2 mt-1 text-[11px]" style={{ color: "var(--text-muted)" }}>
                    <span>{formatDate(bm.created_at)}</span>
                    {bm.conversation_id && bm.conversation_exists ? (
                      <Link
                        href={`/chat/${bm.conversation_id}`}
                        className="inline-flex items-center gap-1 underline hover:brightness-125"
                        style={{ color: "#c4b5fd" }}
                      >
                        <ExternalLink size={11} />
                        Mở lại cuộc trò chuyện
                      </Link>
                    ) : bm.conversation_id ? (
                      <span className="italic">(Cuộc trò chuyện gốc không còn tồn tại)</span>
                    ) : null}
                  </div>
                </div>
                <button
                  type="button"
                  onClick={() => deleteBookmark.mutate(bm.id)}
                  title="Xóa đánh dấu"
                  className="p-2 rounded-lg hover:bg-red-500/15 transition flex-shrink-0"
                  style={{ color: "var(--text-muted)" }}
                >
                  <Trash2 size={14} />
                </button>
              </div>

              <div className="text-xs max-h-64 overflow-y-auto pr-1" style={{ color: "var(--text-secondary)" }}>
                <Markdown content={bm.content} />
              </div>

              {bm.tags.length > 0 && (
                <div className="flex flex-wrap gap-1.5 pt-1">
                  {bm.tags.map((tag, idx) => (
                    <span
                      key={`${tag}-${idx}`}
                      className="px-2 py-0.5 rounded-full text-[10px]"
                      style={{ background: "rgba(109,94,252,0.16)", color: "#c4b5fd" }}
                    >
                      #{tag}
                    </span>
                  ))}
                </div>
              )}
            </article>
          ))}
        </div>
      )}
    </section>
  );
}
