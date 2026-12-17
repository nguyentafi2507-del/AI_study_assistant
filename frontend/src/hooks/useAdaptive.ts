import { useIsMutating, useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import toast from "react-hot-toast";
import api from "@/lib/api";

export interface AdaptiveRecommendations {
  avg_quiz_score: number | null;
  quiz_attempts: number;
  mastery_level: string;
  recommended_difficulty: "easy" | "medium" | "hard";
  weak_concepts: { id: string; front: string; box: number }[];
  next_steps: { path_title: string; step_index: number; topic: string }[];
  actions: { type: string; title: string; reason: string; difficulty?: string; url: string }[];
}

export interface KGNode {
  id: string;
  label: string;
  group: string;
  summary: string;
}

export interface KGEdge {
  source: string;
  target: string;
  relation: string;
}

export interface KnowledgeGraphData {
  id: string;
  title: string;
  nodes: KGNode[];
  edges: KGEdge[];
  created_at: string;
}

export interface StudyPlanTask {
  id: string;
  conversation_id?: string | null;
  goal?: string;
  scheduled_date: string;
  time_slot: string;
  topic: string;
  activity_type: string;
  duration_minutes: number;
  is_completed: boolean;
}

export interface MockExamData {
  quiz_id: string;
  title: string;
  difficulty: string;
  exam_type?: "mcq" | "fill_blank" | "essay" | "mixed";
  duration_minutes: number;
  questions: {
    id: string;
    question_type?: "mcq" | "fill_blank" | "essay";
    question_text: string;
    options: string[];
    correct_answer: string;
    explanation: string | null;
  }[];
}

export interface MockExamGradeResponse {
  score_10: number;
  percent: number;
  correct_count: number;
  total_questions: number;
  overall_review: string;
  results: {
    question_id: string;
    question_type: "mcq" | "fill_blank" | "essay";
    score: number;
    is_correct: boolean;
    feedback: string;
    correct_answer: string;
  }[];
}

export interface ExerciseBatchGradeResponse {
  avg_score_10: number;
  percent: number;
  correct_count: number;
  total_exercises: number;
  results: {
    exercise_id: string;
    score: number;
    is_correct: boolean;
    feedback: string;
    model_answer: string;
  }[];
}

export interface InteractiveExercise {
  id: string;
  type: "fill_blank" | "short_answer";
  prompt: string;
  concept?: string | null;
  hints: string[];
  model_answer: string;
}

export interface ConceptMasteryItem {
  concept: string;
  p_known: number;
  p_known_estimate: number;
  mastery_label: string;
  attempts: number;
  correct_count: number;
  sufficient_data: boolean;
  is_legacy_node?: boolean;
  node_status?: "active" | "legacy";
  updated_at: string | null;
}

export interface ConceptMasteryResponse {
  bkt_enabled: boolean;
  has_knowledge_graph?: boolean;
  disclaimer: string;
  min_attempts_for_recommendation: number;
  items: ConceptMasteryItem[];
}

export interface SmartNoteItem {
  id: string;
  title: string;
  content: string;
  tags: string[];
  updated_at: string;
}

export function useAdaptiveRecommendations(chatId: string) {
  return useQuery({
    queryKey: ["adaptive", "recommendations", chatId],
    queryFn: async () =>
      (await api.get<AdaptiveRecommendations>("/adaptive/recommendations", { params: { conversation_id: chatId } }))
        .data,
  });
}

export function useConceptMastery(workspaceId?: string | null) {
  return useQuery({
    queryKey: ["adaptive", "concept-mastery", workspaceId],
    queryFn: async () =>
      (await api.get<ConceptMasteryResponse>("/adaptive/concept-mastery", { params: { workspace_id: workspaceId } }))
        .data,
    enabled: !!workspaceId,
  });
}

export function useKnowledgeGraph(chatId: string) {
  return useQuery({
    queryKey: ["adaptive", "kg", chatId],
    queryFn: async () =>
      (await api.get<KnowledgeGraphData | null>("/adaptive/knowledge-graph", { params: { conversation_id: chatId } }))
        .data,
  });
}

export function useKnowledgeGraphList(chatId: string) {
  return useQuery({
    queryKey: ["adaptive", "kg-list", chatId],
    queryFn: async () =>
      (await api.get<KnowledgeGraphData[]>("/adaptive/knowledge-graph/list", { params: { conversation_id: chatId } }))
        .data,
  });
}

export function useDeleteKnowledgeGraph(chatId: string) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: async (graphId: string) => (await api.delete(`/adaptive/knowledge-graph/${graphId}`)).data,
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["adaptive", "kg-list", chatId] });
      qc.invalidateQueries({ queryKey: ["adaptive", "kg", chatId] });
      toast.success("Đã xóa Bản đồ kiến thức");
    },
    onError: () => toast.error("Không thể xóa Bản đồ kiến thức"),
  });
}

