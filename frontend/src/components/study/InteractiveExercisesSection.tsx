"use client";

import { useState } from "react";
import { Lightbulb, Loader2, Send, Sparkles } from "lucide-react";
import { Markdown } from "@/components/study/Markdown";
import {
  useGenerateExercises,
  useGradeExercise,
  type InteractiveExercise,
} from "@/hooks/useAdaptive";

const inputStyle = {
  background: "var(--bg-elevated)",
  border: "1px solid var(--border-default)",
  color: "var(--text-primary)",
};

export function InteractiveExercisesSection({ chatId }: { chatId: string }) {
  const genEx = useGenerateExercises(chatId);
  const gradeEx = useGradeExercise();
  const [exTopic, setExTopic] = useState("");
  const [exercises, setExercises] = useState<InteractiveExercise[]>([]);
  const [exAnswers, setExAnswers] = useState<Record<string, string>>({});
  const [hintLevel, setHintLevel] = useState<Record<string, number>>({});
  const [exGrades, setExGrades] = useState<
    Record<string, { score: number; is_correct: boolean; feedback: string }>
  >({});

  return (
    <div className="space-y-5">
      <div className="card-night p-5 space-y-3">
        <div>
          <h2 className="text-base font-bold" style={{ color: "var(--text-primary)" }}>
            Bài tập tương tác (Điền khuyết &amp; Tự luận có AI chấm)
          </h2>
          <p className="text-xs mt-1" style={{ color: "var(--text-secondary)" }}>
            Luyện tập tự luận hoặc điền khuyết từ tài liệu, có gợi ý từng bước và AI chấm điểm 0–10 chi tiết.
          </p>
        </div>
        <div className="flex flex-wrap items-center gap-3">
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
            className="inline-flex items-center gap-2 px-5 py-2.5 rounded-xl text-sm font-semibold text-white cursor-pointer disabled:opacity-60"
            style={{ background: "linear-gradient(135deg, var(--accent-from), var(--accent-to))" }}
          >
            {genEx.isPending ? <Loader2 size={15} className="animate-spin" /> : <Sparkles size={15} />}
            {genEx.isPending ? "Đang tạo bài tập..." : "Tạo bài tập tương tác"}
          </button>
        </div>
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
                  className="inline-flex items-center gap-1 text-xs px-2.5 py-1 rounded-lg cursor-pointer"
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
              className="inline-flex items-center gap-1.5 px-4 py-2 rounded-xl text-xs font-semibold text-white cursor-pointer disabled:opacity-50"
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
  );
}
