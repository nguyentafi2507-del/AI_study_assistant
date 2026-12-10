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
  Pencil,
  Repeat,
  Shuffle,
  Trash2,
  ArrowLeft,
} from "lucide-react";
import { RightPanel } from "@/components/layout/RightPanel";
import { CollapsibleCard } from "@/components/study/CollapsibleCard";
import { CompletionCard, gradeFor, type Suggestion } from "@/components/study/CompletionCard";
import { ExportMenu } from "@/components/study/ExportMenu";
import { Markdown } from "@/components/study/Markdown";
import {
  useAddFlashcard,
  useCreateManualFlashcards,
  useDeleteFlashcard,
  useDeleteFlashcardSet,
  useFlashcardSets,
  useGenerateFlashcards,
  useReadyDocs,
  useReviewFlashcard,
  useUpdateFlashcard,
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
  const createManual = useCreateManualFlashcards(chatId);
  const addCard = useAddFlashcard(chatId);
  const updateCard = useUpdateFlashcard(chatId);
  const deleteCard = useDeleteFlashcard(chatId);
  const review = useReviewFlashcard(chatId);
  const del = useDeleteFlashcardSet(chatId);

  const [view, setView] = useState<"list" | "study">("list");
  const [showForm, setShowForm] = useState(false);
  const [createMode, setCreateMode] = useState<"ai" | "manual">("ai");
  const [manualTitle, setManualTitle] = useState("");
  const [manualCards, setManualCards] = useState<{ front: string; back: string; mnemonic_hint: string }[]>([
    { front: "", back: "", mnemonic_hint: "" },
  ]);
  const [documentId, setDocumentId] = useState("");
  const [numCards, setNumCards] = useState(10);
  const [justCreatedId, setJustCreatedId] = useState<string | null>(null);

  // Chế độ học: tuần tự / chỉ thẻ đến hạn / xáo trộn + sửa thẻ inline
  const [studyMode, setStudyMode] = useState<"all" | "due" | "shuffle">("all");
  const [shuffleSeed, setShuffleSeed] = useState(0);
  const [editingCard, setEditingCard] = useState(false);
  const [editFront, setEditFront] = useState("");
  const [editBack, setEditBack] = useState("");
  const [editHint, setEditHint] = useState("");
  const [addingCard, setAddingCard] = useState(false);
  const [newFront, setNewFront] = useState("");
  const [newBack, setNewBack] = useState("");
  const [newHint, setNewHint] = useState("");

  const [setId, setSetId] = useState<string | null>(null);
  const [currentIndex, setCurrentIndex] = useState(0);
  const [isFlipped, setIsFlipped] = useState(false);
  const [known, setKnown] = useState<string[]>([]); // id thẻ đã thuộc trong lượt ôn này
  const [reviewed, setReviewed] = useState<string[]>([]); // id thẻ đã đánh giá trong lượt này
  const [onlyIds, setOnlyIds] = useState<string[] | null>(null); // ôn lại riêng các thẻ chưa thuộc

  const activeSet = sets.find((s) => s.id === setId);
  const studying = view === "study" && !!activeSet;

  // Sắp xếp ổn định theo chế độ học (tuần tự / chỉ thẻ đến hạn / xáo trộn)
  const cards = useMemo(() => {
    if (!activeSet) return [];
    let list = [...activeSet.cards].sort((a, b) => a.id.localeCompare(b.id));
    if (onlyIds) {
      list = list.filter((c) => onlyIds.includes(c.id));
    } else if (studyMode === "due") {
      const nowMs = Date.now();
      list = list.filter((c) => !c.next_review_at || new Date(c.next_review_at).getTime() <= nowMs);
    }
    if (studyMode === "shuffle" && list.length > 1) {
      // Xáo trộn xác định theo shuffleSeed
      list = [...list].sort((a, b) => {
        const ha = (a.id.charCodeAt(0) + shuffleSeed * 31) % 97;
        const hb = (b.id.charCodeAt(0) + shuffleSeed * 31) % 97;
        return ha - hb;
      });
    }
    return list;
  }, [activeSet, onlyIds, studyMode, shuffleSeed]);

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

  const markCard = (rating: "forgot" | "hard" | "good" | "easy") => {
    if (!card) return;
    const isKnown = rating === "good" || rating === "easy";
    review.mutate({ card_id: card.id, know: isKnown, rating });
    setKnown((k) => (isKnown ? (k.includes(card.id) ? k : [...k, card.id]) : k.filter((id) => id !== card.id)));
    setReviewed((r) => (r.includes(card.id) ? r : [...r, card.id]));
    goTo(currentIndex + 1);
  };

  const handleCreateManualSet = () => {
    if (!manualTitle.trim()) return;
    const valid = manualCards
      .map((c) => ({
        front: c.front.trim(),
        back: c.back.trim(),
        mnemonic_hint: c.mnemonic_hint.trim() || undefined,
      }))
      .filter((c) => c.front && c.back);
    if (valid.length === 0) return;
    createManual.mutate(
      { title: manualTitle.trim(), cards: valid },
      {
        onSuccess: (created) => {
          setManualTitle("");
          setManualCards([{ front: "", back: "", mnemonic_hint: "" }]);
          setShowForm(false);
          startStudy(created.id);
        },
      }
    );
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
    <div className="flex h-full min-h-0">
      <div className="flex-1 overflow-y-auto px-3 sm:px-6 lg:px-8 py-5 sm:py-8 min-w-0 animate-fade-in">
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
            <div className="flex flex-wrap items-center justify-between gap-3 mb-5">
              <h1 className="text-xl font-bold" style={{ color: "var(--text-primary)" }}>
                {activeSet.title}
              </h1>
              <div className="flex flex-wrap items-center gap-1.5">
                {(
                  [
                    { id: "all", label: "Tất cả" },
                    { id: "due", label: "Chỉ thẻ đến hạn" },
                    { id: "shuffle", label: "Xáo trộn" },
                  ] as const
                ).map((m) => (
                  <button
                    key={m.id}
                    type="button"
                    onClick={() => {
                      setStudyMode(m.id);
                      if (m.id === "shuffle") setShuffleSeed((s) => s + 1);
                      setCurrentIndex(0);
                      setIsFlipped(false);
                    }}
                    className="inline-flex items-center gap-1 px-3 py-1.5 rounded-lg text-xs font-semibold cursor-pointer"
                    style={
                      studyMode === m.id
                        ? { background: "linear-gradient(135deg, var(--accent-from), var(--accent-to))", color: "white" }
                        : { background: "rgba(13,13,38,0.7)", border: "1px solid var(--border-subtle)", color: "var(--text-secondary)" }
                    }
                  >
                    {m.id === "shuffle" && <Shuffle size={11} />}
                    {m.label}
                  </button>
                ))}
                <button
                  type="button"
                  onClick={() => setAddingCard((v) => !v)}
                  className="inline-flex items-center gap-1 px-3 py-1.5 rounded-lg text-xs font-semibold hover:bg-white/10 cursor-pointer"
                  style={{ color: "#c4b5fd", border: "1px solid var(--border-default)" }}
                >
                  <Plus size={12} /> Thêm thẻ
                </button>
              </div>
            </div>

            {addingCard && (
              <div className="card-night p-4 mb-5 space-y-2.5">
                <p className="text-xs font-bold" style={{ color: "#c4b5fd" }}>Thêm thẻ mới vào bộ này</p>
                <div className="grid grid-cols-1 md:grid-cols-2 gap-2.5">
                  <input
                    value={newFront}
                    onChange={(e) => setNewFront(e.target.value)}
                    placeholder="Mặt trước (Câu hỏi / Khái niệm)..."
                    className="px-3 py-2 rounded-xl text-sm focus:outline-none"
                    style={inputStyle}
                  />
                  <input
                    value={newBack}
                    onChange={(e) => setNewBack(e.target.value)}
                    placeholder="Mặt sau (Đáp án / Định nghĩa)..."
                    className="px-3 py-2 rounded-xl text-sm focus:outline-none"
                    style={inputStyle}
                  />
                </div>
                <div className="flex items-center gap-2">
                  <input
                    value={newHint}
                    onChange={(e) => setNewHint(e.target.value)}
                    placeholder="Mẹo ghi nhớ (không bắt buộc)..."
                    className="flex-1 px-3 py-1.5 rounded-xl text-xs focus:outline-none"
                    style={inputStyle}
                  />
                  <button
                    type="button"
                    disabled={addCard.isPending || !newFront.trim() || !newBack.trim()}
                    onClick={() =>
                      addCard.mutate(
                        {
                          set_id: activeSet.id,
                          front: newFront.trim(),
                          back: newBack.trim(),
                          mnemonic_hint: newHint.trim() || undefined,
                        },
                        {
                          onSuccess: () => {
                            setNewFront("");
                            setNewBack("");
                            setNewHint("");
                            setAddingCard(false);
                          },
                        }
                      )
                    }
                    className="px-3.5 py-1.5 rounded-xl text-xs font-semibold text-white cursor-pointer disabled:opacity-50"
                    style={{ background: "linear-gradient(135deg, var(--accent-from), var(--accent-to))" }}
                  >
                    Lưu thẻ
                  </button>
                </div>
              </div>
            )}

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

                  <div className="flex items-center justify-center gap-3 mb-4">
                    <span className="text-sm font-medium" style={{ color: "var(--text-secondary)" }}>
                      {currentIndex + 1} / {cards.length} ·{" "}
                      <strong style={{ color: "#c4b5fd" }}>Hộp Leitner {card.box}/5</strong>
                    </span>
                    <button
                      type="button"
                      onClick={() => {
                        setEditFront(card.front);
                        setEditBack(card.back);
                        setEditHint(card.mnemonic_hint ?? "");
                        setEditingCard((v) => !v);
                      }}
                      className="inline-flex items-center gap-1 px-2 py-0.5 rounded-md text-xs hover:bg-white/10 cursor-pointer"
                      style={{ color: "var(--text-secondary)", border: "1px solid var(--border-subtle)" }}
                    >
                      <Pencil size={11} /> Sửa thẻ
                    </button>
                    <button
                      type="button"
                      onClick={() => deleteCard.mutate(card.id)}
                      className="inline-flex items-center gap-1 px-2 py-0.5 rounded-md text-xs hover:bg-red-500/15 cursor-pointer"
                      style={{ color: "#fca5a5", border: "1px solid rgba(248,113,113,0.3)" }}
                    >
                      <Trash2 size={11} /> Xóa
                    </button>
                  </div>

                  {editingCard && (
                    <div className="card-night p-4 mb-4 max-w-[600px] mx-auto space-y-2.5">
                      <input
                        value={editFront}
                        onChange={(e) => setEditFront(e.target.value)}
                        placeholder="Mặt trước..."
                        className="w-full px-3 py-2 rounded-xl text-sm focus:outline-none"
                        style={inputStyle}
                      />
                      <textarea
                        rows={2}
                        value={editBack}
                        onChange={(e) => setEditBack(e.target.value)}
                        placeholder="Mặt sau..."
                        className="w-full px-3 py-2 rounded-xl text-sm focus:outline-none resize-none"
                        style={inputStyle}
                      />
                      <div className="flex items-center gap-2">
                        <input
                          value={editHint}
                          onChange={(e) => setEditHint(e.target.value)}
                          placeholder="Mẹo ghi nhớ..."
                          className="flex-1 px-3 py-1.5 rounded-xl text-xs focus:outline-none"
                          style={inputStyle}
                        />
                        <button
                          type="button"
                          onClick={() =>
                            updateCard.mutate(
                              {
                                card_id: card.id,
                                front: editFront.trim(),
                                back: editBack.trim(),
                                mnemonic_hint: editHint.trim(),
                              },
                              { onSuccess: () => setEditingCard(false) }
                            )
                          }
                          className="px-3.5 py-1.5 rounded-xl text-xs font-semibold text-white cursor-pointer"
                          style={{ background: "linear-gradient(135deg, var(--accent-from), var(--accent-to))" }}
                        >
                          Lưu
                        </button>
                      </div>
                    </div>
                  )}

                  <div
                    onClick={() => setIsFlipped(!isFlipped)}
                    className="relative cursor-pointer select-none mx-auto card-3d-stage min-h-[250px] sm:min-h-[280px]"
                    style={{ width: "100%", maxWidth: "600px", height: "280px" }}
                  >
                    <div
                      className="absolute inset-0 transition-transform duration-500 card-3d-inner"
                      style={{
                        transform: isFlipped ? "rotateY(180deg)" : "rotateY(0deg)",
                      }}
                    >
                      <div
                        className="absolute inset-0 flex flex-col items-center justify-center p-5 sm:p-8 rounded-3xl card-3d-face overflow-y-auto"
                        style={{
                          background: "linear-gradient(135deg, var(--bg-secondary), var(--bg-tertiary))",
                          border: "1px solid var(--border-default)",
                          boxShadow: "0 8px 32px rgba(0,0,0,0.3)",
                        }}
                      >
                        <p className="text-xs uppercase tracking-widest mb-3 sm:mb-4 text-center" style={{ color: "var(--accent-from)" }}>
                          Câu hỏi — Chạm để lật
                        </p>
                        <h3 className="text-lg sm:text-xl font-bold text-center break-words max-w-full" style={{ color: "var(--text-primary)" }}>
                          <Markdown inline content={card.front} />
                        </h3>
                      </div>

                      <div
                        className="absolute inset-0 flex flex-col items-center justify-center p-5 sm:p-8 rounded-3xl overflow-y-auto card-3d-face card-3d-back"
                        style={{
                          background: "linear-gradient(135deg, rgba(99,102,241,0.15), rgba(139,92,246,0.10))",
                          border: "1px solid rgba(99,102,241,0.3)",
                          boxShadow: "0 8px 32px rgba(99,102,241,0.15)",
                        }}
                      >
                        <p className="text-xs uppercase tracking-widest mb-3 sm:mb-4" style={{ color: "var(--accent-to)" }}>
                          Đáp án
                        </p>
                        <div className="text-sm sm:text-base text-center leading-relaxed break-words max-w-full" style={{ color: "var(--text-primary)" }}>
                          <Markdown inline content={card.back} />
                        </div>
                        {card.mnemonic_hint && (
                          <div className="text-xs sm:text-sm text-center mt-3 sm:mt-4 italic" style={{ color: "var(--text-secondary)" }}>
                            <span>Mẹo nhớ: </span>
                            <Markdown inline content={card.mnemonic_hint} />
                          </div>
                        )}
                      </div>
                    </div>
                  </div>

                  {isFlipped && (
                    <div className="grid grid-cols-2 sm:grid-cols-4 gap-2 max-w-[600px] mx-auto mt-5">
                      <button
                        type="button"
                        onClick={() => markCard("forgot")}
                        className="min-h-[44px] px-3 py-2.5 rounded-xl text-xs font-semibold cursor-pointer"
                        style={{
                          background: "rgba(239, 68, 68, 0.16)",
                          border: "1px solid rgba(248, 113, 113, 0.45)",
                          color: "#fecaca",
                        }}
                      >
                        Không nhớ (Hộp 1)
                      </button>
                      <button
                        type="button"
                        onClick={() => markCard("hard")}
                        className="min-h-[44px] px-3 py-2.5 rounded-xl text-xs font-semibold cursor-pointer"
                        style={{
                          background: "rgba(245, 158, 11, 0.16)",
                          border: "1px solid rgba(251, 191, 36, 0.45)",
                          color: "#fde68a",
                        }}
                      >
                        Khó nhớ
                      </button>
                      <button
                        type="button"
                        onClick={() => markCard("good")}
                        className="min-h-[44px] px-3 py-2.5 rounded-xl text-xs font-semibold text-white cursor-pointer"
                        style={{
                          background: "linear-gradient(135deg, #22c55e, #16a34a)",
                        }}
                      >
                        Nhớ được (+1)
                      </button>
                      <button
                        type="button"
                        onClick={() => markCard("easy")}
                        className="min-h-[44px] inline-flex items-center justify-center gap-1.5 px-3 py-2.5 rounded-xl text-xs font-semibold text-white cursor-pointer"
                        style={{
                          background: "linear-gradient(135deg, #3b82f6, #6d5efc)",
                        }}
                      >
                        <Star size={12} />
                        Rất tốt (+2)
                      </button>
                    </div>
                  )}

                  <div className="flex items-center justify-center gap-3 mt-4 sm:mt-5">
                    <button
                      onClick={() => goTo(currentIndex - 1)}
                      aria-label="Thẻ trước"
                      className="min-w-[44px] min-h-[44px] flex items-center justify-center rounded-xl cursor-pointer"
                      style={{ background: "var(--bg-secondary)", border: "1px solid var(--border-default)" }}
                    >
                      <ChevronLeft size={18} style={{ color: "var(--text-secondary)" }} />
                    </button>
                    <button
                      onClick={resetRun}
                      aria-label="Ôn lại từ đầu"
                      className="min-w-[44px] min-h-[44px] flex items-center justify-center rounded-xl cursor-pointer"
                      style={{ background: "var(--bg-secondary)", border: "1px solid var(--border-default)" }}
                      title="Ôn lại từ đầu"
                    >
                      <RotateCcw size={16} style={{ color: "var(--text-secondary)" }} />
                    </button>
                    <button
                      onClick={() => goTo(currentIndex + 1)}
                      aria-label="Thẻ tiếp theo"
                      className="min-w-[44px] min-h-[44px] flex items-center justify-center rounded-xl cursor-pointer"
                      style={{ background: "var(--bg-secondary)", border: "1px solid var(--border-default)" }}
                    >
                      <ChevronRight size={18} style={{ color: "var(--text-secondary)" }} />
                    </button>
                  </div>

                  <div className="mt-4 text-center text-xs sm:text-sm" style={{ color: "var(--text-secondary)" }}>
                    Chạm hoặc nhấn Space để lật thẻ · Phím ← → để chuyển thẻ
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
              className="rounded-3xl px-4 sm:px-6 py-4 sm:py-5 mb-6 flex items-center justify-between gap-4 flex-wrap"
              style={{
                background:
                  "radial-gradient(360px 200px at 90% 30%, rgba(192,132,252,0.22), transparent 70%), linear-gradient(135deg, rgba(28,27,74,0.75), rgba(13,13,38,0.88))",
                border: "1px solid var(--border-default)",
              }}
            >
              <div className="flex items-center gap-3.5">
                <div
                  className="flex items-center justify-center w-11 h-11 sm:w-12 sm:h-12 rounded-2xl flex-shrink-0"
                  style={{ background: "rgba(192,132,252,0.16)", border: "1px solid rgba(192,132,252,0.35)" }}
                >
                  <Brain size={22} color="#c084fc" />
                </div>
                <div>
                  <h1 className="text-xl sm:text-2xl font-bold" style={{ color: "var(--text-primary)" }}>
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
                <div className="inline-flex gap-1 p-1 rounded-xl" style={{ background: "rgba(8,8,24,0.7)", border: "1px solid var(--border-subtle)" }}>
                  <button
                    type="button"
                    onClick={() => setCreateMode("ai")}
                    className="px-3.5 py-1.5 rounded-lg text-xs font-semibold cursor-pointer"
                    style={
                      createMode === "ai"
                        ? { background: "linear-gradient(135deg, var(--accent-from), var(--accent-to))", color: "white" }
                        : { color: "var(--text-secondary)" }
                    }
                  >
                    AI tạo từ tài liệu
                  </button>
                  <button
                    type="button"
                    onClick={() => setCreateMode("manual")}
                    className="px-3.5 py-1.5 rounded-lg text-xs font-semibold cursor-pointer"
                    style={
                      createMode === "manual"
                        ? { background: "linear-gradient(135deg, var(--accent-from), var(--accent-to))", color: "white" }
                        : { color: "var(--text-secondary)" }
                    }
                  >
                    Tự tạo bộ thẻ thủ công
                  </button>
                </div>

                {createMode === "manual" ? (
                  <div className="space-y-3">
                    <input
                      value={manualTitle}
                      onChange={(e) => setManualTitle(e.target.value)}
                      placeholder="Tên bộ thẻ Flashcard..."
                      className="w-full px-3.5 py-2 rounded-xl text-sm focus:outline-none"
                      style={inputStyle}
                    />
                    {manualCards.map((mc, idx) => (
                      <div
                        key={idx}
                        className="p-3 rounded-xl space-y-2"
                        style={{ background: "rgba(8,8,24,0.55)", border: "1px solid var(--border-subtle)" }}
                      >
                        <div className="flex items-center justify-between">
                          <span className="text-xs font-bold" style={{ color: "#c4b5fd" }}>Thẻ {idx + 1}</span>
                          {manualCards.length > 1 && (
                            <button
                              type="button"
                              onClick={() => setManualCards((prev) => prev.filter((_, i) => i !== idx))}
                              className="p-1 text-red-300 hover:bg-red-500/15 rounded cursor-pointer"
                            >
                              <Trash2 size={12} />
                            </button>
                          )}
                        </div>
                        <div className="grid grid-cols-1 sm:grid-cols-2 gap-2">
                          <input
                            value={mc.front}
                            onChange={(e) =>
                              setManualCards((prev) =>
                                prev.map((it, i) => (i === idx ? { ...it, front: e.target.value } : it))
                              )
                            }
                            placeholder="Mặt trước (Thuật ngữ / Câu hỏi)"
                            className="px-3 py-1.5 rounded-lg text-xs focus:outline-none"
                            style={inputStyle}
                          />
                          <input
                            value={mc.back}
                            onChange={(e) =>
                              setManualCards((prev) =>
                                prev.map((it, i) => (i === idx ? { ...it, back: e.target.value } : it))
                              )
                            }
                            placeholder="Mặt sau (Định nghĩa / Đáp án)"
                            className="px-3 py-1.5 rounded-lg text-xs focus:outline-none"
                            style={inputStyle}
                          />
                        </div>
                        <input
                          value={mc.mnemonic_hint}
                          onChange={(e) =>
                            setManualCards((prev) =>
                              prev.map((it, i) => (i === idx ? { ...it, mnemonic_hint: e.target.value } : it))
                            )
                          }
                          placeholder="Mẹo ghi nhớ (không bắt buộc)"
                          className="w-full px-3 py-1.5 rounded-lg text-xs focus:outline-none"
                          style={inputStyle}
                        />
                      </div>
                    ))}
                    <div className="flex items-center justify-between gap-2">
                      <button
                        type="button"
                        onClick={() => setManualCards((prev) => [...prev, { front: "", back: "", mnemonic_hint: "" }])}
                        className="inline-flex items-center gap-1 px-3 py-1.5 rounded-lg text-xs font-semibold hover:bg-white/10 cursor-pointer"
                        style={{ color: "#c4b5fd", border: "1px solid var(--border-default)" }}
                      >
                        <Plus size={12} /> Thêm thẻ
                      </button>
                      <button
                        type="button"
                        disabled={createManual.isPending || !manualTitle.trim()}
                        onClick={handleCreateManualSet}
                        className="inline-flex items-center gap-2 px-5 py-2 rounded-xl text-sm font-semibold text-white disabled:opacity-50 cursor-pointer"
                        style={{ background: "linear-gradient(135deg, var(--accent-from), var(--accent-to))" }}
                      >
                        {createManual.isPending && <Loader2 size={14} className="animate-spin" />}
                        Lưu & Học ngay
                      </button>
                    </div>
                  </div>
                ) : readyDocs.length === 0 ? (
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