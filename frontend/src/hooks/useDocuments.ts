"use client";

import { useMemo, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import toast from "react-hot-toast";
import api from "@/lib/api";

export type DocumentStatus =
  | "PENDING"
  | "EXTRACTING"
  | "CLASSIFYING"
  | "AWAITING_APPROVAL"
  | "CLASSIFICATION_FAILED"
  | "PROCESSING"
  | "READY"
  | "REJECTED"
  | "ERROR";

export const IN_PROGRESS_STATUSES = new Set<string>([
  "PENDING",
  "EXTRACTING",
  "CLASSIFYING",
  "PROCESSING",
]);

export interface DocumentItem {
  id: string;
  title: string;
  status: DocumentStatus;
  approval_status?: "PENDING" | "APPROVED" | "REJECTED";
  conversation_id?: string | null;
  page_count?: number | null;
  error_message?: string | null;
  classification?: "RELEVANT" | "POSSIBLY_RELEVANT" | "IRRELEVANT" | null;
  relevance_score?: number | null;
  detected_topics?: string[] | null;
  classification_explanation?: string | null;
  suggested_workspace_id?: string | null;
  suggested_workspace_name?: string | null;
  created_at?: string;
}

export const DOCS_KEY = ["documents"];

function getErrorMessage(error: any, fallback: string): string {
  if (!error?.response) return "Không kết nối được tới máy chủ";
  const detail = error.response.data?.detail;
  if (typeof detail === "string") return detail;
  if (Array.isArray(detail)) return detail[0]?.msg ?? fallback;
  return error.response.data?.message ?? fallback;
}

// Lấy tài liệu của người dùng (mọi phiên), tự refetch khi còn tài liệu đang xử lý
export function useDocuments() {
  return useQuery<DocumentItem[]>({
    queryKey: DOCS_KEY,
    queryFn: async () => {
      const res = await api.get<DocumentItem[]>("/documents/");
      return res.data;
    },
    refetchInterval: (query) => {
      const docs = query.state.data as DocumentItem[] | undefined;
      return docs?.some((d) => IN_PROGRESS_STATUSES.has(d.status)) ? 2500 : false;
    },
  });
}

// Lấy tài liệu của một đoạn chat (gọi thẳng API có ?conversation_id= để lấy cả tài liệu thuộc Workspace của đoạn chat đó)
export function useConversationDocuments(conversationId?: string | null) {
  const query = useQuery<DocumentItem[]>({
    queryKey: ["documents", "conversation", conversationId],
    queryFn: async () => {
      const res = await api.get<DocumentItem[]>("/documents/", {
        params: { conversation_id: conversationId },
      });
      return res.data;
    },
    enabled: !!conversationId,
    refetchInterval: (q) => {
      const docs = q.state.data as DocumentItem[] | undefined;
      return docs?.some((d) => IN_PROGRESS_STATUSES.has(d.status)) ? 2500 : false;
    },
  });
  return { ...query, documents: query.data ?? [] };
}

export function useUploadDocument() {
  const queryClient = useQueryClient();
  const [progress, setProgress] = useState(0);

  const mutation = useMutation({
    mutationFn: async ({
      file,
      conversationId,
    }: {
      file: File;
      conversationId: string;
    }): Promise<DocumentItem> => {
      setProgress(0);
      const formData = new FormData();
      formData.append("file", file);
      formData.append("conversation_id", conversationId);
      const res = await api.post<DocumentItem>("/documents/upload", formData, {
        headers: { "Content-Type": "multipart/form-data" },
        timeout: 0,
        onUploadProgress: (e) => {
          if (e.total) setProgress(Math.round((e.loaded * 100) / e.total));
        },
      });
      return res.data;
    },
    onSuccess: (doc) => {
      toast.success(`Đã tải lên "${doc.title}", đang xử lý...`);
      queryClient.invalidateQueries({ queryKey: DOCS_KEY });
    },
    onError: (error: any) => {
      toast.error(getErrorMessage(error, "Tải tài liệu lên thất bại"));
    },
    onSettled: () => setProgress(0),
  });

  return { ...mutation, progress };
}

export function useDeleteDocument() {
  const queryClient = useQueryClient();

  return useMutation({
    mutationFn: async (id: string) => {
      try {
        await api.delete(`/documents/${id}`);
      } catch (err: any) {
        if (err?.response?.status === 404) return;
        throw err;
      }
    },
    onMutate: async (id: string) => {
      await queryClient.cancelQueries({ queryKey: DOCS_KEY });
      await queryClient.cancelQueries({ queryKey: ["study-workspace-docs"] });
      queryClient.setQueriesData<DocumentItem[]>({ queryKey: DOCS_KEY }, (old) =>
        Array.isArray(old) ? old.filter((d) => d.id !== id) : old
      );
      queryClient.setQueriesData<DocumentItem[]>({ queryKey: ["study-workspace-docs"] }, (old) =>
        Array.isArray(old) ? old.filter((d) => d.id !== id) : old
      );
    },
    onSuccess: () => {
      toast.success("Đã xóa tài liệu");
      queryClient.invalidateQueries({ queryKey: DOCS_KEY });
      queryClient.invalidateQueries({ queryKey: ["study-workspace-docs"] });
    },
    onError: (error: any) => {
      queryClient.invalidateQueries({ queryKey: DOCS_KEY });
      queryClient.invalidateQueries({ queryKey: ["study-workspace-docs"] });
      toast.error(getErrorMessage(error, "Xóa tài liệu thất bại"));
    },
  });
}

export function useApproveDocument() {
  const queryClient = useQueryClient();

  return useMutation({
    mutationFn: async (id: string): Promise<DocumentItem> => {
      const res = await api.post<DocumentItem>(`/documents/${id}/approve`);
      return res.data;
    },
    onSuccess: () => {
      toast.success("Đã duyệt tài liệu — đang nạp vào hệ thống AI...");
      queryClient.invalidateQueries({ queryKey: DOCS_KEY });
      queryClient.invalidateQueries({ queryKey: ["study-workspace-docs"] });
    },
    onError: (error: any) => {
      toast.error(getErrorMessage(error, "Duyệt tài liệu thất bại"));
    },
  });
}

export function useRejectDocument() {
  const queryClient = useQueryClient();

  return useMutation({
    mutationFn: async (id: string): Promise<DocumentItem> => {
      const res = await api.post<DocumentItem>(`/documents/${id}/reject`);
      return res.data;
    },
    onSuccess: () => {
      toast.success("Đã từ chối tài liệu (file vẫn được giữ an toàn, AI sẽ không dùng)");
      queryClient.invalidateQueries({ queryKey: DOCS_KEY });
      queryClient.invalidateQueries({ queryKey: ["study-workspace-docs"] });
    },
    onError: (error: any) => {
      toast.error(getErrorMessage(error, "Từ chối tài liệu thất bại"));
    },
  });
}

export function useRetryClassification() {
  const queryClient = useQueryClient();

  return useMutation({
    mutationFn: async (id: string): Promise<DocumentItem> => {
      const res = await api.post<DocumentItem>(`/documents/${id}/retry-classification`);
      return res.data;
    },
    onSuccess: () => {
      toast.success("Đang chạy lại phân loại tài liệu...");
      queryClient.invalidateQueries({ queryKey: DOCS_KEY });
      queryClient.invalidateQueries({ queryKey: ["study-workspace-docs"] });
    },
    onError: (error: any) => {
      toast.error(getErrorMessage(error, "Không thể chạy lại phân loại"));
    },
  });
}