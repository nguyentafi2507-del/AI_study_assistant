import { useIsMutating, useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import toast from "react-hot-toast";
import api from "@/lib/api";
import { useConversationDocuments } from "@/hooks/useDocuments";
import type { Flashcard, FlashcardSet, LearningPath, Quiz } from "@/types/study";

export interface AvailableModelItem {
  id: string;
  provider: string;
  model: string;
  label: string;
  tier: string;
  configured: boolean;
  key_count: number;
  available_key_count?: number;
  rate_limited?: boolean;
  retry_after_seconds?: number;
  rate_limit_message?: string | null;
  key_url: string;
  is_default: boolean;
}

export interface AvailableModelsResponse {
  default_provider: string;
  default_model: string;
  models: AvailableModelItem[];
}

export function useAvailableModels() {
  return useQuery({
    queryKey: ["study", "models"],
    queryFn: async () => (await api.get<AvailableModelsResponse>("/study/models")).data,
    staleTime: 10_000,
    refetchInterval: 10_000,
  });
}

const GENERATE_TIMEOUT = 180000; // LLM local có thể trả lời lâu

export const quizzesKey = (chatId: string) => ["quizzes", chatId] as const;
export const flashcardSetsKey = (chatId: string) => ["flashcard-sets", chatId] as const;
export const learningPathsKey = (chatId: string) => ["learning-paths", chatId] as const;

function errorMessage(error: any, fallback: string): string {
  if (!error?.response) return "Không kết nối được tới máy chủ";
  const detail = error.response.data?.detail;
  return typeof detail === "string" ? detail : fallback;
}

/** Tài liệu sẵn sàng & đã duyệt của đoạn chat / Workspace hiện tại (dùng để chọn nguồn khi tạo quiz/flashcard). */
export function useReadyDocs(chatId: string) {
  const { documents = [] } = useConversationDocuments(chatId);
  return documents.filter((d) => d.status === "READY");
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
  const mutationKey = ["gen", "quiz", chatId] as const;
  const globalPending = useIsMutating({ mutationKey }) > 0;
  const m = useMutation({
    mutationKey,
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
  return { ...m, isPending: m.isPending || globalPending };
}

export function useCreateManualQuiz(chatId: string) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: async (p: {
      title: string;
      difficulty: "easy" | "medium" | "hard";
      questions: {
        question_text: string;
        question_type: "MCQ" | "TRUE_FALSE" | "MULTI_SELECT" | "OPEN";
        options?: string[];
        correct_answer: string;
        explanation?: string;
      }[];
    }) => (await api.post<Quiz>("/study/quiz/manual", { conversation_id: chatId, ...p })).data,
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: quizzesKey(chatId) });
      toast.success("Đã tạo bài Quiz thủ công");
    },
    onError: (e: any) => toast.error(errorMessage(e, "Tạo Quiz thủ công thất bại.")),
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
  const mutationKey = ["gen", "flashcards", chatId] as const;
  const globalPending = useIsMutating({ mutationKey }) > 0;
  const m = useMutation({
    mutationKey,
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
  return { ...m, isPending: m.isPending || globalPending };
}

export function useReviewFlashcard(chatId: string) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: async (p: {
      card_id: string;
      know?: boolean;
      rating?: "forgot" | "hard" | "good" | "easy";
    }) =>
      (
        await api.post<Flashcard>("/study/flashcards/review", {
          conversation_id: chatId,
          know: p.know ?? (p.rating ? p.rating !== "forgot" : true),
          ...p,
        })
      ).data,
    onSuccess: () => qc.invalidateQueries({ queryKey: flashcardSetsKey(chatId) }),
    onError: (e: any) => toast.error(errorMessage(e, "Lưu kết quả ôn tập thất bại.")),
  });
}

export function useCreateManualFlashcards(chatId: string) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: async (p: {
      title: string;
      cards: { front: string; back: string; mnemonic_hint?: string }[];
    }) => (await api.post<FlashcardSet>("/study/flashcards/manual", { conversation_id: chatId, ...p })).data,
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: flashcardSetsKey(chatId) });
      toast.success("Đã tạo bộ Flashcards thủ công");
    },
    onError: (e: any) => toast.error(errorMessage(e, "Tạo bộ thẻ thất bại.")),
  });
}

export function useCreateFlashcardsFromMistakes(chatId: string) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: async (p: {
      quiz_title: string;
      mistakes: { question_text: string; correct_answer: string; explanation?: string }[];
    }) =>
      (await api.post<FlashcardSet>("/study/flashcards/from-mistakes", { conversation_id: chatId, ...p })).data,
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: flashcardSetsKey(chatId) });
      toast.success("Đã tạo bộ Flashcards ôn các câu trả lời sai!");
    },
    onError: (e: any) => toast.error(errorMessage(e, "Không thể tạo Flashcards từ câu sai.")),
  });
}

