"use client";

import { useEffect, useRef, useState } from "react";
import {
  ArrowLeft,
  ArrowRight,
  Bot,
  Brain,
  CheckCircle,
  Clock,
  FileQuestion,
  FileText,
  Loader2,
  RefreshCw,
  Send,
  Sparkles,
  Target,
} from "lucide-react";
import { Markdown } from "@/components/study/Markdown";
import { useStepChatStore, type StepMessage } from "@/store/stepChatStore";
import {
  useAskStep,
  useCompleteStep,
  useCreateStepFlashcards,
  useCreateStepQuiz,
} from "@/hooks/useStudy";
import type { LearningStep } from "@/types/study";

const EMPTY: StepMessage[] = [];
const QUICK = ["Giải thích lại đơn giản hơn", "Cho mình một ví dụ thực tế", "Tóm tắt chặng này trong 3 ý"];

function formatDuration(minutes: number): string {
  if (minutes < 60) return `${minutes} phút`;
  const h = Math.floor(minutes / 60);
  const m = minutes % 60;
  return m ? `${h} giờ ${m} phút` : `${h} giờ`;
}

function AiAvatar() {
  return (
    <div
      className="flex items-center justify-center w-8 h-8 rounded-xl flex-shrink-0"
      style={{ background: "rgba(99,102,241,0.15)", border: "1px solid rgba(99,102,241,0.3)" }}
    >
      <Bot size={16} style={{ color: "var(--accent-from)" }} />
    </div>
  );
}

interface Props {
  chatId: string;
  step: LearningStep;
  pathTitle: string;
  stepNumber: number;
  stepTotal: number;
  fromDocs: boolean;
  sourceText: string;
  nextTopic?: string;
  loadingLesson: boolean;
  lessonFailed: boolean;
  onRetryLesson: () => void;
  onRewriteLesson: () => void;
  onBack: () => void;
  onContinue: () => void; // sang chặng sau (hoặc về lộ trình nếu là chặng cuối)
}

