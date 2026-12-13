import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import toast from "react-hot-toast";
import api from "@/lib/api";

export interface UserMemoryData {
  learning_goal: string;
  level: "beginner" | "intermediate" | "advanced";
  learning_style: string;
  preferred_language: "vi" | "en" | "ja" | "ko" | "zh";
  interests: string[];
  notes: string;
  updated_at: string | null;
}

export type GoalPeriod = "daily" | "every_3_days" | "weekly" | "biweekly" | "monthly" | "quarterly";

export interface StudyGoalItem {
  id: string;
  title: string;
  period: GoalPeriod;
  target_minutes: number;
  target_quizzes: number;
  target_cards: number;
  current_minutes: number;
  current_quizzes: number;
  current_cards?: number;
  progress_percent: number;
  completed?: boolean;
  is_active: boolean;
  created_at: string;
}

export interface BookmarkItem {
  id: string;
  title: string;
  content: string;
  conversation_id: string | null;
  conversation_exists?: boolean;
  tags: string[];
  created_at: string;
}

export interface TrashItem {
  id: string;
  item_type: "document" | "quiz" | "flashcards" | "learning_path";
  title: string;
  conversation_id: string | null;
  workspace_name?: string | null;
  deleted_at: string | null;
}

export interface NotificationItem {
  id: string;
  type: string;
  title: string;
  body: string;
  url: string;
  workspace_id?: string | null;
  workspace_name?: string | null;
  conversation_id?: string | null;
  is_today?: boolean;
  level: "info" | "warning";
}

export interface CalendarDay {
  date: string;
  study_minutes: number;
  due_cards: number;
  deadlines: { id: string; title: string; url: string }[];
  ai_plans?: {
    id: string;
    goal: string;
    topic: string;
    time_slot: string;
    duration_minutes: number;
    is_completed: boolean;
    conversation_id: string;
    url: string;
  }[];
  goals?: {
    id: string;
    title: string;
    period: GoalPeriod;
    progress_percent: number;
    completed: boolean;
    target_minutes: number;
    current_minutes: number;
    target_quizzes: number;
    current_quizzes: number;
    target_cards: number;
    current_cards: number;
    is_period_end: boolean;
  }[];
}

function getClientTzOffset(): number {
  return typeof window !== "undefined" ? -new Date().getTimezoneOffset() : 420;
}

export function useUserMemory(enabled = true) {
  return useQuery({
    queryKey: ["workspace", "memory"],
    enabled,
    queryFn: async () => (await api.get<UserMemoryData>("/workspace/memory")).data,
  });
}

export function useUpdateMemory() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: async (data: Partial<UserMemoryData>) => (await api.put("/workspace/memory", data)).data,
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["workspace", "memory"] });
      toast.success("Đã lưu hồ sơ & bộ nhớ AI");
    },
    onError: () => {
      toast.error("Không thể lưu bộ nhớ AI, vui lòng kiểm tra lại dữ liệu.");
    },
  });
}

export function useGlobalSearch(query: string) {
  const trimmed = query.trim();
  return useQuery({
    queryKey: ["workspace", "search", trimmed],
    enabled: trimmed.length >= 2,
    queryFn: async () => (await api.get("/workspace/search", { params: { q: trimmed } })).data,
  });
}

export function useNotifications() {
  const tzOffset = getClientTzOffset();
  return useQuery({
    queryKey: ["workspace", "notifications", tzOffset],
    refetchInterval: 60000,
    queryFn: async () =>
      (
        await api.get<{ unread_count: number; items: NotificationItem[] }>("/workspace/notifications", {
          params: { tz_offset: tzOffset },
        })
      ).data,
  });
}

export function useStudyCalendar(year: number, month: number, enabled = true) {
  const tzOffset = getClientTzOffset();
  return useQuery({
    queryKey: ["workspace", "calendar", year, month, tzOffset],
    enabled,
    queryFn: async () =>
      (
        await api.get<{ year: number; month: number; days: Record<string, CalendarDay> }>("/workspace/calendar", {
          params: { year, month, tz_offset: tzOffset },
        })
      ).data,
  });
}

