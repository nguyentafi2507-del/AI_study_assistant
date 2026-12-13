"use client";

import { useEffect, useState } from "react";
import { useQueryClient } from "@tanstack/react-query";
import { Award, CheckSquare, Clock, FileText, History, Loader2, Sparkles, Square, Timer, Trash2 } from "lucide-react";
import {
  useGenerateMockExam,
  useGradeMockExam,
  type MockExamData,
  type MockExamGradeResponse,
} from "@/hooks/useAdaptive";
import { useReadyDocs } from "@/hooks/useStudy";
import { Markdown } from "@/components/study/Markdown";

interface SavedMockExam {
  id: string;
  createdAt: string;
  exam: MockExamData;
  answers: Record<string, string>;
  submitted: boolean;
  gradeResult: MockExamGradeResponse | null;
}

const mockStorageKey = (chatId: string) => `moon-mock-exams-${chatId}`;
const mockActiveKey = (chatId: string) => `moon-mock-exam-active-${chatId}`;

const inputStyle = {
  background: "var(--bg-elevated)",
  border: "1px solid var(--border-default)",
  color: "var(--text-primary)",
};

const EXAM_TYPES = [
  { id: "mcq", label: "Trắc nghiệm (4 chọn 1)" },
  { id: "fill_blank", label: "Điền khuyết" },
  { id: "essay", label: "Tự luận" },
  { id: "mixed", label: "Kết hợp tất cả (Trắc nghiệm + Điền khuyết + Tự luận)" },
] as const;

const QTYPE_BADGE: Record<string, { label: string; color: string; bg: string }> = {
  mcq: { label: "Trắc nghiệm", color: "#c4b5fd", bg: "rgba(139,92,246,0.18)" },
  fill_blank: { label: "Điền khuyết", color: "#38bdf8", bg: "rgba(56,189,248,0.18)" },
  essay: { label: "Tự luận", color: "#fbbf24", bg: "rgba(251,191,36,0.18)" },
};

function formatClock(seconds: number): string {
  const m = Math.floor(seconds / 60);
  const s = seconds % 60;
  return `${String(m).padStart(2, "0")}:${String(s).padStart(2, "0")}`;
}

