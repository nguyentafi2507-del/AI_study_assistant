"use client";

import { use, useEffect, useRef, useState } from "react";
import {
  Map,
  CheckCircle,
  Circle,
  Zap,
  Clock,
  Plus,
  X,
  Loader2,
  BookOpen,
  ArrowRight,
  Target,
  FileQuestion,
  Brain,
  MessageSquare,
  Trophy,
  Sparkles,
  FileText,
  Pencil,
  Trash2,
} from "lucide-react";
import { RightPanel } from "@/components/layout/RightPanel";
import { CollapsibleCard } from "@/components/study/CollapsibleCard";
import { CompletionCard, type Suggestion } from "@/components/study/CompletionCard";
import { ExportMenu } from "@/components/study/ExportMenu";
import { StepChatPanel } from "@/components/study/StepChatPanel";
import {
  useAddPathStep,
  useCreateManualLearningPath,
  useDeleteLearningPath,
  useDeletePathStep,
  useGenerateLearningPath,
  useGenerateLesson,
  useLearningPaths,
  useReadyDocs,
  useUpdatePathStep,
} from "@/hooks/useStudy";
import { useStudyTimer } from "@/hooks/useProgress";
import type { LearningPath } from "@/types/study";

const inputStyle = {
  background: "var(--bg-elevated)",
  border: "1px solid var(--border-default)",
  color: "var(--text-primary)",
};

function formatDuration(minutes: number): string {
  if (minutes < 60) return `${minutes} phút`;
  const h = Math.floor(minutes / 60);
  const m = minutes % 60;
  return m ? `${h} giờ ${m} phút` : `${h} giờ`;
}

function SourceBadge({ path }: { path: LearningPath }) {
  const n = path.document_ids?.length ?? 0;
  const withDocs = n > 0;
  const label = !withDocs ? "Kiến thức AI" : path.allow_external ? `${n} tài liệu + kiến thức ngoài` : `${n} tài liệu`;
  return (
    <span
      className="hidden sm:flex items-center gap-1.5 text-xs px-2.5 py-1 rounded-full flex-shrink-0"
      style={{
        background: withDocs ? "rgba(59,130,246,0.15)" : "rgba(168,85,247,0.15)",
        color: "var(--text-primary)",
        border: `1px solid ${withDocs ? "rgba(59,130,246,0.35)" : "rgba(168,85,247,0.35)"}`,
      }}
    >
      {withDocs ? <FileText size={12} /> : <Sparkles size={12} />}
      {label}
    </span>
  );
}

