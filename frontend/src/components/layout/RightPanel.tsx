"use client";

import { useRef, useState } from "react";
import { Upload, FileText, Trash2, Loader2, Check, X } from "lucide-react";
import toast from "react-hot-toast";
import {
  useConversationDocuments,
  useUploadDocument,
  useDeleteDocument,
  DocumentItem,
} from "@/hooks/useDocuments";
import { useChatStore } from "@/store/chatStore";

const MAX_SIZE = 50 * 1024 * 1024; // 50MB

// Phải khớp với ALLOWED_EXTENSIONS của backend (core/document_extractor.py)
const ALLOWED_EXTS = [".pdf", ".docx", ".txt", ".md", ".markdown", ".epub", ".png", ".jpg", ".jpeg", ".tif", ".tiff", ".bmp"];
const isAllowed = (name: string) => ALLOWED_EXTS.some((e) => name.toLowerCase().endsWith(e));

function ProgressTrack({ children }: { children: React.ReactNode }) {
  return (
    <div className="h-2 rounded-full overflow-hidden" style={{ background: "var(--bg-tertiary)" }}>
      {children}
    </div>
  );
}

function StatusLine({ doc }: { doc: DocumentItem }) {
  if (doc.status === "READY") {
    return (
      <div className="flex items-center gap-1 text-xs mt-1" style={{ color: "var(--success)" }}>
        <Check size={12} /> Sẵn sàng
        {doc.page_count ? (
          <span style={{ color: "var(--text-muted)" }}> · {doc.page_count} trang</span>
        ) : null}
      </div>
    );
  }

  if (doc.status === "ERROR") {
    return (
      <div className="mt-1">
        <div className="flex items-center gap-1 text-xs" style={{ color: "var(--error)" }}>
          <X size={12} /> Xử lý lỗi
        </div>
        {doc.error_message && (
          <p className="text-[11px] mt-0.5 line-clamp-2" style={{ color: "var(--text-muted)" }}>
            {doc.error_message}
          </p>
        )}
      </div>
    );
  }

  return (
    <div className="mt-1.5">
      <div className="text-xs mb-1" style={{ color: "var(--text-muted)" }}>
        {doc.status === "PENDING" ? "Đang chờ xử lý..." : "Đang xử lý (ảnh scan có thể lâu hơn)..."}
      </div>
      <ProgressTrack>
        <div
          className="h-full w-full rounded-full"
          style={{
            background: "linear-gradient(90deg, transparent, var(--accent-from), transparent)",
            backgroundSize: "200% 100%",
            animation: "shimmer 1.4s linear infinite",
          }}
        />
      </ProgressTrack>
    </div>
  );
}

