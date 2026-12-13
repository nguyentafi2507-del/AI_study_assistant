"use client";

import { useEffect, useState } from "react";
import { useQueryClient } from "@tanstack/react-query";
import { Award, CheckCircle2, CheckSquare, FileText, History, Lightbulb, Loader2, Sparkles, Square, Trash2 } from "lucide-react";
import { Markdown } from "@/components/study/Markdown";
import {
  useGenerateExercises,
  useGradeExercisesBatch,
  type ExerciseBatchGradeResponse,
  type InteractiveExercise,
} from "@/hooks/useAdaptive";
import { useReadyDocs } from "@/hooks/useStudy";

interface SavedExerciseSession {
  id: string;
  createdAt: string;
  topic: string;
  exercises: InteractiveExercise[];
  answers: Record<string, string>;
  batchResult: ExerciseBatchGradeResponse | null;
}

const exStorageKey = (chatId: string) => `moon-exercises-history-${chatId}`;
const exActiveKey = (chatId: string) => `moon-exercises-active-${chatId}`;

const inputStyle = {
  background: "var(--bg-elevated)",
  border: "1px solid var(--border-default)",
  color: "var(--text-primary)",
};

export function InteractiveExercisesSection({ chatId }: { chatId: string }) {
  const qc = useQueryClient();
  const readyDocs = useReadyDocs(chatId);
  const [selectedDocIds, setSelectedDocIds] = useState<string[]>([]);
  const genEx = useGenerateExercises(chatId);
  const gradeBatch = useGradeExercisesBatch(chatId);
  const [savedSessions, setSavedSessions] = useState<SavedExerciseSession[]>(() => {
    if (typeof window === "undefined") return [];
    try {
      const raw = localStorage.getItem(exStorageKey(chatId));
      return raw ? (JSON.parse(raw) as SavedExerciseSession[]) : [];
    } catch {
      return [];
    }
  });

  const initialActive = (() => {
    const cached = qc.getQueryData<InteractiveExercise[]>(["adaptive", "exercises-draft", chatId]);
    if (cached && cached.length > 0) return { id: `${Date.now()}`, topic: "", exercises: cached, answers: {} as Record<string, string>, batchResult: null as ExerciseBatchGradeResponse | null };
    if (typeof window !== "undefined") {
      try {
        const raw = localStorage.getItem(exActiveKey(chatId));
        if (raw) return JSON.parse(raw) as { id: string; topic: string; exercises: InteractiveExercise[]; answers: Record<string, string>; batchResult: ExerciseBatchGradeResponse | null };
      } catch {}
    }
    return null;
  })();

  const [sessionId, setSessionId] = useState<string>(initialActive?.id ?? "");
  const [exTopic, setExTopic] = useState(initialActive?.topic ?? "");
  const [exercises, setExercises] = useState<InteractiveExercise[]>(initialActive?.exercises ?? []);
  const [exAnswers, setExAnswers] = useState<Record<string, string>>(initialActive?.answers ?? {});
  const [hintLevel, setHintLevel] = useState<Record<string, number>>({});
  const [batchResult, setBatchResult] = useState<ExerciseBatchGradeResponse | null>(initialActive?.batchResult ?? null);

  useEffect(() => {
    if (readyDocs.length > 0 && selectedDocIds.length === 0) {
      setSelectedDocIds(readyDocs.map((d) => d.id));
    }
  }, [readyDocs, selectedDocIds.length]);

  useEffect(() => {
    try {
      if (exercises.length > 0) {
        localStorage.setItem(
          exActiveKey(chatId),
          JSON.stringify({ id: sessionId || `${Date.now()}`, topic: exTopic, exercises, answers: exAnswers, batchResult })
        );
      } else {
        localStorage.removeItem(exActiveKey(chatId));
      }
    } catch {}
  }, [chatId, sessionId, exTopic, exercises, exAnswers, batchResult]);

  const persistHistory = (next: SavedExerciseSession[]) => {
    setSavedSessions(next);
    try {
      localStorage.setItem(exStorageKey(chatId), JSON.stringify(next.slice(0, 15)));
    } catch {}
  };

  const upsertSavedSession = (
    id: string,
    topic: string,
    items: InteractiveExercise[],
    answers: Record<string, string>,
    result: ExerciseBatchGradeResponse | null
  ) => {
    const entry: SavedExerciseSession = {
      id,
      createdAt: new Date().toISOString(),
      topic: topic || "Bài tập từ tài liệu",
      exercises: items,
      answers,
      batchResult: result,
    };
    persistHistory([entry, ...savedSessions.filter((x) => x.id !== id)].slice(0, 15));
  };

  const toggleDoc = (id: string) =>
    setSelectedDocIds((prev) => (prev.includes(id) ? prev.filter((x) => x !== id) : [...prev, id]));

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
        onSuccess: (res) => {
          setBatchResult(res);
          const sid = sessionId || `${Date.now()}`;
          setSessionId(sid);
          upsertSavedSession(sid, exTopic, exercises, exAnswers, res);
        },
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
        <div className="space-y-2">
          <p className="text-xs font-semibold flex items-center gap-1.5" style={{ color: "var(--text-secondary)" }}>
            <FileText size={13} style={{ color: "#c4b5fd" }} />
            Chọn tài liệu nguồn (bắt buộc ≥ 1 tài liệu đã duyệt):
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
        <div className="flex flex-wrap items-center gap-3">
          <input
            value={exTopic}
            onChange={(e) => setExTopic(e.target.value)}
            placeholder="Nhập chủ đề tập trung trong tài liệu (tùy chọn)..."
            className="flex-1 min-w-[220px] px-3.5 py-2.5 rounded-xl text-sm focus:outline-none"
            style={inputStyle}
          />
          <button
            type="button"
            disabled={genEx.isPending || selectedDocIds.length === 0}
            onClick={() =>
              genEx.mutate(
                { topic: exTopic.trim() || undefined, count: 4, document_ids: selectedDocIds },
                {
                  onSuccess: (res) => {
                    const sid = `${Date.now()}`;
                    setSessionId(sid);
                    setExercises(res.exercises);
                    setExAnswers({});
                    setHintLevel({});
                    setBatchResult(null);
                    upsertSavedSession(sid, exTopic.trim(), res.exercises, {}, null);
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

        {savedSessions.length > 0 && (
          <div className="pt-3 space-y-2" style={{ borderTop: "1px solid var(--border-subtle)" }}>
            <p className="text-xs font-semibold flex items-center gap-1.5" style={{ color: "#c4b5fd" }}>
              <History size={13} />
              Các bộ bài tập đã lưu ({savedSessions.length})
            </p>
            <div className="space-y-1.5">
              {savedSessions.map((item) => (
                <div
                  key={item.id}
                  className="flex flex-wrap items-center justify-between gap-2 px-3 py-2 rounded-xl"
                  style={{ background: "rgba(8,8,24,0.55)", border: "1px solid var(--border-subtle)" }}
                >
                  <div className="min-w-0">
                    <p className="text-xs font-semibold truncate" style={{ color: "var(--text-primary)" }}>
                      {item.topic} ({item.exercises.length} bài)
                    </p>
                    <p className="text-[11px]" style={{ color: "var(--text-muted)" }}>
                      {new Date(item.createdAt).toLocaleString("vi-VN")}
                      {item.batchResult ? ` · Điểm TB: ${item.batchResult.avg_score_10}/10` : " · Chưa chấm"}
                    </p>
                  </div>
                  <div className="flex items-center gap-1.5">
                    <button
                      type="button"
                      onClick={() => {
                        setSessionId(item.id);
                        setExTopic(item.topic);
                        setExercises(item.exercises);
                        setExAnswers(item.answers);
                        setBatchResult(item.batchResult);
                        setHintLevel({});
                      }}
                      className="px-2.5 py-1 rounded-lg text-[11px] font-semibold cursor-pointer"
                      style={{ background: "rgba(109,94,252,0.22)", color: "#e9d5ff" }}
                    >
                      {item.batchResult ? "Xem lại" : "Làm tiếp"}
                    </button>
                    <button
                      type="button"
                      onClick={() => persistHistory(savedSessions.filter((x) => x.id !== item.id))}
                      className="p-1.5 rounded-lg hover:bg-red-500/15 cursor-pointer"
                      style={{ color: "#fca5a5" }}
                      title="Xóa bộ bài tập đã lưu"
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
