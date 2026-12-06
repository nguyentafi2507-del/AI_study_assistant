import { create } from "zustand";
import type { AgentArtifact, AgentToolStep, ChatSource } from "@/store/chatStore";

// Câu trả lời đang được stream. Cố ý TÁCH khỏi chatStore (có persist):
// nếu để chung, mỗi lần chữ tăng thêm sẽ ghi lại toàn bộ lịch sử chat vào localStorage.
export interface StreamingState {
  conversationId: string;
  sessionId: string;
  content: string;
  sources: ChatSource[];
  toolSteps: AgentToolStep[];
  artifacts: AgentArtifact[];
  startedAt: string;
}

interface StreamState {
  active: StreamingState | null;
  start: (conversationId: string, sessionId: string) => void;
  append: (text: string) => void;
  setSources: (sources: ChatSource[]) => void;
  startTool: (tool: string, label: string) => void;
  finishTool: (tool: string) => void;
  setArtifacts: (artifacts: AgentArtifact[]) => void;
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
        startedAt: new Date().toISOString(),
      },
    }),

  append: (text) =>
    set((s) => (s.active ? { active: { ...s.active, content: s.active.content + text } } : s)),

  setSources: (sources) => set((s) => (s.active ? { active: { ...s.active, sources } } : s)),

  startTool: (tool, label) =>
    set((s) => {
      if (!s.active) return s;
      return {
        active: {
          ...s.active,
          toolSteps: [...s.active.toolSteps, { tool, label, status: "running" }],
        },
      };
    }),

  finishTool: (tool) =>
    set((s) => {
      if (!s.active) return s;
      // Đánh dấu hoàn thành cho bước running gần nhất khớp tên tool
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

  end: () => set({ active: null }),
}));
