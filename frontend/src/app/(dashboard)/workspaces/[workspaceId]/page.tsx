"use client";

import { use, useEffect, useRef, useState } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import {
  ArrowLeft,
  BarChart3,
  BookOpen,
  Brain,
  Clock,
  FileQuestion,
  FileText,
  FolderKanban,
  Link2,
  Loader2,
  LogOut,
  Map,
  MessageSquare,
  Plus,
  Target,
  Unlink,
  Upload,
} from "lucide-react";
import { Sidebar } from "@/components/layout/Sidebar";
import { GlobalSearchButton, NotificationBell } from "@/components/layout/GlobalUtilities";
import { UserAvatarButton } from "@/components/layout/UserAvatarButton";
import { DocumentClassificationPanel } from "@/components/study/DocumentClassificationBadge";
import { useDocuments } from "@/hooks/useDocuments";
import {
  useAttachWorkspaceDocument,
  useCreateWorkspaceConversation,
  useStudyWorkspace,
  useUnlinkWorkspaceDocument,
  useUploadWorkspaceDocument,
  useWorkspaceConversations,
  useWorkspaceDocuments,
  useWorkspaceProgress,
} from "@/hooks/useStudyWorkspaces";
import { useChatStore } from "@/store/chatStore";
import { useWorkspaceStore } from "@/store/workspaceStore";
import toast from "react-hot-toast";

type TabId = "documents" | "conversations" | "progress";

