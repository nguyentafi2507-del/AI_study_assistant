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

export interface StudyGoalItem {
  id: string;
  title: string;
  period: "daily" | "weekly" | "monthly";
  target_minutes: number;
  target_quizzes: number;
  target_cards: number;
  current_minutes: number;
  current_quizzes: number;
  progress_percent: number;
  is_active: boolean;
  created_at: string;
}

export interface BookmarkItem {
  id: string;
  title: string;
  content: string;
  conversation_id: string | null;
  tags: string[];
  created_at: string;
}

export interface TrashItem {
  id: string;
  item_type: "document" | "quiz" | "flashcards" | "learning_path";
  title: string;
  conversation_id: string | null;
  deleted_at: string | null;
}

export interface NotificationItem {
  id: string;
  type: string;
  title: string;
  body: string;
  url: string;
  level: "info" | "warning";
}

export interface CalendarDay {
  date: string;
  study_minutes: number;
  due_cards: number;
  deadlines: { id: string; title: string; url: string }[];
}

export interface EvaluationStats {
  total_runs: number;
  averages: {
    overall: number;
    groundedness: number;
    clarity: number;
    completeness: number;
    tool_accuracy: number;
  };
  recent: {
    id: string;
    query: string;
    tools_used: string[];
    overall_score: number;
    groundedness: number;
    clarity: number;
    completeness: number;
    feedback: string | null;
    created_at: string;
  }[];
}

export function useUserMemory() {
  return useQuery({
    queryKey: ["workspace", "memory"],
    queryFn: async () => (await api.get<UserMemoryData>("/workspace/memory")).data,
  });
}

export function useUpdateMemory() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: async (data: Partial<UserMemoryData>) => (await api.put("/workspace/memory", data)).data,
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["workspace", "memory"] });
      toast.success("Đã lưu hồ sơ & bộ nhớ AI Agent");
    },
  });
}

export function useGlobalSearch(query: string) {
  return useQuery({
    queryKey: ["workspace", "search", query],
    enabled: query.trim().length > 0,
    queryFn: async () => (await api.get("/workspace/search", { params: { q: query.trim() } })).data,
  });
}

export function useNotifications() {
  return useQuery({
    queryKey: ["workspace", "notifications"],
    refetchInterval: 60000,
    queryFn: async () =>
      (await api.get<{ unread_count: number; items: NotificationItem[] }>("/workspace/notifications")).data,
  });
}

export function useStudyCalendar(year: number, month: number) {
  const tzOffset = typeof window !== "undefined" ? -new Date().getTimezoneOffset() : 420;
  return useQuery({
    queryKey: ["workspace", "calendar", year, month],
    queryFn: async () =>
      (
        await api.get<{ year: number; month: number; days: Record<string, CalendarDay> }>("/workspace/calendar", {
          params: { year, month, tz_offset: tzOffset },
        })
      ).data,
  });
}

export function useStudyGoals() {
  return useQuery({
    queryKey: ["workspace", "goals"],
    queryFn: async () => (await api.get<StudyGoalItem[]>("/workspace/goals")).data,
  });
}

export function useCreateGoal() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: async (data: {
      title: string;
      period: "daily" | "weekly" | "monthly";
      target_minutes: number;
      target_quizzes: number;
      target_cards: number;
    }) => (await api.post("/workspace/goals", data)).data,
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["workspace", "goals"] });
      qc.invalidateQueries({ queryKey: ["workspace", "notifications"] });
      toast.success("Đã tạo mục tiêu học tập");
    },
  });
}

export function useDeleteGoal() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: async (id: string) => (await api.delete(`/workspace/goals/${id}`)).data,
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["workspace", "goals"] });
      toast.success("Đã xóa mục tiêu");
    },
  });
}

export function useBookmarks() {
  return useQuery({
    queryKey: ["workspace", "bookmarks"],
    queryFn: async () => (await api.get<BookmarkItem[]>("/workspace/bookmarks")).data,
  });
}

export function useCreateBookmark() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: async (data: { title: string; content: string; conversation_id?: string; tags?: string[] }) =>
      (await api.post("/workspace/bookmarks", data)).data,
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["workspace", "bookmarks"] });
      toast.success("Đã lưu vào Đánh dấu (Bookmark)");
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

export function useTrash() {
  return useQuery({
    queryKey: ["workspace", "trash"],
    queryFn: async () => (await api.get<TrashItem[]>("/workspace/trash")).data,
  });
}

export function useRestoreTrash() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: async (data: { item_type: TrashItem["item_type"]; item_id: string }) =>
      (await api.post("/workspace/trash/restore", data)).data,
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["workspace", "trash"] });
      qc.invalidateQueries({ queryKey: ["documents"] });
      qc.invalidateQueries({ queryKey: ["quizzes"] });
      qc.invalidateQueries({ queryKey: ["flashcard-sets"] });
      qc.invalidateQueries({ queryKey: ["learning-paths"] });
      toast.success("Đã khôi phục nội dung");
    },
  });
}

export function usePurgeTrash() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: async (data: { item_type: TrashItem["item_type"]; item_id: string }) =>
      (await api.delete("/workspace/trash/purge", { params: data })).data,
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["workspace", "trash"] });
      toast.success("Đã xóa vĩnh viễn");
    },
  });
}

export function useAgentEvaluations() {
  return useQuery({
    queryKey: ["workspace", "evaluations"],
    queryFn: async () => (await api.get<EvaluationStats>("/workspace/evaluations")).data,
  });
}
