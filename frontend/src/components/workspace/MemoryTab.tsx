"use client";

import { useEffect, useState } from "react";
import { Brain, Clock, Globe, Loader2, RefreshCw, Save } from "lucide-react";
import { useUpdateMemory, useUserMemory } from "@/hooks/useWorkspace";
import { formatDate } from "@/lib/utils";

const inputStyle = {
  background: "var(--bg-elevated)",
  border: "1px solid var(--border-default)",
  color: "var(--text-primary)",
};

export function MemoryTab() {
  const memory = useUserMemory(true);
  const updateMemory = useUpdateMemory();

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

  const handleSave = () => {
    updateMemory.mutate({
      learning_goal: memGoal.trim().slice(0, 500),
      level: memLevel,
      learning_style: memStyle,
      preferred_language: memLang,
      interests: memInterests
        .split(",")
        .map((x) => x.trim().slice(0, 50))
        .filter(Boolean)
        .slice(0, 15),
      notes: memNotes.trim().slice(0, 1000),
    });
  };

  if (memory.isLoading) {
    return (
      <div className="card-night p-5 space-y-3">
        {[1, 2, 3].map((i) => (
          <div key={i} className="h-12 rounded-xl animate-pulse" style={{ background: "var(--bg-elevated)" }} />
        ))}
      </div>
    );
  }

  if (memory.isError) {
    return (
      <div className="card-night p-5 flex items-center justify-between gap-3 text-xs">
        <span>Không tải được hồ sơ Bộ nhớ AI.</span>
        <button
          type="button"
          onClick={() => memory.refetch()}
          className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg font-medium hover:bg-white/10"
          style={{ border: "1px solid var(--border-default)" }}
        >
          <RefreshCw size={12} /> Thử lại
        </button>
      </div>
    );
  }

  return (
    <section className="card-night p-5 space-y-4">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div>
          <h2 className="text-sm font-semibold flex items-center gap-2" style={{ color: "var(--text-primary)" }}>
            <Brain size={16} color="#c4b5fd" />
            Bộ nhớ AI &amp; Ngôn ngữ mặc định
          </h2>
          <p className="text-xs mt-0.5" style={{ color: "var(--text-muted)" }}>
            Hồ sơ này giúp AI cá nhân hóa cách giảng giải và ngôn ngữ trả lời mặc định cho mọi cuộc trò chuyện.
            Bạn luôn có thể chỉnh sửa hoặc xóa thông tin mà AI tự ghi nhận.
          </p>
        </div>
        {memory.data?.updated_at && (
          <span
            className="inline-flex items-center gap-1 text-[11px] px-2.5 py-1 rounded-full"
            style={{ background: "var(--bg-secondary)", border: "1px solid var(--border-subtle)", color: "var(--text-muted)" }}
          >
            <Clock size={11} />
            Cập nhật gần nhất: {formatDate(memory.data.updated_at)}
          </span>
        )}
      </div>

      <div className="grid grid-cols-1 md:grid-cols-2 gap-4 text-xs">
        <label className="space-y-1.5 block">
          <span className="font-medium" style={{ color: "var(--text-secondary)" }}>
            Mục tiêu học tập (tối đa 500 ký tự)
          </span>
          <input
            type="text"
            maxLength={500}
            value={memGoal}
            onChange={(e) => setMemGoal(e.target.value)}
            placeholder="Ví dụ: Đạt điểm A môn Trí tuệ nhân tạo"
            className="w-full px-3 py-2 rounded-xl focus:outline-none"
            style={inputStyle}
          />
        </label>

        <label className="space-y-1.5 block">
          <span className="font-medium flex items-center gap-1" style={{ color: "var(--text-secondary)" }}>
            <Globe size={12} /> Ngôn ngữ trả lời mặc định
          </span>
          <select
            value={memLang}
            onChange={(e) => setMemLang(e.target.value as "vi" | "en" | "ja" | "ko" | "zh")}
            className="w-full px-3 py-2 rounded-xl focus:outline-none"
            style={inputStyle}
          >
            <option value="vi">Tiếng Việt (mặc định)</option>
            <option value="en">English</option>
            <option value="ja">日本語</option>
            <option value="ko">한국어</option>
            <option value="zh">中文</option>
          </select>
        </label>

        <label className="space-y-1.5 block">
          <span className="font-medium" style={{ color: "var(--text-secondary)" }}>
            Trình độ hiện tại
          </span>
          <select
            value={memLevel}
            onChange={(e) => setMemLevel(e.target.value as "beginner" | "intermediate" | "advanced")}
            className="w-full px-3 py-2 rounded-xl focus:outline-none"
            style={inputStyle}
          >
            <option value="beginner">Mới bắt đầu (Beginner)</option>
            <option value="intermediate">Trung cấp (Intermediate)</option>
            <option value="advanced">Nâng cao (Advanced)</option>
          </select>
        </label>

        <label className="space-y-1.5 block">
          <span className="font-medium" style={{ color: "var(--text-secondary)" }}>
            Phong cách học ưa thích
          </span>
          <select
            value={memStyle}
            onChange={(e) => setMemStyle(e.target.value)}
            className="w-full px-3 py-2 rounded-xl focus:outline-none"
            style={inputStyle}
          >
            <option value="step_by_step">Giải thích từng bước chi tiết</option>
            <option value="visual_examples">Nhiều ví dụ trực quan</option>
            <option value="concise_summary">Cô đọng, đi thẳng trọng tâm</option>
            <option value="socratic">Hỏi đáp gợi mở</option>
          </select>
        </label>

        <label className="space-y-1.5 block md:col-span-2">
          <span className="font-medium" style={{ color: "var(--text-secondary)" }}>
            Chủ đề quan tâm (phân cách bằng dấu phẩy, tối đa 15 mục)
          </span>
          <input
            type="text"
            value={memInterests}
            onChange={(e) => setMemInterests(e.target.value)}
            placeholder="Toán rời rạc, Reinforcement Learning, Python..."
            className="w-full px-3 py-2 rounded-xl focus:outline-none"
            style={inputStyle}
          />
        </label>

        <label className="space-y-1.5 block md:col-span-2">
          <span className="font-medium" style={{ color: "var(--text-secondary)" }}>
            Ghi chú thêm cho AI (tối đa 1000 ký tự)
          </span>
          <textarea
            rows={3}
            maxLength={1000}
            value={memNotes}
            onChange={(e) => setMemNotes(e.target.value)}
            placeholder="Ví dụ: Hay nhầm dấu khi tính tích phân, thích có bài tập tự kiểm tra ngắn..."
            className="w-full px-3 py-2 rounded-xl focus:outline-none resize-y"
            style={inputStyle}
          />
        </label>
      </div>

      <div className="flex justify-end">
        <button
          type="button"
          disabled={updateMemory.isPending}
          onClick={handleSave}
          className="inline-flex items-center gap-1.5 px-4 py-2 rounded-xl text-xs font-semibold text-white hover:brightness-110 transition disabled:opacity-50"
          style={{ background: "linear-gradient(135deg, var(--accent-from), var(--accent-to))" }}
        >
          {updateMemory.isPending ? <Loader2 size={13} className="animate-spin" /> : <Save size={13} />}
          Lưu bộ nhớ AI
        </button>
      </div>
    </section>
  );
}
