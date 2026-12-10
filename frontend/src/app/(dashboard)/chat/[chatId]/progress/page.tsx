"use client";

import { use, useState } from "react";
import Link from "next/link";
import {
  Activity,
  AlertTriangle,
  ArrowRight,
  Award,
  BarChart3,
  Brain,
  CheckCircle2,
  Clock,
  FileQuestion,
  Flame,
  FolderKanban,
  Loader2,
  Map,
  Sparkles,
  Target,
  TrendingUp,
} from "lucide-react";
import { useProgressDashboard } from "@/hooks/useProgress";
import { useWorkspaceByConversation } from "@/hooks/useStudyWorkspaces";

const DAY_OPTIONS = [7, 14, 30] as const;

const ACTIVITY_META: Record<string, { label: string; color: string }> = {
  chat: { label: "Trò chuyện AI", color: "#818cf8" },
  quiz: { label: "Làm Quiz", color: "#34d399" },
  flashcards: { label: "Ôn Flashcards", color: "#c084fc" },
  learning_path: { label: "Học theo Lộ trình", color: "#f472b6" },
  reading: { label: "Đọc tài liệu", color: "#60a5fa" },
  summary: { label: "Tóm tắt", color: "#fbbf24" },
};

const BOX_LABELS: Record<number, { name: string; color: string }> = {
  1: { name: "Hộp 1 · Mới học", color: "#f87171" },
  2: { name: "Hộp 2 · Đang nhớ", color: "#fb923c" },
  3: { name: "Hộp 3 · Khá vững", color: "#fbbf24" },
  4: { name: "Hộp 4 · Nhớ lâu", color: "#34d399" },
  5: { name: "Hộp 5 · Thành thạo", color: "#60a5fa" },
};

function formatDuration(minutes: number): string {
  if (minutes < 60) return `${Math.round(minutes)} phút`;
  const h = Math.floor(minutes / 60);
  const m = Math.round(minutes % 60);
  return m > 0 ? `${h}g ${m}p` : `${h} giờ`;
}

function scoreColor(pct: number): string {
  if (pct >= 80) return "#4ade80";
  if (pct >= 60) return "#fbbf24";
  return "#f87171";
}

function shortDate(iso: string): string {
  const parts = iso.split("-");
  return parts.length === 3 ? `${parts[2]}/${parts[1]}` : iso;
}

