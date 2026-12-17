"use client";

import { use, useEffect, useMemo, useRef, useState } from "react";
import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import {
  ArrowRight,
  Bold,
  CalendarClock,
  CheckCircle2,
  CheckSquare,
  Circle,
  Eye,
  FilePenLine,
  Heading2,
  Italic,
  Layers,
  List,
  Loader2,
  Network,
  Plus,
  Save,
  Sparkles,
  Trash2,
  Wand2,
} from "lucide-react";
import dynamic from "next/dynamic";
import { RightPanel } from "@/components/layout/RightPanel";
import { Markdown } from "@/components/study/Markdown";

const KnowledgeGraphViewer = dynamic(
  () => import("@/components/study/KnowledgeGraphViewer").then((m) => m.KnowledgeGraphViewer),
  {
    ssr: false,
    loading: () => (
      <div className="h-80 rounded-2xl animate-pulse" style={{ background: "rgba(255,255,255,0.04)" }} />
    ),
  }
);
import {
  useAdaptiveRecommendations,
  useConceptMastery,
  useCreateNote,
  useDeleteKnowledgeGraph,
  useDeleteNote,
  useDeletePlanByGoal,
  useDeletePlanItem,
  useGenerateKnowledgeGraph,
  useGeneratePlan,
  useKnowledgeGraph,
  useKnowledgeGraphList,
  useNoteAIAssist,
  useSmartNotes,
  useStudyPlanner,
  useTogglePlanItem,
  useUpdateNote,
} from "@/hooks/useAdaptive";
import { useReadyDocs } from "@/hooks/useStudy";
import { useWorkspaceByConversation } from "@/hooks/useStudyWorkspaces";

type TabId = "adaptive" | "graph" | "planner" | "notes";

const TABS: { id: TabId; label: string; desc: string; icon: typeof Sparkles }[] = [
  { id: "adaptive", label: "Gợi ý ôn tập", desc: "Xem bạn đang vững phần nào và nên ôn gì trước", icon: Sparkles },
  { id: "graph", label: "Bản đồ kiến thức", desc: "Nhìn toàn cảnh các khái niệm liên kết với nhau", icon: Network },
  { id: "planner", label: "Lập lịch học AI", desc: "Tự chia thời khóa biểu ôn tập từng ngày", icon: CalendarClock },
  { id: "notes", label: "Ghi chú thông minh", desc: "Ghi chép bài học & nhờ AI tóm gọn, trình bày đẹp", icon: FilePenLine },
];

const inputStyle = {
  background: "var(--bg-elevated)",
  border: "1px solid var(--border-default)",
  color: "var(--text-primary)",
};

