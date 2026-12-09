import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import toast from "react-hot-toast";
import api from "@/lib/api";
import { Document } from "@/types/document";
import { DOCS_KEY } from "@/hooks/useDocuments";
import { useChatStore } from "@/store/chatStore";
import { useWorkspaceStore } from "@/store/workspaceStore";

export interface StudyWorkspace {
  id: string;
  user_id: string;
  name: string;
  description?: string | null;
  subject?: string | null;
  learning_goal?: string | null;
  created_at: string;
  updated_at: string;
  document_count: number;
  conversation_count: number;
  quiz_count: number;
  flashcard_set_count: number;
}

export interface WorkspaceConversation {
  id: string;
  workspace_id: string;
  user_id: string;
  title: string;
  created_at: string;
  updated_at: string;
}

export interface WorkspaceProgress {
  workspace_id: string;
  documents: number;
  conversations: number;
  quizzes: number;
  quiz_attempts: number;
  avg_quiz_score: number | null;
  flashcard_sets: number;
  flashcards: number;
  learning_paths: number;
  total_study_minutes: number;
}

export const WORKSPACES_KEY = ["study-workspaces"];
export const workspaceDetailKey = (id: string) => ["study-workspace", id];
export const workspaceDocsKey = (id: string) => ["study-workspace-docs", id];
export const workspaceConvsKey = (id: string) => ["study-workspace-convs", id];
export const workspaceProgressKey = (id: string) => ["study-workspace-progress", id];

export function useStudyWorkspaces() {
  return useQuery<StudyWorkspace[]>({
    queryKey: WORKSPACES_KEY,
    queryFn: async () => (await api.get<StudyWorkspace[]>("/workspaces")).data,
  });
}

export function useStudyWorkspace(workspaceId: string) {
  return useQuery<StudyWorkspace>({
    queryKey: workspaceDetailKey(workspaceId),
    queryFn: async () => (await api.get<StudyWorkspace>(`/workspaces/${workspaceId}`)).data,
    enabled: !!workspaceId,
  });
}

export interface RecentWorkspaceConversation {
  id: string;
  title: string;
  workspace_id: string;
  workspace_name: string;
  updated_at: string | null;
}

export function useRecentWorkspaceConversations() {
  return useQuery<RecentWorkspaceConversation[]>({
    queryKey: ["study-workspace-recent-convs"],
    queryFn: async () =>
      (await api.get<RecentWorkspaceConversation[]>("/workspaces/conversations/recent")).data,
    staleTime: 30_000,
  });
}

export function useWorkspaceByConversation(conversationId?: string | null) {
  return useQuery<StudyWorkspace | null>({
    queryKey: ["study-workspace-by-conv", conversationId],
    queryFn: async () =>
      (await api.get<StudyWorkspace | null>(`/workspaces/by-conversation/${conversationId}`)).data,
    enabled: !!conversationId,
    staleTime: 60_000,
  });
}

export function useCreateStudyWorkspace() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: async (payload: {
      name: string;
      subject?: string;
      description?: string;
      learning_goal?: string;
    }) => (await api.post<StudyWorkspace>("/workspaces", payload)).data,
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: WORKSPACES_KEY });
      toast.success("Đã tạo không gian học tập mới");
    },
    onError: () => toast.error("Không thể tạo không gian học tập"),
  });
}

export function useUpdateStudyWorkspace(workspaceId: string) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: async (payload: {
      name?: string;
      subject?: string;
      description?: string;
      learning_goal?: string;
    }) => (await api.patch<StudyWorkspace>(`/workspaces/${workspaceId}`, payload)).data,
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: WORKSPACES_KEY });
      qc.invalidateQueries({ queryKey: workspaceDetailKey(workspaceId) });
      toast.success("Đã cập nhật không gian học tập");
    },
    onError: () => toast.error("Cập nhật thất bại"),
  });
}

export function useDeleteStudyWorkspace() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: async (workspaceId: string) => {
      const res = await api.delete<{ success: boolean; deleted_conversation_ids?: string[] }>(
        `/workspaces/${workspaceId}`
      );
      return { workspaceId, deletedConversationIds: res.data?.deleted_conversation_ids ?? [] };
    },
    onSuccess: ({ workspaceId, deletedConversationIds }) => {
      // Nếu xóa đúng không gian đang mở thì tự thoát trạng thái đang mở
      const wsStore = useWorkspaceStore.getState();
      if (wsStore.activeWorkspaceId === workspaceId) {
        wsStore.clearActiveWorkspace();
      }
      // Xóa luôn các cuộc trò chuyện thuộc workspace đã xóa khỏi localStorage chatStore
      const chatStore = useChatStore.getState();
      for (const cid of deletedConversationIds) {
        chatStore.deleteConversation(cid);
      }
      qc.removeQueries({ queryKey: workspaceDetailKey(workspaceId) });
      qc.removeQueries({ queryKey: ["study-workspace-by-conv"] });
      qc.invalidateQueries({ queryKey: WORKSPACES_KEY });
      qc.invalidateQueries({ queryKey: ["study-workspace-recent-convs"] });
      toast.success("Đã xóa không gian học tập (tài liệu gốc vẫn giữ trong thư viện)");
    },
    onError: () => toast.error("Không thể xóa không gian học tập"),
  });
}

