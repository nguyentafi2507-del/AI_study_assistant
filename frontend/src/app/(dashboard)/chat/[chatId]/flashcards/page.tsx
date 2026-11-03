"use client";

import { use, useEffect, useMemo, useState } from "react";
import { Brain, Plus, ChevronLeft, ChevronRight, RotateCcw, Star, X, Loader2, BookOpen } from "lucide-react";
import { RightPanel } from "@/components/layout/RightPanel";
import {
  useFlashcardSets,
  useGenerateFlashcards,
  useReadyDocs,
  useReviewFlashcard,
} from "@/hooks/useStudy";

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

  const [showForm, setShowForm] = useState(false);
  const [documentId, setDocumentId] = useState("");
  const [numCards, setNumCards] = useState(10);

  const [setId, setSetId] = useState<string | null>(null);
  const [currentIndex, setCurrentIndex] = useState(0);
  const [isFlipped, setIsFlipped] = useState(false);
  const [known, setKnown] = useState<string[]>([]); // id thẻ đã thuộc trong lượt ôn này

  const activeSet = sets.find((s) => s.id === setId) ?? sets[0];
  // Sắp xếp ổn định để thứ tự thẻ không đổi khi refetch
  const cards = useMemo(
    () => (activeSet ? [...activeSet.cards].sort((a, b) => a.id.localeCompare(b.id)) : []),
    [activeSet]
  );
  const card = cards[currentIndex];
  const progress = cards.length ? Math.round((known.length / cards.length) * 100) : 0;
  const selectedDoc = documentId || readyDocs[0]?.id || "";

  const goTo = (index: number) => {
    if (cards.length === 0) return;
    setIsFlipped(false);
    setCurrentIndex((index + cards.length) % cards.length);
  };

  const markCard = (know: boolean) => {
    if (!card) return;
    review.mutate({ card_id: card.id, know });
    setKnown((k) => (know ? (k.includes(card.id) ? k : [...k, card.id]) : k.filter((id) => id !== card.id)));
    goTo(currentIndex + 1);
  };

  const resetRun = () => {
    setIsFlipped(false);
    setCurrentIndex(0);
    setKnown([]);
  };

  const selectSet = (id: string) => {
    setSetId(id);
    resetRun();
  };

  // Phím ← → chuyển thẻ, Space lật thẻ
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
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
    if (!selectedDoc) return;
    generate.mutate(
      { document_id: selectedDoc, num_cards: numCards },
      {
        onSuccess: (created) => {
          setShowForm(false);
          selectSet(created.id);
        },
      }
    );
  };

  return (
    <div className="flex h-full">
      <div className="flex-1 overflow-y-auto px-8 py-8 animate-fade-in">
        {/* Header */}
        <div className="flex items-center justify-between mb-6">
          <div className="flex items-center gap-3">
            <div
              className="flex items-center justify-center w-10 h-10 rounded-xl"
              style={{ background: "rgba(34,197,94,0.15)", border: "1px solid rgba(34,197,94,0.3)" }}
            >
              <Brain size={20} color="#22c55e" />
            </div>
            <div>
              <h1 className="text-2xl font-bold" style={{ color: "var(--text-primary)" }}>
                Flashcard
              </h1>
              <p className="text-sm" style={{ color: "var(--text-secondary)" }}>
                Thẻ ghi nhớ tạo từ tài liệu của đoạn chat này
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
            {showForm ? "Đóng" : "Tạo bộ thẻ mới"}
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
                  Tài liệu nguồn
                  <select
                    value={selectedDoc}
                    onChange={(e) => setDocumentId(e.target.value)}
                    className="mt-1 w-full px-3 py-2 rounded-xl text-sm"
                    style={inputStyle}
                  >
                    {readyDocs.map((d) => (
                      <option key={d.id} value={d.id}>
                        {d.title}
                      </option>
                    ))}
                  </select>
                </label>
                <label className="block text-xs" style={{ color: "var(--text-muted)" }}>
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
          <Loader2 size={18} className="animate-spin" style={{ color: "var(--text-muted)" }} />
        ) : !activeSet || cards.length === 0 ? (
          <div
            className="p-6 rounded-2xl text-center"
            style={{ background: "var(--bg-secondary)", border: "1px dashed var(--border-default)" }}
          >
            <BookOpen size={24} className="mx-auto mb-2" style={{ color: "var(--text-muted)" }} />
            <p className="text-sm font-medium" style={{ color: "var(--text-secondary)" }}>
              Chưa có bộ thẻ nào trong đoạn chat này
            </p>
            <p className="text-xs mt-1" style={{ color: "var(--text-muted)" }}>
              Chọn &quot;Tạo bộ thẻ mới&quot; để AI tạo thẻ từ tài liệu của đoạn chat
            </p>
          </div>
        ) : (
          <>
            {sets.length > 1 && (
              <select
                value={activeSet.id}
                onChange={(e) => selectSet(e.target.value)}
                className="mb-4 w-full px-3 py-2 rounded-xl text-sm"
                style={inputStyle}
              >
                {sets.map((s) => (
                  <option key={s.id} value={s.id}>
                    {s.title} ({s.cards.length} thẻ)
                  </option>
                ))}
              </select>
            )}

            {/* Progress */}
            <div
              className="mb-6 p-4 rounded-2xl"
              style={{ background: "var(--bg-secondary)", border: "1px solid var(--border-subtle)" }}
            >
              <div className="flex justify-between text-xs mb-2" style={{ color: "var(--text-muted)" }}>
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
            </div>

            <div className="text-center mb-4">
              <span className="text-sm font-medium" style={{ color: "var(--text-muted)" }}>
                {currentIndex + 1} / {cards.length}
              </span>
            </div>

            {/* Flashcard */}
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
                    <p className="text-xs text-center mt-4 italic" style={{ color: "var(--text-secondary)" }}>
                      Mẹo nhớ: {card.mnemonic_hint}
                    </p>
                  )}
                </div>
              </div>
            </div>

            {/* Controls */}
            <div className="flex items-center justify-center gap-3 mt-6">
              <button
                onClick={() => goTo(currentIndex - 1)}
                className="p-3 rounded-xl transition-colors"
                style={{ background: "var(--bg-secondary)", border: "1px solid var(--border-default)" }}
              >
                <ChevronLeft size={18} style={{ color: "var(--text-secondary)" }} />
              </button>

              <button
                onClick={resetRun}
                className="p-3 rounded-xl transition-colors"
                style={{ background: "var(--bg-secondary)", border: "1px solid var(--border-default)" }}
                title="Ôn lại từ đầu"
              >
                <RotateCcw size={16} style={{ color: "var(--text-secondary)" }} />
              </button>

              {isFlipped && (
                <>
                  <button
                    onClick={() => markCard(false)}
                    className="px-5 py-2.5 rounded-xl text-sm font-semibold transition-all"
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
                    className="flex items-center gap-2 px-5 py-2.5 rounded-xl text-sm font-semibold text-white transition-all"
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
                className="p-3 rounded-xl transition-colors"
                style={{ background: "var(--bg-secondary)", border: "1px solid var(--border-default)" }}
              >
                <ChevronRight size={18} style={{ color: "var(--text-secondary)" }} />
              </button>
            </div>

            <div className="mt-4 text-center text-xs" style={{ color: "var(--text-muted)" }}>
              Click hoặc Space để lật thẻ · Phím ← → để chuyển thẻ
            </div>
          </>
        )}
      </div>

      <RightPanel />
    </div>
  );
}