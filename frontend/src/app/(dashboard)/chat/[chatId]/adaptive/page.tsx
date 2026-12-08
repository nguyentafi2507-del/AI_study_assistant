"use client";

import { use, useEffect, useState } from "react";
import Link from "next/link";
import { useSearchParams } from "next/navigation";
import {
  ArrowRight,
  Brain,
  CalendarClock,
  CheckCircle2,
  Circle,
  Clock,
  Eye,
  FilePenLine,
  HelpCircle,
  Layers,
  Lightbulb,
  Loader2,
  Network,
  Plus,
  Save,
  Send,
  Sparkles,
  Timer,
  Trash2,
  Wand2,
} from "lucide-react";
import { RightPanel } from "@/components/layout/RightPanel";
import { KnowledgeGraphViewer } from "@/components/study/KnowledgeGraphViewer";
import { Markdown } from "@/components/study/Markdown";
import {
  useAdaptiveRecommendations,
  useConceptMastery,
  useCreateNote,
  useDeleteNote,
  useDeletePlanItem,
  useGenerateExercises,
  useGenerateKnowledgeGraph,
  useGenerateMockExam,
  useGeneratePlan,
  useGradeExercise,
  useKnowledgeGraph,
  useNoteAIAssist,
  useSmartNotes,
  useStudyPlanner,
  useTogglePlanItem,
  useUpdateNote,
  type InteractiveExercise,
  type MockExamData,
} from "@/hooks/useAdaptive";
import { useSubmitQuizAttempt } from "@/hooks/useProgress";
import { useWorkspaceByConversation } from "@/hooks/useStudyWorkspaces";

type TabId = "adaptive" | "graph" | "exam" | "exercises" | "planner" | "notes";

const TABS: { id: TabId; label: string; icon: typeof Sparkles }[] = [
  { id: "adaptive", label: "Học thích ứng", icon: Sparkles },
  { id: "graph", label: "Đồ thị kiến thức", icon: Network },
  { id: "exam", label: "Thi thử (Mock Exam)", icon: Timer },
  { id: "exercises", label: "Bài tập tương tác", icon: HelpCircle },
  { id: "planner", label: "Lập lịch AI", icon: CalendarClock },
  { id: "notes", label: "Ghi chú thông minh", icon: FilePenLine },
];

const inputStyle = {
  background: "var(--bg-elevated)",
  border: "1px solid var(--border-default)",
  color: "var(--text-primary)",
};

function formatClock(seconds: number): string {
  const m = Math.floor(seconds / 60);
  const s = seconds % 60;
  return `${String(m).padStart(2, "0")}:${String(s).padStart(2, "0")}`;
}

