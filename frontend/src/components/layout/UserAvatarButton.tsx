"use client";

import { useEffect, useState } from "react";
import { createPortal } from "react-dom";
import Link from "next/link";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  Bell,
  Bookmark,
  Brain,
  Calendar,
  Check,
  CheckCircle2,
  Clock,
  Copy,
  Database,
  FileQuestion,
  FileText,
  Globe,
  GraduationCap,
  KeyRound,
  Loader2,
  LogOut,
  Mail,
  Map,
  Pencil,
  Settings,
  ShieldCheck,
  Sparkles,
  Target,
  Trash2,
  User as UserIcon,
  X,
} from "lucide-react";
import toast from "react-hot-toast";
import api from "@/lib/api";
import { useAuth } from "@/hooks/useAuth";
import { useAuthStore } from "@/store/authStore";
import { User } from "@/types/auth";

interface AccountSummaryResponse {
  user: {
    id: string;
    email: string;
    full_name: string;
    is_verified: boolean;
    created_at: string | null;
  };
  stats: {
    documents: number;
    quizzes: number;
    quiz_attempts: number;
    avg_quiz_score: number | null;
    flashcards: number;
    learning_paths: number;
    bookmarks: number;
    total_study_minutes: number;
  };
  memory: {
    learning_goal: string;
    level: string;
    preferred_language: string;
  };
}

const LEVEL_LABELS: Record<string, string> = {
  beginner: "Cơ bản",
  intermediate: "Trung bình",
  advanced: "Nâng cao",
};

const LANG_LABELS: Record<string, string> = {
  vi: "Tiếng Việt",
  en: "English",
  ja: "日本語",
  ko: "한국어",
  zh: "中文",
};

function formatStudyTime(minutes: number): string {
  if (minutes < 60) return `${minutes} phút`;
  const h = Math.floor(minutes / 60);
  const m = minutes % 60;
  return m > 0 ? `${h}g ${m}p` : `${h} giờ`;
}

function formatDateVi(iso: string | null | undefined): string {
  if (!iso) return "—";
  try {
    return new Date(iso).toLocaleDateString("vi-VN", {
      day: "2-digit",
      month: "2-digit",
      year: "numeric",
    });
  } catch {
    return "—";
  }
}

export interface UserAvatarButtonProps {
  /** Kích thước hình tròn avatar (px). */
  size?: number;
  /** Kiểu nút bấm hiển thị ở từng vị trí (topbar, header trang chủ, sidebar hoặc chỉ avatar). */
  triggerVariant?: "avatar" | "topbar" | "header" | "sidebar";
}

