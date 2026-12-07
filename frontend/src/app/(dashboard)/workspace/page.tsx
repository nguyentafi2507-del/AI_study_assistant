"use client";

import { Suspense, useEffect, useRef, useState } from "react";
import Link from "next/link";
import { useSearchParams } from "next/navigation";
import {
  Bookmark,
  Brain,
  Calendar as CalendarIcon,
  ChevronLeft,
  ChevronRight,
  DatabaseBackup,
  Download,
  Globe,
  Loader2,
  Plus,
  RotateCcw,
  Save,
  Sparkles,
  Star,
  Target,
  Trash2,
  Upload,
} from "lucide-react";
import toast from "react-hot-toast";
import { Sidebar } from "@/components/layout/Sidebar";
import { GlobalSearchButton, NotificationBell } from "@/components/layout/GlobalUtilities";
import { UserAvatarButton } from "@/components/layout/UserAvatarButton";
import { Markdown } from "@/components/study/Markdown";
import {
  useAgentEvaluations,
  useBookmarks,
  useCreateGoal,
  useDeleteBookmark,
  useDeleteGoal,
  usePurgeTrash,
  useRestoreTrash,
  useStudyCalendar,
  useStudyGoals,
  useTrash,
  useUpdateMemory,
  useUserMemory,
} from "@/hooks/useWorkspace";
import api from "@/lib/api";
import { downloadExportFile } from "@/lib/exportFile";

type TabId = "calendar" | "goals" | "bookmarks" | "memory" | "trash" | "backup";

const TABS: { id: TabId; label: string; icon: typeof CalendarIcon }[] = [
  { id: "calendar", label: "Lịch học", icon: CalendarIcon },
  { id: "goals", label: "Mục tiêu", icon: Target },
  { id: "bookmarks", label: "Đánh dấu", icon: Bookmark },
  { id: "memory", label: "Bộ nhớ AI & Ngôn ngữ", icon: Brain },
  { id: "trash", label: "Thùng rác", icon: Trash2 },
  { id: "backup", label: "Sao lưu", icon: DatabaseBackup },
];

const inputStyle = {
  background: "var(--bg-elevated)",
  border: "1px solid var(--border-default)",
  color: "var(--text-primary)",
};

const TRASH_TYPE_LABEL: Record<string, string> = {
  document: "Tài liệu",
  quiz: "Quiz",
  flashcards: "Flashcards",
  learning_path: "Lộ trình học",
};