export function useWorkspaceDocuments(workspaceId: string) {
  return useQuery<Document[]>({
    queryKey: workspaceDocsKey(workspaceId),
    queryFn: async () => (await api.get<Document[]>(`/workspaces/${workspaceId}/documents`)).data,
    enabled: !!workspaceId,
    refetchInterval: (q) => {
      const list = q.state.data ?? [];
      return list.some((d) =>
        ["PENDING", "EXTRACTING", "CLASSIFYING", "PROCESSING"].includes(d.status)
      )
        ? 2500
        : false;
    },
  });
}

export function useUploadWorkspaceDocument(workspaceId: string) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: async (file: File) => {
      const form = new FormData();
      form.append("file", file);
      return (
        await api.post(`/workspaces/${workspaceId}/documents`, form, {
          headers: { "Content-Type": "multipart/form-data" },
          timeout: 120000,
        })
      ).data;
    },
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: workspaceDocsKey(workspaceId) });
      qc.invalidateQueries({ queryKey: workspaceDetailKey(workspaceId) });
      qc.invalidateQueries({ queryKey: WORKSPACES_KEY });
      qc.invalidateQueries({ queryKey: DOCS_KEY });
      toast.success("Đã tải tài liệu vào không gian học tập");
    },
    onError: (err: any) => {
      const detail = err?.response?.data?.detail;
      toast.error(typeof detail === "string" ? detail : "Tải tài liệu thất bại");
    },
  });
}

export function useAttachWorkspaceDocument(workspaceId: string) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: async (documentId: string) =>
      (await api.post(`/workspaces/${workspaceId}/documents/attach`, { document_id: documentId })).data,
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: workspaceDocsKey(workspaceId) });
      qc.invalidateQueries({ queryKey: workspaceDetailKey(workspaceId) });
      qc.invalidateQueries({ queryKey: WORKSPACES_KEY });
      toast.success("Đã gắn tài liệu vào không gian học tập");
    },
    onError: () => toast.error("Không thể gắn tài liệu"),
  });
}

export function useUnlinkWorkspaceDocument(workspaceId: string) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: async (documentId: string) =>
      (await api.delete(`/workspaces/${workspaceId}/documents/${documentId}`)).data,
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: workspaceDocsKey(workspaceId) });
      qc.invalidateQueries({ queryKey: workspaceDetailKey(workspaceId) });
      qc.invalidateQueries({ queryKey: WORKSPACES_KEY });
      toast.success("Đã gỡ tài liệu khỏi không gian (file gốc vẫn an toàn)");
    },
    onError: () => toast.error("Không thể gỡ tài liệu"),
  });
}

export function useWorkspaceConversations(workspaceId: string) {
  return useQuery<WorkspaceConversation[]>({
    queryKey: workspaceConvsKey(workspaceId),
    queryFn: async () =>
      (await api.get<WorkspaceConversation[]>(`/workspaces/${workspaceId}/conversations`)).data,
    enabled: !!workspaceId,
  });
}

export function useCreateWorkspaceConversation(workspaceId: string) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: async (payload: { title: string; id?: string }) =>
      (await api.post<WorkspaceConversation>(`/workspaces/${workspaceId}/conversations`, payload)).data,
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: workspaceConvsKey(workspaceId) });
      qc.invalidateQueries({ queryKey: workspaceDetailKey(workspaceId) });
      qc.invalidateQueries({ queryKey: WORKSPACES_KEY });
    },
    onError: () => toast.error("Không thể tạo cuộc trò chuyện"),
  });
}

export function useWorkspaceProgress(workspaceId: string) {
  return useQuery<WorkspaceProgress>({
    queryKey: workspaceProgressKey(workspaceId),
    queryFn: async () =>
      (await api.get<WorkspaceProgress>(`/workspaces/${workspaceId}/progress`)).data,
    enabled: !!workspaceId,
  });
}
