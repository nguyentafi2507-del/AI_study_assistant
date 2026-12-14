"use client";

import { useEffect, useRef, useState } from "react";
import { Upload, FileText, Trash2, Loader2, X, PanelRightOpen } from "lucide-react";
import toast from "react-hot-toast";
import {
  useConversationDocuments,
  useUploadDocument,
  useDeleteDocument,
  DocumentItem,
} from "@/hooks/useDocuments";
import { DocumentClassificationPanel } from "@/components/study/DocumentClassificationBadge";
import { useChatStore } from "@/store/chatStore";

const MAX_SIZE = 50 * 1024 * 1024; // 50MB

// Phải khớp với ALLOWED_EXTENSIONS của backend (core/document_extractor.py)
const ALLOWED_EXTS = [
  ".pdf", ".docx", ".txt", ".md", ".markdown", ".epub",
  ".png", ".jpg", ".jpeg", ".webp", ".tif", ".tiff", ".bmp",
  ".py", ".js", ".ts", ".tsx", ".jsx", ".java", ".cpp", ".c", ".h",
  ".cs", ".go", ".rs", ".sql", ".json", ".csv", ".html", ".css", ".yaml", ".yml",
];
const isAllowed = (name: string) => ALLOWED_EXTS.some((e) => name.toLowerCase().endsWith(e));

function ProgressTrack({ children }: { children: React.ReactNode }) {
  return (
    <div className="h-2 rounded-full overflow-hidden" style={{ background: "var(--bg-tertiary)" }}>
      {children}
    </div>
  );
}

export function RightPanel() {
  const inputRef = useRef<HTMLInputElement>(null);
  const [dragging, setDragging] = useState(false);
  const [drawerOpen, setDrawerOpen] = useState(false);

  useEffect(() => {
    if (!drawerOpen) return;
    const prev = document.body.style.overflow;
    document.body.style.overflow = "hidden";
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") setDrawerOpen(false);
    };
    window.addEventListener("keydown", onKey);
    return () => {
      document.body.style.overflow = prev;
      window.removeEventListener("keydown", onKey);
    };
  }, [drawerOpen]);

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
    remove.mutate(doc.id);
  };

  return (
    <>
      {/* Nút mở ngăn kéo tài liệu trên điện thoại & tablet (< xl), mặc định đóng để nhường trọn chiều rộng cho nội dung */}
      <button
        type="button"
        onClick={() => setDrawerOpen(true)}
        aria-label="Mở bảng tài liệu"
        title="Tài liệu của đoạn chat"
        className="xl:hidden fixed bottom-24 right-3 z-30 inline-flex items-center gap-1.5 px-3 min-h-[44px] rounded-full text-xs font-semibold shadow-lg cursor-pointer"
        style={{
          background: "rgba(20, 20, 58, 0.94)",
          border: "1px solid var(--border-strong)",
          color: "var(--text-primary)",
          backdropFilter: "blur(8px)",
        }}
      >
        <PanelRightOpen size={15} style={{ color: "#c4b5fd" }} />
        <span>Tài liệu</span>
        {documents.length > 0 && (
          <span
            className="px-1.5 py-0.5 rounded-full text-[10px] font-bold text-white"
            style={{ background: "var(--accent-from)" }}
          >
            {documents.length}
          </span>
        )}
      </button>

      {drawerOpen && (
        <div
          className="xl:hidden fixed inset-0 z-40"
          style={{ background: "rgba(4,3,18,0.72)", backdropFilter: "blur(4px)" }}
          onClick={() => setDrawerOpen(false)}
        />
      )}

      <aside
        className={`fixed xl:static inset-y-0 right-0 z-50 flex flex-col h-dvh xl:h-full w-[min(320px,88vw)] xl:w-[var(--right-panel-width)] flex-shrink-0 overflow-hidden transition-transform duration-200 ${
          drawerOpen ? "translate-x-0" : "translate-x-full xl:translate-x-0"
        }`}
        style={{
          background:
            "radial-gradient(240px 200px at 50% 108%, rgba(109,94,252,0.16), transparent 70%), linear-gradient(180deg, rgba(13,13,38,0.96) 0%, rgba(10,10,32,0.98) 100%)",
          borderLeft: "1px solid var(--border-default)",
          backdropFilter: "blur(10px)",
        }}
      >
        <div
          className="px-4 py-4 flex items-start justify-between gap-2"
          style={{ borderBottom: "1px solid var(--border-subtle)" }}
        >
          <div className="min-w-0">
            <h2 className="text-sm font-semibold" style={{ color: "var(--text-primary)" }}>
              Tài liệu của đoạn chat này
            </h2>
            <p className="text-[11px] mt-0.5" style={{ color: "var(--text-muted)" }}>
              Chỉ đoạn chat này thấy và dùng các tài liệu bên dưới
            </p>
          </div>
          <button
            type="button"
            onClick={() => setDrawerOpen(false)}
            aria-label="Đóng bảng tài liệu"
            className="xl:hidden p-2 rounded-lg hover:bg-white/10 flex-shrink-0 cursor-pointer"
            style={{ color: "var(--text-secondary)" }}
          >
            <X size={16} />
          </button>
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
                <DocumentClassificationPanel doc={doc} compact />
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
    </>
  );
}

export default RightPanel;