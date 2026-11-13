import { create } from "zustand";
import { persist } from "zustand/middleware";

export interface StepMessage {
  role: "user" | "assistant";
  content: string;
}

interface StepChatState {
  messages: Record<string, StepMessage[]>; // key = id chặng
  add: (stepId: string, msg: StepMessage) => void;
  clear: (stepId: string) => void;
}

export const useStepChatStore = create<StepChatState>()(
  persist(
    (set) => ({
      messages: {},
      add: (stepId, msg) =>
        set((s) => ({
          messages: { ...s.messages, [stepId]: [...(s.messages[stepId] ?? []), msg].slice(-60) },
        })),
      clear: (stepId) =>
        set((s) => {
          const next = { ...s.messages };
          delete next[stepId];
          return { messages: next };
        }),
    }),
    { name: "asa-step-chat" }
  )
);