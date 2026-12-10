"use client";

import { use, useEffect, useRef, useState } from "react";
import { useSearchParams } from "next/navigation";
import {
  FileQuestion,
  CheckCircle,
  XCircle,
  Plus,
  BookOpen,
  Loader2,
  ArrowLeft,
  Brain,
  Map,
  MessageSquare,
  RotateCcw,
  Flame,
  Flag,
  HelpCircle,
  ListChecks,
  Timer,
  Trash2,
} from "lucide-react";
import dynamic from "next/dynamic";
import { RightPanel } from "@/components/layout/RightPanel";
import { CompletionCard, gradeFor, type Suggestion } from "@/components/study/CompletionCard";
import { CollapsibleCard } from "@/components/study/CollapsibleCard";
import { ExportMenu } from "@/components/study/ExportMenu";
import { Markdown } from "@/components/study/Markdown";

const MockExamSection = dynamic(
  () => import("@/components/study/MockExamSection").then((m) => m.MockExamSection),
  {
    ssr: false,
    loading: () => (
      <div className="h-64 rounded-2xl animate-pulse" style={{ background: "rgba(255,255,255,0.04)" }} />
    ),
  }
);
const InteractiveExercisesSection = dynamic(
  () => import("@/components/study/InteractiveExercisesSection").then((m) => m.InteractiveExercisesSection),
  {
    ssr: false,
    loading: () => (
      <div className="h-64 rounded-2xl animate-pulse" style={{ background: "rgba(255,255,255,0.04)" }} />
    ),
  }
);
import {
  useCreateFlashcardsFromMistakes,
  useCreateManualQuiz,
  useDeleteQuiz,
  useGenerateQuiz,
  useQuizzes,
  useReadyDocs,
} from "@/hooks/useStudy";
import { useStudyTimer, useSubmitQuizAttempt } from "@/hooks/useProgress";
import type { Quiz } from "@/types/study";

const DIFFICULTY_LABEL: Record<string, string> = { easy: "Dễ", medium: "Vừa", hard: "Khó" };
const HARDER: Record<string, string> = { easy: "medium", medium: "hard", hard: "hard" };

const selectStyle = {
  background: "var(--bg-elevated)",
  border: "1px solid var(--border-default)",
  color: "var(--text-primary)",
};