export function useGenerateKnowledgeGraph(chatId: string) {
  const qc = useQueryClient();
  const mutationKey = ["gen", "kg", chatId] as const;
  const globalPending = useIsMutating({ mutationKey }) > 0;
  const m = useMutation({
    mutationKey,
    mutationFn: async (arg?: string | { topic?: string; documentIds?: string[]; forceRegenerate?: boolean }) => {
      const topic = typeof arg === "string" ? arg : arg?.topic;
      const document_ids = typeof arg === "object" && arg?.documentIds ? arg.documentIds : [];
      const force_regenerate = typeof arg === "object" ? Boolean(arg?.forceRegenerate) : false;
      return (
        await api.post<KnowledgeGraphData & { reused?: boolean }>(
          "/adaptive/knowledge-graph/generate",
          { conversation_id: chatId, topic: topic || undefined, document_ids, force_regenerate },
          { timeout: 120000 }
        )
      ).data;
    },
    onSuccess: (res) => {
      qc.invalidateQueries({ queryKey: ["adaptive", "kg", chatId] });
      qc.invalidateQueries({ queryKey: ["adaptive", "kg-list", chatId] });
      toast.success(
        res?.reused
          ? "Đang hiển thị Bản đồ kiến thức đã lưu cho tài liệu hiện tại."
          : "Đã tạo và lưu Bản đồ kiến thức mới!"
      );
    },
    onError: (e: any) => toast.error(e?.response?.data?.detail || "Tạo Bản đồ kiến thức thất bại"),
  });
  return { ...m, isPending: m.isPending || globalPending };
}

export function useStudyPlanner(chatId?: string) {
  return useQuery({
    queryKey: ["adaptive", "planner", chatId ?? "all"],
    queryFn: async () =>
      (
        await api.get<StudyPlanTask[]>("/adaptive/planner", {
          params: chatId ? { conversation_id: chatId } : undefined,
        })
      ).data,
  });
}

export function useGeneratePlan(chatId?: string) {
  const qc = useQueryClient();
  const mutationKey = ["gen", "planner", chatId ?? "all"] as const;
  const globalPending = useIsMutating({ mutationKey }) > 0;
  const m = useMutation({
    mutationKey,
    mutationFn: async (p: {
      goal: string;
      days: number;
      minutes_per_day: number;
      conversation_id?: string | null;
    }) =>
      (
        await api.post(
          "/adaptive/planner/generate",
          {
            conversation_id: p.conversation_id ?? chatId ?? null,
            goal: p.goal,
            days: p.days,
            minutes_per_day: p.minutes_per_day,
          },
          { timeout: 120000 }
        )
      ).data,
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["adaptive", "planner"] });
      qc.invalidateQueries({ queryKey: ["workspace", "goals"] });
      qc.invalidateQueries({ queryKey: ["workspace", "calendar"] });
      qc.invalidateQueries({ queryKey: ["workspace", "notifications"] });
      toast.success("Đã tạo mục tiêu & AI chia lịch học từng ngày!");
    },
    onError: (e: any) => toast.error(e?.response?.data?.detail || "Lập lịch thất bại"),
  });
  return { ...m, isPending: m.isPending || globalPending };
}