export function RightPanel() {
  const inputRef = useRef<HTMLInputElement>(null);
  const [dragging, setDragging] = useState(false);

  // Phiên đang mở (null nếu chưa có phiên nào hợp lệ)
  const conversationId = useChatStore((s) =>
    s.conversations.some((c) => c.id === s.activeConversationId) ? s.activeConversationId : null
  );

  const { documents, isLoading } = useConversationDocuments(conversationId);
  const upload = useUploadDocument();
  const remove = useDeleteDocument();

  const canUpload = !!conversationId && !upload.isPending;

  const handleFiles = async (files: FileList | File[]) => {
    if (!conversationId) {
      toast.error("Hãy tạo hoặc mở một đoạn chat trước khi upload");
      return;
    }
    for (const file of Array.from(files)) {
      if (!isAllowed(file.name)) {
        toast.error(`"${file.name}" không thuộc định dạng được hỗ trợ (PDF, Word, TXT/MD, EPUB, ảnh)`);
        continue;
      }
      if (file.size > MAX_SIZE) {
        toast.error(`"${file.name}" vượt quá 50MB`);
        continue;
      }
      try {
        await upload.mutateAsync({ file, conversationId });
      } catch {}
    }
  };

  const handleDelete = (doc: DocumentItem) => {
    if (window.confirm(`Xóa tài liệu "${doc.title}"?`)) remove.mutate(doc.id);
  };

  return (
    <aside
      className="flex flex-col h-full flex-shrink-0 overflow-hidden"
      style={{
        width: "var(--right-panel-width)",
        background:
          "radial-gradient(240px 200px at 50% 108%, rgba(109,94,252,0.16), transparent 70%), linear-gradient(180deg, rgba(13,13,38,0.88) 0%, rgba(10,10,32,0.92) 100%)",
        borderLeft: "1px solid var(--border-default)",
        backdropFilter: "blur(10px)",
      }}
    >
      <div className="px-4 py-4" style={{ borderBottom: "1px solid var(--border-subtle)" }}>
        <h2 className="text-sm font-semibold" style={{ color: "var(--text-primary)" }}>
          Tài liệu của đoạn chat này
        </h2>
        <p className="text-[11px] mt-0.5" style={{ color: "var(--text-muted)" }}>
          Chỉ đoạn chat này thấy và dùng các tài liệu bên dưới
        </p>
      </div>

      {/* Vùng kéo thả + thanh upload */}
      <div className="p-4">
        <div
          onClick={() => canUpload && inputRef.current?.click()}
          onDragOver={(e) => {
            e.preventDefault();
            if (canUpload) setDragging(true);
          }}
          onDragLeave={() => setDragging(false)}
          onDrop={(e) => {
            e.preventDefault();
            setDragging(false);
            if (canUpload) handleFiles(e.dataTransfer.files);
          }}
          className="rounded-xl p-5 text-center transition-colors"
          style={{
            border: `2px dashed ${dragging ? "var(--accent-from)" : "var(--border-strong)"}`,
            background: dragging ? "var(--bg-hover)" : "var(--bg-tertiary)",
            cursor: canUpload ? "pointer" : "default",
            opacity: conversationId ? 1 : 0.6,
          }}
        >
          <input
            ref={inputRef}
            type="file"
            accept={ALLOWED_EXTS.join(",")}
            multiple
            className="hidden"
            onChange={(e) => {
              if (e.target.files) handleFiles(e.target.files);
              e.target.value = "";
            }}
          />

          {upload.isPending ? (
            <div className="text-left">
              <div
                className="flex justify-between text-xs mb-1.5"
                style={{ color: "var(--text-secondary)" }}
              >
                <span className="truncate pr-2">
                  {upload.variables?.file.name ?? "Đang tải lên..."}
                </span>
                <span>{upload.progress}%</span>
              </div>
              <ProgressTrack>
                <div
                  className="h-full rounded-full transition-all duration-200"
                  style={{
                    width: `${upload.progress}%`,
                    background: "linear-gradient(135deg, var(--accent-from), var(--accent-to))",
                  }}
                />
              </ProgressTrack>
              <p className="text-[11px] mt-1.5" style={{ color: "var(--text-muted)" }}>
                {upload.progress >= 100 ? "Đang lưu trên máy chủ..." : "Đang tải lên..."}
              </p>
            </div>
          ) : (
            <>
              <Upload size={24} className="mx-auto mb-2" style={{ color: "var(--accent-from)" }} />
              <p className="text-sm font-medium" style={{ color: "var(--text-primary)" }}>
                {conversationId ? "Kéo thả hoặc bấm để chọn tài liệu" : "Hãy tạo đoạn chat trước"}
              </p>
              <p className="text-xs mt-1" style={{ color: "var(--text-muted)" }}>
                {conversationId
                  ? "PDF, Word, TXT/MD, EPUB, ảnh scan · tối đa 50MB"
                  : "Tài liệu sẽ thuộc về đoạn chat đó"}
              </p>
            </>
          )}
        </div>
      </div>

      {/* Danh sách tài liệu của phiên */}
      <div className="flex-1 overflow-y-auto px-4 pb-4 space-y-2">
        {isLoading && (
          <div className="flex justify-center py-6">
            <Loader2 size={20} className="animate-spin-slow" style={{ color: "var(--text-muted)" }} />
          </div>
        )}

        {!isLoading && conversationId && documents.length === 0 && (
          <p className="text-xs text-center py-6" style={{ color: "var(--text-muted)" }}>
            Đoạn chat này chưa có tài liệu
          </p>
        )}

        {documents.map((doc) => (
          <div
            key={doc.id}
            className="rounded-xl p-3"
            style={{
              background: "var(--bg-tertiary)",
              border: "1px solid var(--border-default)",
            }}
          >
            <div className="flex items-start gap-2">
              <FileText
                size={16}
                className="mt-0.5 flex-shrink-0"
                style={{ color: "var(--accent-from)" }}
              />
              <div className="flex-1 min-w-0">
                <p
                  className="text-sm font-medium truncate"
                  style={{ color: "var(--text-primary)" }}
                  title={doc.title}
                >
                  {doc.title}
                </p>
                <StatusLine doc={doc} />
              </div>
              <button
                type="button"
                onClick={() => handleDelete(doc)}
                disabled={remove.isPending}
                aria-label="Xóa tài liệu"
                className="p-1 rounded hover:brightness-125 flex-shrink-0"
                style={{ color: "var(--text-muted)" }}
              >
                <Trash2 size={14} />
              </button>
            </div>
          </div>
        ))}
      </div>
    </aside>
  );
}

export default RightPanel;