function WorkspaceContent() {
  const params = useSearchParams();
  const initialTab = (params.get("tab") as TabId) || "calendar";
  const [tab, setTab] = useState<TabId>(TABS.some((t) => t.id === initialTab) ? initialTab : "calendar");

  useEffect(() => {
    const t = params.get("tab") as TabId | null;
    if (t && TABS.some((item) => item.id === t)) {
      setTab(t);
    }
  }, [params]);

  // Calendar state
  const now = new Date();
  const [year, setYear] = useState(now.getFullYear());
  const [month, setMonth] = useState(now.getMonth() + 1);
  const calendar = useStudyCalendar(year, month);

  // Goals state
  const goals = useStudyGoals();
  const createGoal = useCreateGoal();
  const deleteGoal = useDeleteGoal();
  const [goalTitle, setGoalTitle] = useState("");
  const [goalPeriod, setGoalPeriod] = useState<"daily" | "weekly" | "monthly">("daily");
  const [goalMins, setGoalMins] = useState(30);

  // Bookmarks state
  const bookmarks = useBookmarks();
  const deleteBookmark = useDeleteBookmark();

  // Memory & Multi-language & Evaluations
  const memory = useUserMemory();
  const updateMemory = useUpdateMemory();
  const evaluations = useAgentEvaluations();
  const [memGoal, setMemGoal] = useState("");
  const [memLevel, setMemLevel] = useState<"beginner" | "intermediate" | "advanced">("intermediate");
  const [memStyle, setMemStyle] = useState("step_by_step");
  const [memLang, setMemLang] = useState<"vi" | "en" | "ja" | "ko" | "zh">("vi");
  const [memInterests, setMemInterests] = useState("");
  const [memNotes, setMemNotes] = useState("");

  useEffect(() => {
    if (!memory.data) return;
    setMemGoal(memory.data.learning_goal || "");
    setMemLevel(memory.data.level || "intermediate");
    setMemStyle(memory.data.learning_style || "step_by_step");
    setMemLang(memory.data.preferred_language || "vi");
    setMemInterests((memory.data.interests || []).join(", "));
    setMemNotes(memory.data.notes || "");
  }, [memory.data]);

  // Trash
  const trash = useTrash();
  const restoreTrash = useRestoreTrash();
  const purgeTrash = usePurgeTrash();

  // Backup/Restore
  const fileRef = useRef<HTMLInputElement>(null);
  const [restoring, setRestoring] = useState(false);

  const handleRestoreFile = async (file: File) => {
    setRestoring(true);
    try {
      const text = await file.text();
      const parsed = JSON.parse(text);
      const res = await api.post("/workspace/restore", {
        memory: parsed.memory ?? null,
        goals: parsed.goals ?? [],
        bookmarks: parsed.bookmarks ?? [],
      });
      toast.success(
        `Đã khôi phục ${res.data.restored_goals} mục tiêu & ${res.data.restored_bookmarks} đánh dấu!`
      );
      goals.refetch();
      bookmarks.refetch();
      memory.refetch();
    } catch {
      toast.error("File sao lưu không hợp lệ hoặc bị lỗi.");
    } finally {
      setRestoring(false);
    }
  };

  // Build calendar grid
  const firstWeekday = new Date(year, month - 1, 1).getDay(); // 0=CN
  const daysInMonth = new Date(year, month, 0).getDate();
  const leadingBlanks = (firstWeekday + 6) % 7; // Mon=0..Sun=6

  const prevMonth = () => {
    if (month === 1) {
      setMonth(12);
      setYear((y) => y - 1);
    } else setMonth((m) => m - 1);
  };
  const nextMonth = () => {
    if (month === 12) {
      setMonth(1);
      setYear((y) => y + 1);
    } else setMonth((m) => m + 1);
  };

  return (
    <div className="h-full flex night-sky">
      <Sidebar variant="home" />

      <main className="flex-1 overflow-y-auto">
        <header
          className="flex items-center justify-between gap-4 px-6 py-3.5 sticky top-0 z-10"
          style={{
            background: "rgba(8, 8, 24, 0.72)",
            backdropFilter: "blur(12px)",
            borderBottom: "1px solid var(--border-subtle)",
          }}
        >
          <div className="flex items-center gap-2.5">
            <Sparkles size={18} color="#c4b5fd" />
            <h1 className="text-base font-bold" style={{ color: "var(--text-primary)" }}>
              Trung tâm học tập Moon
            </h1>
          </div>
          <div className="flex items-center gap-2.5">
            <GlobalSearchButton />
            <NotificationBell />
            <UserAvatarButton size={34} triggerVariant="topbar" />
          </div>
        </header>

        <div className="max-w-6xl mx-auto px-6 py-7 space-y-6">
          {/* Thanh chuyển Tab */}
          <div className="flex flex-wrap gap-2">
            {TABS.map((t) => {
              const Icon = t.icon;
              const active = tab === t.id;
              return (
                <button
                  key={t.id}
                  type="button"
                  onClick={() => setTab(t.id)}
                  className="inline-flex items-center gap-2 px-4 py-2 rounded-xl text-sm font-medium transition-all"
                  style={
                    active
                      ? {
                          background: "linear-gradient(135deg, rgba(109,94,252,0.42), rgba(160,107,255,0.22))",
                          border: "1px solid rgba(160,140,255,0.45)",
                          color: "var(--text-primary)",
                          boxShadow: "0 4px 16px rgba(109,94,252,0.25)",
                        }
                      : {
                          background: "rgba(13,13,38,0.65)",
                          border: "1px solid var(--border-subtle)",
                          color: "var(--text-secondary)",
                        }
                  }
                >
                  <Icon size={15} style={{ color: active ? "#c4b5fd" : "#8f86e0" }} />
                  {t.label}
                </button>
              );
            })}
          </div>

          {/* ═════════ 1. CALENDAR ═════════ */}
          {tab === "calendar" && (
            <section className="card-night p-6 space-y-5">
              <div className="flex items-center justify-between">
                <div>
                  <h2 className="text-lg font-bold" style={{ color: "var(--text-primary)" }}>
                    Lịch học &amp; Lịch ôn tập — Tháng {month}/{year}
                  </h2>
                  <p className="text-xs mt-0.5" style={{ color: "var(--text-secondary)" }}>
                    Theo dõi số phút đã học, thẻ Flashcard đến hạn ôn và hạn chót lộ trình
                  </p>
                </div>
                <div className="flex items-center gap-2">
                  <button
                    type="button"
                    onClick={prevMonth}
                    className="p-2 rounded-lg hover:bg-white/10"
                    style={{ border: "1px solid var(--border-default)", color: "var(--text-primary)" }}
                  >
                    <ChevronLeft size={16} />
                  </button>
                  <button
                    type="button"
                    onClick={nextMonth}
                    className="p-2 rounded-lg hover:bg-white/10"
                    style={{ border: "1px solid var(--border-default)", color: "var(--text-primary)" }}
                  >
                    <ChevronRight size={16} />
                  </button>
                </div>
              </div>

              <div className="grid grid-cols-7 gap-2 text-center text-xs font-semibold" style={{ color: "var(--text-muted)" }}>
                {["T2", "T3", "T4", "T5", "T6", "T7", "CN"].map((d) => (
                  <div key={d} className="py-1">
                    {d}
                  </div>
                ))}
              </div>

              <div className="grid grid-cols-7 gap-2">
                {Array.from({ length: leadingBlanks }).map((_, i) => (
                  <div key={`blank-${i}`} className="h-24 rounded-xl opacity-20" style={{ background: "var(--bg-secondary)" }} />
                ))}
                {Array.from({ length: daysInMonth }).map((_, idx) => {
                  const day = idx + 1;
                  const iso = `${year}-${String(month).padStart(2, "0")}-${String(day).padStart(2, "0")}`;
                  const info = calendar.data?.days?.[iso];
                  const isToday =
                    day === now.getDate() && month === now.getMonth() + 1 && year === now.getFullYear();

                  return (
                    <div
                      key={iso}
                      className="min-h-[92px] p-2 rounded-xl flex flex-col gap-1"
                      style={{
                        background: isToday ? "rgba(109,94,252,0.18)" : "rgba(13,13,38,0.65)",
                        border: isToday ? "1px solid rgba(160,140,255,0.55)" : "1px solid var(--border-subtle)",
                      }}
                    >
                      <span
                        className="text-xs font-semibold"
                        style={{ color: isToday ? "#c4b5fd" : "var(--text-primary)" }}
                      >
                        {day}
                      </span>
                      {info && info.study_minutes > 0 && (
                        <span
                          className="text-[10px] px-1.5 py-0.5 rounded-md truncate"
                          style={{ background: "rgba(74,222,128,0.16)", color: "#4ade80" }}
                        >
                          {info.study_minutes}p học
                        </span>
                      )}
                      {info && info.due_cards > 0 && (
                        <span
                          className="text-[10px] px-1.5 py-0.5 rounded-md truncate"
                          style={{ background: "rgba(251,191,36,0.16)", color: "#fbbf24" }}
                        >
                          {info.due_cards} thẻ ôn
                        </span>
                      )}
                      {info?.deadlines?.map((dl) => (
                        <Link
                          key={dl.id}
                          href={dl.url}
                          className="text-[10px] px-1.5 py-0.5 rounded-md truncate"
                          style={{ background: "rgba(244,114,182,0.18)", color: "#f472b6" }}
                        >
                          ⚑ {dl.title}
                        </Link>
                      ))}
                    </div>
                  );
                })}
              </div>
            </section>
          )}

          {/* ═════════ 2. STUDY GOALS ═════════ */}
          {tab === "goals" && (
            <section className="space-y-5">
              <div className="card-night p-5 space-y-4">
                <h2 className="text-base font-bold" style={{ color: "var(--text-primary)" }}>
                  Đặt mục tiêu học tập mới (Ngày / Tuần / Tháng)
                </h2>
                <div className="grid grid-cols-1 md:grid-cols-4 gap-3">
                  <input
                    value={goalTitle}
                    onChange={(e) => setGoalTitle(e.target.value)}
                    placeholder="VD: Học Giải tích mỗi ngày"
                    className="md:col-span-2 px-3.5 py-2.5 rounded-xl text-sm focus:outline-none"
                    style={inputStyle}
                  />
                  <select
                    value={goalPeriod}
                    onChange={(e) => setGoalPeriod(e.target.value as any)}
                    className="px-3.5 py-2.5 rounded-xl text-sm"
                    style={inputStyle}
                  >
                    <option value="daily">Theo ngày</option>
                    <option value="weekly">Theo tuần</option>
                    <option value="monthly">Theo tháng</option>
                  </select>
                  <input
                    type="number"
                    min={5}
                    max={5000}
                    value={goalMins}
                    onChange={(e) => setGoalMins(Number(e.target.value) || 30)}
                    placeholder="Phút mục tiêu"
                    className="px-3.5 py-2.5 rounded-xl text-sm"
                    style={inputStyle}
                  />
                </div>
                <button
                  type="button"
                  disabled={!goalTitle.trim() || createGoal.isPending}
                  onClick={() =>
                    createGoal.mutate(
                      {
                        title: goalTitle.trim(),
                        period: goalPeriod,
                        target_minutes: goalMins,
                        target_quizzes: 1,
                        target_cards: 10,
                      },
                      { onSuccess: () => setGoalTitle("") }
                    )
                  }
                  className="inline-flex items-center gap-2 px-5 py-2.5 rounded-xl text-sm font-semibold text-white disabled:opacity-50"
                  style={{ background: "linear-gradient(135deg, var(--accent-from), var(--accent-to))" }}
                >
                  <Plus size={15} />
                  Thêm mục tiêu
                </button>
              </div>

              <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
                {(goals.data ?? []).map((g) => (
                  <div key={g.id} className="card-night p-5 space-y-3">
                    <div className="flex items-start justify-between gap-2">
                      <div>
                        <p className="font-semibold text-base" style={{ color: "var(--text-primary)" }}>
                          {g.title}
                        </p>
                        <p className="text-xs mt-0.5" style={{ color: "var(--text-secondary)" }}>
                          Chu kỳ: {g.period === "daily" ? "Hàng ngày" : g.period === "weekly" ? "Hàng tuần" : "Hàng tháng"} ·{" "}
                          {g.current_minutes}/{g.target_minutes} phút · {g.current_quizzes} lượt quiz
                        </p>
                      </div>
                      <button
                        type="button"
                        onClick={() => deleteGoal.mutate(g.id)}
                        className="p-1.5 rounded-lg hover:bg-red-500/20"
                        style={{ color: "var(--error)" }}
                      >
                        <Trash2 size={15} />
                      </button>
                    </div>
                    <div className="h-2.5 rounded-full overflow-hidden" style={{ background: "var(--bg-elevated)" }}>
                      <div
                        className="h-full rounded-full transition-all duration-500"
                        style={{
                          width: `${g.progress_percent}%`,
                          background: "linear-gradient(90deg, var(--accent-from), var(--accent-to))",
                        }}
                      />
                    </div>
                    <p className="text-xs font-semibold text-right" style={{ color: "#c4b5fd" }}>
                      {g.progress_percent}% hoàn thành
                    </p>
                  </div>
                ))}
              </div>
            </section>
          )}

          {/* ═════════ 3. BOOKMARKS ═════════ */}
          {tab === "bookmarks" && (
            <section className="space-y-4">
              {(bookmarks.data ?? []).length === 0 ? (
                <div className="card-night p-10 text-center">
                  <Bookmark size={28} className="mx-auto mb-2" color="#c4b5fd" />
                  <p className="text-sm font-medium" style={{ color: "var(--text-primary)" }}>
                    Chưa có kiến thức nào được đánh dấu
                  </p>
                  <p className="text-xs mt-1" style={{ color: "var(--text-secondary)" }}>
                    Bấm nút &quot;Lưu&quot; ngay dưới bất kỳ câu trả lời nào của Moon AI trong khung chat để lưu lại đây.
                  </p>
                </div>
              ) : (
                (bookmarks.data ?? []).map((b) => (
                  <div key={b.id} className="card-night p-5 space-y-3">
                    <div className="flex items-start justify-between gap-3">
                      <div>
                        <h3 className="font-semibold text-base" style={{ color: "var(--text-primary)" }}>
                          {b.title}
                        </h3>
                        <p className="text-xs mt-0.5" style={{ color: "var(--text-muted)" }}>
                          {new Date(b.created_at).toLocaleString("vi-VN")}
                        </p>
                      </div>
                      <button
                        type="button"
                        onClick={() => deleteBookmark.mutate(b.id)}
                        className="p-1.5 rounded-lg hover:bg-red-500/20"
                        style={{ color: "var(--error)" }}
                      >
                        <Trash2 size={15} />
                      </button>
                    </div>
                    <div className="text-sm">
                      <Markdown content={b.content} />
                    </div>
                  </div>
                ))
              )}
            </section>
          )}

          {/* ═════════ 4. AGENT MEMORY, MULTI-LANGUAGE & EVALUATION ═════════ */}
          {tab === "memory" && (
            <section className="grid grid-cols-1 lg:grid-cols-2 gap-6">
              <div className="card-night p-6 space-y-4">
                <div className="flex items-center gap-2">
                  <Globe size={18} color="#c4b5fd" />
                  <h2 className="text-base font-bold" style={{ color: "var(--text-primary)" }}>
                    Bộ nhớ AI Agent &amp; Đa ngôn ngữ
                  </h2>
                </div>
                <p className="text-xs" style={{ color: "var(--text-secondary)" }}>
                  Moon AI Agent sẽ tự động ghi nhớ hồ sơ này trong mọi phiên trò chuyện để điều chỉnh cách giảng giải.
                </p>

                <label className="block text-xs font-medium" style={{ color: "var(--text-secondary)" }}>
                  Ngôn ngữ học &amp; trả lời của AI (Multi-language)
                  <select
                    value={memLang}
                    onChange={(e) => setMemLang(e.target.value as any)}
                    className="mt-1 w-full px-3 py-2.5 rounded-xl text-sm"
                    style={inputStyle}
                  >
                    <option value="vi">Tiếng Việt</option>
                    <option value="en">English (Tiếng Anh)</option>
                    <option value="ja">日本語 (Tiếng Nhật)</option>
                    <option value="ko">한국어 (Tiếng Hàn)</option>
                    <option value="zh">中文 (Tiếng Trung)</option>
                  </select>
                </label>

                <label className="block text-xs font-medium" style={{ color: "var(--text-secondary)" }}>
                  Mục tiêu học tập dài hạn
                  <input
                    value={memGoal}
                    onChange={(e) => setMemGoal(e.target.value)}
                    placeholder="VD: Đạt A+ Giải tích & Machine Learning học kỳ này"
                    className="mt-1 w-full px-3 py-2.5 rounded-xl text-sm"
                    style={inputStyle}
                  />
                </label>

                <div className="grid grid-cols-2 gap-3">
                  <label className="block text-xs font-medium" style={{ color: "var(--text-secondary)" }}>
                    Trình độ hiện tại
                    <select
                      value={memLevel}
                      onChange={(e) => setMemLevel(e.target.value as any)}
                      className="mt-1 w-full px-3 py-2.5 rounded-xl text-sm"
                      style={inputStyle}
                    >
                      <option value="beginner">Cơ bản (Beginner)</option>
                      <option value="intermediate">Trung cấp (Intermediate)</option>
                      <option value="advanced">Nâng cao (Advanced)</option>
                    </select>
                  </label>

                  <label className="block text-xs font-medium" style={{ color: "var(--text-secondary)" }}>
                    Phong cách giảng giải
                    <select
                      value={memStyle}
                      onChange={(e) => setMemStyle(e.target.value)}
                      className="mt-1 w-full px-3 py-2.5 rounded-xl text-sm"
                      style={inputStyle}
                    >
                      <option value="step_by_step">Chi tiết từng bước (MAGiCore)</option>
                      <option value="examples_first">Nhiều ví dụ thực tế</option>
                      <option value="concise">Ngắn gọn, súc tích</option>
                      <option value="socratic">Gợi mở kiểu Socratic</option>
                    </select>
                  </label>
                </div>

                <label className="block text-xs font-medium" style={{ color: "var(--text-secondary)" }}>
                  Chủ đề yêu thích (cách nhau bởi dấu phẩy)
                  <input
                    value={memInterests}
                    onChange={(e) => setMemInterests(e.target.value)}
                    placeholder="Toán cao cấp, AI, Python, Thuật toán"
                    className="mt-1 w-full px-3 py-2.5 rounded-xl text-sm"
                    style={inputStyle}
                  />
                </label>

                <label className="block text-xs font-medium" style={{ color: "var(--text-secondary)" }}>
                  Ghi chú thêm cho AI
                  <textarea
                    rows={3}
                    value={memNotes}
                    onChange={(e) => setMemNotes(e.target.value)}
                    placeholder="VD: Hãy luôn kèm ví dụ bằng Python khi giải thuật toán..."
                    className="mt-1 w-full px-3 py-2 rounded-xl text-sm resize-none"
                    style={inputStyle}
                  />
                </label>

                <button
                  type="button"
                  disabled={updateMemory.isPending}
                  onClick={() =>
                    updateMemory.mutate({
                      learning_goal: memGoal,
                      level: memLevel,
                      learning_style: memStyle,
                      preferred_language: memLang,
                      interests: memInterests
                        .split(",")
                        .map((s) => s.trim())
                        .filter(Boolean),
                      notes: memNotes,
                    })
                  }
                  className="inline-flex items-center gap-2 px-5 py-2.5 rounded-xl text-sm font-semibold text-white"
                  style={{ background: "linear-gradient(135deg, var(--accent-from), var(--accent-to))" }}
                >
                  <Save size={15} />
                  Lưu bộ nhớ Agent
                </button>
              </div>

              {/* Agent Evaluation Dashboard */}
              <div className="card-night p-6 space-y-4">
                <div className="flex items-center gap-2">
                  <Star size={18} color="#fbbf24" />
                  <h2 className="text-base font-bold" style={{ color: "var(--text-primary)" }}>
                    Đánh giá chất lượng AI Agent (Evaluation)
                  </h2>
                </div>
                {evaluations.data?.averages ? (
                  <>
                    <div className="grid grid-cols-2 sm:grid-cols-4 gap-3">
                      {[
                        { label: "Tổng điểm", val: evaluations.data.averages.overall ?? 0, color: "#c4b5fd" },
                        { label: "Dẫn chứng", val: evaluations.data.averages.groundedness ?? 0, color: "#4ade80" },
                        { label: "Rõ từng bước", val: evaluations.data.averages.clarity ?? 0, color: "#60a5fa" },
                        { label: "Tool Calling", val: evaluations.data.averages.tool_accuracy ?? 0, color: "#fbbf24" },
                      ].map((m) => (
                        <div
                          key={m.label}
                          className="p-3 rounded-xl text-center"
                          style={{ background: "rgba(13,13,38,0.65)", border: "1px solid var(--border-subtle)" }}
                        >
                          <p className="text-xl font-bold" style={{ color: m.color }}>
                            {m.val}
                          </p>
                          <p className="text-[11px] mt-0.5" style={{ color: "var(--text-secondary)" }}>
                            {m.label}
                          </p>
                        </div>
                      ))}
                    </div>
                    <div className="space-y-2 max-h-80 overflow-y-auto pr-1">
                      {evaluations.data.recent.map((ev) => (
                        <div
                          key={ev.id}
                          className="p-3 rounded-xl text-xs"
                          style={{ background: "rgba(13,13,38,0.65)", border: "1px solid var(--border-subtle)" }}
                        >
                          <div className="flex items-center justify-between gap-2">
                            <p className="font-semibold truncate" style={{ color: "var(--text-primary)" }}>
                              {ev.query}
                            </p>
                            <span className="font-bold flex-shrink-0" style={{ color: "#fbbf24" }}>
                              {ev.overall_score}/10
                            </span>
                          </div>
                          {ev.feedback && (
                            <p className="mt-1" style={{ color: "var(--text-secondary)" }}>
                              {ev.feedback}
                            </p>
                          )}
                        </div>
                      ))}
                    </div>
                  </>
                ) : (
                  <p className="text-xs" style={{ color: "var(--text-secondary)" }}>
                    Chưa có lượt đánh giá nào. Hãy trò chuyện với Moon AI Agent để hệ thống tự chấm điểm.
                  </p>
                )}
              </div>
            </section>
          )}

          {/* ═════════ 5. TRASH / RECYCLE BIN ═════════ */}
          {tab === "trash" && (
            <section className="card-night p-6 space-y-4">
              <div>
                <h2 className="text-base font-bold" style={{ color: "var(--text-primary)" }}>
                  Thùng rác (Recycle Bin)
                </h2>
                <p className="text-xs mt-0.5" style={{ color: "var(--text-secondary)" }}>
                  Tài liệu, Quiz, Flashcards và Lộ trình đã xóa sẽ nằm ở đây để bạn khôi phục bất cứ lúc nào.
                </p>
              </div>
              {(trash.data ?? []).length === 0 ? (
                <p className="text-sm py-8 text-center" style={{ color: "var(--text-muted)" }}>
                  Thùng rác đang trống.
                </p>
              ) : (
                <div className="space-y-2.5">
                  {(trash.data ?? []).map((item) => (
                    <div
                      key={`${item.item_type}-${item.id}`}
                      className="flex items-center justify-between gap-3 px-4 py-3 rounded-xl"
                      style={{ background: "rgba(13,13,38,0.65)", border: "1px solid var(--border-subtle)" }}
                    >
                      <div className="min-w-0">
                        <p className="text-sm font-semibold truncate" style={{ color: "var(--text-primary)" }}>
                          {item.title}
                        </p>
                        <p className="text-xs mt-0.5" style={{ color: "var(--text-secondary)" }}>
                          {TRASH_TYPE_LABEL[item.item_type] || item.item_type}
                          {item.deleted_at ? ` · Đã xóa ${new Date(item.deleted_at).toLocaleString("vi-VN")}` : ""}
                        </p>
                      </div>
                      <div className="flex items-center gap-2 flex-shrink-0">
                        <button
                          type="button"
                          onClick={() => restoreTrash.mutate({ item_type: item.item_type, item_id: item.id })}
                          className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg text-xs font-medium"
                          style={{
                            background: "rgba(74,222,128,0.16)",
                            border: "1px solid rgba(74,222,128,0.35)",
                            color: "#4ade80",
                          }}
                        >
                          <RotateCcw size={13} />
                          Khôi phục
                        </button>
                        <button
                          type="button"
                          onClick={() => purgeTrash.mutate({ item_type: item.item_type, item_id: item.id })}
                          className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg text-xs font-medium"
                          style={{
                            background: "rgba(239,68,68,0.14)",
                            border: "1px solid rgba(239,68,68,0.35)",
                            color: "#f87171",
                          }}
                        >
                          <Trash2 size={13} />
                          Xóa vĩnh viễn
                        </button>
                      </div>
                    </div>
                  ))}
                </div>
              )}
            </section>
          )}

          {/* ═════════ 6. DATA BACKUP & RESTORE ═════════ */}
          {tab === "backup" && (
            <section className="grid grid-cols-1 md:grid-cols-2 gap-6">
              <div className="card-night p-6 space-y-4">
                <h2 className="text-base font-bold" style={{ color: "var(--text-primary)" }}>
                  Sao lưu dữ liệu học tập (Data Backup)
                </h2>
                <p className="text-sm leading-relaxed" style={{ color: "var(--text-secondary)" }}>
                  Tải toàn bộ Bộ nhớ AI Agent, Mục tiêu học tập và Danh sách Đánh dấu của bạn xuống một file JSON
                  duy nhất để lưu trữ an toàn.
                </p>
                <button
                  type="button"
                  onClick={() => void downloadExportFile("/workspace/backup", "moon_backup.json")}
                  className="inline-flex items-center gap-2 px-5 py-2.5 rounded-xl text-sm font-semibold text-white"
                  style={{ background: "linear-gradient(135deg, var(--accent-from), var(--accent-to))" }}
                >
                  <Download size={15} />
                  Tải bản sao lưu (.json)
                </button>
              </div>

              <div className="card-night p-6 space-y-4">
                <h2 className="text-base font-bold" style={{ color: "var(--text-primary)" }}>
                  Khôi phục từ file sao lưu (Restore)
                </h2>
                <p className="text-sm leading-relaxed" style={{ color: "var(--text-secondary)" }}>
                  Chọn file <code className="text-xs">moon_backup_*.json</code> đã tải trước đó để khôi phục lại toàn
                  bộ dữ liệu vào tài khoản hiện tại.
                </p>
                <input
                  ref={fileRef}
                  type="file"
                  accept="application/json,.json"
                  className="hidden"
                  onChange={(e) => {
                    const f = e.target.files?.[0];
                    if (f) void handleRestoreFile(f);
                    e.target.value = "";
                  }}
                />
                <button
                  type="button"
                  disabled={restoring}
                  onClick={() => fileRef.current?.click()}
                  className="inline-flex items-center gap-2 px-5 py-2.5 rounded-xl text-sm font-semibold"
                  style={{
                    background: "var(--bg-elevated)",
                    border: "1px solid var(--border-strong)",
                    color: "var(--text-primary)",
                  }}
                >
                  {restoring ? <Loader2 size={15} className="animate-spin" /> : <Upload size={15} />}
                  {restoring ? "Đang khôi phục..." : "Chọn file JSON để khôi phục"}
                </button>
              </div>
            </section>
          )}
        </div>
      </main>
    </div>
  );
}

export default function WorkspacePage() {
  return (
    <Suspense fallback={<div className="h-full night-sky" />}>
      <WorkspaceContent />
    </Suspense>
  );
}