export function useTogglePlanItem(chatId?: string) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: async (id: string) => (await api.post(`/adaptive/planner/${id}/toggle`)).data,
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["adaptive", "planner"] });
      qc.invalidateQueries({ queryKey: ["workspace", "calendar"] });
      qc.invalidateQueries({ queryKey: ["workspace", "notifications"] });
      if (chatId) qc.invalidateQueries({ queryKey: ["adaptive", "planner", chatId] });
    },
  });
}

export function useDeletePlanItem(chatId?: string) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: async (id: string) => (await api.delete(`/adaptive/planner/${id}`)).data,
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["adaptive", "planner"] });
      qc.invalidateQueries({ queryKey: ["workspace", "calendar"] });
      qc.invalidateQueries({ queryKey: ["workspace", "notifications"] });
      if (chatId) qc.invalidateQueries({ queryKey: ["adaptive", "planner", chatId] });
    },
  });
}

export function useDeletePlanByGoal(chatId?: string) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: async (goal: string) =>
      (
        await api.delete("/adaptive/planner/by-goal", {
          params: chatId ? { conversation_id: chatId, goal } : { goal },
        })
      ).data,
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["adaptive", "planner"] });
      qc.invalidateQueries({ queryKey: ["workspace", "calendar"] });
      qc.invalidateQueries({ queryKey: ["workspace", "notifications"] });
      toast.success("Đã xóa toàn bộ lịch của mục tiêu này");
    },
  });
}

export function useGenerateMockExam(chatId: string) {
  const qc = useQueryClient();
  const mutationKey = ["gen", "mock-exam", chatId] as const;
  const globalPending = useIsMutating({ mutationKey }) > 0;
  const m = useMutation({
    mutationKey,
    mutationFn: async (p: {
      num_questions: number;
      difficulty: "easy" | "medium" | "hard";
      duration_minutes: number;
      exam_type: "mcq" | "fill_blank" | "essay" | "mixed";
      document_ids: string[];
    }) =>
      (
        await api.post<MockExamData>(
          "/adaptive/mock-exam/generate",
          { conversation_id: chatId, ...p },
          { timeout: 180000 }
        )
      ).data,
    onSuccess: (created) => {
      qc.setQueryData(["adaptive", "mock-exam-draft", chatId], created);
      toast.success("Đã tạo xong đề thi thử!");
    },
    onError: (e: any) => toast.error(e?.response?.data?.detail || "Tạo đề thi thử thất bại"),
  });
  return { ...m, isPending: m.isPending || globalPending };
}

export function useGradeMockExam(chatId: string) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: async (p: {
      quiz_id?: string;
      title: string;
      duration_seconds: number;
      items: {
        question_id: string;
        question_type: "mcq" | "fill_blank" | "essay";
        question_text: string;
        correct_answer: string;
        explanation?: string | null;
        user_answer: string;
      }[];
    }) =>
      (
        await api.post<MockExamGradeResponse>(
          "/adaptive/mock-exam/grade",
          { conversation_id: chatId, ...p },
          { timeout: 180000 }
        )
      ).data,
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["progress"] });
      toast.success("AI đã chấm xong bài thi thử!");
    },
    onError: (e: any) => toast.error(e?.response?.data?.detail || "Chấm bài thi thất bại"),
  });
}

export function useGenerateExercises(chatId: string) {
  const qc = useQueryClient();
  const mutationKey = ["gen", "exercises", chatId] as const;
  const globalPending = useIsMutating({ mutationKey }) > 0;
  const m = useMutation({
    mutationKey,
    mutationFn: async (p: { topic?: string; count: number; document_ids: string[] }) =>
      (
        await api.post<{ exercises: InteractiveExercise[] }>(
          "/adaptive/exercises/generate",
          { conversation_id: chatId, ...p },
          { timeout: 120000 }
        )
      ).data,
    onSuccess: (res) => {
      qc.setQueryData(["adaptive", "exercises-draft", chatId], res.exercises);
      toast.success(`Đã tạo xong ${res.exercises.length} bài tập tương tác!`);
    },
    onError: (e: any) => toast.error(e?.response?.data?.detail || "Tạo bài tập tương tác thất bại"),
  });
  return { ...m, isPending: m.isPending || globalPending };
}

