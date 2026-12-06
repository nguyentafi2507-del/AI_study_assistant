"use client";

import { use, useRef, useState } from "react";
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
  ListChecks,
} from "lucide-react";
import { RightPanel } from "@/components/layout/RightPanel";
import { CompletionCard, gradeFor, type Suggestion } from "@/components/study/CompletionCard";
import { CollapsibleCard } from "@/components/study/CollapsibleCard";
import { ExportMenu } from "@/components/study/ExportMenu";
import { useDeleteQuiz, useGenerateQuiz, useQuizzes, useReadyDocs } from "@/hooks/useStudy";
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
  const { data: quizzes = [], isLoading } = useQuizzes(chatId);
  const readyDocs = useReadyDocs(chatId);
  const generate = useGenerateQuiz(chatId);
  const del = useDeleteQuiz(chatId);
  const submitAttempt = useSubmitQuizAttempt();

  const handleDelete = (q: Quiz) => {
    if (window.confirm(`Xóa quiz "${q.title}" và toàn bộ câu hỏi của nó?`)) del.mutate(q.id);
  };

  const [showForm, setShowForm] = useState(false);
  const [documentId, setDocumentId] = useState("");
  const [numQuestions, setNumQuestions] = useState(5);
  const [difficulty, setDifficulty] = useState("medium");

  // Đang làm bài
  const [active, setActive] = useState<Quiz | null>(null);
  const [answers, setAnswers] = useState<Record<string, string>>({});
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
    setSubmitted(false);
    startedAt.current = Date.now();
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
      <div className="flex h-full">
        <div className="flex-1 overflow-y-auto px-8 py-8 animate-fade-in">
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
          )}

          <div className="space-y-5">
            {active.questions.map((q, i) => (
              <div
                key={q.id}
                className="p-4 rounded-2xl"
                style={{ background: "var(--bg-secondary)", border: "1px solid var(--border-default)" }}
              >
                <p className="text-[15px] font-medium mb-3" style={{ color: "var(--text-primary)" }}>
                  Câu {i + 1}. {q.question_text}
                </p>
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
                        {opt}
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
                    <span>{q.explanation ?? `Đáp án đúng: ${q.correct_answer}`}</span>
                  </div>
                )}
              </div>
            ))}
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
    <div className="flex h-full">
      <div className="flex-1 overflow-y-auto px-8 py-8 animate-fade-in">
        <div
          className="rounded-3xl px-6 py-5 mb-6 flex items-center justify-between gap-4 flex-wrap"
          style={{
            background:
              "radial-gradient(360px 200px at 90% 30%, rgba(251,191,36,0.18), transparent 70%), linear-gradient(135deg, rgba(28,27,74,0.75), rgba(13,13,38,0.88))",
            border: "1px solid var(--border-default)",
          }}
        >
          <div className="flex items-center gap-3.5">
            <div
              className="flex items-center justify-center w-12 h-12 rounded-2xl flex-shrink-0"
              style={{ background: "rgba(245,158,11,0.16)", border: "1px solid rgba(251,191,36,0.35)" }}
            >
              <FileQuestion size={22} color="#fbbf24" />
            </div>
            <div>
              <h1 className="text-2xl font-bold" style={{ color: "var(--text-primary)" }}>
                Quiz trắc nghiệm
              </h1>
              <p className="text-sm mt-0.5" style={{ color: "var(--text-secondary)" }}>
                Kiểm tra kiến thức, nhận phản hồi và lời giải chi tiết từ tài liệu của bạn
              </p>
            </div>
          </div>
          <button
            onClick={() => setShowForm((v) => !v)}
            className="flex items-center gap-2 px-5 py-2.5 rounded-xl text-sm font-semibold text-white hover:brightness-110 transition-all"
            style={{
              background: "linear-gradient(135deg, var(--accent-from), var(--accent-to))",
              boxShadow: "0 6px 20px rgba(109,94,252,0.35)",
            }}
          >
            <Plus size={15} />
            Tạo Quiz mới
          </button>
        </div>

        {showForm && (
          <div className="card-night p-5 mb-6 space-y-4">
            {readyDocs.length === 0 ? (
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
      </div>

      <RightPanel />
    </div>
  );
}