export function StepChatPanel({
  chatId,
  step,
  pathTitle,
  stepNumber,
  stepTotal,
  fromDocs,
  sourceText,
  nextTopic,
  loadingLesson,
  lessonFailed,
  onRetryLesson,
  onRewriteLesson,
  onBack,
  onContinue,
}: Props) {
  const messages = useStepChatStore((s) => s.messages[step.id]) ?? EMPTY;
  const add = useStepChatStore((s) => s.add);

  const ask = useAskStep(chatId);
  const complete = useCompleteStep(chatId);
  const makeQuiz = useCreateStepQuiz(chatId);
  const makeCards = useCreateStepFlashcards(chatId);

  const [input, setInput] = useState("");
  const [phase, setPhase] = useState<"chat" | "ask" | "done">("chat");
  const [wantQuiz, setWantQuiz] = useState(true);
  const [wantCards, setWantCards] = useState(true);
  const [creating, setCreating] = useState(false);
  const [result, setResult] = useState<{ quiz?: number; cards?: number }>({});
  const bottomRef = useRef<HTMLDivElement>(null);

  const lessonReady = !!step.lesson_content;
  const hasNext = !!nextTopic;

  // Cuộn xuống cuối khi có tin nhắn / khung mới (không cuộn khi mới mở bài giảng)
  useEffect(() => {
    if (messages.length === 0 && phase === "chat" && !ask.isPending) return;
    bottomRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [messages.length, ask.isPending, phase]);

  const send = (text: string) => {
    const msg = text.trim();
    if (!msg || ask.isPending || !lessonReady) return;
    const history = messages.slice(-8);
    add(step.id, { role: "user", content: msg });
    setInput("");
    ask.mutate(
      { stepId: step.id, message: msg, history },
      { onSuccess: (r) => add(step.id, { role: "assistant", content: r.response }) }
    );
  };

  const finish = () => {
    if (step.is_completed) {
      setPhase("ask");
      return;
    }
    complete.mutate(step.id, { onSuccess: () => setPhase("ask") });
  };

  const createReview = async () => {
    if (!wantQuiz && !wantCards) return;
    setCreating(true);
    const out: { quiz?: number; cards?: number } = {};
    try {
      if (wantQuiz) out.quiz = (await makeQuiz.mutateAsync({ stepId: step.id })).questions.length;
    } catch {}
    try {
      if (wantCards) out.cards = (await makeCards.mutateAsync({ stepId: step.id })).cards.length;
    } catch {}
    setResult(out);
    setCreating(false);
    setPhase("done");
  };

  return (
    <div className="flex flex-col h-full">
      {/* ─── Header: tên chặng + nút hoàn thành ─── */}
      <div
        className="flex items-center gap-4 px-6 py-3 flex-shrink-0"
        style={{ background: "var(--bg-secondary)", borderBottom: "1px solid var(--border-default)" }}
      >
        <button
          onClick={onBack}
          className="flex items-center gap-1.5 text-sm px-3 py-1.5 rounded-lg hover:brightness-125 transition flex-shrink-0"
          style={{
            background: "var(--bg-tertiary)",
            border: "1px solid var(--border-default)",
            color: "var(--text-primary)",
          }}
        >
          <ArrowLeft size={14} /> Lộ trình
        </button>

        <div className="flex-1 min-w-0">
          <p className="text-xs font-semibold truncate" style={{ color: "var(--accent-from)" }}>
            Chặng {stepNumber}/{stepTotal} · {pathTitle}
          </p>
          <h1 className="text-base font-bold truncate" style={{ color: "var(--text-primary)" }}>
            {step.topic}
          </h1>
        </div>

        <button
          onClick={finish}
          disabled={!lessonReady || complete.isPending || phase !== "chat"}
          className="flex items-center gap-2 px-4 py-2 rounded-xl text-sm font-semibold text-white disabled:opacity-50 flex-shrink-0"
          style={{
            background: "linear-gradient(135deg, #22c55e, #16a34a)",
            boxShadow: "0 4px 14px rgba(34,197,94,0.3)",
          }}
        >
          {complete.isPending ? <Loader2 size={15} className="animate-spin" /> : <CheckCircle size={15} />}
          {step.is_completed ? "Đã hoàn thành · Tạo ôn tập" : "Hoàn thành chặng"}
        </button>
      </div>

      {/* ─── Cuộc trò chuyện ─── */}
      <div className="flex-1 overflow-y-auto px-6 py-6">
        <div className="max-w-3xl mx-auto space-y-5">
          {/* Thông tin chặng */}
          <div className="flex items-center gap-4 text-sm flex-wrap" style={{ color: "var(--text-secondary)" }}>
            <span className="flex items-center gap-1.5">
              <Clock size={13} /> {formatDuration(step.estimated_duration_minutes)}
            </span>
            <span className="flex items-center gap-1.5">
              {fromDocs ? <FileText size={13} /> : <Sparkles size={13} />}
              {sourceText}
            </span>
            {step.is_completed && (
              <span className="flex items-center gap-1" style={{ color: "#4ade80" }}>
                <CheckCircle size={13} /> Đã hoàn thành
              </span>
            )}
          </div>

          {step.objectives && step.objectives.length > 0 && (
            <div
              className="p-4 rounded-2xl"
              style={{ background: "rgba(99,102,241,0.1)", border: "1px solid rgba(99,102,241,0.3)" }}
            >
              <p className="flex items-center gap-2 text-sm font-semibold mb-2" style={{ color: "var(--text-primary)" }}>
                <Target size={15} color="var(--accent-from)" /> Sau chặng này bạn sẽ:
              </p>
              <ul className="space-y-1.5">
                {step.objectives.map((o, i) => (
                  <li key={i} className="flex gap-2 text-sm" style={{ color: "var(--text-secondary)" }}>
                    <CheckCircle size={14} className="flex-shrink-0 mt-0.5" color="#4ade80" />
                    {o}
                  </li>
                ))}
              </ul>
            </div>
          )}

          {/* Bài giảng = tin nhắn đầu tiên của AI */}
          <div className="flex gap-3">
            <AiAvatar />
            <div
              className="flex-1 min-w-0 px-5 py-4 rounded-2xl"
              style={{ background: "var(--bg-secondary)", border: "1px solid var(--border-default)" }}
            >
              {step.lesson_content ? (
                <>
                  <Markdown content={step.lesson_content} />
                  <div className="mt-4 pt-3 flex justify-end" style={{ borderTop: "1px solid var(--border-default)" }}>
                    <button
                      onClick={onRewriteLesson}
                      disabled={loadingLesson}
                      className="flex items-center gap-2 text-xs px-3 py-1.5 rounded-lg disabled:opacity-50"
                      style={{ color: "var(--text-secondary)", border: "1px solid var(--border-default)" }}
                    >
                      <RefreshCw size={12} className={loadingLesson ? "animate-spin" : ""} />
                      {loadingLesson ? "Đang viết lại..." : "Viết lại bài giảng"}
                    </button>
                  </div>
                </>
              ) : lessonFailed ? (
                <div className="text-center py-6">
                  <p className="text-sm mb-3" style={{ color: "var(--text-secondary)" }}>
                    Chưa tạo được bài giảng cho chặng này.
                  </p>
                  <button
                    onClick={onRetryLesson}
                    className="px-4 py-2 rounded-xl text-sm font-semibold text-white"
                    style={{ background: "linear-gradient(135deg, var(--accent-from), var(--accent-to))" }}
                  >
                    Thử lại
                  </button>
                </div>
              ) : (
                <div className="flex items-center gap-3 py-2">
                  <Loader2 size={18} className="animate-spin" style={{ color: "var(--accent-from)" }} />
                  <div>
                    <p className="text-sm font-medium" style={{ color: "var(--text-primary)" }}>
                      AI đang soạn bài giảng...
                    </p>
                    <p className="text-xs" style={{ color: "var(--text-secondary)" }}>
                      Có thể mất vài chục giây, bài giảng sẽ được lưu lại cho lần sau.
                    </p>
                  </div>
                </div>
              )}
            </div>
          </div>

          {/* Gợi ý câu hỏi nhanh (khi chưa hỏi gì) */}
          {lessonReady && messages.length === 0 && phase === "chat" && (
            <div className="pl-11">
              <p className="text-sm mb-2" style={{ color: "var(--text-secondary)" }}>
                Có chỗ nào chưa hiểu? Hỏi mình ngay bên dưới, hoặc chọn nhanh:
              </p>
              <div className="flex flex-wrap gap-2">
                {QUICK.map((q) => (
                  <button
                    key={q}
                    onClick={() => send(q)}
                    className="text-sm px-3 py-1.5 rounded-full hover:brightness-125 transition"
                    style={{
                      background: "var(--bg-tertiary)",
                      border: "1px solid var(--border-default)",
                      color: "var(--text-primary)",
                    }}
                  >
                    {q}
                  </button>
                ))}
              </div>
            </div>
          )}

          {/* Các lượt hỏi đáp */}
          {messages.map((m, i) =>
            m.role === "user" ? (
              <div key={i} className="flex justify-end">
                <div
                  className="max-w-[80%] px-4 py-2.5 rounded-2xl text-sm whitespace-pre-wrap"
                  style={{ background: "linear-gradient(135deg, var(--accent-from), var(--accent-to))", color: "white" }}
                >
                  {m.content}
                </div>
              </div>
            ) : (
              <div key={i} className="flex gap-3">
                <AiAvatar />
                <div
                  className="flex-1 min-w-0 px-5 py-3 rounded-2xl"
                  style={{ background: "var(--bg-secondary)", border: "1px solid var(--border-default)" }}
                >
                  <Markdown content={m.content} />
                </div>
              </div>
            )
          )}

          {ask.isPending && (
            <div className="flex gap-3 items-center">
              <AiAvatar />
              <div className="flex items-center gap-2 text-sm" style={{ color: "var(--text-secondary)" }}>
                <Loader2 size={14} className="animate-spin" /> AI đang trả lời...
              </div>
            </div>
          )}

          {/* Sau khi bấm Hoàn thành: hỏi có muốn tạo quiz / flashcard không */}
          {phase === "ask" && (
            <div className="flex gap-3">
              <AiAvatar />
              <div
                className="flex-1 p-4 rounded-2xl"
                style={{ background: "rgba(34,197,94,0.1)", border: "1px solid rgba(34,197,94,0.35)" }}
              >
                <p className="text-base font-bold mb-1" style={{ color: "var(--text-primary)" }}>
                  🎉 Bạn đã hoàn thành chặng này!
                </p>
                <p className="text-sm mb-4" style={{ color: "var(--text-secondary)" }}>
                  Bạn có muốn mình tạo câu hỏi hoặc flashcard để ôn lại chặng vừa rồi không?
                </p>

                <div className="grid grid-cols-1 sm:grid-cols-2 gap-2 mb-4">
                  {[
                    { on: wantQuiz, set: setWantQuiz, icon: FileQuestion, color: "#fbbf24", label: "Quiz 5 câu trắc nghiệm" },
                    { on: wantCards, set: setWantCards, icon: Brain, color: "#4ade80", label: "Bộ 10 flashcard" },
                  ].map((o) => {
                    const Icon = o.icon;
                    return (
                      <label
                        key={o.label}
                        className="flex items-center gap-3 px-3 py-2.5 rounded-xl cursor-pointer"
                        style={{
                          background: "var(--bg-tertiary)",
                          border: `1px solid ${o.on ? o.color : "var(--border-default)"}`,
                        }}
                      >
                        <input type="checkbox" checked={o.on} onChange={() => o.set(!o.on)} disabled={creating} />
                        <Icon size={16} color={o.color} />
                        <span className="text-sm" style={{ color: "var(--text-primary)" }}>
                          {o.label}
                        </span>
                      </label>
                    );
                  })}
                </div>

                <div className="flex gap-2 flex-wrap">
                  <button
                    onClick={createReview}
                    disabled={creating || (!wantQuiz && !wantCards)}
                    className="flex items-center justify-center gap-2 px-5 py-2.5 rounded-xl text-sm font-semibold text-white disabled:opacity-50"
                    style={{ background: "linear-gradient(135deg, var(--accent-from), var(--accent-to))" }}
                  >
                    {creating && <Loader2 size={14} className="animate-spin" />}
                    {creating ? "AI đang tạo..." : "Tạo ngay"}
                  </button>
                  <button
                    onClick={onContinue}
                    disabled={creating}
                    className="px-4 py-2.5 rounded-xl text-sm disabled:opacity-50"
                    style={{ color: "var(--text-primary)", border: "1px solid var(--border-default)" }}
                  >
                    {hasNext ? "Không, học chặng tiếp" : "Không, về lộ trình"}
                  </button>
                  <button
                    onClick={() => setPhase("chat")}
                    disabled={creating}
                    className="px-4 py-2.5 rounded-xl text-sm disabled:opacity-50"
                    style={{ color: "var(--text-secondary)" }}
                  >
                    Hỏi thêm đã
                  </button>
                </div>
              </div>
            </div>
          )}

          {phase === "done" && (
            <div className="flex gap-3">
              <AiAvatar />
              <div
                className="flex-1 p-4 rounded-2xl"
                style={{ background: "rgba(99,102,241,0.1)", border: "1px solid rgba(99,102,241,0.35)" }}
              >
                <p className="text-base font-bold mb-2" style={{ color: "var(--text-primary)" }}>
                  ✅ Đã tạo xong
                </p>
                <ul className="text-sm space-y-1 mb-4" style={{ color: "var(--text-secondary)" }}>
                  {result.quiz ? (
                    <li>• Quiz: {result.quiz} câu (xem ở mục Quiz)</li>
                  ) : (
                    wantQuiz && <li>• Quiz: tạo thất bại</li>
                  )}
                  {result.cards ? (
                    <li>• Flashcard: {result.cards} thẻ (xem ở mục Flashcard)</li>
                  ) : (
                    wantCards && <li>• Flashcard: tạo thất bại</li>
                  )}
                </ul>
                <button
                  onClick={onContinue}
                  className="flex items-center gap-2 px-5 py-2.5 rounded-xl text-sm font-semibold text-white"
                  style={{ background: "linear-gradient(135deg, var(--accent-from), var(--accent-to))" }}
                >
                  {hasNext ? `Sang chặng tiếp: ${nextTopic}` : "Về lộ trình"} <ArrowRight size={14} />
                </button>
              </div>
            </div>
          )}

          <div ref={bottomRef} />
        </div>
      </div>

      {/* ─── Ô nhập (giống chat thường) ─── */}
      {phase !== "done" && (
        <div className="px-6 pb-5 pt-2 flex-shrink-0">
          <div
            className="max-w-3xl mx-auto flex items-end gap-2 px-4 py-3 rounded-2xl"
            style={{ background: "var(--bg-secondary)", border: "1px solid var(--border-strong)" }}
          >
            <textarea
              value={input}
              onChange={(e) => setInput(e.target.value)}
              onKeyDown={(e) => {
                if (e.key === "Enter" && !e.shiftKey) {
                  e.preventDefault();
                  send(input);
                }
              }}
              rows={1}
              disabled={!lessonReady}
              placeholder={lessonReady ? `Hỏi thêm về "${step.topic}"...` : "Đang chờ bài giảng..."}
              className="flex-1 bg-transparent resize-none text-sm focus:outline-none max-h-32"
              style={{ color: "var(--text-primary)" }}
            />
            <button
              onClick={() => send(input)}
              disabled={!input.trim() || ask.isPending || !lessonReady}
              className="p-2.5 rounded-xl text-white disabled:opacity-40"
              style={{ background: "linear-gradient(135deg, var(--accent-from), var(--accent-to))" }}
              title="Gửi (Enter)"
            >
              <Send size={15} />
            </button>
          </div>
        </div>
      )}
    </div>
  );
}