export default function ProgressPage({
  params,
}: {
  params: Promise<{ chatId: string }>;
}) {
  const { chatId } = use(params);
  const [days, setDays] = useState<number>(14);
  const { data, isLoading, isError } = useProgressDashboard(chatId, days);
  const { data: activeWorkspace } = useWorkspaceByConversation(chatId);

  if (isLoading) {
    return (
      <div className="h-full flex items-center justify-center gap-3 text-base" style={{ color: "var(--text-secondary)" }}>
        <Loader2 size={20} className="animate-spin" style={{ color: "#c4b5fd" }} />
        <span>Đang tải bảng thống kê học tập...</span>
      </div>
    );
  }

  if (isError || !data) {
    return (
      <div className="h-full flex items-center justify-center p-8">
        <div className="card-night p-8 text-center max-w-md space-y-3">
          <AlertTriangle size={32} className="mx-auto" style={{ color: "#fbbf24" }} />
          <p className="text-base font-semibold" style={{ color: "var(--text-primary)" }}>
            Không tải được dữ liệu thống kê
          </p>
          <p className="text-sm" style={{ color: "var(--text-secondary)" }}>
            Hãy thử làm mới trang hoặc bắt đầu một phiên học để hệ thống ghi nhận tiến độ.
          </p>
        </div>
      </div>
    );
  }

  const { summary, daily, leitner, due_cards } = data;
  const quizPerf = data.quiz_performance ?? {
    total_attempts: summary.total_quizzes,
    avg_percent: summary.avg_quiz_percent,
    best_percent: null,
    pass_rate: null,
    recent_attempts: [],
  };
  const activityBreakdown = data.activity_breakdown ?? [];
  const learningPaths = data.learning_paths ?? [];
  const mastery = data.knowledge_mastery ?? {
    overall_percent: summary.mastery_percent ?? 0,
    level_label: "Mới bắt đầu",
    topics: [],
  };
  const weaknesses = data.weaknesses ?? [];

  const maxDailyMin = Math.max(1, ...daily.map((d) => d.minutes));
  const totalCardsInBoxes = Math.max(1, leitner.reduce((acc, b) => acc + b.count, 0));

  return (
    <div className="h-full overflow-y-auto">
      <div className="max-w-6xl mx-auto px-3 sm:px-6 md:px-8 py-5 sm:py-7 space-y-5 sm:space-y-7">
        {/* ─── Header + Chọn khoảng ngày + Lối tắt điều hướng ─── */}
        <div className="flex flex-col lg:flex-row lg:items-center justify-between gap-4">
          <div className="space-y-1.5">
            <div className="flex flex-wrap items-center gap-2.5">
              <h1 className="text-2xl font-bold flex items-center gap-2.5" style={{ color: "var(--text-primary)" }}>
                <BarChart3 size={24} style={{ color: "#c4b5fd" }} />
                Thống kê & Phân tích học tập
              </h1>
              {activeWorkspace && (
                <Link
                  href={`/workspaces/${activeWorkspace.id}`}
                  className="inline-flex items-center gap-1.5 px-3 py-1 rounded-full text-xs font-semibold hover:opacity-90"
                  style={{
                    background: "rgba(109, 94, 252, 0.22)",
                    border: "1px solid rgba(167, 139, 250, 0.45)",
                    color: "#e9d5ff",
                  }}
                >
                  <FolderKanban size={13} />
                  Không gian: {activeWorkspace.name}
                </Link>
              )}
            </div>
            <p className="text-sm" style={{ color: "var(--text-secondary)" }}>
              Theo dõi toàn diện hiệu suất Quiz, thời lượng học, lộ trình, mức nắm vững và điểm yếu cần ôn bổ sung.
            </p>
          </div>

          <div
            className="inline-flex items-center gap-1 p-1 rounded-xl self-start lg:self-auto"
            style={{ background: "rgba(13,13,38,0.85)", border: "1px solid var(--border-default)" }}
          >
            {DAY_OPTIONS.map((d) => (
              <button
                key={d}
                type="button"
                onClick={() => setDays(d)}
                className="px-3.5 py-1.5 rounded-lg text-xs font-semibold transition cursor-pointer"
                style={
                  days === d
                    ? {
                        background: "linear-gradient(135deg, var(--accent-from), var(--accent-to))",
                        color: "#ffffff",
                      }
                    : { color: "var(--text-secondary)" }
                }
              >
                {d} ngày
              </button>
            ))}
          </div>
        </div>

        {/* ─── 1. P0: OVERVIEW ─── */}
        <section className="space-y-3">
          <SectionHeader
            badge="P0 · Tổng quan"
            title="Overview — Chỉ số học tập chính"
            subtitle="Tóm tắt nhanh nhịp độ và kết quả học tập hiện tại của bạn"
          />
          <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
            <KpiCard
              icon={Flame}
              accent="#fb923c"
              label="Chuỗi ngày học (Streak)"
              value={`${summary.current_streak} ngày`}
              sub={
                summary.studied_today
                  ? `Hôm nay đã học · Kỷ lục: ${summary.longest_streak} ngày`
                  : `Chưa học hôm nay · Kỷ lục: ${summary.longest_streak} ngày`
              }
            />
            <KpiCard
              icon={Clock}
              accent="#60a5fa"
              label="Tổng thời gian học"
              value={formatDuration(summary.total_minutes)}
              sub={`Trong ${days} ngày gần nhất`}
            />
            <KpiCard
              icon={FileQuestion}
              accent="#34d399"
              label="Điểm Quiz trung bình"
              value={summary.avg_quiz_percent != null ? `${summary.avg_quiz_percent}%` : "Chưa có"}
              sub={`${summary.total_quizzes} lượt làm bài kiểm tra`}
            />
            <KpiCard
              icon={Award}
              accent="#c084fc"
              label="Mức nắm vững kiến thức"
              value={`${mastery.overall_percent}%`}
              sub={`${mastery.level_label} · ${summary.due_cards_count} thẻ đến hạn ôn`}
            />
          </div>
        </section>

        {/* ─── 2. P0: QUIZ PERFORMANCE + 3. P0: LEARNING ACTIVITY ─── */}
        <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
          {/* P0: Quiz Performance */}
          <section className="card-night p-6 flex flex-col justify-between gap-5">
            <div className="space-y-4">
              <div className="flex items-start justify-between gap-3">
                <SectionHeader
                  badge="P0 · Hiệu suất Quiz"
                  title="Quiz Performance"
                  subtitle="Điểm số và xu hướng qua các lượt kiểm tra gần đây"
                  compact
                />
                <Link
                  href={`/chat/${chatId}/quiz`}
                  className="inline-flex items-center gap-1 px-3 py-1.5 rounded-lg text-xs font-semibold flex-shrink-0 transition hover:opacity-90"
                  style={{
                    background: "rgba(52, 211, 153, 0.16)",
                    border: "1px solid rgba(52, 211, 153, 0.4)",
                    color: "#6ee7b7",
                  }}
                >
                  Làm Quiz
                  <ArrowRight size={12} />
                </Link>
              </div>

              <div className="grid grid-cols-3 gap-3">
                <MiniStat
                  label="Trung bình"
                  value={quizPerf.avg_percent != null ? `${quizPerf.avg_percent}%` : "—"}
                  color="#6ee7b7"
                />
                <MiniStat
                  label="Cao nhất"
                  value={quizPerf.best_percent != null ? `${quizPerf.best_percent}%` : "—"}
                  color="#93c5fd"
                />
                <MiniStat
                  label="Tỷ lệ đạt (≥70%)"
                  value={quizPerf.pass_rate != null ? `${quizPerf.pass_rate}%` : "—"}
                  color="#d8b4fe"
                />
              </div>

              {quizPerf.recent_attempts.length === 0 ? (
                <EmptyBox
                  text="Chưa có lượt làm Quiz nào. Hãy tạo hoặc làm một bài Quiz để theo dõi xu hướng điểm."
                  href={`/chat/${chatId}/quiz`}
                  cta="Đi tới Quiz"
                />
              ) : (
                <>
                  {/* Biểu đồ cột xu hướng điểm */}
                  <div
                    className="rounded-xl p-4"
                    style={{ background: "rgba(8, 8, 24, 0.55)", border: "1px solid var(--border-subtle)" }}
                  >
                    <p className="text-xs font-medium mb-3" style={{ color: "var(--text-secondary)" }}>
                      Xu hướng điểm ({quizPerf.recent_attempts.length} lượt gần nhất)
                    </p>
                    <div className="flex items-stretch gap-2 h-36">
                      {quizPerf.recent_attempts.map((a, idx) => (
                        <div key={`${a.quiz_id}-${idx}`} className="flex-1 h-full flex flex-col items-center gap-1.5 min-w-0">
                          <span className="text-[11px] font-bold flex-shrink-0" style={{ color: scoreColor(a.percent) }}>
                            {Math.round(a.percent)}%
                          </span>
                          <div className="w-full flex-1 flex items-end">
                            <div
                              className="w-full rounded-t-md transition-all"
                              style={{
                                height: `${Math.max(10, a.percent)}%`,
                                background: scoreColor(a.percent),
                                opacity: 0.9,
                              }}
                              title={`${a.title}: ${a.score}/${a.total_questions} (${a.percent}%)`}
                            />
                          </div>
                          <span className="text-[10px] truncate w-full text-center flex-shrink-0" style={{ color: "var(--text-muted)" }}>
                            #{idx + 1}
                          </span>
                        </div>
                      ))}
                    </div>
                  </div>

                  {/* Danh sách lượt gần nhất */}
                  <div className="space-y-2 max-h-44 overflow-y-auto pr-1">
                    {[...quizPerf.recent_attempts].reverse().slice(0, 5).map((a, idx) => (
                      <div
                        key={`row-${a.quiz_id}-${idx}`}
                        className="flex items-center justify-between gap-3 px-3.5 py-2.5 rounded-xl"
                        style={{ background: "rgba(255,255,255,0.03)", border: "1px solid var(--border-subtle)" }}
                      >
                        <div className="min-w-0">
                          <p className="text-sm font-medium truncate" style={{ color: "var(--text-primary)" }}>
                            {a.title}
                          </p>
                          <p className="text-xs" style={{ color: "var(--text-muted)" }}>
                            {a.score}/{a.total_questions} câu đúng
                          </p>
                        </div>
                        <span
                          className="text-sm font-bold px-2.5 py-0.5 rounded-lg flex-shrink-0"
                          style={{
                            color: scoreColor(a.percent),
                            background: "rgba(255,255,255,0.05)",
                          }}
                        >
                          {a.percent}%
                        </span>
                      </div>
                    ))}
                  </div>
                </>
              )}
            </div>
          </section>

          {/* P0: Learning Activity */}
          <section className="card-night p-6 flex flex-col justify-between gap-5">
            <div className="space-y-4">
              <SectionHeader
                badge="P0 · Hoạt động học tập"
                title="Learning Activity"
                subtitle={`Thời lượng học mỗi ngày (${days} ngày qua) và phân bổ theo hình thức học`}
                compact
              />

              {/* Biểu đồ cột thời gian học theo ngày */}
              <div
                className="rounded-xl p-4"
                style={{ background: "rgba(8, 8, 24, 0.55)", border: "1px solid var(--border-subtle)" }}
              >
                <div className="flex items-center justify-between text-xs mb-3" style={{ color: "var(--text-secondary)" }}>
                  <span>Phút học mỗi ngày</span>
                  <span>Cao nhất: {Math.round(maxDailyMin)} phút</span>
                </div>
                <div className="flex items-stretch gap-1.5 h-36">
                  {daily.map((d) => {
                    const pct = d.minutes > 0 ? Math.max(12, (d.minutes / maxDailyMin) * 100) : 5;
                    return (
                      <div key={d.date} className="flex-1 h-full flex flex-col items-center gap-1 min-w-0">
                        <span className="text-[10px] h-3.5 leading-none flex-shrink-0" style={{ color: d.minutes > 0 ? "#c4b5fd" : "transparent" }}>
                          {d.minutes > 0 ? `${Math.round(d.minutes)}p` : "0"}
                        </span>
                        <div className="w-full flex-1 flex items-end">
                          <div
                            className="w-full rounded-t-md transition-all"
                            style={{
                              height: `${pct}%`,
                              background:
                                d.minutes > 0
                                  ? "linear-gradient(180deg, #a78bfa, #6d5efc)"
                                  : "rgba(255,255,255,0.10)",
                            }}
                            title={`${shortDate(d.date)}: ${d.minutes} phút`}
                          />
                        </div>
                        {days <= 14 && (
                          <span className="text-[10px] flex-shrink-0" style={{ color: "var(--text-muted)" }}>
                            {shortDate(d.date).split("/")[0]}
                          </span>
                        )}
                      </div>
                    );
                  })}
                </div>
              </div>

              {/* Phân bổ thời gian theo loại hoạt động */}
              <div className="space-y-2.5">
                <p className="text-xs font-semibold uppercase tracking-wider" style={{ color: "var(--text-muted)" }}>
                  Phân bổ theo hoạt động
                </p>
                {activityBreakdown.length === 0 ? (
                  <p className="text-sm py-3" style={{ color: "var(--text-secondary)" }}>
                    Hệ thống tự động ghi nhận thời gian khi bạn trò chuyện AI, làm Quiz, ôn Flashcards hoặc học theo Lộ trình.
                  </p>
                ) : (
                  activityBreakdown.map((item) => {
                    const meta = ACTIVITY_META[item.activity_type] ?? {
                      label: item.activity_type,
                      color: "#a78bfa",
                    };
                    return (
                      <div key={item.activity_type} className="space-y-1">
                        <div className="flex items-center justify-between text-xs">
                          <span className="font-medium" style={{ color: "var(--text-primary)" }}>
                            {meta.label}{" "}
                            <span style={{ color: "var(--text-muted)" }}>({item.sessions} phiên)</span>
                          </span>
                          <span className="font-semibold" style={{ color: "var(--text-secondary)" }}>
                            {formatDuration(item.minutes)} · {item.percent}%
                          </span>
                        </div>
                        <div className="h-2 rounded-full overflow-hidden" style={{ background: "rgba(255,255,255,0.07)" }}>
                          <div
                            className="h-full rounded-full"
                            style={{ width: `${Math.max(4, item.percent)}%`, background: meta.color }}
                          />
                        </div>
                      </div>
                    );
                  })
                )}
              </div>
            </div>
          </section>
        </div>

        {/* ─── 4. P0: LEARNING PATH PROGRESS ─── */}
        <section className="card-night p-6 space-y-4">
          <div className="flex flex-wrap items-start justify-between gap-3">
            <SectionHeader
              badge="P0 · Tiến độ lộ trình"
              title="Learning Path Progress"
              subtitle={
                summary.total_steps
                  ? `Đã hoàn thành ${summary.completed_steps ?? 0}/${summary.total_steps} chặng học tập`
                  : "Theo dõi từng chặng học và mở nhanh bài giảng tiếp theo"
              }
              compact
            />
            <Link
              href={`/chat/${chatId}/learning-path`}
              className="inline-flex items-center gap-1.5 px-3.5 py-2 rounded-xl text-xs font-semibold text-white transition hover:opacity-90"
              style={{ background: "linear-gradient(135deg, var(--accent-from), var(--accent-to))" }}
            >
              <Map size={13} />
              Mở Lộ trình học
            </Link>
          </div>

          {learningPaths.length === 0 ? (
            <EmptyBox
              text="Chưa có lộ trình học nào trong phiên này. Tạo lộ trình 4–8 chặng để AI dẫn dắt bạn học từng bước."
              href={`/chat/${chatId}/learning-path`}
              cta="Tạo lộ trình học"
            />
          ) : (
            <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
              {learningPaths.map((lp) => (
                <div
                  key={lp.id}
                  className="rounded-xl p-4 space-y-3"
                  style={{ background: "rgba(8, 8, 24, 0.55)", border: "1px solid var(--border-default)" }}
                >
                  <div className="flex items-start justify-between gap-3">
                    <div className="min-w-0">
                      <h3 className="text-sm font-bold truncate" style={{ color: "var(--text-primary)" }}>
                        {lp.title}
                      </h3>
                      <p className="text-xs line-clamp-1 mt-0.5" style={{ color: "var(--text-secondary)" }}>
                        Mục tiêu: {lp.goal}
                      </p>
                    </div>
                    <span
                      className="text-xs font-bold px-2.5 py-1 rounded-lg flex-shrink-0"
                      style={{
                        background: "rgba(109, 94, 252, 0.22)",
                        color: "#e9d5ff",
                      }}
                    >
                      {lp.progress_percent}%
                    </span>
                  </div>

                  <div className="space-y-1.5">
                    <div className="h-2.5 rounded-full overflow-hidden" style={{ background: "rgba(255,255,255,0.08)" }}>
                      <div
                        className="h-full rounded-full transition-all"
                        style={{
                          width: `${Math.max(4, lp.progress_percent)}%`,
                          background: "linear-gradient(90deg, #6d5efc, #c084fc)",
                        }}
                      />
                    </div>
                    <div className="flex items-center justify-between text-xs" style={{ color: "var(--text-secondary)" }}>
                      <span>
                        Hoàn thành: <strong style={{ color: "var(--text-primary)" }}>{lp.completed_steps}/{lp.total_steps}</strong> chặng
                      </span>
                      {lp.next_step_topic ? (
                        <span className="truncate max-w-[220px]" title={lp.next_step_topic}>
                          Tiếp theo: <strong style={{ color: "#f0abfc" }}>{lp.next_step_topic}</strong>
                        </span>
                      ) : (
                        <span className="inline-flex items-center gap-1" style={{ color: "#4ade80" }}>
                          <CheckCircle2 size={12} /> Đã hoàn thành!
                        </span>
                      )}
                    </div>
                  </div>
                </div>
              ))}
            </div>
          )}
        </section>

        {/* ─── 5. P1: KNOWLEDGE MASTERY + 6. P1: WEAKNESS ANALYSIS ─── */}
        <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
          {/* P1: Knowledge Mastery */}
          <section className="card-night p-6 space-y-5">
            <div className="flex items-start justify-between gap-3">
              <SectionHeader
                badge="P1 · Mức nắm vững"
                title="Knowledge Mastery"
                subtitle="Đánh giá độ thành thạo kiến thức qua Leitner SRS, Quiz và Lộ trình"
                compact
              />
              <Link
                href={`/chat/${chatId}/flashcards`}
                className="inline-flex items-center gap-1 px-3 py-1.5 rounded-lg text-xs font-semibold flex-shrink-0"
                style={{
                  background: "rgba(192, 132, 252, 0.16)",
                  border: "1px solid rgba(192, 132, 252, 0.4)",
                  color: "#e9d5ff",
                }}
              >
                Ôn thẻ ({due_cards.length})
              </Link>
            </div>

            {/* Thanh mức độ thành thạo tổng */}
            <div
              className="rounded-xl p-4 space-y-2.5"
              style={{
                background: "linear-gradient(135deg, rgba(109,94,252,0.16), rgba(160,107,255,0.08))",
                border: "1px solid rgba(167, 139, 250, 0.35)",
              }}
            >
              <div className="flex items-baseline justify-between">
                <span className="text-sm font-semibold" style={{ color: "var(--text-primary)" }}>
                  Cấp độ hiện tại: <span style={{ color: "#e9d5ff" }}>{mastery.level_label}</span>
                </span>
                <span className="text-xl font-bold" style={{ color: "#c4b5fd" }}>
                  {mastery.overall_percent}%
                </span>
              </div>
              <div className="h-3 rounded-full overflow-hidden" style={{ background: "rgba(8,8,24,0.7)" }}>
                <div
                  className="h-full rounded-full transition-all"
                  style={{
                    width: `${Math.max(4, mastery.overall_percent)}%`,
                    background: "linear-gradient(90deg, #6d5efc, #34d399)",
                  }}
                />
              </div>
            </div>

            {/* Phân bố 5 hộp Leitner */}
            <div className="space-y-2">
              <p className="text-xs font-semibold uppercase tracking-wider" style={{ color: "var(--text-muted)" }}>
                Phân bố trí nhớ 5 hộp Leitner ({summary.total_cards} thẻ)
              </p>
              {leitner.map((b) => {
                const info = BOX_LABELS[b.box] ?? { name: `Hộp ${b.box}`, color: "#a78bfa" };
                const pct = summary.total_cards > 0 ? Math.round((b.count / totalCardsInBoxes) * 100) : 0;
                return (
                  <div key={b.box} className="flex items-center gap-3 text-xs">
                    <span className="w-32 flex-shrink-0 font-medium" style={{ color: "var(--text-secondary)" }}>
                      {info.name}
                    </span>
                    <div className="flex-1 h-2.5 rounded-full overflow-hidden" style={{ background: "rgba(255,255,255,0.07)" }}>
                      <div
                        className="h-full rounded-full"
                        style={{ width: `${b.count > 0 ? Math.max(6, pct) : 0}%`, background: info.color }}
                      />
                    </div>
                    <span className="w-16 text-right font-semibold" style={{ color: "var(--text-primary)" }}>
                      {b.count} thẻ
                    </span>
                  </div>
                );
              })}
            </div>

            {/* Theo từng chủ đề */}
            {mastery.topics.length > 0 && (
              <div className="space-y-2 pt-1">
                <p className="text-xs font-semibold uppercase tracking-wider" style={{ color: "var(--text-muted)" }}>
                  Nắm vững theo từng chủ đề / học liệu
                </p>
                <div className="space-y-2 max-h-48 overflow-y-auto pr-1">
                  {mastery.topics.map((t, idx) => (
                    <div
                      key={`${t.title}-${idx}`}
                      className="flex items-center justify-between gap-3 px-3.5 py-2.5 rounded-xl"
                      style={{ background: "rgba(255,255,255,0.03)", border: "1px solid var(--border-subtle)" }}
                    >
                      <div className="min-w-0">
                        <p className="text-sm font-medium truncate" style={{ color: "var(--text-primary)" }}>
                          {t.title}
                        </p>
                        <p className="text-xs" style={{ color: "var(--text-muted)" }}>
                          {t.detail}
                        </p>
                      </div>
                      <span className="text-sm font-bold flex-shrink-0" style={{ color: scoreColor(t.mastery_percent) }}>
                        {t.mastery_percent}%
                      </span>
                    </div>
                  ))}
                </div>
              </div>
            )}
          </section>

          {/* P1: Weakness Analysis */}
          <section className="card-night p-6 flex flex-col justify-between gap-5">
            <div className="space-y-4">
              <div className="flex items-start justify-between gap-3">
                <SectionHeader
                  badge="P1 · Phân tích điểm yếu"
                  title="Weakness Analysis"
                  subtitle="Tự động phát hiện lỗ hổng kiến thức và gợi ý hành động ôn tập ngay"
                  compact
                />
                <Link
                  href={`/chat/${chatId}/adaptive`}
                  className="inline-flex items-center gap-1 px-3 py-1.5 rounded-lg text-xs font-semibold flex-shrink-0"
                  style={{
                    background: "rgba(109, 94, 252, 0.2)",
                    border: "1px solid rgba(167, 139, 250, 0.4)",
                    color: "#e9d5ff",
                  }}
                >
                  <Sparkles size={12} />
                  Học thích ứng
                </Link>
              </div>

              {weaknesses.length === 0 ? (
                <div
                  className="rounded-xl p-6 text-center space-y-2"
                  style={{
                    background: "rgba(34, 197, 94, 0.08)",
                    border: "1px solid rgba(34, 197, 94, 0.28)",
                  }}
                >
                  <CheckCircle2 size={28} className="mx-auto" style={{ color: "#4ade80" }} />
                  <p className="text-sm font-bold" style={{ color: "var(--text-primary)" }}>
                    Chưa phát hiện điểm yếu nghiêm trọng!
                  </p>
                  <p className="text-xs" style={{ color: "var(--text-secondary)" }}>
                    Hãy tiếp tục duy trì nhịp độ học hoặc thử thách bản thân với bài Mock Exam trong mục Học thích ứng.
                  </p>
                </div>
              ) : (
                <div className="space-y-3">
                  {weaknesses.map((w, idx) => {
                    const sevStyle =
                      w.severity === "high"
                        ? {
                            bg: "rgba(239, 68, 68, 0.10)",
                            border: "rgba(248, 113, 113, 0.35)",
                            badgeBg: "rgba(239, 68, 68, 0.22)",
                            badgeColor: "#fca5a5",
                            badgeText: "Cần ôn ngay",
                          }
                        : w.severity === "medium"
                          ? {
                              bg: "rgba(245, 158, 11, 0.10)",
                              border: "rgba(251, 191, 36, 0.35)",
                              badgeBg: "rgba(245, 158, 11, 0.22)",
                              badgeColor: "#fde68a",
                              badgeText: "Nên cải thiện",
                            }
                          : {
                              bg: "rgba(96, 165, 250, 0.10)",
                              border: "rgba(96, 165, 250, 0.3)",
                              badgeBg: "rgba(96, 165, 250, 0.2)",
                              badgeColor: "#bfdbfe",
                              badgeText: "Gợi ý",
                            };

                    return (
                      <div
                        key={`${w.category}-${idx}`}
                        className="rounded-xl p-4 space-y-2.5"
                        style={{ background: sevStyle.bg, border: `1px solid ${sevStyle.border}` }}
                      >
                        <div className="flex items-start justify-between gap-2">
                          <h3 className="text-sm font-bold leading-snug" style={{ color: "var(--text-primary)" }}>
                            {w.title}
                          </h3>
                          <span
                            className="px-2 py-0.5 rounded-full text-[11px] font-semibold flex-shrink-0"
                            style={{ background: sevStyle.badgeBg, color: sevStyle.badgeColor }}
                          >
                            {sevStyle.badgeText}
                          </span>
                        </div>
                        <p className="text-xs leading-relaxed" style={{ color: "var(--text-secondary)" }}>
                          {w.detail}
                        </p>
                        <Link
                          href={`/chat/${chatId}/${w.action_slug}`}
                          className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg text-xs font-semibold text-white transition hover:opacity-90"
                          style={{ background: "linear-gradient(135deg, var(--accent-from), var(--accent-to))" }}
                        >
                          {w.action_label}
                          <ArrowRight size={12} />
                        </Link>
                      </div>
                    );
                  })}
                </div>
              )}
            </div>

            {/* Thao tác nhanh xuống Adaptive Learning */}
            <div
              className="rounded-xl p-4 flex items-center justify-between gap-3"
              style={{ background: "rgba(8, 8, 24, 0.55)", border: "1px solid var(--border-subtle)" }}
            >
              <div className="flex items-center gap-2.5 min-w-0">
                <Target size={18} className="flex-shrink-0" style={{ color: "#f0abfc" }} />
                <div className="min-w-0">
                  <p className="text-xs font-semibold" style={{ color: "var(--text-primary)" }}>
                    Muốn AI tự tạo bài tập bù lỗ hổng?
                  </p>
                  <p className="text-xs truncate" style={{ color: "var(--text-muted)" }}>
                    Mở Phòng học thích ứng để luyện bài tập tương tác & Mock Exam.
                  </p>
                </div>
              </div>
              <Link
                href={`/chat/${chatId}/adaptive`}
                className="px-3 py-1.5 rounded-lg text-xs font-semibold flex-shrink-0 hover:bg-white/10"
                style={{ color: "#e9d5ff", border: "1px solid var(--border-default)" }}
              >
                Mở →
              </Link>
            </div>
          </section>
        </div>
      </div>
    </div>
  );
}