export function useAddFlashcard(chatId: string) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: async (p: { set_id: string; front: string; back: string; mnemonic_hint?: string }) =>
      (
        await api.post<Flashcard>(
          `/study/flashcard-sets/${p.set_id}/cards`,
          { front: p.front, back: p.back, mnemonic_hint: p.mnemonic_hint },
          { params: { conversation_id: chatId } }
        )
      ).data,
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: flashcardSetsKey(chatId) });
      toast.success("Đã thêm thẻ mới");
    },
    onError: (e: any) => toast.error(errorMessage(e, "Thêm thẻ thất bại.")),
  });
}

export function useUpdateFlashcard(chatId: string) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: async (p: { card_id: string; front?: string; back?: string; mnemonic_hint?: string }) =>
      (
        await api.put<Flashcard>(`/study/flashcards/${p.card_id}`, {
          conversation_id: chatId,
          front: p.front,
          back: p.back,
          mnemonic_hint: p.mnemonic_hint,
        })
      ).data,
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: flashcardSetsKey(chatId) });
      toast.success("Đã cập nhật nội dung thẻ");
    },
    onError: (e: any) => toast.error(errorMessage(e, "Cập nhật thẻ thất bại.")),
  });
}

export function useDeleteFlashcard(chatId: string) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: async (cardId: string) =>
      (await api.delete(`/study/flashcards/${cardId}`, { params: { conversation_id: chatId } })).data,
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: flashcardSetsKey(chatId) });
      toast.success("Đã xóa thẻ");
    },
    onError: (e: any) => toast.error(errorMessage(e, "Xóa thẻ thất bại.")),
  });
}

export function useCreateManualLearningPath(chatId: string) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: async (p: {
      title: string;
      goal: string;
      steps: { topic: string; description?: string; objectives?: string[]; estimated_duration_minutes?: number }[];
    }) => (await api.post<LearningPath>("/learning-path/manual", { conversation_id: chatId, ...p })).data,
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: learningPathsKey(chatId) });
      toast.success("Đã tạo lộ trình học thủ công");
    },
    onError: (e: any) => toast.error(errorMessage(e, "Tạo lộ trình thủ công thất bại.")),
  });
}

export function useAddPathStep(chatId: string) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: async (p: {
      pathId: string;
      topic: string;
      description?: string;
      estimated_duration_minutes?: number;
    }) =>
      (
        await api.post<LearningPath>(
          `/learning-path/${p.pathId}/steps`,
          {
            topic: p.topic,
            description: p.description,
            estimated_duration_minutes: p.estimated_duration_minutes ?? 30,
          },
          { params: { conversation_id: chatId } }
        )
      ).data,
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: learningPathsKey(chatId) });
      toast.success("Đã thêm chặng học mới");
    },
    onError: (e: any) => toast.error(errorMessage(e, "Thêm chặng học thất bại.")),
  });
}

export function useUpdatePathStep(chatId: string) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: async (p: {
      stepId: string;
      topic?: string;
      description?: string;
      estimated_duration_minutes?: number;
    }) =>
      (
        await api.put<LearningPath>(
          `/learning-path/steps/${p.stepId}`,
          {
            topic: p.topic,
            description: p.description,
            estimated_duration_minutes: p.estimated_duration_minutes,
          },
          { params: { conversation_id: chatId } }
        )
      ).data,
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: learningPathsKey(chatId) });
      toast.success("Đã cập nhật chặng học");
    },
    onError: (e: any) => toast.error(errorMessage(e, "Cập nhật chặng học thất bại.")),
  });
}

export function useDeletePathStep(chatId: string) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: async (stepId: string) =>
      (
        await api.delete<LearningPath>(`/learning-path/steps/${stepId}`, {
          params: { conversation_id: chatId },
        })
      ).data,
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: learningPathsKey(chatId) });
      toast.success("Đã xóa chặng học");
    },
    onError: (e: any) => toast.error(errorMessage(e, "Xóa chặng học thất bại.")),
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
  const mutationKey = ["gen", "learning-path", chatId] as const;
  const globalPending = useIsMutating({ mutationKey }) > 0;
  const m = useMutation({
    mutationKey,
    mutationFn: async (p: {
      goal: string;
      deadline?: string | null;
      document_ids: string[];
      allow_external?: boolean;
      force_off_topic?: boolean;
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
    onError: (e: any) => {
      // 409 OFF_TOPIC_WARNING được xử lý bằng hộp cảnh báo mềm (Vẫn tạo / Đổi chủ đề)
      if (e?.response?.status === 409 && e?.response?.data?.detail?.code === "OFF_TOPIC_WARNING") {
        return;
      }
      toast.error(errorMessage(e, "Tạo lộ trình thất bại, thử lại sau."));
    },
  });
  return { ...m, isPending: m.isPending || globalPending };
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
  const mutationKey = ["gen", "lesson", chatId] as const;
  const globalPending = useIsMutating({ mutationKey }) > 0;
  const m = useMutation({
    mutationKey,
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
  return { ...m, isPending: m.isPending || globalPending };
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