export default function AdaptiveStudioPage({ params }: { params: Promise<{ chatId: string }> }) {
  const { chatId } = use(params);
  const router = useRouter();
  const searchParams = useSearchParams();
  const rawTab = searchParams.get("tab") || "adaptive";
  const [tab, setTab] = useState<TabId>(TABS.some((t) => t.id === rawTab) ? (rawTab as TabId) : "adaptive");

  // Chuyển hướng các liên kết cũ ?tab=exam hoặc ?tab=exercises sang trang Quiz & Thi thử
  useEffect(() => {
    if (rawTab === "exam" || rawTab === "exercises") {
      router.replace(`/chat/${chatId}/quiz?tab=${rawTab}`);
    } else if (TABS.some((t) => t.id === rawTab)) {
      setTab(rawTab as TabId);
    }
  }, [rawTab, chatId, router]);

  // 1. Adaptive Recommendations & BKT Concept Mastery
  const rec = useAdaptiveRecommendations(chatId);
  const wsLookup = useWorkspaceByConversation(chatId);
  const conceptMastery = useConceptMastery(wsLookup.data?.id);

  // 2. Knowledge Graph (chọn tài liệu + lưu nhiều bản đồ)
  const readyDocs = useReadyDocs(chatId);
  const kg = useKnowledgeGraph(chatId);
  const kgList = useKnowledgeGraphList(chatId);
  const genKg = useGenerateKnowledgeGraph(chatId);
  const delKg = useDeleteKnowledgeGraph(chatId);
  const [kgTopic, setKgTopic] = useState("");
  const [kgDocIds, setKgDocIds] = useState<string[]>([]);
  const [selectedKgId, setSelectedKgId] = useState<string | null>(null);

  useEffect(() => {
    if (readyDocs.length > 0 && kgDocIds.length === 0) {
      setKgDocIds([readyDocs[0].id]);
    }
  }, [readyDocs, kgDocIds.length]);

  const savedGraphs = kgList.data ?? [];
  const activeGraph =
    savedGraphs.find((g) => g.id === selectedKgId) ?? savedGraphs[0] ?? kg.data ?? null;

  // 3. AI Study Planner
  const plan = useStudyPlanner(chatId);
  const genPlan = useGeneratePlan(chatId);
  const togglePlan = useTogglePlanItem(chatId);
  const delPlan = useDeletePlanItem(chatId);
  const delPlanByGoal = useDeletePlanByGoal(chatId);
  const [planGoal, setPlanGoal] = useState("");
  const [planDays, setPlanDays] = useState(7);
  const [planMins, setPlanMins] = useState(45);
  const [selectedPlanGoal, setSelectedPlanGoal] = useState<string | null>(null);

  const planGroups = useMemo(() => {
    const map = new Map<string, NonNullable<typeof plan.data>>();
    for (const item of plan.data ?? []) {
      const g = (item.goal || "Lịch học chung").trim();
      const arr = map.get(g) ?? [];
      arr.push(item);
      map.set(g, arr);
    }
    return Array.from(map.entries()).map(([goal, items]) => ({
      goal,
      items,
      done: items.filter((x) => x.is_completed).length,
    }));
  }, [plan.data]);

  const activePlanGroup =
    planGroups.find((g) => g.goal === selectedPlanGoal) ?? planGroups[0] ?? null;

  // 6. Smart Notes
  const notes = useSmartNotes(chatId);
  const createNote = useCreateNote(chatId);
  const updateNote = useUpdateNote(chatId);
  const deleteNote = useDeleteNote(chatId);
  const noteAI = useNoteAIAssist(chatId);
  const [activeNoteId, setActiveNoteId] = useState<string | null>(null);
  const [noteTitle, setNoteTitle] = useState("");
  const [noteContent, setNoteContent] = useState("");
  const [noteDocIds, setNoteDocIds] = useState<string[]>([]);
  const [noteFocus, setNoteFocus] = useState("");
  const [previewNote, setPreviewNote] = useState(false);
  const noteTextareaRef = useRef<HTMLTextAreaElement>(null);

  useEffect(() => {
    if (readyDocs.length > 0 && noteDocIds.length === 0) {
      setNoteDocIds([readyDocs[0].id]);
    }
  }, [readyDocs, noteDocIds.length]);

  const selectNote = (n: { id: string; title: string; content: string }) => {
    setActiveNoteId(n.id);
    setNoteTitle(n.title);
    setNoteContent(n.content);
  };

  /** Chèn nhanh định dạng kiểu Word/Google Docs để người dùng không cần biết cú pháp kỹ thuật. */
  const applyNoteFormat = (prefix: string, suffix = "", placeholder = "") => {
    const el = noteTextareaRef.current;
    if (!el) {
      setNoteContent((prev) => `${prev}${prev ? "\n" : ""}${prefix}${placeholder}${suffix}`);
      return;
    }
    const start = el.selectionStart ?? noteContent.length;
    const end = el.selectionEnd ?? noteContent.length;
    const selected = noteContent.slice(start, end) || placeholder;
    const next = `${noteContent.slice(0, start)}${prefix}${selected}${suffix}${noteContent.slice(end)}`;
    setNoteContent(next);
    setPreviewNote(false);
    requestAnimationFrame(() => {
      el.focus();
      const cursor = start + prefix.length + selected.length;
      el.setSelectionRange(cursor, cursor);
    });
  };

  return (
    <div className="flex h-full min-h-0">
      <div className="flex-1 overflow-y-auto px-3 sm:px-6 py-4 sm:py-6 min-w-0 animate-fade-in">
        {/* Hero */}
        <div
          className="rounded-3xl px-4 sm:px-6 py-4 sm:py-5 mb-5 flex items-center gap-3.5 sm:gap-4"
          style={{
            background:
              "radial-gradient(360px 200px at 90% 30%, rgba(168,85,247,0.22), transparent 70%), linear-gradient(135deg, rgba(28,27,74,0.75), rgba(13,13,38,0.88))",
            border: "1px solid var(--border-default)",
          }}
        >
          <div
            className="w-11 h-11 sm:w-12 sm:h-12 rounded-2xl flex items-center justify-center flex-shrink-0"
            style={{ background: "rgba(168,85,247,0.18)", border: "1px solid rgba(192,132,252,0.4)" }}
          >
            <Sparkles size={22} color="#c084fc" />
          </div>
          <div className="min-w-0">
            <h1 className="text-xl sm:text-2xl font-bold" style={{ color: "var(--text-primary)" }}>
              Ôn tập thông minh
            </h1>
            <p className="text-xs sm:text-sm mt-0.5" style={{ color: "var(--text-secondary)" }}>
              {TABS.find((t) => t.id === tab)?.desc || "Công cụ hỗ trợ ôn tập thông minh cùng AI"}
            </p>
          </div>
        </div>

        {/* Tabs */}
        <div className="flex gap-2 mb-6 overflow-x-auto pb-1 sm:flex-wrap sm:overflow-visible sm:pb-0">
          {TABS.map((t) => {
            const Icon = t.icon;
            const active = tab === t.id;
            return (
              <button
                key={t.id}
                type="button"
                onClick={() => setTab(t.id)}
                className="inline-flex items-center gap-2 px-3.5 py-2.5 sm:py-2 rounded-xl text-xs font-medium transition-all flex-shrink-0 cursor-pointer"
                style={
                  active
                    ? {
                        background: "linear-gradient(135deg, rgba(109,94,252,0.42), rgba(160,107,255,0.22))",
                        border: "1px solid rgba(160,140,255,0.45)",
                        color: "var(--text-primary)",
                      }
                    : {
                        background: "rgba(13,13,38,0.65)",
                        border: "1px solid var(--border-subtle)",
                        color: "var(--text-secondary)",
                      }
                }
              >
                <Icon size={14} style={{ color: active ? "#c4b5fd" : "#8f86e0" }} />
                {t.label}
              </button>
            );
          })}
        </div>

        {/* ═════════ 1. ADAPTIVE LEARNING ═════════ */}
        {tab === "adaptive" && (
          <div className="space-y-5">
            {!kg.isLoading && !kg.data && (
              <div
                className="flex flex-wrap items-center justify-between gap-3 px-4 py-3 rounded-xl text-xs"
                style={{
                  background: "rgba(139, 92, 246, 0.12)",
                  border: "1px solid rgba(139, 92, 246, 0.28)",
                  color: "var(--text-primary)",
                }}
              >
                <span className="flex items-center gap-2">
                  <Network size={14} style={{ color: "#c4b5fd" }} />
                  Vẽ Bản đồ kiến thức để xem toàn cảnh các khái niệm và theo dõi phần nào bạn đã nắm vững
                </span>
                <button
                  type="button"
                  onClick={() => setTab("graph")}
                  className="px-3 py-1 rounded-lg font-semibold cursor-pointer"
                  style={{ background: "rgba(139, 92, 246, 0.25)", color: "#e9d5ff" }}
                >
                  Vẽ ngay →
                </button>
              </div>
            )}
            {rec.isLoading ? (
              <Loader2 size={20} className="animate-spin" style={{ color: "#c4b5fd" }} />
            ) : rec.data ? (
              <>
                <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
                  <div className="card-night p-5">
                    <p className="text-xs" style={{ color: "var(--text-secondary)" }}>
                      Đánh giá mức độ nắm vững
                    </p>
                    <p className="text-lg font-bold mt-1" style={{ color: "#c4b5fd" }}>
                      {rec.data.mastery_level}
                    </p>
                  </div>
                  <div className="card-night p-5">
                    <p className="text-xs" style={{ color: "var(--text-secondary)" }}>
                      Điểm Quiz trung bình
                    </p>
                    <p className="text-2xl font-bold mt-1" style={{ color: "#4ade80" }}>
                      {rec.data.avg_quiz_score !== null ? `${rec.data.avg_quiz_score}%` : "Chưa thi"}
                    </p>
                  </div>
                  <div className="card-night p-5">
                    <p className="text-xs" style={{ color: "var(--text-secondary)" }}>
                      Độ khó đề xuất tự động
                    </p>
                    <p className="text-xl font-bold mt-1 uppercase" style={{ color: "#fbbf24" }}>
                      {rec.data.recommended_difficulty === "easy"
                        ? "Dễ (Củng cố)"
                        : rec.data.recommended_difficulty === "hard"
                          ? "Khó (Nâng cao)"
                          : "Trung bình"}
                    </p>
                  </div>
                </div>

                <div className="card-night p-5 space-y-3">
                  <h2 className="text-sm font-bold" style={{ color: "var(--text-primary)" }}>
                    Gợi ý nên học gì tiếp theo
                  </h2>
                  {rec.data.actions.map((a, idx) => (
                    <Link
                      key={idx}
                      href={a.url}
                      className="flex items-center justify-between gap-3 p-4 rounded-xl hover:brightness-115 transition"
                      style={{ background: "rgba(13,13,38,0.65)", border: "1px solid var(--border-default)" }}
                    >
                      <div>
                        <p className="text-sm font-semibold" style={{ color: "var(--text-primary)" }}>
                          {a.title}
                        </p>
                        <p className="text-xs mt-0.5" style={{ color: "var(--text-secondary)" }}>
                          {a.reason}
                        </p>
                      </div>
                      <ArrowRight size={16} color="#c4b5fd" />
                    </Link>
                  ))}
                </div>

                {rec.data.weak_concepts.length > 0 && (
                  <div className="card-night p-5 space-y-2.5">
                    <h2 className="text-sm font-bold" style={{ color: "#fbbf24" }}>
                      Những phần bạn còn chưa vững (nhấn vào để hỏi AI giảng lại ngay)
                    </h2>
                    <div className="flex flex-wrap gap-2">
                      {rec.data.weak_concepts.map((c) => (
                        <Link
                          key={c.id}
                          href={`/chat/${chatId}?prompt=${encodeURIComponent(
                            `Hãy giảng lại thật dễ hiểu và cho ví dụ minh họa về khái niệm "${c.front}" mà tôi đang chưa vững.`
                          )}`}
                          title="Bấm để mở khung chat với câu hỏi sẵn về khái niệm này"
                          className="px-3 py-1.5 rounded-full text-xs hover:brightness-125 transition"
                          style={{
                            background: "rgba(245,158,11,0.14)",
                            border: "1px solid rgba(245,158,11,0.35)",
                            color: "var(--text-primary)",
                          }}
                        >
                          {c.front} · Cần ôn thêm → Hỏi AI
                        </Link>
                      ))}
                    </div>
                  </div>
                )}
              </>
            ) : null}
          </div>
        )}

        {/* ═════════ 2. BẢN ĐỒ KIẾN THỨC ═════════ */}
        {tab === "graph" && (
          <div className="space-y-5">
            <div className="card-night p-5 space-y-4">
              <div>
                <h2 className="text-base font-bold" style={{ color: "var(--text-primary)" }}>
                  Bản đồ kiến thức — Chọn tài liệu để vẽ bản đồ riêng, gọn gàng &amp; dễ hiểu
                </h2>
                <p className="text-xs mt-1" style={{ color: "var(--text-secondary)" }}>
                  Chọn 1 hoặc vài tài liệu bạn muốn tổng hợp để bản đồ không bị quá dày. Mỗi lần vẽ sẽ được lưu thành 1 bản đồ riêng để bạn mở lại bất cứ lúc nào.
                </p>
              </div>

              {/* Chọn tài liệu nguồn cho Bản đồ kiến thức */}
              {readyDocs.length > 0 && (
                <div className="space-y-2">
                  <div className="flex items-center justify-between gap-2">
                    <span className="text-xs font-semibold" style={{ color: "#c4b5fd" }}>
                      Chọn tài liệu để vẽ bản đồ ({kgDocIds.length}/{readyDocs.length})
                    </span>
                    <button
                      type="button"
                      onClick={() =>
                        setKgDocIds(kgDocIds.length === readyDocs.length ? [readyDocs[0].id] : readyDocs.map((d) => d.id))
                      }
                      className="text-[11px] font-medium hover:underline cursor-pointer"
                      style={{ color: "#93c5fd" }}
                    >
                      {kgDocIds.length === readyDocs.length ? "Chỉ chọn 1 tài liệu đầu" : "Chọn tất cả"}
                    </button>
                  </div>
                  <div className="flex flex-wrap gap-2">
                    {readyDocs.map((d) => {
                      const checked = kgDocIds.includes(d.id);
                      return (
                        <label
                          key={d.id}
                          className="inline-flex items-center gap-2 px-3 py-1.5 rounded-xl text-xs cursor-pointer transition"
                          style={{
                            background: checked ? "rgba(109,94,252,0.22)" : "rgba(13,13,38,0.65)",
                            border: checked ? "1px solid rgba(167,139,250,0.55)" : "1px solid var(--border-subtle)",
                            color: checked ? "var(--text-primary)" : "var(--text-secondary)",
                          }}
                        >
                          <input
                            type="checkbox"
                            checked={checked}
                            onChange={() =>
                              setKgDocIds((prev) =>
                                prev.includes(d.id) ? prev.filter((id) => id !== d.id) : [...prev, d.id]
                              )
                            }
                            className="accent-purple-500"
                          />
                          <span className="truncate max-w-[220px]" title={d.title}>
                            {d.title}
                          </span>
                        </label>
                      );
                    })}
                  </div>
                </div>
              )}

              <div className="flex flex-wrap items-center gap-3">
                <input
                  value={kgTopic}
                  onChange={(e) => setKgTopic(e.target.value)}
                  placeholder="Chủ đề muốn tập trung (tùy chọn — bỏ trống để vẽ toàn bộ tài liệu đã chọn)..."
                  className="flex-1 min-w-[220px] px-3.5 py-2.5 rounded-xl text-sm focus:outline-none"
                  style={inputStyle}
                />
                <button
                  type="button"
                  disabled={genKg.isPending || (readyDocs.length > 0 && kgDocIds.length === 0 && !kgTopic.trim())}
                  onClick={() =>
                    genKg.mutate(
                      {
                        topic: kgTopic.trim() || undefined,
                        documentIds: kgDocIds,
                        forceRegenerate: true,
                      },
                      {
                        onSuccess: (created) => {
                          if (created?.id) setSelectedKgId(created.id);
                          setKgTopic("");
                        },
                      }
                    )
                  }
                  className="inline-flex items-center gap-2 px-5 py-2.5 rounded-xl text-sm font-semibold text-white disabled:opacity-50 cursor-pointer"
                  style={{ background: "linear-gradient(135deg, var(--accent-from), var(--accent-to))" }}
                >
                  {genKg.isPending ? <Loader2 size={15} className="animate-spin" /> : <Network size={15} />}
                  {genKg.isPending ? "Đang vẽ bản đồ..." : "Tạo Bản đồ kiến thức mới"}
                </button>
              </div>
            </div>

            {/* Danh sách các Bản đồ kiến thức đã lưu để chuyển đổi xem lại */}
            {savedGraphs.length > 0 && (
              <div className="card-night p-4 space-y-2.5">
                <p className="text-xs font-semibold" style={{ color: "#c4b5fd" }}>
                  Các Bản đồ kiến thức đã lưu ({savedGraphs.length}) — bấm để xem lại:
                </p>
                <div className="flex flex-wrap gap-2">
                  {savedGraphs.map((g) => {
                    const isCur = activeGraph?.id === g.id;
                    return (
                      <div
                        key={g.id}
                        className="inline-flex items-center gap-1.5 rounded-xl pl-3 pr-1.5 py-1.5 text-xs transition"
                        style={
                          isCur
                            ? {
                                background: "rgba(109,94,252,0.28)",
                                border: "1px solid rgba(167,139,250,0.6)",
                                color: "var(--text-primary)",
                              }
                            : {
                                background: "rgba(13,13,38,0.65)",
                                border: "1px solid var(--border-subtle)",
                                color: "var(--text-secondary)",
                              }
                        }
                      >
                        <button
                          type="button"
                          onClick={() => setSelectedKgId(g.id)}
                          className="font-semibold truncate max-w-[240px] cursor-pointer text-left"
                          title={g.title}
                        >
                          {g.title}
                        </button>
                        <button
                          type="button"
                          onClick={() => {
                            delKg.mutate(g.id);
                            if (selectedKgId === g.id) setSelectedKgId(null);
                          }}
                          title="Xóa bản đồ này"
                          className="p-1 rounded-md hover:bg-red-500/20 cursor-pointer"
                          style={{ color: "#fca5a5" }}
                        >
                          <Trash2 size={12} />
                        </button>
                      </div>
                    );
                  })}
                </div>
              </div>
            )}

            {activeGraph ? (
              <KnowledgeGraphViewer
                graph={activeGraph}
                chatId={chatId}
                weakConcepts={rec.data?.weak_concepts ?? []}
                conceptMastery={conceptMastery.data?.items ?? []}
                bktDisclaimer={conceptMastery.data?.disclaimer}
              />
            ) : (
              <div className="card-night p-10 text-center">
                <Network size={30} className="mx-auto mb-2" color="#c4b5fd" />
                <p className="text-sm" style={{ color: "var(--text-secondary)" }}>
                  Chưa có bản đồ kiến thức nào. Chọn tài liệu ở trên rồi nhấn &quot;Tạo Bản đồ kiến thức mới&quot; để AI vẽ giúp bạn.
                </p>
              </div>
            )}
          </div>
        )}

        {/* ═════════ 3. AI STUDY PLANNER ═════════ */}
        {tab === "planner" && (
          <div className="space-y-5">
            <div className="card-night p-5 space-y-4">
              <div>
                <h2 className="text-base font-bold" style={{ color: "var(--text-primary)" }}>
                  Lập lịch học AI — Tự chia thời khóa biểu ôn tập từng ngày
                </h2>
                <p className="text-xs mt-1" style={{ color: "var(--text-secondary)" }}>
                  Nhập mục tiêu cần ôn, số ngày học và thời lượng mỗi ngày — AI sẽ tự chia lịch từng ngày và <strong>tự động tích hợp chung vào Mục tiêu học tập &amp; Lịch học</strong> ở Trung tâm học tập.
                </p>
              </div>
              <div className="grid grid-cols-1 md:grid-cols-4 gap-4">
                <label className="md:col-span-2 block space-y-1.5">
                  <span className="block text-xs font-semibold" style={{ color: "var(--text-secondary)" }}>
                    Mục tiêu ôn tập
                  </span>
                  <input
                    value={planGoal}
                    onChange={(e) => setPlanGoal(e.target.value)}
                    placeholder="VD: Ôn thi cuối kỳ trong 7 ngày, nắm chắc các chương trọng tâm"
                    className="w-full px-3.5 py-2.5 rounded-xl text-sm focus:outline-none"
                    style={inputStyle}
                  />
                </label>
                <label className="block space-y-1.5">
                  <span className="block text-xs font-semibold" style={{ color: "var(--text-secondary)" }}>
                    Số ngày học (1–30 ngày)
                  </span>
                  <input
                    type="number"
                    min={1}
                    max={30}
                    value={planDays}
                    onChange={(e) => setPlanDays(Math.min(30, Math.max(1, Number(e.target.value) || 7)))}
                    className="w-full px-3.5 py-2.5 rounded-xl text-sm focus:outline-none"
                    style={inputStyle}
                  />
                  <span className="block text-[11px]" style={{ color: "var(--text-muted)" }}>
                    Tổng số ngày muốn chia lịch
                  </span>
                </label>
                <label className="block space-y-1.5">
                  <span className="block text-xs font-semibold" style={{ color: "var(--text-secondary)" }}>
                    Thời lượng mỗi ngày (phút)
                  </span>
                  <input
                    type="number"
                    min={15}
                    max={360}
                    value={planMins}
                    onChange={(e) => setPlanMins(Math.min(360, Math.max(15, Number(e.target.value) || 45)))}
                    className="w-full px-3.5 py-2.5 rounded-xl text-sm focus:outline-none"
                    style={inputStyle}
                  />
                  <span className="block text-[11px]" style={{ color: "var(--text-muted)" }}>
                    Số phút học mỗi ngày (15–360)
                  </span>
                </label>
              </div>
              <div className="flex flex-wrap items-center justify-between gap-3">
                <button
                  type="button"
                  disabled={planGoal.trim().length < 3 || genPlan.isPending}
                  onClick={() => {
                    const goalText = planGoal.trim();
                    genPlan.mutate(
                      { goal: goalText, days: planDays, minutes_per_day: planMins },
                      {
                        onSuccess: () => {
                          setSelectedPlanGoal(goalText.slice(0, 70));
                          setPlanGoal("");
                        },
                      }
                    );
                  }}
                  className="inline-flex items-center gap-2 px-5 py-2.5 rounded-xl text-sm font-semibold text-white disabled:opacity-50 cursor-pointer"
                  style={{ background: "linear-gradient(135deg, var(--accent-from), var(--accent-to))" }}
                >
                  {genPlan.isPending ? <Loader2 size={15} className="animate-spin" /> : <CalendarClock size={15} />}
                  {genPlan.isPending ? "AI đang xếp lịch..." : "Lập lịch học AI"}
                </button>
                <Link
                  href="/workspace?tab=calendar"
                  className="inline-flex items-center gap-1.5 text-xs font-semibold px-3.5 py-2 rounded-xl hover:bg-white/5 transition"
                  style={{ color: "#38bdf8", border: "1px solid rgba(56, 189, 248, 0.35)" }}
                >
                  Xem đồng bộ trên Lịch Trung tâm học tập
                  <ArrowRight size={13} />
                </Link>
              </div>
            </div>

            {/* Gom nhóm lịch theo từng Mục tiêu riêng biệt để không bị chồng chéo */}
            {planGroups.length > 0 && (
              <div className="space-y-4">
                <div className="flex flex-wrap items-center gap-2">
                  {planGroups.map((g) => {
                    const isSelected = activePlanGroup?.goal === g.goal;
                    return (
                      <button
                        key={g.goal}
                        type="button"
                        onClick={() => setSelectedPlanGoal(g.goal)}
                        className="inline-flex items-center gap-2 px-3.5 py-2 rounded-xl text-xs font-semibold transition cursor-pointer"
                        style={
                          isSelected
                            ? {
                                background: "rgba(56, 189, 248, 0.18)",
                                border: "1px solid rgba(56, 189, 248, 0.55)",
                                color: "#e0f2fe",
                              }
                            : {
                                background: "rgba(13,13,38,0.65)",
                                border: "1px solid var(--border-subtle)",
                                color: "var(--text-secondary)",
                              }
                        }
                      >
                        <span className="truncate max-w-[220px]">{g.goal}</span>
                        <span
                          className="px-1.5 py-0.5 rounded-md text-[10px]"
                          style={{ background: "rgba(255,255,255,0.08)" }}
                        >
                          {g.done}/{g.items.length}
                        </span>
                      </button>
                    );
                  })}
                </div>

                {activePlanGroup && (
                  <div className="space-y-2.5">
                    <div className="flex flex-wrap items-center justify-between gap-2 px-1">
                      <div>
                        <p className="text-xs font-semibold" style={{ color: "#bae6fd" }}>
                          Mục tiêu: {activePlanGroup.goal} ({activePlanGroup.done}/{activePlanGroup.items.length} buổi hoàn thành)
                        </p>
                        <p className="text-[11px] mt-0.5" style={{ color: "var(--text-muted)" }}>
                          Mẹo: Bấm vòng tròn bên trái để đánh dấu đã học xong, hoặc bấm vào tên buổi học để mở khung chat hỏi AI giảng bài ngay.
                        </p>
                      </div>
                      <button
                        type="button"
                        disabled={delPlanByGoal.isPending}
                        onClick={() => delPlanByGoal.mutate(activePlanGroup.goal)}
                        className="inline-flex items-center gap-1 text-xs px-2.5 py-1 rounded-lg hover:bg-red-500/20 transition cursor-pointer"
                        style={{ color: "#fca5a5" }}
                      >
                        <Trash2 size={12} />
                        Xóa toàn bộ lịch mục tiêu này
                      </button>
                    </div>
                    {activePlanGroup.items.map((item) => {
                      const askPrompt = `Hãy giảng giải chi tiết và hướng dẫn tôi học phần "${item.topic}" (thuộc mục tiêu: ${activePlanGroup.goal}, thời lượng dự kiến ${item.duration_minutes} phút) kèm ví dụ minh họa và câu hỏi tự kiểm tra.`;
                      return (
                        <div
                          key={item.id}
                          className="card-night px-4 py-3.5 flex items-center justify-between gap-3 transition hover:border-purple-400/50"
                        >
                          <button
                            type="button"
                            onClick={() => togglePlan.mutate(item.id)}
                            title={item.is_completed ? "Đánh dấu chưa hoàn thành" : "Đánh dấu đã hoàn thành"}
                            className="p-1 rounded-lg hover:bg-white/10 transition flex-shrink-0 cursor-pointer"
                          >
                            {item.is_completed ? (
                              <CheckCircle2 size={18} color="#4ade80" />
                            ) : (
                              <Circle size={18} color="#8f86e0" />
                            )}
                          </button>
                          <button
                            type="button"
                            onClick={() =>
                              router.push(`/chat/${chatId}?prompt=${encodeURIComponent(askPrompt)}`)
                            }
                            title="Nhấn để mở trò chuyện AI với câu hỏi sẵn về buổi học này"
                            className="flex-1 min-w-0 text-left group cursor-pointer"
                          >
                            <p
                              className={`text-sm font-semibold truncate group-hover:underline ${item.is_completed ? "line-through opacity-60" : ""}`}
                              style={{ color: "var(--text-primary)" }}
                            >
                              {item.topic}
                            </p>
                            <p className="text-xs mt-0.5 flex flex-wrap items-center gap-x-2 gap-y-0.5" style={{ color: "var(--text-secondary)" }}>
                              <span>{item.scheduled_date} · {item.time_slot} · {item.duration_minutes} phút</span>
                              <span className="inline-flex items-center gap-1 font-medium" style={{ color: "#c4b5fd" }}>
                                Hỏi AI <ArrowRight size={11} />
                              </span>
                            </p>
                          </button>
                          <button
                            type="button"
                            onClick={() => delPlan.mutate(item.id)}
                            title="Xóa buổi học này"
                            className="p-1.5 rounded-lg hover:bg-red-500/20 cursor-pointer flex-shrink-0"
                            style={{ color: "var(--error)" }}
                          >
                            <Trash2 size={14} />
                          </button>
                        </div>
                      );
                    })}
                  </div>
                )}
              </div>
            )}
          </div>
        )}

        {/* ═════════ 6. SMART NOTES ═════════ */}
        {tab === "notes" && (
          <div className="grid grid-cols-1 lg:grid-cols-3 gap-5">
            <div className="card-night p-4 space-y-3">
              <div className="flex items-center justify-between">
                <p className="text-xs font-semibold uppercase tracking-widest" style={{ color: "#c4b5fd" }}>
                  Ghi chú ({notes.data?.length ?? 0})
                </p>
                <button
                  type="button"
                  onClick={() =>
                    createNote.mutate(
                      { title: "Ghi chú mới", content: "" },
                      { onSuccess: (n) => selectNote(n) }
                    )
                  }
                  className="inline-flex items-center gap-1 px-2.5 py-1 rounded-lg text-xs font-semibold text-white"
                  style={{ background: "linear-gradient(135deg, var(--accent-from), var(--accent-to))" }}
                >
                  <Plus size={13} />
                  Mới
                </button>
              </div>
              <div className="space-y-1.5 max-h-[420px] overflow-y-auto">
                {(notes.data ?? []).map((n) => (
                  <div
                    key={n.id}
                    onClick={() => selectNote(n)}
                    className="flex items-center justify-between gap-2 px-3 py-2.5 rounded-xl cursor-pointer hover:bg-white/5"
                    style={{
                      background: activeNoteId === n.id ? "rgba(109,94,252,0.22)" : "transparent",
                      border:
                        activeNoteId === n.id
                          ? "1px solid rgba(160,140,255,0.4)"
                          : "1px solid transparent",
                    }}
                  >
                    <span className="text-sm font-medium truncate" style={{ color: "var(--text-primary)" }}>
                      {n.title}
                    </span>
                    <button
                      type="button"
                      onClick={(e) => {
                        e.stopPropagation();
                        deleteNote.mutate(n.id);
                        if (activeNoteId === n.id) setActiveNoteId(null);
                      }}
                      className="p-1 rounded hover:bg-red-500/20"
                      style={{ color: "var(--error)" }}
                    >
                      <Trash2 size={13} />
                    </button>
                  </div>
                ))}
              </div>
            </div>

            <div className="lg:col-span-2 card-night p-5 space-y-3">
              {activeNoteId ? (
                <>
                  <div className="flex flex-wrap items-center gap-2">
                    <input
                      value={noteTitle}
                      onChange={(e) => setNoteTitle(e.target.value)}
                      className="flex-1 px-3 py-2 rounded-xl text-base font-bold focus:outline-none"
                      style={inputStyle}
                    />
                    <button
                      type="button"
                      onClick={() => setPreviewNote((v) => !v)}
                      className="inline-flex items-center gap-1.5 px-3 py-2 rounded-xl text-xs font-medium cursor-pointer"
                      style={inputStyle}
                    >
                      <Eye size={13} />
                      {previewNote ? "Quay lại viết" : "Xem bản đẹp"}
                    </button>
                    <button
                      type="button"
                      onClick={() => updateNote.mutate({ id: activeNoteId, title: noteTitle, content: noteContent })}
                      className="inline-flex items-center gap-1 px-3.5 py-2 rounded-xl text-xs font-semibold text-white cursor-pointer"
                      style={{ background: "linear-gradient(135deg, var(--accent-from), var(--accent-to))" }}
                    >
                      <Save size={13} />
                      Lưu
                    </button>
                  </div>

                  {/* Thanh định dạng nhanh giống Word (người dùng không cần biết cú pháp kỹ thuật) */}
                  {!previewNote && (
                    <div
                      className="flex flex-wrap items-center gap-1 px-2 py-1.5 rounded-xl"
                      style={{ background: "rgba(13,13,38,0.65)", border: "1px solid var(--border-subtle)" }}
                    >
                      <span className="text-[11px] px-1.5 mr-1" style={{ color: "var(--text-muted)" }}>
                        Định dạng nhanh:
                      </span>
                      <button
                        type="button"
                        title="In đậm chữ đang chọn"
                        onClick={() => applyNoteFormat("**", "**", "chữ in đậm")}
                        className="inline-flex items-center gap-1 px-2 py-1 rounded-lg text-xs hover:bg-white/10 transition cursor-pointer"
                        style={{ color: "var(--text-primary)" }}
                      >
                        <Bold size={13} /> Đậm
                      </button>
                      <button
                        type="button"
                        title="In nghiêng chữ đang chọn"
                        onClick={() => applyNoteFormat("*", "*", "chữ in nghiêng")}
                        className="inline-flex items-center gap-1 px-2 py-1 rounded-lg text-xs hover:bg-white/10 transition cursor-pointer"
                        style={{ color: "var(--text-primary)" }}
                      >
                        <Italic size={13} /> Nghiêng
                      </button>
                      <button
                        type="button"
                        title="Thêm tiêu đề mục"
                        onClick={() => applyNoteFormat("\n## ", "", "Tiêu đề mục")}
                        className="inline-flex items-center gap-1 px-2 py-1 rounded-lg text-xs hover:bg-white/10 transition cursor-pointer"
                        style={{ color: "var(--text-primary)" }}
                      >
                        <Heading2 size={13} /> Tiêu đề
                      </button>
                      <button
                        type="button"
                        title="Thêm gạch đầu dòng"
                        onClick={() => applyNoteFormat("\n- ", "", "Ý chính cần nhớ")}
                        className="inline-flex items-center gap-1 px-2 py-1 rounded-lg text-xs hover:bg-white/10 transition cursor-pointer"
                        style={{ color: "var(--text-primary)" }}
                      >
                        <List size={13} /> Gạch đầu dòng
                      </button>
                      <button
                        type="button"
                        title="Thêm ô việc cần ôn"
                        onClick={() => applyNoteFormat("\n- [ ] ", "", "Phần cần ôn lại")}
                        className="inline-flex items-center gap-1 px-2 py-1 rounded-lg text-xs hover:bg-white/10 transition cursor-pointer"
                        style={{ color: "var(--text-primary)" }}
                      >
                        <CheckSquare size={13} /> Việc cần làm
                      </button>
                    </div>
                  )}

                  {/* Chọn tài liệu nguồn & yêu cầu cụ thể cho AI Ghi chú */}
                  <div
                    className="p-3 rounded-xl space-y-2.5"
                    style={{ background: "rgba(13,13,38,0.55)", border: "1px solid var(--border-subtle)" }}
                  >
                    {readyDocs.length > 0 && (
                      <div className="space-y-1.5">
                        <div className="flex items-center justify-between gap-2">
                          <span className="text-[11px] font-semibold" style={{ color: "#c4b5fd" }}>
                            Tài liệu AI sẽ dựa vào ({noteDocIds.length}/{readyDocs.length}):
                          </span>
                          {readyDocs.length > 1 && (
                            <button
                              type="button"
                              onClick={() =>
                                setNoteDocIds(
                                  noteDocIds.length === readyDocs.length ? [readyDocs[0].id] : readyDocs.map((d) => d.id)
                                )
                              }
                              className="text-[11px] hover:underline cursor-pointer"
                              style={{ color: "#93c5fd" }}
                            >
                              {noteDocIds.length === readyDocs.length ? "Chỉ chọn 1 tài liệu" : "Chọn tất cả"}
                            </button>
                          )}
                        </div>
                        <div className="flex flex-wrap gap-1.5">
                          {readyDocs.map((d) => {
                            const checked = noteDocIds.includes(d.id);
                            return (
                              <label
                                key={d.id}
                                className="inline-flex items-center gap-1.5 px-2.5 py-1 rounded-lg text-[11px] cursor-pointer transition"
                                style={{
                                  background: checked ? "rgba(52, 211, 153, 0.16)" : "rgba(255,255,255,0.03)",
                                  border: checked
                                    ? "1px solid rgba(52, 211, 153, 0.45)"
                                    : "1px solid var(--border-subtle)",
                                  color: checked ? "#a7f3d0" : "var(--text-secondary)",
                                }}
                              >
                                <input
                                  type="checkbox"
                                  checked={checked}
                                  onChange={() =>
                                    setNoteDocIds((prev) =>
                                      prev.includes(d.id) ? prev.filter((id) => id !== d.id) : [...prev, d.id]
                                    )
                                  }
                                  className="accent-emerald-500"
                                />
                                <span className="truncate max-w-[200px]" title={d.title}>
                                  {d.title}
                                </span>
                              </label>
                            );
                          })}
                        </div>
                      </div>
                    )}

                    <input
                      value={noteFocus}
                      onChange={(e) => setNoteFocus(e.target.value)}
                      placeholder="Muốn AI ghi chú về phần nào? (VD: Tóm tắt công thức chương 2, So sánh 2 thuật toán... — để trống để tổng hợp toàn bộ)"
                      className="w-full px-3 py-2 rounded-lg text-xs focus:outline-none"
                      style={inputStyle}
                    />

                    {/* 3 chức năng AI gọn gàng, rõ ràng, không trùng lặp */}
                    <div className="flex flex-wrap gap-2">
                      {(
                        [
                          { action: "compose_from_docs", label: "AI Soạn / Bổ sung từ tài liệu đã chọn", icon: Sparkles },
                          { action: "condense_and_polish", label: "AI Tóm gọn & Trình bày đẹp", icon: Wand2 },
                          { action: "flashcards", label: "Tạo Flashcards từ ghi chú này", icon: Layers },
                        ] as const
                      ).map((btn) => {
                        const Icon = btn.icon;
                        return (
                          <button
                            key={btn.action}
                            type="button"
                            disabled={noteAI.isPending}
                            onClick={() =>
                              noteAI.mutate(
                                {
                                  id: activeNoteId,
                                  action: btn.action,
                                  title: noteTitle,
                                  content: noteContent,
                                  workspace_id: wsLookup.data?.id ?? null,
                                  document_ids: noteDocIds,
                                  instruction: noteFocus,
                                },
                                {
                                  onSuccess: (res: any) => {
                                    if (res.content) setNoteContent(res.content);
                                  },
                                }
                              )
                            }
                            className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg text-xs font-medium hover:brightness-125 transition cursor-pointer disabled:opacity-60"
                            style={{
                              background:
                                btn.action === "compose_from_docs"
                                  ? "rgba(52, 211, 153, 0.16)"
                                  : "rgba(109,94,252,0.16)",
                              border:
                                btn.action === "compose_from_docs"
                                  ? "1px solid rgba(52, 211, 153, 0.38)"
                                  : "1px solid rgba(160,140,255,0.32)",
                              color: btn.action === "compose_from_docs" ? "#6ee7b7" : "#c4b5fd",
                            }}
                          >
                            {noteAI.isPending ? <Loader2 size={12} className="animate-spin" /> : <Icon size={12} />}
                            {btn.label}
                          </button>
                        );
                      })}
                    </div>
                  </div>

                  {previewNote ? (
                    <div
                      className="min-h-[300px] p-4 rounded-xl text-sm"
                      style={{ background: "rgba(13,13,38,0.6)", border: "1px solid var(--border-subtle)" }}
                    >
                      <Markdown content={noteContent || "_Ghi chú đang trống — bấm \"Quay lại viết\" hoặc nhờ AI tự viết giúp bạn._"} />
                    </div>
                  ) : (
                    <textarea
                      ref={noteTextareaRef}
                      rows={12}
                      value={noteContent}
                      onChange={(e) => setNoteContent(e.target.value)}
                      placeholder="Ghi lại ý chính, công thức hoặc những chỗ cần nhớ bằng tiếng Việt bình thường... Bạn có thể dùng thanh Định dạng nhanh ở trên hoặc bấm các nút AI để tóm gọn và trình bày đẹp giúp."
                      className="w-full px-4 py-3 rounded-xl text-sm leading-relaxed focus:outline-none"
                      style={inputStyle}
                    />
                  )}
                </>
              ) : (
                <div className="py-16 text-center space-y-3">
                  <FilePenLine size={28} className="mx-auto" color="#c4b5fd" />
                  <p className="text-sm" style={{ color: "var(--text-secondary)" }}>
                    Chọn một ghi chú bên trái hoặc tạo mới để bắt đầu ghi chép — AI có thể tự viết bản tóm tắt từ tài liệu giúp bạn chỉ với 1 lần bấm.
                  </p>
                  <button
                    type="button"
                    onClick={() =>
                      createNote.mutate(
                        { title: "Ghi chú mới", content: "" },
                        { onSuccess: (n) => selectNote(n) }
                      )
                    }
                    className="inline-flex items-center gap-1.5 px-4 py-2 rounded-xl text-xs font-semibold text-white cursor-pointer"
                    style={{ background: "linear-gradient(135deg, var(--accent-from), var(--accent-to))" }}
                  >
                    <Plus size={14} /> Tạo ghi chú mới ngay
                  </button>
                </div>
              )}
            </div>
          </div>
        )}
      </div>

      <RightPanel />
    </div>
  );
}
