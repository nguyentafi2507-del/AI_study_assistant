"use client";

import { use, useEffect, useMemo, useState } from "react";
import {
  Brain,
  Plus,
  ChevronLeft,
  ChevronRight,
  RotateCcw,
  Star,
  X,
  Loader2,
  BookOpen,
  FileQuestion,
  Map,
  Layers,
  Repeat,
  ArrowLeft,
} from "lucide-react";
import { RightPanel } from "@/components/layout/RightPanel";
import { CollapsibleCard } from "@/components/study/CollapsibleCard";
import { CompletionCard, gradeFor, type Suggestion } from "@/components/study/CompletionCard";
import { ExportMenu } from "@/components/study/ExportMenu";
import {
  useDeleteFlashcardSet,
  useFlashcardSets,
  useGenerateFlashcards,
  useReadyDocs,
  useReviewFlashcard,
} from "@/hooks/useStudy";
import { useStudyTimer } from "@/hooks/useProgress";
import type { FlashcardSet } from "@/types/study";

const inputStyle = {
  background: "var(--bg-elevated)",
  border: "1px solid var(--border-default)",
  color: "var(--text-primary)",
};

export default function FlashcardPage({ params }: { params: Promise<{ chatId: string }> }) {
  const { chatId } = use(params);
  const { data: sets = [], isLoading } = useFlashcardSets(chatId);
  const readyDocs = useReadyDocs(chatId);
  const generate = useGenerateFlashcards(chatId);
  const review = useReviewFlashcard(chatId);
  const del = useDeleteFlashcardSet(chatId);

  const [view, setView] = useState<"list" | "study">("list");
  const [showForm, setShowForm] = useState(false);
  const [documentId, setDocumentId] = useState("");
  const [numCards, setNumCards] = useState(10);
  const [justCreatedId, setJustCreatedId] = useState<string | null>(null);

  const [setId, setSetId] = useState<string | null>(null);
  const [currentIndex, setCurrentIndex] = useState(0);
  const [isFlipped, setIsFlipped] = useState(false);
  const [known, setKnown] = useState<string[]>([]); // id thẻ đã thuộc trong lượt ôn này
  const [reviewed, setReviewed] = useState<string[]>([]); // id thẻ đã đánh giá trong lượt này
  const [onlyIds, setOnlyIds] = useState<string[] | null>(null); // ôn lại riêng các thẻ chưa thuộc

  const activeSet = sets.find((s) => s.id === setId);
  const studying = view === "study" && !!activeSet;

  // Sắp xếp ổn định để thứ tự thẻ không đổi khi refetch
  const cards = useMemo(() => {
    if (!activeSet) return [];
    const sorted = [...activeSet.cards].sort((a, b) => a.id.localeCompare(b.id));
    return onlyIds ? sorted.filter((c) => onlyIds.includes(c.id)) : sorted;
  }, [activeSet, onlyIds]);

  const card = cards[currentIndex];
  const progress = cards.length ? Math.round((known.length / cards.length) * 100) : 0;
  const finished = cards.length > 0 && cards.every((c) => reviewed.includes(c.id));
  const unknownIds = cards.filter((c) => !known.includes(c.id)).map((c) => c.id);

  // Đo thời gian ôn tập: chỉ tính khi đang ôn và chưa xong bộ thẻ
  useStudyTimer("flashcards", chatId, studying && !finished);

  const goTo = (index: number) => {
    if (cards.length === 0) return;
    setIsFlipped(false);
    setCurrentIndex((index + cards.length) % cards.length);
  };

  const markCard = (know: boolean) => {
    if (!card) return;
    review.mutate({ card_id: card.id, know });
    setKnown((k) => (know ? (k.includes(card.id) ? k : [...k, card.id]) : k.filter((id) => id !== card.id)));
    setReviewed((r) => (r.includes(card.id) ? r : [...r, card.id]));
    goTo(currentIndex + 1);
  };

  const resetRun = () => {
    setIsFlipped(false);
    setCurrentIndex(0);
    setKnown([]);
    setReviewed([]);
    setOnlyIds(null);
  };

  const retryUnknown = () => {
    setOnlyIds(unknownIds);
    setIsFlipped(false);
    setCurrentIndex(0);
    setKnown([]);
    setReviewed([]);
  };

  const startStudy = (id: string) => {
    setSetId(id);
    resetRun();
    setView("study");
  };

  const backToList = () => {
    setView("list");
    resetRun();
  };

  const handleDelete = (s: FlashcardSet) => {
    if (!window.confirm(`Xóa bộ thẻ "${s.title}" cùng ${s.cards.length} thẻ?`)) return;
    del.mutate(s.id, {
      onSuccess: () => {
        if (s.id === setId) setSetId(null);
      },
    });
  };

  // Phím ← → chuyển thẻ, Space lật thẻ (chỉ khi đang ôn)
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if (!studying || finished) return;
      const tag = (e.target as HTMLElement | null)?.tagName;
      if (tag === "INPUT" || tag === "TEXTAREA" || tag === "SELECT") return;
      if (e.key === "ArrowRight") goTo(currentIndex + 1);
      else if (e.key === "ArrowLeft") goTo(currentIndex - 1);
      else if (e.key === " ") {
        e.preventDefault();
        setIsFlipped((f) => !f);
      }
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  });

  const handleGenerate = () => {
    if (readyDocs.length === 0) return;
    generate.mutate(
      { document_id: documentId || undefined, num_cards: numCards },
      {
        onSuccess: (created) => {
          setShowForm(false);
          setJustCreatedId(created.id);
          setView("list");
        },
      }
    );
  };

  // ───────── Gợi ý sau khi ôn xong ─────────
  const buildSuggestions = (): Suggestion[] => {
    const list: Suggestion[] = [];
    if (unknownIds.length > 0) {
      list.push({
        id: "retry-unknown",
        title: `Ôn lại ${unknownIds.length} thẻ chưa thuộc`,
        desc: "Chỉ ôn những thẻ bạn còn quên",
        icon: Repeat,
        color: "#f59e0b",
        onClick: retryUnknown,
      });
    }
    list.push({
      id: "quiz",
      title: "Kiểm tra bằng Quiz",
      desc: "Làm bài trắc nghiệm để thử kiến thức",
      icon: FileQuestion,
      color: "#fbbf24",
      href: `/chat/${chatId}/quiz`,
    });
    if (unknownIds.length === 0) {
      list.push({
        id: "again",
        title: "Ôn lại từ đầu",
        desc: "Lặp lại toàn bộ bộ thẻ để nhớ lâu hơn",
        icon: RotateCcw,
        color: "#4ade80",
        onClick: resetRun,
      });
    }
    list.push({
      id: "other-set",
      title: "Chọn bộ thẻ khác",
      desc: "Quay lại danh sách bộ thẻ",
      icon: Layers,
      color: "#94a3b8",
      onClick: backToList,
    });
    list.push({
      id: "new-set",
      title: "Tạo bộ thẻ mới",
      desc: "Sinh thêm thẻ từ tài liệu chung",
      icon: Plus,
      color: "#4ade80",
      onClick: () => {
        backToList();
        setShowForm(true);
      },
    });
    list.push({
      id: "roadmap",
      title: "Xem Roadmap học tập",
      desc: "Lập hoặc tiếp tục lộ trình học",
      icon: Map,
      color: "#60a5fa",
      href: `/chat/${chatId}/learning-path`,
    });
    const top = list.slice(0, 4);
    top[0] = { ...top[0], primary: true };
    return top;
  };

  return (
    <div className="flex h-full">
      <div className="flex-1 overflow-y-auto px-8 py-8 animate-fade-in">
        {/* ═════════ CHẾ ĐỘ ÔN TẬP ═════════ */}
        {studying && activeSet && (
          <>
            <button
              onClick={backToList}
              className="flex items-center gap-1.5 text-sm mb-4"
              style={{ color: "var(--text-secondary)" }}
            >
              <ArrowLeft size={14} /> Về danh sách bộ thẻ
            </button>
            <h1 className="text-xl font-bold mb-5" style={{ color: "var(--text-primary)" }}>
              {activeSet.title}
            </h1>

            {finished ? (
              <CompletionCard
                grade={gradeFor(progress)}
                celebrate={progress >= 75}
                stats={[
                  { label: "Đã thuộc", value: `${known.length}/${cards.length}` },
                  { label: "Chưa thuộc", value: String(unknownIds.length) },
                  { label: "Tỉ lệ nhớ", value: `${progress}%` },
                ]}
                suggestions={buildSuggestions()}
              />
            ) : (
              card && (
                <>
                  {onlyIds && (
                    <div
                      className="mb-4 px-4 py-2.5 rounded-xl text-sm flex items-center justify-between"
                      style={{
                        background: "rgba(245,158,11,0.12)",
                        border: "1px solid rgba(245,158,11,0.3)",
                        color: "var(--text-primary)",
                      }}
                    >
                      <span>Đang ôn lại {cards.length} thẻ chưa thuộc</span>
                      <button onClick={resetRun} className="underline" style={{ color: "#fbbf24" }}>
                        Ôn cả bộ
                      </button>
                    </div>
                  )}

                  <div
                    className="mb-6 p-4 rounded-2xl"
                    style={{ background: "var(--bg-secondary)", border: "1px solid var(--border-default)" }}
                  >
                    <div className="flex justify-between text-sm mb-2" style={{ color: "var(--text-secondary)" }}>
                      <span>
                        Tiến độ: {known.length}/{cards.length} thẻ đã thuộc
                      </span>
                      <span>{progress}%</span>
                    </div>
                    <div className="h-2 rounded-full overflow-hidden" style={{ background: "var(--bg-elevated)" }}>
                      <div
                        className="h-full rounded-full transition-all duration-500"
                        style={{
                          width: `${progress}%`,
                          background: "linear-gradient(90deg, var(--accent-from), var(--accent-to))",
                        }}
                      />
                    </div>
                    <p className="text-xs mt-2" style={{ color: "var(--text-secondary)" }}>
                      Đã ôn {reviewed.length}/{cards.length} thẻ trong lượt này
                    </p>
                  </div>

                  <div className="text-center mb-4">
                    <span className="text-sm font-medium" style={{ color: "var(--text-secondary)" }}>
                      {currentIndex + 1} / {cards.length}
                    </span>
                  </div>

                  <div
                    onClick={() => setIsFlipped(!isFlipped)}
                    className="relative cursor-pointer select-none mx-auto"
                    style={{ width: "100%", maxWidth: "600px", height: "280px", perspective: "1000px" }}
                  >
                    <div
                      className="absolute inset-0 transition-all duration-500"
                      style={{
                        transformStyle: "preserve-3d",
                        transform: isFlipped ? "rotateY(180deg)" : "rotateY(0deg)",
                      }}
                    >
                      <div
                        className="absolute inset-0 flex flex-col items-center justify-center p-8 rounded-3xl"
                        style={{
                          backfaceVisibility: "hidden",
                          background: "linear-gradient(135deg, var(--bg-secondary), var(--bg-tertiary))",
                          border: "1px solid var(--border-default)",
                          boxShadow: "0 8px 32px rgba(0,0,0,0.3)",
                        }}
                      >
                        <p className="text-xs uppercase tracking-widest mb-4" style={{ color: "var(--accent-from)" }}>
                          Câu hỏi — Click để lật
                        </p>
                        <h3 className="text-xl font-bold text-center" style={{ color: "var(--text-primary)" }}>
                          {card.front}
                        </h3>
                      </div>

                      <div
                        className="absolute inset-0 flex flex-col items-center justify-center p-8 rounded-3xl overflow-y-auto"
                        style={{
                          backfaceVisibility: "hidden",
                          transform: "rotateY(180deg)",
                          background: "linear-gradient(135deg, rgba(99,102,241,0.15), rgba(139,92,246,0.10))",
                          border: "1px solid rgba(99,102,241,0.3)",
                          boxShadow: "0 8px 32px rgba(99,102,241,0.15)",
                        }}
                      >
                        <p className="text-xs uppercase tracking-widest mb-4" style={{ color: "var(--accent-to)" }}>
                          Đáp án
                        </p>
                        <p className="text-base text-center leading-relaxed" style={{ color: "var(--text-primary)" }}>
                          {card.back}
                        </p>
                        {card.mnemonic_hint && (
                          <p className="text-sm text-center mt-4 italic" style={{ color: "var(--text-secondary)" }}>
                            Mẹo nhớ: {card.mnemonic_hint}
                          </p>
                        )}
                      </div>
                    </div>
                  </div>

                  <div className="flex items-center justify-center gap-3 mt-6">
                    <button
                      onClick={() => goTo(currentIndex - 1)}
                      className="p-3 rounded-xl"
                      style={{ background: "var(--bg-secondary)", border: "1px solid var(--border-default)" }}
                    >
                      <ChevronLeft size={18} style={{ color: "var(--text-secondary)" }} />
                    </button>
                    <button
                      onClick={resetRun}
                      className="p-3 rounded-xl"
                      style={{ background: "var(--bg-secondary)", border: "1px solid var(--border-default)" }}
                      title="Ôn lại từ đầu"
                    >
                      <RotateCcw size={16} style={{ color: "var(--text-secondary)" }} />
                    </button>

                    {isFlipped && (
                      <>
                        <button
                          onClick={() => markCard(false)}
                          className="px-5 py-2.5 rounded-xl text-sm font-semibold"
                          style={{
                            background: "var(--bg-secondary)",
                            border: "1px solid var(--border-default)",
                            color: "var(--text-primary)",
                          }}
                        >
                          Chưa thuộc
                        </button>
                        <button
                          onClick={() => markCard(true)}
                          className="flex items-center gap-2 px-5 py-2.5 rounded-xl text-sm font-semibold text-white"
                          style={{
                            background: "linear-gradient(135deg, #22c55e, #16a34a)",
                            boxShadow: "0 4px 16px rgba(34,197,94,0.3)",
                          }}
                        >
                          <Star size={14} />
                          Đã thuộc
                        </button>
                      </>
                    )}

                    <button
                      onClick={() => goTo(currentIndex + 1)}
                      className="p-3 rounded-xl"
                      style={{ background: "var(--bg-secondary)", border: "1px solid var(--border-default)" }}
                    >
                      <ChevronRight size={18} style={{ color: "var(--text-secondary)" }} />
                    </button>
                  </div>

                  <div className="mt-4 text-center text-sm" style={{ color: "var(--text-secondary)" }}>
                    Click hoặc Space để lật thẻ · Phím ← → để chuyển thẻ
                  </div>
                </>
              )
            )}
          </>
        )}

        {/* ═════════ DANH SÁCH BỘ THẺ ═════════ */}
        {!studying && (
          <>
            <div
              className="rounded-3xl px-6 py-5 mb-6 flex items-center justify-between gap-4 flex-wrap"
              style={{
                background:
                  "radial-gradient(360px 200px at 90% 30%, rgba(192,132,252,0.22), transparent 70%), linear-gradient(135deg, rgba(28,27,74,0.75), rgba(13,13,38,0.88))",
                border: "1px solid var(--border-default)",
              }}
            >
              <div className="flex items-center gap-3.5">
                <div
                  className="flex items-center justify-center w-12 h-12 rounded-2xl flex-shrink-0"
                  style={{ background: "rgba(192,132,252,0.16)", border: "1px solid rgba(192,132,252,0.35)" }}
                >
                  <Brain size={22} color="#c084fc" />
                </div>
                <div>
                  <h1 className="text-2xl font-bold" style={{ color: "var(--text-primary)" }}>
                    Flashcards
                  </h1>
                  <p className="text-sm mt-0.5" style={{ color: "var(--text-secondary)" }}>
                    Thẻ ghi nhớ 3D kèm mẹo mnemonic và lặp lại ngắt quãng Leitner 5 hộp
                  </p>
                </div>
              </div>
              <button
                onClick={() => setShowForm((v) => !v)}
                className="flex items-center gap-2 px-5 py-2.5 rounded-xl text-sm font-semibold text-white hover:brightness-110 transition"
                style={{
                  background: "linear-gradient(135deg, var(--accent-from), var(--accent-to))",
                  boxShadow: "0 6px 20px rgba(109,94,252,0.35)",
                }}
              >
                {showForm ? <X size={15} /> : <Plus size={15} />}
                {showForm ? "Đóng" : "Tạo bộ thẻ mới"}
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
                        value={documentId}
                        onChange={(e) => setDocumentId(e.target.value)}
                        className="mt-1 w-full px-3 py-2 rounded-xl text-sm"
                        style={inputStyle}
                      >
                        <option value="">Tất cả tài liệu của cuộc trò chuyện ({readyDocs.length})</option>
                        {readyDocs.map((d) => (
                          <option key={d.id} value={d.id}>
                            {d.title}
                          </option>
                        ))}
                      </select>
                    </label>
                    <label className="block text-sm" style={{ color: "var(--text-secondary)" }}>
                      Số thẻ (5–30)
                      <input
                        type="number"
                        min={5}
                        max={30}
                        value={numCards}
                        onChange={(e) => setNumCards(Math.min(30, Math.max(5, Number(e.target.value) || 5)))}
                        className="mt-1 w-full px-3 py-2 rounded-xl text-sm"
                        style={inputStyle}
                      />
                    </label>
                    <button
                      onClick={handleGenerate}
                      disabled={generate.isPending}
                      className="flex items-center gap-2 px-5 py-2.5 rounded-xl text-sm font-semibold text-white disabled:opacity-60"
                      style={{ background: "linear-gradient(135deg, var(--accent-from), var(--accent-to))" }}
                    >
                      {generate.isPending && <Loader2 size={14} className="animate-spin" />}
                      {generate.isPending ? "AI đang tạo thẻ..." : "Tạo bộ thẻ"}
                    </button>
                  </>
                )}
              </div>
            )}

            {isLoading ? (
              <Loader2 size={18} className="animate-spin" style={{ color: "var(--text-secondary)" }} />
            ) : sets.length === 0 ? (
              <div
                className="card-night p-8 text-center"
                style={{ borderStyle: "dashed", borderColor: "var(--border-strong)" }}
              >
                <BookOpen size={24} className="mx-auto mb-2" style={{ color: "var(--text-secondary)" }} />
                <p className="text-sm font-medium" style={{ color: "var(--text-primary)" }}>
                  Chưa có bộ thẻ nào
                </p>
                <p className="text-sm mt-1" style={{ color: "var(--text-secondary)" }}>
                  Chọn &quot;Tạo bộ thẻ mới&quot; để AI tạo thẻ từ tài liệu chung
                </p>
              </div>
            ) : (
              <div className="space-y-3">
                {sets.map((s) => {
                  const mastered = s.cards.filter((c) => c.box >= 3).length;
                  return (
                    <CollapsibleCard
                      key={s.id}
                      icon={Brain}
                      color="#4ade80"
                      title={s.title}
                      subtitle={`${s.cards.length} thẻ · đã nhớ vững ${mastered} · ${new Date(
                        s.created_at
                      ).toLocaleDateString("vi-VN")}`}
                      defaultOpen={s.id === justCreatedId}
                      onDelete={() => handleDelete(s)}
                      deleting={del.isPending && del.variables === s.id}
                    >
                      <p
                        className="text-xs font-semibold uppercase tracking-widest mb-3"
                        style={{ color: "var(--text-secondary)" }}
                      >
                        Các thẻ trong bộ
                      </p>
                      <ul className="space-y-2 mb-4 max-h-72 overflow-y-auto pr-1">
                        {s.cards.map((c) => (
                          <li
                            key={c.id}
                            className="px-3 py-2.5 rounded-xl text-sm"
                            style={{ background: "var(--bg-tertiary)", border: "1px solid var(--border-default)" }}
                          >
                            <p className="font-semibold" style={{ color: "var(--text-primary)" }}>
                              {c.front}
                            </p>
                            <p className="mt-0.5" style={{ color: "var(--text-secondary)" }}>
                              {c.back}
                            </p>
                          </li>
                        ))}
                      </ul>
                      <div className="flex flex-wrap items-center gap-2.5">
                        <button
                          onClick={() => startStudy(s.id)}
                          className="px-5 py-2 rounded-xl text-sm font-semibold text-white"
                          style={{ background: "linear-gradient(135deg, #22c55e, #16a34a)" }}
                        >
                          Ôn tập bộ thẻ này
                        </button>
                        <ExportMenu
                          endpointBase={`/export/flashcards/${s.id}`}
                          conversationId={chatId}
                          title={s.title}
                          formats={["pdf", "docx", "xlsx", "csv", "apkg"]}
                        />
                      </div>
                    </CollapsibleCard>
                  );
                })}
              </div>
            )}
          </>
        )}
      </div>

      <RightPanel />
    </div>
  );
}