export function MockExamSection({ chatId }: { chatId: string }) {
  const qc = useQueryClient();
  const readyDocs = useReadyDocs(chatId);
  const [selectedDocIds, setSelectedDocIds] = useState<string[]>([]);
  const genExam = useGenerateMockExam(chatId);
  const gradeExam = useGradeMockExam(chatId);
  const [savedExams, setSavedExams] = useState<SavedMockExam[]>(() => {
    if (typeof window === "undefined") return [];
    try {
      const raw = localStorage.getItem(mockStorageKey(chatId));
      return raw ? (JSON.parse(raw) as SavedMockExam[]) : [];
    } catch {
      return [];
    }
  });

  const initialActive = (() => {
    const cached = qc.getQueryData<MockExamData>(["adaptive", "mock-exam-draft", chatId]);
    if (cached) return { exam: cached, answers: {} as Record<string, string>, submitted: false, gradeResult: null as MockExamGradeResponse | null };
    if (typeof window !== "undefined") {
      try {
        const raw = localStorage.getItem(mockActiveKey(chatId));
        if (raw) return JSON.parse(raw) as { exam: MockExamData; answers: Record<string, string>; submitted: boolean; gradeResult: MockExamGradeResponse | null };
      } catch {}
    }
    return null;
  })();

  const [examCount, setExamCount] = useState(6);
  const [examDiff, setExamDiff] = useState<"easy" | "medium" | "hard">("medium");
  const [examType, setExamType] = useState<"mcq" | "fill_blank" | "essay" | "mixed">("mixed");
  const [examMinutes, setExamMinutes] = useState(15);
  const [exam, setExam] = useState<MockExamData | null>(initialActive?.exam ?? null);
  const [examAnswers, setExamAnswers] = useState<Record<string, string>>(initialActive?.answers ?? {});
  const [secondsLeft, setSecondsLeft] = useState(initialActive?.exam ? initialActive.exam.duration_minutes * 60 : 0);
  const [examSubmitted, setExamSubmitted] = useState(initialActive?.submitted ?? false);
  const [gradeResult, setGradeResult] = useState<MockExamGradeResponse | null>(initialActive?.gradeResult ?? null);

  // Tự chọn sẵn toàn bộ tài liệu đã duyệt khi tải danh sách
  useEffect(() => {
    if (readyDocs.length > 0 && selectedDocIds.length === 0) {
      setSelectedDocIds(readyDocs.map((d) => d.id));
    }
  }, [readyDocs, selectedDocIds.length]);

  // Lưu bền vững phiên thi đang mở vào localStorage để chuyển tab/F5 không bao giờ mất
  useEffect(() => {
    try {
      if (exam) {
        localStorage.setItem(
          mockActiveKey(chatId),
          JSON.stringify({ exam, answers: examAnswers, submitted: examSubmitted, gradeResult })
        );
      } else {
        localStorage.removeItem(mockActiveKey(chatId));
      }
    } catch {}
  }, [chatId, exam, examAnswers, examSubmitted, gradeResult]);

  const persistHistory = (next: SavedMockExam[]) => {
    setSavedExams(next);
    try {
      localStorage.setItem(mockStorageKey(chatId), JSON.stringify(next.slice(0, 15)));
    } catch {}
  };

  const upsertSavedExam = (
    targetExam: MockExamData,
    answers: Record<string, string>,
    submitted: boolean,
    result: MockExamGradeResponse | null
  ) => {
    const entry: SavedMockExam = {
      id: targetExam.quiz_id || `${Date.now()}`,
      createdAt: new Date().toISOString(),
      exam: targetExam,
      answers,
      submitted,
      gradeResult: result,
    };
    const next = [entry, ...savedExams.filter((x) => x.id !== entry.id)].slice(0, 15);
    persistHistory(next);
  };

  const toggleDoc = (id: string) =>
    setSelectedDocIds((prev) => (prev.includes(id) ? prev.filter((x) => x !== id) : [...prev, id]));

  const finishExam = () => {
    if (!exam || examSubmitted || gradeExam.isPending) return;
    setExamSubmitted(true);
    const elapsed = Math.max(1, exam.duration_minutes * 60 - secondsLeft);
    gradeExam.mutate(
      {
        quiz_id: exam.quiz_id,
        title: exam.title,
        duration_seconds: elapsed,
        items: exam.questions.map((q) => ({
          question_id: q.id,
          question_type: q.question_type || (q.options?.length ? "mcq" : "essay"),
          question_text: q.question_text,
          correct_answer: q.correct_answer,
          explanation: q.explanation,
          user_answer: examAnswers[q.id] || "",
        })),
      },
      {
        onSuccess: (res) => {
          setGradeResult(res);
          upsertSavedExam(exam, examAnswers, true, res);
        },
      }
    );
  };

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
    if (selectedDocIds.length === 0) return;
    genExam.mutate(
      {
        num_questions: examCount,
        difficulty: examDiff,
        duration_minutes: examMinutes,
        exam_type: examType,
        document_ids: selectedDocIds,
      },
      {
        onSuccess: (created) => {
          setExam(created);
          setExamAnswers({});
          setExamSubmitted(false);
          setGradeResult(null);
          setSecondsLeft(created.duration_minutes * 60);
          upsertSavedExam(created, {}, false, null);
        },
      }
    );
  };

  const answeredCount = exam
    ? exam.questions.filter((q) => (examAnswers[q.id] || "").trim().length > 0).length
    : 0;

  const resultById = new Map((gradeResult?.results ?? []).map((r) => [r.question_id, r]));

  return (
    <div className="space-y-5">
      {!exam ? (
        <div className="card-night p-6 space-y-4">
          <div>
            <h2 className="text-base font-bold" style={{ color: "var(--text-primary)" }}>
              Thiết lập phòng thi thử bấm giờ (Mock Exam)
            </h2>
            <p className="text-xs mt-1" style={{ color: "var(--text-secondary)" }}>
              Hỗ trợ đa dạng kiểu đề (Trắc nghiệm, Điền khuyết, Tự luận hoặc Kết hợp). Sau khi nộp bài, AI sẽ chấm điểm chi tiết từng câu và viết nhận xét tổng quan.
            </p>
          </div>
          <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-4 gap-4">
            <label className="text-xs lg:col-span-2" style={{ color: "var(--text-secondary)" }}>
              Kiểu đề thi
              <select
                value={examType}
                onChange={(e) => setExamType(e.target.value as "mcq" | "fill_blank" | "essay" | "mixed")}
                className="mt-1 w-full px-3 py-2.5 rounded-xl text-sm"
                style={inputStyle}
              >
                {EXAM_TYPES.map((t) => (
                  <option key={t.id} value={t.id}>
                    {t.label}
                  </option>
                ))}
              </select>
            </label>
            <label className="text-xs" style={{ color: "var(--text-secondary)" }}>
              Số câu hỏi (3–20)
              <input
                type="number"
                min={3}
                max={20}
                value={examCount}
                onChange={(e) => setExamCount(Math.min(20, Math.max(3, Number(e.target.value) || 6)))}
                className="mt-1 w-full px-3 py-2.5 rounded-xl text-sm"
                style={inputStyle}
              />
            </label>
            <label className="text-xs" style={{ color: "var(--text-secondary)" }}>
              Độ khó đề thi
              <select
                value={examDiff}
                onChange={(e) => setExamDiff(e.target.value as "easy" | "medium" | "hard")}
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
          <div className="space-y-2">
            <p className="text-xs font-semibold flex items-center gap-1.5" style={{ color: "var(--text-secondary)" }}>
              <FileText size={13} style={{ color: "#c4b5fd" }} />
              Chọn tài liệu nguồn để ra đề (bắt buộc ≥ 1 tài liệu đã duyệt):
            </p>
            {readyDocs.length === 0 ? (
              <p className="text-xs px-3 py-2 rounded-xl" style={{ background: "rgba(244,63,94,0.12)", color: "#fda4af" }}>
                Chưa có tài liệu nào đã duyệt trong không gian này. Hãy vào mục Quản lý tài liệu để tải lên &amp; duyệt trước.
              </p>
            ) : (
              <div className="flex flex-wrap gap-2">
                {readyDocs.map((d) => {
                  const checked = selectedDocIds.includes(d.id);
                  return (
                    <button
                      key={d.id}
                      type="button"
                      onClick={() => toggleDoc(d.id)}
                      className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-xl text-xs font-medium cursor-pointer transition"
                      style={
                        checked
                          ? { background: "rgba(109,94,252,0.24)", border: "1px solid rgba(167,139,250,0.55)", color: "#e9d5ff" }
                          : { background: "var(--bg-elevated)", border: "1px solid var(--border-subtle)", color: "var(--text-secondary)" }
                      }
                    >
                      {checked ? <CheckSquare size={13} /> : <Square size={13} />}
                      <span className="max-w-[220px] truncate">{d.title}</span>
                    </button>
                  );
                })}
              </div>
            )}
          </div>

          <button
            type="button"
            disabled={genExam.isPending || selectedDocIds.length === 0}
            onClick={startMockExam}
            className="inline-flex items-center gap-2 px-6 py-2.5 rounded-xl text-sm font-semibold text-white cursor-pointer disabled:opacity-60"
            style={{ background: "linear-gradient(135deg, var(--accent-from), var(--accent-to))" }}
          >
            {genExam.isPending ? <Loader2 size={15} className="animate-spin" /> : <Timer size={15} />}
            {genExam.isPending ? "AI đang ra đề thi thử..." : "Bắt đầu phòng thi thử"}
          </button>

          {savedExams.length > 0 && (
            <div className="pt-4 space-y-2.5" style={{ borderTop: "1px solid var(--border-subtle)" }}>
              <p className="text-xs font-semibold flex items-center gap-1.5" style={{ color: "#c4b5fd" }}>
                <History size={13} />
                Các đề thi thử đã lưu ({savedExams.length})
              </p>
              <div className="space-y-2">
                {savedExams.map((item) => (
                  <div
                    key={item.id}
                    className="flex flex-wrap items-center justify-between gap-2 px-3.5 py-2.5 rounded-xl"
                    style={{ background: "rgba(8,8,24,0.55)", border: "1px solid var(--border-subtle)" }}
                  >
                    <div className="min-w-0">
                      <p className="text-xs font-semibold truncate" style={{ color: "var(--text-primary)" }}>
                        {item.exam.title}
                      </p>
                      <p className="text-[11px]" style={{ color: "var(--text-muted)" }}>
                        {item.exam.questions.length} câu · {new Date(item.createdAt).toLocaleString("vi-VN")}
                        {item.gradeResult ? ` · Điểm: ${item.gradeResult.score_10}/10 (${item.gradeResult.percent}%)` : " · Chưa nộp"}
                      </p>
                    </div>
                    <div className="flex items-center gap-1.5">
                      <button
                        type="button"
                        onClick={() => {
                          setExam(item.exam);
                          setExamAnswers(item.answers);
                          setExamSubmitted(item.submitted);
                          setGradeResult(item.gradeResult);
                          setSecondsLeft(item.exam.duration_minutes * 60);
                        }}
                        className="px-2.5 py-1 rounded-lg text-[11px] font-semibold cursor-pointer"
                        style={{ background: "rgba(109,94,252,0.22)", color: "#e9d5ff" }}
                      >
                        {item.submitted ? "Xem lại" : "Làm tiếp"}
                      </button>
                      <button
                        type="button"
                        onClick={() => persistHistory(savedExams.filter((x) => x.id !== item.id))}
                        className="p-1.5 rounded-lg hover:bg-red-500/15 cursor-pointer"
                        style={{ color: "#fca5a5" }}
                        title="Xóa đề đã lưu"
                      >
                        <Trash2 size={12} />
                      </button>
                    </div>
                  </div>
                ))}
              </div>
            </div>
          )}
        </div>
      ) : (
        <div className="space-y-4">
          <div className="card-night p-4 flex flex-wrap items-center justify-between gap-3 sticky top-0 z-10">
            <div>
              <p className="font-bold text-sm" style={{ color: "var(--text-primary)" }}>
                {exam.title}
              </p>
              <p className="text-xs" style={{ color: "var(--text-secondary)" }}>
                Đã trả lời {answeredCount}/{exam.questions.length} câu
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
                  disabled={gradeExam.isPending}
                  onClick={finishExam}
                  className="inline-flex items-center gap-1.5 px-4 py-1.5 rounded-xl text-xs font-semibold text-white cursor-pointer disabled:opacity-60"
                  style={{ background: "linear-gradient(135deg, #22c55e, #16a34a)" }}
                >
                  <Sparkles size={13} />
                  Nộp bài &amp; Chấm điểm AI
                </button>
              ) : (
                <button
                  type="button"
                  onClick={() => {
                    setExam(null);
                    setGradeResult(null);
                    setExamSubmitted(false);
                  }}
                  className="px-4 py-1.5 rounded-xl text-xs font-semibold cursor-pointer"
                  style={{ background: "var(--bg-elevated)", color: "var(--text-primary)" }}
                >
                  Thi đề khác
                </button>
              )}
            </div>
          </div>

          {examSubmitted && gradeExam.isPending && (
            <div className="card-night p-6 flex items-center justify-center gap-3 text-sm" style={{ color: "#c4b5fd" }}>
              <Loader2 size={18} className="animate-spin" />
              <span>AI đang chấm điểm từng câu và tổng hợp nhận xét bài thi của bạn...</span>
            </div>
          )}

          {gradeResult && (
            <div className="card-night p-5 space-y-4">
              <div className="flex flex-wrap items-center justify-between gap-4">
                <div className="flex items-center gap-3">
                  <div
                    className="w-12 h-12 rounded-2xl flex items-center justify-center"
                    style={{ background: "rgba(34,197,94,0.16)", border: "1px solid rgba(74,222,128,0.4)" }}
                  >
                    <Award size={22} color="#4ade80" />
                  </div>
                  <div>
                    <p className="text-xs uppercase tracking-wider font-semibold" style={{ color: "var(--text-muted)" }}>
                      Kết quả bài thi thử
                    </p>
                    <p className="text-2xl font-bold" style={{ color: gradeResult.percent >= 70 ? "#4ade80" : "#fbbf24" }}>
                      {gradeResult.score_10}/10 ({gradeResult.percent}%) · {gradeResult.correct_count}/{gradeResult.total_questions} câu đạt
                    </p>
                  </div>
                </div>
              </div>

              {gradeResult.overall_review && (
                <div
                  className="p-4 rounded-xl text-sm space-y-1.5"
                  style={{
                    background: "rgba(109,94,252,0.10)",
                    border: "1px solid rgba(160,140,255,0.32)",
                  }}
                >
                  <p className="text-xs font-bold uppercase tracking-wider flex items-center gap-1.5" style={{ color: "#c4b5fd" }}>
                    <Sparkles size={13} />
                    Nhận xét tổng quan từ AI
                  </p>
                  <Markdown content={gradeResult.overall_review} />
                </div>
              )}
            </div>
          )}

          {exam.questions.map((q, idx) => {
            const qtype = q.question_type || (q.options?.length ? "mcq" : "essay");
            const badge = QTYPE_BADGE[qtype] || QTYPE_BADGE.mcq;
            const graded = resultById.get(q.id);
            return (
              <div key={q.id} className="card-night p-5 space-y-3">
                <div className="flex items-center justify-between gap-2">
                  <span
                    className="text-[11px] font-semibold px-2.5 py-0.5 rounded-full"
                    style={{ background: badge.bg, color: badge.color }}
                  >
                    Câu {idx + 1} · {badge.label}
                  </span>
                  {graded && (
                    <span
                      className="text-xs font-bold px-2.5 py-0.5 rounded-lg"
                      style={{
                        background: graded.is_correct ? "rgba(34,197,94,0.16)" : "rgba(245,158,11,0.16)",
                        color: graded.is_correct ? "#4ade80" : "#fbbf24",
                      }}
                    >
                      {graded.score}/10 điểm
                    </span>
                  )}
                </div>

                <div className="text-sm font-semibold" style={{ color: "var(--text-primary)" }}>
                  <Markdown content={q.question_text} />
                </div>

                {qtype === "mcq" && q.options.length > 0 ? (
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
                          className="w-full text-left px-3.5 py-2.5 rounded-xl text-sm transition cursor-pointer"
                          style={{ background: bg, border: `1px solid ${border}`, color: "var(--text-primary)" }}
                        >
                          <Markdown inline content={opt} />
                        </button>
                      );
                    })}
                  </div>
                ) : qtype === "fill_blank" ? (
                  <input
                    type="text"
                    disabled={examSubmitted}
                    value={examAnswers[q.id] || ""}
                    onChange={(e) => setExamAnswers((a) => ({ ...a, [q.id]: e.target.value }))}
                    placeholder="Điền từ / cụm từ / công thức vào chỗ trống..."
                    className="w-full px-3.5 py-2.5 rounded-xl text-sm focus:outline-none disabled:opacity-75"
                    style={inputStyle}
                  />
                ) : (
                  <textarea
                    rows={4}
                    disabled={examSubmitted}
                    value={examAnswers[q.id] || ""}
                    onChange={(e) => setExamAnswers((a) => ({ ...a, [q.id]: e.target.value }))}
                    placeholder="Trình bày câu trả lời tự luận của bạn..."
                    className="w-full px-3.5 py-2.5 rounded-xl text-sm focus:outline-none disabled:opacity-75"
                    style={inputStyle}
                  />
                )}

                {graded && (
                  <div
                    className="p-3.5 rounded-xl text-xs space-y-1.5"
                    style={{
                      background: graded.is_correct ? "rgba(34,197,94,0.08)" : "rgba(245,158,11,0.08)",
                      border: `1px solid ${graded.is_correct ? "rgba(34,197,94,0.32)" : "rgba(245,158,11,0.32)"}`,
                    }}
                  >
                    <Markdown content={graded.feedback} />
                    {qtype !== "mcq" && graded.correct_answer && (
                      <div className="pt-1 border-t border-white/10" style={{ color: "var(--text-secondary)" }}>
                        <strong style={{ color: "#c4b5fd" }}>Đáp án chuẩn: </strong>
                        <Markdown inline content={graded.correct_answer} />
                      </div>
                    )}
                  </div>
                )}
              </div>
            );
          })}
        </div>
      )}
    </div>
  );
}
