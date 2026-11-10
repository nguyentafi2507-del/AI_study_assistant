import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import toast from "react-hot-toast";
import api from "@/lib/api";
import { useDocuments } from "@/hooks/useDocuments";
import type { Flashcard, FlashcardSet, LearningPath, Quiz } from "@/types/study";

const GENERATE_TIMEOUT = 180000; // LLM local có thể trả lời lâu

export const quizzesKey = (chatId: string) => ["quizzes", chatId] as const;
export const flashcardSetsKey = (chatId: string) => ["flashcard-sets", chatId] as const;
export const learningPathsKey = (chatId: string) => ["learning-paths", chatId] as const;

function errorMessage(error: any, fallback: string): string {
  if (!error?.response) return "Không kết nối được tới máy chủ";
  const detail = error.response.data?.detail;
  return typeof detail === "string" ? detail : fallback;
}

/** Tài liệu sẵn sàng của đoạn chat này (dùng để chọn nguồn khi tạo quiz/flashcard). */
export function useReadyDocs(chatId: string) {
  const { data = [] } = useDocuments();
  return data.filter((d) => d.conversation_id === chatId && d.status === "READY");
}

// ───────────── Quiz ─────────────
export function useQuizzes(chatId: string) {
  return useQuery({
    queryKey: quizzesKey(chatId),
    queryFn: async () =>
      (await api.get<Quiz[]>("/study/quizzes", { params: { conversation_id: chatId } })).data,
  });
}

export function useGenerateQuiz(chatId: string) {
  const qc = useQueryClient();
  return useMutation({
    // document_id bỏ trống = dùng tất cả tài liệu của đoạn chat
    mutationFn: async (p: { document_id?: string; num_questions: number; difficulty: string }) =>
      (
        await api.post<Quiz>(
          "/study/quiz",
          { conversation_id: chatId, ...p },
          { timeout: GENERATE_TIMEOUT }
        )
      ).data,
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: quizzesKey(chatId) });
      toast.success("Đã tạo quiz");
    },
    onError: (e: any) => toast.error(errorMessage(e, "Tạo quiz thất bại, thử lại sau.")),
  });
}

// ───────────── Flashcard ─────────────
export function useFlashcardSets(chatId: string) {
  return useQuery({
    queryKey: flashcardSetsKey(chatId),
    queryFn: async () =>
      (await api.get<FlashcardSet[]>("/study/flashcard-sets", { params: { conversation_id: chatId } })).data,
  });
}

export function useGenerateFlashcards(chatId: string) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: async (p: { document_id?: string; num_cards: number }) =>
      (
        await api.post<FlashcardSet>(
          "/study/flashcards",
          { conversation_id: chatId, ...p },
          { timeout: GENERATE_TIMEOUT }
        )
      ).data,
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: flashcardSetsKey(chatId) });
      toast.success("Đã tạo bộ thẻ");
    },
    onError: (e: any) => toast.error(errorMessage(e, "Tạo bộ thẻ thất bại, thử lại sau.")),
  });
}

export function useReviewFlashcard(chatId: string) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: async (p: { card_id: string; know: boolean }) =>
      (await api.post<Flashcard>("/study/flashcards/review", { conversation_id: chatId, ...p })).data,
    onSuccess: () => qc.invalidateQueries({ queryKey: flashcardSetsKey(chatId) }),
    onError: (e: any) => toast.error(errorMessage(e, "Lưu kết quả ôn tập thất bại.")),
  });
}

// ───────────── Learning path ─────────────
export function useLearningPaths(chatId: string) {
  return useQuery({
    queryKey: learningPathsKey(chatId),
    queryFn: async () =>
      (await api.get<LearningPath[]>("/learning-path", { params: { conversation_id: chatId } })).data,
  });
}

export function useGenerateLearningPath(chatId: string) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: async (p: { goal: string; deadline?: string | null }) =>
      (
        await api.post<LearningPath>(
          "/learning-path/generate",
          { conversation_id: chatId, document_ids: [], ...p },
          { timeout: GENERATE_TIMEOUT }
        )
      ).data,
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: learningPathsKey(chatId) });
      toast.success("Đã tạo lộ trình");
    },
    onError: (e: any) => toast.error(errorMessage(e, "Tạo lộ trình thất bại, thử lại sau.")),
  });
}

export function useCompleteStep(chatId: string) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: async (stepId: string) =>
      (
        await api.post<LearningPath>(`/learning-path/steps/${stepId}/complete`, null, {
          params: { conversation_id: chatId },
        })
      ).data,
    onSuccess: () => qc.invalidateQueries({ queryKey: learningPathsKey(chatId) }),
    onError: (e: any) => toast.error(errorMessage(e, "Cập nhật bước học thất bại.")),
  });
}