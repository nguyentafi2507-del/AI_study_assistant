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
    mutationFn: async (p: {
      goal: string;
      deadline?: string | null;
      document_ids: string[];
      allow_external?: boolean;
    }) =>
      (
        await api.post<LearningPath>(
          "/learning-path/generate",
          { conversation_id: chatId, allow_external: false, ...p },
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

export function useGenerateLesson(chatId: string) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: async (p: { stepId: string; regenerate?: boolean }) =>
      (
        await api.post<LearningPath>(`/learning-path/steps/${p.stepId}/lesson`, null, {
          params: { conversation_id: chatId, regenerate: p.regenerate ?? false },
          timeout: GENERATE_TIMEOUT,
        })
      ).data,
    onSuccess: () => qc.invalidateQueries({ queryKey: learningPathsKey(chatId) }),
    onError: (e: any) => toast.error(errorMessage(e, "Không tạo được bài giảng, thử lại sau.")),
  });
}

export function useDeleteQuiz(chatId: string) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: async (id: string) => {
      await api.delete(`/study/quiz/${id}`, { params: { conversation_id: chatId } });
    },
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: quizzesKey(chatId) });
      toast.success("Đã xóa quiz");
    },
    onError: (e: any) => toast.error(errorMessage(e, "Xóa quiz thất bại.")),
  });
}

export function useDeleteFlashcardSet(chatId: string) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: async (id: string) => {
      await api.delete(`/study/flashcard-sets/${id}`, { params: { conversation_id: chatId } });
    },
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: flashcardSetsKey(chatId) });
      toast.success("Đã xóa bộ thẻ");
    },
    onError: (e: any) => toast.error(errorMessage(e, "Xóa bộ thẻ thất bại.")),
  });
}

export function useDeleteLearningPath(chatId: string) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: async (id: string) => {
      await api.delete(`/learning-path/${id}`, { params: { conversation_id: chatId } });
    },
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: learningPathsKey(chatId) });
      toast.success("Đã xóa lộ trình");
    },
    onError: (e: any) => toast.error(errorMessage(e, "Xóa lộ trình thất bại.")),
  });
}

export function useAskStep(chatId: string) {
  return useMutation({
    mutationFn: async (p: { stepId: string; message: string; history: { role: string; content: string }[] }) =>
      (
        await api.post<{ response: string }>(
          `/learning-path/steps/${p.stepId}/chat`,
          { message: p.message, history: p.history },
          { params: { conversation_id: chatId }, timeout: GENERATE_TIMEOUT }
        )
      ).data,
    onError: (e: any) => toast.error(errorMessage(e, "Không gửi được câu hỏi, thử lại sau.")),
  });
}

export function useCreateStepQuiz(chatId: string) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: async (p: { stepId: string; num_questions?: number; difficulty?: string }) =>
      (
        await api.post<Quiz>(`/learning-path/steps/${p.stepId}/quiz`, null, {
          params: {
            conversation_id: chatId,
            num_questions: p.num_questions ?? 5,
            difficulty: p.difficulty ?? "medium",
          },
          timeout: GENERATE_TIMEOUT,
        })
      ).data,
    onSuccess: () => qc.invalidateQueries({ queryKey: quizzesKey(chatId) }),
    onError: (e: any) => toast.error(errorMessage(e, "Tạo quiz thất bại, thử lại sau.")),
  });
}

export function useCreateStepFlashcards(chatId: string) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: async (p: { stepId: string; num_cards?: number }) =>
      (
        await api.post<FlashcardSet>(`/learning-path/steps/${p.stepId}/flashcards`, null, {
          params: { conversation_id: chatId, num_cards: p.num_cards ?? 10 },
          timeout: GENERATE_TIMEOUT,
        })
      ).data,
    onSuccess: () => qc.invalidateQueries({ queryKey: flashcardSetsKey(chatId) }),
    onError: (e: any) => toast.error(errorMessage(e, "Tạo bộ thẻ thất bại, thử lại sau.")),
  });
}