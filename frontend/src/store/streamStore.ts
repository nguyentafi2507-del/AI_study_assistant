import { create } from "zustand";
import type {
  AgentArtifact,
  AgentEvalSummary,
  AgentPendingAction,
  AgentToolStep,
  ChatSource,
} from "@/store/chatStore";

export interface StreamingState {
  conversationId: string;
  sessionId: string;
  content: string;
  sources: ChatSource[];
  toolSteps: AgentToolStep[];
  artifacts: AgentArtifact[];
  planSteps: string[];
  pendingActions: AgentPendingAction[];
  evaluation: AgentEvalSummary | null;
  groundingNote: string | null;
  thinking: string;
  thinkingStartedAt: number | null;
  thinkingDurationMs: number | null;
  startedAt: string;
}

interface StreamState {
  active: StreamingState | null;
  start: (conversationId: string, sessionId: string) => void;
  append: (text: string) => void;
  appendThinking: (text: string) => void;
  finishThinking: () => void;
  setSources: (sources: ChatSource[]) => void;
  startTool: (tool: string, label: string) => void;
  finishTool: (tool: string) => void;
  setArtifacts: (artifacts: AgentArtifact[]) => void;
  setPlan: (steps: string[]) => void;
  setPendingActions: (actions: AgentPendingAction[]) => void;
  setEvaluation: (ev: AgentEvalSummary) => void;
  setGroundingNote: (note: string | null) => void;
  end: () => void;
}

export const useStreamStore = create<StreamState>()((set) => ({
  active: null,

  start: (conversationId, sessionId) =>
    set({
      active: {
        conversationId,
        sessionId,
        content: "",
        sources: [],
        toolSteps: [],
        artifacts: [],
        planSteps: [],
        pendingActions: [],
        evaluation: null,
        groundingNote: null,
        thinking: "",
        thinkingStartedAt: null,
        thinkingDurationMs: null,
        startedAt: new Date().toISOString(),
      },
    }),

  append: (text) =>
    set((s) => (s.active ? { active: { ...s.active, content: s.active.content + text } } : s)),

  appendThinking: (text) =>
    set((s) => {
      if (!s.active || !text) return s;
      const startedAt = s.active.thinkingStartedAt ?? Date.now();
      return {
        active: {
          ...s.active,
          thinking: s.active.thinking + text,
          thinkingStartedAt: startedAt,
        },
      };
    }),

  finishThinking: () =>
    set((s) => {
      if (!s.active || s.active.thinkingDurationMs !== null || s.active.thinkingStartedAt === null) {
        return s;
      }
      return {
        active: {
          ...s.active,
          thinkingDurationMs: Math.max(0, Date.now() - s.active.thinkingStartedAt),
        },
      };
    }),

  setSources: (sources) => set((s) => (s.active ? { active: { ...s.active, sources } } : s)),

  startTool: (tool, label) =>
    set((s) =>
      s.active
        ? { active: { ...s.active, toolSteps: [...s.active.toolSteps, { tool, label, status: "running" }] } }
        : s
    ),

  finishTool: (tool) =>
    set((s) => {
      if (!s.active) return s;
      const steps = [...s.active.toolSteps];
      for (let i = steps.length - 1; i >= 0; i--) {
        if (steps[i].tool === tool && steps[i].status === "running") {
          steps[i] = { ...steps[i], status: "done" };
          break;
        }
      }
      return { active: { ...s.active, toolSteps: steps } };
    }),

  setArtifacts: (artifacts) => set((s) => (s.active ? { active: { ...s.active, artifacts } } : s)),
  setPlan: (planSteps) => set((s) => (s.active ? { active: { ...s.active, planSteps } } : s)),
  setPendingActions: (pendingActions) =>
    set((s) => (s.active ? { active: { ...s.active, pendingActions } } : s)),
  setEvaluation: (evaluation) => set((s) => (s.active ? { active: { ...s.active, evaluation } } : s)),
  setGroundingNote: (groundingNote) =>
    set((s) => (s.active ? { active: { ...s.active, groundingNote } } : s)),

  end: () => set({ active: null }),
}));
