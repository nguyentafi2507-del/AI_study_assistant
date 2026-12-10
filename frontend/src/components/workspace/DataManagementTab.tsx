"use client";

import { useRef, useState } from "react";
import toast from "react-hot-toast";
import {
  AlertTriangle,
  DatabaseBackup,
  Download,
  Loader2,
  RefreshCw,
  RotateCcw,
  Trash2,
  Upload,
} from "lucide-react";
import { usePurgeTrash, useRestoreTrash, useTrash, type TrashItem } from "@/hooks/useWorkspace";
import api from "@/lib/api";
import { downloadExportFile } from "@/lib/exportFile";
import { formatDate } from "@/lib/utils";

const TRASH_TYPE_LABEL: Record<string, string> = {
  document: "Tài liệu",
  quiz: "Quiz",
  flashcards: "Flashcards",
  learning_path: "Lộ trình học",
};

interface RestoreSummary {
  restored_memory: boolean;
  restored_goals: number;
  skipped_goals: number;
  restored_bookmarks: number;
  skipped_bookmarks: number;
  skip_reasons: string[];
}

export function DataManagementTab() {
  const trash = useTrash(true);
  const restoreTrash = useRestoreTrash();
  const purgeTrash = usePurgeTrash();

  const [confirmPurge, setConfirmPurge] = useState<TrashItem | null>(null);
  const [backingUp, setBackingUp] = useState(false);
  const [restoring, setRestoring] = useState(false);
  const [restoreSummary, setRestoreSummary] = useState<RestoreSummary | null>(null);
  const fileRef = useRef<HTMLInputElement>(null);

  const handleBackup = async () => {
    setBackingUp(true);
    try {
      await downloadExportFile("/workspace/backup", "moon_backup.json");
      toast.success("Đã tải xuống file sao lưu JSON");
    } catch {
      toast.error("Tạo file sao lưu thất bại");
    } finally {
      setBackingUp(false);
    }
  };

  const handleRestoreFile = async (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    if (!file) return;
    if (file.size > 5 * 1024 * 1024) {
      toast.error("File sao lưu vượt quá giới hạn 5 MB.");
      e.target.value = "";
      return;
    }
    setRestoring(true);
    setRestoreSummary(null);
    try {
      const text = await file.text();
      const parsed = JSON.parse(text);
      const { data } = await api.post<RestoreSummary>("/workspace/restore", parsed);
      setRestoreSummary(data);
      toast.success(
        `Đã khôi phục (gộp): ${data.restored_goals} mục tiêu, ${data.restored_bookmarks} đánh dấu`
      );
    } catch (err: any) {
      const detail = err?.response?.data?.detail;
      toast.error(typeof detail === "string" ? detail : "File sao lưu không hợp lệ hoặc bị hỏng.");
    } finally {
      setRestoring(false);
      e.target.value = "";
    }
  };

  return (
    <div className="space-y-6">
      {/* ─── Khối 1: Thùng rác ─── */}
      <section id="trash-section" className="card-night p-5 space-y-4">
        <div>
          <h2 className="text-sm font-semibold flex items-center gap-2" style={{ color: "var(--text-primary)" }}>
            <Trash2 size={16} color="#f87171" />
            Thùng rác
          </h2>
          <p className="text-xs mt-0.5" style={{ color: "var(--text-muted)" }}>
            Nội dung đã xóa mềm không xuất hiện trong tìm kiếm hay câu trả lời AI. Xóa vĩnh viễn sẽ dọn cả file gốc và vector tìm kiếm.
          </p>
        </div>

        {trash.isLoading ? (
          <div className="space-y-2">
            {[1, 2].map((i) => (
              <div key={i} className="h-14 rounded-xl animate-pulse" style={{ background: "var(--bg-elevated)" }} />
            ))}
          </div>
        ) : trash.isError ? (
          <div
            className="flex items-center justify-between gap-3 p-4 rounded-xl text-xs"
            style={{ background: "var(--bg-elevated)", border: "1px solid var(--border-default)" }}
          >
            <span>Không tải được danh sách thùng rác.</span>
            <button
              type="button"
              onClick={() => trash.refetch()}
              className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg font-medium hover:bg-white/10"
              style={{ border: "1px solid var(--border-default)" }}
            >
              <RefreshCw size={12} /> Thử lại
            </button>
          </div>
        ) : (trash.data?.length ?? 0) === 0 ? (
          <p className="text-xs py-5 text-center" style={{ color: "var(--text-muted)" }}>
            Thùng rác đang trống.
          </p>
        ) : (
          <div className="space-y-2">
            {trash.data!.map((item) => (
              <div
                key={`${item.item_type}-${item.id}`}
                className="flex flex-wrap items-center justify-between gap-3 rounded-xl px-4 py-3"
                style={{ background: "var(--bg-secondary)", border: "1px solid var(--border-subtle)" }}
              >
                <div className="min-w-0">
                  <p className="text-xs font-semibold truncate" style={{ color: "var(--text-primary)" }}>
                    {item.title}
                  </p>
                  <p className="text-[11px] mt-0.5" style={{ color: "var(--text-muted)" }}>
                    Loại: {TRASH_TYPE_LABEL[item.item_type] || item.item_type}
                    {item.workspace_name ? ` · Không gian: ${item.workspace_name}` : ""}
                    {item.deleted_at ? ` · Đã xóa: ${formatDate(item.deleted_at)}` : ""}
                  </p>
                </div>
                <div className="flex items-center gap-2 flex-shrink-0">
                  <button
                    type="button"
                    disabled={restoreTrash.isPending}
                    onClick={() => restoreTrash.mutate({ item_type: item.item_type, item_id: item.id })}
                    className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg text-xs font-medium hover:brightness-125 transition"
                    style={{
                      background: "rgba(74,222,128,0.14)",
                      border: "1px solid rgba(74,222,128,0.35)",
                      color: "#4ade80",
                    }}
                  >
                    <RotateCcw size={12} />
                    Khôi phục
                  </button>
                  <button
                    type="button"
                    onClick={() => setConfirmPurge(item)}
                    className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg text-xs font-medium hover:brightness-125 transition"
                    style={{
                      background: "rgba(248,113,113,0.14)",
                      border: "1px solid rgba(248,113,113,0.35)",
                      color: "#f87171",
                    }}
                  >
                    <Trash2 size={12} />
                    Xóa vĩnh viễn
                  </button>
                </div>
              </div>
            ))}
          </div>
        )}
      </section>

      {/* ─── Khối 2: Sao lưu & Khôi phục JSON ─── */}
      <section id="backup-section" className="card-night p-5 space-y-4">
        <div>
          <h2 className="text-sm font-semibold flex items-center gap-2" style={{ color: "var(--text-primary)" }}>
            <DatabaseBackup size={16} color="#60a5fa" />
            Sao lưu &amp; Khôi phục dữ liệu (JSON)
          </h2>
          <p className="text-xs mt-1 leading-relaxed" style={{ color: "var(--text-muted)" }}>
            <strong>File sao lưu gồm:</strong> Bộ nhớ AI &amp; ngôn ngữ mặc định, Mục tiêu học tập, và các Đánh dấu chưa xóa.{" "}
            <strong>Không gồm:</strong> tệp tài liệu gốc (PDF/ảnh), vector tìm kiếm Qdrant, mục trong thùng rác hay mật khẩu/API key.
            Khôi phục luôn chạy ở chế độ <strong>gộp (merge)</strong> và tự bỏ qua bản ghi trùng lặp.
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-3">
          <button
            type="button"
            disabled={backingUp}
            onClick={handleBackup}
            className="inline-flex items-center gap-2 px-4 py-2 rounded-xl text-xs font-semibold text-white hover:brightness-110 transition disabled:opacity-50"
            style={{ background: "linear-gradient(135deg, var(--accent-from), var(--accent-to))" }}
          >
            {backingUp ? <Loader2 size={14} className="animate-spin" /> : <Download size={14} />}
            Tải xuống bản sao lưu JSON
          </button>

          <input ref={fileRef} type="file" accept="application/json,.json" className="hidden" onChange={handleRestoreFile} />
          <button
            type="button"
            disabled={restoring}
            onClick={() => fileRef.current?.click()}
            className="inline-flex items-center gap-2 px-4 py-2 rounded-xl text-xs font-medium hover:bg-white/10 transition disabled:opacity-50"
            style={{ border: "1px solid var(--border-default)", color: "var(--text-primary)" }}
          >
            {restoring ? <Loader2 size={14} className="animate-spin" /> : <Upload size={14} />}
            Khôi phục từ file JSON (gộp)
          </button>
        </div>

        {restoreSummary && (
          <div
            className="rounded-xl p-3.5 text-xs space-y-1"
            style={{ background: "rgba(74,222,128,0.08)", border: "1px solid rgba(74,222,128,0.3)", color: "var(--text-primary)" }}
          >
            <p className="font-semibold" style={{ color: "#4ade80" }}>Kết quả khôi phục:</p>
            <p>
              • Bộ nhớ AI: {restoreSummary.restored_memory ? "Đã cập nhật" : "Không thay đổi"} · Mục tiêu: +{restoreSummary.restored_goals} (bỏ qua {restoreSummary.skipped_goals}) · Đánh dấu: +{restoreSummary.restored_bookmarks} (bỏ qua {restoreSummary.skipped_bookmarks})
            </p>
            {restoreSummary.skip_reasons.map((r, idx) => (
              <p key={idx} style={{ color: "var(--text-secondary)" }}>• {r}</p>
            ))}
          </div>
        )}
      </section>

      {/* Modal xác nhận xóa vĩnh viễn không thể hoàn tác */}
      {confirmPurge && (
        <div
          className="fixed inset-0 z-50 flex items-center justify-center p-4"
          style={{ background: "rgba(4, 3, 18, 0.78)", backdropFilter: "blur(6px)" }}
          onClick={() => setConfirmPurge(null)}
        >
          <div
            className="card-night w-full max-w-md p-5 space-y-4"
            onClick={(e) => e.stopPropagation()}
          >
            <div className="flex items-start gap-3">
              <AlertTriangle size={20} color="#f87171" className="flex-shrink-0 mt-0.5" />
              <div className="space-y-1">
                <h3 className="text-sm font-semibold" style={{ color: "var(--text-primary)" }}>
                  Xác nhận xóa vĩnh viễn?
                </h3>
                <p className="text-xs leading-relaxed" style={{ color: "var(--text-secondary)" }}>
                  Hành động này <strong>không thể hoàn tác</strong>. Mục{" "}
                  <strong>{confirmPurge.title}</strong> ({TRASH_TYPE_LABEL[confirmPurge.item_type] || confirmPurge.item_type})
                  cùng toàn bộ dữ liệu liên quan sẽ bị xóa hoàn toàn.
                </p>
              </div>
            </div>
            <div className="flex items-center justify-end gap-2">
              <button
                type="button"
                onClick={() => setConfirmPurge(null)}
                className="px-3.5 py-2 rounded-xl text-xs font-medium hover:bg-white/10"
                style={{ border: "1px solid var(--border-default)", color: "var(--text-secondary)" }}
              >
                Hủy
              </button>
              <button
                type="button"
                disabled={purgeTrash.isPending}
                onClick={() => {
                  const target = confirmPurge;
                  setConfirmPurge(null);
                  purgeTrash.mutate({ item_type: target.item_type, item_id: target.id });
                }}
                className="px-3.5 py-2 rounded-xl text-xs font-semibold text-white hover:brightness-110"
                style={{ background: "#dc2626" }}
              >
                Xóa vĩnh viễn
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
