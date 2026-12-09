"use client";

import { useState } from "react";
import { Award, CheckCircle2, Lightbulb, Loader2, Sparkles } from "lucide-react";
import { Markdown } from "@/components/study/Markdown";
import {
  useGenerateExercises,
  useGradeExercisesBatch,
  type ExerciseBatchGradeResponse,
  type InteractiveExercise,
} from "@/hooks/useAdaptive";

const inputStyle = {
  background: "var(--bg-elevated)",
  border: "1px solid var(--border-default)",
  color: "var(--text-primary)",
};

export function InteractiveExercisesSection({ chatId }: { chatId: string }) {
  const genEx = useGenerateExercises(chatId);
  const gradeBatch = useGradeExercisesBatch(chatId);
  const [exTopic, setExTopic] = useState("");
  const [exercises, setExercises] = useState<InteractiveExercise[]>([]);
  const [exAnswers, setExAnswers] = useState<Record<string, string>>({});
  const [hintLevel, setHintLevel] = useState<Record<string, number>>({});
  const [batchResult, setBatchResult] = useState<ExerciseBatchGradeResponse | null>(null);

  const answeredCount = exercises.filter((ex) => (exAnswers[ex.id] || "").trim().length > 0).length;
  const gradeById = new Map((batchResult?.results ?? []).map((r) => [r.exercise_id, r]));

  const handleGradeAll = () => {
    if (!exercises.length || gradeBatch.isPending) return;
    gradeBatch.mutate(
      exercises.map((ex) => ({
        exercise_id: ex.id,
        type: ex.type,
        prompt: ex.prompt,
        model_answer: ex.model_answer,
        user_answer: exAnswers[ex.id] || "",
        concept: ex.concept ?? null,
      })),
      {
        onSuccess: (res) => setBatchResult(res),
      }
    );
  };

  return (
    <div className="space-y-5">
      <div className="card-night p-5 space-y-3">
        <div>
          <h2 className="text-base font-bold" style={{ color: "var(--text-primary)" }}>
            Bài tập tương tác (Điền khuyết &amp; Tự luận có AI chấm)
          </h2>
          <p className="text-xs mt-1" style={{ color: "var(--text-secondary)" }}>
            Hoàn thành toàn bộ các bài tập bên dưới (có thể xem gợi ý từng bước) rồi bấm &quot;Hoàn thành &amp; Chấm bài&quot; để AI chấm điểm công bằng 0–10 cho cả bài.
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
                    setBatchResult(null);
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

      {batchResult && (
        <div
          className="card-night p-5 flex flex-wrap items-center justify-between gap-4"
          style={{ borderColor: "rgba(74,222,128,0.4)" }}
        >
          <div className="flex items-center gap-3">
            <div
              className="w-11 h-11 rounded-2xl flex items-center justify-center"
              style={{ background: "rgba(34,197,94,0.16)", border: "1px solid rgba(74,222,128,0.4)" }}
            >
              <Award size={20} color="#4ade80" />
            </div>
            <div>
              <p className="text-xs font-semibold uppercase tracking-wider" style={{ color: "var(--text-muted)" }}>
                Kết quả hoàn thành bài tập
              </p>
              <p className="text-xl font-bold" style={{ color: batchResult.percent >= 70 ? "#4ade80" : "#fbbf24" }}>
                Điểm trung bình: {batchResult.avg_score_10}/10 ({batchResult.percent}%) · {batchResult.correct_count}/{batchResult.total_exercises} bài đạt
              </p>
            </div>
          </div>
          <button
            type="button"
            onClick={() => setBatchResult(null)}
            className="px-3.5 py-1.5 rounded-xl text-xs font-semibold cursor-pointer"
            style={{ background: "var(--bg-elevated)", color: "var(--text-primary)", border: "1px solid var(--border-default)" }}
          >
            Làm lại / Sửa bài
          </button>
        </div>
      )}

      {exercises.map((ex, idx) => {
        const shownHints = hintLevel[ex.id] || 0;
        const grade = gradeById.get(ex.id);
        const locked = Boolean(batchResult);
        return (
          <div key={ex.id} className="card-night p-5 space-y-3">
            <div className="flex items-center justify-between gap-2">
              <span className="text-xs font-semibold uppercase tracking-widest" style={{ color: "#c4b5fd" }}>
                Bài {idx + 1} · {ex.type === "fill_blank" ? "Điền khuyết" : "Tự luận ngắn"}
              </span>
              <div className="flex items-center gap-2">
                {grade && (
                  <span
                    className="text-xs font-bold px-2.5 py-0.5 rounded-lg"
                    style={{
                      background: grade.is_correct ? "rgba(34,197,94,0.16)" : "rgba(245,158,11,0.16)",
                      color: grade.is_correct ? "#4ade80" : "#fbbf24",
                    }}
                  >
                    {grade.score}/10 điểm
                  </span>
                )}
                {!locked && ex.hints.length > 0 && shownHints < ex.hints.length && (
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

            {ex.type === "fill_blank" ? (
              <input
                type="text"
                disabled={locked}
                value={exAnswers[ex.id] || ""}
                onChange={(e) => setExAnswers((a) => ({ ...a, [ex.id]: e.target.value }))}
                placeholder="Điền từ / cụm từ / công thức cần điền vào chỗ trống..."
                className="w-full px-3.5 py-2.5 rounded-xl text-sm focus:outline-none disabled:opacity-75"
                style={inputStyle}
              />
            ) : (
              <textarea
                rows={3}
                disabled={locked}
                value={exAnswers[ex.id] || ""}
                onChange={(e) => setExAnswers((a) => ({ ...a, [ex.id]: e.target.value }))}
                placeholder="Nhập câu trả lời / lời giải của bạn..."
                className="w-full px-3.5 py-2.5 rounded-xl text-sm focus:outline-none disabled:opacity-75"
                style={inputStyle}
              />
            )}

            {grade && (
              <div
                className="p-4 rounded-xl space-y-2 text-sm"
                style={{
                  background: grade.is_correct ? "rgba(34,197,94,0.10)" : "rgba(245,158,11,0.10)",
                  border: `1px solid ${grade.is_correct ? "rgba(34,197,94,0.35)" : "rgba(245,158,11,0.35)"}`,
                }}
              >
                <p className="font-bold" style={{ color: grade.is_correct ? "#4ade80" : "#fbbf24" }}>
                  Điểm chấm: {grade.score}/10
                </p>
                <Markdown content={grade.feedback} />
                {grade.model_answer && (
                  <div className="pt-1.5 border-t border-white/10 text-xs" style={{ color: "var(--text-secondary)" }}>
                    <strong style={{ color: "#c4b5fd" }}>Đáp án chuẩn: </strong>
                    <Markdown inline content={grade.model_answer} />
                  </div>
                )}
              </div>
            )}
          </div>
        );
      })}

      {exercises.length > 0 && !batchResult && (
        <div className="card-night p-4 flex flex-wrap items-center justify-between gap-3">
          <span className="text-xs" style={{ color: "var(--text-secondary)" }}>
            Đã hoàn thành <strong>{answeredCount}/{exercises.length}</strong> bài tập
          </span>
          <button
            type="button"
            disabled={answeredCount === 0 || gradeBatch.isPending}
            onClick={handleGradeAll}
            className="inline-flex items-center gap-2 px-5 py-2.5 rounded-xl text-sm font-semibold text-white cursor-pointer disabled:opacity-50"
            style={{ background: "linear-gradient(135deg, #22c55e, #16a34a)" }}
          >
            {gradeBatch.isPending ? <Loader2 size={15} className="animate-spin" /> : <CheckCircle2 size={15} />}
            {gradeBatch.isPending ? "AI đang chấm toàn bộ bài..." : "Hoàn thành & Chấm toàn bộ bài"}
          </button>
        </div>
      )}
    </div>
  );
}