export default function QuizPage({ params }: { params: Promise<{ chatId: string }> }) {
  const { chatId } = use(params);
  const searchParams = useSearchParams();
  const qTab = searchParams.get("tab");
  const [quizTab, setQuizTab] = useState<"quiz" | "exam" | "exercises">(
    qTab === "exam" || qTab === "exercises" ? qTab : "quiz"
  );
  useEffect(() => {
    if (qTab === "exam" || qTab === "exercises" || qTab === "quiz") {
      setQuizTab(qTab);
    }
  }, [qTab]);
  const { data: quizzes = [], isLoading } = useQuizzes(chatId);
  const readyDocs = useReadyDocs(chatId);
  const generate = useGenerateQuiz(chatId);
  const createManual = useCreateManualQuiz(chatId);
  const createMistakeCards = useCreateFlashcardsFromMistakes(chatId);
  const del = useDeleteQuiz(chatId);
  const submitAttempt = useSubmitQuizAttempt();

  const handleDelete = (q: Quiz) => {
    del.mutate(q.id);
  };

  const [showForm, setShowForm] = useState(false);
  const [createMode, setCreateMode] = useState<"ai" | "manual">("ai");
  const [documentId, setDocumentId] = useState("");
  const [numQuestions, setNumQuestions] = useState(5);
  const [difficulty, setDifficulty] = useState("medium");

  // Tạo Quiz thủ công
  const [manualTitle, setManualTitle] = useState("");
  const [manualDiff, setManualDiff] = useState<"easy" | "medium" | "hard">("medium");
  const [manualQuestions, setManualQuestions] = useState<
    {
      question_text: string;
      question_type: "MCQ" | "TRUE_FALSE";
      options: string[];
      correct_answer: string;
      explanation: string;
    }[]
  >([
    {
      question_text: "",
      question_type: "MCQ",
      options: ["", "", "", ""],
      correct_answer: "",
      explanation: "",
    },
  ]);

  // Đang làm bài
  const [active, setActive] = useState<Quiz | null>(null);
  const [answers, setAnswers] = useState<Record<string, string>>({});
  const [flagged, setFlagged] = useState<Record<string, boolean>>({});
  const [submitted, setSubmitted] = useState(false);
  const resultRef = useRef<HTMLDivElement>(null);
  const startedAt = useRef<number>(Date.now());

  // Đo thời gian học: chỉ tính khi đang làm bài và chưa nộp
  useStudyTimer("quiz", chatId, !!active && !submitted);

  // "" = tất cả tài liệu của đoạn chat
  const selectedDoc = documentId;

  const handleGenerate = () => {
    if (readyDocs.length === 0) return;
    generate.mutate(
      { document_id: selectedDoc || undefined, num_questions: numQuestions, difficulty },
      { onSuccess: () => setShowForm(false) }
    );
  };

  const startQuiz = (quiz: Quiz) => {
    setActive(quiz);
    setAnswers({});
    setFlagged({});
    setSubmitted(false);
    startedAt.current = Date.now();
  };

  const handleCreateManual = () => {
    if (!manualTitle.trim()) return;
    const validQs = manualQuestions
      .map((q) => {
        const opts =
          q.question_type === "TRUE_FALSE"
            ? ["Đúng", "Sai"]
            : q.options.map((o) => o.trim()).filter(Boolean);
        return {
          question_text: q.question_text.trim(),
          question_type: q.question_type,
          options: opts,
          correct_answer: q.correct_answer.trim() || opts[0] || "",
          explanation: q.explanation.trim() || undefined,
        };
      })
      .filter((q) => q.question_text && q.options.length >= 2 && q.correct_answer);
    if (validQs.length === 0) return;
    createManual.mutate(
      { title: manualTitle.trim(), difficulty: manualDiff, questions: validQs },
      {
        onSuccess: (created) => {
          setManualTitle("");
          setManualQuestions([
            { question_text: "", question_type: "MCQ", options: ["", "", "", ""], correct_answer: "", explanation: "" },
          ]);
          setShowForm(false);
          startQuiz(created);
        },
      }
    );
  };

  const handleSubmit = () => {
    if (!active || submitted) return;

    const total = active.questions.length;
    const score = active.questions.filter((q) => answers[q.id] === q.correct_answer).length;
    const elapsed = Math.round((Date.now() - startedAt.current) / 1000);

    // Lưu lượt làm bài (lỗi chỉ log, không ảnh hưởng kết quả hiển thị)
    submitAttempt.mutate({
      quiz_id: active.id,
      score,
      total_questions: total,
      answers,
      duration_seconds: Math.min(Math.max(elapsed, 0), 86400),
    });

    setSubmitted(true);
    // Cuộn lên đầu để thấy kết quả
    setTimeout(() => resultRef.current?.scrollIntoView({ behavior: "smooth", block: "start" }), 60);
  };

  // ───────── Màn hình làm bài ─────────
  if (active) {
    const total = active.questions.length;
    const score = active.questions.filter((q) => answers[q.id] === q.correct_answer).length;
    const percent = Math.round((score / total) * 100);
    const allAnswered = active.questions.every((q) => answers[q.id]);

    const nextDifficulty = HARDER[active.difficulty] ?? "hard";

    const retry: Suggestion = {
      id: "retry",
      title: "Làm lại quiz này",
      desc: "Thử lại để cải thiện điểm",
      icon: RotateCcw,
      color: "#f59e0b",
      onClick: () => startQuiz(active),
    };
    const flashcards: Suggestion = {
      id: "flashcards",
      title: "Ôn bằng Flashcard",
      desc: "Ghi nhớ khái niệm trước khi thử lại",
      icon: Brain,
      color: "#4ade80",
      href: `/chat/${chatId}/flashcards`,
    };
    const roadmap: Suggestion = {
      id: "roadmap",
      title: "Xem Roadmap học tập",
      desc: "Lập hoặc tiếp tục lộ trình học",
      icon: Map,
      color: "#60a5fa",
      href: `/chat/${chatId}/learning-path`,
    };
    const askAI: Suggestion = {
      id: "chat",
      title: "Hỏi AI phần chưa hiểu",
      desc: "Quay lại chat để hỏi thêm về tài liệu",
      icon: MessageSquare,
      color: "#a78bfa",
      href: `/chat/${chatId}`,
    };
    const harder: Suggestion = {
      id: "harder",
      title: `Thử quiz độ khó ${DIFFICULTY_LABEL[nextDifficulty]}`,
      desc: `Tạo ${total} câu mới, khó hơn`,
      icon: Flame,
      color: "#f97316",
      loading: generate.isPending,
      onClick: () =>
        generate.mutate(
          {
            document_id: active.document_id ?? undefined,
            num_questions: total,
            difficulty: nextDifficulty,
          },
          { onSuccess: (q) => startQuiz(q) }
        ),
    };
    const other: Suggestion = {
      id: "other",
      title: "Chọn quiz khác",
      desc: "Quay lại danh sách quiz",
      icon: ListChecks,
      color: "#94a3b8",
      onClick: () => setActive(null),
    };

    let suggestions: Suggestion[];
    if (percent >= 90) {
      suggestions = [active.difficulty !== "hard" ? harder : roadmap, roadmap, flashcards, other];
    } else if (percent >= 60) {
      suggestions = [retry, flashcards, roadmap, other];
    } else {
      suggestions = [flashcards, retry, askAI, other];
    }
    // Bỏ trùng (khi đã là độ khó cao nhất thì harder được thay bằng roadmap)
    suggestions = suggestions.filter((s, i, arr) => arr.findIndex((x) => x.id === s.id) === i);
    suggestions[0] = { ...suggestions[0], primary: true };

    return (
      <div className="flex h-full min-h-0">
        <div className="flex-1 overflow-y-auto px-3 sm:px-6 lg:px-8 py-5 sm:py-8 min-w-0 animate-fade-in">
          <button
            onClick={() => setActive(null)}
            className="flex items-center gap-1.5 text-sm mb-4"
            style={{ color: "var(--text-secondary)" }}
          >
            <ArrowLeft size={14} /> Quay lại danh sách
          </button>
          <h1 className="text-xl font-bold mb-1" style={{ color: "var(--text-primary)" }}>
            {active.title}
          </h1>
          <p className="text-sm mb-6" style={{ color: "var(--text-secondary)" }}>
            {total} câu hỏi · Độ khó {DIFFICULTY_LABEL[active.difficulty]}
          </p>

          <div ref={resultRef} />
          {submitted && (
            <>
              <CompletionCard
                grade={gradeFor(percent)}
                celebrate={percent >= 75}
                stats={[
                  { label: "Điểm", value: `${percent}%` },
                  { label: "Câu đúng", value: `${score}/${total}` },
                  { label: "Câu sai", value: String(total - score) },
                ]}
                suggestions={suggestions}
              />
              {total - score > 0 && (
                <div
                  className="mb-6 p-4 rounded-2xl flex flex-wrap items-center justify-between gap-3"
                  style={{
                    background: "rgba(245, 158, 11, 0.12)",
                    border: "1px solid rgba(251, 191, 36, 0.4)",
                  }}
                >
                  <div className="text-sm" style={{ color: "var(--text-primary)" }}>
                    <strong>{total - score} câu trả lời sai</strong> — Chuyển ngay thành bộ Flashcards để ôn lặp lại ngắt quãng!
                  </div>
                  <button
                    type="button"
                    disabled={createMistakeCards.isPending}
                    onClick={() => {
                      const mistakes = active.questions
                        .filter((q) => answers[q.id] !== q.correct_answer)
                        .map((q) => ({
                          question_text: q.question_text,
                          correct_answer: q.correct_answer,
                          explanation: q.explanation ?? undefined,
                        }));
                      createMistakeCards.mutate({ quiz_title: active.title, mistakes });
                    }}
                    className="inline-flex items-center gap-1.5 px-4 py-2 rounded-xl text-xs font-semibold text-white cursor-pointer disabled:opacity-60"
                    style={{ background: "linear-gradient(135deg, #f59e0b, #ea580c)" }}
                  >
                    {createMistakeCards.isPending ? (
                      <Loader2 size={13} className="animate-spin" />
                    ) : (
                      <Brain size={13} />
                    )}
                    Tạo Flashcards từ {total - score} câu sai
                  </button>
                </div>
              )}
            </>
          )}

          <div className="space-y-5">
            {active.questions.map((q, i) => {
              const isFlagged = !!flagged[q.id];
              return (
              <div
                key={q.id}
                className="p-4 rounded-2xl"
                style={{
                  background: "var(--bg-secondary)",
                  border: `1px solid ${isFlagged ? "rgba(251, 191, 36, 0.65)" : "var(--border-default)"}`,
                }}
              >
                <div className="flex items-start justify-between gap-3 mb-3">
                  <div className="text-[15px] font-medium" style={{ color: "var(--text-primary)" }}>
                    <span>Câu {i + 1}. </span>
                    <Markdown inline content={q.question_text} />
                  </div>
                  {!submitted && (
                    <button
                      type="button"
                      onClick={() => setFlagged((f) => ({ ...f, [q.id]: !f[q.id] }))}
                      title="Đánh dấu câu hỏi để xem lại"
                      className="inline-flex items-center gap-1 px-2.5 py-1 rounded-lg text-xs font-medium flex-shrink-0 cursor-pointer"
                      style={
                        isFlagged
                          ? {
                              background: "rgba(245, 158, 11, 0.18)",
                              border: "1px solid rgba(251, 191, 36, 0.45)",
                              color: "#fde68a",
                            }
                          : {
                              background: "rgba(255,255,255,0.04)",
                              border: "1px solid var(--border-subtle)",
                              color: "var(--text-muted)",
                            }
                      }
                    >
                      <Flag size={11} />
                      {isFlagged ? "Đã gắn cờ" : "Xem lại"}
                    </button>
                  )}
                </div>
                <div className="space-y-2">
                  {(q.options ?? []).map((opt) => {
                    const chosen = answers[q.id] === opt;
                    const isCorrect = opt === q.correct_answer;
                    let border = "var(--border-default)";
                    let bg = "transparent";
                    if (submitted && isCorrect) {
                      border = "#22c55e";
                      bg = "rgba(34,197,94,0.12)";
                    } else if (submitted && chosen) {
                      border = "#ef4444";
                      bg = "rgba(239,68,68,0.12)";
                    } else if (chosen) {
                      border = "var(--accent-from)";
                      bg = "rgba(99,102,241,0.12)";
                    }
                    return (
                      <button
                        key={opt}
                        disabled={submitted}
                        onClick={() => setAnswers((a) => ({ ...a, [q.id]: opt }))}
                        className="w-full text-left px-4 py-2.5 rounded-xl text-sm transition-colors"
                        style={{ border: `1px solid ${border}`, background: bg, color: "var(--text-primary)" }}
                      >
                        <Markdown inline content={opt} />
                      </button>
                    );
                  })}
                </div>
                {submitted && (
                  <div className="mt-3 flex gap-2 text-sm" style={{ color: "var(--text-secondary)" }}>
                    {answers[q.id] === q.correct_answer ? (
                      <CheckCircle size={15} color="#22c55e" className="flex-shrink-0 mt-0.5" />
                    ) : (
                      <XCircle size={15} color="#ef4444" className="flex-shrink-0 mt-0.5" />
                    )}
                    <Markdown inline content={q.explanation ?? `Đáp án đúng: ${q.correct_answer}`} />
                  </div>
                )}
              </div>
              );
            })}
          </div>

          {!submitted && (
            <div className="mt-6 flex items-center gap-3">
              <button
                disabled={!allAnswered}
                onClick={handleSubmit}
                className="px-5 py-2.5 rounded-xl text-sm font-semibold text-white disabled:opacity-40"
                style={{ background: "linear-gradient(135deg, var(--accent-from), var(--accent-to))" }}
              >
                Nộp bài
              </button>
              <span className="text-sm" style={{ color: "var(--text-secondary)" }}>
                Đã trả lời {Object.keys(answers).length}/{total} câu
              </span>
            </div>
          )}
        </div>
        <RightPanel />
      </div>
    );
  }

  // ───────── Danh sách quiz của đoạn chat ─────────
  return (
    <div className="flex h-full min-h-0">
      <div className="flex-1 overflow-y-auto px-3 sm:px-6 lg:px-8 py-5 sm:py-8 min-w-0 animate-fade-in">
        <div
          className="rounded-3xl px-4 sm:px-6 py-4 sm:py-5 mb-6 flex items-center justify-between gap-4 flex-wrap"
          style={{
            background:
              "radial-gradient(360px 200px at 90% 30%, rgba(251,191,36,0.18), transparent 70%), linear-gradient(135deg, rgba(28,27,74,0.75), rgba(13,13,38,0.88))",
            border: "1px solid var(--border-default)",
          }}
        >
          <div className="flex items-center gap-3.5">
            <div
              className="flex items-center justify-center w-11 h-11 sm:w-12 sm:h-12 rounded-2xl flex-shrink-0"
              style={{ background: "rgba(245,158,11,0.16)", border: "1px solid rgba(251,191,36,0.35)" }}
            >
              <FileQuestion size={22} color="#fbbf24" />
            </div>
            <div>
              <h1 className="text-xl sm:text-2xl font-bold" style={{ color: "var(--text-primary)" }}>
                Quiz, Thi thử &amp; Bài tập tương tác
              </h1>
              <p className="text-sm mt-0.5" style={{ color: "var(--text-secondary)" }}>
                Làm trắc nghiệm, thi thử bấm giờ và luyện bài tập tương tác có gợi ý + AI chấm từ tài liệu của bạn
              </p>
            </div>
          </div>
          {quizTab === "quiz" && (
            <button
              onClick={() => setShowForm((v) => !v)}
              className="flex items-center gap-2 px-5 py-2.5 rounded-xl text-sm font-semibold text-white hover:brightness-110 transition-all cursor-pointer"
              style={{
                background: "linear-gradient(135deg, var(--accent-from), var(--accent-to))",
                boxShadow: "0 6px 20px rgba(109,94,252,0.35)",
              }}
            >
              <Plus size={15} />
              Tạo Quiz mới
            </button>
          )}
        </div>

        {/* Chuyển chế độ: Trắc nghiệm / Thi thử bấm giờ / Bài tập tương tác */}
        <div className="flex flex-wrap gap-2 mb-6">
          {(
            [
              { id: "quiz", label: "Trắc nghiệm (Quiz)", icon: FileQuestion },
              { id: "exam", label: "Thi thử bấm giờ", icon: Timer },
              { id: "exercises", label: "Bài tập tương tác", icon: HelpCircle },
            ] as const
          ).map((t) => {
            const Icon = t.icon;
            const activeTab = quizTab === t.id;
            return (
              <button
                key={t.id}
                type="button"
                onClick={() => setQuizTab(t.id)}
                className="inline-flex items-center gap-2 px-4 py-2 rounded-xl text-xs font-semibold transition-all cursor-pointer"
                style={
                  activeTab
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
                <Icon size={14} style={{ color: activeTab ? "#c4b5fd" : "#8f86e0" }} />
                {t.label}
              </button>
            );
          })}
        </div>

        {quizTab === "exam" ? (
          <MockExamSection chatId={chatId} />
        ) : quizTab === "exercises" ? (
          <InteractiveExercisesSection chatId={chatId} />
        ) : (
          <>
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
                AI tạo từ tài liệu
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
                Tự tạo Quiz thủ công
              </button>
            </div>

            {createMode === "manual" ? (
              <div className="space-y-4">
                <div className="grid grid-cols-1 md:grid-cols-3 gap-3">
                  <input
                    value={manualTitle}
                    onChange={(e) => setManualTitle(e.target.value)}
                    placeholder="Tiêu đề bài Quiz..."
                    className="md:col-span-2 px-3.5 py-2 rounded-xl text-sm focus:outline-none"
                    style={selectStyle}
                  />
                  <select
                    value={manualDiff}
                    onChange={(e) => setManualDiff(e.target.value as "easy" | "medium" | "hard")}
                    className="px-3 py-2 rounded-xl text-sm"
                    style={selectStyle}
                  >
                    <option value="easy">Độ khó: Dễ</option>
                    <option value="medium">Độ khó: Trung bình</option>
                    <option value="hard">Độ khó: Khó</option>
                  </select>
                </div>

                {manualQuestions.map((mq, idx) => (
                  <div
                    key={idx}
                    className="p-4 rounded-xl space-y-2.5"
                    style={{ background: "rgba(8,8,24,0.55)", border: "1px solid var(--border-subtle)" }}
                  >
                    <div className="flex items-center justify-between gap-2">
                      <span className="text-xs font-bold" style={{ color: "#c4b5fd" }}>
                        Câu hỏi {idx + 1}
                      </span>
                      <div className="flex items-center gap-2">
                        <select
                          value={mq.question_type}
                          onChange={(e) => {
                            const nextType = e.target.value as "MCQ" | "TRUE_FALSE";
                            setManualQuestions((prev) =>
                              prev.map((item, i) =>
                                i === idx
                                  ? {
                                      ...item,
                                      question_type: nextType,
                                      options: nextType === "TRUE_FALSE" ? ["Đúng", "Sai"] : ["", "", "", ""],
                                      correct_answer: nextType === "TRUE_FALSE" ? "Đúng" : "",
                                    }
                                  : item
                              )
                            );
                          }}
                          className="px-2 py-1 rounded-lg text-xs"
                          style={selectStyle}
                        >
                          <option value="MCQ">Trắc nghiệm (4 chọn 1)</option>
                          <option value="TRUE_FALSE">Đúng / Sai</option>
                        </select>
                        {manualQuestions.length > 1 && (
                          <button
                            type="button"
                            onClick={() => setManualQuestions((prev) => prev.filter((_, i) => i !== idx))}
                            className="p-1 rounded hover:bg-red-500/20 cursor-pointer"
                            style={{ color: "#fca5a5" }}
                          >
                            <Trash2 size={13} />
                          </button>
                        )}
                      </div>
                    </div>

                    <input
                      value={mq.question_text}
                      onChange={(e) =>
                        setManualQuestions((prev) =>
                          prev.map((item, i) => (i === idx ? { ...item, question_text: e.target.value } : item))
                        )
                      }
                      placeholder="Nhập nội dung câu hỏi..."
                      className="w-full px-3 py-2 rounded-lg text-sm focus:outline-none"
                      style={selectStyle}
                    />

                    {mq.question_type === "TRUE_FALSE" ? (
                      <div className="flex items-center gap-3 text-xs" style={{ color: "var(--text-secondary)" }}>
                        <span>Đáp án đúng:</span>
                        {["Đúng", "Sai"].map((v) => (
                          <button
                            key={v}
                            type="button"
                            onClick={() =>
                              setManualQuestions((prev) =>
                                prev.map((item, i) => (i === idx ? { ...item, correct_answer: v } : item))
                              )
                            }
                            className="px-3 py-1 rounded-lg font-semibold cursor-pointer"
                            style={
                              mq.correct_answer === v
                                ? { background: "rgba(34,197,94,0.2)", border: "1px solid #4ade80", color: "#86efac" }
                                : { background: "rgba(255,255,255,0.04)", border: "1px solid var(--border-subtle)" }
                            }
                          >
                            {v}
                          </button>
                        ))}
                      </div>
                    ) : (
                      <div className="grid grid-cols-1 sm:grid-cols-2 gap-2">
                        {mq.options.map((opt, oi) => (
                          <div key={oi} className="flex items-center gap-1.5">
                            <input
                              type="radio"
                              name={`correct-${idx}`}
                              checked={!!opt.trim() && mq.correct_answer === opt}
                              onChange={() =>
                                setManualQuestions((prev) =>
                                  prev.map((item, i) => (i === idx ? { ...item, correct_answer: opt } : item))
                                )
                              }
                              title="Chọn làm đáp án đúng"
                            />
                            <input
                              value={opt}
                              onChange={(e) => {
                                const val = e.target.value;
                                setManualQuestions((prev) =>
                                  prev.map((item, i) => {
                                    if (i !== idx) return item;
                                    const nextOpts = item.options.map((o, k) => (k === oi ? val : o));
                                    const nextCorrect = item.correct_answer === opt ? val : item.correct_answer;
                                    return { ...item, options: nextOpts, correct_answer: nextCorrect };
                                  })
                                );
                              }}
                              placeholder={`Lựa chọn ${oi + 1}`}
                              className="flex-1 px-2.5 py-1.5 rounded-lg text-xs focus:outline-none"
                              style={selectStyle}
                            />
                          </div>
                        ))}
                      </div>
                    )}

                    <input
                      value={mq.explanation}
                      onChange={(e) =>
                        setManualQuestions((prev) =>
                          prev.map((item, i) => (i === idx ? { ...item, explanation: e.target.value } : item))
                        )
                      }
                      placeholder="Giải thích đáp án (không bắt buộc)..."
                      className="w-full px-3 py-1.5 rounded-lg text-xs focus:outline-none"
                      style={selectStyle}
                    />
                  </div>
                ))}

                <div className="flex flex-wrap items-center justify-between gap-2">
                  <button
                    type="button"
                    onClick={() =>
                      setManualQuestions((prev) => [
                        ...prev,
                        { question_text: "", question_type: "MCQ", options: ["", "", "", ""], correct_answer: "", explanation: "" },
                      ])
                    }
                    className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg text-xs font-semibold hover:bg-white/10 cursor-pointer"
                    style={{ color: "#c4b5fd", border: "1px solid var(--border-default)" }}
                  >
                    <Plus size={13} /> Thêm câu hỏi
                  </button>
                  <button
                    type="button"
                    disabled={createManual.isPending || !manualTitle.trim()}
                    onClick={handleCreateManual}
                    className="inline-flex items-center gap-2 px-5 py-2 rounded-xl text-sm font-semibold text-white disabled:opacity-50 cursor-pointer"
                    style={{ background: "linear-gradient(135deg, var(--accent-from), var(--accent-to))" }}
                  >
                    {createManual.isPending && <Loader2 size={14} className="animate-spin" />}
                    Lưu & Bắt đầu làm Quiz
                  </button>
                </div>
              </div>
            ) : readyDocs.length === 0 ? (
              <p className="text-sm" style={{ color: "var(--text-secondary)" }}>
                Cuộc trò chuyện này chưa có tài liệu sẵn sàng. Hãy upload PDF ở khung bên phải và chờ đến khi
                hiện &quot;Sẵn sàng&quot;.
              </p>
            ) : (
              <>
                <label className="block text-sm" style={{ color: "var(--text-secondary)" }}>
                  Tài liệu nguồn
                  <select
                    value={selectedDoc}
                    onChange={(e) => setDocumentId(e.target.value)}
                    className="mt-1 w-full px-3 py-2 rounded-xl text-sm"
                    style={selectStyle}
                  >
                    <option value="">Tất cả tài liệu của cuộc trò chuyện ({readyDocs.length})</option>
                    {readyDocs.map((d) => (
                      <option key={d.id} value={d.id}>
                        {d.title}
                      </option>
                    ))}
                  </select>
                </label>
                <div className="grid grid-cols-2 gap-4">
                  <label className="block text-sm" style={{ color: "var(--text-secondary)" }}>
                    Số câu hỏi
                    <input
                      type="number"
                      min={1}
                      max={20}
                      value={numQuestions}
                      onChange={(e) => setNumQuestions(Math.min(20, Math.max(1, Number(e.target.value) || 1)))}
                      className="mt-1 w-full px-3 py-2 rounded-xl text-sm"
                      style={selectStyle}
                    />
                  </label>
                  <label className="block text-sm" style={{ color: "var(--text-secondary)" }}>
                    Độ khó
                    <select
                      value={difficulty}
                      onChange={(e) => setDifficulty(e.target.value)}
                      className="mt-1 w-full px-3 py-2 rounded-xl text-sm"
                      style={selectStyle}
                    >
                      <option value="easy">Dễ</option>
                      <option value="medium">Vừa</option>
                      <option value="hard">Khó</option>
                    </select>
                  </label>
                </div>
                <button
                  onClick={handleGenerate}
                  disabled={generate.isPending}
                  className="flex items-center gap-2 px-5 py-2.5 rounded-xl text-sm font-semibold text-white disabled:opacity-60"
                  style={{ background: "linear-gradient(135deg, var(--accent-from), var(--accent-to))" }}
                >
                  {generate.isPending && <Loader2 size={14} className="animate-spin" />}
                  {generate.isPending ? "AI đang tạo câu hỏi..." : "Tạo quiz"}
                </button>
              </>
            )}
          </div>
        )}

        <h2 className="text-base font-semibold mb-4" style={{ color: "var(--text-primary)" }}>
          Quiz của cuộc trò chuyện này
        </h2>

        {isLoading ? (
          <Loader2 size={18} className="animate-spin" style={{ color: "var(--text-secondary)" }} />
        ) : quizzes.length === 0 ? (
          <div
            className="card-night p-8 text-center"
            style={{ borderStyle: "dashed", borderColor: "var(--border-strong)" }}
          >
            <BookOpen size={24} className="mx-auto mb-2" style={{ color: "var(--text-secondary)" }} />
            <p className="text-sm font-medium" style={{ color: "var(--text-primary)" }}>
              Chưa có quiz nào
            </p>
            <p className="text-sm mt-1" style={{ color: "var(--text-secondary)" }}>
              Chọn &quot;Tạo Quiz mới&quot; để AI ra đề từ tài liệu chung
            </p>
          </div>
        ) : (
          <div className="space-y-3">
            {quizzes.map((quiz) => (
              <CollapsibleCard
                key={quiz.id}
                icon={FileQuestion}
                color="#fbbf24"
                title={quiz.title}
                subtitle={`${quiz.questions.length} câu hỏi · ${DIFFICULTY_LABEL[quiz.difficulty]} · ${new Date(
                  quiz.created_at
                ).toLocaleDateString("vi-VN")}`}
                onDelete={() => handleDelete(quiz)}
                deleting={del.isPending && del.variables === quiz.id}
              >
                <p
                  className="text-xs font-semibold uppercase tracking-widest mb-3"
                  style={{ color: "var(--text-secondary)" }}
                >
                  Các câu hỏi trong bài
                </p>
                <ol className="space-y-2 mb-4">
                  {quiz.questions.map((q, i) => (
                    <li key={q.id} className="flex gap-3 text-sm" style={{ color: "var(--text-primary)" }}>
                      <span
                        className="flex items-center justify-center w-6 h-6 rounded-full text-xs font-semibold flex-shrink-0"
                        style={{ background: "rgba(245,158,11,0.15)", color: "#fbbf24" }}
                      >
                        {i + 1}
                      </span>
                      <span className="leading-relaxed">{q.question_text}</span>
                    </li>
                  ))}
                </ol>
                <div className="flex flex-wrap items-center gap-2.5">
                  <button
                    onClick={() => startQuiz(quiz)}
                    className="px-5 py-2 rounded-xl text-sm font-semibold text-white"
                    style={{ background: "linear-gradient(135deg, var(--accent-from), var(--accent-to))" }}
                  >
                    Bắt đầu làm bài
                  </button>
                  <ExportMenu
                    endpointBase={`/export/quiz/${quiz.id}`}
                    conversationId={chatId}
                    title={quiz.title}
                    formats={["pdf", "docx", "xlsx", "csv"]}
                  />
                </div>
              </CollapsibleCard>
            ))}
          </div>
        )}
          </>
        )}
      </div>

      <RightPanel />
    </div>
  );
}