"use client";

import { use, useState } from "react";
import Link from "next/link";
import { BarChart3, Brain, Clock, FileQuestion, Flame, Loader2, MessageSquare, Target } from "lucide-react";
import { useProgressDashboard } from "@/hooks/useProgress";
import type { HistoryItem } from "@/types/progress";

const BOX_COLORS = ["#ef4444", "#f59e0b", "#eab308", "#84cc16", "#22c55e"];
const BOX_LABEL = ["Hộp 1 · mỗi ngày", "Hộp 2 · 2 ngày", "Hộp 3 · 4 ngày", "Hộp 4 · 8 ngày", "Hộp 5 · 16 ngày"];
const ACTIVITY_LABEL: Record<string, string> = {
  quiz: "Làm quiz",
  flashcards: "Ôn flashcard",
  reading: "Đọc bài",
  summary: "Tóm tắt",
  learning_path: "Lộ trình học",
  chat: "Chat với AI",
};

function formatDuration(seconds: number): string {
  if (seconds < 60) return `${seconds} giây`;
  const m = Math.round(seconds / 60);
  return m < 60 ? `${m} phút` : `${Math.floor(m / 60)} giờ ${m % 60} phút`;
}

function StatCard({
  icon: Icon,
  color,
  label,
  value,
  hint,
}: {
  icon: typeof Flame;
  color: string;
  label: string;
  value: string;
  hint?: string;
}) {
  return (
    <div className="card-night card-night-hover p-5">
      <div className="flex items-center gap-2 mb-3">
        <div
          className="w-8 h-8 rounded-lg flex items-center justify-center"
          style={{ background: `${color}22`, border: `1px solid ${color}44` }}
        >
          <Icon size={15} style={{ color }} />
        </div>
        <span className="text-sm font-medium" style={{ color: "var(--text-secondary)" }}>
          {label}
        </span>
      </div>
      <p className="text-3xl font-bold" style={{ color: "var(--text-primary)" }}>
        {value}
      </p>
      {hint && (
        <p className="text-xs mt-1" style={{ color: "var(--text-secondary)" }}>
          {hint}
        </p>
      )}
    </div>
  );
}

function HistoryRow({ item }: { item: HistoryItem }) {
  const Icon =
    item.activity_type === "quiz"
      ? FileQuestion
      : item.activity_type === "flashcards"
        ? Brain
        : item.activity_type === "chat"
          ? MessageSquare
          : Clock;
  const when = new Date(item.occurred_at).toLocaleString("vi-VN", {
    day: "2-digit",
    month: "2-digit",
    hour: "2-digit",
    minute: "2-digit",
  });
  return (
    <li className="flex items-start gap-3 py-3" style={{ borderBottom: "1px solid var(--border-default)" }}>
      <div
        className="flex items-center justify-center w-8 h-8 rounded-lg flex-shrink-0"
        style={{ background: "var(--bg-tertiary)" }}
      >
        <Icon size={15} style={{ color: "var(--accent-from)" }} />
      </div>
      <div className="flex-1 min-w-0">
        <p className="text-sm font-medium truncate" style={{ color: "var(--text-primary)" }}>
          {item.kind === "quiz" ? item.title : ACTIVITY_LABEL[item.activity_type] ?? item.activity_type}
        </p>
        <p className="text-xs mt-0.5" style={{ color: "var(--text-secondary)" }}>
          {[item.detail, item.duration_seconds > 0 ? formatDuration(item.duration_seconds) : null]
            .filter(Boolean)
            .join(" · ")}
        </p>
      </div>
      <span className="text-xs flex-shrink-0" style={{ color: "var(--text-secondary)" }}>
        {when}
      </span>
    </li>
  );
}