export default function AdaptiveStudioPage({ params }: { params: Promise<{ chatId: string }> }) {
  const { chatId } = use(params);
  const searchParams = useSearchParams();
  const qTab = (searchParams.get("tab") as TabId) || "adaptive";
  const [tab, setTab] = useState<TabId>(TABS.some((t) => t.id === qTab) ? qTab : "adaptive");

  // 1. Adaptive Recommendations & BKT Concept Mastery
  const rec = useAdaptiveRecommendations(chatId);
  const wsLookup = useWorkspaceByConversation(chatId);
  const conceptMastery = useConceptMastery(wsLookup.data?.id);

  // 2. Knowledge Graph
  const kg = useKnowledgeGraph(chatId);
  const genKg = useGenerateKnowledgeGraph(chatId);
  const [kgTopic, setKgTopic] = useState("");

  // 3. Mock Exam (Timed)
  const genExam = useGenerateMockExam(chatId);
  const submitAttempt = useSubmitQuizAttempt();
  const [examCount, setExamCount] = useState(10);
  const [examDiff, setExamDiff] = useState<"easy" | "medium" | "hard">("medium");
  const [examMinutes, setExamMinutes] = useState(15);
  const [exam, setExam] = useState<MockExamData | null>(null);
  const [examAnswers, setExamAnswers] = useState<Record<string, string>>({});
  const [secondsLeft, setSecondsLeft] = useState(0);
  const [examSubmitted, setExamSubmitted] = useState(false);

  useEffect(() => {
    if (!exam || examSubmitted) return;
    if (secondsLeft <= 0) {
      finishExam();
      return;
    }
    const id = setInterval(() => setSecondsLeft((s) => Math.max(0, s - 1)), 1000);
    return () => clearInterval(id);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [exam, examSubmitted, secondsLeft]);

  const startMockExam = () => {
    genExam.mutate(
      { num_questions: examCount, difficulty: examDiff, duration_minutes: examMinutes },
      {
        onSuccess: (created) => {
          setExam(created);
          setExamAnswers({});
          setExamSubmitted(false);
          setSecondsLeft(created.duration_minutes * 60);
        },
      }
    );
  };

  const finishExam = () => {
    if (!exam || examSubmitted) return;
    setExamSubmitted(true);
    const total = exam.questions.length;
    const score = exam.questions.filter((q) => examAnswers[q.id] === q.correct_answer).length;
    const elapsed = exam.duration_minutes * 60 - secondsLeft;
    submitAttempt.mutate({
      quiz_id: exam.quiz_id,
      score,
      total_questions: total,
      answers: examAnswers,
      duration_seconds: Math.max(1, elapsed),
    });
  };

  // 4. Interactive Exercises
  const genEx = useGenerateExercises(chatId);
  const gradeEx = useGradeExercise();
  const [exTopic, setExTopic] = useState("");
  const [exercises, setExercises] = useState<InteractiveExercise[]>([]);
  const [exAnswers, setExAnswers] = useState<Record<string, string>>({});
  const [hintLevel, setHintLevel] = useState<Record<string, number>>({});
  const [exGrades, setExGrades] = useState<Record<string, { score: number; is_correct: boolean; feedback: string }>>({});

  // 5. AI Study Planner
  const plan = useStudyPlanner(chatId);
  const genPlan = useGeneratePlan(chatId);
  const togglePlan = useTogglePlanItem(chatId);
  const delPlan = useDeletePlanItem(chatId);
  const [planGoal, setPlanGoal] = useState("");
  const [planDays, setPlanDays] = useState(7);
  const [planMins, setPlanMins] = useState(45);

  // 6. Smart Notes
  const notes = useSmartNotes(chatId);
  const createNote = useCreateNote(chatId);
  const updateNote = useUpdateNote(chatId);
  const deleteNote = useDeleteNote(chatId);
  const noteAI = useNoteAIAssist(chatId);
  const [activeNoteId, setActiveNoteId] = useState<string | null>(null);
  const [noteTitle, setNoteTitle] = useState("");
  const [noteContent, setNoteContent] = useState("");
  const [previewNote, setPreviewNote] = useState(false);

  const selectNote = (n: { id: string; title: string; content: string }) => {
    setActiveNoteId(n.id);
    setNoteTitle(n.title);
    setNoteContent(n.content);
  };

  return (
    <div className="flex h-full">
      <div className="flex-1 overflow-y-auto px-6 py-6 animate-fade-in">
        {/* Hero */}
        <div
          className="rounded-3xl px-6 py-5 mb-5 flex items-center gap-4"
          style={{
            background:
              "radial-gradient(360px 200px at 90% 30%, rgba(168,85,247,0.22), transparent 70%), linear-gradient(135deg, rgba(28,27,74,0.75), rgba(13,13,38,0.88))",
            border: "1px solid var(--border-default)",
          }}
        >
          <div
            className="w-12 h-12 rounded-2xl flex items-center justify-center flex-shrink-0"
            style={{ background: "rgba(168,85,247,0.18)", border: "1px solid rgba(192,132,252,0.4)" }}
          >
            <Sparkles size={22} color="#c084fc" />
          </div>
          <div>
            <h1 className="text-2xl font-bold" style={{ color: "var(--text-primary)" }}>
              Phòng học thích ứng (Adaptive Studio)
            </h1>
            <p className="text-sm mt-0.5" style={{ color: "var(--text-secondary)" }}>
              Đồ thị kiến thức · Học thích ứng · Thi thử bấm giờ · Bài tập tương tác · Lập lịch AI · Ghi chú thông minh
            </p>
          </div>
        </div>

        {/* Tabs */}
        <div className="flex flex-wrap gap-2 mb-6">
          {TABS.map((t) => {
            const Icon = t.icon;
            const active = tab === t.id;
            return (
              <button
                key={t.id}
                type="button"
                onClick={() => setTab(t.id)}
                className="inline-flex items-center gap-2 px-3.5 py-2 rounded-xl text-xs font-medium transition-all"
                style={
                  active
                    ? {
                        background: "linear-gradient(135deg, rgba(109,94,252,0.42), rgba(160,107,255,0.22))",
                        border: "1px solid rgba(160,140,255,0.45)",
                        color: "var(--text-primary)",
                      }
                    : {
                        background: "rgba(13,13,38,0.65)",
                        border: "1px solid var(--border-subtle)",
                        color: "var(--text-secondary)",
                      }
                }
              >
                <Icon size={14} style={{ color: active ? "#c4b5fd" : "#8f86e0" }} />
                {t.label}
              </button>
            );
          })}
        </div>

        {/* ═════════ 1. ADAPTIVE LEARNING ═════════ */}
        {tab === "adaptive" && (
          <div className="space-y-5">
            {!kg.isLoading && !kg.data && (
              <div
                className="flex flex-wrap items-center justify-between gap-3 px-4 py-3 rounded-xl text-xs"
                style={{
                  background: "rgba(139, 92, 246, 0.12)",
                  border: "1px solid rgba(139, 92, 246, 0.28)",
                  color: "var(--text-primary)",
                }}
              >
                <span className="flex items-center gap-2">
                  <Network size={14} style={{ color: "#c4b5fd" }} />
                  Tạo Knowledge Graph để theo dõi mức nắm vững theo khái niệm
                </span>
                <button
                  type="button"
                  onClick={() => setTab("graph")}
                  className="px-3 py-1 rounded-lg font-semibold cursor-pointer"
                  style={{ background: "rgba(139, 92, 246, 0.25)", color: "#e9d5ff" }}
                >
                  Tạo ngay →
                </button>
              </div>
            )}
            {rec.isLoading ? (
              <Loader2 size={20} className="animate-spin" style={{ color: "#c4b5fd" }} />
            ) : rec.data ? (
              <>
                <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
                  <div className="card-night p-5">
                    <p className="text-xs" style={{ color: "var(--text-secondary)" }}>
                      Đánh giá mức độ nắm vững
                    </p>
                    <p className="text-lg font-bold mt-1" style={{ color: "#c4b5fd" }}>
                      {rec.data.mastery_level}
                    </p>
                  </div>
                  <div className="card-night p-5">
                    <p className="text-xs" style={{ color: "var(--text-secondary)" }}>
                      Điểm Quiz trung bình
                    </p>
                    <p className="text-2xl font-bold mt-1" style={{ color: "#4ade80" }}>
                      {rec.data.avg_quiz_score !== null ? `${rec.data.avg_quiz_score}%` : "Chưa thi"}
                    </p>
                  </div>
                  <div className="card-night p-5">
                    <p className="text-xs" style={{ color: "var(--text-secondary)" }}>
                      Độ khó đề xuất tự động
                    </p>
                    <p className="text-xl font-bold mt-1 uppercase" style={{ color: "#fbbf24" }}>
                      {rec.data.recommended_difficulty === "easy"
                        ? "Dễ (Củng cố)"
                        : rec.data.recommended_difficulty === "hard"
                          ? "Khó (Nâng cao)"
                          : "Trung bình"}
                    </p>
                  </div>
                </div>

                <div className="card-night p-5 space-y-3">
                  <h2 className="text-sm font-bold" style={{ color: "var(--text-primary)" }}>
                    Hành động thích ứng AI đề xuất ngay bây giờ
                  </h2>
                  {rec.data.actions.map((a, idx) => (
                    <Link
                      key={idx}
                      href={a.url}
                      className="flex items-center justify-between gap-3 p-4 rounded-xl hover:brightness-115 transition"
                      style={{ background: "rgba(13,13,38,0.65)", border: "1px solid var(--border-default)" }}
                    >
                      <div>
                        <p className="text-sm font-semibold" style={{ color: "var(--text-primary)" }}>
                          {a.title}
                        </p>
                        <p className="text-xs mt-0.5" style={{ color: "var(--text-secondary)" }}>
                          {a.reason}
                        </p>
                      </div>
                      <ArrowRight size={16} color="#c4b5fd" />
                    </Link>
                  ))}
                </div>

                {rec.data.weak_concepts.length > 0 && (
                  <div className="card-night p-5 space-y-2.5">
                    <h2 className="text-sm font-bold" style={{ color: "#fbbf24" }}>
                      Khái niệm cần ưu tiên ôn lại (Hộp Leitner 1–2)
                    </h2>
                    <div className="flex flex-wrap gap-2">
                      {rec.data.weak_concepts.map((c) => (
                        <span
                          key={c.id}
                          className="px-3 py-1.5 rounded-full text-xs"
                          style={{
                            background: "rgba(245,158,11,0.14)",
                            border: "1px solid rgba(245,158,11,0.35)",
                            color: "var(--text-primary)",
                          }}
                        >
                          {c.front} (Hộp {c.box})
                        </span>
                      ))}
                    </div>
                  </div>
                )}
              </>
            ) : null}
          </div>
        )}

        {/* ═════════ 2. KNOWLEDGE GRAPH ═════════ */}
        {tab === "graph" && (
          <div className="space-y-5">
            <div className="card-night p-5 flex flex-wrap items-center gap-3">
              <input
                value={kgTopic}
                onChange={(e) => setKgTopic(e.target.value)}
                placeholder="Nhập chủ đề (hoặc để trống để trích xuất tự động từ tài liệu)..."
                className="flex-1 min-w-[220px] px-3.5 py-2.5 rounded-xl text-sm focus:outline-none"
                style={inputStyle}
              />
              <button
                type="button"
                disabled={genKg.isPending}
                onClick={() => genKg.mutate(kgTopic.trim() || undefined)}
                className="inline-flex items-center gap-2 px-5 py-2.5 rounded-xl text-sm font-semibold text-white disabled:opacity-50"
                style={{ background: "linear-gradient(135deg, var(--accent-from), var(--accent-to))" }}
              >
                {genKg.isPending ? <Loader2 size={15} className="animate-spin" /> : <Network size={15} />}
                {genKg.isPending ? "Đang dựng đồ thị..." : "Tạo Đồ thị Kiến thức"}
              </button>
            </div>

            {kg.data ? (
              <KnowledgeGraphViewer
                graph={kg.data}
                chatId={chatId}
                weakConcepts={rec.data?.weak_concepts ?? []}
                conceptMastery={conceptMastery.data?.items ?? []}
                bktDisclaimer={conceptMastery.data?.disclaimer}
              />
            ) : (
              <div className="card-night p-10 text-center">
                <Network size={30} className="mx-auto mb-2" color="#c4b5fd" />
                <p className="text-sm" style={{ color: "var(--text-secondary)" }}>
                  Chưa có đồ thị kiến thức. Bấm &quot;Tạo Đồ thị Kiến thức&quot; để AI vẽ bản đồ khái niệm từ tài liệu.
                </p>
              </div>
            )}
          </div>
        )}

        {/* ═════════ 3. MOCK EXAM (THI THỬ BẤM GIỜ) ═════════ */}
        {tab === "exam" && (
          <div className="space-y-5">
            {!exam ? (
              <div className="card-night p-6 space-y-4">
                <h2 className="text-base font-bold" style={{ color: "var(--text-primary)" }}>
                  Thiết lập phòng thi thử (Mock Exam)
                </h2>
                <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
                  <label className="text-xs" style={{ color: "var(--text-secondary)" }}>
                    Số câu hỏi (5–20)
                    <input
                      type="number"
                      min={5}
                      max={20}
                      value={examCount}
                      onChange={(e) => setExamCount(Math.min(20, Math.max(5, Number(e.target.value) || 10)))}
                      className="mt-1 w-full px-3 py-2.5 rounded-xl text-sm"
                      style={inputStyle}
                    />
                  </label>
                  <label className="text-xs" style={{ color: "var(--text-secondary)" }}>
                    Độ khó đề thi
                    <select
                      value={examDiff}
                      onChange={(e) => setExamDiff(e.target.value as any)}
                      className="mt-1 w-full px-3 py-2.5 rounded-xl text-sm"
                      style={inputStyle}
                    >
                      <option value="easy">Dễ</option>
                      <option value="medium">Trung bình</option>
                      <option value="hard">Khó</option>
                    </select>
                  </label>
                  <label className="text-xs" style={{ color: "var(--text-secondary)" }}>
                    Thời gian làm bài (phút)
                    <input
                      type="number"
                      min={3}
                      max={120}
                      value={examMinutes}
                      onChange={(e) => setExamMinutes(Math.min(120, Math.max(3, Number(e.target.value) || 15)))}
                      className="mt-1 w-full px-3 py-2.5 rounded-xl text-sm"
                      style={inputStyle}
                    />
                  </label>
                </div>
                <button
                  type="button"
                  disabled={genExam.isPending}
                  onClick={startMockExam}
                  className="inline-flex items-center gap-2 px-6 py-2.5 rounded-xl text-sm font-semibold text-white"
                  style={{ background: "linear-gradient(135deg, var(--accent-from), var(--accent-to))" }}
                >
                  {genExam.isPending ? <Loader2 size={15} className="animate-spin" /> : <Timer size={15} />}
                  {genExam.isPending ? "AI đang ra đề thi thử..." : "Bắt đầu phòng thi thử"}
                </button>
              </div>
            ) : (
              <div className="space-y-4">
                <div className="card-night p-4 flex items-center justify-between sticky top-0 z-10">
                  <div>
                    <p className="font-bold text-sm" style={{ color: "var(--text-primary)" }}>
                      {exam.title}
                    </p>
                    <p className="text-xs" style={{ color: "var(--text-secondary)" }}>
                      Đã trả lời {Object.keys(examAnswers).length}/{exam.questions.length} câu
                    </p>
                  </div>
                  <div className="flex items-center gap-3">
                    <span
                      className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-xl text-sm font-bold"
                      style={{
                        background: secondsLeft < 60 ? "rgba(239,68,68,0.2)" : "rgba(109,94,252,0.2)",
                        color: secondsLeft < 60 ? "#f87171" : "#c4b5fd",
                      }}
                    >
                      <Clock size={14} />
                      {formatClock(secondsLeft)}
                    </span>
                    {!examSubmitted ? (
                      <button
                        type="button"
                        onClick={finishExam}
                        className="px-4 py-1.5 rounded-xl text-xs font-semibold text-white"
                        style={{ background: "linear-gradient(135deg, #22c55e, #16a34a)" }}
                      >
                        Nộp bài thi
                      </button>
                    ) : (
                      <button
                        type="button"
                        onClick={() => setExam(null)}
                        className="px-4 py-1.5 rounded-xl text-xs font-semibold"
                        style={{ background: "var(--bg-elevated)", color: "var(--text-primary)" }}
                      >
                        Thi đề khác
                      </button>
                    )}
                  </div>
                </div>

                {examSubmitted && (
                  <div className="card-night p-5 text-center">
                    <p className="text-2xl font-bold" style={{ color: "#4ade80" }}>
                      Kết quả:{" "}
                      {exam.questions.filter((q) => examAnswers[q.id] === q.correct_answer).length}/
                      {exam.questions.length} câu đúng (
                      {Math.round(
                        (exam.questions.filter((q) => examAnswers[q.id] === q.correct_answer).length /
                          Math.max(1, exam.questions.length)) *
                          100
                      )}
                      %)
                    </p>
                  </div>
                )}

                {exam.questions.map((q, idx) => (
                  <div key={q.id} className="card-night p-5 space-y-3">
                    <p className="text-sm font-semibold" style={{ color: "var(--text-primary)" }}>
                      Câu {idx + 1}: {q.question_text}
                    </p>
                    <div className="space-y-2">
                      {q.options.map((opt) => {
                        const chosen = examAnswers[q.id] === opt;
                        const isCorrect = opt === q.correct_answer;
                        let bg = "rgba(13,13,38,0.6)";
                        let border = "var(--border-subtle)";
                        if (examSubmitted && isCorrect) {
                          bg = "rgba(34,197,94,0.18)";
                          border = "rgba(34,197,94,0.6)";
                        } else if (examSubmitted && chosen && !isCorrect) {
                          bg = "rgba(239,68,68,0.18)";
                          border = "rgba(239,68,68,0.6)";
                        } else if (chosen) {
                          bg = "rgba(109,94,252,0.24)";
                          border = "rgba(160,140,255,0.6)";
                        }
                        return (
                          <button
                            key={opt}
                            type="button"
                            disabled={examSubmitted}
                            onClick={() => setExamAnswers((a) => ({ ...a, [q.id]: opt }))}
                            className="w-full text-left px-3.5 py-2.5 rounded-xl text-sm transition"
                            style={{ background: bg, border: `1px solid ${border}`, color: "var(--text-primary)" }}
                          >
                            {opt}
                          </button>
                        );
                      })}
                    </div>
                    {examSubmitted && q.explanation && (
                      <p className="text-xs pt-1" style={{ color: "var(--text-secondary)" }}>
                        Giải thích: {q.explanation}
                      </p>
                    )}
                  </div>
                ))}
              </div>
            )}
          </div>
        )}

        {/* ═════════ 4. INTERACTIVE EXERCISES ═════════ */}
        {tab === "exercises" && (
          <div className="space-y-5">
            <div className="card-night p-5 flex flex-wrap items-center gap-3">
              <input
                value={exTopic}
                onChange={(e) => setExTopic(e.target.value)}
                placeholder="Nhập chủ đề bài tập (hoặc để trống để tạo từ tài liệu)..."
                className="flex-1 min-w-[220px] px-3.5 py-2.5 rounded-xl text-sm focus:outline-none"
                style={inputStyle}
              />
              <button
                type="button"
                disabled={genEx.isPending}
                onClick={() =>
                  genEx.mutate(
                    { topic: exTopic.trim() || undefined, count: 4 },
                    {
                      onSuccess: (res) => {
                        setExercises(res.exercises);
                        setExAnswers({});
                        setHintLevel({});
                        setExGrades({});
                      },
                    }
                  )
                }
                className="inline-flex items-center gap-2 px-5 py-2.5 rounded-xl text-sm font-semibold text-white"
                style={{ background: "linear-gradient(135deg, var(--accent-from), var(--accent-to))" }}
              >
                {genEx.isPending ? <Loader2 size={15} className="animate-spin" /> : <Sparkles size={15} />}
                {genEx.isPending ? "Đang tạo bài tập..." : "Tạo bài tập tương tác"}
              </button>
            </div>

            {exercises.map((ex, idx) => {
              const shownHints = hintLevel[ex.id] || 0;
              const grade = exGrades[ex.id];
              return (
                <div key={ex.id} className="card-night p-5 space-y-3">
                  <div className="flex items-center justify-between gap-2">
                    <span className="text-xs font-semibold uppercase tracking-widest" style={{ color: "#c4b5fd" }}>
                      Bài {idx + 1} · {ex.type === "fill_blank" ? "Điền khuyết" : "Tự luận ngắn"}
                    </span>
                    {ex.hints.length > 0 && shownHints < ex.hints.length && (
                      <button
                        type="button"
                        onClick={() => setHintLevel((h) => ({ ...h, [ex.id]: (h[ex.id] || 0) + 1 }))}
                        className="inline-flex items-center gap-1 text-xs px-2.5 py-1 rounded-lg"
                        style={{ background: "rgba(251,191,36,0.14)", color: "#fbbf24" }}
                      >
                        <Lightbulb size={12} />
                        Xem gợi ý ({shownHints}/{ex.hints.length})
                      </button>
                    )}
                  </div>

                  <div className="text-sm">
                    <Markdown content={ex.prompt} />
                  </div>

                  {shownHints > 0 && (
                    <div
                      className="p-3 rounded-xl text-xs space-y-1"
                      style={{ background: "rgba(251,191,36,0.08)", border: "1px solid rgba(251,191,36,0.3)" }}
                    >
                      {ex.hints.slice(0, shownHints).map((h, i) => (
                        <p key={i} style={{ color: "#fde68a" }}>
                          Gợi ý {i + 1}: {h}
                        </p>
                      ))}
                    </div>
                  )}

                  <textarea
                    rows={3}
                    value={exAnswers[ex.id] || ""}
                    onChange={(e) => setExAnswers((a) => ({ ...a, [ex.id]: e.target.value }))}
                    placeholder="Nhập câu trả lời / lời giải của bạn..."
                    className="w-full px-3.5 py-2.5 rounded-xl text-sm focus:outline-none"
                    style={inputStyle}
                  />

                  <button
                    type="button"
                    disabled={!(exAnswers[ex.id] || "").trim() || gradeEx.isPending}
                    onClick={() =>
                      gradeEx.mutate(
                        { prompt: ex.prompt, model_answer: ex.model_answer, user_answer: exAnswers[ex.id] },
                        { onSuccess: (g) => setExGrades((prev) => ({ ...prev, [ex.id]: g })) }
                      )
                    }
                    className="inline-flex items-center gap-1.5 px-4 py-2 rounded-xl text-xs font-semibold text-white disabled:opacity-50"
                    style={{ background: "linear-gradient(135deg, var(--accent-from), var(--accent-to))" }}
                  >
                    <Send size={13} />
                    Chấm bài bằng AI
                  </button>

                  {grade && (
                    <div
                      className="p-4 rounded-xl space-y-2 text-sm"
                      style={{
                        background: grade.is_correct ? "rgba(34,197,94,0.10)" : "rgba(245,158,11,0.10)",
                        border: `1px solid ${grade.is_correct ? "rgba(34,197,94,0.35)" : "rgba(245,158,11,0.35)"}`,
                      }}
                    >
                      <p className="font-bold" style={{ color: grade.is_correct ? "#4ade80" : "#fbbf24" }}>
                        Điểm AI chấm: {grade.score}/10
                      </p>
                      <Markdown content={grade.feedback} />
                    </div>
                  )}
                </div>
              );
            })}
          </div>
        )}

        {/* ═════════ 5. AI STUDY PLANNER ═════════ */}
        {tab === "planner" && (
          <div className="space-y-5">
            <div className="card-night p-5 space-y-4">
              <h2 className="text-base font-bold" style={{ color: "var(--text-primary)" }}>
                AI Study Planner — Tự xếp lịch học từng ngày
              </h2>
              <div className="grid grid-cols-1 md:grid-cols-4 gap-3">
                <input
                  value={planGoal}
                  onChange={(e) => setPlanGoal(e.target.value)}
                  placeholder="VD: Ôn thi giữa kỳ Giải tích 1"
                  className="md:col-span-2 px-3.5 py-2.5 rounded-xl text-sm"
                  style={inputStyle}
                />
                <input
                  type="number"
                  min={1}
                  max={30}
                  value={planDays}
                  onChange={(e) => setPlanDays(Number(e.target.value) || 7)}
                  placeholder="Số ngày"
                  className="px-3.5 py-2.5 rounded-xl text-sm"
                  style={inputStyle}
                />
                <input
                  type="number"
                  min={15}
                  max={360}
                  value={planMins}
                  onChange={(e) => setPlanMins(Number(e.target.value) || 45)}
                  placeholder="Phút / ngày"
                  className="px-3.5 py-2.5 rounded-xl text-sm"
                  style={inputStyle}
                />
              </div>
              <button
                type="button"
                disabled={planGoal.trim().length < 3 || genPlan.isPending}
                onClick={() =>
                  genPlan.mutate(
                    { goal: planGoal.trim(), days: planDays, minutes_per_day: planMins },
                    { onSuccess: () => setPlanGoal("") }
                  )
                }
                className="inline-flex items-center gap-2 px-5 py-2.5 rounded-xl text-sm font-semibold text-white disabled:opacity-50"
                style={{ background: "linear-gradient(135deg, var(--accent-from), var(--accent-to))" }}
              >
                {genPlan.isPending ? <Loader2 size={15} className="animate-spin" /> : <CalendarClock size={15} />}
                {genPlan.isPending ? "AI đang xếp lịch..." : "Lập lịch học AI"}
              </button>
            </div>

            <div className="space-y-2.5">
              {(plan.data ?? []).map((item) => (
                <div
                  key={item.id}
                  className="card-night px-4 py-3.5 flex items-center justify-between gap-3"
                >
                  <button
                    type="button"
                    onClick={() => togglePlan.mutate(item.id)}
                    className="flex items-center gap-3 text-left flex-1 min-w-0"
                  >
                    {item.is_completed ? (
                      <CheckCircle2 size={18} color="#4ade80" className="flex-shrink-0" />
                    ) : (
                      <Circle size={18} color="#8f86e0" className="flex-shrink-0" />
                    )}
                    <div className="min-w-0">
                      <p
                        className={`text-sm font-semibold truncate ${item.is_completed ? "line-through opacity-60" : ""}`}
                        style={{ color: "var(--text-primary)" }}
                      >
                        {item.topic}
                      </p>
                      <p className="text-xs mt-0.5" style={{ color: "var(--text-secondary)" }}>
                        {item.scheduled_date} · {item.time_slot} · {item.duration_minutes} phút
                      </p>
                    </div>
                  </button>
                  <button
                    type="button"
                    onClick={() => delPlan.mutate(item.id)}
                    className="p-1.5 rounded-lg hover:bg-red-500/20"
                    style={{ color: "var(--error)" }}
                  >
                    <Trash2 size={14} />
                  </button>
                </div>
              ))}
            </div>
          </div>
        )}

        {/* ═════════ 6. SMART NOTES ═════════ */}
        {tab === "notes" && (
          <div className="grid grid-cols-1 lg:grid-cols-3 gap-5">
            <div className="card-night p-4 space-y-3">
              <div className="flex items-center justify-between">
                <p className="text-xs font-semibold uppercase tracking-widest" style={{ color: "#c4b5fd" }}>
                  Ghi chú ({notes.data?.length ?? 0})
                </p>
                <button
                  type="button"
                  onClick={() =>
                    createNote.mutate(
                      { title: "Ghi chú mới", content: "" },
                      { onSuccess: (n) => selectNote(n) }
                    )
                  }
                  className="inline-flex items-center gap-1 px-2.5 py-1 rounded-lg text-xs font-semibold text-white"
                  style={{ background: "linear-gradient(135deg, var(--accent-from), var(--accent-to))" }}
                >
                  <Plus size={13} />
                  Mới
                </button>
              </div>
              <div className="space-y-1.5 max-h-[420px] overflow-y-auto">
                {(notes.data ?? []).map((n) => (
                  <div
                    key={n.id}
                    onClick={() => selectNote(n)}
                    className="flex items-center justify-between gap-2 px-3 py-2.5 rounded-xl cursor-pointer hover:bg-white/5"
                    style={{
                      background: activeNoteId === n.id ? "rgba(109,94,252,0.22)" : "transparent",
                      border:
                        activeNoteId === n.id
                          ? "1px solid rgba(160,140,255,0.4)"
                          : "1px solid transparent",
                    }}
                  >
                    <span className="text-sm font-medium truncate" style={{ color: "var(--text-primary)" }}>
                      {n.title}
                    </span>
                    <button
                      type="button"
                      onClick={(e) => {
                        e.stopPropagation();
                        deleteNote.mutate(n.id);
                        if (activeNoteId === n.id) setActiveNoteId(null);
                      }}
                      className="p-1 rounded hover:bg-red-500/20"
                      style={{ color: "var(--error)" }}
                    >
                      <Trash2 size={13} />
                    </button>
                  </div>
                ))}
              </div>
            </div>

            <div className="lg:col-span-2 card-night p-5 space-y-3">
              {activeNoteId ? (
                <>
                  <div className="flex flex-wrap items-center gap-2">
                    <input
                      value={noteTitle}
                      onChange={(e) => setNoteTitle(e.target.value)}
                      className="flex-1 px-3 py-2 rounded-xl text-base font-bold focus:outline-none"
                      style={inputStyle}
                    />
                    <button
                      type="button"
                      onClick={() => setPreviewNote((v) => !v)}
                      className="inline-flex items-center gap-1 px-3 py-2 rounded-xl text-xs font-medium"
                      style={inputStyle}
                    >
                      <Eye size={13} />
                      {previewNote ? "Sửa" : "Xem LaTeX"}
                    </button>
                    <button
                      type="button"
                      onClick={() => updateNote.mutate({ id: activeNoteId, title: noteTitle, content: noteContent })}
                      className="inline-flex items-center gap-1 px-3.5 py-2 rounded-xl text-xs font-semibold text-white"
                      style={{ background: "linear-gradient(135deg, var(--accent-from), var(--accent-to))" }}
                    >
                      <Save size={13} />
                      Lưu
                    </button>
                  </div>

                  {/* Thanh công cụ AI cho Smart Notes */}
                  <div className="flex flex-wrap gap-2">
                    {(
                      [
                        { action: "expand", label: "AI Mở rộng ý", icon: Wand2 },
                        { action: "summarize", label: "AI Tóm gọn", icon: Sparkles },
                        { action: "polish", label: "AI Chuẩn hóa LaTeX", icon: Brain },
                        { action: "flashcards", label: "Tạo Flashcards từ ghi chú", icon: Layers },
                      ] as const
                    ).map((btn) => {
                      const Icon = btn.icon;
                      return (
                        <button
                          key={btn.action}
                          type="button"
                          disabled={noteAI.isPending}
                          onClick={() =>
                            noteAI.mutate(
                              { id: activeNoteId, action: btn.action },
                              {
                                onSuccess: (res: any) => {
                                  if (res.content) setNoteContent(res.content);
                                },
                              }
                            )
                          }
                          className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg text-xs font-medium hover:brightness-125 transition"
                          style={{
                            background: "rgba(109,94,252,0.16)",
                            border: "1px solid rgba(160,140,255,0.32)",
                            color: "#c4b5fd",
                          }}
                        >
                          {noteAI.isPending ? <Loader2 size={12} className="animate-spin" /> : <Icon size={12} />}
                          {btn.label}
                        </button>
                      );
                    })}
                  </div>

                  {previewNote ? (
                    <div
                      className="min-h-[300px] p-4 rounded-xl text-sm"
                      style={{ background: "rgba(13,13,38,0.6)", border: "1px solid var(--border-subtle)" }}
                    >
                      <Markdown content={noteContent || "_Ghi chú trống_"} />
                    </div>
                  ) : (
                    <textarea
                      rows={12}
                      value={noteContent}
                      onChange={(e) => setNoteContent(e.target.value)}
                      placeholder="Viết ghi chú bằng Markdown & LaTeX ($...$, $$...$$)..."
                      className="w-full px-4 py-3 rounded-xl text-sm leading-relaxed focus:outline-none"
                      style={inputStyle}
                    />
                  )}
                </>
              ) : (
                <div className="py-16 text-center">
                  <FilePenLine size={28} className="mx-auto mb-2" color="#c4b5fd" />
                  <p className="text-sm" style={{ color: "var(--text-secondary)" }}>
                    Chọn một ghi chú bên trái hoặc bấm &quot;Mới&quot; để bắt đầu viết Ghi chú thông minh.
                  </p>
                </div>
              )}
            </div>
          </div>
        )}
      </div>

      <RightPanel />
    </div>
  );
}
