"use client";

import { useState } from "react";
import Link from "next/link";
import {
  Calendar as CalendarIcon,
  CheckCircle2,
  ChevronLeft,
  ChevronRight,
  Loader2,
  Plus,
  RefreshCw,
  Target,
  Trash2,
} from "lucide-react";
import { useCreateGoal, useDeleteGoal, useStudyCalendar, useStudyGoals } from "@/hooks/useWorkspace";

const inputStyle = {
  background: "var(--bg-elevated)",
  border: "1px solid var(--border-default)",
  color: "var(--text-primary)",
};

const PERIOD_LABEL: Record<string, string> = {
  daily: "Hôm nay",
  weekly: "Tuần này (từ T2)",
  monthly: "Tháng này",
};

export function CalendarGoalsTab() {
  const now = new Date();
  const [year, setYear] = useState(now.getFullYear());
  const [month, setMonth] = useState(now.getMonth() + 1);
  const calendar = useStudyCalendar(year, month, true);

  const goals = useStudyGoals(true);
  const createGoal = useCreateGoal();
  const deleteGoal = useDeleteGoal();

  const [goalTitle, setGoalTitle] = useState("");
  const [goalPeriod, setGoalPeriod] = useState<"daily" | "weekly" | "monthly">("daily");
  const [goalMins, setGoalMins] = useState(30);
  const [goalQuizzes, setGoalQuizzes] = useState(1);
  const [goalCards, setGoalCards] = useState(10);

  const shiftMonth = (delta: number) => {
    const d = new Date(year, month - 1 + delta, 1);
    setYear(d.getFullYear());
    setMonth(d.getMonth() + 1);
  };

  const daysInMonth = new Date(year, month, 0).getDate();
  const firstWeekday = (new Date(year, month - 1, 1).getDay() + 6) % 7; // Thứ Hai = 0
  const calDays = calendar.data?.days ?? {};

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
      <section className="card-night p-5 space-y-4">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div>
            <h2 className="text-sm font-semibold flex items-center gap-2" style={{ color: "var(--text-primary)" }}>
              <CalendarIcon size={16} color="#c4b5fd" />
              Lịch học &amp; Ôn tập — Tháng {month}/{year}
            </h2>
            <p className="text-xs mt-0.5" style={{ color: "var(--text-muted)" }}>
              Đầu tuần tính từ Thứ Hai · đồng bộ theo múi giờ trình duyệt của bạn.
            </p>
          </div>
          <div className="flex items-center gap-1.5">
            <button
              type="button"
              onClick={() => shiftMonth(-1)}
              aria-label="Tháng trước"
              className="p-2 rounded-lg hover:bg-white/10 transition"
              style={{ border: "1px solid var(--border-default)", color: "var(--text-secondary)" }}
            >
              <ChevronLeft size={15} />
            </button>
            <button
              type="button"
              onClick={() => shiftMonth(1)}
              aria-label="Tháng sau"
              className="p-2 rounded-lg hover:bg-white/10 transition"
              style={{ border: "1px solid var(--border-default)", color: "var(--text-secondary)" }}
            >
              <ChevronRight size={15} />
            </button>
          </div>
        </div>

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
          <div className="overflow-x-auto">
            <div className="min-w-[540px]">
              <div className="grid grid-cols-7 gap-1.5 text-center text-[11px] font-medium mb-1.5" style={{ color: "var(--text-muted)" }}>
                {["T2", "T3", "T4", "T5", "T6", "T7", "CN"].map((d) => (
                  <div key={d} className="py-1">{d}</div>
                ))}
              </div>
              <div className="grid grid-cols-7 gap-1.5">
                {Array.from({ length: firstWeekday }).map((_, i) => (
                  <div key={`pad-${i}`} className="h-20 rounded-xl opacity-25" style={{ background: "var(--bg-secondary)" }} />
                ))}
                {Array.from({ length: daysInMonth }, (_, i) => i + 1).map((dayNum) => {
                  const key = `${year}-${String(month).padStart(2, "0")}-${String(dayNum).padStart(2, "0")}`;
                  const info = calDays[key];
                  return (
                    <div
                      key={key}
                      className="min-h-[80px] rounded-xl p-2 flex flex-col justify-between text-[11px]"
                      style={{
                        background: info ? "rgba(109,94,252,0.10)" : "var(--bg-secondary)",
                        border: info ? "1px solid rgba(160,140,255,0.32)" : "1px solid var(--border-subtle)",
                      }}
                    >
                      <span className="font-semibold" style={{ color: "var(--text-primary)" }}>{dayNum}</span>
                      {info && (
                        <div className="space-y-0.5 text-[10px]">
                          {info.study_minutes > 0 && (
                            <p style={{ color: "#4ade80" }}>{info.study_minutes} phút</p>
                          )}
                          {info.due_cards > 0 && (
                            <p style={{ color: "#fbbf24" }}>{info.due_cards} thẻ ôn</p>
                          )}
                          {info.deadlines.slice(0, 1).map((dl) => (
                            <Link key={dl.id} href={dl.url} className="block truncate underline" style={{ color: "#c4b5fd" }}>
                              {dl.title}
                            </Link>
                          ))}
                        </div>
                      )}
                    </div>
                  );
                })}
              </div>
            </div>
          </div>
        )}
      </section>

      {/* ─── Khối 2: Mục tiêu học tập ─── */}
      <section id="goals-section" className="card-night p-5 space-y-4">
        <div>
          <h2 className="text-sm font-semibold flex items-center gap-2" style={{ color: "var(--text-primary)" }}>
            <Target size={16} color="#4ade80" />
            Mục tiêu học tập
          </h2>
          <p className="text-xs mt-0.5" style={{ color: "var(--text-muted)" }}>
            Tiến độ tính theo hoạt động thực tế trong đúng kỳ hiện tại (cần ít nhất 1 chỉ tiêu &gt; 0).
          </p>
        </div>

        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-6 gap-2.5">
          <input
            type="text"
            maxLength={200}
            value={goalTitle}
            onChange={(e) => setGoalTitle(e.target.value)}
            placeholder="Tên mục tiêu (vd: Ôn Toán mỗi ngày)"
            className="sm:col-span-2 px-3 py-2 rounded-xl text-xs focus:outline-none"
            style={inputStyle}
          />
          <select
            value={goalPeriod}
            onChange={(e) => setGoalPeriod(e.target.value as "daily" | "weekly" | "monthly")}
            className="px-3 py-2 rounded-xl text-xs focus:outline-none"
            style={inputStyle}
          >
            <option value="daily">Hằng ngày</option>
            <option value="weekly">Hằng tuần (từ T2)</option>
            <option value="monthly">Hằng tháng</option>
          </select>
          <input
            type="number"
            min={0}
            max={10000}
            value={goalMins}
            onChange={(e) => setGoalMins(Number(e.target.value) || 0)}
            placeholder="Phút"
            title="Số phút học mục tiêu"
            className="px-3 py-2 rounded-xl text-xs focus:outline-none"
            style={inputStyle}
          />
          <input
            type="number"
            min={0}
            max={500}
            value={goalQuizzes}
            onChange={(e) => setGoalQuizzes(Number(e.target.value) || 0)}
            placeholder="Quiz"
            title="Số bài Quiz mục tiêu"
            className="px-3 py-2 rounded-xl text-xs focus:outline-none"
            style={inputStyle}
          />
          <button
            type="button"
            disabled={!canCreateGoal || createGoal.isPending}
            onClick={handleCreateGoal}
            className="inline-flex items-center justify-center gap-1.5 px-3.5 py-2 rounded-xl text-xs font-semibold text-white disabled:opacity-45 transition hover:brightness-110"
            style={{ background: "linear-gradient(135deg, var(--accent-from), var(--accent-to))" }}
          >
            {createGoal.isPending ? <Loader2 size={13} className="animate-spin" /> : <Plus size={13} />}
            Thêm
          </button>
        </div>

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
            Chưa có mục tiêu nào — hãy thêm mục tiêu đầu tiên ở trên để theo dõi tiến độ học mỗi ngày.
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
                    <p className="text-xs font-semibold flex items-center gap-1.5" style={{ color: "var(--text-primary)" }}>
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
                      {g.target_quizzes > 0 && ` · Quiz: ${g.current_quizzes}/${g.target_quizzes}`}
                      {g.target_cards > 0 && ` · Thẻ: ${g.current_cards ?? 0}/${g.target_cards}`}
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
      </section>
    </div>
  );
}