export function useGradeExercise() {
  return useMutation({
    mutationFn: async (p: {
      prompt: string;
      model_answer: string;
      user_answer: string;
      type?: "fill_blank" | "short_answer";
      conversation_id?: string;
      exercise_id?: string;
      concept?: string | null;
    }) =>
      (
        await api.post<{ score: number; is_correct: boolean; feedback: string }>(
          "/adaptive/exercises/grade",
          p,
          { timeout: 90000 }
        )
      ).data,
    onError: () => toast.error("Chấm bài thất bại"),
  });
}

export function useGradeExercisesBatch(chatId: string) {
  return useMutation({
    mutationFn: async (
      items: {
        exercise_id: string;
        type: "fill_blank" | "short_answer";
        prompt: string;
        model_answer: string;
        user_answer: string;
        concept?: string | null;
      }[]
    ) =>
      (
        await api.post<ExerciseBatchGradeResponse>(
          "/adaptive/exercises/grade-batch",
          { conversation_id: chatId, items },
          { timeout: 180000 }
        )
      ).data,
    onSuccess: (res) => {
      toast.success(`Đã chấm xong ${res.total_exercises} bài · Điểm TB: ${res.avg_score_10}/10`);
    },
    onError: (e: any) => toast.error(e?.response?.data?.detail || "Chấm toàn bộ bài tập thất bại"),
  });
}

export function useSmartNotes(chatId: string) {
  return useQuery({
    queryKey: ["adaptive", "notes", chatId],
    queryFn: async () =>
      (await api.get<SmartNoteItem[]>("/adaptive/notes", { params: { conversation_id: chatId } })).data,
  });
}

export function useCreateNote(chatId: string) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: async (p: { title: string; content: string }) =>
      (await api.post<SmartNoteItem>("/adaptive/notes", { conversation_id: chatId, ...p })).data,
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["adaptive", "notes", chatId] });
      toast.success("Đã tạo ghi chú mới");
    },
  });
}

export function useUpdateNote(chatId: string) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: async (p: { id: string; title: string; content: string }) =>
      (await api.put(`/adaptive/notes/${p.id}`, { title: p.title, content: p.content })).data,
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["adaptive", "notes", chatId] });
      toast.success("Đã lưu ghi chú");
    },
  });
}

export function useDeleteNote(chatId: string) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: async (id: string) => (await api.delete(`/adaptive/notes/${id}`)).data,
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["adaptive", "notes", chatId] });
      toast.success("Đã xóa ghi chú");
    },
  });
}

export function useNoteAIAssist(chatId: string) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: async (p: {
      id: string;
      action:
        | "compose_from_docs"
        | "condense_and_polish"
        | "generate_from_docs"
        | "expand"
        | "summarize"
        | "polish"
        | "flashcards";
      title?: string;
      content?: string;
      workspace_id?: string | null;
      document_ids?: string[];
      instruction?: string;
    }) =>
      (
        await api.post(
          `/adaptive/notes/${p.id}/ai-assist`,
          {
            action: p.action,
            title: p.title,
            content: p.content,
            workspace_id: p.workspace_id || undefined,
            document_ids: p.document_ids ?? [],
            instruction: p.instruction?.trim() || undefined,
          },
          { timeout: 120000 }
        )
      ).data,
    onSuccess: (res: any) => {
      qc.invalidateQueries({ queryKey: ["adaptive", "notes", chatId] });
      if (res.action === "flashcards") {
        qc.invalidateQueries({ queryKey: ["flashcard-sets", chatId] });
        toast.success(`Đã tạo ${res.cards_count} thẻ Flashcard từ ghi chú!`);
      } else {
        const srcCount = Array.isArray(res.sources_used) ? res.sources_used.length : 0;
        toast.success(
          srcCount > 0
            ? `AI đã cập nhật ghi chú dựa trên ${srcCount} tài liệu trong Không gian!`
            : "AI đã cập nhật ghi chú!"
        );
      }
    },
    onError: (e: any) => toast.error(e?.response?.data?.detail || "AI xử lý ghi chú thất bại"),
  });
}
