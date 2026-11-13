"use client";

import { useState, type ReactNode } from "react";
import type { LucideIcon } from "lucide-react";
import { ChevronDown, Loader2, Trash2 } from "lucide-react";

interface CollapsibleCardProps {
  icon: LucideIcon;
  color: string;
  title: string;
  subtitle?: string;
  badge?: ReactNode;
  defaultOpen?: boolean;
  onDelete?: () => void;
  deleting?: boolean;
  children: ReactNode;
}

export function CollapsibleCard({
  icon: Icon,
  color,
  title,
  subtitle,
  badge,
  defaultOpen = false,
  onDelete,
  deleting,
  children,
}: CollapsibleCardProps) {
  const [open, setOpen] = useState(defaultOpen);

  return (
    <div
      className="rounded-2xl overflow-hidden"
      style={{
        background: "var(--bg-secondary)",
        border: `1px solid ${open ? "var(--border-strong)" : "var(--border-default)"}`,
      }}
    >
      <div
        role="button"
        tabIndex={0}
        onClick={() => setOpen((v) => !v)}
        onKeyDown={(e) => {
          if (e.key === "Enter" || e.key === " ") {
            e.preventDefault();
            setOpen((v) => !v);
          }
        }}
        className="flex items-center gap-4 p-4 cursor-pointer select-none hover:brightness-110 transition"
      >
        <div
          className="flex items-center justify-center w-11 h-11 rounded-xl flex-shrink-0"
          style={{ background: `${color}22`, border: `1px solid ${color}44` }}
        >
          <Icon size={20} color={color} />
        </div>

        <div className="flex-1 min-w-0">
          <p className="text-[15px] font-semibold truncate" style={{ color: "var(--text-primary)" }}>
            {title}
          </p>
          {subtitle && (
            <p className="text-sm mt-0.5 truncate" style={{ color: "var(--text-secondary)" }}>
              {subtitle}
            </p>
          )}
        </div>

        {badge}

        {onDelete && (
          <button
            type="button"
            title="Xóa"
            disabled={deleting}
            onClick={(e) => {
              e.stopPropagation();
              onDelete();
            }}
            className="p-2 rounded-lg hover:bg-red-500/20 transition disabled:opacity-50"
          >
            {deleting ? (
              <Loader2 size={16} className="animate-spin" style={{ color: "var(--error)" }} />
            ) : (
              <Trash2 size={16} style={{ color: "var(--error)" }} />
            )}
          </button>
        )}

        <ChevronDown
          size={18}
          className="flex-shrink-0 transition-transform duration-200"
          style={{ color: "var(--text-secondary)", transform: open ? "rotate(180deg)" : "rotate(0deg)" }}
        />
      </div>

      {open && (
        <div className="px-4 pb-4 pt-4 animate-fade-in" style={{ borderTop: "1px solid var(--border-default)" }}>
          {children}
        </div>
      )}
    </div>
  );
}