export default function ProgressPage({ params }: { params: Promise<{ chatId: string }> }) {
  const { chatId } = use(params);
  const [days, setDays] = useState(14);
  const { data, isLoading, isError } = useProgressDashboard(chatId, days);

  const maxMinutes = Math.max(1, ...(data?.daily.map((d) => d.minutes) ?? [1]));
  const maxBox = Math.max(1, ...(data?.leitner.map((b) => b.count) ?? [1]));
  const s = data?.summary;

  return (
    <div className="h-full overflow-y-auto px-8 py-8 animate-fade-in">
      <div className="max-w-5xl mx-auto">
        <div
          className="rounded-3xl px-6 py-5 mb-6 flex items-center gap-4"
          style={{
            background:
              "radial-gradient(360px 200px at 90% 30%, rgba(244,114,182,0.20), transparent 70%), linear-gradient(135deg, rgba(28,27,74,0.75), rgba(13,13,38,0.88))",
            border: "1px solid var(--border-default)",
          }}
        >
          <div
            className="flex items-center justify-center w-12 h-12 rounded-2xl flex-shrink-0"
            style={{ background: "rgba(244,114,182,0.16)", border: "1px solid rgba(244,114,182,0.35)" }}
          >
            <BarChart3 size={22} style={{ color: "#f472b6" }} />
          </div>
          <div>
            <h1 className="text-2xl font-bold" style={{ color: "var(--text-primary)" }}>
              Tiến độ học tập
            </h1>
            <p className="text-sm mt-0.5" style={{ color: "var(--text-secondary)" }}>
              Chuỗi ngày học, biểu đồ thời gian và phân phối thẻ Leitner của cuộc trò chuyện này
            </p>
          </div>
        </div>

        {isLoading && <Loader2 size={18} className="animate-spin" style={{ color: "var(--text-secondary)" }} />}
        {isError && (
          <p className="text-sm" style={{ color: "var(--error)" }}>
            Không tải được dữ liệu tiến độ.
          </p>
        )}

        {data && s && (
          <div className="space-y-6">
            {/* ─── Thẻ số liệu ─── */}
            <div className="grid grid-cols-2 lg:grid-cols-4 gap-4">
              <StatCard
                icon={Flame}
                color="#f97316"
                label="Chuỗi ngày học"
                value={`${s.current_streak} ngày`}
                hint={
                  s.studied_today
                    ? `Kỷ lục: ${s.longest_streak} ngày`
                    : s.current_streak > 0
                      ? "Học hôm nay để giữ chuỗi!"
                      : `Kỷ lục: ${s.longest_streak} ngày`
                }
              />
              <StatCard icon={Clock} color="#60a5fa" label="Tổng thời gian học" value={formatDuration(s.total_minutes * 60)} />
              <StatCard
                icon={Target}
                color="#fbbf24"
                label="Điểm quiz trung bình"
                value={s.avg_quiz_percent !== null ? `${s.avg_quiz_percent}%` : "—"}
                hint={`${s.total_quizzes} lượt làm bài`}
              />
              <StatCard
                icon={Brain}
                color="#4ade80"
                label="Thẻ nhớ vững"
                value={`${s.mastered_cards}/${s.total_cards}`}
                hint="Từ Hộp 3 trở lên"
              />
            </div>

            {/* ─── Biểu đồ thời gian học ─── */}
            <div className="card-night p-5">
              <div className="flex items-center justify-between mb-4">
                <h2 className="font-semibold" style={{ color: "var(--text-primary)" }}>
                  Thời gian học (phút/ngày)
                </h2>
                <div className="flex gap-1">
                  {[7, 14, 30].map((d) => (
                    <button
                      key={d}
                      onClick={() => setDays(d)}
                      className="px-3 py-1 rounded-lg text-xs font-medium"
                      style={{
                        background: days === d ? "rgba(99,102,241,0.25)" : "var(--bg-tertiary)",
                        color: days === d ? "var(--text-primary)" : "var(--text-secondary)",
                      }}
                    >
                      {d} ngày
                    </button>
                  ))}
                </div>
              </div>
              <div className="flex items-end gap-1 h-40">
                {data.daily.map((d) => (
                  <div
                    key={d.date}
                    className="flex-1 h-full flex flex-col justify-end items-center"
                    title={`${d.date}: ${d.minutes} phút`}
                  >
                    <div
                      className="w-full rounded-t-md transition-all"
                      style={{
                        height: `${(d.minutes / maxMinutes) * 100}%`,
                        minHeight: d.minutes > 0 ? 4 : 2,
                        background:
                          d.minutes > 0
                            ? "linear-gradient(180deg, var(--accent-from), var(--accent-to))"
                            : "var(--bg-elevated)",
                      }}
                    />
                  </div>
                ))}
              </div>
              <div className="flex justify-between text-xs mt-2" style={{ color: "var(--text-secondary)" }}>
                <span>{data.daily[0]?.date.slice(5).replace("-", "/")}</span>
                <span>Hôm nay</span>
              </div>
            </div>

            <div className="grid lg:grid-cols-2 gap-6">
              {/* ─── Phân phối Leitner ─── */}
              <div className="card-night p-5">
                <h2 className="font-semibold mb-4" style={{ color: "var(--text-primary)" }}>
                  Phân phối thẻ theo hộp Leitner
                </h2>
                {s.total_cards === 0 ? (
                  <p className="text-sm" style={{ color: "var(--text-secondary)" }}>
                    Chưa có thẻ nào. Hãy tạo bộ flashcard để bắt đầu.
                  </p>
                ) : (
                  <div className="space-y-3">
                    {data.leitner.map((b) => (
                      <div key={b.box}>
                        <div className="flex justify-between text-xs mb-1" style={{ color: "var(--text-secondary)" }}>
                          <span>{BOX_LABEL[b.box - 1]}</span>
                          <span>{b.count} thẻ</span>
                        </div>
                        <div className="h-3 rounded-full overflow-hidden" style={{ background: "var(--bg-elevated)" }}>
                          <div
                            className="h-full rounded-full transition-all duration-500"
                            style={{ width: `${(b.count / maxBox) * 100}%`, background: BOX_COLORS[b.box - 1] }}
                          />
                        </div>
                      </div>
                    ))}
                  </div>
                )}
              </div>

              {/* ─── Thẻ cần ôn hôm nay ─── */}
              <div className="card-night p-5">
                <h2 className="font-semibold mb-1" style={{ color: "var(--text-primary)" }}>
                  Thẻ cần ôn hôm nay
                </h2>
                <p className="text-xs mb-3" style={{ color: "var(--text-secondary)" }}>
                  {s.due_cards_count > 0
                    ? `${s.due_cards_count} thẻ đã đến hạn`
                    : s.total_cards > 0
                      ? "Bạn đã ôn xong tất cả 🎉"
                      : "Chưa có thẻ nào"}
                </p>
                <ul className="space-y-2 max-h-64 overflow-y-auto pr-1">
                  {data.due_cards.map((c) => (
                    <li key={c.card_id}>
                      <Link
                        href={`/chat/${chatId}/flashcards`}
                        className="block px-3 py-2.5 rounded-xl text-sm hover:brightness-125 transition"
                        style={{ background: "var(--bg-tertiary)", border: "1px solid var(--border-default)" }}
                      >
                        <p className="font-medium truncate" style={{ color: "var(--text-primary)" }}>
                          {c.front}
                        </p>
                        <p className="text-xs mt-0.5 truncate" style={{ color: "var(--text-secondary)" }}>
                          {c.set_title} · Hộp {c.box}
                        </p>
                      </Link>
                    </li>
                  ))}
                </ul>
              </div>
            </div>

            {/* ─── Lịch sử ─── */}
            <div className="card-night p-5">
              <h2 className="font-semibold mb-1" style={{ color: "var(--text-primary)" }}>
                Lịch sử học tập gần đây
              </h2>
              {data.history.length === 0 ? (
                <p className="text-sm mt-2" style={{ color: "var(--text-secondary)" }}>
                  Chưa có hoạt động nào. Hãy làm quiz hoặc ôn flashcard để bắt đầu ghi nhận.
                </p>
              ) : (
                <ul>
                  {data.history.map((h, i) => (
                    <HistoryRow key={`${h.occurred_at}-${i}`} item={h} />
                  ))}
                </ul>
              )}
            </div>
          </div>
        )}
      </div>
    </div>
  );
}