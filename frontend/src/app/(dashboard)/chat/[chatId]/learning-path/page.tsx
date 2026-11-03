"use client";

import { use, useState } from "react";
import { Map, CheckCircle, Circle, Zap, Clock, Plus, X, Loader2, BookOpen } from "lucide-react";
import { RightPanel } from "@/components/layout/RightPanel";
import {
  useCompleteStep,
  useGenerateLearningPath,
  useLearningPaths,
  useReadyDocs,
} from "@/hooks/useStudy";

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

export default function LearningPathPage({ params }: { params: Promise<{ chatId: string }> }) {
  const { chatId } = use(params);
  const { data: paths = [], isLoading } = useLearningPaths(chatId);
  const readyDocs = useReadyDocs(chatId);
  const generate = useGenerateLearningPath(chatId);
  const completeStep = useCompleteStep(chatId);

  const [showForm, setShowForm] = useState(false);
  const [goal, setGoal] = useState("");
  const [deadline, setDeadline] = useState("");
  const [pathId, setPathId] = useState<string | null>(null);

  const path = paths.find((p) => p.id === pathId) ?? paths[0];
  const steps = path?.steps ?? [];
  const completed = steps.filter((s) => s.is_completed).length;
  const progress = steps.length ? Math.round((completed / steps.length) * 100) : 0;
  const activeStepId = steps.find((s) => !s.is_completed)?.id;
  const remainingMinutes = steps.filter((s) => !s.is_completed).reduce((sum, s) => sum + s.estimated_duration_minutes, 0);

  const handleGenerate = () => {
    if (goal.trim().length < 3) return;
    generate.mutate(
      { goal: goal.trim(), deadline: deadline ? new Date(deadline).toISOString() : null },
      {
        onSuccess: (created) => {
          setShowForm(false);
          setGoal("");
          setDeadline("");
          setPathId(created.id);
        },
      }
    );
  };

  return (
    <div className="flex h-full">
      <div className="flex-1 overflow-y-auto px-8 py-8 animate-fade-in">
        {/* Header */}
        <div className="flex items-center justify-between mb-8">
          <div className="flex items-center gap-3">
            <div
              className="flex items-center justify-center w-10 h-10 rounded-xl"
              style={{ background: "rgba(59,130,246,0.15)", border: "1px solid rgba(59,130,246,0.3)" }}
            >
              <Map size={20} color="#3b82f6" />
            </div>
            <div>
              <h1 className="text-2xl font-bold" style={{ color: "var(--text-primary)" }}>
                Roadmap học tập
              </h1>
              <p className="text-sm" style={{ color: "var(--text-secondary)" }}>
                Lộ trình AI lập từ tài liệu của đoạn chat này
              </p>
            </div>
          </div>
          <button
            onClick={() => setShowForm((v) => !v)}
            className="flex items-center gap-2 px-5 py-2.5 rounded-xl text-sm font-semibold text-white"
            style={{
              background: "linear-gradient(135deg, var(--accent-from), var(--accent-to))",
              boxShadow: "0 4px 16px rgba(99,102,241,0.3)",
            }}
          >
            {showForm ? <X size={15} /> : <Plus size={15} />}
            {showForm ? "Đóng" : "Tạo lộ trình mới"}
          </button>
        </div>

        {showForm && (
          <div
            className="p-5 rounded-2xl mb-6 space-y-4"
            style={{ background: "var(--bg-secondary)", border: "1px solid var(--border-default)" }}
          >
            {readyDocs.length === 0 ? (
              <p className="text-sm" style={{ color: "var(--text-secondary)" }}>
                Đoạn chat này chưa có tài liệu sẵn sàng. Hãy upload PDF ở khung bên phải và chờ đến khi hiện
                &quot;Sẵn sàng&quot;.
              </p>
            ) : (
              <>
                <label className="block text-xs" style={{ color: "var(--text-muted)" }}>
                  Mục tiêu học tập
                  <textarea
                    value={goal}
                    onChange={(e) => setGoal(e.target.value)}
                    rows={3}
                    placeholder="Ví dụ: Nắm vững chương 1–3 để thi giữa kỳ"
                    className="mt-1 w-full px-3 py-2 rounded-xl text-sm resize-none"
                    style={inputStyle}
                  />
                </label>
                <label className="block text-xs" style={{ color: "var(--text-muted)" }}>
                  Hạn hoàn thành (không bắt buộc)
                  <input
                    type="date"
                    value={deadline}
                    onChange={(e) => setDeadline(e.target.value)}
                    className="mt-1 w-full px-3 py-2 rounded-xl text-sm"
                    style={inputStyle}
                  />
                </label>
                <p className="text-xs" style={{ color: "var(--text-muted)" }}>
                  Lộ trình dùng {readyDocs.length} tài liệu sẵn sàng của đoạn chat này.
                </p>
                <button
                  onClick={handleGenerate}
                  disabled={generate.isPending || goal.trim().length < 3}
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
          <Loader2 size={18} className="animate-spin" style={{ color: "var(--text-muted)" }} />
        ) : !path ? (
          <div
            className="p-6 rounded-2xl text-center"
            style={{ background: "var(--bg-secondary)", border: "1px dashed var(--border-default)" }}
          >
            <BookOpen size={24} className="mx-auto mb-2" style={{ color: "var(--text-muted)" }} />
            <p className="text-sm font-medium" style={{ color: "var(--text-secondary)" }}>
              Chưa có lộ trình nào trong đoạn chat này
            </p>
            <p className="text-xs mt-1" style={{ color: "var(--text-muted)" }}>
              Chọn &quot;Tạo lộ trình mới&quot; và nhập mục tiêu để AI lập các bước học
            </p>
          </div>
        ) : (
          <>
            {paths.length > 1 && (
              <select
                value={path.id}
                onChange={(e) => setPathId(e.target.value)}
                className="mb-4 w-full px-3 py-2 rounded-xl text-sm"
                style={inputStyle}
              >
                {paths.map((p) => (
                  <option key={p.id} value={p.id}>
                    {p.title}
                  </option>
                ))}
              </select>
            )}

            {/* Overview card */}
            <div
              className="p-6 rounded-3xl mb-8"
              style={{
                background: "linear-gradient(135deg, rgba(99,102,241,0.12), rgba(139,92,246,0.08))",
                border: "1px solid rgba(99,102,241,0.25)",
              }}
            >
              <div className="flex items-center justify-between mb-4">
                <div className="min-w-0">
                  <h2 className="text-lg font-bold truncate" style={{ color: "var(--text-primary)" }}>
                    {path.title}
                  </h2>
                  <p className="text-sm" style={{ color: "var(--text-secondary)" }}>
                    {completed}/{steps.length} bước hoàn thành
                    {remainingMinutes > 0 ? ` · Còn khoảng ${formatDuration(remainingMinutes)}` : ""}
                  </p>
                  <p className="text-xs mt-1" style={{ color: "var(--text-muted)" }}>
                    Mục tiêu: {path.goal}
                  </p>
                </div>
                <div className="text-right flex-shrink-0 ml-4">
                  <p className="text-3xl font-black gradient-text">{progress}%</p>
                  <p className="text-xs" style={{ color: "var(--text-muted)" }}>
                    hoàn thành
                  </p>
                </div>
              </div>
              <div className="h-3 rounded-full overflow-hidden" style={{ background: "rgba(0,0,0,0.3)" }}>
                <div
                  className="h-full rounded-full transition-all duration-700"
                  style={{
                    width: `${progress}%`,
                    background: "linear-gradient(90deg, var(--accent-from), var(--accent-to))",
                  }}
                />
              </div>
            </div>

            <h2 className="text-base font-semibold mb-5" style={{ color: "var(--text-primary)" }}>
              Các bước học
            </h2>

            <div className="relative">
              <div className="absolute left-[19px] top-0 bottom-0 w-0.5" style={{ background: "var(--border-subtle)" }} />

              <div className="space-y-4">
                {steps.map((step) => {
                  const done = step.is_completed;
                  const isActive = step.id === activeStepId;
                  return (
                    <div key={step.id} className="relative flex gap-4 pl-12">
                      <div
                        className="absolute left-0 flex items-center justify-center w-10 h-10 rounded-full flex-shrink-0 z-10 transition-all"
                        style={{
                          background: done
                            ? "linear-gradient(135deg, #22c55e, #16a34a)"
                            : isActive
                            ? "linear-gradient(135deg, var(--accent-from), var(--accent-to))"
                            : "var(--bg-elevated)",
                          border: `2px solid ${done ? "#22c55e" : isActive ? "var(--accent-from)" : "var(--border-default)"}`,
                          boxShadow: isActive ? "0 0 16px rgba(99,102,241,0.4)" : "none",
                        }}
                      >
                        {done ? (
                          <CheckCircle size={18} color="white" />
                        ) : isActive ? (
                          <Zap size={16} color="white" />
                        ) : (
                          <Circle size={16} style={{ color: "var(--text-muted)" }} />
                        )}
                      </div>

                      <div
                        className="flex-1 p-4 rounded-2xl"
                        style={{
                          background: isActive
                            ? "rgba(99,102,241,0.08)"
                            : done
                            ? "rgba(34,197,94,0.05)"
                            : "var(--bg-secondary)",
                          border: `1px solid ${
                            isActive ? "rgba(99,102,241,0.3)" : done ? "rgba(34,197,94,0.2)" : "var(--border-subtle)"
                          }`,
                        }}
                      >
                        <div className="flex items-center justify-between gap-3">
                          <h3 className="text-sm font-semibold" style={{ color: "var(--text-primary)" }}>
                            {step.topic}
                            {isActive && (
                              <span
                                className="ml-2 text-[10px] px-2 py-0.5 rounded-full font-medium"
                                style={{ background: "rgba(99,102,241,0.15)", color: "var(--accent-from)" }}
                              >
                                Đang học
                              </span>
                            )}
                          </h3>
                          <div
                            className="flex items-center gap-1 text-xs flex-shrink-0"
                            style={{ color: "var(--text-muted)" }}
                          >
                            <Clock size={11} />
                            {formatDuration(step.estimated_duration_minutes)}
                          </div>
                        </div>
                        {step.description && (
                          <p className="text-xs mt-1" style={{ color: "var(--text-muted)" }}>
                            {step.description}
                          </p>
                        )}
                        {!done && (
                          <button
                            onClick={() => completeStep.mutate(step.id)}
                            disabled={completeStep.isPending}
                            className="mt-3 px-3 py-1.5 rounded-lg text-xs font-semibold disabled:opacity-60"
                            style={{
                              background: "var(--bg-elevated)",
                              border: "1px solid var(--border-default)",
                              color: "var(--text-primary)",
                            }}
                          >
                            Đánh dấu hoàn thành
                          </button>
                        )}
                      </div>
                    </div>
                  );
                })}
              </div>
            </div>
          </>
        )}
      </div>

      <RightPanel />
    </div>
  );
}