"use client";

import { useEffect, useState } from "react";
import { Clock, Loader2, Timer } from "lucide-react";
import { useGenerateMockExam, type MockExamData } from "@/hooks/useAdaptive";
import { useSubmitQuizAttempt } from "@/hooks/useProgress";
import { Markdown } from "@/components/study/Markdown";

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

export function MockExamSection({ chatId }: { chatId: string }) {
  const genExam = useGenerateMockExam(chatId);
  const submitAttempt = useSubmitQuizAttempt();
  const [examCount, setExamCount] = useState(10);
  const [examDiff, setExamDiff] = useState<"easy" | "medium" | "hard">("medium");
  const [examMinutes, setExamMinutes] = useState(15);
  const [exam, setExam] = useState<MockExamData | null>(null);
  const [examAnswers, setExamAnswers] = useState<Record<string, string>>({});
  const [secondsLeft, setSecondsLeft] = useState(0);
  const [examSubmitted, setExamSubmitted] = useState(false);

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

  return (
    <div className="space-y-5">
      {!exam ? (
        <div className="card-night p-6 space-y-4">
          <div>
            <h2 className="text-base font-bold" style={{ color: "var(--text-primary)" }}>
              Thiết lập phòng thi thử bấm giờ (Mock Exam)
            </h2>
            <p className="text-xs mt-1" style={{ color: "var(--text-secondary)" }}>
              Đề thi có đồng hồ đếm ngược, khóa đáp án trong lúc làm bài và tự động nộp khi hết giờ.
            </p>
          </div>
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
          <button
            type="button"
            disabled={genExam.isPending}
            onClick={startMockExam}
            className="inline-flex items-center gap-2 px-6 py-2.5 rounded-xl text-sm font-semibold text-white cursor-pointer disabled:opacity-60"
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
                  className="px-4 py-1.5 rounded-xl text-xs font-semibold text-white cursor-pointer"
                  style={{ background: "linear-gradient(135deg, #22c55e, #16a34a)" }}
                >
                  Nộp bài thi
                </button>
              ) : (
                <button
                  type="button"
                  onClick={() => setExam(null)}
                  className="px-4 py-1.5 rounded-xl text-xs font-semibold cursor-pointer"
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
              <div className="text-sm font-semibold" style={{ color: "var(--text-primary)" }}>
                <span>Câu {idx + 1}: </span>
                <Markdown inline content={q.question_text} />
              </div>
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
              {examSubmitted && q.explanation && (
                <div className="text-xs pt-1" style={{ color: "var(--text-secondary)" }}>
                  <span>Giải thích: </span>
                  <Markdown inline content={q.explanation} />
                </div>
              )}
            </div>
          ))}
        </div>
      )}
    </div>
  );
}