function SectionHeader({
  badge,
  title,
  subtitle,
  compact = false,
}: {
  badge: string;
  title: string;
  subtitle: string;
  compact?: boolean;
}) {
  return (
    <div className="space-y-1">
      <span
        className="inline-block px-2.5 py-0.5 rounded-full text-[11px] font-bold tracking-wide"
        style={{
          background: "rgba(109, 94, 252, 0.18)",
          border: "1px solid rgba(167, 139, 250, 0.35)",
          color: "#d8b4fe",
        }}
      >
        {badge}
      </span>
      <h2
        className={compact ? "text-base font-bold" : "text-lg font-bold"}
        style={{ color: "var(--text-primary)" }}
      >
        {title}
      </h2>
      <p className="text-xs leading-relaxed" style={{ color: "var(--text-secondary)" }}>
        {subtitle}
      </p>
    </div>
  );
}

function KpiCard({
  icon: Icon,
  accent,
  label,
  value,
  sub,
}: {
  icon: typeof Flame;
  accent: string;
  label: string;
  value: string;
  sub: string;
}) {
  return (
    <div className="card-night p-5 space-y-2.5">
      <div className="flex items-center justify-between gap-2">
        <span className="text-xs font-semibold" style={{ color: "var(--text-secondary)" }}>
          {label}
        </span>
        <span
          className="w-8 h-8 rounded-xl flex items-center justify-center flex-shrink-0"
          style={{ background: `${accent}22`, border: `1px solid ${accent}44` }}
        >
          <Icon size={16} style={{ color: accent }} />
        </span>
      </div>
      <p className="text-2xl font-extrabold tracking-tight" style={{ color: "var(--text-primary)" }}>
        {value}
      </p>
      <p className="text-xs leading-snug" style={{ color: "var(--text-muted)" }}>
        {sub}
      </p>
    </div>
  );
}

function MiniStat({ label, value, color }: { label: string; value: string; color: string }) {
  return (
    <div
      className="rounded-xl px-3 py-2.5"
      style={{ background: "rgba(8, 8, 24, 0.55)", border: "1px solid var(--border-subtle)" }}
    >
      <p className="text-[11px] font-medium" style={{ color: "var(--text-muted)" }}>
        {label}
      </p>
      <p className="text-lg font-bold mt-0.5" style={{ color }}>
        {value}
      </p>
    </div>
  );
}

function EmptyBox({ text, href, cta }: { text: string; href: string; cta: string }) {
  return (
    <div
      className="rounded-xl p-5 text-center space-y-3"
      style={{ background: "rgba(8, 8, 24, 0.45)", border: "1px dashed var(--border-default)" }}
    >
      <p className="text-sm" style={{ color: "var(--text-secondary)" }}>
        {text}
      </p>
      <Link
        href={href}
        className="inline-flex items-center gap-1.5 px-3.5 py-2 rounded-xl text-xs font-semibold text-white"
        style={{ background: "linear-gradient(135deg, var(--accent-from), var(--accent-to))" }}
      >
        {cta}
        <ArrowRight size={12} />
      </Link>
    </div>
  );
}
