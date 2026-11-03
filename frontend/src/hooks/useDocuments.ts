"use client";

import { useMemo, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import toast from "react-hot-toast";
import api from "@/lib/api";

export type DocumentStatus = "PENDING" | "PROCESSING" | "READY" | "ERROR";

export interface DocumentItem {
  id: string;
  title: string;
  status: DocumentStatus;
  conversation_id?: string | null;
  page_count?: number | null;
  error_message?: string | null;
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
      return docs?.some((d) => d.status === "PENDING" || d.status === "PROCESSING") ? 3000 : false;
    },
  });
}

// Chỉ tài liệu của một phiên
export function useConversationDocuments(conversationId?: string | null) {
  const query = useDocuments();
  const documents = useMemo(
    () =>
      conversationId ? (query.data ?? []).filter((d) => d.conversation_id === conversationId) : [],
    [query.data, conversationId]
  );
  return { ...query, documents };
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
      await api.delete(`/documents/${id}`);
    },
    onSuccess: () => {
      toast.success("Đã xóa tài liệu");
      queryClient.invalidateQueries({ queryKey: DOCS_KEY });
    },
    onError: (error: any) => {
      toast.error(getErrorMessage(error, "Xóa tài liệu thất bại"));
    },
  });
}