export default function LearningPathPage({ params }: { params: Promise<{ chatId: string }> }) {
  const { chatId } = use(params);
  const { data: paths = [], isLoading } = useLearningPaths(chatId);
  const readyDocs = useReadyDocs(chatId);
  const generate = useGenerateLearningPath(chatId);
  const createManualPath = useCreateManualLearningPath(chatId);
  const addStep = useAddPathStep(chatId);
  const updateStep = useUpdatePathStep(chatId);
  const deleteStep = useDeletePathStep(chatId);
  const lesson = useGenerateLesson(chatId);
  const del = useDeleteLearningPath(chatId);

  const [showForm, setShowForm] = useState(false);
  const [createMode, setCreateMode] = useState<"ai" | "manual">("ai");
  const [manualTitle, setManualTitle] = useState("");
  const [manualGoal, setManualGoal] = useState("");
  const [manualSteps, setManualSteps] = useState<{ topic: string; description: string; estimated_duration_minutes: number }[]>([
    { topic: "", description: "", estimated_duration_minutes: 30 },
    { topic: "", description: "", estimated_duration_minutes: 30 },
  ]);
  const [editingStepId, setEditingStepId] = useState<string | null>(null);
  const [editStepTopic, setEditStepTopic] = useState("");
  const [editStepDesc, setEditStepDesc] = useState("");
  const [addingStepPathId, setAddingStepPathId] = useState<string | null>(null);
  const [newStepTopic, setNewStepTopic] = useState("");
  const [newStepDesc, setNewStepDesc] = useState("");
  const [goal, setGoal] = useState("");
  const [deadline, setDeadline] = useState("");
  const [picked, setPicked] = useState<string[]>([]);
  const [allowExternal, setAllowExternal] = useState(false);
  const [offTopicWarning, setOffTopicWarning] = useState<string | null>(null);

  const [activePathId, setActivePathId] = useState<string | null>(null);
  const [openStepId, setOpenStepId] = useState<string | null>(null);
  const requested = useRef<Set<string>>(new Set());
  const topRef = useRef<HTMLDivElement>(null);

  const openPath = paths.find((p) => p.steps.some((s) => s.id === openStepId)) ?? null;
  const openStep = openPath?.steps.find((s) => s.id === openStepId) ?? null;
  const openSteps = openPath?.steps ?? [];
  const openIndex = openStep ? openSteps.findIndex((s) => s.id === openStep.id) : -1;
  const nextStep = openIndex >= 0 ? openSteps[openIndex + 1] : undefined;

  // Đo thời gian học: tính khi đang mở một chặng (bài giảng + hỏi đáp), dừng khi quay về bản đồ
  useStudyTimer("learning_path", chatId, !!openStep);

  // Mở chặng chưa có bài giảng thì tự sinh (mỗi chặng chỉ gửi một lần, lỗi thì bấm "Thử lại")
  useEffect(() => {
    if (!openStep || openStep.lesson_content) return;
    if (lesson.isPending || requested.current.has(openStep.id)) return;
    requested.current.add(openStep.id);
    lesson.mutate({ stepId: openStep.id });
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [openStep?.id, openStep?.lesson_content]);

  const scrollTop = () =>
    setTimeout(() => topRef.current?.scrollIntoView({ behavior: "smooth", block: "start" }), 60);

  const openLesson = (pathId: string, stepId: string) => {
    setActivePathId(pathId);
    setOpenStepId(stepId);
    scrollTop();
  };

  const backToMap = () => {
    setOpenStepId(null);
    scrollTop();
  };

  const retryLesson = () => {
    if (!openStep) return;
    requested.current.add(openStep.id);
    lesson.mutate({ stepId: openStep.id });
  };

  const rewriteLesson = () => {
    if (!openStep) return;
    requested.current.add(openStep.id);
    lesson.mutate({ stepId: openStep.id, regenerate: true });
  };

  const togglePick = (id: string) =>
    setPicked((p) => (p.includes(id) ? p.filter((x) => x !== id) : [...p, id]));

  const allPicked = readyDocs.length > 0 && picked.length === readyDocs.length;
  const canCreate = goal.trim().length >= 3;

  const handleGenerate = (forceOffTopic = false) => {
    if (!canCreate) return;
    setOffTopicWarning(null);
    generate.mutate(
      {
        goal: goal.trim(),
        deadline: deadline ? new Date(deadline).toISOString() : null,
        document_ids: picked,
        allow_external: picked.length > 0 && allowExternal,
        force_off_topic: forceOffTopic,
      },
      {
        onSuccess: (created) => {
          setShowForm(false);
          setGoal("");
          setDeadline("");
          setPicked([]);
          setAllowExternal(false);
          setOffTopicWarning(null);
          setActivePathId(created.id);
          setOpenStepId(null);
        },
        onError: (err: any) => {
          const detail = err?.response?.data?.detail;
          if (err?.response?.status === 409 && detail?.code === "OFF_TOPIC_WARNING") {
            setOffTopicWarning(detail.message || "Chủ đề này chưa có trong tài liệu của không gian.");
          }
        },
      }
    );
  };

  const handleDelete = (p: LearningPath) => {
    del.mutate(p.id, {
      onSuccess: () => {
        if (p.id === activePathId) setActivePathId(null);
      },
    });
  };

  const completionSuggestions: Suggestion[] = [
    {
      id: "quiz",
      title: "Làm Quiz tổng kết",
      desc: "Kiểm tra những gì bạn vừa học",
      icon: FileQuestion,
      color: "#fbbf24",
      href: `/chat/${chatId}/quiz`,
      primary: true,
    },
    {
      id: "flashcards",
      title: "Ôn bằng Flashcard",
      desc: "Ghi nhớ lâu hơn với thẻ ôn tập",
      icon: Brain,
      color: "#4ade80",
      href: `/chat/${chatId}/flashcards`,
    },
    {
      id: "new-path",
      title: "Lập lộ trình mới",
      desc: "Đặt mục tiêu học tiếp theo",
      icon: Plus,
      color: "#60a5fa",
      onClick: () => {
        setOpenStepId(null);
        setShowForm(true);
        scrollTop();
      },
    },
    {
      id: "chat",
      title: "Hỏi AI thêm",
      desc: "Quay lại chat để hỏi sâu hơn",
      icon: MessageSquare,
      color: "#a78bfa",
      href: `/chat/${chatId}`,
    },
  ];

  // ───────────────── MÀN HÌNH BÀI HỌC (bài giảng + chat liền một khung) ─────────────────
  if (openPath && openStep) {
    const loadingLesson = lesson.isPending && lesson.variables?.stepId === openStep.id;
    const failed = !openStep.lesson_content && !loadingLesson && requested.current.has(openStep.id);
    const fromDocs = (openPath.document_ids?.length ?? 0) > 0;
    const sourceText = !fromDocs
      ? "Bài giảng từ kiến thức AI"
      : openPath.allow_external
      ? "Dựa trên tài liệu, có bổ sung kiến thức ngoài"
      : "Chỉ dựa trên tài liệu";

    return (
      <StepChatPanel
        key={openStep.id}
        chatId={chatId}
        step={openStep}
        pathTitle={openPath.title}
        stepNumber={openIndex + 1}
        stepTotal={openSteps.length}
        fromDocs={fromDocs}
        sourceText={sourceText}
        nextTopic={nextStep?.topic}
        loadingLesson={loadingLesson}
        lessonFailed={failed}
        onRetryLesson={retryLesson}
        onRewriteLesson={rewriteLesson}
        onBack={backToMap}
        onContinue={() => (nextStep ? openLesson(openPath.id, nextStep.id) : backToMap())}
      />
    );
  }

  // ───────────────── DANH SÁCH LỘ TRÌNH ─────────────────
  const renderPathBody = (path: LearningPath) => {
    const steps = path.steps;
    const completed = steps.filter((s) => s.is_completed).length;
    const progress = steps.length ? Math.round((completed / steps.length) * 100) : 0;
    const allDone = steps.length > 0 && completed === steps.length;
    const activeStepId = steps.find((s) => !s.is_completed)?.id;
    const remaining = steps.filter((s) => !s.is_completed).reduce((sum, s) => sum + s.estimated_duration_minutes, 0);

    return (
      <>
        {allDone && (
          <CompletionCard
            grade={{
              emoji: "🎓",
              title: "Bạn đã hoàn thành lộ trình!",
              message: `Chúc mừng, bạn đã học xong ${steps.length} chặng của "${path.title}".`,
              stars: 3,
            }}
            celebrate
            stats={[
              { label: "Chặng đã học", value: `${completed}/${steps.length}` },
              {
                label: "Thời lượng",
                value: formatDuration(steps.reduce((s, x) => s + x.estimated_duration_minutes, 0)),
              },
            ]}
            suggestions={completionSuggestions}
          />
        )}

        <div
          className="p-4 rounded-2xl mb-6"
          style={{
            background: "linear-gradient(135deg, rgba(99,102,241,0.14), rgba(139,92,246,0.08))",
            border: "1px solid rgba(99,102,241,0.3)",
          }}
        >
          <p className="text-sm" style={{ color: "var(--text-secondary)" }}>
            <span style={{ color: "var(--text-primary)", fontWeight: 600 }}>Mục tiêu: </span>
            {path.goal}
          </p>
          <div className="flex items-center justify-between mt-3 mb-2 text-sm" style={{ color: "var(--text-secondary)" }}>
            <span>
              {completed}/{steps.length} chặng
              {remaining > 0 ? ` · Còn khoảng ${formatDuration(remaining)}` : ""}
            </span>
            <span className="font-bold" style={{ color: "var(--text-primary)" }}>
              {progress}%
            </span>
          </div>
          <div className="h-2.5 rounded-full overflow-hidden" style={{ background: "rgba(0,0,0,0.3)" }}>
            <div
              className="h-full rounded-full transition-all duration-700"
              style={{
                width: `${progress}%`,
                background: "linear-gradient(90deg, var(--accent-from), var(--accent-to))",
              }}
            />
          </div>
          {!allDone && activeStepId && (
            <button
              onClick={() => openLesson(path.id, activeStepId)}
              className="mt-4 flex items-center gap-2 px-5 py-2.5 rounded-xl text-sm font-semibold text-white"
              style={{ background: "linear-gradient(135deg, var(--accent-from), var(--accent-to))" }}
            >
              <Zap size={15} />
              {completed === 0 ? "Bắt đầu học" : "Tiếp tục học"}
            </button>
          )}
        </div>

        <div className="relative">
          <div className="absolute left-[19px] top-0 bottom-0 w-0.5" style={{ background: "var(--border-default)" }} />
          <div className="space-y-4">
            {steps.map((step, idx) => {
              const done = step.is_completed;
              const isActive = step.id === activeStepId;
              return (
                <div key={step.id} className="relative flex gap-4 pl-12">
                  <div
                    className="absolute left-0 flex items-center justify-center w-10 h-10 rounded-full flex-shrink-0 z-10"
                    style={{
                      background: done
                        ? "linear-gradient(135deg, #22c55e, #16a34a)"
                        : isActive
                        ? "linear-gradient(135deg, var(--accent-from), var(--accent-to))"
                        : "var(--bg-elevated)",
                      border: `2px solid ${done ? "#22c55e" : isActive ? "var(--accent-from)" : "var(--border-strong)"}`,
                      boxShadow: isActive ? "0 0 16px rgba(99,102,241,0.45)" : "none",
                    }}
                  >
                    {done ? (
                      <CheckCircle size={18} color="white" />
                    ) : isActive ? (
                      <Zap size={16} color="white" />
                    ) : (
                      <Circle size={16} style={{ color: "var(--text-secondary)" }} />
                    )}
                  </div>

                  <button
                    onClick={() => openLesson(path.id, step.id)}
                    className="flex-1 text-left p-4 rounded-2xl transition hover:brightness-110"
                    style={{
                      background: isActive
                        ? "rgba(99,102,241,0.12)"
                        : done
                        ? "rgba(34,197,94,0.08)"
                        : "var(--bg-tertiary)",
                      border: `1px solid ${
                        isActive ? "rgba(99,102,241,0.45)" : done ? "rgba(34,197,94,0.3)" : "var(--border-default)"
                      }`,
                    }}
                  >
                    <div className="flex items-center justify-between gap-3">
                      <h3 className="text-[15px] font-semibold" style={{ color: "var(--text-primary)" }}>
                        <span style={{ color: "var(--text-secondary)" }}>Chặng {idx + 1}: </span>
                        {step.topic}
                        {done ? (
                          <span
                            className="ml-2 text-[11px] px-2 py-0.5 rounded-full font-medium"
                            style={{ background: "rgba(34,197,94,0.2)", color: "#86efac" }}
                          >
                            Hoàn thành
                          </span>
                        ) : isActive ? (
                          <span
                            className="ml-2 text-[11px] px-2 py-0.5 rounded-full font-medium"
                            style={{ background: "rgba(99,102,241,0.25)", color: "#e9d5ff" }}
                          >
                            Đang học
                          </span>
                        ) : (
                          <span
                            className="ml-2 text-[11px] px-2 py-0.5 rounded-full font-medium"
                            style={{ background: "rgba(255,255,255,0.06)", color: "var(--text-muted)" }}
                          >
                            Sắp tới
                          </span>
                        )}
                      </h3>
                      <div className="flex items-center gap-2 text-xs flex-shrink-0" style={{ color: "var(--text-secondary)" }}>
                        <span className="inline-flex items-center gap-1">
                          <Clock size={12} />
                          {formatDuration(step.estimated_duration_minutes)}
                        </span>
                        <span
                          role="button"
                          tabIndex={0}
                          onClick={(e) => {
                            e.stopPropagation();
                            setEditingStepId(step.id);
                            setEditStepTopic(step.topic);
                            setEditStepDesc(step.description ?? "");
                          }}
                          title="Chỉnh sửa chặng"
                          className="p-1 rounded hover:bg-white/10"
                        >
                          <Pencil size={12} />
                        </span>
                        {steps.length > 1 && (
                          <span
                            role="button"
                            tabIndex={0}
                            onClick={(e) => {
                              e.stopPropagation();
                              deleteStep.mutate(step.id);
                            }}
                            title="Xóa chặng"
                            className="p-1 rounded hover:bg-red-500/15 text-red-300"
                          >
                            <Trash2 size={12} />
                          </span>
                        )}
                      </div>
                    </div>
                    {editingStepId === step.id && (
                      <div
                        className="mt-3 p-3 rounded-xl space-y-2"
                        style={{ background: "rgba(8,8,24,0.7)", border: "1px solid var(--border-default)" }}
                        onClick={(e) => e.stopPropagation()}
                      >
                        <input
                          value={editStepTopic}
                          onChange={(e) => setEditStepTopic(e.target.value)}
                          placeholder="Tên chặng..."
                          className="w-full px-3 py-1.5 rounded-lg text-xs focus:outline-none"
                          style={inputStyle}
                        />
                        <input
                          value={editStepDesc}
                          onChange={(e) => setEditStepDesc(e.target.value)}
                          placeholder="Mô tả chặng..."
                          className="w-full px-3 py-1.5 rounded-lg text-xs focus:outline-none"
                          style={inputStyle}
                        />
                        <div className="flex justify-end gap-2">
                          <span
                            role="button"
                            tabIndex={0}
                            onClick={() => setEditingStepId(null)}
                            className="px-2.5 py-1 rounded-lg text-xs hover:bg-white/10"
                            style={{ color: "var(--text-secondary)" }}
                          >
                            Hủy
                          </span>
                          <span
                            role="button"
                            tabIndex={0}
                            onClick={() =>
                              updateStep.mutate(
                                { stepId: step.id, topic: editStepTopic.trim(), description: editStepDesc.trim() },
                                { onSuccess: () => setEditingStepId(null) }
                              )
                            }
                            className="px-3 py-1 rounded-lg text-xs font-semibold text-white"
                            style={{ background: "linear-gradient(135deg, var(--accent-from), var(--accent-to))" }}
                          >
                            Lưu
                          </span>
                        </div>
                      </div>
                    )}
                    {step.description && (
                      <p className="text-sm mt-1.5" style={{ color: "var(--text-secondary)" }}>
                        {step.description}
                      </p>
                    )}
                    {step.objectives && step.objectives.length > 0 && (
                      <ul className="mt-2.5 space-y-1">
                        {step.objectives.map((o, i) => (
                          <li key={i} className="flex gap-2 text-sm" style={{ color: "var(--text-secondary)" }}>
                            <Target size={13} className="flex-shrink-0 mt-1" color="var(--accent-from)" />
                            {o}
                          </li>
                        ))}
                      </ul>
                    )}
                    <div className="flex items-center justify-between mt-3">
                      <span className="text-xs" style={{ color: step.lesson_content ? "#4ade80" : "var(--text-secondary)" }}>
                        {step.lesson_content ? "Bài giảng đã sẵn sàng" : "Bài giảng sẽ được soạn khi bạn mở"}
                      </span>
                      <span className="flex items-center gap-1 text-sm font-semibold" style={{ color: "var(--accent-from)" }}>
                        {done ? "Xem lại bài giảng" : "Học chặng này"} <ArrowRight size={14} />
                      </span>
                    </div>
                  </button>
                </div>
              );
            })}

            {allDone && (
              <div className="relative flex gap-4 pl-12">
                <div
                  className="absolute left-0 flex items-center justify-center w-10 h-10 rounded-full z-10"
                  style={{ background: "linear-gradient(135deg, #f59e0b, #f97316)", border: "2px solid #f59e0b" }}
                >
                  <Trophy size={18} color="white" />
                </div>
                <p className="flex-1 p-4 text-[15px] font-semibold" style={{ color: "var(--text-primary)" }}>
                  Đích đến: bạn đã hoàn thành lộ trình 🎉
                </p>
              </div>
            )}

            {/* Nút thêm chặng mới vào lộ trình */}
            <div className="pl-12 pt-1">
              {addingStepPathId === path.id ? (
                <div className="card-night p-4 space-y-2.5">
                  <input
                    value={newStepTopic}
                    onChange={(e) => setNewStepTopic(e.target.value)}
                    placeholder="Tên chặng học mới..."
                    className="w-full px-3 py-2 rounded-xl text-sm focus:outline-none"
                    style={inputStyle}
                  />
                  <input
                    value={newStepDesc}
                    onChange={(e) => setNewStepDesc(e.target.value)}
                    placeholder="Mô tả ngắn (không bắt buộc)..."
                    className="w-full px-3 py-1.5 rounded-xl text-xs focus:outline-none"
                    style={inputStyle}
                  />
                  <div className="flex justify-end gap-2">
                    <button
                      type="button"
                      onClick={() => setAddingStepPathId(null)}
                      className="px-3 py-1.5 rounded-lg text-xs hover:bg-white/10 cursor-pointer"
                      style={{ color: "var(--text-secondary)" }}
                    >
                      Hủy
                    </button>
                    <button
                      type="button"
                      disabled={addStep.isPending || !newStepTopic.trim()}
                      onClick={() =>
                        addStep.mutate(
                          { pathId: path.id, topic: newStepTopic.trim(), description: newStepDesc.trim() || undefined },
                          {
                            onSuccess: () => {
                              setNewStepTopic("");
                              setNewStepDesc("");
                              setAddingStepPathId(null);
                            },
                          }
                        )
                      }
                      className="px-3.5 py-1.5 rounded-lg text-xs font-semibold text-white cursor-pointer disabled:opacity-50"
                      style={{ background: "linear-gradient(135deg, var(--accent-from), var(--accent-to))" }}
                    >
                      Thêm chặng
                    </button>
                  </div>
                </div>
              ) : (
                <button
                  type="button"
                  onClick={() => setAddingStepPathId(path.id)}
                  className="inline-flex items-center gap-1.5 px-3.5 py-2 rounded-xl text-xs font-semibold hover:bg-white/5 cursor-pointer"
                  style={{ color: "#c4b5fd", border: "1px dashed var(--border-default)" }}
                >
                  <Plus size={13} /> Thêm chặng học vào lộ trình này
                </button>
              )}
            </div>
          </div>
        </div>
      </>
    );
  };

  return (
    <div className="flex h-full min-h-0">
      <div className="flex-1 overflow-y-auto px-3 sm:px-6 lg:px-8 py-5 sm:py-8 min-w-0 animate-fade-in">
        <div ref={topRef} />

        <div
          className="rounded-3xl px-4 sm:px-6 py-4 sm:py-5 mb-6 flex items-center justify-between gap-4 flex-wrap"
          style={{
            background:
              "radial-gradient(360px 200px at 90% 30%, rgba(96,165,250,0.22), transparent 70%), linear-gradient(135deg, rgba(28,27,74,0.75), rgba(13,13,38,0.88))",
            border: "1px solid var(--border-default)",
          }}
        >
          <div className="flex items-center gap-3.5">
            <div
              className="flex items-center justify-center w-12 h-12 rounded-2xl flex-shrink-0"
              style={{ background: "rgba(59,130,246,0.16)", border: "1px solid rgba(96,165,250,0.35)" }}
            >
              <Map size={22} color="#60a5fa" />
            </div>
            <div>
              <h1 className="text-2xl font-bold" style={{ color: "var(--text-primary)" }}>
                Lộ trình học tập
              </h1>
              <p className="text-sm mt-0.5" style={{ color: "var(--text-secondary)" }}>
                Lộ trình và bài giảng từng chặng do Moon AI soạn theo mục tiêu của bạn
              </p>
            </div>
          </div>
          <button
            onClick={() => setShowForm((v) => !v)}
            className="flex items-center gap-2 px-5 py-2.5 rounded-xl text-sm font-semibold text-white hover:brightness-110 transition"
            style={{
              background: "linear-gradient(135deg, var(--accent-from), var(--accent-to))",
              boxShadow: "0 6px 20px rgba(109,94,252,0.35)",
            }}
          >
            {showForm ? <X size={15} /> : <Plus size={15} />}
            {showForm ? "Đóng" : "Tạo lộ trình mới"}
          </button>
        </div>

        {showForm && (
          <div className="card-night p-5 mb-6 space-y-4">
            <div className="inline-flex gap-1 p-1 rounded-xl" style={{ background: "rgba(8,8,24,0.7)", border: "1px solid var(--border-subtle)" }}>
              <button
                type="button"
                onClick={() => setCreateMode("ai")}
                className="px-3.5 py-1.5 rounded-lg text-xs font-semibold cursor-pointer"
                style={
                  createMode === "ai"
                    ? { background: "linear-gradient(135deg, var(--accent-from), var(--accent-to))", color: "white" }
                    : { color: "var(--text-secondary)" }
                }
              >
                AI tạo lộ trình
              </button>
              <button
                type="button"
                onClick={() => setCreateMode("manual")}
                className="px-3.5 py-1.5 rounded-lg text-xs font-semibold cursor-pointer"
                style={
                  createMode === "manual"
                    ? { background: "linear-gradient(135deg, var(--accent-from), var(--accent-to))", color: "white" }
                    : { color: "var(--text-secondary)" }
                }
              >
                Tự tạo lộ trình thủ công
              </button>
            </div>

            {createMode === "manual" ? (
              <div className="space-y-3">
                <input
                  value={manualTitle}
                  onChange={(e) => setManualTitle(e.target.value)}
                  placeholder="Tên lộ trình học..."
                  className="w-full px-3.5 py-2 rounded-xl text-sm focus:outline-none"
                  style={inputStyle}
                />
                <input
                  value={manualGoal}
                  onChange={(e) => setManualGoal(e.target.value)}
                  placeholder="Mục tiêu cần đạt..."
                  className="w-full px-3.5 py-2 rounded-xl text-sm focus:outline-none"
                  style={inputStyle}
                />
                {manualSteps.map((ms, idx) => (
                  <div
                    key={idx}
                    className="p-3 rounded-xl space-y-2"
                    style={{ background: "rgba(8,8,24,0.55)", border: "1px solid var(--border-subtle)" }}
                  >
                    <div className="flex items-center justify-between">
                      <span className="text-xs font-bold" style={{ color: "#c4b5fd" }}>Chặng {idx + 1}</span>
                      {manualSteps.length > 1 && (
                        <button
                          type="button"
                          onClick={() => setManualSteps((prev) => prev.filter((_, i) => i !== idx))}
                          className="p-1 text-red-300 hover:bg-red-500/15 rounded cursor-pointer"
                        >
                          <Trash2 size={12} />
                        </button>
                      )}
                    </div>
                    <input
                      value={ms.topic}
                      onChange={(e) =>
                        setManualSteps((prev) =>
                          prev.map((it, i) => (i === idx ? { ...it, topic: e.target.value } : it))
                        )
                      }
                      placeholder="Tên chủ đề chặng học..."
                      className="w-full px-3 py-1.5 rounded-lg text-xs focus:outline-none"
                      style={inputStyle}
                    />
                    <input
                      value={ms.description}
                      onChange={(e) =>
                        setManualSteps((prev) =>
                          prev.map((it, i) => (i === idx ? { ...it, description: e.target.value } : it))
                        )
                      }
                      placeholder="Mô tả nội dung (không bắt buộc)..."
                      className="w-full px-3 py-1.5 rounded-lg text-xs focus:outline-none"
                      style={inputStyle}
                    />
                  </div>
                ))}
                <div className="flex items-center justify-between gap-2">
                  <button
                    type="button"
                    onClick={() =>
                      setManualSteps((prev) => [...prev, { topic: "", description: "", estimated_duration_minutes: 30 }])
                    }
                    className="inline-flex items-center gap-1 px-3 py-1.5 rounded-lg text-xs font-semibold hover:bg-white/10 cursor-pointer"
                    style={{ color: "#c4b5fd", border: "1px solid var(--border-default)" }}
                  >
                    <Plus size={12} /> Thêm chặng
                  </button>
                  <button
                    type="button"
                    disabled={createManualPath.isPending || !manualTitle.trim() || !manualGoal.trim()}
                    onClick={() => {
                      const valid = manualSteps
                        .map((s) => ({
                          topic: s.topic.trim(),
                          description: s.description.trim() || undefined,
                          estimated_duration_minutes: s.estimated_duration_minutes,
                        }))
                        .filter((s) => s.topic);
                      if (!valid.length) return;
                      createManualPath.mutate(
                        { title: manualTitle.trim(), goal: manualGoal.trim(), steps: valid },
                        {
                          onSuccess: () => {
                            setManualTitle("");
                            setManualGoal("");
                            setManualSteps([
                              { topic: "", description: "", estimated_duration_minutes: 30 },
                              { topic: "", description: "", estimated_duration_minutes: 30 },
                            ]);
                            setShowForm(false);
                          },
                        }
                      );
                    }}
                    className="inline-flex items-center gap-2 px-5 py-2 rounded-xl text-sm font-semibold text-white disabled:opacity-50 cursor-pointer"
                    style={{ background: "linear-gradient(135deg, var(--accent-from), var(--accent-to))" }}
                  >
                    {createManualPath.isPending && <Loader2 size={14} className="animate-spin" />}
                    Lưu lộ trình
                  </button>
                </div>
              </div>
            ) : (
            <>
            <label className="block text-sm" style={{ color: "var(--text-secondary)" }}>
              Mục tiêu học tập / chủ đề
              <textarea
                value={goal}
                onChange={(e) => {
                  setGoal(e.target.value);
                  if (offTopicWarning) setOffTopicWarning(null);
                }}
                rows={3}
                placeholder="Ví dụ: Nắm vững chương 1–3 để thi giữa kỳ, hoặc: Học cơ bản về mạng máy tính"
                className="mt-1 w-full px-3 py-2 rounded-xl text-sm resize-none"
                style={inputStyle}
              />
            </label>

            {offTopicWarning && (
              <div
                className="p-3.5 rounded-xl text-xs space-y-2.5"
                style={{
                  background: "rgba(245, 158, 11, 0.12)",
                  border: "1px solid rgba(251, 191, 36, 0.4)",
                  color: "#fde68a",
                }}
              >
                <p className="leading-relaxed">{offTopicWarning}</p>
                <div className="flex flex-wrap items-center gap-2">
                  <button
                    type="button"
                    disabled={generate.isPending}
                    onClick={() => handleGenerate(true)}
                    className="px-3.5 py-1.5 rounded-lg text-xs font-semibold text-white cursor-pointer disabled:opacity-60"
                    style={{ background: "linear-gradient(135deg, #f59e0b, #d97706)" }}
                  >
                    Vẫn tạo (gắn nhãn ngoài tài liệu)
                  </button>
                  <button
                    type="button"
                    onClick={() => setOffTopicWarning(null)}
                    className="px-3 py-1.5 rounded-lg text-xs font-medium hover:bg-white/10 transition cursor-pointer"
                    style={{ border: "1px solid rgba(251,191,36,0.4)", color: "#fef3c7" }}
                  >
                    Đổi chủ đề
                  </button>
                </div>
              </div>
            )}

            <label className="block text-sm" style={{ color: "var(--text-secondary)" }}>
              Hạn hoàn thành (không bắt buộc)
              <input
                type="date"
                value={deadline}
                onChange={(e) => setDeadline(e.target.value)}
                className="mt-1 w-full px-3 py-2 rounded-xl text-sm"
                style={inputStyle}
              />
            </label>

            {/* Chọn tài liệu */}
            <div>
              <div className="flex items-center justify-between mb-2">
                <p className="text-sm" style={{ color: "var(--text-secondary)" }}>
                  Tài liệu dùng cho lộ trình (không bắt buộc)
                </p>
                {readyDocs.length > 0 && (
                  <button
                    type="button"
                    onClick={() => setPicked(allPicked ? [] : readyDocs.map((d) => d.id))}
                    className="text-xs underline"
                    style={{ color: "var(--accent-from)" }}
                  >
                    {allPicked ? "Bỏ chọn tất cả" : "Chọn tất cả"}
                  </button>
                )}
              </div>

              {readyDocs.length === 0 ? (
                <p className="text-sm" style={{ color: "var(--text-secondary)" }}>
                  Chưa có tài liệu sẵn sàng. Bạn vẫn có thể tạo lộ trình, AI sẽ dùng kiến thức của nó. Muốn bám
                  tài liệu thì upload PDF ở khung bên phải.
                </p>
              ) : (
                <div
                  className="p-3 rounded-xl space-y-1.5 max-h-44 overflow-y-auto"
                  style={{ background: "var(--bg-tertiary)", border: "1px solid var(--border-default)" }}
                >
                  {readyDocs.map((d) => (
                    <label
                      key={d.id}
                      className="flex items-center gap-2.5 text-sm cursor-pointer"
                      style={{ color: "var(--text-primary)" }}
                    >
                      <input type="checkbox" checked={picked.includes(d.id)} onChange={() => togglePick(d.id)} />
                      <FileText size={14} style={{ color: "var(--accent-from)" }} className="flex-shrink-0" />
                      <span className="truncate">{d.title}</span>
                    </label>
                  ))}
                </div>
              )}

              {picked.length > 0 ? (
                <div className="mt-3">
                  <label
                    className="flex items-start gap-2.5 text-sm cursor-pointer"
                    style={{ color: "var(--text-primary)" }}
                  >
                    <input
                      type="checkbox"
                      className="mt-0.5"
                      checked={allowExternal}
                      onChange={(e) => setAllowExternal(e.target.checked)}
                    />
                    <span>
                      Cho phép AI dùng kiến thức ngoài tài liệu
                      <span className="block text-xs mt-0.5" style={{ color: "var(--text-secondary)" }}>
                        {allowExternal
                          ? "AI ưu tiên tài liệu và bổ sung kiến thức ngoài khi cần (có ghi rõ phần bổ sung)."
                          : "AI chỉ được dựa trên nội dung các tài liệu đã chọn."}
                      </span>
                    </span>
                  </label>
                </div>
              ) : (
                readyDocs.length > 0 && (
                  <p className="text-xs mt-2" style={{ color: "var(--text-secondary)" }}>
                    Không chọn tài liệu nào: AI sẽ tự soạn lộ trình và bài giảng bằng kiến thức của nó. Nội dung nên
                    được đối chiếu thêm với giáo trình.
                  </p>
                )
              )}
            </div>

            <button
              onClick={() => handleGenerate(false)}
              disabled={generate.isPending || !canCreate}
              className="flex items-center gap-2 px-5 py-2.5 rounded-xl text-sm font-semibold text-white disabled:opacity-60"
              style={{ background: "linear-gradient(135deg, var(--accent-from), var(--accent-to))" }}
            >
              {generate.isPending && <Loader2 size={14} className="animate-spin" />}
              {generate.isPending ? "AI đang lập lộ trình..." : "Tạo lộ trình"}
            </button>
            </>
            )}
          </div>
        )}

        {isLoading ? (
          <Loader2 size={18} className="animate-spin" style={{ color: "var(--text-secondary)" }} />
        ) : paths.length === 0 ? (
          <div
            className="card-night p-8 text-center"
            style={{ borderStyle: "dashed", borderColor: "var(--border-strong)" }}
          >
            <BookOpen size={24} className="mx-auto mb-2" style={{ color: "var(--text-secondary)" }} />
            <p className="text-sm font-medium" style={{ color: "var(--text-primary)" }}>
              Chưa có lộ trình nào
            </p>
            <p className="text-sm mt-1" style={{ color: "var(--text-secondary)" }}>
              Chọn &quot;Tạo lộ trình mới&quot; và nhập chủ đề để AI lập các chặng học
            </p>
          </div>
        ) : (
          <div className="space-y-3">
            {paths.map((p) => {
              const done = p.steps.filter((s) => s.is_completed).length;
              const pct = p.steps.length ? Math.round((done / p.steps.length) * 100) : 0;
              return (
                <CollapsibleCard
                  key={p.id}
                  icon={Map}
                  color="#60a5fa"
                  title={p.title}
                  subtitle={`${done}/${p.steps.length} chặng · ${pct}% hoàn thành`}
                  badge={<SourceBadge path={p} />}
                  defaultOpen={p.id === activePathId || paths.length === 1}
                  onDelete={() => handleDelete(p)}
                  deleting={del.isPending && del.variables === p.id}
                >
                  <div className="flex justify-end mb-3">
                    <ExportMenu
                      endpointBase={`/export/learning-path/${p.id}`}
                      conversationId={chatId}
                      title={p.title}
                      formats={["pdf", "docx", "xlsx", "csv"]}
                      compact
                    />
                  </div>
                  {renderPathBody(p)}
                </CollapsibleCard>
              );
            })}
          </div>
        )}
      </div>

      <RightPanel />
    </div>
  );
}