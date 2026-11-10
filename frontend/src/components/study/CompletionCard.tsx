"use client";

import Link from "next/link";
import type { LucideIcon } from "lucide-react";
import { ChevronRight, Loader2, Star } from "lucide-react";

export interface Suggestion {
  id: string;
  title: string;
  desc: string;
  icon: LucideIcon;
  color: string;
  href?: string; // có href thì là link, không thì là nút
  onClick?: () => void;
  primary?: boolean; // gợi ý nên làm nhất
  loading?: boolean;
  disabled?: boolean;
}

export interface Grade {
  emoji: string;
  title: string;
  message: string;
  stars: 1 | 2 | 3;
}

/** Xếp hạng theo phần trăm (0-100) */
export function gradeFor(percent: number): Grade {
  if (percent >= 90)
    return { emoji: "🏆", title: "Xuất sắc!", message: "Bạn nắm rất chắc nội dung này.", stars: 3 };
  if (percent >= 75)
    return { emoji: "🎉", title: "Làm tốt lắm!", message: "Chỉ còn vài chỗ nữa là hoàn hảo.", stars: 3 };
  if (percent >= 60)
    return { emoji: "👍", title: "Khá ổn!", message: "Ôn thêm một chút là bạn sẽ vững hơn.", stars: 2 };
  if (percent >= 40)
    return { emoji: "💪", title: "Cố lên!", message: "Bạn đã có nền tảng, cần củng cố thêm.", stars: 1 };
  return { emoji: "🌱", title: "Bắt đầu tốt!", message: "Ai cũng bắt đầu từ đây, hãy ôn lại rồi thử lần nữa.", stars: 1 };
}

const CONFETTI_COLORS = ["#6366f1", "#8b5cf6", "#f59e0b", "#22c55e", "#ec4899", "#3b82f6"];

function Confetti() {
  // Vị trí cố định theo chỉ số để không khác nhau giữa các lần render
  const pieces = Array.from({ length: 28 }, (_, i) => ({
    left: (i * 37) % 100,
    delay: ((i * 13) % 10) / 10,
    duration: 1.8 + ((i * 7) % 12) / 10,
    color: CONFETTI_COLORS[i % CONFETTI_COLORS.length],
    size: 6 + (i % 3) * 3,
  }));
  return (
    <div className="absolute inset-0 overflow-hidden pointer-events-none" aria-hidden>
      <style>{`@keyframes asa-confetti {
        0% { transform: translateY(-20px) rotate(0deg); opacity: 1; }
        100% { transform: translateY(320px) rotate(540deg); opacity: 0; }
      }`}</style>
      {pieces.map((p, i) => (
        <span
          key={i}
          style={{
            position: "absolute",
            top: 0,
            left: `${p.left}%`,
            width: p.size,
            height: p.size * 1.6,
            background: p.color,
            borderRadius: 2,
            animation: `asa-confetti ${p.duration}s ease-out ${p.delay}s 1 both`,
          }}
        />
      ))}
    </div>
  );
}

interface CompletionCardProps {
  grade: Grade;
  stats: { label: string; value: string }[];
  suggestions: Suggestion[];
  celebrate?: boolean; // bắn confetti
}

export function CompletionCard({ grade, stats, suggestions, celebrate }: CompletionCardProps) {
  return (
    <div
      className="relative rounded-3xl p-6 mb-6 animate-fade-in overflow-hidden"
      style={{
        background: "linear-gradient(135deg, rgba(99,102,241,0.18), rgba(139,92,246,0.12))",
        border: "1px solid rgba(99,102,241,0.4)",
      }}
    >
      {celebrate && <Confetti />}

      <div className="relative text-center">
        <div className="text-5xl mb-2">{grade.emoji}</div>
        <h2 className="text-2xl font-bold" style={{ color: "var(--text-primary)" }}>
          {grade.title}
        </h2>
        <p className="text-base mt-1" style={{ color: "var(--text-secondary)" }}>
          {grade.message}
        </p>

        <div className="flex justify-center gap-1.5 mt-4">
          {[1, 2, 3].map((n) => (
            <Star
              key={n}
              size={28}
              fill={n <= grade.stars ? "#fbbf24" : "none"}
              color={n <= grade.stars ? "#fbbf24" : "var(--border-strong)"}
            />
          ))}
        </div>

        <div className="flex justify-center gap-3 mt-5 flex-wrap">
          {stats.map((s) => (
            <div
              key={s.label}
              className="px-4 py-2.5 rounded-xl min-w-[96px]"
              style={{ background: "var(--bg-secondary)", border: "1px solid var(--border-default)" }}
            >
              <p className="text-xl font-bold" style={{ color: "var(--text-primary)" }}>
                {s.value}
              </p>
              <p className="text-xs mt-0.5" style={{ color: "var(--text-secondary)" }}>
                {s.label}
              </p>
            </div>
          ))}
        </div>
      </div>

      <p
        className="relative text-sm font-semibold uppercase tracking-widest mt-7 mb-3"
        style={{ color: "var(--text-secondary)" }}
      >
        Bạn muốn làm gì tiếp theo?
      </p>

      <div className="relative grid grid-cols-1 sm:grid-cols-2 gap-3">
        {suggestions.map((s) => {
          const Icon = s.icon;
          const style = {
            background: s.primary ? "linear-gradient(135deg, var(--accent-from), var(--accent-to))" : "var(--bg-secondary)",
            border: s.primary ? "1px solid transparent" : "1px solid var(--border-default)",
            opacity: s.disabled ? 0.5 : 1,
          };
          const body = (
            <>
              <div
                className="flex items-center justify-center w-10 h-10 rounded-xl flex-shrink-0"
                style={{ background: s.primary ? "rgba(255,255,255,0.2)" : `${s.color}22` }}
              >
                {s.loading ? (
                  <Loader2 size={18} className="animate-spin" color={s.primary ? "white" : s.color} />
                ) : (
                  <Icon size={18} color={s.primary ? "white" : s.color} />
                )}
              </div>
              <div className="flex-1 min-w-0 text-left">
                <p
                  className="text-[15px] font-semibold"
                  style={{ color: s.primary ? "white" : "var(--text-primary)" }}
                >
                  {s.title}
                </p>
                <p
                  className="text-xs mt-0.5"
                  style={{ color: s.primary ? "rgba(255,255,255,0.85)" : "var(--text-secondary)" }}
                >
                  {s.desc}
                </p>
              </div>
              <ChevronRight size={16} color={s.primary ? "white" : "var(--text-secondary)"} />
            </>
          );
          const cls = "flex items-center gap-3 p-3.5 rounded-2xl transition hover:brightness-110 w-full";

          return s.href && !s.disabled ? (
            <Link key={s.id} href={s.href} className={cls} style={style}>
              {body}
            </Link>
          ) : (
            <button
              key={s.id}
              type="button"
              onClick={s.onClick}
              disabled={s.disabled || s.loading}
              className={cls}
              style={style}
            >
              {body}
            </button>
          );
        })}
      </div>
    </div>
  );
}