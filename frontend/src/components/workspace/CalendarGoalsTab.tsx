"use client";

import { useMemo, useState } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import {
  ArrowRight,
  Calendar as CalendarIcon,
  CalendarClock,
  CheckCircle2,
  ChevronLeft,
  ChevronRight,
  Circle,
  Clock,
  Flag,
  Layers,
  Loader2,
  Plus,
  RefreshCw,
  Sparkles,
  Target,
  Trash2,
} from "lucide-react";
import { type GoalPeriod, useCreateGoal, useDeleteGoal, useStudyCalendar, useStudyGoals } from "@/hooks/useWorkspace";
import {
  useDeletePlanByGoal,
  useDeletePlanItem,
  useGeneratePlan,
  useStudyPlanner,
  useTogglePlanItem,
} from "@/hooks/useAdaptive";
import { useRecentWorkspaceConversations } from "@/hooks/useStudyWorkspaces";

const inputStyle = {
  background: "var(--bg-elevated)",
  border: "1px solid var(--border-default)",
  color: "var(--text-primary)",
};

const PERIOD_LABEL: Record<string, string> = {
  daily: "Hôm nay",
  every_3_days: "3 ngày gần nhất",
  weekly: "Tuần này (từ T2)",
  biweekly: "2 tuần gần nhất",
  monthly: "Tháng này",
  quarterly: "Quý này (3 tháng)",
};

function formatIsoDay(year: number, month: number, day: number): string {
  return `${year}-${String(month).padStart(2, "0")}-${String(day).padStart(2, "0")}`;
}

