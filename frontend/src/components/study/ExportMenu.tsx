"use client";

import { useEffect, useRef, useState } from "react";
import { Download, FileSpreadsheet, FileText, FileType2, Layers, Loader2 } from "lucide-react";
import { downloadExportFile, type ExportFormat } from "@/lib/exportFile";

interface ExportMenuProps {
  endpointBase: string; // vd: `/export/quiz/${quiz.id}`
  conversationId: string;
  title: string;
  formats: ExportFormat[];
  extraParams?: Record<string, string | boolean>;
  compact?: boolean;
}

const FORMAT_META: Record<ExportFormat, { label: string; ext: string; icon: typeof FileText; color: string }> = {
  pdf: { label: "PDF (.pdf)", ext: "pdf", icon: FileText, color: "#f87171" },
  docx: { label: "Word (.docx)", ext: "docx", icon: FileType2, color: "#60a5fa" },
  xlsx: { label: "Excel (.xlsx)", ext: "xlsx", icon: FileSpreadsheet, color: "#4ade80" },
  csv: { label: "CSV (.csv)", ext: "csv", icon: FileSpreadsheet, color: "#a3e635" },
  apkg: { label: "Anki (.apkg)", ext: "apkg", icon: Layers, color: "#c084fc" },
};

export function ExportMenu({
  endpointBase,
  conversationId,
  title,
  formats,
  extraParams,
  compact = false,
}: ExportMenuProps) {
  const [open, setOpen] = useState(false);
  const [loadingFmt, setLoadingFmt] = useState<ExportFormat | null>(null);
  const wrapRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    if (!open) return;
    const onOutside = (e: MouseEvent) => {
      if (wrapRef.current && !wrapRef.current.contains(e.target as Node)) setOpen(false);
    };
    document.addEventListener("mousedown", onOutside);
    return () => document.removeEventListener("mousedown", onOutside);
  }, [open]);

  const handleExport = async (fmt: ExportFormat) => {
    if (loadingFmt) return;
    setLoadingFmt(fmt);
    setOpen(false);
    const params = new URLSearchParams({
      conversation_id: conversationId,
      format: fmt,
    });
    if (extraParams) {
      for (const [k, v] of Object.entries(extraParams)) {
        params.set(k, String(v));
      }
    }
    try {
      await downloadExportFile(`${endpointBase}?${params.toString()}`, `${title}.${fmt}`);
    } finally {
      setLoadingFmt(null);
    }
  };

  return (
    <div ref={wrapRef} className="relative inline-block">
      <button
        type="button"
        onClick={(e) => {
          e.stopPropagation();
          setOpen((v) => !v);
        }}
        disabled={!!loadingFmt}
        className={
          compact
            ? "inline-flex items-center gap-1.5 px-2.5 py-1.5 rounded-lg text-xs font-medium hover:brightness-125 transition"
            : "inline-flex items-center gap-2 px-3 py-2 rounded-xl text-sm font-medium hover:brightness-125 transition"
        }
        style={{
          background: "var(--bg-elevated)",
          border: "1px solid var(--border-default)",
          color: "var(--text-primary)",
        }}
      >
        {loadingFmt ? <Loader2 size={14} className="animate-spin" /> : <Download size={14} />}
        {loadingFmt ? `Đang xuất ${loadingFmt.toUpperCase()}...` : "Xuất file"}
      </button>

      {open && (
        <div
          className="absolute right-0 mt-1.5 w-44 rounded-xl py-1.5 shadow-xl z-30"
          style={{
            background: "var(--bg-secondary)",
            border: "1px solid var(--border-strong)",
          }}
          onClick={(e) => e.stopPropagation()}
        >
          {formats.map((fmt) => {
            const meta = FORMAT_META[fmt];
            const Icon = meta.icon;
            return (
              <button
                key={fmt}
                type="button"
                onClick={() => handleExport(fmt)}
                className="w-full flex items-center gap-2.5 px-3 py-2 text-xs font-medium text-left hover:brightness-125 transition"
                style={{ color: "var(--text-primary)" }}
              >
                <Icon size={14} color={meta.color} />
                <span>{meta.label}</span>
              </button>
            );
          })}
        </div>
      )}
    </div>
  );
}
