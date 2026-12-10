"use client";

import { useState } from "react";
import Link from "next/link";
import {
  ArrowRight,
  BookOpen,
  Brain,
  FileQuestion,
  FileText,
  FolderKanban,
  Loader2,
  LogOut,
  MessageSquare,
  Plus,
  Target,
  Trash2,
} from "lucide-react";
import toast from "react-hot-toast";
import { Sidebar } from "@/components/layout/Sidebar";
import { GlobalSearchButton, NotificationBell } from "@/components/layout/GlobalUtilities";
import { UserAvatarButton } from "@/components/layout/UserAvatarButton";
import {
  useCreateStudyWorkspace,
  useDeleteStudyWorkspace,
  useStudyWorkspaces,
} from "@/hooks/useStudyWorkspaces";
import { useChatStore } from "@/store/chatStore";
import { useWorkspaceStore } from "@/store/workspaceStore";

export default function StudyWorkspacesPage() {
  const { data: workspaces = [], isLoading } = useStudyWorkspaces();
  const createWs = useCreateStudyWorkspace();
  const deleteWs = useDeleteStudyWorkspace();
  const { activeWorkspaceId, setActiveWorkspaceId, clearActiveWorkspace } = useWorkspaceStore();
  const activeWorkspace = workspaces.find((w) => w.id === activeWorkspaceId) ?? null;

  const [showForm, setShowForm] = useState(false);
  const [name, setName] = useState("");
  const [subject, setSubject] = useState("");
  const [learningGoal, setLearningGoal] = useState("");
  const [description, setDescription] = useState("");
  const [confirmDeleteId, setConfirmDeleteId] = useState<string | null>(null);

  const handleCreate = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!name.trim()) return;
    await createWs.mutateAsync({
      name: name.trim(),
      subject: subject.trim() || undefined,
      learning_goal: learningGoal.trim() || undefined,
      description: description.trim() || undefined,
    });
    setName("");
    setSubject("");
    setLearningGoal("");
    setDescription("");
    setShowForm(false);
  };

  return (
    <div className="h-dvh flex night-sky overflow-hidden">
      <Sidebar variant="home" />

      <main className="flex-1 overflow-y-auto min-w-0">
        <header
          className="flex items-center justify-between gap-2 sm:gap-4 pl-16 lg:pl-8 pr-3 sm:pr-8 py-3 sm:py-4 sticky top-0 z-10 safe-top"
          style={{
            background: "rgba(8,8,24,0.72)",
            backdropFilter: "blur(12px)",
            borderBottom: "1px solid var(--border-subtle)",
          }}
        >
          <div className="flex items-center gap-2.5 sm:gap-3 min-w-0">
            <FolderKanban size={20} className="flex-shrink-0" style={{ color: "#c4b5fd" }} />
            <div className="min-w-0">
              <h1 className="text-base sm:text-lg font-bold truncate" style={{ color: "var(--text-primary)" }}>
                Không gian học tập
              </h1>
              <p className="hidden sm:block text-xs truncate" style={{ color: "var(--text-secondary)" }}>
                Gom tài liệu, cuộc trò chuyện, Quiz, Flashcards và tiến độ theo từng môn học / mục tiêu
              </p>
            </div>
          </div>

          <div className="flex items-center gap-1.5 sm:gap-2.5 flex-shrink-0">
            <GlobalSearchButton />
            <NotificationBell />
            <UserAvatarButton size={36} triggerVariant="topbar" />
          </div>
        </header>

        <div className="max-w-6xl mx-auto px-3 sm:px-6 lg:px-8 py-5 sm:py-8 space-y-5 sm:space-y-6">
          {/* Thanh trạng thái Không gian học tập hiện tại (không tự động thoát khi mở trang này) */}
          {activeWorkspace ? (
            <div
              className="rounded-2xl px-5 py-4 flex flex-wrap items-center justify-between gap-3"
              style={{
                background:
                  "linear-gradient(135deg, rgba(34, 197, 94, 0.14), rgba(109, 94, 252, 0.16))",
                border: "1px solid rgba(74, 222, 128, 0.42)",
              }}
            >
              <div className="flex items-center gap-3 min-w-0">
                <span className="w-2.5 h-2.5 rounded-full bg-emerald-400 flex-shrink-0" />
                <div className="min-w-0">
                  <p className="text-[11px] font-bold uppercase tracking-wider" style={{ color: "#86efac" }}>
                    Trạng thái: Đang ở Không gian học tập
                  </p>
                  <p className="text-base font-bold truncate" style={{ color: "var(--text-primary)" }}>
                    {activeWorkspace.name}
                    {activeWorkspace.subject ? (
                      <span className="font-normal text-xs ml-2" style={{ color: "var(--text-secondary)" }}>
                        · {activeWorkspace.subject}
                      </span>
                    ) : null}
                  </p>
                </div>
              </div>
              <div className="flex items-center gap-2 flex-shrink-0">
                <Link
                  href={`/workspaces/${activeWorkspace.id}`}
                  className="inline-flex items-center gap-1.5 px-3.5 py-2 rounded-xl text-xs font-semibold text-white"
                  style={{ background: "linear-gradient(135deg, var(--accent-from), var(--accent-to))" }}
                >
                  Vào tiếp
                  <ArrowRight size={13} />
                </Link>
                <button
                  type="button"
                  onClick={() => {
                    clearActiveWorkspace();
                    useChatStore.getState().setActiveConversation(null);
                    toast.success("Đã thoát khỏi không gian học tập");
                  }}
                  className="inline-flex items-center gap-1.5 px-3.5 py-2 rounded-xl text-xs font-semibold hover:bg-red-500/15 transition cursor-pointer"
                  style={{ color: "#fca5a5", border: "1px solid rgba(248, 113, 113, 0.4)" }}
                >
                  <LogOut size={13} />
                  Thoát không gian
                </button>
              </div>
            </div>
          ) : (
            <div
              className="rounded-2xl px-5 py-3.5 flex items-center gap-3"
              style={{
                background: "rgba(13, 13, 38, 0.65)",
                border: "1px dashed var(--border-default)",
              }}
            >
              <span className="w-2.5 h-2.5 rounded-full bg-slate-400/60 flex-shrink-0" />
              <p className="text-sm" style={{ color: "var(--text-secondary)" }}>
                Trạng thái: <strong style={{ color: "var(--text-primary)" }}>Chưa vào Không gian học tập nào</strong> — Chọn một không gian bên dưới để bắt đầu học.
              </p>
            </div>
          )}

          <div className="flex items-center justify-between gap-4">
            <p className="text-sm" style={{ color: "var(--text-secondary)" }}>
              Hiện có <strong style={{ color: "var(--text-primary)" }}>{workspaces.length}</strong> không gian học tập
            </p>
            <button
              type="button"
              onClick={() => setShowForm((v) => !v)}
              className="inline-flex items-center gap-2 px-4 py-2 rounded-xl text-sm font-semibold text-white transition hover:opacity-90 cursor-pointer"
              style={{ background: "linear-gradient(135deg, var(--accent-from), var(--accent-to))" }}
            >
              <Plus size={16} />
              Tạo không gian mới
            </button>
          </div>

          {showForm && (
            <form onSubmit={handleCreate} className="card-night p-6 space-y-4">
              <h2 className="text-base font-semibold" style={{ color: "var(--text-primary)" }}>
                Tạo Study Workspace mới
              </h2>
              <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
                <div>
                  <label className="block text-xs mb-1.5" style={{ color: "var(--text-secondary)" }}>
                    Tên không gian *
                  </label>
                  <input
                    required
                    value={name}
                    onChange={(e) => setName(e.target.value)}
                    placeholder="VD: Machine Learning, Giải tích 2, Ôn thi IELTS..."
                    className="w-full px-3.5 py-2.5 rounded-xl text-base sm:text-sm focus:outline-none"
                    style={{
                      background: "var(--bg-secondary)",
                      border: "1px solid var(--border-default)",
                      color: "var(--text-primary)",
                    }}
                  />
                </div>
                <div>
                  <label className="block text-xs mb-1.5" style={{ color: "var(--text-secondary)" }}>
                    Môn học / Chủ đề
                  </label>
                  <input
                    value={subject}
                    onChange={(e) => setSubject(e.target.value)}
                    placeholder="VD: Khoa học máy tính, Toán học..."
                    className="w-full px-3.5 py-2.5 rounded-xl text-base sm:text-sm focus:outline-none"
                    style={{
                      background: "var(--bg-secondary)",
                      border: "1px solid var(--border-default)",
                      color: "var(--text-primary)",
                    }}
                  />
                </div>
              </div>
              <div>
                <label className="block text-xs mb-1.5" style={{ color: "var(--text-secondary)" }}>
                  Mục tiêu học tập
                </label>
                <input
                  value={learningGoal}
                  onChange={(e) => setLearningGoal(e.target.value)}
                  placeholder="VD: Nắm vững 8 chương trọng tâm và đạt 9+ bài thi cuối kỳ"
                  className="w-full px-3.5 py-2.5 rounded-xl text-base sm:text-sm focus:outline-none"
                  style={{
                    background: "var(--bg-secondary)",
                    border: "1px solid var(--border-default)",
                    color: "var(--text-primary)",
                  }}
                />
              </div>
              <div>
                <label className="block text-xs mb-1.5" style={{ color: "var(--text-secondary)" }}>
                  Mô tả ngắn
                </label>
                <textarea
                  rows={2}
                  value={description}
                  onChange={(e) => setDescription(e.target.value)}
                  placeholder="Ghi chú phạm vi tài liệu, lịch học..."
                  className="w-full px-3.5 py-2 rounded-xl text-base sm:text-sm focus:outline-none resize-none"
                  style={{
                    background: "var(--bg-secondary)",
                    border: "1px solid var(--border-default)",
                    color: "var(--text-primary)",
                  }}
                />
              </div>
              <div className="flex items-center justify-end gap-2">
                <button
                  type="button"
                  onClick={() => setShowForm(false)}
                  className="px-4 py-2 rounded-xl text-xs font-medium hover:bg-white/5 cursor-pointer"
                  style={{ color: "var(--text-secondary)", border: "1px solid var(--border-subtle)" }}
                >
                  Hủy
                </button>
                <button
                  type="submit"
                  disabled={createWs.isPending}
                  className="inline-flex items-center gap-1.5 px-4 py-2 rounded-xl text-xs font-semibold text-white cursor-pointer disabled:opacity-60"
                  style={{ background: "linear-gradient(135deg, var(--accent-from), var(--accent-to))" }}
                >
                  {createWs.isPending && <Loader2 size={13} className="animate-spin" />}
                  Tạo không gian
                </button>
              </div>
            </form>
          )}

          {isLoading ? (
            <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-4">
              {Array.from({ length: 3 }).map((_, idx) => (
                <div
                  key={idx}
                  className="h-44 rounded-2xl animate-pulse"
                  style={{ background: "rgba(255,255,255,0.04)" }}
                />
              ))}
            </div>
          ) : workspaces.length === 0 ? (
            <div className="card-night p-10 text-center space-y-3">
              <FolderKanban size={36} className="mx-auto" style={{ color: "#c4b5fd" }} />
              <p className="text-base font-semibold" style={{ color: "var(--text-primary)" }}>
                Chưa có Không gian học tập nào
              </p>
              <p className="text-sm max-w-md mx-auto" style={{ color: "var(--text-secondary)" }}>
                Tạo một Study Workspace cho môn học hoặc chủ đề của bạn để dùng chung tài liệu giữa nhiều cuộc trò chuyện, Quiz và Flashcards.
              </p>
            </div>
          ) : (
            <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-4">
              {workspaces.map((ws) => {
                const isCurrent = ws.id === activeWorkspaceId;
                return (
                <div
                  key={ws.id}
                  className="card-night p-5 flex flex-col justify-between gap-4 hover:border-purple-400/40 transition"
                  style={
                    isCurrent
                      ? {
                          borderColor: "rgba(74, 222, 128, 0.55)",
                          boxShadow: "0 0 0 1px rgba(74, 222, 128, 0.25)",
                        }
                      : undefined
                  }
                >
                  <div className="space-y-2.5">
                    <div className="flex items-start justify-between gap-2">
                      <Link
                        href={`/workspaces/${ws.id}`}
                        onClick={() => setActiveWorkspaceId(ws.id)}
                        className="min-w-0 flex-1 group flex items-center gap-2"
                      >
                        <h3
                          className="text-base font-bold truncate group-hover:underline"
                          style={{ color: "var(--text-primary)" }}
                        >
                          {ws.name}
                        </h3>
                        {isCurrent && (
                          <span
                            className="inline-flex items-center gap-1 px-2 py-0.5 rounded-full text-[10px] font-bold flex-shrink-0"
                            style={{
                              background: "rgba(34, 197, 94, 0.16)",
                              border: "1px solid rgba(74, 222, 128, 0.45)",
                              color: "#86efac",
                            }}
                          >
                            ● Đang mở
                          </span>
                        )}
                      </Link>
                      {confirmDeleteId === ws.id ? (
                        <div className="flex items-center gap-1">
                          <button
                            type="button"
                            onClick={() => {
                              deleteWs.mutate(ws.id);
                              setConfirmDeleteId(null);
                            }}
                            className="px-2 py-0.5 rounded-md text-[11px] font-semibold bg-red-500/20 text-red-300 cursor-pointer"
                          >
                            Xóa
                          </button>
                          <button
                            type="button"
                            onClick={() => setConfirmDeleteId(null)}
                            className="px-2 py-0.5 rounded-md text-[11px] hover:bg-white/10 cursor-pointer"
                            style={{ color: "var(--text-secondary)" }}
                          >
                            Hủy
                          </button>
                        </div>
                      ) : (
                        <button
                          type="button"
                          onClick={() => setConfirmDeleteId(ws.id)}
                          title="Xóa không gian học tập"
                          className="p-1 rounded-md hover:bg-red-500/15 transition cursor-pointer"
                          style={{ color: "var(--text-muted)" }}
                        >
                          <Trash2 size={14} />
                        </button>
                      )}
                    </div>

                    {ws.subject && (
                      <span
                        className="inline-flex items-center gap-1 px-2 py-0.5 rounded-full text-[11px] font-medium"
                        style={{
                          background: "rgba(109, 94, 252, 0.16)",
                          border: "1px solid rgba(160, 140, 255, 0.3)",
                          color: "#c4b5fd",
                        }}
                      >
                        <BookOpen size={11} />
                        {ws.subject}
                      </span>
                    )}

                    {ws.learning_goal && (
                      <p className="text-xs line-clamp-2 flex items-start gap-1.5" style={{ color: "var(--text-secondary)" }}>
                        <Target size={12} className="mt-0.5 flex-shrink-0" style={{ color: "#f0abfc" }} />
                        <span>{ws.learning_goal}</span>
                      </p>
                    )}

                    <div className="grid grid-cols-2 gap-2 pt-1 text-xs" style={{ color: "var(--text-secondary)" }}>
                      <span className="inline-flex items-center gap-1.5">
                        <FileText size={12} style={{ color: "#8b9cff" }} />
                        {ws.document_count} tài liệu
                      </span>
                      <span className="inline-flex items-center gap-1.5">
                        <MessageSquare size={12} style={{ color: "#5eead4" }} />
                        {ws.conversation_count} cuộc trò chuyện
                      </span>
                      <span className="inline-flex items-center gap-1.5">
                        <FileQuestion size={12} style={{ color: "#fbbf24" }} />
                        {ws.quiz_count} quiz
                      </span>
                      <span className="inline-flex items-center gap-1.5">
                        <Brain size={12} style={{ color: "#c084fc" }} />
                        {ws.flashcard_set_count} flashcard
                      </span>
                    </div>
                  </div>

                  <Link
                    href={`/workspaces/${ws.id}`}
                    onClick={() => setActiveWorkspaceId(ws.id)}
                    className="inline-flex items-center justify-center gap-1.5 w-full py-2 rounded-xl text-xs font-semibold transition hover:bg-white/10"
                    style={{
                      background: isCurrent ? "rgba(34, 197, 94, 0.16)" : "rgba(109, 94, 252, 0.14)",
                      border: isCurrent
                        ? "1px solid rgba(74, 222, 128, 0.42)"
                        : "1px solid rgba(160, 140, 255, 0.28)",
                      color: isCurrent ? "#86efac" : "#c4b5fd",
                    }}
                  >
                    {isCurrent ? "Đang mở · Vào tiếp" : "Mở không gian"}
                    <ArrowRight size={13} />
                  </Link>
                </div>
                );
              })}
            </div>
          )}
        </div>
      </main>
    </div>
  );
}