export default function StudyWorkspaceDetailPage({
  params,
}: {
  params: Promise<{ workspaceId: string }>;
}) {
  const { workspaceId } = use(params);
  const router = useRouter();
  const fileInputRef = useRef<HTMLInputElement>(null);

  const [tab, setTab] = useState<TabId>("documents");
  const [newConvTitle, setNewConvTitle] = useState("");
  const [showAttach, setShowAttach] = useState(false);

  const { data: ws, isLoading } = useStudyWorkspace(workspaceId);
  const { data: wsDocs = [] } = useWorkspaceDocuments(workspaceId);
  const { data: allDocs = [] } = useDocuments();
  const { data: conversations = [] } = useWorkspaceConversations(workspaceId);
  const { data: progress } = useWorkspaceProgress(workspaceId);

  const uploadDoc = useUploadWorkspaceDocument(workspaceId);
  const attachDoc = useAttachWorkspaceDocument(workspaceId);
  const unlinkDoc = useUnlinkWorkspaceDocument(workspaceId);
  const createConv = useCreateWorkspaceConversation(workspaceId);
  const ensureConversation = useChatStore((s) => s.ensureConversation);
  const { setActiveWorkspaceId, clearActiveWorkspace } = useWorkspaceStore();

  useEffect(() => {
    if (workspaceId) setActiveWorkspaceId(workspaceId);
  }, [workspaceId, setActiveWorkspaceId]);

  const wsDocIds = new Set(wsDocs.map((d) => d.id));
  const attachableDocs = allDocs.filter((d) => !wsDocIds.has(d.id));

  const handleFileChange = (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    if (file) {
      uploadDoc.mutate(file);
    }
    e.target.value = "";
  };

  const handleOpenConversation = (id: string, title: string) => {
    ensureConversation(id, title);
    router.push(`/chat/${id}`);
  };

  const handleCreateConversation = async (e: React.FormEvent) => {
    e.preventDefault();
    const title = newConvTitle.trim() || `${ws?.name ?? "Học tập"} — Thảo luận mới`;
    const created = await createConv.mutateAsync({ title });
    setNewConvTitle("");
    handleOpenConversation(created.id, created.title);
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
          <div className="flex items-center gap-3 min-w-0">
            <Link
              href="/workspaces"
              className="inline-flex items-center gap-1.5 px-2.5 py-1.5 rounded-lg text-xs font-medium hover:bg-white/5 flex-shrink-0"
              style={{ color: "var(--text-secondary)", border: "1px solid var(--border-subtle)" }}
            >
              <ArrowLeft size={13} />
              Workspaces
            </Link>
            <span
              className="inline-flex items-center gap-1.5 px-2.5 py-1 rounded-full text-xs font-bold flex-shrink-0"
              style={{
                background: "rgba(34, 197, 94, 0.14)",
                border: "1px solid rgba(74, 222, 128, 0.4)",
                color: "#86efac",
              }}
            >
              <span className="w-2 h-2 rounded-full bg-emerald-400" />
              Đang ở không gian:
            </span>
            <h1 className="text-base font-bold truncate" style={{ color: "var(--text-primary)" }}>
              {ws?.name ?? "Không gian học tập"}
            </h1>
          </div>

          <div className="flex items-center gap-2.5">
            <button
              type="button"
              onClick={() => {
                clearActiveWorkspace();
                useChatStore.getState().setActiveConversation(null);
                toast.success("Đã thoát khỏi không gian học tập");
                router.push("/workspaces");
              }}
              className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg text-xs font-semibold hover:bg-red-500/15 transition cursor-pointer"
              style={{ color: "#fca5a5", border: "1px solid rgba(248, 113, 113, 0.35)" }}
              title="Thoát khỏi không gian học tập hiện tại"
            >
              <LogOut size={13} />
              Thoát không gian
            </button>
            <GlobalSearchButton />
            <NotificationBell />
            <UserAvatarButton size={34} triggerVariant="topbar" />
          </div>
        </header>

        <div className="max-w-6xl mx-auto px-3 sm:px-6 lg:px-8 py-5 sm:py-7 space-y-6">
          {isLoading ? (
            <div className="h-28 rounded-2xl animate-pulse" style={{ background: "rgba(255,255,255,0.04)" }} />
          ) : ws ? (
            <section className="card-night p-6 flex flex-col md:flex-row md:items-center justify-between gap-4">
              <div className="space-y-2 min-w-0">
                <div className="flex flex-wrap items-center gap-2">
                  <h2 className="text-xl font-bold" style={{ color: "var(--text-primary)" }}>
                    {ws.name}
                  </h2>
                  {ws.subject && (
                    <span
                      className="inline-flex items-center gap-1 px-2.5 py-0.5 rounded-full text-xs font-medium"
                      style={{
                        background: "rgba(109, 94, 252, 0.18)",
                        border: "1px solid rgba(160, 140, 255, 0.35)",
                        color: "#c4b5fd",
                      }}
                    >
                      <BookOpen size={12} />
                      {ws.subject}
                    </span>
                  )}
                </div>
                {ws.learning_goal && (
                  <p className="text-sm flex items-center gap-1.5" style={{ color: "var(--text-secondary)" }}>
                    <Target size={14} style={{ color: "#f0abfc" }} />
                    {ws.learning_goal}
                  </p>
                )}
                {ws.description && (
                  <p className="text-xs" style={{ color: "var(--text-muted)" }}>
                    {ws.description}
                  </p>
                )}
              </div>

              <div className="flex items-center gap-2 flex-shrink-0">
                <input
                  ref={fileInputRef}
                  type="file"
                  accept=".pdf,.docx,.txt,.md,.markdown,.epub,.png,.jpg,.jpeg,.webp,.tif,.tiff,.bmp,.py,.js,.ts,.tsx,.jsx,.java,.cpp,.c,.h,.cs,.go,.rs,.sql,.json,.csv,.html,.css,.yaml,.yml"
                  className="hidden"
                  onChange={handleFileChange}
                />
                <button
                  type="button"
                  disabled={uploadDoc.isPending}
                  onClick={() => fileInputRef.current?.click()}
                  className="inline-flex items-center gap-1.5 px-3.5 py-2 rounded-xl text-xs font-semibold text-white cursor-pointer disabled:opacity-60"
                  style={{ background: "linear-gradient(135deg, var(--accent-from), var(--accent-to))" }}
                >
                  {uploadDoc.isPending ? <Loader2 size={13} className="animate-spin" /> : <Upload size={13} />}
                  Tải tài liệu lên
                </button>
              </div>
            </section>
          ) : null}

          {/* Tabs */}
          <div
            className="inline-flex items-center gap-1 p-1 rounded-xl"
            style={{ background: "rgba(13,13,38,0.8)", border: "1px solid var(--border-subtle)" }}
          >
            {(
              [
                { id: "documents", label: `Thư viện tài liệu (${wsDocs.length})`, icon: FileText },
                { id: "conversations", label: `Cuộc trò chuyện (${conversations.length})`, icon: MessageSquare },
                { id: "progress", label: "Tiến độ Workspace", icon: BarChart3 },
              ] as const
            ).map((t) => {
              const Icon = t.icon;
              const active = tab === t.id;
              return (
                <button
                  key={t.id}
                  type="button"
                  onClick={() => setTab(t.id)}
                  className="inline-flex items-center gap-1.5 px-3.5 py-2 rounded-lg text-xs font-medium transition cursor-pointer"
                  style={
                    active
                      ? {
                          background: "linear-gradient(135deg, rgba(109,94,252,0.42), rgba(160,107,255,0.22))",
                          border: "1px solid rgba(160,140,255,0.42)",
                          color: "var(--text-primary)",
                        }
                      : { color: "var(--text-secondary)", border: "1px solid transparent" }
                  }
                >
                  <Icon size={13} />
                  {t.label}
                </button>
              );
            })}
          </div>

          {/* Tab: Document Library */}
          {tab === "documents" && (
            <section className="space-y-4">
              <div className="flex items-center justify-between gap-3">
                <p className="text-xs" style={{ color: "var(--text-secondary)" }}>
                  Tài liệu trong Workspace được dùng chung cho mọi cuộc trò chuyện bên trong. Gỡ tài liệu chỉ bỏ liên kết, không xóa file gốc.
                </p>
                {attachableDocs.length > 0 && (
                  <button
                    type="button"
                    onClick={() => setShowAttach((v) => !v)}
                    className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg text-xs font-medium hover:bg-white/5 flex-shrink-0 cursor-pointer"
                    style={{ color: "#c4b5fd", border: "1px solid rgba(160,140,255,0.35)" }}
                  >
                    <Link2 size={13} />
                    Gắn từ thư viện ({attachableDocs.length})
                  </button>
                )}
              </div>

              {showAttach && attachableDocs.length > 0 && (
                <div className="card-night p-4 space-y-2.5">
                  <p className="text-xs font-semibold" style={{ color: "#c4b5fd" }}>
                    Chọn tài liệu có sẵn từ thư viện cá nhân để dùng chung trong không gian này:
                  </p>
                  <div className="grid grid-cols-1 md:grid-cols-2 gap-2 max-h-48 overflow-y-auto">
                    {attachableDocs.map((d) => (
                      <div
                        key={d.id}
                        className="flex items-center justify-between gap-2 px-3 py-2 rounded-xl"
                        style={{ background: "rgba(8,8,24,0.6)", border: "1px solid var(--border-subtle)" }}
                      >
                        <span className="text-xs truncate" style={{ color: "var(--text-primary)" }}>
                          {d.title}
                        </span>
                        <button
                          type="button"
                          onClick={() => attachDoc.mutate(d.id)}
                          className="px-2.5 py-1 rounded-lg text-[11px] font-semibold text-white flex-shrink-0 cursor-pointer"
                          style={{ background: "linear-gradient(135deg, var(--accent-from), var(--accent-to))" }}
                        >
                          Gắn vào
                        </button>
                      </div>
                    ))}
                  </div>
                </div>
              )}

              {wsDocs.length === 0 ? (
                <div className="card-night p-8 text-center space-y-2">
                  <FileText size={30} className="mx-auto" style={{ color: "#8b9cff" }} />
                  <p className="text-sm font-semibold" style={{ color: "var(--text-primary)" }}>
                    Chưa có tài liệu nào trong không gian này
                  </p>
                  <p className="text-xs" style={{ color: "var(--text-secondary)" }}>
                    Tải tài liệu mới hoặc gắn tài liệu có sẵn từ thư viện cá nhân của bạn.
                  </p>
                </div>
              ) : (
                <div className="grid grid-cols-1 md:grid-cols-2 gap-3.5">
                  {wsDocs.map((doc) => (
                    <div
                      key={doc.id}
                      className="card-night p-4 flex flex-col justify-between gap-2"
                    >
                      <div className="flex items-start justify-between gap-3">
                        <div className="flex items-start gap-3 min-w-0 flex-1">
                          <FileText size={18} className="mt-0.5 flex-shrink-0" style={{ color: "#8b9cff" }} />
                          <div className="min-w-0 flex-1">
                            <p className="text-sm font-semibold truncate" style={{ color: "var(--text-primary)" }}>
                              {doc.title}
                            </p>
                            <DocumentClassificationPanel doc={doc} />
                          </div>
                        </div>
                        <button
                          type="button"
                          onClick={() => unlinkDoc.mutate(doc.id)}
                          title="Gỡ tài liệu khỏi không gian này (không xóa file gốc)"
                          className="inline-flex items-center gap-1 px-2.5 py-1 rounded-lg text-xs hover:bg-red-500/15 transition flex-shrink-0 cursor-pointer"
                          style={{ color: "#fca5a5", border: "1px solid rgba(248,113,113,0.25)" }}
                        >
                          <Unlink size={12} />
                          Gỡ
                        </button>
                      </div>
                    </div>
                  ))}
                </div>
              )}
            </section>
          )}

          {/* Tab: Conversations */}
          {tab === "conversations" && (
            <section className="space-y-4">
              <form onSubmit={handleCreateConversation} className="flex items-center gap-2.5">
                <input
                  value={newConvTitle}
                  onChange={(e) => setNewConvTitle(e.target.value)}
                  placeholder="Tên cuộc trò chuyện mới trong không gian này..."
                  className="flex-1 px-4 py-2.5 rounded-xl text-sm focus:outline-none"
                  style={{
                    background: "var(--bg-secondary)",
                    border: "1px solid var(--border-default)",
                    color: "var(--text-primary)",
                  }}
                />
                <button
                  type="submit"
                  disabled={createConv.isPending}
                  className="inline-flex items-center gap-1.5 px-4 py-2.5 rounded-xl text-xs font-semibold text-white cursor-pointer disabled:opacity-60"
                  style={{ background: "linear-gradient(135deg, var(--accent-from), var(--accent-to))" }}
                >
                  <Plus size={14} />
                  Tạo cuộc trò chuyện
                </button>
              </form>

              {conversations.length === 0 ? (
                <div className="card-night p-8 text-center text-sm" style={{ color: "var(--text-secondary)" }}>
                  Chưa có cuộc trò chuyện nào trong không gian này. Tạo cuộc trò chuyện mới để bắt đầu học với Moon AI Agent!
                </div>
              ) : (
                <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
                  {conversations.map((c) => (
                    <button
                      key={c.id}
                      type="button"
                      onClick={() => handleOpenConversation(c.id, c.title)}
                      className="card-night p-4 flex items-center justify-between gap-3 text-left hover:border-purple-400/40 transition cursor-pointer"
                    >
                      <div className="flex items-center gap-3 min-w-0">
                        <MessageSquare size={17} className="flex-shrink-0" style={{ color: "#5eead4" }} />
                        <div className="min-w-0">
                          <p className="text-sm font-semibold truncate" style={{ color: "var(--text-primary)" }}>
                            {c.title}
                          </p>
                          <p className="text-xs mt-0.5" style={{ color: "var(--text-muted)" }}>
                            ID: {c.id.slice(0, 12)}
                          </p>
                        </div>
                      </div>
                      <span className="text-xs font-medium flex-shrink-0" style={{ color: "#c4b5fd" }}>
                        Mở →
                      </span>
                    </button>
                  ))}
                </div>
              )}
            </section>
          )}

          {/* Tab: Progress */}
          {tab === "progress" && (
            <section className="grid grid-cols-2 md:grid-cols-3 gap-4">
              <MetricCard icon={FileText} color="#8b9cff" label="Tài liệu" value={String(progress?.documents ?? 0)} />
              <MetricCard
                icon={MessageSquare}
                color="#5eead4"
                label="Cuộc trò chuyện"
                value={String(progress?.conversations ?? 0)}
              />
              <MetricCard
                icon={FileQuestion}
                color="#fbbf24"
                label="Quiz / Lượt làm"
                value={`${progress?.quizzes ?? 0} / ${progress?.quiz_attempts ?? 0}`}
                sub={progress?.avg_quiz_score != null ? `Điểm TB: ${progress.avg_quiz_score}%` : undefined}
              />
              <MetricCard
                icon={Brain}
                color="#c084fc"
                label="Flashcards"
                value={`${progress?.flashcards ?? 0} thẻ`}
                sub={`${progress?.flashcard_sets ?? 0} bộ thẻ`}
              />
              <MetricCard
                icon={Map}
                color="#f0abfc"
                label="Lộ trình học"
                value={String(progress?.learning_paths ?? 0)}
              />
              <MetricCard
                icon={Clock}
                color="#60a5fa"
                label="Thời gian học"
                value={`${progress?.total_study_minutes ?? 0} phút`}
              />
            </section>
          )}
        </div>
      </main>
    </div>
  );
}

function MetricCard({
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
    <div className="card-night p-5">
      <div className="flex items-center gap-2 text-xs" style={{ color: "var(--text-secondary)" }}>
        <Icon size={14} style={{ color }} />
        <span>{label}</span>
      </div>
      <p className="text-2xl font-bold mt-2" style={{ color: "var(--text-primary)" }}>
        {value}
      </p>
      {sub && (
        <p className="text-xs mt-1" style={{ color: "var(--text-muted)" }}>
          {sub}
        </p>
      )}
    </div>
  );
}