export function CalendarGoalsTab() {
  const router = useRouter();
  const now = new Date();
  const todayKey = formatIsoDay(now.getFullYear(), now.getMonth() + 1, now.getDate());
  const [year, setYear] = useState(now.getFullYear());
  const [month, setMonth] = useState(now.getMonth() + 1);
  const [selectedDay, setSelectedDay] = useState<string>(todayKey);
  const calendar = useStudyCalendar(year, month, true);

  const goals = useStudyGoals(true);
  const createGoal = useCreateGoal();
  const deleteGoal = useDeleteGoal();

  // Tích hợp Lập lịch học AI ngay trong Mục tiêu học tập
  const [goalFormMode, setGoalFormMode] = useState<"manual" | "ai_plan">("manual");
  const plan = useStudyPlanner();
  const genPlan = useGeneratePlan();
  const togglePlan = useTogglePlanItem();
  const delPlan = useDeletePlanItem();
  const delPlanByGoal = useDeletePlanByGoal();
  const recentConvs = useRecentWorkspaceConversations();

  const workspaceOptions = useMemo(() => {
    const seen = new Set<string>();
    const opts: { conversationId: string; workspaceName: string }[] = [];
    for (const c of recentConvs.data ?? []) {
      if (!seen.has(c.workspace_id)) {
        seen.add(c.workspace_id);
        opts.push({ conversationId: c.id, workspaceName: c.workspace_name });
      }
    }
    return opts;
  }, [recentConvs.data]);

  const [goalTitle, setGoalTitle] = useState("");
  const [goalPeriod, setGoalPeriod] = useState<GoalPeriod>("daily");
  const [goalMins, setGoalMins] = useState(30);
  const [goalQuizzes, setGoalQuizzes] = useState(1);
  const [goalCards, setGoalCards] = useState(10);

  const [planGoal, setPlanGoal] = useState("");
  const [planDays, setPlanDays] = useState(7);
  const [planMins, setPlanMins] = useState(45);
  const [planConvId, setPlanConvId] = useState<string>("");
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

  const shiftMonth = (delta: number) => {
    const d = new Date(year, month - 1 + delta, 1);
    setYear(d.getFullYear());
    setMonth(d.getMonth() + 1);
  };

  const daysInMonth = new Date(year, month, 0).getDate();
  const firstWeekday = (new Date(year, month - 1, 1).getDay() + 6) % 7; // Thứ Hai = 0
  const calDays = calendar.data?.days ?? {};

  // Tổng hợp nhanh các mốc hạn lộ trình & ngày có thẻ đến hạn trong tháng đang xem
  const monthHighlights = useMemo(() => {
    const deadlines: { date: string; id: string; title: string; url: string }[] = [];
    let totalDueCards = 0;
    let totalStudyMinutes = 0;
    for (const [dayKey, info] of Object.entries(calDays)) {
      if (!dayKey.startsWith(`${year}-${String(month).padStart(2, "0")}-`)) continue;
      totalDueCards += info.due_cards || 0;
      totalStudyMinutes += info.study_minutes || 0;
      for (const dl of info.deadlines || []) {
        deadlines.push({ date: dayKey, ...dl });
      }
    }
    deadlines.sort((a, b) => a.date.localeCompare(b.date));
    return {
      deadlines,
      totalDueCards,
      totalStudyMinutes: Math.round(totalStudyMinutes * 10) / 10,
    };
  }, [calDays, year, month]);

  const selectedInfo = calDays[selectedDay];

  const canCreateGoal =
    goalTitle.trim().length > 0 && (goalMins > 0 || goalQuizzes > 0 || goalCards > 0);

  const handleCreateGoal = () => {
    if (!canCreateGoal) return;
    createGoal.mutate(
      {
        title: goalTitle.trim(),
        period: goalPeriod,
        target_minutes: Math.max(0, goalMins),
        target_quizzes: Math.max(0, goalQuizzes),
        target_cards: Math.max(0, goalCards),
      },
      { onSuccess: () => setGoalTitle("") }
    );
  };

  return (
    <div className="space-y-6">
      {/* ─── Khối 1: Lịch học & Ôn tập theo tháng ─── */}
      <section className="card-night p-3.5 sm:p-5 space-y-4">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div>
            <h2 className="text-sm font-semibold flex items-center gap-2" style={{ color: "var(--text-primary)" }}>
              <CalendarIcon size={16} color="#c4b5fd" />
              Lịch học &amp; Ôn tập — Tháng {month}/{year}
            </h2>
            <p className="text-xs mt-0.5" style={{ color: "var(--text-muted)" }}>
              Bấm vào từng ngày để xem chi tiết phút học, thẻ Flashcard đến hạn và hạn chót lộ trình.
            </p>
          </div>
          <div className="flex items-center gap-2">
            {/* Chú thích màu trên lịch (desktop) */}
            <div className="hidden sm:flex items-center gap-3 text-[11px] mr-2" style={{ color: "var(--text-muted)" }}>
              <span className="inline-flex items-center gap-1">
                <span className="w-2 h-2 rounded-full" style={{ background: "#4ade80" }} />
                Phút học
              </span>
              <span className="inline-flex items-center gap-1">
                <span className="w-2 h-2 rounded-full" style={{ background: "#fbbf24" }} />
                Thẻ đến hạn
              </span>
              <span className="inline-flex items-center gap-1">
                <span className="w-2 h-2 rounded-full" style={{ background: "#c4b5fd" }} />
                Hạn lộ trình
              </span>
              <span className="inline-flex items-center gap-1">
                <span className="w-2 h-2 rounded-full" style={{ background: "#38bdf8" }} />
                Lịch AI
              </span>
              <span className="inline-flex items-center gap-1">
                <span className="w-2 h-2 rounded-full" style={{ background: "#f472b6" }} />
                Mục tiêu
              </span>
            </div>
            <button
              type="button"
              onClick={() => shiftMonth(-1)}
              aria-label="Tháng trước"
              className="w-10 h-10 sm:w-auto sm:h-auto sm:p-2 flex items-center justify-center rounded-lg hover:bg-white/10 transition cursor-pointer"
              style={{ border: "1px solid var(--border-default)", color: "var(--text-secondary)" }}
            >
              <ChevronLeft size={15} />
            </button>
            <button
              type="button"
              onClick={() => shiftMonth(1)}
              aria-label="Tháng sau"
              className="w-10 h-10 sm:w-auto sm:h-auto sm:p-2 flex items-center justify-center rounded-lg hover:bg-white/10 transition cursor-pointer"
              style={{ border: "1px solid var(--border-default)", color: "var(--text-secondary)" }}
            >
              <ChevronRight size={15} />
            </button>
          </div>
        </div>

        {/* Chú thích màu gọn cho mobile */}
        <div className="flex sm:hidden flex-wrap items-center gap-x-3 gap-y-1 text-[10px]" style={{ color: "var(--text-muted)" }}>
          <span className="inline-flex items-center gap-1">
            <span className="w-2 h-2 rounded-full" style={{ background: "#4ade80" }} />
            Phút học
          </span>
          <span className="inline-flex items-center gap-1">
            <span className="w-2 h-2 rounded-full" style={{ background: "#fbbf24" }} />
            Thẻ hạn
          </span>
          <span className="inline-flex items-center gap-1">
            <span className="w-2 h-2 rounded-full" style={{ background: "#c4b5fd" }} />
            Lộ trình
          </span>
          <span className="inline-flex items-center gap-1">
            <span className="w-2 h-2 rounded-full" style={{ background: "#38bdf8" }} />
            Lịch AI
          </span>
          <span className="inline-flex items-center gap-1">
            <span className="w-2 h-2 rounded-full" style={{ background: "#f472b6" }} />
            Mục tiêu
          </span>
        </div>

        {/* Tóm tắt nhanh tháng hiện tại: Phút học · Thẻ đến hạn · Hạn lộ trình */}
        {!calendar.isLoading && !calendar.isError && (
          <div className="grid grid-cols-1 sm:grid-cols-3 gap-2.5 text-xs">
            <div
              className="rounded-xl px-3.5 py-2.5 flex items-center gap-2.5"
              style={{ background: "var(--bg-secondary)", border: "1px solid var(--border-subtle)" }}
            >
              <Clock size={15} color="#4ade80" className="flex-shrink-0" />
              <div>
                <p className="text-[11px]" style={{ color: "var(--text-muted)" }}>Tổng thời gian học tháng {month}</p>
                <p className="font-semibold" style={{ color: "var(--text-primary)" }}>{monthHighlights.totalStudyMinutes} phút</p>
              </div>
            </div>
            <div
              className="rounded-xl px-3.5 py-2.5 flex items-center gap-2.5"
              style={{ background: "var(--bg-secondary)", border: "1px solid var(--border-subtle)" }}
            >
              <Layers size={15} color="#fbbf24" className="flex-shrink-0" />
              <div>
                <p className="text-[11px]" style={{ color: "var(--text-muted)" }}>Thẻ Flashcards đến hạn trong tháng</p>
                <p className="font-semibold" style={{ color: "var(--text-primary)" }}>{monthHighlights.totalDueCards} thẻ</p>
              </div>
            </div>
            <div
              className="rounded-xl px-3.5 py-2.5 flex items-center gap-2.5"
              style={{ background: "var(--bg-secondary)", border: "1px solid var(--border-subtle)" }}
            >
              <Flag size={15} color="#c4b5fd" className="flex-shrink-0" />
              <div>
                <p className="text-[11px]" style={{ color: "var(--text-muted)" }}>Hạn chót lộ trình trong tháng</p>
                <p className="font-semibold" style={{ color: "var(--text-primary)" }}>{monthHighlights.deadlines.length} mốc hạn</p>
              </div>
            </div>
          </div>
        )}

        {calendar.isLoading ? (
          <div className="grid grid-cols-7 gap-2">
            {Array.from({ length: 14 }).map((_, i) => (
              <div key={i} className="h-16 rounded-xl animate-pulse" style={{ background: "var(--bg-elevated)" }} />
            ))}
          </div>
        ) : calendar.isError ? (
          <div className="flex items-center justify-between gap-3 p-4 rounded-xl text-xs" style={inputStyle}>
            <span>Không tải được dữ liệu lịch học.</span>
            <button
              type="button"
              onClick={() => calendar.refetch()}
              className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg font-medium hover:bg-white/10"
              style={{ border: "1px solid var(--border-default)" }}
            >
              <RefreshCw size={12} /> Thử lại
            </button>
          </div>
        ) : (
          <>
            <div className="w-full">
              <div className="grid grid-cols-7 gap-1 sm:gap-1.5 text-center text-[11px] font-medium mb-1.5" style={{ color: "var(--text-muted)" }}>
                {["T2", "T3", "T4", "T5", "T6", "T7", "CN"].map((d) => (
                  <div key={d} className="py-1">{d}</div>
                ))}
              </div>
              <div className="grid grid-cols-7 gap-1 sm:gap-1.5">
                {Array.from({ length: firstWeekday }).map((_, i) => (
                  <div key={`pad-${i}`} className="min-h-[52px] sm:min-h-[82px] rounded-lg sm:rounded-xl opacity-25" style={{ background: "var(--bg-secondary)" }} />
                ))}
                {Array.from({ length: daysInMonth }, (_, i) => i + 1).map((dayNum) => {
                  const key = formatIsoDay(year, month, dayNum);
                  const info = calDays[key];
                  const isToday = key === todayKey;
                  const isSelected = key === selectedDay;
                  return (
                    <button
                      type="button"
                      key={key}
                      onClick={() => setSelectedDay(key)}
                      className="min-h-[52px] sm:min-h-[82px] rounded-lg sm:rounded-xl p-1 sm:p-2 flex flex-col justify-between text-left text-[11px] transition hover:brightness-115 min-w-0 cursor-pointer"
                      style={{
                        background: isSelected
                          ? "rgba(109,94,252,0.22)"
                          : info
                            ? "rgba(109,94,252,0.09)"
                            : "var(--bg-secondary)",
                        border: isSelected
                          ? "1.5px solid #a78bfa"
                          : isToday
                            ? "1px solid rgba(74,222,128,0.65)"
                            : info
                              ? "1px solid rgba(160,140,255,0.32)"
                              : "1px solid var(--border-subtle)",
                      }}
                    >
                      <div className="flex items-center justify-between w-full gap-0.5">
                        <span className="font-semibold text-[11px] sm:text-xs" style={{ color: isToday ? "#4ade80" : "var(--text-primary)" }}>{dayNum}</span>
                        {isToday && (
                          <span
                            className="hidden sm:inline text-[9px] px-1.5 py-0.2 rounded-full font-semibold"
                            style={{ background: "rgba(74,222,128,0.18)", color: "#4ade80" }}
                          >
                            Nay
                          </span>
                        )}
                      </div>
                      {info && (
                        <>
                          {/* Chấm màu gọn cho màn hình di động (< sm) */}
                          <div className="flex sm:hidden flex-wrap items-center gap-1 pt-1">
                            {info.study_minutes > 0 && <span className="w-1.5 h-1.5 rounded-full" style={{ background: "#4ade80" }} />}
                            {info.due_cards > 0 && <span className="w-1.5 h-1.5 rounded-full" style={{ background: "#fbbf24" }} />}
                            {info.deadlines.length > 0 && <span className="w-1.5 h-1.5 rounded-full" style={{ background: "#c4b5fd" }} />}
                            {(info.ai_plans?.length ?? 0) > 0 && <span className="w-1.5 h-1.5 rounded-full" style={{ background: "#38bdf8" }} />}
                            {(info.goals?.length ?? 0) > 0 && <span className="w-1.5 h-1.5 rounded-full" style={{ background: "#f472b6" }} />}
                          </div>
                          {/* Nhãn chữ chi tiết cho màn hình >= sm */}
                          <div className="hidden sm:block space-y-0.5 text-[10px] w-full">
                            {info.study_minutes > 0 && (
                              <p className="truncate" style={{ color: "#4ade80" }}>• {info.study_minutes} phút</p>
                            )}
                            {info.due_cards > 0 && (
                              <p className="truncate" style={{ color: "#fbbf24" }}>• {info.due_cards} thẻ đến hạn</p>
                            )}
                            {info.deadlines.length > 0 && (
                              <p className="truncate" style={{ color: "#c4b5fd" }}>
                                • Hạn: {info.deadlines[0].title}
                                {info.deadlines.length > 1 ? ` (+${info.deadlines.length - 1})` : ""}
                              </p>
                            )}
                            {(info.ai_plans?.length ?? 0) > 0 && (
                              <p className="truncate" style={{ color: "#38bdf8" }}>
                                • Lịch AI: {info.ai_plans!.length} buổi
                              </p>
                            )}
                            {(info.goals?.length ?? 0) > 0 && (
                              <p className="truncate" style={{ color: "#f472b6" }}>
                                • Mục tiêu: {info.goals![0].title}
                                {info.goals!.length > 1 ? ` (+${info.goals!.length - 1})` : ""}
                              </p>
                            )}
                          </div>
                        </>
                      )}
                    </button>
                  );
                })}
              </div>
            </div>

            {/* Chi tiết ngày đang chọn + Danh sách hạn lộ trình trong tháng */}
            <div className="grid grid-cols-1 lg:grid-cols-2 gap-3 pt-1">
              <div
                className="rounded-xl p-3.5 text-xs space-y-2"
                style={{ background: "var(--bg-secondary)", border: "1px solid var(--border-subtle)" }}
              >
                <p className="font-semibold" style={{ color: "var(--text-primary)" }}>
                  Chi tiết ngày {selectedDay.split("-").reverse().join("/")}
                </p>
                {!selectedInfo ? (
                  <p style={{ color: "var(--text-muted)" }}>
                    Không có hoạt động học, thẻ đến hạn hay hạn chót lộ trình nào trong ngày này.
                  </p>
                ) : (
                  <ul className="space-y-1.5" style={{ color: "var(--text-secondary)" }}>
                    <li>• Thời gian đã học: <strong style={{ color: "#4ade80" }}>{selectedInfo.study_minutes} phút</strong></li>
                    <li>• Thẻ Flashcards đến hạn ôn: <strong style={{ color: "#fbbf24" }}>{selectedInfo.due_cards} thẻ</strong></li>
                    {selectedInfo.deadlines.length > 0 ? (
                      selectedInfo.deadlines.map((dl) => (
                        <li key={dl.id}>
                          • Hạn chót lộ trình:{" "}
                          <Link href={dl.url} className="underline font-medium" style={{ color: "#c4b5fd" }}>
                            {dl.title}
                          </Link>
                        </li>
                      ))
                    ) : (
                      <li>• Hạn chót lộ trình: Không có</li>
                    )}
                    {(selectedInfo.ai_plans?.length ?? 0) > 0 && (
                      <li className="pt-1 space-y-1">
                        <span className="font-semibold" style={{ color: "#38bdf8" }}>
                          • Lịch học AI ({selectedInfo.ai_plans!.length} buổi):
                        </span>
                        <div className="pl-3 space-y-1">
                          {selectedInfo.ai_plans!.map((p) => (
                            <div key={p.id} className="flex items-center justify-between gap-2">
                              <Link
                                href={p.url}
                                className={`truncate underline hover:brightness-125 ${p.is_completed ? "line-through opacity-60" : ""}`}
                                style={{ color: "#bae6fd" }}
                              >
                                [{p.goal}] {p.topic}
                              </Link>
                              <span className="text-[10px] flex-shrink-0" style={{ color: "var(--text-muted)" }}>
                                {p.time_slot} · {p.duration_minutes}p
                              </span>
                            </div>
                          ))}
                        </div>
                      </li>
                    )}
                    {(selectedInfo.goals?.length ?? 0) > 0 && (
                      <li className="pt-1 space-y-1">
                        <span className="font-semibold" style={{ color: "#f472b6" }}>
                          • Mục tiêu học tập ({selectedInfo.goals!.length}):
                        </span>
                        <div className="pl-3 space-y-1">
                          {selectedInfo.goals!.map((g) => (
                            <div key={`${g.id}-${g.is_period_end ? "end" : "now"}`} className="flex items-center justify-between gap-2">
                              <span className="truncate" style={{ color: "var(--text-primary)" }}>
                                {g.title}{" "}
                                <span className="text-[10px]" style={{ color: "var(--text-muted)" }}>
                                  ({PERIOD_LABEL[g.period] ?? g.period}{g.is_period_end ? " · Hạn chu kỳ" : ""})
                                </span>
                              </span>
                              <span
                                className="text-[11px] font-bold flex-shrink-0"
                                style={{ color: g.completed ? "#4ade80" : "#f472b6" }}
                              >
                                {g.progress_percent}%
                              </span>
                            </div>
                          ))}
                        </div>
                      </li>
                    )}
                  </ul>
                )}
              </div>

              <div
                className="rounded-xl p-3.5 text-xs space-y-2"
                style={{ background: "var(--bg-secondary)", border: "1px solid var(--border-subtle)" }}
              >
                <p className="font-semibold" style={{ color: "var(--text-primary)" }}>
                  Lịch hạn chót Lộ trình học trong tháng {month}/{year}
                </p>
                {monthHighlights.deadlines.length === 0 ? (
                  <p style={{ color: "var(--text-muted)" }}>
                    Chưa có lộ trình học nào đặt hạn chót trong tháng này.
                  </p>
                ) : (
                  <ul className="space-y-1.5">
                    {monthHighlights.deadlines.map((dl) => (
                      <li key={`${dl.date}-${dl.id}`} className="flex items-center justify-between gap-2">
                        <Link href={dl.url} className="truncate underline hover:brightness-125" style={{ color: "#c4b5fd" }}>
                          {dl.title}
                        </Link>
                        <span className="text-[11px] flex-shrink-0" style={{ color: "var(--text-muted)" }}>
                          {dl.date.split("-").reverse().join("/")}
                        </span>
                      </li>
                    ))}
                  </ul>
                )}
              </div>
            </div>
          </>
        )}
      </section>

      {/* ─── Khối 2: Mục tiêu học tập & Lập lịch AI ─── */}
      <section id="goals-section" className="card-night p-3.5 sm:p-5 space-y-4">
        <div className="flex flex-wrap items-start justify-between gap-3">
          <div>
            <h2 className="text-sm font-semibold flex items-center gap-2" style={{ color: "var(--text-primary)" }}>
              <Target size={16} color="#4ade80" />
              Mục tiêu học tập &amp; Lập lịch AI
            </h2>
            <p className="text-xs mt-0.5" style={{ color: "var(--text-muted)" }}>
              Tự đặt chỉ tiêu học tập hoặc nhờ AI chia thời khóa biểu ôn tập chi tiết từng ngày — tất cả đều gắn trực tiếp lên Lịch học ở trên.
            </p>
          </div>
          <div
            className="inline-flex rounded-xl p-1 gap-1"
            style={{ background: "var(--bg-secondary)", border: "1px solid var(--border-subtle)" }}
          >
            <button
              type="button"
              onClick={() => setGoalFormMode("manual")}
              className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg text-xs font-semibold transition cursor-pointer"
              style={
                goalFormMode === "manual"
                  ? { background: "rgba(74, 222, 128, 0.16)", color: "#4ade80" }
                  : { color: "var(--text-muted)" }
              }
            >
              <Target size={13} />
              Đặt mục tiêu thủ công
            </button>
            <button
              type="button"
              onClick={() => setGoalFormMode("ai_plan")}
              className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg text-xs font-semibold transition cursor-pointer"
              style={
                goalFormMode === "ai_plan"
                  ? { background: "rgba(56, 189, 248, 0.18)", color: "#38bdf8" }
                  : { color: "var(--text-muted)" }
              }
            >
              <Sparkles size={13} />
              AI lập lịch theo mục tiêu
            </button>
          </div>
        </div>

        {/* Form tạo mục tiêu: Thủ công hoặc AI lập lịch chi tiết */}
        {goalFormMode === "manual" ? (
          <div
            className="rounded-xl p-4 space-y-3"
            style={{ background: "var(--bg-secondary)", border: "1px solid var(--border-subtle)" }}
          >
            <div className="grid grid-cols-1 md:grid-cols-2 gap-3 text-xs">
              <label className="space-y-1 block">
                <span className="font-medium block" style={{ color: "var(--text-primary)" }}>
                  Tên mục tiêu
                </span>
                <input
                  type="text"
                  maxLength={200}
                  value={goalTitle}
                  onChange={(e) => setGoalTitle(e.target.value)}
                  placeholder="Ví dụ: Ôn Toán 30 phút mỗi ngày"
                  className="w-full px-3 py-2 rounded-xl focus:outline-none"
                  style={inputStyle}
                />
                <span className="text-[11px] block" style={{ color: "var(--text-muted)" }}>
                  Tên gợi nhớ để bạn theo dõi và nhận nhắc nhở khi chưa đạt.
                </span>
              </label>

              <label className="space-y-1 block">
                <span className="font-medium block" style={{ color: "var(--text-primary)" }}>
                  Chu kỳ áp dụng
                </span>
                <select
                  value={goalPeriod}
                  onChange={(e) => setGoalPeriod(e.target.value as GoalPeriod)}
                  className="w-full px-3 py-2 rounded-xl focus:outline-none"
                  style={inputStyle}
                >
                  <option value="daily">Hằng ngày (tính trong hôm nay)</option>
                  <option value="every_3_days">Mỗi 3 ngày (3 ngày gần nhất)</option>
                  <option value="weekly">Hằng tuần (tính từ Thứ Hai đến Chủ Nhật)</option>
                  <option value="biweekly">Mỗi 2 tuần (14 ngày gần nhất)</option>
                  <option value="monthly">Hằng tháng (tính từ ngày 1 đến cuối tháng)</option>
                  <option value="quarterly">Hằng quý (3 tháng của quý hiện tại)</option>
                </select>
                <span className="text-[11px] block" style={{ color: "var(--text-muted)" }}>
                  Khoảng thời gian hệ thống cộng dồn tiến độ thực tế.
                </span>
              </label>
            </div>

            <div className="grid grid-cols-1 sm:grid-cols-3 gap-3 text-xs">
              <label className="space-y-1 block">
                <span className="font-medium block" style={{ color: "var(--text-primary)" }}>
                  Số phút học mục tiêu
                </span>
                <input
                  type="number"
                  min={0}
                  max={10000}
                  value={goalMins}
                  onChange={(e) => setGoalMins(Math.max(0, Number(e.target.value) || 0))}
                  className="w-full px-3 py-2 rounded-xl focus:outline-none"
                  style={inputStyle}
                />
                <span className="text-[11px] block" style={{ color: "var(--text-muted)" }}>
                  Tổng phút học trong kỳ (đặt 0 nếu không tính thời gian).
                </span>
              </label>

              <label className="space-y-1 block">
                <span className="font-medium block" style={{ color: "var(--text-primary)" }}>
                  Số bài Quiz cần làm
                </span>
                <input
                  type="number"
                  min={0}
                  max={500}
                  value={goalQuizzes}
                  onChange={(e) => setGoalQuizzes(Math.max(0, Number(e.target.value) || 0))}
                  className="w-full px-3 py-2 rounded-xl focus:outline-none"
                  style={inputStyle}
                />
                <span className="text-[11px] block" style={{ color: "var(--text-muted)" }}>
                  Số lượt làm trắc nghiệm trong kỳ (đặt 0 nếu bỏ qua).
                </span>
              </label>

              <label className="space-y-1 block">
                <span className="font-medium block" style={{ color: "var(--text-primary)" }}>
                  Số thẻ Flashcards cần ôn
                </span>
                <input
                  type="number"
                  min={0}
                  max={2000}
                  value={goalCards}
                  onChange={(e) => setGoalCards(Math.max(0, Number(e.target.value) || 0))}
                  className="w-full px-3 py-2 rounded-xl focus:outline-none"
                  style={inputStyle}
                />
                <span className="text-[11px] block" style={{ color: "var(--text-muted)" }}>
                  Số thẻ ghi nhớ cần ôn tập trong kỳ (đặt 0 nếu bỏ qua).
                </span>
              </label>
            </div>

            <div className="flex justify-end pt-1">
              <button
                type="button"
                disabled={!canCreateGoal || createGoal.isPending}
                onClick={handleCreateGoal}
                className="inline-flex items-center justify-center gap-1.5 px-4 py-2 rounded-xl text-xs font-semibold text-white disabled:opacity-45 transition hover:brightness-110 cursor-pointer"
                style={{ background: "linear-gradient(135deg, var(--accent-from), var(--accent-to))" }}
              >
                {createGoal.isPending ? <Loader2 size={13} className="animate-spin" /> : <Plus size={13} />}
                Tạo mục tiêu
              </button>
            </div>
          </div>
        ) : (
          <div
            className="rounded-xl p-4 space-y-3"
            style={{ background: "var(--bg-secondary)", border: "1px solid rgba(56, 189, 248, 0.28)" }}
          >
            <div className="grid grid-cols-1 md:grid-cols-2 gap-3 text-xs">
              <label className="space-y-1 block">
                <span className="font-medium block" style={{ color: "var(--text-primary)" }}>
                  Mục tiêu ôn tập muốn AI chia lịch
                </span>
                <input
                  type="text"
                  maxLength={300}
                  value={planGoal}
                  onChange={(e) => setPlanGoal(e.target.value)}
                  placeholder="VD: Ôn thi cuối kỳ môn Giải tích trong 7 ngày"
                  className="w-full px-3 py-2 rounded-xl focus:outline-none"
                  style={inputStyle}
                />
                <span className="text-[11px] block" style={{ color: "var(--text-muted)" }}>
                  AI sẽ tự tạo mục tiêu này và chia chi tiết từng buổi học lên Lịch ở trên.
                </span>
              </label>

              <label className="space-y-1 block">
                <span className="font-medium block" style={{ color: "var(--text-primary)" }}>
                  Gắn với Không gian học tập (tuỳ chọn)
                </span>
                <select
                  value={planConvId}
                  onChange={(e) => setPlanConvId(e.target.value)}
                  className="w-full px-3 py-2 rounded-xl focus:outline-none"
                  style={inputStyle}
                >
                  <option value="">Chung (không gắn không gian cụ thể)</option>
                  {workspaceOptions.map((ws) => (
                    <option key={ws.conversationId} value={ws.conversationId}>
                      {ws.workspaceName}
                    </option>
                  ))}
                </select>
                <span className="text-[11px] block" style={{ color: "var(--text-muted)" }}>
                  Chọn không gian để AI đọc đúng tài liệu trong môn đó khi xếp lịch.
                </span>
              </label>
            </div>

            <div className="grid grid-cols-1 sm:grid-cols-2 gap-3 text-xs">
              <label className="space-y-1 block">
                <span className="font-medium block" style={{ color: "var(--text-primary)" }}>
                  Số ngày học (1–30 ngày)
                </span>
                <input
                  type="number"
                  min={1}
                  max={30}
                  value={planDays}
                  onChange={(e) => setPlanDays(Math.min(30, Math.max(1, Number(e.target.value) || 7)))}
                  className="w-full px-3 py-2 rounded-xl focus:outline-none"
                  style={inputStyle}
                />
              </label>
              <label className="space-y-1 block">
                <span className="font-medium block" style={{ color: "var(--text-primary)" }}>
                  Thời lượng mỗi ngày (15–360 phút)
                </span>
                <input
                  type="number"
                  min={15}
                  max={360}
                  value={planMins}
                  onChange={(e) => setPlanMins(Math.min(360, Math.max(15, Number(e.target.value) || 45)))}
                  className="w-full px-3 py-2 rounded-xl focus:outline-none"
                  style={inputStyle}
                />
              </label>
            </div>

            <div className="flex justify-end pt-1">
              <button
                type="button"
                disabled={planGoal.trim().length < 3 || genPlan.isPending}
                onClick={() => {
                  const goalText = planGoal.trim();
                  genPlan.mutate(
                    {
                      goal: goalText,
                      days: planDays,
                      minutes_per_day: planMins,
                      conversation_id: planConvId || null,
                    },
                    {
                      onSuccess: () => {
                        setSelectedPlanGoal(goalText.slice(0, 70));
                        setPlanGoal("");
                      },
                    }
                  );
                }}
                className="inline-flex items-center justify-center gap-1.5 px-4 py-2 rounded-xl text-xs font-semibold text-white disabled:opacity-45 transition hover:brightness-110 cursor-pointer"
                style={{ background: "linear-gradient(135deg, #0ea5e9, #6366f1)" }}
              >
                {genPlan.isPending ? <Loader2 size={13} className="animate-spin" /> : <CalendarClock size={13} />}
                {genPlan.isPending ? "AI đang xếp lịch..." : "Tạo mục tiêu & AI chia lịch học"}
              </button>
            </div>
          </div>
        )}

        {goals.isLoading ? (
          <div className="space-y-2">
            {[1, 2].map((i) => (
              <div key={i} className="h-16 rounded-xl animate-pulse" style={{ background: "var(--bg-elevated)" }} />
            ))}
          </div>
        ) : goals.isError ? (
          <div className="flex items-center justify-between gap-3 p-4 rounded-xl text-xs" style={inputStyle}>
            <span>Không tải được danh sách mục tiêu.</span>
            <button
              type="button"
              onClick={() => goals.refetch()}
              className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg font-medium hover:bg-white/10"
              style={{ border: "1px solid var(--border-default)" }}
            >
              <RefreshCw size={12} /> Thử lại
            </button>
          </div>
        ) : (goals.data?.length ?? 0) === 0 ? (
          <p className="text-xs py-4 text-center" style={{ color: "var(--text-muted)" }}>
            Chưa có mục tiêu nào — hãy điền các ô ở trên và bấm <strong>Tạo mục tiêu</strong> để bắt đầu theo dõi.
          </p>
        ) : (
          <div className="space-y-2.5">
            {goals.data!.map((g) => (
              <div
                key={g.id}
                className="rounded-xl p-3.5 space-y-2"
                style={{ background: "var(--bg-secondary)", border: "1px solid var(--border-subtle)" }}
              >
                <div className="flex items-center justify-between gap-3">
                  <div className="min-w-0">
                    <p className="text-xs font-semibold flex flex-wrap items-center gap-1.5" style={{ color: "var(--text-primary)" }}>
                      {g.completed && <CheckCircle2 size={13} color="#4ade80" />}
                      <span className="truncate">{g.title}</span>
                      <span
                        className="px-2 py-0.5 rounded-full text-[10px] font-medium"
                        style={{ background: "rgba(109,94,252,0.16)", color: "#c4b5fd" }}
                      >
                        {PERIOD_LABEL[g.period] || g.period}
                      </span>
                      {g.completed && (
                        <span
                          className="px-2 py-0.5 rounded-full text-[10px] font-medium"
                          style={{ background: "rgba(74,222,128,0.16)", color: "#4ade80" }}
                        >
                          Đã hoàn thành
                        </span>
                      )}
                    </p>
                    <p className="text-[11px] mt-0.5" style={{ color: "var(--text-secondary)" }}>
                      {g.target_minutes > 0 && `Thời gian: ${g.current_minutes}/${g.target_minutes} phút`}
                      {g.target_quizzes > 0 && ` · Quiz: ${g.current_quizzes}/${g.target_quizzes} bài`}
                      {g.target_cards > 0 && ` · Thẻ ôn: ${g.current_cards ?? 0}/${g.target_cards} thẻ`}
                    </p>
                  </div>
                  <div className="flex items-center gap-2 flex-shrink-0">
                    <span className="text-xs font-bold" style={{ color: g.completed ? "#4ade80" : "#c4b5fd" }}>
                      {g.progress_percent}%
                    </span>
                    <button
                      type="button"
                      onClick={() => deleteGoal.mutate(g.id)}
                      title="Xóa mục tiêu"
                      className="p-2 rounded-lg hover:bg-red-500/15 transition"
                      style={{ color: "var(--text-muted)" }}
                    >
                      <Trash2 size={13} />
                    </button>
                  </div>
                </div>
                <div className="h-1.5 rounded-full overflow-hidden" style={{ background: "var(--bg-elevated)" }}>
                  <div
                    className="h-full rounded-full transition-all"
                    style={{
                      width: `${Math.min(100, g.progress_percent)}%`,
                      background: g.completed ? "#4ade80" : "linear-gradient(90deg, var(--accent-from), var(--accent-to))",
                    }}
                  />
                </div>
              </div>
            ))}
          </div>
        )}

        {/* Lịch học chi tiết theo từng mục tiêu do AI chia */}
        {planGroups.length > 0 && (
          <div className="pt-3 space-y-3" style={{ borderTop: "1px solid var(--border-subtle)" }}>
            <div className="flex flex-wrap items-center justify-between gap-2">
              <p className="text-xs font-semibold flex items-center gap-1.5" style={{ color: "#38bdf8" }}>
                <CalendarClock size={14} />
                Lịch học chi tiết theo từng mục tiêu (AI chia lịch)
              </p>
              <span className="text-[11px]" style={{ color: "var(--text-muted)" }}>
                Bấm vòng tròn để đánh dấu hoàn thành · Bấm buổi học để hỏi AI giảng bài ngay
              </span>
            </div>

            <div className="flex flex-wrap items-center gap-2">
              {planGroups.map((g) => {
                const isSelected = activePlanGroup?.goal === g.goal;
                return (
                  <button
                    key={g.goal}
                    type="button"
                    onClick={() => setSelectedPlanGoal(g.goal)}
                    className="inline-flex items-center gap-2 px-3 py-1.5 rounded-xl text-xs font-semibold transition cursor-pointer"
                    style={
                      isSelected
                        ? {
                            background: "rgba(56, 189, 248, 0.18)",
                            border: "1px solid rgba(56, 189, 248, 0.55)",
                            color: "#e0f2fe",
                          }
                        : {
                            background: "var(--bg-secondary)",
                            border: "1px solid var(--border-subtle)",
                            color: "var(--text-secondary)",
                          }
                    }
                  >
                    <span className="truncate max-w-[200px]">{g.goal}</span>
                    <span className="px-1.5 py-0.5 rounded-md text-[10px]" style={{ background: "rgba(255,255,255,0.08)" }}>
                      {g.done}/{g.items.length}
                    </span>
                  </button>
                );
              })}
            </div>

            {activePlanGroup && (
              <div className="space-y-2">
                <div className="flex flex-wrap items-center justify-between gap-2 px-0.5">
                  <p className="text-xs font-semibold" style={{ color: "#bae6fd" }}>
                    {activePlanGroup.goal} ({activePlanGroup.done}/{activePlanGroup.items.length} buổi hoàn thành)
                  </p>
                  <button
                    type="button"
                    disabled={delPlanByGoal.isPending}
                    onClick={() => delPlanByGoal.mutate(activePlanGroup.goal)}
                    className="inline-flex items-center gap-1 text-[11px] px-2.5 py-1 rounded-lg hover:bg-red-500/20 transition cursor-pointer"
                    style={{ color: "#fca5a5" }}
                  >
                    <Trash2 size={12} />
                    Xóa toàn bộ lịch mục tiêu này
                  </button>
                </div>

                {activePlanGroup.items.map((item) => {
                  const askPrompt = `Hãy giảng giải chi tiết và hướng dẫn tôi học phần "${item.topic}" (thuộc mục tiêu: ${activePlanGroup.goal}, thời lượng dự kiến ${item.duration_minutes} phút) kèm ví dụ minh họa và câu hỏi tự kiểm tra.`;
                  const targetUrl = item.conversation_id
                    ? `/chat/${item.conversation_id}?prompt=${encodeURIComponent(askPrompt)}`
                    : "/chat";
                  return (
                    <div
                      key={item.id}
                      className="rounded-xl px-3.5 py-2.5 flex items-center justify-between gap-3 transition hover:border-purple-400/50"
                      style={{ background: "var(--bg-secondary)", border: "1px solid var(--border-subtle)" }}
                    >
                      <button
                        type="button"
                        onClick={() => togglePlan.mutate(item.id)}
                        title={item.is_completed ? "Đánh dấu chưa hoàn thành" : "Đánh dấu đã hoàn thành"}
                        className="p-1 rounded-lg hover:bg-white/10 transition flex-shrink-0 cursor-pointer"
                      >
                        {item.is_completed ? (
                          <CheckCircle2 size={16} color="#4ade80" />
                        ) : (
                          <Circle size={16} color="#8f86e0" />
                        )}
                      </button>
                      <button
                        type="button"
                        onClick={() => router.push(targetUrl)}
                        title="Nhấn để mở trò chuyện AI về buổi học này"
                        className="flex-1 min-w-0 text-left group cursor-pointer"
                      >
                        <p
                          className={`text-xs font-semibold truncate group-hover:underline ${item.is_completed ? "line-through opacity-60" : ""}`}
                          style={{ color: "var(--text-primary)" }}
                        >
                          {item.topic}
                        </p>
                        <p className="text-[11px] mt-0.5 flex flex-wrap items-center gap-x-2 gap-y-0.5" style={{ color: "var(--text-muted)" }}>
                          <span>{item.scheduled_date} · {item.time_slot} · {item.duration_minutes} phút</span>
                          <span className="inline-flex items-center gap-0.5 font-medium" style={{ color: "#c4b5fd" }}>
                            Hỏi AI <ArrowRight size={10} />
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
                        <Trash2 size={13} />
                      </button>
                    </div>
                  );
                })}
              </div>
            )}
          </div>
        )}
      </section>
    </div>
  );
}