/** Nút avatar người dùng — khi nhấn mở modal hiển thị thông tin chi tiết tài khoản & thống kê học tập. */
export function UserAvatarButton({ size = 36, triggerVariant = "avatar" }: UserAvatarButtonProps) {
  const { user, logout } = useAuth();
  const setUser = useAuthStore((s) => s.setUser);
  const queryClient = useQueryClient();

  const [open, setOpen] = useState(false);
  const [mounted, setMounted] = useState(false);
  const [settingsTab, setSettingsTab] = useState<"profile" | "security">("profile");
  const [editingName, setEditingName] = useState(false);
  const [nameDraft, setNameDraft] = useState("");
  const [copiedId, setCopiedId] = useState(false);
  const [curPw, setCurPw] = useState("");
  const [newPw, setNewPw] = useState("");
  const [confirmPw, setConfirmPw] = useState("");

  useEffect(() => {
    setMounted(true);
  }, []);

  useEffect(() => {
    if (!open) return;
    const onKeyDown = (e: KeyboardEvent) => {
      if (e.key === "Escape") {
        if (editingName) {
          setEditingName(false);
        } else {
          setOpen(false);
        }
      }
    };
    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  }, [open, editingName]);

  const { data: summary, isLoading } = useQuery<AccountSummaryResponse>({
    queryKey: ["auth-me-summary"],
    queryFn: async () => {
      const res = await api.get<AccountSummaryResponse>("/auth/me/summary");
      return res.data;
    },
    enabled: open,
    staleTime: 30_000,
  });

  const changePasswordMutation = useMutation({
    mutationFn: async (p: { current_password: string; new_password: string }) => {
      const res = await api.post("/auth/change-password", p);
      return res.data;
    },
    onSuccess: () => {
      setCurPw("");
      setNewPw("");
      setConfirmPw("");
      toast.success("Đổi mật khẩu thành công");
    },
    onError: (err: any) => {
      const detail = err?.response?.data?.detail;
      toast.error(typeof detail === "string" ? detail : "Đổi mật khẩu thất bại");
    },
  });

  const updateNameMutation = useMutation({
    mutationFn: async (fullName: string) => {
      const res = await api.put<User>("/auth/me", { full_name: fullName });
      return res.data;
    },
    onSuccess: (updated) => {
      setUser(updated);
      queryClient.invalidateQueries({ queryKey: ["auth-me-summary"] });
      setEditingName(false);
      toast.success("Đã cập nhật tên hiển thị");
    },
    onError: (err: any) => {
      const detail = err?.response?.data?.detail;
      toast.error(typeof detail === "string" ? detail : "Không thể cập nhật tên hiển thị");
    },
  });

  const profile = summary?.user ?? user;
  const initial = (profile?.full_name?.[0] ?? user?.full_name?.[0] ?? "U").toUpperCase();
  const displayName = profile?.full_name ?? user?.full_name ?? "Người dùng";
  const email = profile?.email ?? user?.email ?? "";

  const startEditName = () => {
    setNameDraft(displayName);
    setEditingName(true);
  };

  const commitName = () => {
    const trimmed = nameDraft.trim();
    if (trimmed.length < 2) {
      toast.error("Tên hiển thị phải có ít nhất 2 ký tự");
      return;
    }
    if (trimmed === displayName) {
      setEditingName(false);
      return;
    }
    updateNameMutation.mutate(trimmed);
  };

  const handleCopyId = async () => {
    const id = profile?.id;
    if (!id) return;
    try {
      await navigator.clipboard.writeText(id);
      setCopiedId(true);
      toast.success("Đã sao chép mã tài khoản");
      setTimeout(() => setCopiedId(false), 1800);
    } catch {
      toast.error("Không thể sao chép");
    }
  };

  const avatarCircle = (
    <span
      className="rounded-full flex items-center justify-center text-white font-bold flex-shrink-0 transition-transform duration-150 group-hover:scale-105"
      style={{
        width: size,
        height: size,
        fontSize: Math.max(12, Math.round(size * 0.38)),
        background: "linear-gradient(135deg, var(--accent-from), var(--accent-to))",
        boxShadow: "0 2px 12px rgba(109,94,252,0.38)",
      }}
    >
      {initial}
    </span>
  );

  const renderTrigger = () => {
    if (triggerVariant === "topbar") {
      return (
        <button
          type="button"
          onClick={() => setOpen(true)}
          title="Xem thông tin tài khoản"
          className="group flex items-center justify-center gap-2.5 w-10 h-10 md:w-auto md:h-10 p-0 md:pl-2.5 md:pr-1 rounded-xl md:rounded-full transition hover:bg-white/5 cursor-pointer flex-shrink-0"
        >
          <span
            className="hidden md:inline text-xs font-medium max-w-[140px] truncate"
            style={{ color: "var(--text-secondary)" }}
          >
            {displayName}
          </span>
          {avatarCircle}
        </button>
      );
    }

    if (triggerVariant === "header") {
      return (
        <button
          type="button"
          onClick={() => setOpen(true)}
          title="Xem thông tin tài khoản"
          className="group flex items-center justify-center gap-3 w-10 h-10 sm:w-auto sm:h-auto p-0 sm:pl-3 sm:pr-1 sm:py-1 rounded-xl sm:rounded-2xl transition hover:bg-white/5 cursor-pointer text-right flex-shrink-0"
        >
          <div className="hidden sm:block">
            <p className="text-sm font-semibold leading-tight" style={{ color: "var(--text-primary)" }}>
              {displayName}
            </p>
            <p className="text-xs leading-tight mt-0.5" style={{ color: "var(--text-secondary)" }}>
              {email}
            </p>
          </div>
          {avatarCircle}
        </button>
      );
    }

    if (triggerVariant === "sidebar") {
      return (
        <button
          type="button"
          onClick={() => setOpen(true)}
          title="Xem thông tin tài khoản"
          className="group flex items-center gap-3 flex-1 min-w-0 p-1.5 -m-1.5 rounded-xl transition hover:bg-white/5 cursor-pointer text-left"
        >
          {avatarCircle}
          <div className="flex-1 min-w-0">
            <p className="text-sm font-semibold truncate" style={{ color: "var(--text-primary)" }}>
              {displayName}
            </p>
            <p className="text-xs truncate" style={{ color: "var(--text-secondary)" }}>
              {email}
            </p>
          </div>
        </button>
      );
    }

    return (
      <button
        type="button"
        onClick={() => setOpen(true)}
        title="Xem thông tin tài khoản"
        className="group rounded-full focus:outline-none cursor-pointer"
      >
        {avatarCircle}
      </button>
    );
  };

  const modal =
    open && mounted
      ? createPortal(
          <div
            className="fixed inset-0 z-[9990] flex items-center justify-center p-4"
            style={{ background: "rgba(4, 3, 18, 0.78)", backdropFilter: "blur(6px)" }}
            onClick={() => setOpen(false)}
          >
            <div
              className="w-full max-w-lg rounded-2xl overflow-hidden shadow-2xl"
              style={{
                background:
                  "radial-gradient(420px 200px at 90% 0%, rgba(160,107,255,0.22), transparent 70%), linear-gradient(180deg, #131336 0%, #0b0b22 100%)",
                border: "1px solid var(--border-strong)",
              }}
              onClick={(e) => e.stopPropagation()}
            >
              {/* ─── Header tài khoản ─── */}
              <div
                className="relative px-6 pt-6 pb-5"
                style={{ borderBottom: "1px solid var(--border-subtle)" }}
              >
                <button
                  type="button"
                  onClick={() => setOpen(false)}
                  aria-label="Đóng"
                  className="absolute top-4 right-4 p-1.5 rounded-lg hover:bg-white/10 transition cursor-pointer"
                  style={{ color: "var(--text-secondary)" }}
                >
                  <X size={18} />
                </button>

                <div className="flex items-center gap-4 pr-8">
                  <div
                    className="w-16 h-16 rounded-2xl flex items-center justify-center text-white text-2xl font-bold flex-shrink-0"
                    style={{
                      background: "linear-gradient(135deg, var(--accent-from), var(--accent-to))",
                      boxShadow: "0 8px 24px rgba(109,94,252,0.42)",
                    }}
                  >
                    {initial}
                  </div>

                  <div className="min-w-0 flex-1">
                    {editingName ? (
                      <div className="flex items-center gap-1.5">
                        <input
                          autoFocus
                          value={nameDraft}
                          onChange={(e) => setNameDraft(e.target.value)}
                          onKeyDown={(e) => {
                            if (e.key === "Enter") commitName();
                            if (e.key === "Escape") setEditingName(false);
                          }}
                          maxLength={80}
                          className="flex-1 min-w-0 px-2.5 py-1 rounded-lg text-sm font-semibold focus:outline-none"
                          style={{
                            background: "var(--bg-elevated)",
                            border: "1px solid var(--accent-from)",
                            color: "var(--text-primary)",
                          }}
                        />
                        <button
                          type="button"
                          disabled={updateNameMutation.isPending}
                          onClick={commitName}
                          title="Lưu tên"
                          className="p-1.5 rounded-lg text-white cursor-pointer disabled:opacity-60"
                          style={{ background: "linear-gradient(135deg, var(--accent-from), var(--accent-to))" }}
                        >
                          {updateNameMutation.isPending ? (
                            <Loader2 size={14} className="animate-spin" />
                          ) : (
                            <Check size={14} />
                          )}
                        </button>
                        <button
                          type="button"
                          onClick={() => setEditingName(false)}
                          title="Hủy"
                          className="p-1.5 rounded-lg hover:bg-white/10 cursor-pointer"
                          style={{ color: "var(--text-secondary)" }}
                        >
                          <X size={14} />
                        </button>
                      </div>
                    ) : (
                      <div className="flex items-center gap-2">
                        <h2
                          className="text-lg font-bold truncate"
                          style={{ color: "var(--text-primary)" }}
                        >
                          {displayName}
                        </h2>
                        <button
                          type="button"
                          onClick={startEditName}
                          title="Đổi tên hiển thị"
                          className="p-1 rounded-md hover:bg-white/10 transition flex-shrink-0 cursor-pointer"
                          style={{ color: "var(--text-secondary)" }}
                        >
                          <Pencil size={13} />
                        </button>
                      </div>
                    )}

                    <div
                      className="flex items-center gap-1.5 text-xs mt-1 truncate"
                      style={{ color: "var(--text-secondary)" }}
                    >
                      <Mail size={12} className="flex-shrink-0" style={{ color: "#a5b4fc" }} />
                      <span className="truncate">{email || "—"}</span>
                    </div>

                    <div className="flex flex-wrap items-center gap-2 mt-2">
                      <span
                        className="inline-flex items-center gap-1 px-2 py-0.5 rounded-full text-[11px] font-medium"
                        style={
                          profile?.is_verified
                            ? {
                                background: "rgba(34, 197, 94, 0.14)",
                                border: "1px solid rgba(34, 197, 94, 0.35)",
                                color: "#86efac",
                              }
                            : {
                                background: "rgba(160, 140, 255, 0.14)",
                                border: "1px solid rgba(160, 140, 255, 0.3)",
                                color: "#c4b5fd",
                              }
                        }
                      >
                        {profile?.is_verified ? <CheckCircle2 size={11} /> : <ShieldCheck size={11} />}
                        {profile?.is_verified ? "Đã xác thực" : "Tài khoản học viên"}
                      </span>

                      <span
                        className="inline-flex items-center gap-1 text-[11px]"
                        style={{ color: "var(--text-muted)" }}
                      >
                        <Calendar size={11} />
                        Tham gia: {formatDateVi(profile?.created_at)}
                      </span>
                    </div>
                  </div>
                </div>

                {/* Mã tài khoản */}
                {profile?.id && (
                  <div
                    className="mt-4 flex items-center justify-between gap-2 px-3 py-2 rounded-xl text-xs"
                    style={{
                      background: "rgba(8, 8, 24, 0.55)",
                      border: "1px solid var(--border-subtle)",
                    }}
                  >
                    <span className="truncate" style={{ color: "var(--text-muted)" }}>
                      ID:{" "}
                      <span className="font-mono" style={{ color: "var(--text-secondary)" }}>
                        {profile.id}
                      </span>
                    </span>
                    <button
                      type="button"
                      onClick={handleCopyId}
                      className="inline-flex items-center gap-1 px-2 py-0.5 rounded-md hover:bg-white/10 transition flex-shrink-0 cursor-pointer"
                      style={{ color: "#c4b5fd" }}
                    >
                      {copiedId ? <Check size={12} /> : <Copy size={12} />}
                      <span>{copiedId ? "Đã chép" : "Sao chép"}</span>
                    </button>
                  </div>
                )}
              </div>

              {/* ─── Thanh tab Cài đặt tài khoản ─── */}
              <div
                className="px-6 pt-2.5 flex items-center gap-1"
                style={{ borderBottom: "1px solid var(--border-subtle)", background: "rgba(8, 8, 24, 0.45)" }}
              >
                {(
                  [
                    { id: "profile", label: "Hồ sơ", icon: UserIcon },
                    { id: "security", label: "Bảo mật & Dữ liệu", icon: KeyRound },
                  ] as const
                ).map((t) => {
                  const Icon = t.icon;
                  const active = settingsTab === t.id;
                  return (
                    <button
                      key={t.id}
                      type="button"
                      onClick={() => setSettingsTab(t.id)}
                      className="inline-flex items-center gap-1.5 px-3 py-2 text-xs font-semibold border-b-2 transition cursor-pointer"
                      style={{
                        borderColor: active ? "#a78bfa" : "transparent",
                        color: active ? "#e9d5ff" : "var(--text-secondary)",
                      }}
                    >
                      <Icon size={13} />
                      {t.label}
                    </button>
                  );
                })}
              </div>

              {/* ─── Nội dung theo tab Cài đặt ─── */}
              <div className="px-6 py-5 space-y-5 max-h-[58vh] overflow-y-auto">
                {settingsTab === "profile" && (
                  <>
                <div>
                  <p
                    className="text-[11px] font-semibold uppercase tracking-widest mb-2.5"
                    style={{ color: "var(--text-muted)" }}
                  >
                    Tổng quan học tập
                  </p>

                  {isLoading ? (
                    <div className="grid grid-cols-3 gap-2.5">
                      {Array.from({ length: 6 }).map((_, i) => (
                        <div
                          key={i}
                          className="h-16 rounded-xl animate-pulse"
                          style={{ background: "rgba(255,255,255,0.04)" }}
                        />
                      ))}
                    </div>
                  ) : (
                    <div className="grid grid-cols-2 sm:grid-cols-3 gap-2.5">
                      <StatTile
                        icon={FileText}
                        color="#8b9cff"
                        label="Tài liệu"
                        value={String(summary?.stats.documents ?? 0)}
                      />
                      <StatTile
                        icon={FileQuestion}
                        color="#5eead4"
                        label="Quiz đã làm"
                        value={String(summary?.stats.quiz_attempts ?? 0)}
                        sub={
                          summary?.stats.avg_quiz_score != null
                            ? `TB ${summary.stats.avg_quiz_score}%`
                            : `${summary?.stats.quizzes ?? 0} bộ đề`
                        }
                      />
                      <StatTile
                        icon={Brain}
                        color="#c084fc"
                        label="Flashcards"
                        value={String(summary?.stats.flashcards ?? 0)}
                      />
                      <StatTile
                        icon={Clock}
                        color="#fbbf24"
                        label="Thời gian học"
                        value={formatStudyTime(summary?.stats.total_study_minutes ?? 0)}
                      />
                      <StatTile
                        icon={Map}
                        color="#f0abfc"
                        label="Lộ trình"
                        value={String(summary?.stats.learning_paths ?? 0)}
                      />
                      <StatTile
                        icon={Bookmark}
                        color="#60a5fa"
                        label="Đánh dấu"
                        value={String(summary?.stats.bookmarks ?? 0)}
                      />
                    </div>
                  )}
                </div>
                  </>
                )}

                {settingsTab === "security" && (
                  <div className="space-y-4">
                    <div
                      className="rounded-xl p-4 space-y-3"
                      style={{ background: "rgba(8, 8, 24, 0.55)", border: "1px solid var(--border-subtle)" }}
                    >
                      <p className="text-xs font-semibold flex items-center gap-1.5" style={{ color: "#e9d5ff" }}>
                        <KeyRound size={13} />
                        Đổi mật khẩu
                      </p>
                      <input
                        type="password"
                        value={curPw}
                        onChange={(e) => setCurPw(e.target.value)}
                        placeholder="Mật khẩu hiện tại"
                        className="w-full px-3 py-2 rounded-xl text-xs focus:outline-none"
                        style={{
                          background: "rgba(13, 13, 38, 0.9)",
                          border: "1px solid var(--border-default)",
                          color: "var(--text-primary)",
                        }}
                      />
                      <div className="grid grid-cols-1 sm:grid-cols-2 gap-2.5">
                        <input
                          type="password"
                          value={newPw}
                          onChange={(e) => setNewPw(e.target.value)}
                          placeholder="Mật khẩu mới (≥ 8 ký tự)"
                          className="w-full px-3 py-2 rounded-xl text-xs focus:outline-none"
                          style={{
                            background: "rgba(13, 13, 38, 0.9)",
                            border: "1px solid var(--border-default)",
                            color: "var(--text-primary)",
                          }}
                        />
                        <input
                          type="password"
                          value={confirmPw}
                          onChange={(e) => setConfirmPw(e.target.value)}
                          placeholder="Nhập lại mật khẩu mới"
                          className="w-full px-3 py-2 rounded-xl text-xs focus:outline-none"
                          style={{
                            background: "rgba(13, 13, 38, 0.9)",
                            border: "1px solid var(--border-default)",
                            color: "var(--text-primary)",
                          }}
                        />
                      </div>
                      <div className="flex justify-end">
                        <button
                          type="button"
                          disabled={changePasswordMutation.isPending}
                          onClick={() => {
                            if (!curPw || newPw.length < 8) {
                              toast.error("Mật khẩu mới phải có ít nhất 8 ký tự");
                              return;
                            }
                            if (newPw !== confirmPw) {
                              toast.error("Mật khẩu nhập lại chưa khớp");
                              return;
                            }
                            changePasswordMutation.mutate({ current_password: curPw, new_password: newPw });
                          }}
                          className="inline-flex items-center gap-1.5 px-4 py-2 rounded-xl text-xs font-semibold text-white cursor-pointer disabled:opacity-60"
                          style={{ background: "linear-gradient(135deg, var(--accent-from), var(--accent-to))" }}
                        >
                          {changePasswordMutation.isPending ? <Loader2 size={13} className="animate-spin" /> : <ShieldCheck size={13} />}
                          Cập nhật mật khẩu
                        </button>
                      </div>
                    </div>

                    <div className="grid grid-cols-1 sm:grid-cols-2 gap-2.5">
                      <Link
                        href="/workspace?tab=backup"
                        onClick={() => setOpen(false)}
                        className="flex items-center gap-2.5 px-3.5 py-2.5 rounded-xl text-xs font-medium hover:bg-white/5 transition"
                        style={{ background: "rgba(8, 8, 24, 0.55)", border: "1px solid var(--border-subtle)", color: "var(--text-primary)" }}
                      >
                        <Database size={14} style={{ color: "#c4b5fd" }} />
                        Sao lưu & Khôi phục JSON
                      </Link>
                      <Link
                        href="/workspace?tab=trash"
                        onClick={() => setOpen(false)}
                        className="flex items-center gap-2.5 px-3.5 py-2.5 rounded-xl text-xs font-medium hover:bg-white/5 transition"
                        style={{ background: "rgba(8, 8, 24, 0.55)", border: "1px solid var(--border-subtle)", color: "var(--text-primary)" }}
                      >
                        <Trash2 size={14} style={{ color: "#fca5a5" }} />
                        Quản lý Thùng rác
                      </Link>
                    </div>
                  </div>
                )}
              </div>

              {/* ─── Footer: Trung tâm học tập + Đăng xuất ─── */}
              <div
                className="px-6 py-3.5 flex items-center justify-between gap-3"
                style={{
                  background: "rgba(8, 8, 24, 0.6)",
                  borderTop: "1px solid var(--border-subtle)",
                }}
              >
                <Link
                  href="/workspace?tab=backup"
                  onClick={() => setOpen(false)}
                  className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg text-xs font-medium transition hover:bg-white/5"
                  style={{
                    color: "var(--text-secondary)",
                    border: "1px solid var(--border-subtle)",
                  }}
                >
                  <Database size={13} style={{ color: "#c4b5fd" }} />
                  Sao lưu dữ liệu
                </Link>

                <button
                  type="button"
                  onClick={() => {
                    setOpen(false);
                    logout();
                  }}
                  className="inline-flex items-center gap-1.5 px-3.5 py-1.5 rounded-lg text-xs font-medium transition hover:bg-red-500/15 cursor-pointer"
                  style={{
                    color: "#fca5a5",
                    border: "1px solid rgba(248, 113, 113, 0.3)",
                  }}
                >
                  <LogOut size={13} />
                  Đăng xuất
                </button>
              </div>
            </div>
          </div>,
          document.body
        )
      : null;

  return (
    <>
      {renderTrigger()}
      {modal}
    </>
  );
}

function StatTile({
  icon: Icon,
  color,
  label,
  value,
  sub,
}: {
  icon: typeof FileText;
  color: string;
  label: string;
  value: string;
  sub?: string;
}) {
  return (
    <div
      className="rounded-xl px-3 py-2.5"
      style={{
        background: "rgba(13, 13, 38, 0.72)",
        border: "1px solid var(--border-subtle)",
      }}
    >
      <div className="flex items-center gap-1.5 text-[11px]" style={{ color: "var(--text-muted)" }}>
        <Icon size={12} style={{ color }} />
        <span className="truncate">{label}</span>
      </div>
      <div className="mt-1 flex items-baseline gap-1.5">
        <span className="text-base font-bold" style={{ color: "var(--text-primary)" }}>
          {value}
        </span>
        {sub && (
          <span className="text-[11px] truncate" style={{ color: "var(--text-secondary)" }}>
            {sub}
          </span>
        )}
      </div>
    </div>
  );
}