export function useStudyGoals(enabled = true) {
  const tzOffset = getClientTzOffset();
  return useQuery({
    queryKey: ["workspace", "goals", tzOffset],
    enabled,
    queryFn: async () =>
      (await api.get<StudyGoalItem[]>("/workspace/goals", { params: { tz_offset: tzOffset } })).data,
  });
}

export function useCreateGoal() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: async (data: {
      title: string;
      period: GoalPeriod;
      target_minutes: number;
      target_quizzes: number;
      target_cards: number;
    }) => (await api.post("/workspace/goals", data)).data,
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["workspace", "goals"] });
      qc.invalidateQueries({ queryKey: ["workspace", "calendar"] });
      qc.invalidateQueries({ queryKey: ["workspace", "notifications"] });
      toast.success("Đã tạo mục tiêu học tập & gắn vào lịch");
    },
    onError: (err: any) => {
      const msg = err?.response?.data?.detail;
      toast.error(typeof msg === "string" ? msg : "Không thể tạo mục tiêu, vui lòng kiểm tra lại chỉ tiêu.");
    },
  });
}

export function useDeleteGoal() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: async (id: string) => (await api.delete(`/workspace/goals/${id}`)).data,
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["workspace", "goals"] });
      qc.invalidateQueries({ queryKey: ["workspace", "calendar"] });
      qc.invalidateQueries({ queryKey: ["workspace", "notifications"] });
      toast.success("Đã xóa mục tiêu");
    },
  });
}

export function useBookmarks(enabled = true) {
  return useQuery({
    queryKey: ["workspace", "bookmarks"],
    enabled,
    queryFn: async () => (await api.get<BookmarkItem[]>("/workspace/bookmarks")).data,
  });
}

export function useCreateBookmark() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: async (data: { title: string; content: string; conversation_id?: string; tags?: string[] }) =>
      (await api.post("/workspace/bookmarks", data)).data,
    onSuccess: (res: any) => {
      qc.invalidateQueries({ queryKey: ["workspace", "bookmarks"] });
      toast.success(res?.deduplicated ? "Nội dung này đã có trong Đánh dấu" : "Đã lưu vào Đánh dấu");
    },
  });
}

export function useDeleteBookmark() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: async (id: string) => (await api.delete(`/workspace/bookmarks/${id}`)).data,
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["workspace", "bookmarks"] });
      toast.success("Đã xóa đánh dấu");
    },
  });
}

export function useTrash(enabled = true) {
  return useQuery({
    queryKey: ["workspace", "trash"],
    enabled,
    queryFn: async () => (await api.get<TrashItem[]>("/workspace/trash")).data,
  });
}

export function useRestoreTrash() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: async (data: { item_type: TrashItem["item_type"]; item_id: string }) =>
      (await api.post<{ success: boolean; warning?: string | null }>("/workspace/trash/restore", data)).data,
    onSuccess: (res) => {
      qc.invalidateQueries({ queryKey: ["workspace", "trash"] });
      qc.invalidateQueries({ queryKey: ["documents"] });
      qc.invalidateQueries({ queryKey: ["quizzes"] });
      qc.invalidateQueries({ queryKey: ["flashcard-sets"] });
      qc.invalidateQueries({ queryKey: ["learning-paths"] });
      toast.success(res?.warning || "Đã khôi phục nội dung");
    },
  });
}

export function usePurgeTrash() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: async (data: { item_type: TrashItem["item_type"]; item_id: string }) =>
      (
        await api.delete<{ success: boolean; cleanup_complete?: boolean; cleanup_warnings?: string[] }>(
          "/workspace/trash/purge",
          { params: data }
        )
      ).data,
    onSuccess: (res) => {
      qc.invalidateQueries({ queryKey: ["workspace", "trash"] });
      if (res?.cleanup_warnings && res.cleanup_warnings.length > 0) {
        toast.error(`Đã xóa bản ghi nhưng có cảnh báo dọn dẹp: ${res.cleanup_warnings.join(" ")}`);
      } else {
        toast.success("Đã xóa vĩnh viễn và dọn sạch dữ liệu liên quan");
      }
    },
  });
}
