import { useEffect, useRef } from "react";
import { useMutation, useQuery } from "@tanstack/react-query";
import api from "@/lib/api";
import type { ActivityType, ProgressDashboard } from "@/types/progress";

const tzOffset = () => -new Date().getTimezoneOffset(); // VN = 420

export const progressKey = (chatId: string, days: number) => ["progress-dashboard", chatId, days] as const;

/** Thống kê tiến độ của MỘT đoạn chat. */
export function useProgressDashboard(chatId: string, days: number) {
  return useQuery({
    queryKey: progressKey(chatId, days),
    queryFn: async () =>
      (
        await api.get<ProgressDashboard>("/progress/dashboard", {
          params: { conversation_id: chatId, days, tz_offset: tzOffset() },
        })
      ).data,
    refetchOnMount: "always",
  });
}

/** Gọi khi người dùng nộp bài quiz. Lỗi chỉ log, không làm phiền người dùng. */
export function useSubmitQuizAttempt() {
  return useMutation({
    mutationFn: async (p: {
      quiz_id: string;
      score: number;
      total_questions: number;
      answers?: Record<string, string>;
      duration_seconds?: number;
    }) => (await api.post("/progress/quiz-attempts", p)).data,
    onError: (e) => console.error("Không lưu được lượt làm quiz", e),
  });
}

/**
 * Đo thời gian học thực tế khi `enabled` = true (chỉ tính lúc tab đang hiển thị)
 * và gửi một StudySession khi tắt/unmount/ẩn tab. Bỏ qua phiên < 5 giây.
 */
export function useStudyTimer(activity: ActivityType, chatId?: string, enabled = true) {
  const acc = useRef(0);
  const last = useRef<number | null>(null);

  useEffect(() => {
    if (!enabled) return;

    const start = () => {
      if (last.current === null && document.visibilityState === "visible") last.current = Date.now();
    };
    const pause = () => {
      if (last.current !== null) {
        acc.current += Date.now() - last.current;
        last.current = null;
      }
    };
    const flush = () => {
      pause();
      const seconds = Math.round(acc.current / 1000);
      acc.current = 0;
      if (seconds >= 5) {
        api
          .post("/progress/sessions", {
            activity_type: activity,
            duration_seconds: Math.min(seconds, 14400),
            conversation_id: chatId,
          })
          .catch(() => {});
      }
    };
    const onVisibility = () => (document.visibilityState === "visible" ? start() : flush());

    start();
    document.addEventListener("visibilitychange", onVisibility);
    return () => {
      document.removeEventListener("visibilitychange", onVisibility);
      flush();
    };
  }, [activity, chatId, enabled]);
}